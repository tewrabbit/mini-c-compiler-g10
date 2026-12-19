"""核对按 DFA 最长匹配的扫描器。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from minic import common
from minic.lexer import scan

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def load_dfa() -> common.DFA:
    data = json.loads((FIXTURES / "micro" / "dfa.json").read_text(encoding="utf-8"))
    return common.dfa_from_dict(data)


def tab_aware_dfa() -> common.DFA:
    data = json.loads((FIXTURES / "micro" / "dfa.json").read_text(encoding="utf-8"))
    data["edges"]["0"]["\t"] = 5
    data["edges"]["5"]["\t"] = 5
    return common.dfa_from_dict(data)


def test_micro_source_positions_with_and_without_final_newline() -> None:
    source = (FIXTURES / "micro" / "source.mc").read_text(encoding="utf-8")
    dfa = load_dfa()
    expected = json.loads((FIXTURES / "micro" / "tokens.json").read_text(encoding="utf-8"))

    assert scan(source, dfa) == expected
    assert scan(source.removesuffix("\n"), dfa) == [
        {"kind": "int", "lexeme": "int", "line": 1, "column": 1},
        {"kind": "IDENT", "lexeme": "x", "line": 1, "column": 5},
        {"kind": ";", "lexeme": ";", "line": 1, "column": 6},
        {"kind": "EOF", "lexeme": "", "line": 1, "column": 7},
    ]


def test_longest_match_extends_identifier_beyond_keyword() -> None:
    assert scan("intx", load_dfa()) == [
        {"kind": "IDENT", "lexeme": "intx", "line": 1, "column": 1},
        {"kind": "EOF", "lexeme": "", "line": 1, "column": 5},
    ]


def test_empty_source_only_yields_eof() -> None:
    assert scan("", load_dfa()) == [{"kind": "EOF", "lexeme": "", "line": 1, "column": 1}]


def fallback_dfa() -> common.DFA:
    return common.DFA(
        start=0,
        edges={0: {"a": 1, "b": 4, "c": 5}, 1: {"b": 2}, 2: {"c": 3}},
        accept={1: "a", 3: "abc", 4: "b"},
        skip=[],
    )


def test_scanner_falls_back_to_the_last_accepting_prefix() -> None:
    assert scan("ab", fallback_dfa()) == [
        {"kind": "a", "lexeme": "a", "line": 1, "column": 1},
        {"kind": "b", "lexeme": "b", "line": 1, "column": 2},
        {"kind": "EOF", "lexeme": "", "line": 1, "column": 3},
    ]


def test_scanner_prefers_the_longest_accepting_prefix() -> None:
    assert scan("abc", fallback_dfa()) == [
        {"kind": "abc", "lexeme": "abc", "line": 1, "column": 1},
        {"kind": "EOF", "lexeme": "", "line": 1, "column": 4},
    ]


def test_scanner_reports_the_start_when_no_prefix_is_accepted() -> None:
    with pytest.raises(common.CompileError) as error:
        scan("cx", fallback_dfa())

    diagnostic = error.value.diagnostic
    assert diagnostic["stage"] == "lex"
    assert diagnostic["line"] == 1 and diagnostic["column"] == 1


def test_tab_counts_one_column_and_crlf_is_normalized() -> None:
    assert scan("int\r\n\tx;", tab_aware_dfa()) == [
        {"kind": "int", "lexeme": "int", "line": 1, "column": 1},
        {"kind": "IDENT", "lexeme": "x", "line": 2, "column": 2},
        {"kind": ";", "lexeme": ";", "line": 2, "column": 3},
        {"kind": "EOF", "lexeme": "", "line": 2, "column": 4},
    ]


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_every_line_ending_advances_to_the_next_line(ending: str) -> None:
    tokens = scan(f"int x;{ending}", load_dfa())
    assert tokens[-1] == {"kind": "EOF", "lexeme": "", "line": 2, "column": 1}


def test_unmatched_character_is_reported_at_the_token_start() -> None:
    with pytest.raises(common.CompileError) as error:
        scan("x@", load_dfa())

    assert error.value.diagnostic == {
        "stage": "lex",
        "line": 1,
        "column": 2,
        "found": "@",
        "expected": [],
        "message": "无法识别字符 @",
    }
