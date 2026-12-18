"""用 Thompson 构造法将多条词法规则组合为一个 NFA。"""

from collections.abc import Iterable
from dataclasses import dataclass

from .rules import LexRule, parse_rules, postfix


@dataclass(frozen=True)
class _Fragment:
    start: int
    end: int


class NFA:
    """每个状态各有一行字符边和 ε 边。每条规则保留独立接收态。"""

    def __init__(self) -> None:
        self.edges: dict[int, dict[str, set[int]]] = {}
        self.epsilon: dict[int, set[int]] = {}
        self.accept: dict[int, LexRule] = {}
        self.start = self._state()

    def _state(self) -> int:
        state = len(self.edges)
        self.edges[state] = {}
        self.epsilon[state] = set()
        return state

    def epsilon_closure(self, states: Iterable[int]) -> frozenset[int]:
        """从 states 出发，沿零条或多条 ε 边可达的全部状态。"""
        seen = set(states)
        pending = list(seen)
        while pending:
            for target in self.epsilon[pending.pop()]:
                if target not in seen:
                    seen.add(target)
                    pending.append(target)
        return frozenset(seen)

    def move(self, states: Iterable[int], char: str) -> set[int]:
        """只走一条字符边，调用方决定何时求 ε 闭包。"""
        return {target for s in states for target in self.edges[s].get(char, ())}

    def _compile(self, rule: LexRule) -> _Fragment:
        """后缀式中每个操作数入栈一个片段，每个运算符把片段合成一个。"""
        stack: list[_Fragment] = []
        for op in postfix(rule):
            if isinstance(op, frozenset):
                part = _Fragment(self._state(), self._state())
                for char in sorted(op):
                    self.edges[part.start][char] = {part.end}
            elif op == "·":
                right, left = stack.pop(), stack.pop()
                self.epsilon[left.end].add(right.start)
                part = _Fragment(left.start, right.end)
            elif op == "|":
                right, left = stack.pop(), stack.pop()
                part = _Fragment(self._state(), self._state())
                self.epsilon[part.start].update((left.start, right.start))
                self.epsilon[left.end].add(part.end)
                self.epsilon[right.end].add(part.end)
            else:
                body = stack.pop()
                part = _Fragment(self._state(), self._state())
                self.epsilon[part.start].add(body.start)
                self.epsilon[body.end].update((body.start, part.end))
                # R* 允许零次，R+ 必须先走一次 R。
                if op == "*":
                    self.epsilon[part.start].add(part.end)
            stack.append(part)
        return stack.pop()


def build_nfa(lex_text: str) -> NFA:
    """用统一起点连接所有规则，保留同长候选供确定化阶段选择。"""
    machine = NFA()
    for rule in parse_rules(lex_text):
        part = machine._compile(rule)
        # 各规则之间没有边，逐条检查与从统一起点检查等价。
        if part.end in machine.epsilon_closure({part.start}):
            raise rule.error(None, f"规则 {rule.kind} 可匹配空串，扫描器无法前进")
        machine.epsilon[machine.start].add(part.start)
        machine.accept[part.end] = rule
    return machine
