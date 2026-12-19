"""检查 NFA 候选、DFA 的同长优先级和化简前后的转移行为。"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

import pytest

from minic import lexer_gen
from minic.common import DFA, CompileError, dfa_from_dict, table_to_dict
from minic.lexer_gen import NFA, LexRule, build_nfa, parse_rules
from minic.lexer_gen.dfa import minimize
from minic.lexer_gen.generator import _build_dfas

ROOT = Path(__file__).resolve().parents[2]
FULL = (ROOT / "specs/mini-c.lex").read_text(encoding="utf-8")
MICRO = (ROOT / "tests/fixtures/micro/rules.lex").read_text(encoding="utf-8")


def test_mini_c_rule_order_and_modes() -> None:
    parsed = list(parse_rules(FULL))
    assert [rule.mode for rule in parsed] == ["skip"] + ["keep"] * 25
    assert [rule.priority for rule in parsed] == list(range(26))
    assert parsed[0].pattern == r"[ \t\r\n]+"
    assert (parsed[1].kind, parsed[1].line) == ("int", 6)


def test_fields_preserve_spaces_hash_and_source_positions() -> None:
    text = "  # title\r\n\r\n  WS\tskip  [ #]+\r\nHASH keep #"
    ws, marker = parse_rules(text)
    assert (ws.line, ws.column, ws.pattern) == (3, 12, "[ #]+")
    assert (marker.line, marker.priority, marker.pattern) == (4, 1, "#")


@pytest.mark.parametrize(
    ("text", "line", "column", "found"),
    [
        ("\n # empty", None, None, None),
        (" # header\n   X", 2, 5, None),
        ("X  keep", 1, 8, None),
        ("  X draw a", 1, 5, "draw"),
    ],
)
def test_bad_rule_fields(
    text: str, line: int | None, column: int | None, found: str | None
) -> None:
    with pytest.raises(CompileError) as caught:
        list(parse_rules(text))
    error = caught.value.diagnostic
    assert error["stage"] == "lexer_gen"
    assert (error["line"], error["column"], error["found"]) == (line, column, found)


def matches(machine: NFA, text: str) -> list[LexRule]:
    """逐字模拟，按声明顺序列出所有接收态，不裁决同长匹配。"""
    states = machine.epsilon_closure({machine.start})
    for char in text:
        states = machine.epsilon_closure(machine.move(states, char))
    return sorted(
        (machine.accept[s] for s in states if s in machine.accept),
        key=lambda rule: rule.priority,
    )


def kinds(machine: NFA, text: str) -> list[str]:
    return [rule.kind for rule in matches(machine, text)]


def test_micro_retains_both_candidates_until_determinization() -> None:
    machine = build_nfa(MICRO)
    assert len(machine.epsilon[machine.start]) == len(machine.accept) == 4
    assert kinds(machine, "") == []
    assert kinds(machine, "in") == ["IDENT"]
    assert [(r.kind, r.mode, r.priority) for r in matches(machine, "int")] == [
        ("int", "keep", 1),
        ("IDENT", "keep", 2),
    ]
    assert kinds(machine, "intx") == ["IDENT"]
    assert kinds(machine, "int;") == []
    assert [(r.kind, r.mode, r.priority) for r in matches(machine, " \n")] == [("WS", "skip", 0)]


def test_same_pattern_keeps_each_rules_mode_and_declaration_order() -> None:
    skip, keep = "SPACE skip [ ]+", "BLANK keep [ ]+"
    first = build_nfa(f"{skip}\n{keep}")
    second = build_nfa(f"{keep}\n{skip}")
    assert kinds(first, " ") == ["SPACE", "BLANK"]
    assert [(r.kind, r.mode) for r in matches(second, " ")] == [
        ("BLANK", "keep"),
        ("SPACE", "skip"),
    ]


def test_full_rules_cover_each_kind_and_literal_operator() -> None:
    machine = build_nfa(FULL)
    assert len(machine.accept) == 26
    for word in ("int", "if", "else", "while", "read", "write"):
        assert kinds(machine, word) == [word, "IDENT"]
    for symbol in "+ - * / == != <= >= < > = ; , ( ) { }".split():
        assert kinds(machine, symbol) == [symbol]
    for blank in (" ", "\n", "\t\r\n "):
        assert kinds(machine, blank) == ["WS"]
    for name in ("_", "_aZ09", "intValue", "INT"):
        assert kinds(machine, name) == ["IDENT"]
    assert kinds(machine, "011") == ["NUMBER"]
    for invalid in ("", "!", "@", "2x", "中文"):
        assert kinds(machine, invalid) == []


@pytest.mark.parametrize(
    ("pattern", "accepts", "rejects"),
    [
        ("a(b|c)+", ["ab", "acb"], ["a", "bc"]),
        ("ab|cd*", ["ab", "c", "cdd"], ["a", "abc", "abd", "d"]),
        ("1*0(0|1)*", ["0", "110", "0101"], ["", "111", "1012"]),
        ("(a|b)*abb(a|b)*", ["abb", "aabbb"], ["abab", "bba"]),
        ("(a*)*b", ["b", "aab"], ["", "a"]),
        (r"[a-cx-z_\-\]]+", ["a-x]", "_zy"], ["A", "d"]),
        (r"\|\[\]\\", ["|[]\\"], ["|[]"]),
    ],
)
def test_expression_language(pattern: str, accepts: list[str], rejects: list[str]) -> None:
    machine = build_nfa(f"X keep {pattern}")
    for text in accepts:
        assert kinds(machine, text) == ["X"], text
    for text in rejects:
        assert kinds(machine, text) == [], text


@pytest.mark.parametrize("mode", ["keep", "skip"])
@pytest.mark.parametrize("pattern", ["a*", "(a*)+", "a|b*", "(a*|b)*c*"])
def test_nullable_rule_stops_generation(mode: str, pattern: str) -> None:
    text = f"OK keep x\n\n # comment\n  BAD  {mode} {pattern}\nUNFINISHED"
    with pytest.raises(CompileError, match="空串") as caught:
        build_nfa(text)
    error = caught.value.diagnostic
    assert (error["stage"], error["line"], error["column"]) == ("lexer_gen", 4, 13)
    assert error["found"] is None


@pytest.mark.parametrize(
    ("pattern", "offset", "found"),
    [
        ("[a-z", 0, "["),
        ("a[]", 2, "]"),
        ("[z-a]", 2, "-"),
        ("x]", 1, "]"),
        ("(ab", 0, "("),
        ("a(", 1, "("),
        ("a)", 1, ")"),
        ("()", 1, ")"),
        ("a||b", 2, "|"),
        ("a|", 2, None),
        ("*a", 0, "*"),
        ("a\\", 1, "\\"),
        (r"\q", 1, "q"),
    ],
)
def test_malformed_pattern_points_into_original_line(
    pattern: str, offset: int, found: str | None
) -> None:
    text = f"OK keep x\n  # comment\n\n  BAD  keep {pattern}\nUNFINISHED"
    with pytest.raises(CompileError) as caught:
        build_nfa(text)
    error = caught.value.diagnostic
    assert error["stage"] == "lexer_gen"
    assert (error["line"], error["column"], error["found"]) == (4, 13 + offset, found)


def walk(dfa: DFA, word: str) -> int | None:
    state = dfa.start
    for char in word:
        row = dfa.edges.get(state, {})
        if char not in row:
            return None
        state = row[char]
    return state


def output(dfa: DFA, word: str) -> str | None:
    state = walk(dfa, word)
    return None if state is None else dfa.accept.get(state)


def assert_equivalent(left: DFA, right: DFA) -> None:
    """同步遍历两张表，核对所有可达前缀的类别、跳过行为和缺边。"""
    todo = deque([(left.start, right.start)])
    seen: set[tuple[int, int]] = set()
    while todo:
        a, b = todo.popleft()
        if (a, b) in seen:
            continue
        seen.add((a, b))
        kind = left.accept.get(a)
        assert kind == right.accept.get(b)
        if kind is not None:
            assert (kind in left.skip) == (kind in right.skip)
        first, second = left.edges.get(a, {}), right.edges.get(b, {})
        assert first.keys() == second.keys()
        todo.extend((first[c], second[c]) for c in first)


def test_keyword_priority_does_not_stop_longer_matches() -> None:
    table = lexer_gen.generate(MICRO)
    assert [output(table, w) for w in ("i", "in", "int", "intx")] == [
        "IDENT",
        "IDENT",
        "int",
        "IDENT",
    ]
    ws, keyword, ident, semi = MICRO.splitlines()
    swapped = lexer_gen.generate("\n".join([ws, ident, keyword, semi]))
    assert output(swapped, "int") == "IDENT"
    assert output(swapped, "intx") == "IDENT"
    reference = (ROOT / "tests/fixtures/micro/dfa.json").read_text(encoding="utf-8")
    assert_equivalent(table, dfa_from_dict(json.loads(reference)))


def test_full_dfa_preserves_operator_prefixes_and_skip() -> None:
    table = lexer_gen.generate(FULL)
    assert table.start not in table.accept
    assert table.skip == ["WS"]
    assert output(table, "\n \t") == "WS"
    for word in ("=", "==", "<", "<=", ">", ">=", "!="):
        assert output(table, word) == word
    assert walk(table, "!") is not None
    assert output(table, "!") is None
    assert walk(table, "!x") is None
    assert output(table, "int") == "int"
    assert output(table, "intValue") == "IDENT"
    assert output(table, "007") == "NUMBER"
    assert dfa_from_dict(json.loads(json.dumps(table_to_dict(table)))) == table


def test_minimal_pair_has_one_shared_accepting_state_and_no_sink() -> None:
    before, table = _build_dfas("PAIR keep ab|ac")
    assert len(before.edges) == 4
    assert table.start == 0
    assert table.edges == {0: {"a": 1}, 1: {"b": 2, "c": 2}, 2: {}}
    assert table.accept == {2: "PAIR"}
    assert walk(table, "aa") is None


def test_refinement_propagates_distinctions_back_to_earlier_states() -> None:
    table = lexer_gen.generate("X keep axxy|bxxz|cxxy")
    assert walk(table, "a") == walk(table, "c") != walk(table, "b")
    assert output(table, "cxxy") == "X"
    assert walk(table, "cxxz") is None
    assert output(table, "bxxz") == "X"


def test_slide_103_competing_rules_keep_the_next_transition() -> None:
    table = lexer_gen.generate("A keep a\nABB keep abb\nRUN keep a*bb*")
    assert [output(table, w) for w in ("a", "ab", "abb", "abbb")] == ["A", "RUN", "ABB", "RUN"]


@pytest.mark.parametrize("text", [MICRO, FULL, "PAIR keep ab|ac", "X keep (a*)*b"])
def test_minimized_dfa_preserves_every_reachable_prefix(text: str) -> None:
    before, after = _build_dfas(text)
    assert_equivalent(before, after)
    assert after == lexer_gen.generate(text)
    assert len(after.edges) <= len(before.edges)
    assert minimize(after) == after


def test_priority_resolves_shadowed_rules_before_deciding_skip() -> None:
    table = lexer_gen.generate("X keep a\nX skip a\nWS skip b\nWS skip c")
    assert output(table, "a") == "X"
    assert table.skip == ["WS"]
    assert output(table, "c") == "WS"


def test_one_kind_cannot_be_both_kept_and_skipped_in_the_table() -> None:
    with pytest.raises(CompileError) as caught:
        lexer_gen.generate("X keep a\n# comment\nX skip b")
    error = caught.value.diagnostic
    assert (error["stage"], error["line"], error["found"]) == ("lexer_gen", 3, "X")


def test_generate_preserves_rule_diagnostics() -> None:
    with pytest.raises(CompileError, match="空串") as caught:
        lexer_gen.generate("A keep a\nB skip b*")
    assert caught.value.diagnostic["line"] == 2


def test_minimize_accepts_sparse_tables_and_ignores_unreachable_states() -> None:
    # 与 micro 样表一样，无出边的终态可以省略整行。
    sparse = DFA(start=5, edges={5: {"a": 8}, 7: {"b": 7}}, accept={8: "A"}, skip=[])
    assert minimize(sparse) == DFA(start=0, edges={0: {"a": 1}, 1: {}}, accept={1: "A"}, skip=[])


def test_minimization_distinguishes_missing_edge_from_nonaccepting_target() -> None:
    table = lexer_gen.generate("X keep a|b|acde")
    assert output(table, "a") == output(table, "b") == "X"
    assert walk(table, "ac") is not None
    assert output(table, "ac") is None
    assert walk(table, "bc") is None
    assert output(table, "acde") == "X"
