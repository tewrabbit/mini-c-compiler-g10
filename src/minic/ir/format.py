from __future__ import annotations

from minic.common import CompileError, Diagnostic, Quad

_BINARY_OPS = {"+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="}


def format_text(quads: list[Quad]) -> str:
    lines = []
    for quad in quads:
        op = quad["op"]
        if op == "=":
            lines.append(f"{quad['result']} = {quad['arg1']}")
        elif op == "write":
            lines.append(f"write {quad['arg1']}")
        elif op in _BINARY_OPS:
            lines.append(f"{quad['result']} = {quad['arg1']} {op} {quad['arg2']}")
        else:
            raise _error(f"无法格式化操作 {op}")
    return "".join(f"{line}\n" for line in lines)


def _error(message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage="ir", line=None, column=None, found=None, expected=[], message=message)
    )
