"""解析命令行参数，调度生成与编译，保存结果。"""

import argparse
import sys

from minic.common import CompileError

from . import generate


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m minic", description="mini-C 编译工具")
    commands = parser.add_subparsers(required=True, dest="command")
    generate.configure(
        commands.add_parser("generate", help="从词法规则和文法生成分析表", allow_abbrev=False)
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_request:
        return exit_request.code

    try:
        args.run(args)
    except CompileError as error:
        diagnostic = error.diagnostic
        stage = diagnostic["stage"]
        source = {"lexer_gen": "lex", "parser_gen": "grammar"}.get(stage)
        path = f" {getattr(args, source)}" if source else ""
        line, column = diagnostic["line"], diagnostic["column"]
        location = f" 第 {line} 行" if line is not None else ""
        if column is not None:
            location += f"第 {column} 列"
        print(f"[{stage}]{path}{location} {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"[io] {error}", file=sys.stderr)
        return 3
    return 0
