"""移进-归约驱动：按 SLR(1) 表把 Token 流转成 CST。

状态栈和节点栈一起动。移进一个终结符，就把它压成叶子（记零基下标，
EOF 不进树）；按产生式 K 归约，就从节点栈弹 |rhs| 个节点当孩子，
组成 {rule: K, children: [...]}，状态栈也弹同样多个，再按 GOTO 压
左部对应的新状态。

空产生式 |rhs| = 0 时不弹任何状态，直接压 GOTO 目标；节点栈压一个
children 为空的节点，对应树里那段 ε。

空程序（Token 流只有 EOF）的栈变化：

    栈                               动作
    [0]                             r4  StatementList -> ε
    [0, A]                          r2  Program -> StatementList
    [0, B]                          r1  S -> Program
    [0, C]                          acc

A、B、C 分别是 GOTO[0][StatementList]、GOTO[0][Program]、GOTO[0][S]。

接受时节点栈正好剩一个开始符号根节点，直接返回；ACTION 里没有当前
输入时抛 CompileError，行列取当前 Token，expected 取这一行允许的
终结符按名字排序，不返回半成品树。
"""

from __future__ import annotations

from typing import Any

from minic.common import CST, CompileError, SLRTable, Token

_STAGE = "parse"


def parse(tokens: list[Token], table: SLRTable) -> CST:
    """按表分析 tokens（末项必须为 EOF），返回 CST 根节点。"""
    state_stack = [table.start]
    node_stack: list[Any] = []
    position = 0

    while True:
        state = state_stack[-1]
        token = tokens[position]
        row = table.action.get(state, {})
        if token["kind"] not in row:
            expected = sorted(row)
            raise CompileError(
                {
                    "stage": _STAGE,
                    "line": token["line"],
                    "column": token["column"],
                    "found": token["kind"],
                    "expected": expected,
                    "message": (
                        f"语法错误：第 {token['line']} 行第 {token['column']} 列出现 "
                        f"{token['kind']}，期望 {expected} 之一"
                    ),
                }
            )
        action = row[token["kind"]]

        if action.startswith("s"):
            state_stack.append(int(action[1:]))
            node_stack.append({"token": position})
            position += 1
        elif action.startswith("r"):
            number = int(action[1:])
            rule = table.rules[number]
            children = node_stack[-len(rule["rhs"]) :] if rule["rhs"] else []
            if rule["rhs"]:
                del node_stack[-len(rule["rhs"]) :]
                del state_stack[-len(rule["rhs"]) :]
            node_stack.append({"rule": number, "children": children})
            state_stack.append(table.goto[state_stack[-1]][rule["lhs"]])
        else:  # acc
            return node_stack[0]
