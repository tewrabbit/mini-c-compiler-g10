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


def block(*statements: Any) -> dict[str, Any]:
    return node("Block", None, *statements)


def read(name: str) -> dict[str, Any]:
    return node("Read", name)


def if_statement(condition: Any, then_branch: Any, else_branch: Any = None) -> dict[str, Any]:
    children = [condition, then_branch]
    if else_branch is not None:
        children.append(else_branch)
    return node("If", None, *children)


def while_statement(condition: Any, body: Any) -> dict[str, Any]:
    return node("While", None, condition, body)


def demo_tree() -> dict[str, Any]:
    return program(
        var_decl("n"),
        var_decl("sum", number("0")),
        var_decl("i", number("1")),
        read("n"),
        while_statement(
            binary("<=", identifier("i"), identifier("n")),
            block(
                if_statement(
                    binary("==", identifier("i"), number("3")),
                    block(
                        assign(
                            "sum",
                            binary(
                                "+",
                                identifier("sum"),
                                binary("*", identifier("i"), number("2")),
                            ),
                        )
                    ),
                    block(assign("sum", binary("+", identifier("sum"), identifier("i")))),
                ),
                assign("i", binary("+", identifier("i"), number("1"))),
            ),
        ),
        write(identifier("sum")),
    )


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


def test_read_uses_result() -> None:
    quads = emit(program(read("x")))

    assert quads == [{"op": "read", "arg1": None, "arg2": None, "result": "x"}]
    assert format_text(quads) == "read x\n"


def test_if_without_else_has_one_exit() -> None:
    tree = program(if_statement(identifier("a"), block(write(identifier("b")))))

    assert emit(tree) == [
        {"op": "ifFalse", "arg1": "a", "arg2": None, "result": "@L1"},
        {"op": "write", "arg1": "b", "arg2": None, "result": None},
        {"op": "label", "arg1": None, "arg2": None, "result": "@L1"},
    ]


def test_empty_while_jumps_to_condition_before_exit() -> None:
    tree = program(while_statement(binary("<=", identifier("i"), number("2")), block()))

    assert emit(tree) == [
        {"op": "label", "arg1": None, "arg2": None, "result": "@L1"},
        {"op": "<=", "arg1": "i", "arg2": "2", "result": "%t1"},
        {"op": "ifFalse", "arg1": "%t1", "arg2": None, "result": "@L2"},
        {"op": "goto", "arg1": None, "arg2": None, "result": "@L1"},
        {"op": "label", "arg1": None, "arg2": None, "result": "@L2"},
    ]


def test_nested_if_exits_stay_separate() -> None:
    inner = if_statement(identifier("b"), block(write(number("1"))))
    tree = program(if_statement(identifier("a"), block(inner)))

    quads = emit(tree)
    labels = [quad["result"] for quad in quads if quad["op"] == "label"]

    assert quads[0] == {"op": "ifFalse", "arg1": "a", "arg2": None, "result": "@L1"}
    assert quads[1] == {"op": "ifFalse", "arg1": "b", "arg2": None, "result": "@L2"}
    assert labels == ["@L2", "@L1"]
    assert len(labels) == len(set(labels))
    assert {quad["result"] for quad in quads if quad["op"] in ("goto", "ifFalse")} <= set(labels)


def test_demo_control_flow() -> None:
    quads = emit(demo_tree())
    text = (FIXTURES / "demo" / "ir.txt").read_text(encoding="utf-8")

    assert format_text(quads) == text
    assert len(quads) == 21
    labels = [quad["result"] for quad in quads if quad["op"] == "label"]
    assert labels == ["@L1", "@L3", "@L4", "@L2"]
    assert len(labels) == len(set(labels)) == 4
    assert {
        quad["result"] for quad in quads if quad["result"] and quad["result"].startswith("%t")
    } == {f"%t{index}" for index in range(1, 7)}

    read_index = next(index for index, quad in enumerate(quads) if quad["op"] == "read")
    assert quads[:read_index] == [
        {"op": "=", "arg1": "0", "arg2": None, "result": "sum"},
        {"op": "=", "arg1": "1", "arg2": None, "result": "i"},
    ]
    assert quads[3] == {"op": "label", "arg1": None, "arg2": None, "result": "@L1"}
    assert quads[4]["op"] == "<="
    assert quads[5] == {"op": "ifFalse", "arg1": "%t1", "arg2": None, "result": "@L2"}


def test_labels_restart_for_each_emit() -> None:
    tree = demo_tree()

    first = emit(tree)
    second = emit(tree)

    assert first == second
    assert first[3] == {"op": "label", "arg1": None, "arg2": None, "result": "@L1"}
