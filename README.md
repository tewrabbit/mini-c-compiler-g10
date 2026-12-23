# mini-C 编译器生成器

编译原理期末项目 · 2026 秋 · 第 10 组 · Python 3.11

[系统架构](docs/architecture.md) · [模块接口](docs/interfaces.md) · [开发分工](docs/plan.md) · [语言规则](specs/README.md) · [测试用例](tests/README.md) · [参与开发](CONTRIBUTING.md)

项目分两步：`generate` 先从规则生成分析表，`compile` 再加载这些表编译源程序。

词法生成器把 `specs/mini-c.lex` 的 26 条正规式构造成 103 个 NFA 状态；确定化后得到 44 个 DFA 状态，最小化后剩 43 个。空白规则只跳过字符，其余 25 类会输出 Token。语法生成器读 `specs/mini-c.cfg` 的 37 条产生式，算 FIRST、FOLLOW 和 LR(0) 项目集（77 个状态、243 条转换），填成 424 个 ACTION 项和 107 个 GOTO 项的 SLR(1) 表。悬空 else 的冲突在状态 70，选择移进并记录在 `resolutions` 里。

运行时，`lexer` 按 DFA 扫描，`parser` 按 SLR 表移进归约出 CST，`ast_builder` 把 CST 折成 AST，`visualization` 和 `ir` 再分别生成树图、四元式和三地址码。`generate` 会写出 `dfa.json`、`slr.json` 和带文件摘要的 `manifest.json`，运行时加载表会校验。换规则后重新生成表即可，运行器代码不用动。

## 快速开始

先按 [CONTRIBUTING.md](CONTRIBUTING.md) 配 Python 3.11 环境和开发依赖：

```bash
python -m pip install -e ".[dev]"
```

在仓库根目录生成分析表：

```bash
python -m minic generate --lex specs/mini-c.lex --grammar specs/mini-c.cfg --out generated
```

然后编译一个源文件：

```bash
python -m minic compile tests/valid/demo.mc --tables generated --out output/demo
```

`generate` 会写入 `dfa.json`、`slr.json` 和 `manifest.json`。编译结束后，输出目录里会有：

| 文件 | 内容 |
| --- | --- |
| `tokens.json` | 带行列号的 Token 序列 |
| `cst.json` | 保留产生式编号的具体语法树 |
| `ast.json` | 抽象语法树 |
| `ast.svg` | 可直接打开的树图 |
| `ir.json`、`ir.txt` | 四元式列表和格式化后的三地址码 |
| `diagnostics.json` | 成功时为 `[]`，失败时记录第一处诊断 |

输出目录要不存在，或者是空目录。如果里面有文件，命令会保留原文件并返回退出码 2。

也可以直接打开图形界面：

```bash
python studio.py
```

Windows 下可以双击 `start.cmd`。界面默认加载 `tests/valid/demo.mc`，操作说明见 [studio/README.md](studio/README.md)。

最小样例在 [tests/fixtures/micro/](tests/fixtures/micro/)，只含 `int x;` 所需的两张表，可以分别检查扫描和移进归约。

## 一条表达式的翻译

以 [smoke.mc](tests/valid/smoke.mc) 为例，`2 + 3 * 4` 的乘法在 AST 中位于加法右子树。四元式先算 `3 * 4`，再和 `2` 相加，最后赋值并输出。

![从源程序到语法树和三地址码](docs/assets/smoke.svg)

按阶段对照：[Token](tests/fixtures/smoke/tokens.json) → [CST](tests/fixtures/smoke/cst.json) → [AST](tests/fixtures/smoke/ast.json) → [四元式](tests/fixtures/smoke/ir.json) → [三地址码](tests/fixtures/smoke/ir.txt)。

## 测试

```bash
python -m pytest -q
```

编译器的 313 项 pytest 全部通过：175 项单元测试，138 项集成测试。`tests/cases.json` 里有 8 个合法程序和 9 个错误程序，合法程序合起来覆盖了全部 37 条产生式，错误程序会在词法或语法阶段停下。集成测试还会用真实规则生成分析表，检查 Token、CST、AST、四元式、SVG、规则替换以及不同源文件间的表复用。

mini-C Studio 另有 4 项测试：

```bash
python -m unittest discover -s studio -v
```

```bash
python -m ruff check src tests studio.py studio
```

## 最新演示界面

下面是 demo 在 mini-C Studio 中的实际运行截图。工作台把分析表、Token、语法树、四元式和语法错误放在同一个界面里。

这次运行生成了 `dfa.json`、`slr.json`、`manifest.json` 三个文件，`output/demo` 下有 `tokens.json`、`cst.json`、`ast.json`、`ast.svg`、`ir.json`、`ir.txt`、`diagnostics.json`。`demo.mc` 一共 63 个 Token（含 EOF），CST 由 62 次移进和 99 次归约得到，AST 有 34 个节点和 33 条边，最后得到 21 条四元式。测试里的执行器用这 21 条四元式跑了输入 0、2、4，输出分别是 0、3、13。

### 工作台全景

![最新演示界面的工作台全景](docs/assets/studio/studio-overview.png)

### 生成分析表

![最小化后的 DFA 分析表](docs/assets/studio/studio-dfa-table.png)

### Token

![Token 序列和 DFA 路径](docs/assets/studio/studio-tokens.png)

### 语法树

![语法树中的分支定位](docs/assets/studio/studio-ast-branch.png)

### 四元式

![demo.mc 的 21 条四元式](docs/assets/studio/studio-quads.png)

### 语法错误

![语法错误时的状态栈、符号栈和查表结果](docs/assets/studio/studio-syntax-error.png)

## 目录

| 路径 | 内容 |
| --- | --- |
| [specs/](specs/) | mini-C 词法规则、文法指令和语言说明 |
| [src/minic/](src/minic/) | 生成器、运行器、AST、IR、可视化与 CLI |
| [studio/](studio/) | mini-C Studio 演示界面、前端资源和测试 |
| [tests/](tests/) | 单元测试、集成测试、合法/非法样例和参考产物 |
| [docs/](docs/) | 系统架构、模块接口、开发分工和示意图 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 环境配置、分支、验证和评审流程 |

第 10 组：邹世豪（词法生成与系统集成）、闻家陆（语法生成与驱动）、乔恺博（AST 与三地址码）、孙铭坤（扫描、可视化与测试）。
