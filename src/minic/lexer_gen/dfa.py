"""用子集法构造 DFA，再按接收类别和转移目标细分等价类。"""

from collections import deque

from minic.common import DFA, CompileError, Diagnostic

from .nfa import NFA
from .rules import LexRule


def _skip_kinds(winners: dict[int, LexRule]) -> list[str]:
    """扫描器按类别跳过词素，同一类别的生效规则必须使用同一种处理方式。"""
    first: dict[str, LexRule] = {}
    for rule in sorted(winners.values(), key=lambda r: r.priority):
        previous = first.setdefault(rule.kind, rule)
        if previous.mode != rule.mode:
            raise CompileError(
                Diagnostic(
                    stage="lexer_gen",
                    line=rule.line,
                    column=None,
                    found=rule.kind,
                    expected=[previous.mode],
                    message=f"类别 {rule.kind} 的处理方式与第 {previous.line} 行冲突",
                )
            )
    return [kind for kind, rule in first.items() if rule.mode == "skip"]


def determinize(nfa: NFA) -> DFA:
    """每个可达的 ε 闭包对应一个状态，按广度优先和字符顺序编号。"""
    start = nfa.epsilon_closure({nfa.start})
    ids = {start: 0}
    pending = deque([start])
    edges: dict[int, dict[str, int]] = {}
    winners: dict[int, LexRule] = {}

    while pending:
        subset = pending.popleft()
        state = ids[subset]
        candidates = [nfa.accept[s] for s in subset if s in nfa.accept]
        if candidates:
            # 只决定当前前缀的输出，下一步仍从整个子集出发。
            winners[state] = min(candidates, key=lambda rule: rule.priority)

        row: dict[str, int] = {}
        chars = {char for s in subset for char in nfa.edges[s]}
        for char in sorted(chars):
            target = nfa.epsilon_closure(nfa.move(subset, char))
            if target not in ids:
                ids[target] = len(ids)
                pending.append(target)
            row[char] = ids[target]
        edges[state] = row

    accept = {state: rule.kind for state, rule in winners.items()}
    return DFA(start=0, edges=edges, accept=accept, skip=_skip_kinds(winners))


_Rows = dict[int, list[tuple[str, int]]]
_Signature = tuple[int, tuple[tuple[str, int], ...]]


def _reachable_rows(dfa: DFA) -> _Rows:
    """按可达顺序读取转移，兼容省略无出边状态的稀疏表。"""
    rows: _Rows = {}
    pending = deque([dfa.start])
    seen = {dfa.start}
    while pending:
        state = pending.popleft()
        rows[state] = sorted(dfa.edges.get(state, {}).items())
        for _, target in rows[state]:
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return rows


def _initial_groups(dfa: DFA, rows: _Rows) -> dict[int, int]:
    """Π₀ 中非接收态单独一组，接收类别已唯一决定 keep / skip。"""
    outputs: dict[str | None, int] = {}
    groups: dict[int, int] = {}
    for state in rows:
        kind = dfa.accept.get(state)
        groups[state] = outputs.setdefault(kind, len(outputs))
    return groups


def _refine(rows: _Rows, groups: dict[int, int]) -> dict[int, int]:
    """同组状态只有在各字符都转入相同组时才能保留在一起。"""
    classes: dict[_Signature, int] = {}
    refined: dict[int, int] = {}
    for state, row in rows.items():
        # 保留字符本身，缺边与转入非接收态也能区分。
        targets = tuple((char, groups[dest]) for char, dest in row)
        signature = (groups[state], targets)
        refined[state] = classes.setdefault(signature, len(classes))
    return refined


def minimize(dfa: DFA) -> DFA:
    """合并子集法所得 DFA 中的等价状态，每组只需复制一行转移。"""
    rows = _reachable_rows(dfa)
    groups = _initial_groups(dfa, rows)
    while True:
        refined = _refine(rows, groups)
        if refined == groups:
            break
        groups = refined

    edges: dict[int, dict[str, int]] = {}
    accept: dict[int, str] = {}
    for state, group in groups.items():
        if group in edges:
            continue
        edges[group] = {char: groups[dest] for char, dest in rows[state]}
        if state in dfa.accept:
            accept[group] = dfa.accept[state]
    return DFA(start=groups[dfa.start], edges=edges, accept=accept, skip=dfa.skip.copy())
