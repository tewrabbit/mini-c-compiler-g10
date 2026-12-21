"""解析命令行参数，调度生成与编译，保存结果。"""

import argparse
import sys

from minic.common import CompileError

from . import compile, generate
from .tables import load_error


def _report(error: CompileError, args: argparse.Namespace) -> None:
    diagnostic = error.diagnostic
    stage = diagnostic["stage"]
    source = {"lexer_gen": "lex", "parser_gen": "grammar"}.get(stage, "source")
    path = getattr(args, source, None) if stage not in {"io", "load"} else None
    line, column = diagnostic["line"], diagnostic["column"]
    location = f" {path}" if path else ""
    if line is not None:
        location += f" 第 {line} 行"
    if column is not None:
        location += f"第 {column} 列"
    print(f"[{stage}]{location} {error}", file=sys.stderr)
    for note in getattr(error, "__notes__", ()):
        print(note, file=sys.stderr)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m minic", description="mini-C 编译工具")
    commands = parser.add_subparsers(required=True, dest="command")
    generate.configure(
        commands.add_parser("generate", help="从词法规则和文法生成分析表", allow_abbrev=False)
    )
    compile.configure(
        commands.add_parser("compile", help="加载分析表，编译 mini-C 源程序", allow_abbrev=False)
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_request:
        return exit_request.code

    try:
        out = args.out
        if out.exists() and (not out.is_dir() or any(out.iterdir())):
            raise load_error(f"{out} 已存在，请指定新目录或空目录")
        args.run(args)
    except CompileError as error:
        # 诊断本身写盘失败时，先报告源程序的首错，再报告 I/O 错误。
        stage = error.diagnostic["stage"]
        if stage == "io" and isinstance(error.__cause__, CompileError):
            _report(error.__cause__, args)
        _report(error, args)
        if stage in {"io", "render"}:
            return 3
        return 2 if stage in {"load", "lexer_gen", "parser_gen"} else 1
    except OSError as error:
        print(f"[io] {error}", file=sys.stderr)
        return 3
    return 0
