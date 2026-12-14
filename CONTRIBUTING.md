# 参与开发

[模块负责人](docs/plan.md) · [接口定义](docs/interfaces.md) · [测试用例](tests/README.md)

## 环境

从仓库根目录使用 Python 3.11。开发依赖由 [pyproject.toml](pyproject.toml) 管理。

```bash
python -m venv .venv
```

PowerShell 执行 `.\.venv\Scripts\Activate.ps1`，macOS 或 Linux 执行 `source .venv/bin/activate`。激活后安装并检查导入路径。

```bash
python -m pip install -e ".[dev]"
python -c "import minic; print(minic.__file__)"
```

## 从 Issue 到分支

先查[已有任务](https://github.com/tewrabbit/mini-c-compiler-g10/issues)。新任务写清输入、预期变化和验收用例，缺陷附最小复现。用 Assignees 指定一位负责人，依赖其他改动时链接对应 Issue。进度与阻塞原因留在同一条讨论中。

从最新的 `main` 开分支。分支名包含类型、实际 Issue 编号和改动主题。以修复最长匹配为例：

```bash
git switch main
git pull --ff-only origin main
git switch -c fix/12-longest-match
```

用本人关联 GitHub 的邮箱提交。一个提交表达一项可解释的变更，例如 `fix(lexer): 在无转移时回到最后一个接收位置`。

## 验证

| 改动 | 随 PR 提交的证据 |
| --- | --- |
| 规则或分析表 | 触发变化的输入，重建前后的类别、动作或诊断 |
| 公共接口 | 读写双方的修改、对应样例及调用方测试 |
| 缺陷 | 能复现原错误的最小用例和修复后的结果 |
| 文档 | 核对过的命令、路径或示例 |

```bash
git diff --cached --check
python -m ruff check src tests
python -m pytest
```

用 `git diff --cached` 核对提交范围。未覆盖自动化测试的路径，在 PR 中给出复现步骤与观察结果。

## 评审与合并

- PR 目标为 `main`。完成整个任务时在正文写 `Closes #12`，只完成部分工作时写 `Refs #12`，列明剩余项。
- 至少一位其他成员复核。接口变更由调用方验证样例，规则变更需重建分析表。修改后在原 PR 回复复测结果。
- 由合并人检查冲突、评审结论和验证结果，使用合并提交保留原始提交。合并后核对关联 Issue 状态。主分支修复也通过 PR 合并。

核心算法由成员自主实现。引用外部资料时标明来源，使用生成式工具时记录用途和人工核验过程。
