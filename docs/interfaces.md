# 模块接口

[函数](#api) · [分析表](#tables) · [Token 与 CST](#tokens) · [AST](#ast) · [三地址码](#ir) · [错误](#errors)

## API

接口从对应的 `minic` 子包导出。`common` 定义共享类型，`cli` 负责文件读写。

| 入口 | 参数 | 返回 |
| --- | --- | --- |
| `lexer_gen.generate` | `lex_text: str` | `DFA` |
| `parser_gen.generate` | `grammar_text: str` | `SLRTable` |
| `lexer.scan` | `source: str, dfa: DFA` | `list[Token]` |
| `parser.parse` | `tokens: list[Token], table: SLRTable` | `CST` |
| `ast_builder.build` | `cst: CST, tokens: list[Token]` | `AST` |
| `ir.emit` | `root: AST` | `list[Quad]` |
| `ir.format_text` | `quads: list[Quad]` | `str` |
| `visualization.render_svg` | `root: AST` | `str` |
| `cli.main` | `argv: list[str]`，不含程序名 | [退出码](architecture.md#cli) |
| `cli.tables.load_tables` | `directory: Path` | 校验后返回 `tuple[DFA, SLRTable]` |

### 公共类型与表转换

从 `minic.common` 导入共享类型和转换函数。`DFA`、`SLRTable` 是 dataclass。`Token`、`CST`、`Leaf`、`AST`、`Quad`、`Rule`、`Resolution` 和 `Diagnostic` 是 TypedDict，可直接按字段名取值。

| 入口 | 参数 | 返回 |
| --- | --- | --- |
| `dfa_from_dict` | `data: dict[str, Any]` | `DFA`，恢复 `edges`、`accept` 的状态号 |
| `slr_from_dict` | `data: dict[str, Any]` | `SLRTable`，恢复 `rules` 的产生式编号及 `action`、`goto` 的状态号 |
| `table_to_dict` | `table: DFA \| SLRTable` | `dict[str, Any]`，编号转为十进制字符串 |

从仓库根目录读取 [micro 两张表](../tests/fixtures/micro/)。

```python
import json
from pathlib import Path

from minic.common import dfa_from_dict, slr_from_dict, table_to_dict

base = Path("tests/fixtures/micro")
data = json.loads((base / "dfa.json").read_text(encoding="utf-8"))
dfa = dfa_from_dict(data)
slr = slr_from_dict(json.loads((base / "slr.json").read_text(encoding="utf-8")))

assert dfa.edges[0]["i"] == 1
assert slr.action[3]["EOF"] == "r1"
assert slr.goto[0]["S"] == 4
assert table_to_dict(dfa) == data
```

JSON 文件使用 UTF-8、LF。数组保留顺序，对象按键比较。转换只改变上表所列字段的外层键，`edges["0"]["0"]` 读入后为 `edges[0]["0"]`。返回结果与输入互不共享可变容器。

编号键使用无前导零的非负十进制字符串。顶层字段或编号格式错误时，读取函数抛出 `CompileError`，`diagnostic` 的阶段为 `load`，行列均为 `None`。清单摘要、状态引用和归约目标由 CLI 加载表时检查。

<a id="tables"></a>

## 分析表

`manifest.json` 的 `version` 为整数 `1`。`lex_sha256`、`grammar_sha256`、`dfa_sha256`、`slr_sha256` 分别记录两个输入文件和两个表文件的原始字节摘要，采用小写十六进制。加载时核对版本、两张表的摘要和结构。编译阶段无需访问原始规则。

用 micro 规则生成一组表，再从另一个进程加载。输出目录须为空或尚未创建。

```console
python -m minic generate --lex tests/fixtures/micro/rules.lex --grammar tests/fixtures/micro/rules.cfg --out generated/micro
python -c "from pathlib import Path; from minic.cli.tables import load_tables; dfa, slr = load_tables(Path('generated/micro')); print(slr.rules[1])"
```

第二条命令应输出 `{'lhs': 'S', 'rhs': ['int', 'IDENT', ';']}`。

写表前和加载时都检查状态、归约目标和冲突记录。只有从 DFA 起点可达且未标为 `skip` 的接收类别才计入终结符覆盖。缺少类别时，诊断列出引用它的产生式编号，修正规则后可用原命令重试。

生成器回读两张表并核对摘要，最后将写好的清单重命名为 `manifest.json`。加载时，格式或内容错误抛出 `CompileError`（`load`），文件读写错误抛出 `OSError`。

### NFA

NFA 是生成器内部的中间结果。`lexer_gen.parse_rules(lex_text)` 按声明顺序逐条读取 `LexRule`。`lexer_gen.build_nfa(lex_text)` 接收同一份规则文本，解析正规式并构造 NFA。规则格式错误或整条规则能匹配空串时，抛出阶段为 `lexer_gen` 的 `CompileError`。

| 字段 | Python 类型 | 含义 |
| --- | --- | --- |
| `start` | `int` | 统一起点，经 ε 边到达各规则入口 |
| `edges` | `dict[int, dict[str, set[int]]]` | 按状态和单个字符查目标集合，缺少字符键表示无转移 |
| `epsilon` | `dict[int, set[int]]` | 无需读取字符即可直接到达的状态 |
| `accept` | `dict[int, LexRule]` | 接收态对应的原始规则 |

`LexRule` 保留 `kind`、`mode`、`pattern`。`line` 和 `column` 从 1 开始，定位到正规式首字符。`priority` 从 0 开始，数值越小，声明越靠前。确定化时，同一子集内有多个接收态才需要比较优先级。

用 [micro 规则](../tests/fixtures/micro/rules.lex) 逐字读入 `intx`。`move` 只走一次字符边，`epsilon_closure` 包含出发状态，返回可作为子集索引的 `frozenset`。

```python
from pathlib import Path

from minic.lexer_gen import build_nfa

text = Path("tests/fixtures/micro/rules.lex").read_text(encoding="utf-8")
nfa = build_nfa(text)
states = nfa.epsilon_closure({nfa.start})
for char in "int":
    states = nfa.epsilon_closure(nfa.move(states, char))
assert {nfa.accept[s].kind for s in states if s in nfa.accept} == {"int", "IDENT"}
states = nfa.epsilon_closure(nfa.move(states, "x"))
assert {nfa.accept[s].kind for s in states if s in nfa.accept} == {"IDENT"}
```

### DFA

`lexer_gen.generate(lex_text)` 返回化简后的 DFA。`minic.lexer_gen.generator._build_dfas(lex_text)` 供回归测试使用，依次返回确定化后的表和化简后的表。两表的状态号独立，比较时从各自的起点读入相同字符。

每个 DFA 状态对应一个或多个 NFA 状态子集。同一子集按声明顺序选出接收类别，继续读取时仍保留整个子集的转移。化简先按接收类别分组，非接收态单独分组，再按各字符的目标组细分至稳定。缺边表示停止，与转入非接收态不同。例如 `!` 尚未接收，但仍能继续读取 `=`。

`skip` 按类别生效。若同一类别在不同接收状态分别选中了 `keep` 和 `skip` 规则，生成器在声明靠后的规则行报告 `lexer_gen` 错误。

[固定示例表](../tests/fixtures/micro/dfa.json) 中，从状态 0 读 `int` 到达状态 4，继续读 `x` 到达状态 2。由同一份规则生成的表可能使用不同编号，两者都应将 `intx` 识别为一个 `IDENT`。

| 字段 | Python 类型 | 含义 |
| --- | --- | --- |
| `start` | `int` | 非接收的起始状态 |
| `edges` | `dict[int, dict[str, int]]` | 状态 → 单字符 → 目标状态，缺项表示无转移 |
| `accept` | `dict[int, str]` | 接收状态 → 同长匹配时胜出的类别 |
| `skip` | `list[str]` | 只更新位置、不输出 Token 的类别 |

扫描器取最后一个可接受前缀。若从起点到停止位置都没有接收态，在起点报告词法错误。文件结束时也按此规则输出最后一个词。

### SLRTable

[示例表](../tests/fixtures/micro/slr.json) 对 `int x;` 的动作依次为 `s1 s2 s3 r1 acc`。归约后从状态 0 按 `S` 转到状态 4。

| 字段 | 数据约定 |
| --- | --- |
| `start` | 整数，初始状态 |
| `rules` | 编号 → `{lhs: str, rhs: list[str]}`。空产生式的右部为 `[]` |
| `action` | 状态 → 终结符 → `sN` 移进状态 N、`rK` 按第 K 条归约、`acc` 接受。缺项报错 |
| `goto` | 状态 → 非终结符 → 整数目标状态 |
| `resolutions` | 冲突记录数组。每项包含整数 `state`、字符串 `lookahead`、候选动作数组 `candidates`、字符串 `chosen` 和 `reason` |

终结符必须能由 DFA 输出，结束标记 `EOF` 除外。仅在 `EOF` 上接受。内部增广规则 0 不参与普通归约。空归约弹出 0 项，保留原栈顶，再查 GOTO。

<a id="tokens"></a>

## Token 与 CST

[Token](../tests/fixtures/smoke/tokens.json) 保留原词素，即使读到整数也使用字符串。`kind` 取词法规则的类别名，扫描器在末尾追加一个 `EOF`，词素为 `""`。

```json
{"kind":"IDENT","lexeme":"x","line":1,"column":5}
```

行列从 1 开始。读入时把 CRLF、CR 归一为 LF。制表符占一列，换行后列号回到 1。EOF 位于最后一个字符之后。

[CST](../tests/fixtures/smoke/cst.json) 的内部节点按产生式右部排列孩子，叶子以 `token` 引用 Token 数组的**零基下标**。从左到右的叶子恰好覆盖所有有效 Token，EOF 不入树。下面两项分别表示 `smoke.mc` 中数字 `2` 的归约和语句序列的空尾部。

```json
{"rule":36,"children":[{"token":3}]}
```

```json
{"rule":4,"children":[]}
```

## AST

[AST 节点](../tests/fixtures/smoke/ast.json)包含 `kind`、`value`、`at` 和 `children`。`at` 是 Token 数组下标。语句取首词，二元表达式取运算符，叶子取自身，Program 取 0。空程序的下标 0 指向 EOF。

| kind | value | children 的顺序 | 产生式 |
| --- | --- | --- | --- |
| Program | null | 全部顶层语句 | 1–4 |
| VarDecl | 变量名 | 空或初值 | 12、13 |
| Assign | 目标名 | 右侧表达式 | 14 |
| Block | null | 块内各条语句 | 15 |
| If | null | 条件、真分支、可选的假分支 | 16、17 |
| While | null | 条件、循环体 | 18 |
| Read | 目标名 | 空 | 19 |
| Write | null | 输出表达式 | 20 |
| Binary | 运算符 | 左、右表达式 | 22–27、29、30、32、33 |
| Identifier / Number | 原词素 | 空 | 35、36 |

第 5–11、21、28、31、34、37 条直接传递相应的子树。空块保留 `Block`，省略的 `else` 对应只有两个孩子的 `If`。绘图按出现位置区分同值节点，按数组顺序布局。SVG 中的运算符须转义。

## IR

[四元式](../tests/fixtures/smoke/ir.json) 与[三地址码](../tests/fixtures/smoke/ir.txt)逐条对应。四个字段取字符串，空位用 JSON `null`，表中记作 —。

| op | arg1 | arg2 | result | 文本示例 |
| --- | --- | --- | --- | --- |
| 算术或关系符 | 左操作数 | 右操作数 | 临时量 | `%t1 = i <= n` |
| `=` | 源值 | — | 目标 | `i = 1` |
| `read` | — | — | 目标 | `read n` |
| `write` | 值 | — | — | `write sum` |
| `label` | — | — | 标签 | `@L1:` |
| `ifFalse` | 条件值 | — | 假出口 | `ifFalse %t1 goto @L2` |
| `goto` | — | — | 目标标签 | `goto @L1` |

按源程序顺序处理语句，先左后右计算表达式。无初值的声明不生成指令。比较值为 0 或 1，条件为 0 时走假分支。临时量从 `%t1`、标签从 `@L1` 开始，按首次分配递增。每个跳转目标定义一次，循环回边指向条件计算之前。参见[循环与分支样例](../tests/fixtures/demo/ir.txt)。

<a id="errors"></a>

## 错误

阶段失败抛出 `CompileError`，其 `diagnostic` 字段存一条 `Diagnostic`。主入口报告首错。编译结果中的 `diagnostics.json` 是数组，成功为空。

```json
[{"stage":"lex","line":2,"column":7,"found":"@","expected":[],"message":"无法识别字符 @"}]
```

- `stage` 取 `lexer_gen`、`parser_gen`、`load`、`lex`、`parse`、`ast`、`ir`、`render` 或 `io`。
- `line`、`column` 指向规则或源程序的首个错误，缺少位置时都用 null。
- `found` 记录非法字符或意外的 Token 类别，无对应输入时用 null。语法错误的 `expected` 是当前 ACTION 行允许的终结符，按名称升序排列。其他阶段可为空数组。
- `message` 给出错误原因。回归测试按阶段和位置断言。
