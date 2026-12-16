"""按 DFA 转移表扫描源文本，返回 Token 序列。"""

from __future__ import annotations

from minic.common import DFA, CompileError, Diagnostic, Token


def _normalize(source: str) -> str:
    return source.replace("\r\n", "\n").replace("\r", "\n")


def _positions(text: str) -> list[tuple[int, int]]:
    """返回每个字符起点的行列，最后一项是 EOF 位置。"""

    positions = [(1, 1)]
    line = 1
    column = 1
    for char in text:
        if char == "\n":
            line += 1
            column = 1
        else:
            column += 1
        positions.append((line, column))
    return positions


def scan(source: str, dfa: DFA) -> list[Token]:
    """从 `dfa` 起始状态出发，按最长匹配输出 Token，并在末尾追加 EOF。"""

    text = _normalize(source)
    positions = _positions(text)
    tokens: list[Token] = []
    offset = 0
    length = len(text)

    while offset < length:
        start = offset
        state = dfa.start
        cursor = offset
        last_end: int | None = None
        last_kind: str | None = None

        while cursor < length:
            target = dfa.edges.get(state, {}).get(text[cursor])
            if target is None:
                break
            state = target
            cursor += 1
            kind = dfa.accept.get(state)
            if kind is not None:
                last_end = cursor
                last_kind = kind

        if last_end is None or last_kind is None:
            line, column = positions[start]
            char = text[start]
            raise CompileError(
                Diagnostic(
                    stage="lex",
                    line=line,
                    column=column,
                    found=char,
                    expected=[],
                    message=f"无法识别字符 {char}",
                )
            )

        line, column = positions[start]
        if last_kind not in dfa.skip:
            tokens.append(
                Token(
                    kind=last_kind,
                    lexeme=text[start:last_end],
                    line=line,
                    column=column,
                )
            )
        offset = last_end

    line, column = positions[-1]
    tokens.append(Token(kind="EOF", lexeme="", line=line, column=column))
    return tokens
