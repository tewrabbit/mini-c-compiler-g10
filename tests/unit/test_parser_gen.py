"""文法读取与可空、FIRST、FOLLOW 集合计算的单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from minic.common import CompileError
from minic.parser_gen.grammar import load_grammar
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
