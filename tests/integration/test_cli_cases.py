"""通过独立进程核对命令行编译的产物、退出码与首错。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest
from conftest import CASES, TESTS_DIR

ROOT = TESTS_DIR.parent
SMOKE = TESTS_DIR / "fixtures" / "smoke"
DEMO_IR = TESTS_DIR / "fixtures" / "demo" / "ir.txt"
PARSE_ERROR_TOKENS = TESTS_DIR / "fixtures" / "parse_error_tokens.json"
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
TEMPORARY = re.compile(r"%t[0-9]+")


@dataclass(frozen=True)
class CompileRun:
    case_id: str
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    out: Path
    files: frozenset[str]

    def context(self) -> str:
        return (
            f"用例 {self.case_id}，命令 {' '.join(self.command)}，"
            f"退出码 {self.returncode}，产物 {sorted(self.files)}"
        )


def _environment() -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def _run(
    cwd: Path, arguments: list[str], timeout: int = 60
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


@pytest.fixture(scope="module")
def generated_tables(tmp_path_factory: pytest.TempPathFactory) -> Path:
    base = tmp_path_factory.mktemp("generated")
    out = base / "tables"
    command, completed = _run(
        base,
        [
            "generate",
            "--lex",
            str(ROOT / "specs" / "mini-c.lex"),
            "--grammar",
            str(ROOT / "specs" / "mini-c.cfg"),
            "--out",
            str(out),
        ],
        timeout=120,
    )
    assert completed.returncode == 0, f"命令 {' '.join(command)} 失败：{completed.stderr}"
    assert {path.name for path in out.iterdir()} == {"dfa.json", "slr.json", "manifest.json"}
    return out


def _compile(case_id: str, source: Path, tables: Path, out: Path, cwd: Path) -> CompileRun:
    command, completed = _run(
        cwd, ["compile", str(source), "--tables", str(tables), "--out", str(out)]
    )
    files = frozenset(path.name for path in out.iterdir()) if out.is_dir() else frozenset()
    return CompileRun(
        case_id=case_id,
        command=command,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        out=out,
        files=files,
    )


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cst_items(cst: dict[str, Any]) -> tuple[list[int], list[int]]:
    rules: list[int] = []
    leaves: list[int] = []
    stack = [cst]
    while stack:
        node = stack.pop()
        if "token" in node:
            leaves.append(node["token"])
        else:
            rules.append(node["rule"])
            stack.extend(reversed(node["children"]))
    return rules, leaves


def _ast_nodes(root: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    stack = [root]
    while stack:
        node = stack.pop()
        result.append(node)
        stack.extend(reversed(node["children"]))
    return result


def _label(node: dict[str, Any]) -> str:
    value = node["value"]
    if value is None or value == "":
        return node["kind"]
    return f"{node['kind']} {value}"


def _ast_shape(node: dict[str, Any]) -> tuple[str, str, tuple[Any, ...]]:
    return (
        node["kind"],
        _label(node),
        tuple(_ast_shape(child) for child in node["children"]),
    )


def _check_svg(path: Path, root: dict[str, Any]) -> None:
    svg = ElementTree.parse(path).getroot()
    nodes: dict[str, ElementTree.Element] = {}
    edges: list[ElementTree.Element] = []
    for element in svg.iter():
        if "data-node" in element.attrib:
            node_id = element.attrib["data-node"]
            assert node_id not in nodes, f"SVG 节点标识重复: {node_id}"
            nodes[node_id] = element
        if "data-from" in element.attrib:
            edges.append(element)

    ast_nodes = _ast_nodes(root)
    assert len(nodes) == len(ast_nodes), (
        f"SVG 节点数 {len(nodes)} 与 AST 节点数 {len(ast_nodes)} 不一致"
    )
    assert len(edges) == len(ast_nodes) - 1, (
        f"SVG 边数 {len(edges)} 与 AST 边数 {len(ast_nodes) - 1} 不一致"
    )
    children: dict[str, list[str]] = {}
    targets: set[str] = set()
    for edge in edges:
        source = edge.attrib["data-from"]
        target = edge.attrib["data-to"]
        assert source in nodes and target in nodes, f"SVG 边引用未知节点: {source} -> {target}"
        children.setdefault(source, []).append(target)
        targets.add(target)
    roots = [node_id for node_id in nodes if node_id not in targets]
    assert len(roots) == 1, f"SVG 根节点数量为 {len(roots)}"

    def build(node_id: str) -> tuple[str, str, tuple[Any, ...]]:
        element = nodes[node_id]
        return (
            element.attrib["data-kind"],
            element.attrib["data-label"],
            tuple(build(child) for child in children.get(node_id, [])),
        )

    assert build(roots[0]) == _ast_shape(root), "SVG 的父子关系与 AST 不一致"


def _check_success(
    run: CompileRun, case: dict[str, Any]
) -> tuple[list[Any], Any, list[Any], set[int]]:
    assert run.returncode == 0, f"{run.context()}：预期退出码 0"
    assert run.files == OUTPUT_FILES, f"{run.context()}：应生成 {sorted(OUTPUT_FILES)}"
    assert run.stderr == "", f"{run.context()}：成功时不应写标准错误"

    tokens = _read_json(run.out / "tokens.json")
    assert isinstance(tokens, list) and tokens, f"{run.context()}：Token 为空"
    assert tokens[-1]["kind"] == "EOF" and tokens[-1]["lexeme"] == "", (
        f"{run.context()}：最后一个 Token 应为 EOF"
    )
    assert all(set(token) == {"kind", "lexeme", "line", "column"} for token in tokens)

    cst = _read_json(run.out / "cst.json")
    rules, leaves = _cst_items(cst)
    assert leaves == list(range(len(tokens) - 1)), f"{run.context()}：CST 叶子未覆盖全部有效 Token"

    root = _read_json(run.out / "ast.json")
    nodes = _ast_nodes(root)
    assert all(set(node) == {"kind", "value", "at", "children"} for node in nodes)
    assert all(0 <= node["at"] < len(tokens) for node in nodes)

    quads = _read_json(run.out / "ir.json")
    assert isinstance(quads, list)
    assert all(set(quad) == {"op", "arg1", "arg2", "result"} for quad in quads)
    text = (run.out / "ir.txt").read_text(encoding="utf-8")
    if quads:
        assert text.endswith("\n"), f"{run.context()}：ir.txt 缺少末尾换行"
        assert len(text.splitlines()) == len(quads), f"{run.context()}：ir.txt 行数与四元式不一致"
    else:
        assert text == "", f"{run.context()}：无四元式时 ir.txt 应为空"

    assert _read_json(run.out / "diagnostics.json") == [], f"{run.context()}：诊断应为空"
    _check_svg(run.out / "ast.svg", root)

    if case["id"] == "smoke":
        for name in ("tokens.json", "cst.json", "ast.json", "ir.json"):
            assert _read_json(run.out / name) == _read_json(SMOKE / name), (
                f"{run.context()}：{name} 与参考数据不一致"
            )
        assert (run.out / "ir.txt").read_bytes() == (SMOKE / "ir.txt").read_bytes()
        assert len(tokens) == 15, f"{run.context()}：smoke 应有 14 个有效 Token 和 1 个 EOF"
    if case["id"] == "demo":
        assert (run.out / "ir.txt").read_bytes() == DEMO_IR.read_bytes(), (
            f"{run.context()}：demo 指令与参考文件不一致"
        )
    if case["id"] == "nearest_else":
        outer = root["children"][1]
        assert outer["kind"] == "If" and len(outer["children"]) == 2, (
            f"{run.context()}：外层 If 应有两个孩子"
        )
        inner = outer["children"][1]
        assert inner["kind"] == "If" and len(inner["children"]) == 3, (
            f"{run.context()}：内层 If 应有三个孩子"
        )
    return tokens, root, quads, set(rules)


def _check_error(run: CompileRun, case: dict[str, Any], case_path: Path) -> None:
    expected = case["expect"]
    stage, line, column = expected["stage"], expected["line"], expected["column"]
    wanted_files = frozenset({"diagnostics.json"})
    if stage == "parse":
        wanted_files = frozenset({"diagnostics.json", "tokens.json"})
    assert run.returncode == 1, f"{run.context()}：预期退出码 1"
    assert run.files == wanted_files, f"{run.context()}：失败后应保留 {sorted(wanted_files)}"
    assert f"[{stage}]" in run.stderr, f"{run.context()}：标准错误缺少阶段 {stage}"
    assert f"第 {line} 行第 {column} 列" in run.stderr, f"{run.context()}：标准错误缺少首错位置"
    assert case_path.name in run.stderr, f"{run.context()}：标准错误缺少源文件路径"

    diagnostics = _read_json(run.out / "diagnostics.json")
    assert isinstance(diagnostics, list) and len(diagnostics) == 1, (
        f"{run.context()}：diagnostics.json 应只有一条诊断"
    )
    diagnostic = diagnostics[0]
    assert diagnostic["stage"] == stage, (
        f"{run.context()}：诊断阶段不一致，预期 {stage!r}，实际 {diagnostic['stage']!r}"
    )
    actual_position = (diagnostic["line"], diagnostic["column"])
    assert actual_position == (line, column), (
        f"{run.context()}：诊断位置不一致，预期 {(line, column)}，实际 {actual_position}"
    )
    if stage == "parse":
        tokens = _read_json(run.out / "tokens.json")
        expected_tokens = _read_json(PARSE_ERROR_TOKENS)[case["id"]]
        assert tokens == expected_tokens, f"{run.context()}：语法错误后保留的 Token 序列与预期不符"


def _temporary_order(quads: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for quad in quads:
        for field in ("arg1", "arg2", "result"):
            value = quad[field]
            if isinstance(value, str) and TEMPORARY.fullmatch(value) and value not in seen:
                seen.append(value)
    return seen


def test_cli_case(
    case: dict[str, Any],
    case_path: Path,
    generated_tables: Path,
    tmp_path: Path,
) -> None:
    run = _compile(case["id"], case_path, generated_tables, tmp_path / "out", tmp_path)
    if case["expect"]["stage"] == "ok":
        _check_success(run, case)
    else:
        _check_error(run, case, case_path)


def test_valid_csts_cover_all_37_rules(generated_tables: Path, tmp_path: Path) -> None:
    covered: set[int] = set()
    for record in CASES:
        if record["expect"]["stage"] != "ok":
            continue
        run = _compile(
            record["id"],
            TESTS_DIR / record["file"],
            generated_tables,
            tmp_path / record["id"],
            tmp_path,
        )
        _, _, _, rules = _check_success(run, record)
        covered |= rules
    missing = sorted(set(range(1, 38)) - covered)
    assert not missing, f"合法 CST 的产生式并集缺少 {missing}，实际为 {sorted(covered)}"


def test_smoke_repeats_are_identical_and_restart_temporaries(
    generated_tables: Path, tmp_path: Path
) -> None:
    record = next(record for record in CASES if record["id"] == "smoke")
    source = TESTS_DIR / record["file"]
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    for out in (first, second):
        run = _compile("smoke", source, generated_tables, out, tmp_path)
        _, _, quads, _ = _check_success(run, record)
        temporaries = _temporary_order(quads)
        assert temporaries, f"{run.context()}：没有临时量"
        expected = [f"%t{index}" for index in range(1, len(temporaries) + 1)]
        assert temporaries == expected, f"{run.context()}：临时量应从 %t1 依次编号"
    for name in OUTPUT_FILES:
        assert (first / name).read_bytes() == (second / name).read_bytes(), (
            f"smoke 在两个空目录重复运行后 {name} 不一致"
        )
