"""把文法文本解析成 Grammar 对象，格式约定见 specs/README.md。

文法里可以写三种指令：

    @start S                  开始符号
    @epsilon ε                空串的写法
    @resolve 16 else shift    冲突时选 shift 还是 reduce

产生式长这样：(16) IfStmt -> if ( Expr ) Statement，右部符号按空白切。
终结符和非终结符怎么分：所有左部都是非终结符，右部里不在这个集合
里的符号就当作终结符；EOF 由扫描器补，文法里不用写。

内部还会加一条 S' -> S，编号固定 0，左部是开始符号后面加个单引号。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from minic.common import CompileError

_STAGE = "parser_gen"

_PRODUCTION = re.compile(r"^\((\d+)\)\s+(\S+)\s*->\s*(.*)$")


def _error(line: int | None, message: str) -> CompileError:
    return CompileError(
        {
            "stage": _STAGE,
            "line": line,
            "column": None,
            "found": None,
            "expected": [],
            "message": message,
        }
    )


@dataclass
class Rule:
    """一条原始产生式。空产生式的 rhs 为 []。"""

    number: int
    lhs: str
    rhs: list[str]
    line: int


@dataclass
class ResolveDirective:
    """一条 @resolve 指令：冲突发生时选 shift 还是 reduce。"""

    number: int
    lookahead: str
    action: str  # "shift" | "reduce"
    line: int


@dataclass
class Grammar:
    """文法对象，供集合计算、状态族构造和分析表生成共用。"""

    start: str
    epsilon: str
    rules: dict[int, Rule]
    directives: list[ResolveDirective]
    nonterminals: set[str]
    terminals: set[str]
    rules_by_lhs: dict[str, list[Rule]] = field(default_factory=dict)
    augmented_lhs: str = ""


def load_grammar(text: str) -> Grammar:
    """解析文法文本，返回 Grammar。

    重复编号、占用保留编号 0、未定义的开始符号、增广符号被现有符号占用、
    空右部与普通符号混用等错误都会抛出 CompileError，stage 为 parser_gen，
    line 指向出错源行。
    """
    rules: dict[int, Rule] = {}
    directives: list[ResolveDirective] = []
    start: str | None = None
    start_line: int | None = None
    epsilon = "ε"

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            name, _, rest = line[1:].partition(" ")
            if name == "start":
                if start is not None:
                    raise _error(lineno, "重复的 @start 指令")
                symbol = rest.strip()
                if not symbol:
                    raise _error(lineno, "@start 后缺少开始符号")
                start, start_line = symbol, lineno
            elif name == "epsilon":
                marker = rest.strip()
                if not marker:
                    raise _error(lineno, "@epsilon 后缺少标记")
                epsilon = marker
            elif name == "resolve":
                parts = rest.split()
                if len(parts) != 3 or not parts[0].isdigit() or parts[2] not in (
                    "shift",
                    "reduce",
                ):
                    raise _error(lineno, f"无法解析的 @resolve 指令：{line}")
                directives.append(ResolveDirective(int(parts[0]), parts[1], parts[2], lineno))
            else:
                raise _error(lineno, f"未知指令：{line}")
            continue
        match = _PRODUCTION.match(line)
        if match is None:
            raise _error(lineno, f"无法解析的产生式：{line}")
        number = int(match.group(1))
        lhs = match.group(2)
        rhs_text = match.group(3).strip()
        if number in rules:
            raise _error(lineno, f"产生式编号 {number} 重复")
        if number == 0:
            raise _error(lineno, "编号 0 保留给增广产生式，普通产生式不能使用")
        if rhs_text == "":
            raise _error(lineno, "空右部请使用 @epsilon 标记")
        if rhs_text == epsilon:
            rhs: list[str] = []
        else:
            symbols = rhs_text.split()
            if epsilon in symbols:
                raise _error(lineno, f"{epsilon} 不能与普通符号混用")
            rhs = symbols
        rules[number] = Rule(number, lhs, rhs, lineno)

    if start is None:
        raise _error(None, "缺少 @start 指令")
    nonterminals = {rule.lhs for rule in rules.values()}
    if start not in nonterminals:
        raise _error(start_line, f"开始符号 {start} 未定义（没有以它为左部的产生式）")
    terminals = {
        symbol
        for rule in rules.values()
        for symbol in rule.rhs
        if symbol not in nonterminals
    }
    if epsilon in terminals or epsilon in nonterminals:
        raise _error(None, f"空右部标记 {epsilon} 与文法符号冲突")
    for directive in directives:
        if directive.number not in rules:
            raise _error(directive.line, f"@resolve 引用的产生式 {directive.number} 不存在")
        if directive.lookahead not in terminals:
            raise _error(directive.line, f"@resolve 的向前看符号 {directive.lookahead} 不是终结符")
    rules_by_lhs: dict[str, list[Rule]] = {}
    for rule in rules.values():
        rules_by_lhs.setdefault(rule.lhs, []).append(rule)
    augmented_lhs = start + "'"
    if augmented_lhs in nonterminals or augmented_lhs in terminals:
        raise _error(start_line, f"增广符号 {augmented_lhs} 已被文法中的现有符号占用")
    return Grammar(
        start=start,
        epsilon=epsilon,
        rules=rules,
        directives=directives,
        nonterminals=nonterminals,
        terminals=terminals,
        rules_by_lhs=rules_by_lhs,
        augmented_lhs=augmented_lhs,
    )
