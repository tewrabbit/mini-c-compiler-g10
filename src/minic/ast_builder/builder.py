from __future__ import annotations

from minic.common import AST, CST, CompileError, Diagnostic, Leaf, Token

_STATEMENT_RULES = range(5, 12)
_BINARY_RULES = {
    22: "<",
    23: ">",
    24: "==",
    25: "!=",
    26: "<=",
    27: ">=",
    29: "+",
    30: "-",
    32: "*",
    33: "/",
}


def build(cst: CST, tokens: list[Token]) -> AST:
    if cst["rule"] != 1:
        raise _error(f"根节点必须是产生式 1，实际为 {cst['rule']}")
    statements = _statement_list(_child(cst, 0), tokens)
    return _make("Program", None, 0, statements)


def _statement_list(cst: CST | Leaf, tokens: list[Token]) -> list[AST]:
    if _is_leaf(cst):
        raise _error("语句列表不能是叶子节点")
    rule = cst["rule"]
    if rule == 2:
        return _statement_list(_child(cst, 0), tokens)
    if rule == 3:
        first = _convert(_child(cst, 0), tokens)
        return [first, *_statement_list(_child(cst, 1), tokens)]
    if rule == 4:
        return []
    raise _error(f"无法从产生式 {rule} 展开语句列表")


def _convert(cst: CST | Leaf, tokens: list[Token]) -> AST:
    if _is_leaf(cst):
        raise _error("语句或表达式不能是叶子节点")
    rule = cst["rule"]
    if rule in _STATEMENT_RULES:
        return _convert(_child(cst, 0), tokens)
    if rule == 12:
        return _make("VarDecl", _lexeme(cst, 1, tokens), _token_index(_child(cst, 0)), [])
    if rule == 13:
        return _make(
            "VarDecl",
            _lexeme(cst, 1, tokens),
            _token_index(_child(cst, 0)),
            [_convert(_child(cst, 3), tokens)],
        )
    if rule == 14:
        return _make(
            "Assign",
            _lexeme(cst, 0, tokens),
            _token_index(_child(cst, 0)),
            [_convert(_child(cst, 2), tokens)],
        )
    if rule == 15:
        return _make(
            "Block",
            None,
            _token_index(_child(cst, 0)),
            _statement_list(_child(cst, 1), tokens),
        )
    if rule == 16:
        return _make(
            "If",
            None,
            _token_index(_child(cst, 0)),
            [_convert(_child(cst, 2), tokens), _convert(_child(cst, 4), tokens)],
        )
    if rule == 17:
        return _make(
            "If",
            None,
            _token_index(_child(cst, 0)),
            [
                _convert(_child(cst, 2), tokens),
                _convert(_child(cst, 4), tokens),
                _convert(_child(cst, 6), tokens),
            ],
        )
    if rule == 18:
        return _make(
            "While",
            None,
            _token_index(_child(cst, 0)),
            [_convert(_child(cst, 2), tokens), _convert(_child(cst, 4), tokens)],
        )
    if rule == 19:
        return _make(
            "Read",
            _lexeme(cst, 2, tokens),
            _token_index(_child(cst, 0)),
            [],
        )
    if rule == 20:
        return _make(
            "Write",
            None,
            _token_index(_child(cst, 0)),
            [_convert(_child(cst, 2), tokens)],
        )
    if rule in _BINARY_RULES:
        return _make(
            "Binary",
            _BINARY_RULES[rule],
            _token_index(_child(cst, 1)),
            [_convert(_child(cst, 0), tokens), _convert(_child(cst, 2), tokens)],
        )
    if rule in (21, 28, 31, 34):
        return _convert(_child(cst, 0), tokens)
    if rule == 37:
        return _convert(_child(cst, 1), tokens)
    if rule == 35:
        index = _token_index(_child(cst, 0))
        return _make("Identifier", tokens[index]["lexeme"], index, [])
    if rule == 36:
        index = _token_index(_child(cst, 0))
        return _make("Number", tokens[index]["lexeme"], index, [])
    raise _error(f"无法从产生式 {rule} 构造 AST")


def _child(cst: CST, index: int) -> CST | Leaf:
    return cst["children"][index]


def _is_leaf(node: CST | Leaf) -> bool:
    return "token" in node


def _token_index(node: CST | Leaf) -> int:
    if "token" not in node:
        raise _error("需要引用 Token 的叶子节点")
    return node["token"]


def _lexeme(cst: CST, index: int, tokens: list[Token]) -> str:
    return tokens[_token_index(_child(cst, index))]["lexeme"]


def _make(kind: str, value: str | None, at: int, children: list[AST]) -> AST:
    return {"kind": kind, "value": value, "at": at, "children": children}


def _error(message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage="ast", line=None, column=None, found=None, expected=[], message=message)
    )
