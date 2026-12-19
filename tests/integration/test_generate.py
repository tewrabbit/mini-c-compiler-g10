"""generate 的命令行、磁盘协议和跨进程验收。"""

import hashlib
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

from minic import cli, parser_gen
from minic.cli.tables import load_tables
from minic.common import CompileError, slr_from_dict

ROOT = Path(__file__).resolve().parents[2]
MICRO = ROOT / "tests/fixtures/micro"
SPECS = ROOT / "specs"
requires_slr = pytest.mark.skipif(
    not hasattr(parser_gen, "generate"), reason="需要 #9 的 parser_gen.generate"
)


def args(lex, grammar, out):
    return ["generate", "--lex", str(lex), "--grammar", str(grammar), "--out", str(out)]


def python(cwd, *arguments):
    return subprocess.run(
        [sys.executable, "-X", "utf8", *arguments],
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        encoding="utf-8",
    )


def check_manifest(out, lex, grammar):
    assert {p.name for p in out.iterdir()} == {"dfa.json", "slr.json", "manifest.json"}
    manifest = json.loads((out / "manifest.json").read_bytes())
    assert type(manifest["version"]) is int and manifest["version"] == 1
    for key, path in [
        ("lex", lex),
        ("grammar", grammar),
        ("dfa", out / "dfa.json"),
        ("slr", out / "slr.json"),
    ]:
        assert manifest[key + "_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


@requires_slr
@pytest.mark.parametrize(
    "lex,grammar",
    [(MICRO / "rules.lex", MICRO / "rules.cfg"), (SPECS / "mini-c.lex", SPECS / "mini-c.cfg")],
)
def test_generate_then_load_in_new_process(tmp_path, lex, grammar):
    for path in (lex, grammar):
        (tmp_path / path.name).write_bytes(path.read_bytes())
    result = python(tmp_path, "-m", "minic", *args(lex.name, grammar.name, "tables"))
    assert result.returncode == 0, result.stderr
    check_manifest(tmp_path / "tables", lex, grammar)
    for path in (lex, grammar):
        (tmp_path / path.name).unlink()
    result = python(
        tmp_path,
        "-c",
        """
import sys
from pathlib import Path
from minic.cli.tables import load_tables
dfa, slr = load_tables(Path('tables'))
assert 'int' in dfa.accept.values()
if sys.argv[1] == 'rules.cfg':
    assert len(slr.rules) == 1
    assert slr.rules[1]['rhs'] == ['int', 'IDENT', ';']
    assert not slr.resolutions
else:
    assert len(slr.rules) == 37
    assert slr.rules[4] == {'lhs': 'StatementList', 'rhs': []}
    decision, = slr.resolutions
    assert 'r16' in decision['candidates'] and decision['lookahead'] == 'else'
    assert decision['chosen'] == slr.action[decision['state']]['else']
    assert decision['chosen'].startswith('s')
""",
        grammar.name,
    )
    assert result.returncode == 0, result.stderr


@requires_slr
def test_undeclared_conflict(tmp_path):
    grammar = tmp_path / "bad.cfg"
    lines = (SPECS / "mini-c.cfg").read_text(encoding="utf-8").splitlines()
    grammar.write_text(
        "\n".join(s for s in lines if not s.startswith("@resolve")), encoding="utf-8"
    )
    result = python(tmp_path, "-m", "minic", *args(SPECS / "mini-c.lex", grammar, "tables"))
    assert result.returncode == 2
    assert "16" in result.stderr and "else" in result.stderr
    assert grammar.name in result.stderr
    assert not (tmp_path / "tables/manifest.json").exists()


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    # 固定语法端的输出，单独验证 CLI。词法端始终从实际输入生成。
    lex, grammar, out = tmp_path / "词法.lex", tmp_path / "语法.cfg", tmp_path / "分析表"
    rules = (MICRO / "rules.lex").read_text(encoding="utf-8").splitlines()
    lex.write_bytes("\r\n".join([*rules, ", keep ,"]).encode())
    grammar.write_bytes((MICRO / "rules.cfg").read_bytes())
    table = slr_from_dict(json.loads((MICRO / "slr.json").read_bytes()))

    def generate(text):
        assert text.splitlines() == grammar.read_text(encoding="utf-8").splitlines()
        return table

    monkeypatch.setattr(parser_gen, "generate", generate, raising=False)
    return lex, grammar, out


@pytest.fixture
def tables(inputs):
    lex, grammar, out = inputs
    out.mkdir()
    assert cli.main(args(*inputs)) == 0
    check_manifest(out, lex, grammar)
    return out


def test_roundtrip_and_no_overwrite(inputs, tables, capsys):
    dfa, slr = load_tables(tables)
    assert "," in dfa.accept.values() and dfa.skip == ["WS"]
    assert slr.action[3]["EOF"] == "r1" and slr.goto[0]["S"] == 4
    before = {p.name: p.read_bytes() for p in tables.iterdir()}
    assert cli.main(args(*inputs)) == 2
    assert str(tables) in capsys.readouterr().err
    assert before == {p.name: p.read_bytes() for p in tables.iterdir()}


def test_new_process_scans_without_rule_files(inputs, tables):
    lex, grammar, _ = inputs
    lex.unlink()
    grammar.unlink()
    result = python(
        tables,
        "-c",
        """import json, sys
from pathlib import Path
from minic.cli.tables import load_tables
from minic.lexer import scan
dfa, _ = load_tables(Path.cwd())
print(json.dumps(scan(sys.argv[1], dfa)))
""",
        (MICRO / "source.mc").read_text(encoding="utf-8"),
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == json.loads((MICRO / "tokens.json").read_bytes())


@pytest.mark.parametrize("replacement", [b"", b"; skip ;"])
def test_missing_terminal(inputs, replacement, capsys):
    lex, _, out = inputs
    original = lex.read_bytes()
    lex.write_bytes(original.replace(b"; keep ;", replacement))
    assert cli.main(args(*inputs)) == 2
    diagnostic = capsys.readouterr().err
    assert ";" in diagnostic and "第 1 条" in diagnostic
    assert not (out / "manifest.json").exists()
    lex.write_bytes(original)
    assert cli.main(args(*inputs)) == 0


def test_lexical_eof_cannot_end_the_program_early(inputs, capsys):
    lex, _, out = inputs
    lex.write_bytes(lex.read_bytes() + b"\nEOF keep end")
    assert cli.main(args(*inputs)) == 2
    assert "EOF" in capsys.readouterr().err
    assert not out.exists()


def test_missing_terminal_is_detected_again_on_load(tables):
    path = tables / "dfa.json"
    data = json.loads(path.read_bytes())
    data["skip"].append(";")
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match=";"):
        load_tables(tables)


def test_unreachable_accept_state_does_not_cover_terminal(tables):
    path = tables / "dfa.json"
    data = json.loads(path.read_bytes())
    del data["edges"][str(data["start"])][";"]
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match=";"):
        load_tables(tables)


def test_unreachable_slr_accept_is_not_a_valid_table(tables):
    path = tables / "slr.json"
    data = json.loads(path.read_bytes())
    data["goto"]["0"].clear()
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match="acc"):
        load_tables(tables)


def test_exit_codes(inputs, capsys):
    lex, _, out = inputs
    assert cli.main(["generate", "--help"]) == 0
    assert cli.main(["generate"]) == 2
    lex.write_bytes(b"\xff")
    assert cli.main(args(*inputs)) == 2
    assert "UTF-8" in capsys.readouterr().err
    lex.unlink()
    assert cli.main(args(*inputs)) == 3
    assert lex.name in capsys.readouterr().err
    assert not out.exists()


def test_lexer_error_has_location(inputs, capsys):
    lex, _, out = inputs
    lex.write_bytes(b"int keep int\n; keep [")
    assert cli.main(args(*inputs)) == 2
    diagnostic = capsys.readouterr().err
    assert "[lexer_gen]" in diagnostic and "第 2 行" in diagnostic and lex.name in diagnostic
    assert not (out / "manifest.json").exists()


def test_write_failure_does_not_publish_manifest(inputs, monkeypatch, capsys):
    _, _, out = inputs
    original = Path.open

    def fail_slr(path, *args, **kwargs):
        if path == out / "slr.json":
            raise PermissionError("slr.json 写入失败")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_slr)
    assert cli.main(args(*inputs)) == 3
    assert "slr.json" in capsys.readouterr().err
    assert (out / "dfa.json").exists()
    assert not (out / "manifest.json").exists()


def test_interrupted_manifest_never_becomes_visible(inputs, monkeypatch):
    _, _, out = inputs
    original = Path.open

    @contextmanager
    def interrupt(path, *args, **kwargs):
        with original(path, *args, **kwargs) as stream:
            if path.name == "manifest.json" and stream.writable():
                stream.write(b'{"version":')
                raise OSError("disk full")
            yield stream

    monkeypatch.setattr(Path, "open", interrupt)
    assert cli.main(args(*inputs)) == 3
    assert {p.name for p in out.iterdir()} == {"dfa.json", "slr.json"}


@pytest.mark.parametrize("name", ["dfa.json", "slr.json"])
def test_table_digest_covers_whitespace(tables, name):
    path = tables / name
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(CompileError, match=name) as error:
        load_tables(tables)
    assert error.value.diagnostic["stage"] == "load"


@pytest.mark.parametrize("version", [2, True, 1.0, "1", None])
def test_manifest_version(tables, version):
    path = tables / "manifest.json"
    data = json.loads(path.read_bytes())
    data["version"] = version
    path.write_bytes(json.dumps(data).encode())
    with pytest.raises(CompileError, match="manifest.json"):
        load_tables(tables)


def test_duplicate_manifest_version_is_ambiguous(tables):
    path = tables / "manifest.json"
    path.write_bytes(path.read_bytes().replace(b"{", b'{"version":2,', 1))
    with pytest.raises(CompileError, match="version"):
        load_tables(tables)


def replace_and_rehash(path, data):
    path.write_bytes(json.dumps(data).encode())
    manifest = path.with_name("manifest.json")
    hashes = json.loads(manifest.read_bytes())
    hashes[path.stem + "_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_bytes(json.dumps(hashes).encode())


@pytest.mark.parametrize(
    "name,field,key,value",
    [
        ("dfa", "edges", "0", {"i": 999}),
        ("dfa", "edges", "0", {"i": True}),
        ("slr", "action", "3", {"EOF": "r0"}),
        ("slr", "action", "0", {"int": "s999"}),
        ("slr", "action", "0", {"int": "acc"}),
        ("slr", "action", "4", {}),
        ("slr", "goto", "0", {"S": 999}),
        ("slr", "rules", "1", {"lhs": "S", "rhs": "int"}),
    ],
)
def test_structural_errors_after_rehash(tables, name, field, key, value):
    path = tables / f"{name}.json"
    data = json.loads(path.read_bytes())
    data[field][key] = value
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match=path.name):
        load_tables(tables)


def test_invalid_reduction_reports_cell_and_missing_rule(tables):
    path = tables / "slr.json"
    data = json.loads(path.read_bytes())
    data["action"]["3"]["EOF"] = "r999"
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match="slr.json") as error:
        load_tables(tables)
    message = str(error.value)
    assert "ACTION[3, EOF]" in message and "r999" in message and "产生式" in message


def test_duplicate_action_is_not_a_conflict(tables):
    path = tables / "slr.json"
    data = json.loads(path.read_bytes())
    data["resolutions"] = [
        dict(state=0, lookahead="int", candidates=["s1", "s1"], chosen="s1", reason="shift")
    ]
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match="resolutions"):
        load_tables(tables)


@requires_slr
def test_conflict_record_must_match_action(tmp_path):
    assert cli.main(args(SPECS / "mini-c.lex", SPECS / "mini-c.cfg", tmp_path)) == 0
    path = tmp_path / "slr.json"
    data = json.loads(path.read_bytes())
    data["resolutions"][0]["chosen"] = "r16"
    replace_and_rehash(path, data)
    with pytest.raises(CompileError, match="resolutions"):
        load_tables(tmp_path)
