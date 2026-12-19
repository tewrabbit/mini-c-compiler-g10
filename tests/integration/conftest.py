"""用例索引的校验、加载与参数化夹具。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parents[1]
CASES_FILE = TESTS_DIR / "cases.json"
STAGES = {"ok", "lex", "parse"}
ERROR_FIELDS = ("line", "column")


class CaseIndexError(ValueError):
    """用例索引或源文件目录不满足约定。"""


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def load_case_index(index_path: Path = CASES_FILE) -> list[dict[str, Any]]:
    """读取并校验索引，返回原记录列表；错误信息包含具体 ID 和路径。"""

    index_path = index_path.resolve()
    tests_dir = index_path.parent
    label = f"用例索引 {index_path}"
    try:
        raw = index_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CaseIndexError(f"{label}: 无法读取: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CaseIndexError(
            f"{label}: JSON 格式错误，第 {exc.lineno} 行第 {exc.colno} 列"
        ) from exc
    if not isinstance(data, list):
        raise CaseIndexError(f"{label}: 顶层必须是数组")

    records: list[dict[str, Any]] = []
    ids: dict[str, dict[str, Any]] = {}
    paths: dict[str, dict[str, Any]] = {}
    for position, record in enumerate(data, start=1):
        if not isinstance(record, dict):
            raise CaseIndexError(f"{label} 第 {position} 条: 记录必须是对象")
        case_id = record.get("id")
        file_name = record.get("file")
        expect = record.get("expect")
        if not isinstance(case_id, str) or not case_id:
            raise CaseIndexError(f"{label} 第 {position} 条: id 必须是非空字符串")
        if not isinstance(file_name, str) or not file_name:
            raise CaseIndexError(f"{label} 第 {position} 条 {case_id}: file 必须是非空字符串")
        if case_id in ids:
            previous = ids[case_id]
            raise CaseIndexError(
                f"{label} 第 {position} 条: 重复 ID {case_id!r}，文件 {file_name} 与 {previous['file']}"
            )
        ids[case_id] = record
        if not isinstance(expect, dict):
            raise CaseIndexError(f"{label} 用例 {case_id} ({file_name}): expect 必须是对象")
        stage = expect.get("stage")
        if stage not in STAGES:
            raise CaseIndexError(
                f"{label} 用例 {case_id} ({file_name}): 阶段 {stage!r} 无效"
            )
        if stage != "ok":
            for field in ERROR_FIELDS:
                if not _is_positive_int(expect.get(field)):
                    raise CaseIndexError(
                        f"{label} 用例 {case_id} ({file_name}): "
                        f"错误坐标 {field} 缺失或不是正整数: {expect.get(field)!r}"
                    )
        check = record.get("check")
        if not isinstance(check, str) or not check:
            raise CaseIndexError(f"{label} 用例 {case_id} ({file_name}): check 必须是非空字符串")

        target = (tests_dir / file_name).resolve()
        try:
            relative = target.relative_to(tests_dir)
        except ValueError as exc:
            raise CaseIndexError(
                f"{label} 用例 {case_id} ({file_name}): 路径必须位于 tests/ 内"
            ) from exc
        key = relative.as_posix()
        if key in paths:
            previous = paths[key]
            raise CaseIndexError(
                f"{label} 用例 {case_id} ({file_name}): 重复路径 {key!r}，"
                f"另一个用例是 {previous['id']}"
            )
        paths[key] = record
        if not target.is_file():
            raise CaseIndexError(
                f"{label} 用例 {case_id} ({file_name}): 文件不存在: {target}"
            )
        if key.startswith("valid/") and stage != "ok":
            raise CaseIndexError(
                f"{label} 用例 {case_id} ({file_name}): valid 目录下的用例阶段必须是 ok"
            )
        if key.startswith("invalid/") and stage == "ok":
            raise CaseIndexError(
                f"{label} 用例 {case_id} ({file_name}): invalid 目录下的用例阶段不能是 ok"
            )
        records.append(record)

    registered = set(paths)
    source_files: set[str] = set()
    for directory_name in ("valid", "invalid"):
        directory = tests_dir / directory_name
        if directory.is_dir():
            for source_file in directory.rglob("*.mc"):
                source_files.add(source_file.relative_to(tests_dir).as_posix())

    for key in sorted(registered - source_files):
        record = paths[key]
        raise CaseIndexError(
            f"{label} 用例 {record['id']} ({record['file']}): "
            f"路径不在 valid/ 或 invalid/ 下: {key}"
        )
    for key in sorted(source_files - registered):
        raise CaseIndexError(
            f"{label}: 目录中存在未登记输入 {key}，请在 cases.json 中添加记录"
        )
    return records


CASES = load_case_index(CASES_FILE)


@pytest.fixture(params=CASES, ids=[case["id"] for case in CASES])
def case(request: pytest.FixtureRequest) -> dict[str, Any]:
    return request.param


@pytest.fixture
def case_path(case: dict[str, Any]) -> Path:
    return (TESTS_DIR / case["file"]).resolve()
