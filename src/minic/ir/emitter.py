from __future__ import annotations

from minic.common import AST, CompileError, Diagnostic, Quad


def emit(root: AST) -> list[Quad]:
    if root["kind"] != "Program":
        raise _error("IR 入口需要 Program 节点")
    emitter = _Emitter()
    emitter.program(root)
    return emitter.quads


class _Emitter:
    def __init__(self) -> None:
        self.quads: list[Quad] = []
        self._temps = 0

    def program(self, root: AST) -> None:
        for statement in root["children"]:
            self._statement(statement)

    def _statement(self, node: AST) -> None:
        kind = node["kind"]
        if kind == "VarDecl":
            if node["children"]:
                self._assign(node["value"], node["children"][0])
        elif kind == "Assign":
            self._assign(node["value"], node["children"][0])
        elif kind == "Write":
            value = self._value(node["children"][0])
            self.quads.append({"op": "write", "arg1": value, "arg2": None, "result": None})
        else:
            raise _error(f"IR 暂不支持 {kind} 语句")

    def _assign(self, target: str | None, expression: AST) -> None:
        if target is None:
            raise _error("声明或赋值缺少目标变量")
        value = self._value(expression)
        self.quads.append({"op": "=", "arg1": value, "arg2": None, "result": target})

    def _value(self, node: AST) -> str:
        kind = node["kind"]
        if kind in ("Identifier", "Number"):
            if node["value"] is None:
                raise _error(f"{kind} 节点缺少值")
            return node["value"]
        if kind == "Binary":
            left = self._value(node["children"][0])
            right = self._value(node["children"][1])
            op = node["value"]
            if op is None:
                raise _error("二元表达式缺少运算符")
            result = self._new_temp()
            self.quads.append({"op": op, "arg1": left, "arg2": right, "result": result})
            return result
        raise _error(f"IR 暂不支持 {kind} 表达式")

    def _new_temp(self) -> str:
        self._temps += 1
        return f"%t{self._temps}"


def _error(message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage="ir", line=None, column=None, found=None, expected=[], message=message)
    )
