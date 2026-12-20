"""从上下文无关文法构造 SLR(1) 分析表。

对外入口 generate(grammar_text) -> SLRTable，内部经过四步：
文法读取（grammar） -> FIRST/FOLLOW 集合（sets） -> LR(0) 项目集
规范族（items） -> 填表与冲突处理（slr）。
"""

from minic.parser_gen.slr import generate

__all__ = ["generate"]
