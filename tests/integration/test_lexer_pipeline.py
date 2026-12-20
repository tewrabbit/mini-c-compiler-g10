"""核对完整规则下 DFA 化简前后的扫描结果。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from minic.common import DFA, CompileError, Diagnostic, Token
from minic.lexer import scan
from minic.lexer_gen.generator import _build_dfas

TESTS = Path(__file__).resolve().parents[1]
ROOT = TESTS.parent
FULL_RULES = (ROOT / "specs" / "mini-c.lex").read_text(encoding="utf-8")
BEFORE, AFTER = _build_dfas(FULL_RULES)
TABLES: tuple[tuple[str, DFA], ...] = (("化简前", BEFORE), ("化简后", AFTER))


def compare_tokens(case_id: str, before: list[Token], after: list[Token]) -> None:
    for index in range(min(len(before), len(after))):
        if before[index] != after[index]:
            raise AssertionError(
                f"用例 {case_id} 第 {index} 个 Token 不同："
                f"化简前 {before[index]!r}，化简后 {after[index]!r}"
            )
    if len(before) != len(after):
        index = min(len(before), len(after))
        raise AssertionError(
            f"用例 {case_id} 从 Token 下标 {index} 起数量不同："
            f"化简前 {len(before)} 个，化简后 {len(after)} 个"
        )


def scan_both(case_id: str, source: str) -> tuple[list[Token], list[Token]]:
    before = scan(source, BEFORE)
    after = scan(source, AFTER)
    compare_tokens(case_id, before, after)
    return before, after


def diagnostics_both(case_id: str, source: str) -> tuple[Diagnostic, Diagnostic]:
    results: list[Diagnostic] = []
    for _, table in TABLES:
        with pytest.raises(CompileError) as caught:
            scan(source, table)
        results.append(caught.value.diagnostic)
    if results[0] != results[1]:
        raise AssertionError(
            f"用例 {case_id} 首条诊断不同：化简前 {results[0]!r}，化简后 {results[1]!r}"
        )
    return results[0], results[1]


def test_keywords_and_identifier_prefixes() -> None:
    source = (TESTS / "valid" / "keywords.mc").read_text(encoding="utf-8")
    before, after = scan_both("keywords", source)

    for tokens in (before, after):
        pairs = [(token["kind"], token["lexeme"]) for token in tokens]
        assert pairs.count(("int", "int")) == 3
        for name in ("intValue", "If", "_a2"):
            matches = [kind for kind, lexeme in pairs if lexeme == name]
            assert matches, name
            assert all(kind == "IDENT" for kind in matches), name
        assert pairs[-1] == ("EOF", "")


def test_relational_operators_and_prefixes() -> None:
    source = (TESTS / "valid" / "comparisons.mc").read_text(encoding="utf-8")
    before, after = scan_both("comparisons", source)

    for tokens in (before, after):
        operators = [
            token["kind"] for token in tokens if token["kind"] in {"<", ">", "==", "!=", "<=", ">="}
        ]
        assert operators == ["<", ">", "==", "!=", "<=", ">="]
        assert not any(token["kind"] == "=" for token in tokens)

    operator_source = "= == < <= > >= !="
    before, after = scan_both("operators", operator_source)
    expected = ["=", "==", "<", "<=", ">", ">=", "!="]
    for tokens in (before, after):
        assert [token["kind"] for token in tokens[:-1]] == expected
        assert [token["lexeme"] for token in tokens[:-1]] == expected
        assert tokens[-1]["kind"] == "EOF"


def test_smoke_matches_reference_tokens() -> None:
    source = (TESTS / "valid" / "smoke.mc").read_text(encoding="utf-8")
    expected = json.loads(
        (TESTS / "fixtures" / "smoke" / "tokens.json").read_text(encoding="utf-8")
    )
    assert len(expected) == 15

    before, after = scan_both("smoke", source)
    assert before == expected
    assert after == expected


def test_comma_and_whitespace_are_read_with_both_tables() -> None:
    before, after = scan_both("comma", "int a,b;")
    for tokens in (before, after):
        assert [(token["kind"], token["lexeme"]) for token in tokens] == [
            ("int", "int"),
            ("IDENT", "a"),
            (",", ","),
            ("IDENT", "b"),
            (";", ";"),
            ("EOF", ""),
        ]

    source = (TESTS / "valid" / "whitespace.mc").read_text(encoding="utf-8")
    assert source == "\n"
    before, after = scan_both("whitespace", source)
    expected = [{"kind": "EOF", "lexeme": "", "line": 2, "column": 1}]
    assert before == expected
    assert after == expected


@pytest.mark.parametrize(
    ("case_id", "path", "line", "column", "found"),
    [
        ("illegal", TESTS / "invalid" / "illegal.mc", 2, 7, "@"),
        ("bang", TESTS / "invalid" / "bang.mc", 1, 9, "!"),
    ],
)
def test_invalid_character_has_same_diagnostic(
    case_id: str, path: Path, line: int, column: int, found: str
) -> None:
    source = path.read_text(encoding="utf-8")
    before, after = diagnostics_both(case_id, source)

    for diagnostic in (before, after):
        assert diagnostic["stage"] == "lex"
        assert (diagnostic["line"], diagnostic["column"]) == (line, column)
        assert diagnostic["found"] == found
