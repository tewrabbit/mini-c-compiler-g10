from __future__ import annotations

import json
from itertools import zip_longest
from pathlib import Path
from typing import Any

import pytest

from minic import lexer_gen, parser_gen
from minic.ast_builder import build
from minic.ir import emit, format_text
from minic.lexer import scan
from minic.parser import parse

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"
SPECS = ROOT / "specs"
RELATIONS = ("<", ">", "==", "!=", "<=", ">=")


def _source(name: str) -> str:
    return (TESTS / "valid" / f"{name}.mc").read_text(encoding="utf-8")


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _translate(
    name: str, tables: tuple[Any, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]], str]:
    dfa, slr = tables
    tokens = scan(_source(name), dfa)
    tree = build(parse(tokens, slr), tokens)
    quads = emit(tree)
    return tokens, tree, quads, format_text(quads)


def _ast_difference(actual: Any, expected: Any, path: str = "Program") -> str | None:
    for field in ("kind", "value", "at"):
        if actual.get(field) != expected.get(field):
            return f"{path}.{field}: {actual.get(field)!r} != {expected.get(field)!r}"
    actual_children = actual.get("children", [])
    expected_children = expected.get("children", [])
    if len(actual_children) != len(expected_children):
        return f"{path}.children: {len(actual_children)} != {len(expected_children)}"
    for index, (left, right) in enumerate(zip(actual_children, expected_children)):
        difference = _ast_difference(left, right, f"{path}.children[{index}]")
        if difference:
            return difference
    return None


def _assert_quads(actual: list[dict[str, Any]], expected: list[dict[str, Any]]) -> None:
    for index, (left, right) in enumerate(zip(actual, expected), start=1):
        if left != right:
            pytest.fail(f"第 {index} 条指令不一致：{left!r} != {right!r}")
    if len(actual) != len(expected):
        pytest.fail(f"指令数量不一致：{len(actual)} != {len(expected)}")


def _assert_text(actual: str, expected: str) -> None:
    lines = zip_longest(actual.splitlines(), expected.splitlines())
    for index, (left, right) in enumerate(lines, start=1):
        if left != right:
            pytest.fail(f"第 {index} 行文本不一致：{left!r} != {right!r}")


def _assert_lexemes(tree: dict[str, Any], tokens: list[dict[str, Any]]) -> None:
    if tree["kind"] in ("Binary", "Identifier", "Number"):
        assert tokens[tree["at"]]["lexeme"] == tree["value"]
    for child in tree["children"]:
        _assert_lexemes(child, tokens)


def _apply(op: str, left: int, right: int) -> int:
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        return left // right
    if op == "<":
        return int(left < right)
    if op == ">":
        return int(left > right)
    if op == "==":
        return int(left == right)
    if op == "!=":
        return int(left != right)
    if op == "<=":
        return int(left <= right)
    if op == ">=":
        return int(left >= right)
    raise AssertionError(f"未知运算 {op}")


class _Machine:
    def __init__(self, quads: list[dict[str, Any]], inputs: list[int] | None = None) -> None:
        self.quads = quads
        self._inputs = iter(inputs or [])
        self.env: dict[str, int] = {}
        self.outputs: list[int] = []
        self.stores: dict[str, list[int]] = {}
        self.pc = 0

    def run(self) -> _Machine:
        labels = {
            quad["result"]: index for index, quad in enumerate(self.quads) if quad["op"] == "label"
        }
        steps = 0
        while self.pc < len(self.quads):
            quad = self.quads[self.pc]
            self.pc += 1
            steps += 1
            if steps > 10000:
                pytest.fail("IR 执行超过 10000 步")
            op = quad["op"]
            if op == "=":
                self._store(quad["result"], self._value(quad["arg1"]))
            elif op == "read":
                self._store(quad["result"], next(self._inputs))
            elif op == "write":
                self.outputs.append(self._value(quad["arg1"]))
            elif op == "label":
                continue
            elif op == "ifFalse":
                if self._value(quad["arg1"]) == 0:
                    self.pc = labels[quad["result"]]
            elif op == "goto":
                self.pc = labels[quad["result"]]
            else:
                self._store(
                    quad["result"],
                    _apply(op, self._value(quad["arg1"]), self._value(quad["arg2"])),
                )
        return self

    def _value(self, name: str | None) -> int:
        if name is None:
            raise AssertionError("缺少操作数")
        if name.isdigit():
            return int(name)
        return self.env[name]

    def _store(self, target: str | None, value: int) -> None:
        if target is None:
            raise AssertionError("缺少结果")
        self.env[target] = value
        self.stores.setdefault(target, []).append(value)


@pytest.fixture(scope="module")
def tables() -> tuple[Any, Any]:
    return (
        lexer_gen.generate((SPECS / "mini-c.lex").read_text(encoding="utf-8")),
        parser_gen.generate((SPECS / "mini-c.cfg").read_text(encoding="utf-8")),
    )


def test_smoke(tables: tuple[Any, Any]) -> None:
    tokens, tree, quads, text = _translate("smoke", tables)
    expected_ast = _json(TESTS / "fixtures/smoke/ast.json")
    expected_quads = _json(TESTS / "fixtures/smoke/ir.json")
    expected_text = (TESTS / "fixtures/smoke/ir.txt").read_text(encoding="utf-8")

    difference = _ast_difference(tree, expected_ast)
    assert difference is None, difference
    _assert_lexemes(tree, tokens)
    _assert_quads(quads, expected_quads)
    _assert_text(text, expected_text)


def test_associativity(tables: tuple[Any, Any]) -> None:
    tokens, tree, quads, _ = _translate("associativity", tables)
    _assert_lexemes(tree, tokens)
    writes = tree["children"]
    assert [node["kind"] for node in writes] == ["Write", "Write", "Write"]

    subtraction = writes[0]["children"][0]
    assert subtraction["kind"] == "Binary" and subtraction["value"] == "-"
    assert subtraction["children"][0]["kind"] == "Binary"
    assert subtraction["children"][0]["value"] == "-"
    assert [child["value"] for child in subtraction["children"][0]["children"]] == ["8", "3"]
    assert subtraction["children"][1]["value"] == "2"

    division = writes[1]["children"][0]
    assert division["kind"] == "Binary" and division["value"] == "/"
    assert division["children"][0]["kind"] == "Binary"
    assert division["children"][0]["value"] == "/"
    assert [child["value"] for child in division["children"][0]["children"]] == ["24", "4"]
    assert division["children"][1]["value"] == "2"

    product = writes[2]["children"][0]
    assert product["kind"] == "Binary" and product["value"] == "*"
    assert product["children"][0]["kind"] == "Binary"
    assert product["children"][0]["value"] == "+"
    assert [child["value"] for child in product["children"][0]["children"]] == ["2", "3"]
    assert product["children"][1]["value"] == "4"

    _assert_quads(
        quads,
        [
            {"op": "-", "arg1": "8", "arg2": "3", "result": "%t1"},
            {"op": "-", "arg1": "%t1", "arg2": "2", "result": "%t2"},
            {"op": "write", "arg1": "%t2", "arg2": None, "result": None},
            {"op": "/", "arg1": "24", "arg2": "4", "result": "%t3"},
            {"op": "/", "arg1": "%t3", "arg2": "2", "result": "%t4"},
            {"op": "write", "arg1": "%t4", "arg2": None, "result": None},
            {"op": "+", "arg1": "2", "arg2": "3", "result": "%t5"},
            {"op": "*", "arg1": "%t5", "arg2": "4", "result": "%t6"},
            {"op": "write", "arg1": "%t6", "arg2": None, "result": None},
        ],
    )
    assert _Machine(quads).run().outputs == [3, 3, 20]


def test_comparisons(tables: tuple[Any, Any]) -> None:
    tokens, tree, quads, _ = _translate("comparisons", tables)
    _assert_lexemes(tree, tokens)
    writes = tree["children"]
    assert len(writes) == 6
    assert [write["children"][0]["kind"] for write in writes] == ["Binary"] * 6
    assert [write["children"][0]["value"] for write in writes] == list(RELATIONS)
    assert [quad["op"] for quad in quads if quad["op"] in RELATIONS] == list(RELATIONS)
    assert _Machine(quads).run().outputs == [1] * 6


def test_nearest_else(tables: tuple[Any, Any]) -> None:
    tokens, tree, quads, _ = _translate("nearest_else", tables)
    _assert_lexemes(tree, tokens)
    outer = tree["children"][1]
    assert outer["kind"] == "If"
    assert len(outer["children"]) == 2
    inner = outer["children"][1]
    assert inner["kind"] == "If"
    assert len(inner["children"]) == 3
    assert inner["children"][2]["children"][0]["value"] == "9"
    assert quads[1] == {"op": "ifFalse", "arg1": "a", "arg2": None, "result": "@L1"}
    assert quads[3] == {
        "op": "ifFalse",
        "arg1": "%t1",
        "arg2": None,
        "result": "@L2",
    }

    assert _Machine(quads).run().outputs == [9]


def test_demo(tables: tuple[Any, Any]) -> None:
    tokens, tree, quads, text = _translate("demo", tables)
    _assert_lexemes(tree, tokens)
    _assert_text(text, (TESTS / "fixtures/demo/ir.txt").read_text(encoding="utf-8"))

    for value, expected in ((0, 0), (2, 3), (4, 13)):
        machine = _Machine(quads, [value]).run()
        assert machine.outputs == [expected]

    machine = _Machine(quads, [4]).run()
    assert machine.stores["sum"] == [0, 1, 3, 9, 13]
    assert machine.stores["sum"][1:] == [1, 3, 9, 13]
