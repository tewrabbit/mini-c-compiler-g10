"""文法读取与可空、FIRST、FOLLOW 集合计算的单元测试。"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from minic.common import CompileError, slr_from_dict, table_to_dict
from minic.parser_gen import generate
from minic.parser_gen.grammar import load_grammar
from minic.parser_gen.items import canonical_collection
from minic.parser_gen.sets import compute_sets, first_sets, follow_sets, nullable_set

ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "specs"
FIXTURES = ROOT / "tests" / "fixtures"

FULL_GRAMMAR = (SPECS / "mini-c.cfg").read_text(encoding="utf-8")
MICRO_GRAMMAR = (FIXTURES / "micro" / "rules.cfg").read_text(encoding="utf-8")


def _swap_production_lines(text: str, i: int, j: int) -> str:
    head: list[str] = []
    productions: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("@"):
            head.append(line)
        else:
            productions.append(line)
    productions[i], productions[j] = productions[j], productions[i]
    return "\n".join(head + productions) + "\n"


# --- T07 文法读取与集合计算 ---


def test_full_grammar_basics():
    grammar = load_grammar(FULL_GRAMMAR)
    assert grammar.start == "S"
    assert len(grammar.rules) == 37
    assert len(grammar.nonterminals) == 16
    assert grammar.rules[4].rhs == []


def test_full_grammar_nullable_exactly_three():
    grammar = load_grammar(FULL_GRAMMAR)
    assert nullable_set(grammar) == {"S", "Program", "StatementList"}


def test_first_expr():
    grammar = load_grammar(FULL_GRAMMAR)
    nullable = nullable_set(grammar)
    assert first_sets(grammar, nullable)["Expr"] == {"IDENT", "NUMBER", "("}


def test_follow_expr():
    grammar = load_grammar(FULL_GRAMMAR)
    nullable = nullable_set(grammar)
    follow = follow_sets(grammar, first_sets(grammar, nullable), nullable)
    assert follow["Expr"] == {")", ";"}


def test_follow_statement_list():
    grammar = load_grammar(FULL_GRAMMAR)
    nullable = nullable_set(grammar)
    follow = follow_sets(grammar, first_sets(grammar, nullable), nullable)
    assert follow["StatementList"] == {"}", "EOF"}


def test_follow_propagates_through_nullable_suffix():
    # S -> A B，B 可空：FIRST(B) 去掉 ε 是 b，FOLLOW(S) 是 EOF，两者都要进 FOLLOW(A)
    text = (
        "@start S\n@epsilon ε\n"
        "(1) S -> A B\n(2) A -> a\n(3) A -> ε\n(4) B -> b\n(5) B -> ε\n"
    )
    grammar = load_grammar(text)
    nullable = nullable_set(grammar)
    assert nullable == {"A", "B", "S"}
    first = first_sets(grammar, nullable)
    follow = follow_sets(grammar, first, nullable)
    assert follow["A"] == {"b", "EOF"}
    assert follow["B"] == {"EOF"}


def test_sets_invariant_under_rule_reorder():
    reordered = _swap_production_lines(FULL_GRAMMAR, 0, 1)
    a = load_grammar(FULL_GRAMMAR)
    b = load_grammar(reordered)
    assert compute_sets(a) == compute_sets(b)


def test_remove_rule_30_keeps_rule_31():
    text = "\n".join(
        line for line in FULL_GRAMMAR.splitlines() if not line.strip().startswith("(30)")
    ) + "\n"
    grammar = load_grammar(text)
    assert grammar.rules[31].lhs == "AddExpr"
    assert grammar.rules[31].rhs == ["Term"]


def test_micro_grammar_parse():
    grammar = load_grammar(MICRO_GRAMMAR)
    assert grammar.rules[1].lhs == "S"
    assert grammar.rules[1].rhs == ["int", "IDENT", ";"]
    assert grammar.terminals == {"int", "IDENT", ";"}


def test_duplicate_number_reports_line():
    text = (
        "@start S\n@epsilon ε\n"
        "(1) S -> Program\n(1) Program -> StatementList\n(2) StatementList -> ε\n"
    )
    with pytest.raises(CompileError) as excinfo:
        load_grammar(text)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    assert diagnostic["line"] == 4
    assert "1" in diagnostic["message"]


def test_undefined_start_symbol():
    text = "@start X\n@epsilon ε\n(1) S -> Program\n"
    with pytest.raises(CompileError) as excinfo:
        load_grammar(text)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    assert diagnostic["line"] == 1
    assert "X" in diagnostic["message"]


def test_epsilon_mixed_with_symbols():
    text = "@start S\n@epsilon ε\n(1) S -> ε Program\n"
    with pytest.raises(CompileError) as excinfo:
        load_grammar(text)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    assert diagnostic["line"] == 3


def test_reserved_rule_zero_rejected():
    text = "@start S\n(0) S -> a\n"
    with pytest.raises(CompileError) as excinfo:
        load_grammar(text)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    assert diagnostic["line"] == 2
    assert "0" in diagnostic["message"]


def test_augmented_symbol_terminal_collision():
    text = "@start S\n(1) S -> S'\n"
    with pytest.raises(CompileError) as excinfo:
        load_grammar(text)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    assert diagnostic["line"] == 1
    assert "S'" in diagnostic["message"]


def test_full_grammar_directives():
    grammar = load_grammar(FULL_GRAMMAR)
    assert len(grammar.directives) == 1
    directive = grammar.directives[0]
    assert (directive.number, directive.lookahead, directive.action) == (16, "else", "shift")


def test_augmented_lhs_and_rules_by_lhs():
    grammar = load_grammar(FULL_GRAMMAR)
    assert grammar.augmented_lhs == "S'"
    assert [rule.number for rule in grammar.rules_by_lhs["Expr"]] == [21]
    assert [rule.number for rule in grammar.rules_by_lhs["AddExpr"]] == [29, 30, 31]
    assert [rule.number for rule in grammar.rules_by_lhs["Term"]] == [32, 33, 34]
    assert [rule.number for rule in grammar.rules_by_lhs["Factor"]] == [35, 36, 37]
    grouped = {rule.number for rules in grammar.rules_by_lhs.values() for rule in rules}
    assert grouped == set(grammar.rules)


@pytest.mark.parametrize(
    ("number", "lhs", "rhs"),
    [
        (21, "Expr", ["RelExpr"]),
        (22, "RelExpr", ["AddExpr", "<", "AddExpr"]),
        (23, "RelExpr", ["AddExpr", ">", "AddExpr"]),
        (24, "RelExpr", ["AddExpr", "==", "AddExpr"]),
        (25, "RelExpr", ["AddExpr", "!=", "AddExpr"]),
        (26, "RelExpr", ["AddExpr", "<=", "AddExpr"]),
        (27, "RelExpr", ["AddExpr", ">=", "AddExpr"]),
        (28, "RelExpr", ["AddExpr"]),
        (29, "AddExpr", ["AddExpr", "+", "Term"]),
        (30, "AddExpr", ["AddExpr", "-", "Term"]),
        (31, "AddExpr", ["Term"]),
        (32, "Term", ["Term", "*", "Factor"]),
        (33, "Term", ["Term", "/", "Factor"]),
        (34, "Term", ["Factor"]),
        (35, "Factor", ["IDENT"]),
        (36, "Factor", ["NUMBER"]),
        (37, "Factor", ["(", "Expr", ")"]),
    ],
)
def test_expression_rules_numbering(number, lhs, rhs):
    grammar = load_grammar(FULL_GRAMMAR)
    rule = grammar.rules[number]
    assert rule.lhs == lhs
    assert rule.rhs == rhs


# --- T08 LR(0) 项目集规范族 ---


def test_micro_canonical_collection():
    grammar = load_grammar(MICRO_GRAMMAR)
    states, transitions = canonical_collection(grammar)
    assert len(states) == 5
    # 沿 int -> IDENT -> ; 到达第 1 条完成项目
    state = transitions[(0, "int")]
    state = transitions[(state, "IDENT")]
    state = transitions[(state, ";")]
    assert any(item.number == 1 and item.dot == 3 for item in states[state])
    # 从初态沿 S 到达增广完成项目
    accept_state = transitions[(0, "S")]
    assert any(item.number == 0 and item.dot == 1 for item in states[accept_state])


def test_full_grammar_initial_state_contains_epsilon_rule():
    grammar = load_grammar(FULL_GRAMMAR)
    states, _ = canonical_collection(grammar)
    assert any(item.number == 4 and item.dot == 0 for item in states[0])


def test_full_grammar_no_epsilon_or_eof_transitions():
    grammar = load_grammar(FULL_GRAMMAR)
    _, transitions = canonical_collection(grammar)
    moved = {symbol for _, symbol in transitions}
    assert grammar.epsilon not in moved
    assert "EOF" not in moved


def test_full_grammar_state_count():
    grammar = load_grammar(FULL_GRAMMAR)
    states, _ = canonical_collection(grammar)
    assert len(states) == 77


def test_canonical_collection_deterministic():
    grammar = load_grammar(FULL_GRAMMAR)
    a = canonical_collection(grammar)
    b = canonical_collection(grammar)
    assert a == b


# --- T09 SLR(1) 分析表生成 ---


def _drive_actions(tokens, table):
    """按表驱动一遍，返回动作序列。tokens 末项为 EOF。"""
    actions = []
    state = table.start
    stack = [state]
    position = 0
    while True:
        action = table.action[state][tokens[position]["kind"]]
        actions.append(action)
        if action == "acc":
            return actions
        if action.startswith("s"):
            state = int(action[1:])
            stack.append(state)
            position += 1
        else:
            rule = table.rules[int(action[1:])]
            if rule["rhs"]:
                del stack[-len(rule["rhs"]) :]
            state = table.goto[stack[-1]][rule["lhs"]]
            stack.append(state)


def test_micro_table_recognizes_declaration():
    table = generate(MICRO_GRAMMAR)
    tokens = [
        {"kind": "int", "lexeme": "int", "line": 1, "column": 1},
        {"kind": "IDENT", "lexeme": "x", "line": 1, "column": 5},
        {"kind": ";", "lexeme": ";", "line": 1, "column": 6},
        {"kind": "EOF", "lexeme": "", "line": 1, "column": 7},
    ]
    actions = _drive_actions(tokens, table)
    assert [action[0] for action in actions] == ["s", "s", "s", "r", "a"]
    assert actions[3] == "r1"


def test_full_table_single_shift_reduce_conflict():
    table = generate(FULL_GRAMMAR)
    assert len(table.resolutions) == 1
    resolution = table.resolutions[0]
    assert resolution["lookahead"] == "else"
    assert "r16" in resolution["candidates"]
    shift = next(c for c in resolution["candidates"] if c.startswith("s"))
    assert resolution["chosen"] == shift
    assert table.action[resolution["state"]]["else"] == shift
    assert "16" in resolution["reason"]
    assert "else" in resolution["reason"]
    assert "shift" in resolution["reason"]


def test_full_table_without_resolve_fails():
    text = FULL_GRAMMAR.replace("@resolve 16 else shift\n", "")
    with pytest.raises(CompileError) as excinfo:
        generate(text)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    assert "16" in diagnostic["message"]
    assert "else" in diagnostic["message"]


@pytest.mark.parametrize(
    "grammar,lookahead,candidates",
    [
        ("(1) S -> A\n(2) S -> B\n(3) A -> x\n(4) B -> x", "EOF", ("r3", "r4")),
        ("(1) S -> S\n(2) S -> x", "EOF", ("acc", "r1")),
        (
            "@resolve 4 y shift\n(1) S -> A y\n(2) S -> B y\n(3) S -> x y\n(4) A -> x\n(5) B -> x",
            "y",
            ("r4", "r5", r"s\d+"),
        ),
    ],
)
def test_unresolved_conflict_reports_all_candidates(grammar, lookahead, candidates):
    with pytest.raises(CompileError) as excinfo:
        generate("@start S\n" + grammar)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parser_gen"
    message = diagnostic["message"]
    assert "状态" in message and lookahead in message
    assert all(re.search(rf"\b{action}\b", message) for action in candidates)


def test_full_table_swapped_rules_keeps_shift():
    lines = FULL_GRAMMAR.splitlines()
    i16 = next(i for i, line in enumerate(lines) if line.strip().startswith("(16)"))
    i17 = next(i for i, line in enumerate(lines) if line.strip().startswith("(17)"))
    lines[i16], lines[i17] = lines[i17], lines[i16]
    table = generate("\n".join(lines) + "\n")
    assert len(table.resolutions) == 1
    assert table.resolutions[0]["chosen"].startswith("s")


def test_empty_program_accept_chain_states():
    # 空程序只经 r4 -> r2 -> r1 -> acc：沿 StatementList、Program、S 依次
    # 迁移的状态上，EOF 分别给出 r4、r2、r1 与 acc
    grammar = load_grammar(FULL_GRAMMAR)
    states, transitions = canonical_collection(grammar)
    table = generate(FULL_GRAMMAR)
    state_a = transitions[(0, "StatementList")]
    state_p = transitions[(0, "Program")]
    state_s = transitions[(0, "S")]
    assert table.action[0]["EOF"] == "r4"
    assert table.action[state_a]["EOF"] == "r2"
    assert table.action[state_p]["EOF"] == "r1"
    assert table.action[state_s]["EOF"] == "acc"
    assert any(item.number == 2 and item.dot == 1 for item in states[state_a])
    assert all(res["lookahead"] == "else" for res in table.resolutions)


def test_json_roundtrip_keeps_rule_numbers():
    table = generate(FULL_GRAMMAR)
    restored = slr_from_dict(json.loads(json.dumps(table_to_dict(table))))
    assert restored == table
    reduce_numbers = {
        int(action[1:])
        for row in table.action.values()
        for action in row.values()
        if action.startswith("r")
    }
    assert all(number in table.rules for number in reduce_numbers)
    assert 0 not in reduce_numbers
