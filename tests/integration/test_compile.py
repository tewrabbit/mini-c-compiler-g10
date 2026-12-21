"""compile 的跨进程产物、退出码和首错边界。"""

import json
import os
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

import pytest

from minic import cli, visualization

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"
SMOKE = TESTS / "fixtures/smoke"
OUTPUTS = {
    "tokens.json",
    "cst.json",
    "ast.json",
    "ast.svg",
    "ir.json",
    "ir.txt",
    "diagnostics.json",
}


def read(path):
    return json.loads(path.read_bytes())


def command(source, tables, out):
    return ["compile", str(source), "--tables", str(tables), "--out", str(out)]


def run(cwd, *args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "minic", *args],
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )


def check_smoke(out):
    assert {p.name for p in out.iterdir()} == OUTPUTS
    for name in ("tokens.json", "cst.json", "ast.json", "ir.json"):
        assert read(out / name) == read(SMOKE / name), name
    assert (out / "ir.txt").read_bytes() == (SMOKE / "ir.txt").read_bytes()
    assert read(out / "diagnostics.json") == []
    svg = ElementTree.parse(out / "ast.svg")
    assert [node.get("data-kind") for node in svg.findall(".//*[@data-node]")] == [
        "Program",
        "VarDecl",
        "Binary",
        "Number",
        "Binary",
        "Number",
        "Number",
        "Write",
        "Identifier",
    ]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    base = tmp_path_factory.mktemp("generate")
    for name in ("mini-c.lex", "mini-c.cfg"):
        (base / name).write_bytes((ROOT / "specs" / name).read_bytes())
    result = run(
        base, "generate", "--lex", "mini-c.lex", "--grammar", "mini-c.cfg", "--out", "tables"
    )
    assert result.returncode == 0, result.stderr
    (base / "mini-c.lex").unlink()
    (base / "mini-c.cfg").unlink()
    return base / "tables"


def test_separate_processes_use_only_tables(tmp_path, generated):
    out = tmp_path / "编译 结果"
    out.mkdir()
    result = run(tmp_path, *command(TESTS / "valid/smoke.mc", generated, out))
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    check_smoke(out)


@pytest.mark.parametrize(
    "name,stage,column,found",
    [
        ("illegal", "lex", 7, "@"),
        ("semicolon", "parse", 1, "write"),
    ],
)
def test_first_source_error(tmp_path, generated, name, stage, column, found):
    out = tmp_path / "out"
    result = run(tmp_path, *command(TESTS / f"invalid/{name}.mc", generated, out))
    assert result.returncode == 1, result.stderr
    assert f"[{stage}]" in result.stderr and f"{name}.mc" in result.stderr
    expected = {"diagnostics.json"}
    if stage == "parse":
        assert "write(x);" in result.stderr
        expected.add("tokens.json")
        kinds = [t["kind"] for t in read(out / "tokens.json")]
        assert kinds == ["int", "IDENT", "=", "NUMBER", "write", "(", "IDENT", ")", ";", "EOF"]
    assert {p.name for p in out.iterdir()} == expected
    (error,) = read(out / "diagnostics.json")
    assert (error["stage"], error["line"], error["column"], error["found"]) == (
        stage,
        2,
        column,
        found,
    )


@pytest.fixture
def tables(tmp_path, generated):
    return shutil.copytree(generated, tmp_path / "tables")


@pytest.fixture
def pipeline(generated, tmp_path):
    return command(TESTS / "valid/smoke.mc", generated, tmp_path / "out")


def test_pipeline_and_existing_directory(pipeline, tmp_path, capsys):
    out = tmp_path / "out"
    assert cli.main(pipeline) == 0
    check_smoke(out)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert cli.main(pipeline) == 2
    assert str(out) in capsys.readouterr().err
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}


@pytest.mark.parametrize("name", ["manifest.json", "dfa.json", "slr.json"])
def test_bad_tables_create_no_output(tmp_path, tables, name, capsys):
    path = tables / name
    path.write_bytes(b"{}")
    out = tmp_path / "out"
    assert cli.main(command(TESTS / "valid/smoke.mc", tables, out)) == 2
    assert name in capsys.readouterr().err
    assert not out.exists()


def test_table_replaced_by_directory_is_invalid(tmp_path, tables, capsys):
    path = tables / "slr.json"
    path.unlink()
    path.mkdir()
    out = tmp_path / "out"
    assert cli.main(command(TESTS / "valid/smoke.mc", tables, out)) == 2
    assert "slr.json" in capsys.readouterr().err
    assert not out.exists()


def test_missing_source_is_io_failure(tmp_path, tables, capsys):
    out = tmp_path / "out"
    assert cli.main(command(tmp_path / "missing.mc", tables, out)) == 3
    assert "missing.mc" in capsys.readouterr().err
    assert not out.exists()


def test_missing_table_is_an_invalid_bundle(tmp_path, tables, capsys):
    (tables / "slr.json").unlink()
    out = tmp_path / "out"
    assert cli.main(command(TESTS / "valid/smoke.mc", tables, out)) == 2
    assert "slr.json" in capsys.readouterr().err
    assert not out.exists()


def test_bad_reference_is_reported_once(tmp_path, tables, capsys):
    path = tables / "slr.json"
    data = read(path)
    row = next(row for row in data["action"].values() if row.get("EOF", "").startswith("r"))
    row["EOF"] = "r999"
    path.write_bytes(json.dumps(data).encode())
    manifest = tables / "manifest.json"
    values = read(manifest)
    values["slr_sha256"] = sha256(path.read_bytes()).hexdigest()
    manifest.write_bytes(json.dumps(values).encode())
    out = tmp_path / "out"
    assert cli.main(command(TESTS / "valid/smoke.mc", tables, out)) == 2
    stderr = capsys.readouterr().err
    assert stderr.count("r999") == 1 and "slr.json" in stderr
    assert not out.exists()


def test_invalid_utf8_locates_first_invalid_byte(generated, tmp_path):
    source = tmp_path / "bad.mc"
    source.write_bytes(b"int x;\r\nwrite(\xff);")
    assert cli.main(command(source, generated, tmp_path / "out")) == 1
    (error,) = read(tmp_path / "out/diagnostics.json")
    assert (error["stage"], error["line"], error["column"]) == ("lex", 2, 7)
    assert "UTF-8" in error["message"]


def test_lex_error_normalizes_line_endings(generated, tmp_path, capsys):
    source = tmp_path / "换行.mc"
    source.write_bytes(b"int x;\r\nwrite(x);\rx = x @ 2;")
    out = tmp_path / "out"
    assert cli.main(command(source, generated, out)) == 1
    assert {p.name for p in out.iterdir()} == {"diagnostics.json"}
    (error,) = read(out / "diagnostics.json")
    assert (error["stage"], error["line"], error["column"]) == ("lex", 3, 7)
    assert "x = x @ 2;" in capsys.readouterr().err


def test_demo_emits_control_flow_in_new_process(tmp_path, generated):
    out = tmp_path / "out"
    result = run(tmp_path, *command(TESTS / "valid/demo.mc", generated, out))
    assert result.returncode == 0, result.stderr
    assert {p.name for p in out.iterdir()} == OUTPUTS
    assert read(out / "diagnostics.json") == []
    assert (out / "ir.txt").read_bytes() == (TESTS / "fixtures/demo/ir.txt").read_bytes()


def test_render_failure_preserves_completed_stages(pipeline, tmp_path, monkeypatch, capsys):
    def fail(root):
        raise RuntimeError("绘制失败")

    monkeypatch.setattr(visualization, "render_svg", fail)
    assert cli.main(pipeline) == 3
    assert "[render]" in capsys.readouterr().err
    out = tmp_path / "out"
    assert read(out / "diagnostics.json")[0]["stage"] == "render"
    for name in ("tokens.json", "cst.json", "ast.json"):
        assert read(out / name) == read(SMOKE / name)
    assert {p.name for p in out.iterdir()} == {
        "tokens.json",
        "cst.json",
        "ast.json",
        "diagnostics.json",
    }


def test_disk_failure_stops_later_stages(pipeline, tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    original = Path.open

    def fail(path, *args, **kwargs):
        if path == out / "cst.json":
            raise PermissionError("disk full")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail)
    assert cli.main(pipeline) == 3
    stderr = capsys.readouterr().err
    assert "[io]" in stderr and "cst.json" in stderr
    assert {p.name for p in out.iterdir()} == {"tokens.json", "diagnostics.json"}
    assert read(out / "tokens.json") == read(SMOKE / "tokens.json")
    assert read(out / "diagnostics.json")[0]["stage"] == "io"


def test_diagnostic_write_failure_keeps_first_position(generated, tmp_path, monkeypatch, capsys):
    args = command(TESTS / "invalid/illegal.mc", generated, tmp_path / "out")
    original = Path.open

    def fail(path, *args, **kwargs):
        if path.name == "diagnostics.json":
            raise PermissionError("disk full")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail)
    assert cli.main(args) == 3
    stderr = capsys.readouterr().err
    assert "diagnostics.json" in stderr and "[io]" in stderr
    assert "[lex]" in stderr and "第 2 行第 7 列" in stderr
    assert not list((tmp_path / "out").iterdir())
