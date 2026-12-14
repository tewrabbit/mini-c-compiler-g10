"""编译阶段间传递的结构化诊断。"""

from typing import Literal, TypedDict


class Diagnostic(TypedDict):
    stage: Literal["lexer_gen", "parser_gen", "load", "lex", "parse", "ast", "ir", "render", "io"]
    line: int | None
    column: int | None
    found: str | None
    expected: list[str]
    message: str


class CompileError(Exception):
    """向调用方传递首条诊断，文件输出和退出码由 CLI 处理。"""

    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(diagnostic["message"])
        self.diagnostic = diagnostic
