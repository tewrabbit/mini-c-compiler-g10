"""由 LR(0) 状态和 FOLLOW 构造 SLR(1) 分析表。

填表三件事：
1. 圆点后是终结符 a 且 GO(I, a) = J：ACTION[I, a] = sJ
2. 完成项目 A -> α· 在 I，对 FOLLOW(A) 里每个 a：ACTION[I, a] = rK
3. S' -> S· 在 I：ACTION[I, EOF] = acc
非终结符的出边写进 GOTO。

同一个表位出现多个动作就是冲突：
- 移进-归约冲突必须用 @resolve 声明，按声明选 shift 或 reduce，
  并把候选、选择和理由记进 resolutions；没声明就报错。
- 其他冲突直接报告全部候选，不能按产生式编号默认选择。
"""

from __future__ import annotations

from minic.common import CompileError, Resolution, Rule, SLRTable
from minic.parser_gen.grammar import Grammar, load_grammar
from minic.parser_gen.items import _all_rules, canonical_collection
from minic.parser_gen.sets import compute_sets

EOF = "EOF"
_STAGE = "parser_gen"


def _conflict_error(state: int, lookahead: str, candidates: list[str]) -> CompileError:
    message = f"未解决的 SLR 冲突：状态 {state}，向前看符号 {lookahead}，候选动作 {candidates}"
    return CompileError(
        {
            "stage": _STAGE,
            "line": None,
            "column": None,
            "found": None,
            "expected": [],
            "message": message,
        }
    )


def _resolve(
    grammar: Grammar, state: int, lookahead: str, candidates: list[str]
) -> tuple[str, str]:
    """一条 @resolve 只能解决一个移进与一个归约之间的冲突。"""
    shifts = [c for c in candidates if c.startswith("s")]
    reduces = [c for c in candidates if c.startswith("r")]
    if len(candidates) == 2 and shifts and reduces:
        matches = [
            directive
            for directive in grammar.directives
            if directive.lookahead == lookahead and f"r{directive.number}" in reduces
        ]
        if len(matches) != 1:
            raise _conflict_error(state, lookahead, candidates)
        directive = matches[0]
        if directive.action == "shift":
            chosen = shifts[0]
        else:
            chosen = f"r{directive.number}"
        reason = (
            f"@resolve {directive.number} {directive.lookahead} {directive.action}："
            f"候选 {candidates}，选择 {chosen}"
        )
        return chosen, reason
    raise _conflict_error(state, lookahead, candidates)


def generate(grammar_text: str) -> SLRTable:
    """读取文法文本，构造 SLR(1) 分析表。"""
    grammar = load_grammar(grammar_text)
    _, _, follow = compute_sets(grammar)
    states, transitions = canonical_collection(grammar)
    rules = _all_rules(grammar)

    cells: dict[tuple[int, str], set[str]] = {}
    goto_table: dict[int, dict[str, int]] = {}
    for (state_index, symbol), target in transitions.items():
        if symbol in grammar.terminals:
            cells.setdefault((state_index, symbol), set()).add(f"s{target}")
        else:
            goto_table.setdefault(state_index, {})[symbol] = target

    for state_index, items in enumerate(states):
        for item in sorted(items, key=lambda it: (it.number, it.dot)):
            rule = rules[item.number]
            if item.dot < len(rule.rhs):
                continue
            if item.number == 0:
                cells.setdefault((state_index, EOF), set()).add("acc")
            else:
                for lookahead in follow[rule.lhs]:
                    cells.setdefault((state_index, lookahead), set()).add(
                        f"r{item.number}"
                    )

    action: dict[int, dict[str, str]] = {}
    resolutions: list[Resolution] = []
    for state_index in sorted({key[0] for key in cells}):
        for lookahead in sorted({key[1] for key in cells if key[0] == state_index}):
            candidates = sorted(cells[(state_index, lookahead)])
            if len(candidates) == 1:
                chosen = candidates[0]
            else:
                chosen, reason = _resolve(grammar, state_index, lookahead, candidates)
                resolutions.append(
                    Resolution(
                        state=state_index,
                        lookahead=lookahead,
                        candidates=candidates,
                        chosen=chosen,
                        reason=reason,
                    )
                )
            action.setdefault(state_index, {})[lookahead] = chosen

    return SLRTable(
        start=0,
        rules={
            number: Rule(lhs=rule.lhs, rhs=rule.rhs)
            for number, rule in grammar.rules.items()
        },
        action=action,
        goto=goto_table,
        resolutions=resolutions,
    )
