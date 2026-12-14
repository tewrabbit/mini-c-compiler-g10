"""在 JSON 对象和内存分析表之间转换。"""

from copy import deepcopy
from dataclasses import asdict
from typing import Any

from .diagnostics import CompileError, Diagnostic
from .models import DFA, SLRTable

# 只有这些字段的外层键是编号。内层的 "0" 可能是要匹配的字符。
_DFA_INDICES = ("edges", "accept")
_SLR_INDICES = ("rules", "action", "goto")


def _load_error(message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage="load", line=None, column=None, found=None, expected=[], message=message)
    )


def _index(field: str, key: str) -> int:
    # int("00") 和 int("0") 相同，直接转换会静默覆盖一行。
    try:
        number = int(key)
    except (ValueError, TypeError):
        raise _load_error(f"{field} 的编号 {key!r} 无效") from None
    if number < 0 or str(number) != key:
        raise _load_error(f"{field} 的编号 {key!r} 无效")
    return number


def _decode(data: dict[str, Any], indices: tuple[str, ...], list_field: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise _load_error("分析表应为 JSON 对象")
    start = data.get("start")
    if type(start) is not int or start < 0:
        raise _load_error("start 应为非负整数")
    if not isinstance(data.get(list_field), list):
        raise _load_error(f"{list_field} 应为数组")

    result = {"start": start, list_field: data[list_field]}
    for field in indices:
        rows = data.get(field)
        if not isinstance(rows, dict):
            raise _load_error(f"{field} 应为按编号索引的对象")
        result[field] = {_index(field, key): value for key, value in rows.items()}

    extra = data.keys() - result.keys()
    if extra:
        raise _load_error(f"分析表含未知字段 {', '.join(sorted(extra))}")
    return deepcopy(result)


def dfa_from_dict(data: dict[str, Any]) -> DFA:
    """从 JSON 对象恢复 DFA 的状态号。"""
    return DFA(**_decode(data, _DFA_INDICES, "skip"))


def slr_from_dict(data: dict[str, Any]) -> SLRTable:
    """从 JSON 对象恢复 SLR 的状态号与原产生式编号。"""
    return SLRTable(**_decode(data, _SLR_INDICES, "resolutions"))


def table_to_dict(table: DFA | SLRTable) -> dict[str, Any]:
    """返回可直接交给 json.dumps 的字典。"""
    fields = _DFA_INDICES if isinstance(table, DFA) else _SLR_INDICES
    data = asdict(table)
    for field in fields:
        data[field] = {str(key): value for key, value in data[field].items()}
    return data
