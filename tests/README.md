# 测试用例

[cases.json](cases.json) 以 `id` 标识输入，`file` 相对本目录。`expect.stage` 取 `ok`、`lex` 或 `parse`。错误用例同时给出从 1 开始的行列。`check` 描述还需核对的结构或语义。

| 样例 | 检查对象 | 判断依据 |
| --- | --- | --- |
| [micro](fixtures/micro/) | 读表、扫描和移进归约 | `int x;` 对应 3 个单词及 EOF，按小文法第 1 条归约 |
| [smoke](valid/smoke.mc) | 表达式编译 | [预期文件](fixtures/smoke/) 含 Token、CST、AST、四元式和指令文本 |
| [demo](valid/demo.mc) | 声明、读写、循环、分支、赋值 | [指令序列](fixtures/demo/ir.txt) 中，`i == 3` 时该项加两次，输入 4 对应的和为 13 |

micro 使用独立文法，检查到 CST 为止。smoke 和 demo 使用 [mini-C 规则](../specs/README.md)。

## 回归范围

| 行为 | 用例 |
| --- | --- |
| 最长匹配、关键字和关系运算符 | [keywords](valid/keywords.mc) · [comparisons](valid/comparisons.mc) |
| 左结合、括号与最近的 else | [associativity](valid/associativity.mc) · [nearest_else](valid/nearest_else.mc) |
| 空块、嵌套块、空语句序列 | [blocks](valid/blocks.mc) · [whitespace](valid/whitespace.mc) |
| 无法识别的词素 | [illegal](invalid/illegal.mc) · [bang](invalid/bang.mc) |
| 不合法的比较、声明与一元负号 | [chain](invalid/chain.mc) · [comma](invalid/comma.mc) · [unary](invalid/unary.mc) |
| 缺少分隔符、意外结束、孤立 else | [semicolon](invalid/semicolon.mc) · [paren](invalid/paren.mc) · [missing_brace](invalid/missing_brace.mc) · [orphan_else](invalid/orphan_else.mc) |

新增缺陷用例时，把输入缩到仍能触发错误的最短片段，登记到索引中。[单元测试](unit/README.md) 检查首个出错模块，[系统测试](integration/README.md) 验证用户可见的结果。
