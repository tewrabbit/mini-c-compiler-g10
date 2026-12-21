# 系统设计与分工

生成和编译分属两个进程，通过分析表目录交换数据。同一套表可用于多个源文件，只有规则变化时才需要重新生成。

## 生成分析器

| 输入 | 构造过程 | 产物 | 负责人 |
| --- | --- | --- | --- |
| [mini-c.lex](../specs/mini-c.lex) | `lexer_gen` 将各条正规式构造成 NFA，合并后确定化并化简 | `dfa.json` | 邹世豪 |
| [mini-c.cfg](../specs/mini-c.cfg) | `parser_gen` 计算 FIRST、FOLLOW 和 LR(0) 项目集，构造 SLR(1) 表 | `slr.json` | 闻家陆 |
| 两张表 | `cli` 检查词法类别能否覆盖所有文法终结符，写入格式版本和文件摘要 | `manifest.json` | 邹世豪 |

词法分析器由 DFA 表和扫描器组成，语法分析器由 SLR 表和移进归约驱动组成。两套运行器只读表，因此可以单独用 [micro](../tests/fixtures/micro/) 的小表测试。

**DFA 最小化保留接收类别。** 读完 `int` 和 `intx` 后都处于接收态，前者输出关键字，后者输出标识符。若只按是否接收分组，化简时可能丢失这个区别。

**语法分析保留表达式的左递归。** 第 29–34 条直接表达优先级和左结合。当第 16 条可归约且 `else` 可移进时，[文法指令](../specs/mini-c.cfg)选择移进，让最近的 `if` 按第 17 条归约。分析表保留这次冲突的候选动作和选择。

## 编译源程序

`cli` 按数据依赖调用各模块。`common` 定义跨模块类型、读写格式和诊断。算法模块通过参数接收数据，由主入口统一处理文件路径和输出。

| 模块 | 输入 → 输出 | 负责人 |
| --- | --- | --- |
| [lexer](../src/minic/lexer/) | 源文本 + DFA → 带行列号的 Token 序列 | 孙铭坤 |
| [parser](../src/minic/parser/) | Token + SLR 表 → 保留原产生式编号的具体语法树（CST） | 闻家陆 |
| [ast_builder](../src/minic/ast_builder/) | CST + Token → 表达程序含义的抽象语法树（AST） | 乔恺博 |
| [visualization](../src/minic/visualization/) | AST → 可独立打开的 SVG 树图 | 孙铭坤 |
| [ir](../src/minic/ir/) | AST → 四元式 → 三地址码文本 | 乔恺博 |
| [cli](../src/minic/cli/) · [common](../src/minic/common/) | 表校验、阶段调度、文件保存、退出码 | 邹世豪 |

以 `(2 + 3) * 4` 为例，CST 保留括号及对应的产生式。AST 去掉括号，将加法作为乘法的左子树。绘图和翻译分别读取这棵 AST。

## CLI

目标命令以仓库根目录为工作目录。相对路径从当前工作目录解析。

```console
python -m minic generate --lex specs/mini-c.lex --grammar specs/mini-c.cfg --out generated
python -m minic compile tests/valid/smoke.mc --tables generated --out output/smoke
```

`generate` 先写两张表，校验通过后再写清单。`compile` 只读取清单、表和源程序。每次运行指定新的输出目录或空目录，遇到非空目录保留原文件并返回 2。

| 阶段 | 输出文件 | 用途 |
| --- | --- | --- |
| 扫描 | `tokens.json` | 查原词素与位置 |
| 分析 | `cst.json` | 查归约编号与输入顺序 |
| 构树 | `ast.json` | 检查运算优先级和分支归属 |
| 翻译与绘图 | `ir.json`、`ir.txt`、`ast.svg` | 对照结构化指令、可读文本与树 |
| 编译结束 | `diagnostics.json` | 成功为 `[]`，失败时记录首条诊断 |

用 [smoke.mc](../tests/valid/smoke.mc) 检查运算顺序。可对照[参考产物](../tests/fixtures/smoke/)查看 `3 * 4` 对应的 AST 节点和第一条指令 `%t1 = 3 * 4`。绘图和翻译共用同一棵 AST，`ir.txt` 由 `ir.json` 对应的四元式序列格式化得到。

用 [illegal.mc](../tests/invalid/illegal.mc) 测试词法首错，目录中只留下诊断。用 [semicolon.mc](../tests/invalid/semicolon.mc) 测试语法首错，目录中还会保留含 EOF 的完整 Token 序列。

**退出码**　`0` 成功，`1` 源程序错误，`2` 参数、规则或分析表错误，`3` 文件 I/O 或渲染错误。出错时向标准错误输出诊断，保留已完成阶段的文件。编译在通过参数与表校验后才创建结果目录。写入失败时以退出码和标准错误为准。

[模块接口与文件格式](interfaces.md) · [变更规则后的验证](../tests/integration/README.md) · [开发计划](plan.md)
