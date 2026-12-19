"""从词法规则生成供扫描器使用的 DFA。"""

from minic.common import DFA

from .dfa import determinize, minimize
from .nfa import build_nfa


def _build_dfas(lex_text: str) -> tuple[DFA, DFA]:
    """按顺序返回化简前、后的表，供扫描器做等价性回归。"""
    dfa = determinize(build_nfa(lex_text))
    return dfa, minimize(dfa)


def generate(lex_text: str) -> DFA:
    """读取规则文本，返回最小化后的词法分析表。"""
    _, minimized = _build_dfas(lex_text)
    return minimized
