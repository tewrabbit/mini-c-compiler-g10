"""在独立进程中调用项目的制表和编译入口。"""

import base64
import io
import json
import sys
import zipfile
from argparse import Namespace
from contextlib import redirect_stdout
from dataclasses import asdict
from pathlib import Path

from minic.cli import compile as compiler
from minic.cli import generate
from minic.common import CompileError
from minic.lexer import scan
from minic.lexer_gen.dfa import determinize
from minic.lexer_gen.generator import _build_dfas
from minic.lexer_gen.nfa import build_nfa
from minic.parser_gen.grammar import load_grammar
from minic.parser_gen.items import canonical_collection
from minic.parser_gen.sets import compute_sets


def describe(lex, grammar):
    nfa = build_nfa(lex)
    dfa = determinize(nfa)
    cfg = load_grammar(grammar)
    nullable, first, follow = compute_sets(cfg)
    states, _ = canonical_collection(cfg)
    items = []
    for state in states:
        rows = []
        for item in sorted(state, key=lambda x: (x.number, x.dot)):
            rule = cfg.rules.get(item.number)
            lhs = rule.lhs if rule else cfg.augmented_lhs
            rhs = list(rule.rhs) if rule else [cfg.start]
            rhs.insert(item.dot, "·")
            rows.append([item.number, lhs, " ".join(rhs)])
        items.append(rows)
    return {
        "nfa": {
            "start": nfa.start,
            "edges": {i: {c: sorted(v) for c, v in row.items()} for i, row in nfa.edges.items()},
            "epsilon": {i: sorted(v) for i, v in nfa.epsilon.items()},
            "accept": {i: r.kind for i, r in nfa.accept.items()},
            "priority": {i: r.priority for i, r in nfa.accept.items()},
        },
        "raw": asdict(dfa),
        "items": items,
        "sets": [
            [k, k in nullable, sorted(first[k]), sorted(follow[k])]
            for k in sorted(cfg.nonterminals)
        ],
    }


def compare_scans(lex, source):
    before, after = _build_dfas(lex)
    valid = Path(__file__).resolve().parents[1] / "tests" / "valid"
    cases = [source, "= == < <= > >= !=", "int a,b;", "\n", "@", "!"]
    cases.extend(
        (valid / name).read_text("utf8") for name in ("keywords.mc", "comparisons.mc", "smoke.mc")
    )

    def outcome(text, table):
        try:
            return scan(text, table)
        except CompileError as exc:
            return exc.diagnostic

    return {
        "total": len(cases),
        "passed": sum(outcome(text, before) == outcome(text, after) for text in cases),
        "before": len(before.edges),
        "after": len(after.edges),
    }


def process(folder, build, only, compare=False):
    source = folder / "main.mc"
    lex = folder / "mini-c.lex"
    grammar = folder / "mini-c.cfg"
    tables = build / "tables"
    out = folder / "output"
    meta = build / "analysis.json"
    result = {}
    paths = [lex, grammar]
    if not only:
        paths.append(source)
    try:
        if not meta.exists():
            generate.run(Namespace(lex=lex, grammar=grammar, out=tables))
            info = describe(lex.read_text("utf8"), grammar.read_text("utf8"))
            meta.write_text(json.dumps(info), encoding="utf8")
        result["meta"] = json.loads(meta.read_bytes())
        paths.extend(sorted(tables.iterdir()))
        if not only:
            if compare:
                result["comparison"] = compare_scans(
                    lex.read_text("utf8"), source.read_text("utf8")
                )
            compiler.run(Namespace(source=source, tables=tables, out=out))
    except CompileError as exc:
        result["error"] = exc.diagnostic
    if out.exists():
        paths.extend(sorted(out.iterdir()))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            prefix = "tables/" if path.parent == tables else "output/" if path.parent == out else ""
            archive.write(path, prefix + path.name)
            if path.suffix == ".json":
                result[path.stem] = json.loads(path.read_bytes())
            elif path.name == "ir.txt":
                result["text"] = path.read_text("utf8")
            elif path.name == "ast.svg":
                result["svg"] = path.read_text("utf8")
        if "error" in result and "diagnostics" not in result:
            archive.writestr("diagnostics.json", json.dumps([result["error"]], ensure_ascii=False))
    result["archive"] = base64.b64encode(buf.getvalue()).decode()
    (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")


def scan_sample():
    try:
        _, table = _build_dfas(Path("mini-c.lex").read_text("utf8"))
        result = {
            "scanDfa": asdict(table),
            "tokens": scan(Path("main.mc").read_text("utf8"), table),
        }
    except CompileError as exc:
        result = {"error": exc.diagnostic}
    Path("result.json").write_text(json.dumps(result), encoding="utf8")


if __name__ == "__main__":
    with redirect_stdout(io.StringIO()):
        try:
            if sys.argv[2] == "scan":
                scan_sample()
            else:
                process(
                    Path.cwd(),
                    Path(sys.argv[1]),
                    sys.argv[2] == "generate",
                    sys.argv[2] == "compare",
                )
        except (RecursionError, IndexError, KeyError, ValueError, TypeError) as exc:
            reason = (
                "嵌套过深，请缩短输入"
                if isinstance(exc, RecursionError)
                else "请检查文法编号和 AST 映射"
            )
            Path("result.json").write_text(
                json.dumps({"error": {"stage": "engine", "message": reason}}), encoding="utf8"
            )
