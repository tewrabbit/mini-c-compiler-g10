"""分析表目录的读写与校验。manifest.json 标记一次完整的生成。"""

import json
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from minic.common import (
    DFA,
    CompileError,
    Diagnostic,
    SLRTable,
    dfa_from_dict,
    slr_from_dict,
    table_to_dict,
)


def load_error(message: str) -> CompileError:
    return CompileError(
        Diagnostic(stage="load", line=None, column=None, found=None, expected=[], message=message)
    )


def _symbol(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def _state(value: object, states: set[int]) -> bool:
    return type(value) is int and value in states


def _reachable(start: int, edges: dict[int, set[int]]) -> set[int]:
    seen = {start}
    pending = [start]
    while pending:
        state = pending.pop()
        for target in edges.get(state, ()):
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return seen


def _check_dfa(dfa: DFA) -> set[str]:
    # 无出边的接收态可以只出现在 accept 中。
    states = dfa.edges.keys() | dfa.accept.keys()
    if dfa.start not in dfa.edges or dfa.start in dfa.accept:
        raise load_error(f"无效的 DFA 起点 {dfa.start}")
    if not all(map(_symbol, dfa.accept.values())) or not all(map(_symbol, dfa.skip)):
        raise load_error("accept 和 skip 中的类别应为非空字符串")
    for source, edges in dfa.edges.items():
        if not isinstance(edges, dict):
            raise load_error(f"edges[{source}] 应为对象")
        for char, target in edges.items():
            if len(char) != 1 or not _state(target, states):
                raise load_error(f"无效转移 edges[{source}][{char!r}] → {target!r}")
    reachable = _reachable(dfa.start, {s: set(row.values()) for s, row in dfa.edges.items()})
    emitted = {kind for s, kind in dfa.accept.items() if s in reachable} - set(dfa.skip)
    if "EOF" in emitted:
        raise load_error("EOF 由扫描器在文件末尾追加，不能作为词法规则的输出类别")
    return emitted


def _terminals(slr: SLRTable) -> set[str]:
    if not slr.rules:
        raise load_error("rules 中没有产生式")
    left, right = set(), set()
    for number, rule in slr.rules.items():
        if (
            not number
            or not isinstance(rule, dict)
            or not _symbol(rule.get("lhs"))
            or not isinstance(rule.get("rhs"), list)
            or not all(map(_symbol, rule["rhs"]))
        ):
            raise load_error(f"无效的产生式 rules[{number}]")
        left.add(rule["lhs"])
        right.update(rule["rhs"])
    return right - left - {"EOF"}


def _check_slr(slr: SLRTable, terminals: set[str]) -> None:
    states = slr.action.keys() | slr.goto.keys()
    if slr.start not in states:
        raise load_error(f"未知的 SLR 起点 {slr.start}")
    nonterminals = {rule["lhs"] for rule in slr.rules.values()}
    shifts = {f"s{n}": n for n in states}
    reductions = {f"r{n}" for n in slr.rules}
    transitions = {s: set() for s in states}

    def check_action(state: int, symbol: str, action: str) -> None:
        if symbol not in terminals and symbol != "EOF":
            raise load_error(f"ACTION[{state}] 含未知终结符 {symbol!r}")
        if _symbol(action):
            if action in reductions or (action in shifts and symbol != "EOF"):
                return
            if action == "acc" and symbol == "EOF":
                return
            if re.fullmatch(r"r[0-9]+", action):
                raise load_error(f"ACTION[{state}, {symbol}] 的 {action} 没有对应的产生式")
        raise load_error(f"ACTION[{state}, {symbol}] 引用无效动作 {action!r}")

    for state, row in slr.action.items():
        if not isinstance(row, dict):
            raise load_error(f"ACTION[{state}] 应为对象")
        for symbol, action in row.items():
            check_action(state, symbol, action)
            if action in shifts:
                transitions[state].add(shifts[action])
    for state, row in slr.goto.items():
        if not isinstance(row, dict):
            raise load_error(f"GOTO[{state}] 应为对象")
        for symbol, target in row.items():
            if symbol not in nonterminals or not _state(target, states):
                raise load_error(f"无效转移 GOTO[{state}, {symbol}] → {target!r}")
            transitions[state].add(target)

    # 只沿实际选中的移进动作和 GOTO 检查可达性，冲突候选不构成边。
    reachable = _reachable(slr.start, transitions)
    if not any(slr.action.get(s, {}).get("EOF") == "acc" for s in reachable):
        raise load_error("ACTION 中没有从起点可达的 EOF 接受动作 acc")

    for index, item in enumerate(slr.resolutions):
        if (
            not isinstance(item, dict)
            or not _state(item.get("state"), states)
            or not _symbol(item.get("lookahead"))
            or not _symbol(item.get("reason"))
            or not isinstance(item.get("candidates"), list)
            or len(item["candidates"]) < 2
        ):
            raise load_error(f"无效的冲突记录 resolutions[{index}]")
        state, symbol = item["state"], item["lookahead"]
        for candidate in item["candidates"]:
            check_action(state, symbol, candidate)
        if len(set(item["candidates"])) != len(item["candidates"]):
            raise load_error(f"resolutions[{index}] 含重复的候选动作")
        chosen = item.get("chosen")
        if chosen not in item["candidates"] or chosen != slr.action.get(state, {}).get(symbol):
            raise load_error(f"resolutions[{index}] 与 ACTION[{state}, {symbol}] 不一致")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"重复的字段 {key!r}")
        obj[key] = value
    return obj


def _read_json(path: Path, digest: str | None = None) -> dict:
    if path.is_dir():
        raise load_error(f"{path} 应为 JSON 文件，实际为目录")
    data = path.read_bytes()
    if digest is not None and sha256(data).hexdigest() != digest:
        raise load_error(f"{path} 的 SHA-256 与清单不一致")
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as error:
        raise load_error(f"{path} 不是有效的 UTF-8 JSON：{error}") from error
    if not isinstance(value, dict):
        raise load_error(f"{path} 应为 JSON 对象")
    return value


def _decode_pair(directory: Path, dfa_data: dict, slr_data: dict) -> tuple[DFA, SLRTable]:
    try:
        dfa = dfa_from_dict(dfa_data)
        emitted = _check_dfa(dfa)
    except CompileError as error:
        raise load_error(f"{directory / 'dfa.json'}：{error}") from error

    try:
        slr = slr_from_dict(slr_data)
        terminals = _terminals(slr)
        _check_slr(slr, terminals)
    except CompileError as error:
        raise load_error(f"{directory / 'slr.json'}：{error}") from error

    missing = terminals - emitted
    if missing:
        details = []
        for kind in sorted(missing):
            uses = [str(n) for n, rule in sorted(slr.rules.items()) if kind in rule["rhs"]]
            details.append(f"{kind!r}（第 {'、'.join(uses)} 条产生式）")
        raise load_error(f"dfa.json 无法输出 slr.json 需要的类别 {'，'.join(details)}")
    return dfa, slr


def load_tables(directory: Path) -> tuple[DFA, SLRTable]:
    """仅凭清单与两张表恢复生成结果，不再读取词法规则或文法。"""
    path = directory / "manifest.json"
    manifest = _read_json(path)
    version = manifest.get("version")
    if type(version) is not int or version != 1:
        raise load_error(f"{path} 的 version 应为整数 1")
    for key in ("lex_sha256", "grammar_sha256", "dfa_sha256", "slr_sha256"):
        digest = manifest.get(key)
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise load_error(f"{path} 的 {key} 应为 64 位小写十六进制摘要")
    return _decode_pair(
        directory,
        _read_json(directory / "dfa.json", manifest["dfa_sha256"]),
        _read_json(directory / "slr.json", manifest["slr_sha256"]),
    )


def _write_json(path: Path, data: dict) -> str:
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    with path.open("xb") as file:
        file.write(raw)
    return sha256(raw).hexdigest()


def write_tables(directory: Path, dfa: DFA, slr: SLRTable, lex: bytes, grammar: bytes) -> None:
    """先检查两张表能否配合，再核对实际落盘的内容，最后写清单。"""
    dfa_data, slr_data = table_to_dict(dfa), table_to_dict(slr)
    _decode_pair(directory, dfa_data, slr_data)
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": 1,
        "lex_sha256": sha256(lex).hexdigest(),
        "grammar_sha256": sha256(grammar).hexdigest(),
        "dfa_sha256": _write_json(directory / "dfa.json", dfa_data),
        "slr_sha256": _write_json(directory / "slr.json", slr_data),
    }
    _read_json(directory / "dfa.json", manifest["dfa_sha256"])
    _read_json(directory / "slr.json", manifest["slr_sha256"])
    # 同一文件系统内重命名，读取方只能看到完整清单。
    with TemporaryDirectory(dir=directory) as tmp:
        pending = Path(tmp) / "manifest.json"
        _write_json(pending, manifest)
        pending.rename(directory / "manifest.json")
