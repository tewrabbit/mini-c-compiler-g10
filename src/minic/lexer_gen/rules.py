"""按声明顺序读取词法规则，将正规式转为供 Thompson 构造使用的后缀式。"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, TypeGuard

from minic.common import CompileError

Mode = Literal["keep", "skip"]


def _is_mode(value: str) -> TypeGuard[Mode]:
    return value in ("keep", "skip")


@dataclass(frozen=True)
class LexRule:
    """行列从 1 开始，column 指向正规式首字符。priority 越小越优先。"""

    kind: str
    mode: Mode
    pattern: str
    line: int
    column: int
    priority: int

    def error(self, offset: int | None, message: str, *expected: str) -> CompileError:
        if offset is None:
            return _error(self.line, self.column, None, message, *expected)
        found = self.pattern[offset : offset + 1] or None
        return _error(self.line, self.column + offset, found, message, *expected)


def _error(
    line: int | None, column: int | None, found: str | None, message: str, *expected: str
) -> CompileError:
    return CompileError(
        {
            "stage": "lexer_gen",
            "line": line,
            "column": column,
            "found": found,
            "expected": list(expected),
            "message": message,
        }
    )


def parse_rules(lex_text: str) -> Iterator[LexRule]:
    """逐行交给构造器，保证前一行的正规式错误先于后一行的格式错误报告。"""
    priority = 0
    for line, raw in enumerate(lex_text.splitlines(), start=1):
        raw = raw.rstrip()
        if not raw or raw.lstrip().startswith("#"):
            continue
        fields = raw.split(maxsplit=2)
        if len(fields) < 2:
            raise _error(line, len(raw) + 1, None, "缺少处理方式", "keep", "skip")
        kind, mode = fields[:2]
        if not _is_mode(mode):
            column = raw.index(mode, raw.index(kind) + len(kind)) + 1
            raise _error(line, column, mode, "处理方式应为 keep 或 skip", "keep", "skip")
        if len(fields) < 3:
            raise _error(line, len(raw) + 1, None, "缺少正规式")
        pattern = fields[2]
        column = len(raw) - len(pattern) + 1
        yield LexRule(kind, mode, pattern, line, column, priority)
        priority += 1

    if not priority:
        raise _error(None, None, None, "词法文件中没有规则")


def _literal(rule: LexRule, pos: int) -> tuple[str, int]:
    """读取一个字面字符，返回字符和下一个位置。字符类内外共用转义规则。"""
    pattern = rule.pattern
    if pattern[pos] != "\\":
        return pattern[pos], pos + 1
    if pos + 1 == len(pattern):
        raise rule.error(pos, "反斜杠后缺少转义字符")
    char = pattern[pos + 1]
    controls = {"t": "\t", "r": "\r", "n": "\n"}
    if char.isalnum() and char not in controls:
        raise rule.error(pos + 1, f"未知转义 \\{char}")
    return controls.get(char, char), pos + 2


def _char_class(rule: LexRule, start: int) -> tuple[frozenset[str], int]:
    pattern = rule.pattern
    chars: set[str] = set()
    pos = start + 1
    while pos < len(pattern) and pattern[pos] != "]":
        first, pos = _literal(rule, pos)
        if pos + 1 < len(pattern) and pattern[pos] == "-" and pattern[pos + 1] != "]":
            dash = pos
            last, pos = _literal(rule, pos + 1)
            if first > last:
                raise rule.error(dash, "字符范围的起点大于终点")
            chars.update(chr(code) for code in range(ord(first), ord(last) + 1))
        else:
            chars.add(first)
    if pos == len(pattern):
        raise rule.error(start, "字符类缺少右方括号", "]")
    if not chars:
        raise rule.error(pos, "字符类不能为空")
    return frozenset(chars), pos + 1


def _tokens(rule: LexRule) -> Iterator[tuple[int, frozenset[str] | str]]:
    """字符集合表示操作数，字符串表示运算符。字面量加号与正闭包由此区分。"""
    pos = 0
    while pos < len(rule.pattern):
        start = pos
        char = rule.pattern[pos]
        if char in "()*+|":
            yield start, char
            pos += 1
        elif char == "[":
            chars, pos = _char_class(rule, start)
            yield start, chars
        elif char == "]":
            raise rule.error(pos, "多余的右方括号")
        else:
            literal, pos = _literal(rule, start)
            yield start, frozenset({literal})


def postfix(rule: LexRule) -> Iterator[frozenset[str] | str]:
    """闭包优先于连接，连接优先于选择。例如 a(b|c)+ 得到 a b c | + ·。"""
    operators: list[tuple[str, int]] = []
    has_left = False
    for pos, token in _tokens(rule):
        if isinstance(token, frozenset) or token == "(":
            if has_left:
                # 相邻操作数之间补连接，只需弹出同级连接。
                if operators and operators[-1][0] == "·":
                    yield operators.pop()[0]
                operators.append(("·", pos))
            if token == "(":
                operators.append(("(", pos))
                has_left = False
            else:
                yield token
                has_left = True
        elif not has_left:
            raise rule.error(pos, f"{token} 前缺少表达式")
        elif token in ("*", "+"):
            yield token
        else:
            # 选择和右括号都要先完成当前分组中的运算。
            while operators and operators[-1][0] != "(":
                yield operators.pop()[0]
            if token == "|":
                operators.append(("|", pos))
                has_left = False
            elif not operators:
                raise rule.error(pos, "多余的右括号")
            else:
                operators.pop()

    if not has_left and operators and operators[-1][0] == "|":
        raise rule.error(len(rule.pattern), "选择符后缺少表达式")
    while operators:
        op, start = operators.pop()
        if op == "(":
            raise rule.error(start, "分组缺少右括号", ")")
        yield op
