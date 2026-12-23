# mini-C 编译器生成器

编译原理期末项目 · 2026 秋 · 第 10 组 · Python 3.11

项目包含两个生成器。一个把[词法规则](specs/mini-c.lex)转换为 DFA 表，另一个从[上下文无关文法](specs/mini-c.cfg)构造 SLR 分析表。运行器加载这两张表，逐阶段输出 Token、抽象语法树和三地址码。

[系统架构](docs/architecture.md) · [模块接口](docs/interfaces.md) · [开发分工](docs/plan.md) · [测试用例](tests/README.md) · [参与开发](CONTRIBUTING.md)

## mini-C Studio 本地演示

在仓库根目录运行 `python studio.py`（Python 3.11），或在 Windows 双击 [start.cmd](start.cmd)。默认加载 [demo.mc](tests/valid/demo.mc)。可编辑源码和规则、回放移进归约、查看分析表并导出完整产物。详见[操作与答辩说明](studio/README.md)。

## 一条表达式的翻译

[smoke.mc](tests/valid/smoke.mc) 中，乘法位于加法的右子树。三地址码先把 `3 * 4` 存入 `%t1`，再将它与 `2` 相加。

![从 int x = 2 + 3 * 4 和 write(x) 到抽象语法树，再到先乘后加、赋值和输出四条指令](docs/assets/smoke.svg)

逐步查看预期输出　[Token](tests/fixtures/smoke/tokens.json) → [具体语法树](tests/fixtures/smoke/cst.json) → [抽象语法树](tests/fixtures/smoke/ast.json) → [四元式](tests/fixtures/smoke/ir.json) → [三地址码](tests/fixtures/smoke/ir.txt)

## 从规则到程序

| 阶段 | 方法 | 结果 |
| --- | --- | --- |
| 生成词法分析器 | Thompson 构造 NFA，子集法确定化，等价状态法最小化 | DFA 转移表和接收态类别 |
| 生成语法分析器 | 由 LR(0) 项目集和 FOLLOW 集构造 SLR(1) 分析表 | ACTION、GOTO、产生式和冲突处理记录 |
| 编译源程序 | 加载两张表，扫描单词，按归约结果构造 AST | SVG 树图、三地址码及错误位置 |

[mini-C 语言规则](specs/README.md)覆盖整型声明、赋值、代码块、分支、循环与读写。[demo.mc](tests/valid/demo.mc) 把这些语句放进同一段求和程序。

## 本地开发

按[环境配置](CONTRIBUTING.md)安装开发依赖。[最小样例](tests/fixtures/micro/)提供 `int x;` 所需的两张表，可分别检查扫描和移进归约。两阶段命令行设计见 [CLI](docs/architecture.md#cli)。
