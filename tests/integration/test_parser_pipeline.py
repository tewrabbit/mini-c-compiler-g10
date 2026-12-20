"""从真实 DFA、扫描器、SLR 表到 CST 的端到端核对（T11）。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from minic import lexer_gen, parser_gen
from minic.common import CompileError
from minic.lexer import scan
from minic.parser import parse

ROOT = Path(__file__).resolve().parents[2]
TESTS_DIR = ROOT / "tests"
SPECS = ROOT / "specs"

CASES = json.loads((TESTS_DIR / "cases.json").read_text(encoding="utf-8"))


def _records(stage: str) -> list[dict[str, Any]]:
    return [record for record in CASES if record["expect"]["stage"] == stage]


def _source(record: dict[str, Any]) -> str:
    return (TESTS_DIR / record["file"]).read_text(encoding="utf-8")


def _cst(record: dict[str, Any], tables: tuple[Any, Any]) -> dict[str, Any]:
    dfa, slr = tables
    return parse(scan(_source(record), dfa), slr)


def _rules(node: dict[str, Any], acc: set[int]) -> None:
    acc.add(node["rule"])
    for child in node["children"]:
        if "token" not in child:
            _rules(child, acc)


def _leaves(node: dict[str, Any], acc: list[int]) -> None:
    for child in node["children"]:
        if "token" in child:
            acc.append(child["token"])
        else:
            _leaves(child, acc)


def _first_hit_map(tables: tuple[Any, Any]) -> dict[int, str]:
    """按用例顺序记录每条产生式首次命中的用例编号。"""
    first_hit: dict[int, str] = {}
    for record in _records("ok"):
        rules: set[int] = set()
        _rules(_cst(record, tables), rules)
        for rule in rules:
            first_hit.setdefault(rule, record["id"])
    return first_hit


@pytest.fixture(scope="module")
def tables() -> tuple[Any, Any]:
    dfa = lexer_gen.generate((SPECS / "mini-c.lex").read_text(encoding="utf-8"))
    slr = parser_gen.generate((SPECS / "mini-c.cfg").read_text(encoding="utf-8"))
    return dfa, slr


# 各反例首错时的当前类别与允许的下一类别，按用例编号登记。
_PARSE_EXPECTED: dict[str, dict[str, object]] = {
    "chain": {"found": "<", "expected": [")", "+", "-", ";"]},
    "comma": {"found": ",", "expected": [";", "="]},
    "semicolon": {
        "found": "write",
        "expected": ["!=", ")", "*", "+", "-", "/", ";", "<", "<=", "==", ">", ">="],
    },
    "paren": {"found": ";", "expected": [")"]},
    "missing_brace": {"found": "EOF", "expected": ["}"]},
    "orphan_else": {
        "found": "else",
        "expected": ["EOF", "IDENT", "if", "int", "read", "while", "write", "{", "}"],
    },
    "unary": {"found": "-", "expected": ["(", "IDENT", "NUMBER"]},
}


@pytest.mark.parametrize("record", _records("ok"), ids=[r["id"] for r in _records("ok")])
def test_valid_case_parses_to_cst(record: dict[str, Any], tables: tuple[Any, Any]) -> None:
    dfa, slr = tables
    tokens = scan(_source(record), dfa)
    cst = parse(tokens, slr)
    assert cst["rule"] == 1
    leaves: list[int] = []
    _leaves(cst, leaves)
    assert leaves == list(range(len(tokens) - 1))


def test_rule_union_covers_all_thirty_seven(tables: tuple[Any, Any]) -> None:
    first_hit = _first_hit_map(tables)
    assert set(first_hit) == set(range(1, 38))


def test_smoke_cst_matches_fixture(tables: tuple[Any, Any]) -> None:
    record = next(r for r in CASES if r["id"] == "smoke")
    expected = json.loads(
        (TESTS_DIR / "fixtures" / "smoke" / "cst.json").read_text(encoding="utf-8")
    )
    assert _cst(record, tables) == expected


def test_whitespace_program_keeps_only_program_rules(tables: tuple[Any, Any]) -> None:
    record = next(r for r in CASES if r["id"] == "whitespace")
    cst = _cst(record, tables)
    rules: set[int] = set()
    _rules(cst, rules)
    assert rules == {1, 2, 4}
    leaves: list[int] = []
    _leaves(cst, leaves)
    assert leaves == []


def test_nearest_else_belongs_to_inner_if(tables: tuple[Any, Any]) -> None:
    record = next(r for r in CASES if r["id"] == "nearest_else")
    cst = _cst(record, tables)

    def find(node: dict[str, Any], rule: int) -> Iterator[dict[str, Any]]:
        if node["rule"] == rule:
            yield node
        for child in node["children"]:
            if "token" not in child:
                yield from find(child, rule)

    outer = next(find(cst, 16))
    inner = next(find(cst, 17))
    inner_tokens = [
        child["token"] for child in inner["children"] if "token" in child
    ]
    tokens = scan(_source(record), tables[0])
    else_index = next(
        i for i, token in enumerate(tokens) if token["lexeme"] == "else"
    )
    assert else_index in inner_tokens
    outer_tokens = [
        child["token"] for child in outer["children"] if "token" in child
    ]
    assert else_index not in outer_tokens


@pytest.mark.parametrize("record", _records("parse"), ids=[r["id"] for r in _records("parse")])
def test_parse_invalid_reports_first_error(
    record: dict[str, Any], tables: tuple[Any, Any]
) -> None:
    dfa, slr = tables
    tokens = scan(_source(record), dfa)
    with pytest.raises(CompileError) as excinfo:
        parse(tokens, slr)
    diagnostic = excinfo.value.diagnostic
    expect = record["expect"]
    assert diagnostic["stage"] == "parse"
    assert diagnostic["line"] == expect["line"]
    assert diagnostic["column"] == expect["column"]

    wanted = _PARSE_EXPECTED[record["id"]]
    assert diagnostic["found"] == wanted["found"]
    assert diagnostic["expected"] == wanted["expected"]


@pytest.mark.parametrize("record", _records("lex"), ids=[r["id"] for r in _records("lex")])
def test_lex_invalid_stopped_by_scanner(
    record: dict[str, Any], tables: tuple[Any, Any]
) -> None:
    dfa, _ = tables
    with pytest.raises(CompileError) as excinfo:
        scan(_source(record), dfa)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "lex"
    assert diagnostic["line"] == record["expect"]["line"]
    assert diagnostic["column"] == record["expect"]["column"]
