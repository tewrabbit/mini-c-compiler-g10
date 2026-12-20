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


def statement_list(*statements: Any) -> dict[str, Any]:
    result = node(4)
    for statement in reversed(statements):
        result = node(3, statement, result)
    return result


def program(*statements: Any) -> dict[str, Any]:
    return node(1, node(2, statement_list(*statements)))


def empty_program() -> dict[str, Any]:
    return program()


def block_statement(open_index: int, statements: list[Any], close_index: int) -> dict[str, Any]:
    return node(11, node(15, leaf(open_index), statement_list(*statements), leaf(close_index)))


def if_statement(
    if_index: int,
    condition: Any,
    close_paren_index: int,
    then_branch: Any,
    else_index: int | None = None,
    else_branch: Any = None,
) -> dict[str, Any]:
    children = [
        leaf(if_index),
        leaf(if_index + 1),
        condition,
        leaf(close_paren_index),
        then_branch,
    ]
    if else_branch is not None:
        children += [leaf(else_index), else_branch]
        return node(7, node(17, *children))
    return node(7, node(16, *children))


def while_statement(
    while_index: int, condition: Any, close_paren_index: int, body: Any
) -> dict[str, Any]:
    return node(
        8,
        node(
            18,
            leaf(while_index),
            leaf(while_index + 1),
            condition,
            leaf(close_paren_index),
            body,
        ),
    )


def read_statement(read_index: int, ident_index: int, close_paren_index: int) -> dict[str, Any]:
    return node(
        9,
        node(
            19,
            leaf(read_index),
            leaf(read_index + 1),
            leaf(ident_index),
            leaf(close_paren_index),
            leaf(close_paren_index + 1),
        ),
    )


def write_statement(expression: Any, close_index: int, write_index: int = 0) -> dict[str, Any]:
    return node(
        10,
        node(
            20,
            leaf(write_index),
            leaf(write_index + 1),
            expression,
            leaf(close_index),
            leaf(close_index + 1),
        ),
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


def identifier_factor(index: int) -> dict[str, Any]:
    return node(35, leaf(index))


def identifier_term(index: int) -> dict[str, Any]:
    return node(34, identifier_factor(index))


def identifier_add(index: int) -> dict[str, Any]:
    return node(31, identifier_term(index))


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


def test_nearest_else() -> None:
    tokens_data = tokens(
        [
            ("int", "int"),
            ("IDENT", "a"),
            ("=", "="),
            ("NUMBER", "1"),
            (";", ";"),
            ("if", "if"),
            ("(", "("),
            ("IDENT", "a"),
            (")", ")"),
            ("if", "if"),
            ("(", "("),
            ("IDENT", "a"),
            (">", ">"),
            ("NUMBER", "2"),
            (")", ")"),
            ("write", "write"),
            ("(", "("),
            ("NUMBER", "8"),
            (")", ")"),
            (";", ";"),
            ("else", "else"),
            ("write", "write"),
            ("(", "("),
            ("NUMBER", "9"),
            (")", ")"),
            (";", ";"),
        ]
    )
    declaration = node(
        5,
        node(
            13,
            leaf(0),
            leaf(1),
            leaf(2),
            expression_from_term(number_term(3)),
            leaf(4),
        ),
    )
    condition = node(21, node(23, identifier_add(11), leaf(12), number_add(13)))
    inner = if_statement(
        9,
        condition,
        14,
        write_statement(expression_from_term(number_term(17)), 18, 15),
        20,
        write_statement(expression_from_term(number_term(23)), 24, 21),
    )
    outer = if_statement(5, expression_from_term(identifier_term(7)), 8, inner)

    tree = build(program(declaration, outer), tokens_data)
    outer_if = tree["children"][1]

    assert outer_if["kind"] == "If"
    assert outer_if["at"] == 5
    assert len(outer_if["children"]) == 2
    condition_node, inner_if = outer_if["children"]
    assert condition_node["kind"] == "Identifier"
    assert condition_node["at"] == 7
    assert inner_if["kind"] == "If"
    assert inner_if["at"] == 9
    assert len(inner_if["children"]) == 3
    comparison, then_branch, else_branch = inner_if["children"]
    assert comparison["kind"] == "Binary"
    assert comparison["value"] == ">"
    assert comparison["at"] == 12
    assert then_branch["kind"] == "Write"
    assert then_branch["at"] == 15
    assert then_branch["children"][0]["value"] == "8"
    assert else_branch["kind"] == "Write"
    assert else_branch["at"] == 21
    assert else_branch["children"][0]["value"] == "9"


def test_blocks() -> None:
    tokens_data = tokens(
        [
            ("{", "{"),
            ("}", "}"),
            ("{", "{"),
            ("int", "int"),
            ("IDENT", "x"),
            (";", ";"),
            ("{", "{"),
            ("IDENT", "x"),
            ("=", "="),
            ("NUMBER", "1"),
            (";", ";"),
            ("}", "}"),
            ("write", "write"),
            ("(", "("),
            ("IDENT", "x"),
            (")", ")"),
            (";", ";"),
            ("}", "}"),
        ]
    )
    assignment = node(
        6,
        node(14, leaf(7), leaf(8), expression_from_term(number_term(9)), leaf(10)),
    )
    inner_block = block_statement(6, [assignment], 11)
    declaration = node(5, node(12, leaf(3), leaf(4), leaf(5)))
    write = write_statement(expression_from_term(identifier_term(14)), 15, 12)
    second_block = block_statement(2, [declaration, inner_block, write], 17)

    tree = build(program(block_statement(0, [], 1), second_block), tokens_data)

    assert [child["kind"] for child in tree["children"]] == ["Block", "Block"]
    empty_block, outer_block = tree["children"]
    assert empty_block == {"kind": "Block", "value": None, "at": 0, "children": []}
    assert outer_block["at"] == 2
    assert [child["kind"] for child in outer_block["children"]] == ["VarDecl", "Block", "Write"]
    nested_block = outer_block["children"][1]
    assert nested_block["at"] == 6
    assert nested_block["children"][0]["kind"] == "Assign"
    assert nested_block["children"][0]["at"] == 7
    assert nested_block["children"][0]["children"][0]["value"] == "1"


def test_while_body_is_read() -> None:
    tokens_data = tokens(
        [
            ("while", "while"),
            ("(", "("),
            ("IDENT", "x"),
            (")", ")"),
            ("read", "read"),
            ("(", "("),
            ("IDENT", "x"),
            (")", ")"),
            (";", ";"),
        ]
    )
    loop = while_statement(
        0,
        expression_from_term(identifier_term(2)),
        3,
        read_statement(4, 6, 7),
    )

    tree = build(program(loop), tokens_data)
    loop_node = tree["children"][0]

    assert loop_node["kind"] == "While"
    assert loop_node["at"] == 0
    assert len(loop_node["children"]) == 2
    condition, body = loop_node["children"]
    assert condition["kind"] == "Identifier"
    assert condition["at"] == 2
    assert body == {"kind": "Read", "value": "x", "at": 4, "children": []}


def test_if_with_empty_block() -> None:
    tokens_data = tokens(
        [
            ("if", "if"),
            ("(", "("),
            ("IDENT", "x"),
            (")", ")"),
            ("{", "{"),
            ("}", "}"),
        ]
    )
    branch = if_statement(
        0,
        expression_from_term(identifier_term(2)),
        3,
        block_statement(4, [], 5),
    )

    tree = build(program(branch), tokens_data)
    if_node = tree["children"][0]

    assert if_node["kind"] == "If"
    assert if_node["at"] == 0
    assert len(if_node["children"]) == 2
    assert if_node["children"][1] == {
        "kind": "Block",
        "value": None,
        "at": 4,
        "children": [],
    }
