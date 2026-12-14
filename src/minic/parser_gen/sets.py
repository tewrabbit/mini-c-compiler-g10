"""算可空、FIRST、FOLLOW 三个集合。

三者都是反复扫文法、把新发现的东西并进去，直到某一轮没有任何新增
为止。

可空：A 能推出空串，当且仅当它有一条产生式，右部每个符号都可空。
FIRST：X 能推出的串开头第一个终结符；ε 不进 FIRST，由可空集合单独
      记。
FOLLOW：所有句型里紧跟 X 后面的终结符。三条来源：
- 开始符号的 FOLLOW 先放 EOF；
- A -> α B β：把 FIRST(β) 并进 FOLLOW(B)；
- A -> α B（或 A -> α B β 且 β 整体可空）：把 FOLLOW(A) 并进
  FOLLOW(B)。

FIRST 扫右部时，遇到可空符号就继续往后看下一个，直到碰到不可空的
为止，这是处理连续可空符号的关键；FOLLOW 用 rest_nullable 判断后面
的 β 是否整体可空，再决定要不要把左部的 FOLLOW 传下去。
"""

from __future__ import annotations

from minic.parser_gen.grammar import Grammar

EOF = "EOF"


def nullable_set(grammar: Grammar) -> set[str]:
    """返回所有可推出空串的非终结符。"""
    nullable: set[str] = set()
    changed = True
    while changed:
        changed = False
        for rule in grammar.rules.values():
            if rule.lhs in nullable:
                continue
            if all(symbol in nullable for symbol in rule.rhs):
                nullable.add(rule.lhs)
                changed = True
    return nullable


def first_sets(grammar: Grammar, nullable: set[str]) -> dict[str, set[str]]:
    """返回每个符号（含终结符）的 FIRST 集。终结符的 FIRST 是它自己。"""
    first = {symbol: {symbol} for symbol in grammar.terminals}
    for nonterminal in grammar.nonterminals:
        first[nonterminal] = set()
    changed = True
    while changed:
        changed = False
        for rule in grammar.rules.values():
            for symbol in rule.rhs:
                before = len(first[rule.lhs])
                first[rule.lhs] |= first[symbol]
                if len(first[rule.lhs]) != before:
                    changed = True
                if symbol not in nullable:
                    break
    return first


def follow_sets(
    grammar: Grammar,
    first: dict[str, set[str]],
    nullable: set[str],
) -> dict[str, set[str]]:
    """返回每个非终结符的 FOLLOW 集，开始符号的 FOLLOW 含 EOF。"""
    follow = {nonterminal: set() for nonterminal in grammar.nonterminals}
    follow[grammar.start].add(EOF)
    changed = True
    while changed:
        changed = False
        for rule in grammar.rules.values():
            for index, symbol in enumerate(rule.rhs):
                if symbol not in grammar.nonterminals:
                    continue
                before = len(follow[symbol])
                rest_nullable = True
                for next_symbol in rule.rhs[index + 1 :]:
                    follow[symbol] |= first[next_symbol]
                    if next_symbol not in nullable:
                        rest_nullable = False
                        break
                if rest_nullable:
                    follow[symbol] |= follow[rule.lhs]
                if len(follow[symbol]) != before:
                    changed = True
    return follow


def compute_sets(
    grammar: Grammar,
) -> tuple[set[str], dict[str, set[str]], dict[str, set[str]]]:
    """一次算完可空、FIRST、FOLLOW，供状态族与分析表构造使用。"""
    nullable = nullable_set(grammar)
    first = first_sets(grammar, nullable)
    follow = follow_sets(grammar, first, nullable)
    return nullable, first, follow
