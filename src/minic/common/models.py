"""分析表以及扫描、归约、构树与翻译阶段共享的记录。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypedDict


@dataclass(frozen=True)
class DFA:
    """按状态和单个字符查转移，接收态记录同长匹配的胜出类别。"""

    start: int
    edges: dict[int, dict[str, int]]
    accept: dict[int, str]
    skip: list[str]


class Rule(TypedDict):
    lhs: str
    rhs: list[str]


class Resolution(TypedDict):
    state: int
    lookahead: str
    candidates: list[str]
    chosen: str
    reason: str


@dataclass(frozen=True)
class SLRTable:
    """rules 按原产生式编号索引，action 和 goto 按状态号索引。"""

    start: int
    rules: dict[int, Rule]
    action: dict[int, dict[str, str]]
    goto: dict[int, dict[str, int]]
    resolutions: list[Resolution]


class Token(TypedDict):
    """词素保留源文本，行列从 1 开始。"""

    kind: str
    lexeme: str
    line: int
    column: int


class Leaf(TypedDict):
    """CST 叶子引用 Token 数组的零基下标。"""

    token: int


class CST(TypedDict):
    """归约节点保留原产生式编号，空产生式的孩子列表为空。"""

    rule: int
    children: list[CST | Leaf]


class AST(TypedDict):
    """at 指向定位该节点的 Token，下标从 0 开始。"""

    kind: Literal[
        "Program",
        "VarDecl",
        "Assign",
        "Block",
        "If",
        "While",
        "Read",
        "Write",
        "Binary",
        "Identifier",
        "Number",
    ]
    value: str | None
    at: int
    children: list[AST]


class Quad(TypedDict):
    """四元式未使用的操作数和结果保留为 None。"""

    op: str
    arg1: str | None
    arg2: str | None
    result: str | None
