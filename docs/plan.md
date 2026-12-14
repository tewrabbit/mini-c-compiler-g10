# 开发分工

各模块负责人维护实现、单元测试和技术说明。[公共接口](interfaces.md)变更由调用方评审。

## 邹世豪 · `tewrabbit`

**系统设计、词法生成与集成**　[common](../src/minic/common/) · [lexer_gen](../src/minic/lexer_gen/) · [cli](../src/minic/cli/)

1. 定义公共模型、JSON 编解码与诊断。保证表可跨进程读取，节点索引能回查原始 Token。
2. 解析词法规则，完成 Thompson 构造、子集法和 DFA 最小化。与孙铭坤核对接收类别、优先级及跳过规则。
3. 实现 `generate` 和 `compile`。校验两张表、调度编译各阶段、保存结果，并区分输入错误与运行错误。
4. 维护主分支和接口变更。依据系统回归结果确定发布提交，复核安装说明、命令和源码包。

## 闻家陆 · `wenjialu727`

**语法生成与语法分析**　[parser_gen](../src/minic/parser_gen/) · [parser](../src/minic/parser/)

1. 读取带编号的产生式，计算可空性、FIRST、FOLLOW 和 LR(0) 项目集。
2. 构造 ACTION/GOTO，向邹世豪交付可加载的 SLR 表。保留冲突候选项、选择和依据。
3. 读取孙铭坤输出的 Token，完成移进、归约、接受与语法诊断，向乔恺博交付保留原始编号的 CST。
4. 核对全部产生式的归约覆盖、空归约、嵌套 if 的归属和错误位置。给出从分析栈到语法树的一条完整推导。

## 乔恺博 · `KBQ118`

**抽象语法树与三地址码**　[ast_builder](../src/minic/ast_builder/) · [ir](../src/minic/ir/)

1. 定义各产生式到 AST 的映射。折叠辅助节点，保留表达式结构、语句顺序、块边界和源位置。
2. 向孙铭坤交付统一的 AST。核对省略 else、空块和重复变量在树中的表示。
3. 翻译声明、赋值、表达式、读写、分支和循环。统一分配临时量与标签，由四元式生成文本。
4. 对照真实归约结果，检查运算次序、条件出口、分支汇合与循环回边。维护[控制流样例](../tests/fixtures/demo/ir.txt)。

## 孙铭坤 · `Stonerxx`

**词法运行、可视化与系统测试**　[lexer](../src/minic/lexer/) · [visualization](../src/minic/visualization/) · [tests](../tests/)

1. 加载 DFA，按最长匹配扫描，跟踪词素起点、跳过字符和 EOF。向闻家陆交付 Token 序列。
2. 对照完整规则验证关键字、双字符运算符、无匹配前缀及换行位置。与邹世豪复核化简前后行为。
3. 渲染 AST，保证子节点顺序、同名节点区分、特殊字符转义与离线显示。
4. 维护用例索引与集成测试。记录首个异常阶段，交对应模块修复并复测。向邹世豪交付可复现的版本、命令和测试结果。

## 合并顺序

| 检查点 | 合并条件 |
| --- | --- |
| 接口互通 | 四人分别读取 [micro](../tests/fixtures/micro/) 的表和 [smoke](../tests/fixtures/smoke/) 的中间数据，核对类型和索引 |
| 表达式编译 | `generate` 产物可供新进程使用，`compile` 从 [smoke.mc](../tests/valid/smoke.mc) 生成树图和四条指令 |
| 完整语言 | [demo.mc](../tests/valid/demo.mc) 的控制流与预期一致，合法输入覆盖 37 条产生式，反例命中首错 |
| 版本复现 | 独立环境通过[系统测试](../tests/integration/README.md)，发布说明指向同一提交和规则版本 |

[Issues](https://github.com/tewrabbit/mini-c-compiler-g10/issues) · [协作流程](../CONTRIBUTING.md)
