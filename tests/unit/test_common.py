"""核对各模块交换的记录、分析表和诊断。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from minic import common

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def read_fixture(group: str, name: str) -> Any:
    return json.loads((FIXTURES / group / f"{name}.json").read_text(encoding="utf-8"))


def walk(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def test_smoke_cst_links_to_tokens_and_keeps_empty_reductions() -> None:
    tokens = read_fixture("smoke", "tokens")
    assert all(t.keys() == common.Token.__required_keys__ for t in tokens)

    indices = []
    empty = []
    for node in walk(read_fixture("smoke", "cst")):
        if "token" in node:
            assert node.keys() == common.Leaf.__required_keys__
            indices.append(node["token"])
        else:
            assert node.keys() == common.CST.__required_keys__
            if not node["children"]:
                empty.append(node)

    assert indices == list(range(14))
    assert tokens[indices[0]] == {"kind": "int", "lexeme": "int", "line": 1, "column": 1}
    assert tokens[-1]["kind"] == "EOF"
    assert empty == [{"rule": 4, "children": []}]


def test_smoke_ast_and_quads_preserve_zero_and_null() -> None:
    tree = read_fixture("smoke", "ast")
    assert all(node.keys() == common.AST.__required_keys__ for node in walk(tree))
    assert tree["at"] == 0 and tree["value"] is None
    tokens = read_fixture("smoke", "tokens")
    operators = [tokens[n["at"]]["lexeme"] for n in walk(tree) if n["kind"] == "Binary"]
    assert operators == ["+", "*"]

    quads = read_fixture("smoke", "ir")
    assert all(q.keys() == common.Quad.__required_keys__ for q in quads)
    assert quads[-1] == {"op": "write", "arg1": "x", "arg2": None, "result": None}


def test_compile_error_exposes_the_original_diagnostic() -> None:
    diagnostic = common.Diagnostic(
        stage="lex", line=2, column=7, found="@", expected=[], message="无法识别字符 @"
    )
    with pytest.raises(common.CompileError) as error:
        raise common.CompileError(diagnostic)

    assert str(error.value) == "无法识别字符 @"
    assert error.value.diagnostic == {
        "stage": "lex",
        "line": 2,
        "column": 7,
        "found": "@",
        "expected": [],
        "message": "无法识别字符 @",
    }


def test_dfa_round_trip_preserves_transitions_and_accepting_classes() -> None:
    data = read_fixture("micro", "dfa")
    dfa = common.dfa_from_dict(data)
    assert isinstance(dfa, common.DFA)
    assert dfa.edges[0]["i"] == 1
    state = dfa.start
    for char in "int":
        state = dfa.edges[state][char]
    assert dfa.accept[state] == "int"
    assert dfa.accept[dfa.edges[state]["x"]] == "IDENT"
    assert dfa.accept[dfa.edges[0]["\n"]] in dfa.skip

    encoded = common.table_to_dict(dfa)
    assert encoded == read_fixture("micro", "dfa")
    assert common.dfa_from_dict(json.loads(json.dumps(encoded))) == dfa


def test_slr_round_trip_preserves_numbered_rules_and_actions() -> None:
    slr = common.slr_from_dict(read_fixture("micro", "slr"))
    assert isinstance(slr, common.SLRTable)
    assert slr.action[3]["EOF"] == "r1"
    assert slr.rules[1] == {"lhs": "S", "rhs": ["int", "IDENT", ";"]}
    assert slr.goto[0]["S"] == 4
    assert slr.action[4]["EOF"] == "acc"

    encoded = common.table_to_dict(slr)
    assert encoded == read_fixture("micro", "slr")
    assert common.slr_from_dict(json.loads(json.dumps(encoded))) == slr


def test_digit_characters_are_not_state_numbers() -> None:
    dfa = common.DFA(start=0, edges={0: {"0": 12}}, accept={12: "NUMBER"}, skip=[])
    data = common.table_to_dict(dfa)
    assert data["edges"] == {"0": {"0": 12}}
    assert common.dfa_from_dict(data).edges[0]["0"] == 12


def test_slr_keeps_empty_rhs_and_conflict_decisions() -> None:
    decision = common.Resolution(
        state=8, lookahead="else", candidates=["r16", "s9"], chosen="s9", reason="移进"
    )
    slr = common.SLRTable(
        start=0,
        rules={4: common.Rule(lhs="StatementList", rhs=[])},
        action={0: {"0": "r4"}, 8: {"else": "s9"}},
        goto={0: {"StatementList": 8}},
        resolutions=[decision],
    )
    data = common.table_to_dict(slr)
    assert data["rules"] == {"4": {"lhs": "StatementList", "rhs": []}}
    assert data["action"]["0"]["0"] == "r4"
    assert data["resolutions"][0]["state"] == 8
    assert common.slr_from_dict(data) == slr


def test_table_edits_do_not_change_the_source_or_a_previous_export() -> None:
    data = read_fixture("micro", "slr")
    table = common.slr_from_dict(data)
    snapshot = common.table_to_dict(table)
    table.rules[1]["rhs"].clear()
    table.action[0]["int"] = "s8"
    table.resolutions.append(
        common.Resolution(state=0, lookahead="int", candidates=["s8"], chosen="s8", reason="")
    )
    assert data == snapshot == read_fixture("micro", "slr")


@pytest.mark.parametrize("key", ["x", "00", "-1", "1_0"])
def test_invalid_state_key_is_reported_without_a_source_position(key: str) -> None:
    data = read_fixture("micro", "dfa")
    data["edges"][key] = {"x": 0}
    with pytest.raises(common.CompileError) as error:
        common.dfa_from_dict(data)

    diagnostic = error.value.diagnostic
    assert diagnostic["stage"] == "load"
    assert diagnostic["line"] is None and diagnostic["column"] is None
    assert diagnostic["found"] is None and diagnostic["expected"] == []
    assert "edges" in diagnostic["message"] and key in diagnostic["message"]


@pytest.mark.parametrize(
    ("field", "invalid"), [("start", False), ("rules", []), ("resolutions", {}), ("goto", None)]
)
def test_malformed_slr_field_is_named_in_the_diagnostic(field: str, invalid: object) -> None:
    data = read_fixture("micro", "slr")
    data[field] = invalid
    with pytest.raises(common.CompileError, match=field):
        common.slr_from_dict(data)


def test_missing_table_field_is_reported_at_load_time() -> None:
    data = read_fixture("micro", "dfa")
    del data["skip"]
    with pytest.raises(common.CompileError, match="skip"):
        common.dfa_from_dict(data)


def test_non_object_input_is_a_load_error() -> None:
    with pytest.raises(common.CompileError) as error:
        common.dfa_from_dict(json.loads("[]"))
    assert error.value.diagnostic["stage"] == "load"


def test_unexpected_field_cannot_disappear_in_a_round_trip() -> None:
    data = read_fixture("micro", "slr")
    data["actions"] = {}
    with pytest.raises(common.CompileError, match="actions"):
        common.slr_from_dict(data)
