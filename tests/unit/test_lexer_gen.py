"""从规则文件到 NFA，检查完整输入命中的全部规则。"""

from __future__ import annotations

from pathlib import Path

import pytest

from minic.common import CompileError
from minic.lexer_gen import NFA, LexRule, build_nfa, parse_rules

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
