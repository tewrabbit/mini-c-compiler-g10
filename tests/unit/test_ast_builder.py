from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from minic.ast_builder import build

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def read_fixture(group: str, name: str) -> Any:
    return json.loads((FIXTURES / group / f"{name}.json").read_text(encoding="utf-8"))


def leaf(index: int) -> dict[str, Any]:
    return {"token": index}


def node(rule: int, *children: Any) -> dict[str, Any]:
    return {"rule": rule, "children": list(children)}


def program(statement: Any) -> dict[str, Any]:
    return node(1, node(2, node(3, statement, node(4))))


def empty_program() -> dict[str, Any]:
    return node(1, node(2, node(4)))


def write_statement(expression: Any, close_index: int) -> dict[str, Any]:
    return node(
        10,
        node(20, leaf(0), leaf(1), expression, leaf(close_index), leaf(close_index + 1)),
    )


def tokens(spec: list[tuple[str, str]]) -> list[dict[str, Any]]:
    result = [{"kind": kind, "lexeme": lexeme, "line": 1, "column": 1} for kind, lexeme in spec]
    result.append({"kind": "EOF", "lexeme": "", "line": 1, "column": 1})
    return result


def number_factor(index: int) -> dict[str, Any]:
    return node(36, leaf(index))


def number_term(index: int) -> dict[str, Any]:
    return node(34, number_factor(index))


def number_add(index: int) -> dict[str, Any]:
    return node(31, number_term(index))


def expression_from_add(add: Any) -> dict[str, Any]:
    return node(21, node(28, add))


def expression_from_term(term: Any) -> dict[str, Any]:
    return node(21, node(28, node(31, term)))


def test_smoke_ast() -> None:
    tokens_data = read_fixture("smoke", "tokens")
    cst = read_fixture("smoke", "cst")
    expected = read_fixture("smoke", "ast")

    tree = build(cst, tokens_data)

    assert tree == expected
    declaration, write = tree["children"]
    assert declaration["kind"] == "VarDecl"
    assert declaration["at"] == 0
    assert declaration["children"][0]["at"] == 4
    assert declaration["children"][0]["children"][1]["at"] == 6
    assert write["kind"] == "Write"
    assert write["children"][0]["at"] == 11


def test_var_decl_without_initializer() -> None:
    tokens_data = tokens([("int", "int"), ("IDENT", "x"), (";", ";")])
    cst = program(node(5, node(12, leaf(0), leaf(1), leaf(2))))

    assert build(cst, tokens_data) == {
        "kind": "Program",
        "value": None,
        "at": 0,
        "children": [
            {"kind": "VarDecl", "value": "x", "at": 0, "children": []},
        ],
    }


def test_assign_keeps_number_text() -> None:
    tokens_data = tokens([("IDENT", "x"), ("=", "="), ("NUMBER", "007"), (";", ";")])
    expression = expression_from_term(number_term(2))
    statement = node(6, node(14, leaf(0), leaf(1), expression, leaf(3)))

    tree = build(program(statement), tokens_data)
    assignment = tree["children"][0]

    assert assignment["kind"] == "Assign"
    assert assignment["value"] == "x"
    assert assignment["at"] == 0
    assert assignment["children"] == [{"kind": "Number", "value": "007", "at": 2, "children": []}]


def test_empty_program() -> None:
    tokens_data = tokens([])

    tree = build(empty_program(), tokens_data)

    assert tree == {"kind": "Program", "value": None, "at": 0, "children": []}
    assert tokens_data[tree["at"]]["kind"] == "EOF"


def test_subtraction_is_left_associative() -> None:
    tokens_data = tokens(
        [
            ("write", "write"),
            ("(", "("),
            ("NUMBER", "8"),
            ("-", "-"),
            ("NUMBER", "3"),
            ("-", "-"),
            ("NUMBER", "2"),
            (")", ")"),
            (";", ";"),
        ]
    )
    inner = node(30, node(31, number_term(2)), leaf(3), number_term(4))
    outer = node(30, inner, leaf(5), number_term(6))
    statement = write_statement(expression_from_add(outer), 7)

    tree = build(program(statement), tokens_data)
    binary = tree["children"][0]["children"][0]

    assert binary["kind"] == "Binary"
    assert binary["value"] == "-"
    assert binary["at"] == 5
    assert binary["children"][0]["kind"] == "Binary"
    assert binary["children"][0]["value"] == "-"
    assert binary["children"][0]["at"] == 3
    assert binary["children"][1]["value"] == "2"


def test_parentheses_are_removed() -> None:
    tokens_data = tokens(
        [
            ("write", "write"),
            ("(", "("),
            ("(", "("),
            ("NUMBER", "2"),
            ("+", "+"),
            ("NUMBER", "3"),
            (")", ")"),
            ("*", "*"),
            ("NUMBER", "4"),
            (")", ")"),
            (";", ";"),
        ]
    )
    addition = node(29, node(31, number_term(3)), leaf(4), number_term(5))
    inner_expression = expression_from_add(addition)
    parenthesized = node(37, leaf(2), inner_expression, leaf(6))
    product = node(32, node(34, parenthesized), leaf(7), number_factor(8))
    statement = write_statement(expression_from_term(product), 9)

    tree = build(program(statement), tokens_data)
    product_node = tree["children"][0]["children"][0]

    assert product_node["kind"] == "Binary"
    assert product_node["value"] == "*"
    assert product_node["at"] == 7
    assert product_node["children"][0]["kind"] == "Binary"
    assert product_node["children"][0]["value"] == "+"
    assert product_node["children"][0]["at"] == 4
    assert product_node["children"][1]["value"] == "4"


@pytest.mark.parametrize(
    ("rule", "operator"),
    [(22, "<"), (23, ">"), (24, "=="), (25, "!="), (26, "<="), (27, ">=")],
)
def test_relation_rules(rule: int, operator: str) -> None:
    tokens_data = tokens(
        [
            ("write", "write"),
            ("(", "("),
            ("NUMBER", "1"),
            (operator, operator),
            ("NUMBER", "2"),
            (")", ")"),
            (";", ";"),
        ]
    )
    relation = node(rule, number_add(2), leaf(3), number_add(4))
    statement = write_statement(node(21, relation), 5)

    binary = build(program(statement), tokens_data)["children"][0]["children"][0]

    assert binary["kind"] == "Binary"
    assert binary["value"] == operator
    assert binary["at"] == 3
    assert [child["value"] for child in binary["children"]] == ["1", "2"]


@pytest.mark.parametrize(("rule", "operator"), [(29, "+"), (30, "-"), (32, "*"), (33, "/")])
def test_arithmetic_rules(rule: int, operator: str) -> None:
    tokens_data = tokens(
        [
            ("write", "write"),
            ("(", "("),
            ("NUMBER", "1"),
            (operator, operator),
            ("NUMBER", "2"),
            (")", ")"),
            (";", ";"),
        ]
    )
    if rule in (29, 30):
        binary = node(rule, number_add(2), leaf(3), number_term(4))
        expression = expression_from_add(binary)
    else:
        binary = node(rule, number_term(2), leaf(3), number_factor(4))
        expression = expression_from_term(binary)
    statement = write_statement(expression, 5)

    result = build(program(statement), tokens_data)["children"][0]["children"][0]

    assert result["kind"] == "Binary"
    assert result["value"] == operator
    assert result["at"] == 3
    assert [child["value"] for child in result["children"]] == ["1", "2"]
