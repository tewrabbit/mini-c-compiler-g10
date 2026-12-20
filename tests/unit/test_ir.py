from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from minic.ir import emit, format_text

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def read_fixture(group: str, name: str) -> Any:
    return json.loads((FIXTURES / group / f"{name}.json").read_text(encoding="utf-8"))


def node(kind: str, value: str | None, *children: Any) -> dict[str, Any]:
    return {"kind": kind, "value": value, "at": 0, "children": list(children)}


def number(value: str) -> dict[str, Any]:
    return node("Number", value)


def identifier(name: str) -> dict[str, Any]:
    return node("Identifier", name)


def binary(op: str, left: Any, right: Any) -> dict[str, Any]:
    return node("Binary", op, left, right)


def write(expression: Any) -> dict[str, Any]:
    return node("Write", None, expression)


def assign(name: str, expression: Any) -> dict[str, Any]:
    return node("Assign", name, expression)


def var_decl(name: str, expression: Any = None) -> dict[str, Any]:
    children = [] if expression is None else [expression]
    return node("VarDecl", name, *children)


def program(*statements: Any) -> dict[str, Any]:
    return node("Program", None, *statements)


def test_smoke_quads_and_text() -> None:
    tree = read_fixture("smoke", "ast")
    quads = read_fixture("smoke", "ir")
    text = (FIXTURES / "smoke" / "ir.txt").read_text(encoding="utf-8")

    assert emit(tree) == quads
    assert format_text(quads) == text


def test_empty_program() -> None:
    assert emit(program()) == []
    assert format_text([]) == ""


def test_declarations_and_assignment() -> None:
    tree = program(
        var_decl("x"),
        var_decl("y", number("1")),
        assign("z", identifier("y")),
    )

    assert emit(tree) == [
        {"op": "=", "arg1": "1", "arg2": None, "result": "y"},
        {"op": "=", "arg1": "y", "arg2": None, "result": "z"},
    ]


def test_subtraction_order() -> None:
    tree = program(write(binary("-", binary("-", number("8"), number("3")), number("2"))))

    assert emit(tree) == [
        {"op": "-", "arg1": "8", "arg2": "3", "result": "%t1"},
        {"op": "-", "arg1": "%t1", "arg2": "2", "result": "%t2"},
        {"op": "write", "arg1": "%t2", "arg2": None, "result": None},
    ]


def test_long_left_associative_sum() -> None:
    expr = number("1")
    for _ in range(1199):
        expr = binary("+", expr, number("1"))

    quads = emit(program(write(expr)))

    assert len(quads) == 1200
    assert quads[0] == {"op": "+", "arg1": "1", "arg2": "1", "result": "%t1"}
    assert quads[-2] == {"op": "+", "arg1": "%t1198", "arg2": "1", "result": "%t1199"}
    assert quads[-1] == {"op": "write", "arg1": "%t1199", "arg2": None, "result": None}


def test_parenthesized_addition_before_multiplication() -> None:
    tree = program(write(binary("*", binary("+", number("2"), number("3")), number("4"))))

    assert emit(tree) == [
        {"op": "+", "arg1": "2", "arg2": "3", "result": "%t1"},
        {"op": "*", "arg1": "%t1", "arg2": "4", "result": "%t2"},
        {"op": "write", "arg1": "%t2", "arg2": None, "result": None},
    ]


def test_comparison_result_uses_a_temp() -> None:
    quads = emit(program(write(binary("<=", identifier("a"), identifier("b")))))

    assert quads == [
        {"op": "<=", "arg1": "a", "arg2": "b", "result": "%t1"},
        {"op": "write", "arg1": "%t1", "arg2": None, "result": None},
    ]
    assert format_text(quads) == "%t1 = a <= b\nwrite %t1\n"


def test_emit_is_repeatable_and_keeps_the_tree() -> None:
    tree = read_fixture("smoke", "ast")
    snapshot = copy.deepcopy(tree)

    first = emit(tree)
    second = emit(tree)

    assert first == second == read_fixture("smoke", "ir")
    assert tree == snapshot


def test_format_only_needs_quads() -> None:
    quads = [
        {"op": "+", "arg1": "a", "arg2": "b", "result": "%t1"},
        {"op": "=", "arg1": "%t1", "arg2": None, "result": "x"},
        {"op": "write", "arg1": "x", "arg2": None, "result": None},
    ]

    assert format_text(quads) == "%t1 = a + b\nx = %t1\nwrite x\n"
