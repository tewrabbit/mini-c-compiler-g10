"""LR(0) 项目、闭包和项目集规范族。

项目 =（产生式编号, 圆点位置）。圆点左边是已经认到的部分，右边是
还没看到的部分；圆点走到最右就是完成项目。S' -> S 这条增广产生式
固定编号 0，让整个分析只有一个接受入口。

CLOSURE(I)：凡是圆点后是非终结符 B 的项目，把 B 的所有产生式按
「圆点在开头」补进来，一直补到不再多出新项目。
GO(I, X)：把圆点后正好是 X 的项目圆点右移一位，再求闭包。

遍历符号固定按「终结符升序 + 非终结符升序」，状态用项目集合判重，
所以同一份文法跑两遍，状态编号和转移都一致。
"""

from __future__ import annotations

from dataclasses import dataclass

from minic.parser_gen.grammar import Grammar, Rule


@dataclass(frozen=True)
class Item:
    """产生式编号与圆点位置。增广产生式的编号为 0。"""

    number: int
    dot: int


def _all_rules(grammar: Grammar) -> dict[int, Rule]:
    """原始产生式加上内部增广产生式 S' -> S（编号 0）。"""
    augmented = Rule(0, grammar.augmented_lhs, [grammar.start], 0)
    return {0: augmented, **grammar.rules}


def closure(grammar: Grammar, items: set[Item] | frozenset[Item]) -> frozenset[Item]:
    """返回 items 的闭包。"""
    rules = _all_rules(grammar)
    result = set(items)
    pending = list(items)
    while pending:
        item = pending.pop()
        rhs = rules[item.number].rhs
        if item.dot < len(rhs) and rhs[item.dot] in grammar.nonterminals:
            for rule in grammar.rules_by_lhs[rhs[item.dot]]:
                new_item = Item(rule.number, 0)
                if new_item not in result:
                    result.add(new_item)
                    pending.append(new_item)
    return frozenset(result)


def goto(grammar: Grammar, items: frozenset[Item], symbol: str) -> frozenset[Item]:
    """GO(I, X)：圆点过 X 的项目右移后求闭包。"""
    rules = _all_rules(grammar)
    kernel = {
        Item(item.number, item.dot + 1)
        for item in items
        if item.dot < len(rules[item.number].rhs)
        and rules[item.number].rhs[item.dot] == symbol
    }
    return closure(grammar, kernel)


def canonical_collection(
    grammar: Grammar,
) -> tuple[list[frozenset[Item]], dict[tuple[int, str], int]]:
    """构造 LR(0) 项目集规范族。

    返回 (states, transitions)：states[编号] 是一个状态的项目集合，
    transitions[(编号, 符号)] 是目标状态编号。状态 0 恒为初态。
    """
    symbols = sorted(grammar.terminals) + sorted(grammar.nonterminals)
    states = [closure(grammar, {Item(0, 0)})]
    index = {states[0]: 0}
    transitions: dict[tuple[int, str], int] = {}
    cursor = 0
    while cursor < len(states):
        current = states[cursor]
        for symbol in symbols:
            target = goto(grammar, current, symbol)
            if not target:
                continue
            if target not in index:
                index[target] = len(states)
                states.append(target)
            transitions[(cursor, symbol)] = index[target]
        cursor += 1
    return states, transitions
