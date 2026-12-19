"""从词法规则构造最小化 DFA。"""

from .generator import generate
from .nfa import NFA, build_nfa
from .rules import LexRule, parse_rules

__all__ = ["NFA", "LexRule", "build_nfa", "generate", "parse_rules"]
