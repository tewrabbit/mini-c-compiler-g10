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
        self._labels = 0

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
        elif kind == "Block":
            for statement in node["children"]:
                self._statement(statement)
        elif kind == "Read":
            target = node["value"]
            if target is None:
                raise _error("read 缺少目标变量")
            self.quads.append({"op": "read", "arg1": None, "arg2": None, "result": target})
        elif kind == "If":
            self._if(node)
        elif kind == "While":
            self._while(node)
        elif kind == "Write":
            value = self._value(node["children"][0])
            self.quads.append({"op": "write", "arg1": value, "arg2": None, "result": None})
        else:
            raise _error(f"IR 暂不支持 {kind} 语句")

    def _if(self, node: AST) -> None:
        condition = node["children"][0]
        then_branch = node["children"][1]
        value = self._value(condition)
        if len(node["children"]) == 2:
            end = self._new_label()
            self._if_false(value, end)
            self._statement(then_branch)
            self._label(end)
            return
        else_label = self._new_label()
        end = self._new_label()
        self._if_false(value, else_label)
        self._statement(then_branch)
        self._goto(end)
        self._label(else_label)
        self._statement(node["children"][2])
        self._label(end)

    def _while(self, node: AST) -> None:
        entry = self._new_label()
        exit_label = self._new_label()
        self._label(entry)
        self._if_false(self._value(node["children"][0]), exit_label)
        self._statement(node["children"][1])
        self._goto(entry)
        self._label(exit_label)

    def _assign(self, target: str | None, expression: AST) -> None:
        if target is None:
            raise _error("声明或赋值缺少目标变量")
        value = self._value(expression)
        self.quads.append({"op": "=", "arg1": value, "arg2": None, "result": target})

    def _value(self, node: AST) -> str:
        pending = [(node, False)]
        values: list[str] = []
        while pending:
            current, expanded = pending.pop()
            kind, value = current["kind"], current["value"]
            if kind in ("Identifier", "Number"):
                if value is None:
                    raise _error(f"{kind} 节点缺少值")
                values.append(value)
                continue
            if kind != "Binary":
                raise _error(f"IR 暂不支持 {kind} 表达式")
            if not expanded:
                # 逆序入栈，按左、右、根的顺序生成四元式。
                pending.append((current, True))
                pending.append((current["children"][1], False))
                pending.append((current["children"][0], False))
                continue
            if value is None:
                raise _error("二元表达式缺少运算符")
            right = values.pop()
            left = values.pop()
            result = self._new_temp()
            self.quads.append({"op": value, "arg1": left, "arg2": right, "result": result})
            values.append(result)
        return values.pop()

    def _new_temp(self) -> str:
        self._temps += 1
        return f"%t{self._temps}"

    def _new_label(self) -> str:
        self._labels += 1
        return f"@L{self._labels}"

    def _label(self, label: str) -> None:
        self.quads.append({"op": "label", "arg1": None, "arg2": None, "result": label})

    def _goto(self, label: str) -> None:
        self.quads.append({"op": "goto", "arg1": None, "arg2": None, "result": label})

    def _if_false(self, value: str, label: str) -> None:
        self.quads.append({"op": "ifFalse", "arg1": value, "arg2": None, "result": label})


def _error(message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage="ir", line=None, column=None, found=None, expected=[], message=message)
    )
