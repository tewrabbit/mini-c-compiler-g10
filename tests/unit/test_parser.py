"""parser 单元测试：移进归约驱动与 CST 构造（T10）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from minic.common import CompileError, slr_from_dict
from minic.parser import parse

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "micro"


def _micro_table():
    return slr_from_dict(json.loads((FIXTURES / "slr.json").read_text(encoding="utf-8")))


def _micro_tokens():
    return json.loads((FIXTURES / "tokens.json").read_text(encoding="utf-8"))


def _drive_actions(tokens, table):
    actions = []
    state = table.start
    stack = [state]
    position = 0
    while True:
        action = table.action[state][tokens[position]["kind"]]
        actions.append(action)
        if action == "acc":
            return actions
        if action.startswith("s"):
            state = int(action[1:])
            stack.append(state)
            position += 1
        else:
            rule = table.rules[int(action[1:])]
            if rule["rhs"]:
                del stack[-len(rule["rhs"]) :]
            state = table.goto[stack[-1]][rule["lhs"]]
            stack.append(state)


def test_micro_actions_and_cst():
    table = _micro_table()
    tokens = _micro_tokens()
    cst = parse(tokens, table)
    assert cst == {"rule": 1, "children": [{"token": 0}, {"token": 1}, {"token": 2}]}
    assert _drive_actions(tokens, table) == ["s1", "s2", "s3", "r1", "acc"]
    assert table.goto[0]["S"] == 4


def test_micro_eof_not_in_tree():
    table = _micro_table()
    tokens = _micro_tokens()
    cst = parse(tokens, table)

    def leaves(node, acc):
        for child in node["children"]:
            if "token" in child:
                acc.add(child["token"])
            else:
                leaves(child, acc)

    indices: set[int] = set()
    leaves(cst, indices)
    assert indices == {0, 1, 2}


def test_empty_reduce_keeps_stack_top():
    # S -> ε 只在 EOF 上归约：状态栈不动（再压 GOTO），根节点 children 为空
    table = slr_from_dict(
        {
            "start": 0,
            "rules": {"1": {"lhs": "S", "rhs": []}},
            "action": {"0": {"EOF": "r1"}, "1": {"EOF": "acc"}},
            "goto": {"0": {"S": 1}},
            "resolutions": [],
        }
    )
    tokens = [{"kind": "EOF", "lexeme": "", "line": 1, "column": 1}]
    cst = parse(tokens, table)
    assert cst == {"rule": 1, "children": []}


def test_missing_semicolon_reports_first_error():
    table = _micro_table()
    tokens = [t for t in _micro_tokens() if t["kind"] != ";"]
    with pytest.raises(CompileError) as excinfo:
        parse(tokens, table)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["stage"] == "parse"
    assert diagnostic["line"] == 2
    assert diagnostic["column"] == 1
    assert diagnostic["found"] == "EOF"
    assert diagnostic["expected"] == [";"]


def test_unknown_kind_reports_expected_sorted():
    # 接受态之前任意缺项：expected 应为当前 ACTION 行终结符按名字升序
    table = slr_from_dict(
        {
            "start": 0,
            "rules": {"1": {"lhs": "S", "rhs": ["a"]}},
            "action": {"0": {"a": "s1", "b": "s1"}, "1": {"EOF": "r1"}},
            "goto": {"0": {"S": 2}},
            "resolutions": [],
        }
    )
    tokens = [{"kind": "c", "lexeme": "c", "line": 3, "column": 7}]
    with pytest.raises(CompileError) as excinfo:
        parse(tokens, table)
    diagnostic = excinfo.value.diagnostic
    assert diagnostic["line"] == 3
    assert diagnostic["column"] == 7
    assert diagnostic["found"] == "c"
    assert diagnostic["expected"] == ["a", "b"]
