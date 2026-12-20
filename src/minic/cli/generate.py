"""从同一份输入字节生成分析表并记录摘要。"""

from argparse import ArgumentParser, Namespace
from pathlib import Path

from minic import lexer_gen, parser_gen

from .tables import load_error, write_tables


def configure(parser: ArgumentParser) -> None:
    parser.add_argument("--lex", type=Path, required=True, help="UTF-8 词法规则文件")
    parser.add_argument("--grammar", type=Path, required=True, help="UTF-8 文法文件")
    parser.add_argument("--out", type=Path, required=True, help="新目录或空目录")
    parser.set_defaults(run=run)


def _read(path: Path) -> tuple[bytes, str]:
    raw = path.read_bytes()
    try:
        return raw, raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise load_error(f"{path} 在字节偏移 {error.start} 处不是有效的 UTF-8") from error


def run(args: Namespace) -> None:
    out = args.out
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise load_error(f"{out} 已存在，请指定新目录或空目录")
    lex, lex_text = _read(args.lex)
    grammar, grammar_text = _read(args.grammar)
    dfa = lexer_gen.generate(lex_text)
    if not hasattr(parser_gen, "generate"):
        raise load_error("缺少 SLR 制表入口 parser_gen.generate，请检查安装的版本")
    slr = parser_gen.generate(grammar_text)
    write_tables(out, dfa, slr, lex, grammar)
    print(f"{out}  已生成 dfa.json、slr.json、manifest.json")
