"""核对用例索引、源文件目录与参考中间结果。"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import CASES_FILE, TESTS_DIR, CaseIndexError, load_case_index

from minic import common

MICRO = TESTS_DIR / "fixtures" / "micro"
SMOKE = TESTS_DIR / "fixtures" / "smoke"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def walk(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def copy_index_tree(tmp_path: Path) -> Path:
    target = tmp_path / "tests"
    target.mkdir()
    shutil.copy2(CASES_FILE, target / "cases.json")
    for directory_name in ("valid", "invalid"):
        shutil.copytree(TESTS_DIR / directory_name, target / directory_name)
    return target


def edit_index(index_path: Path, mutate: Callable[[list[dict[str, Any]]], None]) -> None:
    records = read_json(index_path)
    mutate(records)
    index_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def test_initial_index_has_expected_counts_and_unique_ids() -> None:
    records = load_case_index(CASES_FILE)
    stages = Counter(record["expect"]["stage"] for record in records)

    assert len(records) == 17
    assert dict(stages) == {"ok": 8, "lex": 2, "parse": 7}
    assert len({record["id"] for record in records}) == 17


def test_case_source_fixture_isolated_copy_keeps_text(
    case: dict[str, Any], case_path: Path, tmp_path: Path
) -> None:
    working_source = tmp_path / case["id"] / case_path.name
    working_source.parent.mkdir()
    shutil.copy2(case_path, working_source)
    with working_source.open(encoding="utf-8", newline="") as handle:
        source = handle.read()

    assert working_source.read_bytes() == case_path.read_bytes()
    if case["id"] == "whitespace":
        assert source == "\n"


def test_micro_reference_tables_can_be_loaded() -> None:
    dfa = common.dfa_from_dict(read_json(MICRO / "dfa.json"))
    slr = common.slr_from_dict(read_json(MICRO / "slr.json"))

    assert dfa.start == 0
    assert dfa.accept[4] == "int"
    assert slr.start == 0
    assert slr.rules[1] == {"lhs": "S", "rhs": ["int", "IDENT", ";"]}


def test_smoke_reference_data_has_fifteen_tokens_and_four_instructions() -> None:
    tokens = read_json(SMOKE / "tokens.json")
    cst = read_json(SMOKE / "cst.json")
    ast = read_json(SMOKE / "ast.json")
    quads = read_json(SMOKE / "ir.json")
    instructions = (SMOKE / "ir.txt").read_text(encoding="utf-8").splitlines()

    assert len(tokens) == 15
    assert tokens[-1] == {"kind": "EOF", "lexeme": "", "line": 3, "column": 1}
    assert [node["token"] for node in walk(cst) if "token" in node] == list(range(14))
    assert len(list(walk(ast))) == 9
    assert len(quads) == 4
    assert len(instructions) == 4


def test_new_source_file_without_index_entry_is_rejected(tmp_path: Path) -> None:
    root = copy_index_tree(tmp_path)
    (root / "valid" / "extra.mc").write_text("write(1);\n", encoding="utf-8")

    with pytest.raises(CaseIndexError) as error:
        load_case_index(root / "cases.json")

    assert "valid/extra.mc" in str(error.value)


def test_duplicate_id_is_reported_with_id_and_path(tmp_path: Path) -> None:
    root = copy_index_tree(tmp_path)
    index_path = root / "cases.json"
    edit_index(index_path, lambda records: records[1].update(id=records[0]["id"]))

    with pytest.raises(CaseIndexError) as error:
        load_case_index(index_path)

    message = str(error.value)
    assert "smoke" in message
    assert "valid/demo.mc" in message


def test_missing_source_file_is_reported_with_id_and_path(tmp_path: Path) -> None:
    root = copy_index_tree(tmp_path)
    index_path = root / "cases.json"
    edit_index(index_path, lambda records: records[0].update(file="valid/missing.mc"))

    with pytest.raises(CaseIndexError) as error:
        load_case_index(index_path)

    message = str(error.value)
    assert "smoke" in message
    assert "valid/missing.mc" in message


def test_missing_error_coordinate_is_reported_with_id_and_path(tmp_path: Path) -> None:
    root = copy_index_tree(tmp_path)
    index_path = root / "cases.json"

    def remove_column(records: list[dict[str, Any]]) -> None:
        record = next(record for record in records if record["id"] == "illegal")
        del record["expect"]["column"]

    edit_index(index_path, remove_column)
    with pytest.raises(CaseIndexError) as error:
        load_case_index(index_path)

    message = str(error.value)
    assert "illegal" in message
    assert "invalid/illegal.mc" in message


@pytest.mark.parametrize("value", [0, -1, "1", None, True])
def test_error_coordinate_must_be_a_positive_integer(tmp_path: Path, value: Any) -> None:
    root = copy_index_tree(tmp_path)
    index_path = root / "cases.json"

    def set_line(records: list[dict[str, Any]]) -> None:
        record = next(record for record in records if record["id"] == "bang")
        record["expect"]["line"] = value

    edit_index(index_path, set_line)
    with pytest.raises(CaseIndexError) as error:
        load_case_index(index_path)

    message = str(error.value)
    assert "bang" in message
    assert "invalid/bang.mc" in message


def test_index_entry_outside_valid_and_invalid_is_rejected(tmp_path: Path) -> None:
    root = copy_index_tree(tmp_path)
    index_path = root / "cases.json"

    def append_fixture(records: list[dict[str, Any]]) -> None:
        records.append(
            {
                "id": "micro",
                "file": "fixtures/micro/source.mc",
                "expect": {"stage": "ok"},
                "check": "micro fixture",
            }
        )

    edit_index(index_path, append_fixture)
    with pytest.raises(CaseIndexError) as error:
        load_case_index(index_path)

    message = str(error.value)
    assert "micro" in message
    assert "fixtures/micro/source.mc" in message
