"""验证规则替换、表损坏和输出目录边界。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "specs"
TESTS = ROOT / "tests"
OUTPUT_FILES = frozenset(
    {
        "tokens.json",
        "cst.json",
        "ast.json",
        "ast.svg",
        "ir.json",
        "ir.txt",
        "diagnostics.json",
    }
)


@dataclass(frozen=True)
class CompileResult:
    command: list[str]
    returncode: int
    stderr: str
    out: Path
    files: frozenset[str]

    def context(self) -> str:
        return f"命令 {' '.join(self.command)}，退出码 {self.returncode}，产物 {sorted(self.files)}"


def _environment() -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def _run(
    cwd: Path, arguments: list[str], timeout: int = 120
) -> tuple[list[str], subprocess.CompletedProcess[str]]:
    command = [sys.executable, "-X", "utf8", "-m", "minic", *arguments]
    completed = subprocess.run(
        command,
        cwd=cwd,
        env=_environment(),
        capture_output=True,
        encoding="utf-8",
        timeout=timeout,
    )
    return command, completed


def _compile(cwd: Path, source: Path, tables: Path, out: Path) -> CompileResult:
    command, completed = _run(
        cwd, ["compile", str(source), "--tables", str(tables), "--out", str(out)]
    )
    files = frozenset(path.name for path in out.iterdir()) if out.is_dir() else frozenset()
    return CompileResult(
        command=command,
        returncode=completed.returncode,
        stderr=completed.stderr,
        out=out,
        files=files,
    )


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _generate(base: Path, lex_text: str, grammar_text: str) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    lex_path = base / "mini-c.lex"
    grammar_path = base / "mini-c.cfg"
    lex_path.write_text(lex_text, encoding="utf-8")
    grammar_path.write_text(grammar_text, encoding="utf-8")
    out = base / "tables"
    command, completed = _run(
        base,
        [
            "generate",
            "--lex",
            str(lex_path),
            "--grammar",
            str(grammar_path),
            "--out",
            str(out),
        ],
    )
    assert completed.returncode == 0, f"命令 {' '.join(command)} 失败：{completed.stderr}"
    assert {path.name for path in out.iterdir()} == {
        "dfa.json",
        "slr.json",
        "manifest.json",
    }
    lex_path.unlink()
    grammar_path.unlink()
    assert not lex_path.exists() and not grammar_path.exists()
    return out


@pytest.fixture(scope="module")
def rule_tables(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("rebuild")
    original_lex = (SPECS / "mini-c.lex").read_text(encoding="utf-8")
    original_grammar = (SPECS / "mini-c.cfg").read_text(encoding="utf-8")
    replaced_lex = original_lex.replace("write      keep   write", "write      keep   print")
    assert replaced_lex != original_lex
    shortened_grammar = (
        "\n".join(line for line in original_grammar.splitlines() if not line.startswith("(30)"))
        + "\n"
    )
    assert "(30)" not in shortened_grammar

    variants = {
        "A": (original_lex, original_grammar),
        "B": (replaced_lex, original_grammar),
        "C": (original_lex, shortened_grammar),
    }
    return {
        name: _generate(base / name, lex_text, grammar_text)
        for name, (lex_text, grammar_text) in variants.items()
    }


def _assert_parse_error(result: CompileResult, line: int, column: int, found: str) -> None:
    assert result.returncode == 1, result.context()
    assert result.files == frozenset({"diagnostics.json", "tokens.json"}), result.context()
    assert "[parse]" in result.stderr, result.context()
    assert f"第 {line} 行第 {column} 列" in result.stderr, result.context()
    diagnostic = _read_json(result.out / "diagnostics.json")[0]
    assert diagnostic["stage"] == "parse", result.context()
    assert (diagnostic["line"], diagnostic["column"]) == (line, column), result.context()
    assert diagnostic["found"] == found, result.context()


def test_rule_variants_change_only_matching_tables(
    rule_tables: dict[str, Path], tmp_path: Path
) -> None:
    original_lex = (SPECS / "mini-c.lex").read_bytes()
    original_grammar = (SPECS / "mini-c.cfg").read_bytes()
    work = tmp_path / "work"
    work.mkdir()
    print_source = work / "print.mc"
    print_source.write_text("print(1);\n", encoding="utf-8")
    write_source = work / "write.mc"
    write_source.write_text("write(5-1);\n", encoding="utf-8")

    print_a = _compile(work, print_source, rule_tables["A"], tmp_path / "out" / "print-A")
    _assert_parse_error(print_a, 1, 6, "(")

    print_b = _compile(work, print_source, rule_tables["B"], tmp_path / "out" / "print-B")
    assert print_b.returncode == 0, print_b.context()
    assert print_b.files == OUTPUT_FILES, print_b.context()
    assert _read_json(print_b.out / "diagnostics.json") == []
    tokens = _read_json(print_b.out / "tokens.json")
    assert [(token["kind"], token["lexeme"]) for token in tokens] == [
        ("write", "print"),
        ("(", "("),
        ("NUMBER", "1"),
        (")", ")"),
        (";", ";"),
        ("EOF", ""),
    ]

    write_a = _compile(work, write_source, rule_tables["A"], tmp_path / "out" / "write-A")
    assert write_a.returncode == 0, write_a.context()
    assert write_a.files == OUTPUT_FILES, write_a.context()
    assert _read_json(write_a.out / "diagnostics.json") == []

    write_c = _compile(work, write_source, rule_tables["C"], tmp_path / "out" / "write-C")
    _assert_parse_error(write_c, 1, 8, "-")

    for original, source, name in (
        (print_a, print_source, "print-A-again"),
        (write_a, write_source, "write-A-again"),
    ):
        again = _compile(work, source, rule_tables["A"], tmp_path / "out" / name)
        assert again.returncode == original.returncode, again.context()
        assert again.files == original.files, again.context()
        for file_name in original.files:
            assert (again.out / file_name).read_bytes() == (
                original.out / file_name
            ).read_bytes(), f"{again.context()}：切回 A 后 {file_name} 与首次结果不同"

    assert (SPECS / "mini-c.lex").read_bytes() == original_lex
    assert (SPECS / "mini-c.cfg").read_bytes() == original_grammar


def test_missing_resolve_reports_conflict_without_manifest(tmp_path: Path) -> None:
    grammar = (SPECS / "mini-c.cfg").read_text(encoding="utf-8")
    grammar = (
        "\n".join(line for line in grammar.splitlines() if not line.startswith("@resolve")) + "\n"
    )
    lex_path = tmp_path / "mini-c.lex"
    grammar_path = tmp_path / "mini-c.cfg"
    lex_path.write_text((SPECS / "mini-c.lex").read_text(encoding="utf-8"), encoding="utf-8")
    grammar_path.write_text(grammar, encoding="utf-8")
    out = tmp_path / "tables"
    command, completed = _run(
        tmp_path,
        [
            "generate",
            "--lex",
            str(lex_path),
            "--grammar",
            str(grammar_path),
            "--out",
            str(out),
        ],
    )

    assert completed.returncode == 2, f"命令 {' '.join(command)}：{completed.stderr}"
    assert "[parser_gen]" in completed.stderr
    assert "16" in completed.stderr and "else" in completed.stderr
    assert grammar_path.name in completed.stderr
    assert not (out / "manifest.json").exists()


@pytest.mark.parametrize("table_name", ["dfa.json", "slr.json"])
def test_corrupted_table_bytes_create_no_output(
    rule_tables: dict[str, Path], tmp_path: Path, table_name: str
) -> None:
    tables = tmp_path / "tables"
    shutil.copytree(rule_tables["A"], tables)
    path = tables / table_name
    path.write_bytes(path.read_bytes() + b" ")
    source = tmp_path / "write.mc"
    source.write_text("write(5-1);\n", encoding="utf-8")
    out = tmp_path / "out"
    result = _compile(tmp_path, source, tables, out)

    assert result.returncode == 2, result.context()
    assert table_name in result.stderr, result.context()
    assert not out.exists(), result.context()


def test_existing_output_directory_is_preserved(
    rule_tables: dict[str, Path], tmp_path: Path
) -> None:
    source = tmp_path / "write.mc"
    source.write_text("write(5-1);\n", encoding="utf-8")
    out = tmp_path / "out"
    first = _compile(tmp_path, source, rule_tables["A"], out)
    assert first.returncode == 0, first.context()
    assert first.files == OUTPUT_FILES, first.context()
    before = {path.name: path.read_bytes() for path in out.iterdir()}

    second = _compile(tmp_path, source, rule_tables["A"], out)
    assert second.returncode == 2, second.context()
    assert str(out) in second.stderr, second.context()
    assert {path.name: path.read_bytes() for path in out.iterdir()} == before


def test_demo_svg_is_self_contained(rule_tables: dict[str, Path], tmp_path: Path) -> None:
    source = TESTS / "valid" / "demo.mc"
    out = tmp_path / "out"
    result = _compile(tmp_path, source, rule_tables["A"], out)

    assert result.returncode == 0, result.context()
    assert result.files == OUTPUT_FILES, result.context()
    svg = ElementTree.parse(out / "ast.svg").getroot()
    for element in svg.iter():
        assert not element.tag.endswith("}image"), "SVG 不应引用外部图片"
        assert not element.tag.endswith("}script"), "SVG 不应包含脚本"
        assert not any(name.endswith("href") for name in element.attrib), "SVG 不应引用外部资源"
    graph = (out / "ast.svg").read_text(encoding="utf-8")
    assert "@import" not in graph and "url(" not in graph
