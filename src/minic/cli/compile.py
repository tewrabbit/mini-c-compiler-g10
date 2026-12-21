"""加载分析表，按扫描、归约、构树、绘图、翻译的顺序保存编译结果。"""

import json
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Literal

from minic import ast_builder, ir, lexer, parser, visualization
from minic.common import AST, DFA, CompileError, Diagnostic, SLRTable

from .tables import load_error, load_tables


def configure(parser: ArgumentParser) -> None:
    parser.add_argument("source", type=Path, help="UTF-8 mini-C 源文件")
    parser.add_argument("--tables", type=Path, required=True, help="generate 生成的分析表目录")
    parser.add_argument("--out", type=Path, required=True, help="新目录或空目录")
    parser.set_defaults(run=run)


def _failure(stage: Literal["render", "io"], message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage=stage, line=None, column=None, found=None, expected=[], message=message)
    )


def _write(path: Path, text: str) -> None:
    try:
        stream = path.open("xb")
    except OSError as error:
        raise _failure("io", f"无法创建 {path}：{error}") from error
    try:
        with stream:
            stream.write(text.encode("utf-8"))
    except OSError as error:
        path.unlink(missing_ok=True)
        raise _failure("io", f"无法写入 {path}：{error}") from error


def _json(path: Path, data: object) -> None:
    _write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _svg(root: AST) -> str:
    try:
        return visualization.render_svg(root)
    except CompileError:
        raise
    except Exception as error:
        raise _failure("render", f"生成 ast.svg 失败：{error}") from error


def _compile(source: str, dfa: DFA, table: SLRTable, out: Path) -> None:
    tokens = lexer.scan(source, dfa)
    _json(out / "tokens.json", tokens)

    cst = parser.parse(tokens, table)
    _json(out / "cst.json", cst)

    root = ast_builder.build(cst, tokens)
    _json(out / "ast.json", root)
    _write(out / "ast.svg", _svg(root))

    quads = ir.emit(root)
    _json(out / "ir.json", quads)
    _write(out / "ir.txt", ir.format_text(quads))


def _excerpt(source: str, diagnostic: Diagnostic) -> str:
    line, column = diagnostic["line"], diagnostic["column"]
    if line is None or column is None:
        return ""
    lines = source.split("\n")
    if not 1 <= line <= len(lines):
        return ""
    text = lines[line - 1]
    offset = len(text[: column - 1].expandtabs(4))
    return f"  {text.expandtabs(4)}\n  {' ' * offset}^"


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as error:
        prefix = raw[: error.start].decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        raise CompileError(
            Diagnostic(
                stage="lex",
                line=prefix.count("\n") + 1,
                column=len(prefix.rpartition("\n")[2]) + 1,
                found=None,
                expected=[],
                message=f"字节偏移 {error.start} 处不是有效的 UTF-8",
            )
        ) from error


def run(args: Namespace) -> None:
    try:
        dfa, table = load_tables(args.tables)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError) as error:
        raise load_error(f"分析表目录不完整：{error}") from error
    raw = args.source.read_bytes()

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    diagnostics = out / "diagnostics.json"
    source = ""
    try:
        source = _decode(raw)
        _compile(source, dfa, table, out)
    except CompileError as error:
        if source and (excerpt := _excerpt(source, error.diagnostic)):
            error.add_note(excerpt)
        try:
            _json(diagnostics, [error.diagnostic])
        except CompileError as write_error:
            raise write_error from error
        raise
    _json(diagnostics, [])
    print(f"{args.source} → {out}  编译成功")
