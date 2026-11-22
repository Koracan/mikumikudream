# PySide6 的两处遗漏

## 为什么

窗口那一侧（原生对话框、QML 菜单、`commands` 对象）已经落地，但 PySide6 在两处还没有位置：

1. 包内 `docs/PYTHON-API.md` 的散文源 `tools/api_doc_prose.md` 没有一节讲「脚本里怎么用 PySide6 操作这个程序
   的 Qt 界面」。读者默认已经会 PySide6，所以只写最小的场景与示例。
2. `mise run setup` 不取回钉死的 PySide6 wheel，新机器还得另外记得跑 `mise run fetch_pyside6`。

## 目标

- 散文源加 `## PySide6` 一节；随它改渲染器的骨架常量与 SKILL 的索引摘要。
- `mise-tasks/setup.py` 把取回 PySide6 排进自己的步骤；在这个平台没有 wheel 记录时响亮跳过，而不是让 setup 红。

## 不在范围内

- 一行 `src/` 都不改（这一批只动 `tools/`、`mise-tasks/`、`docs/`、`tests/` 与 `.scratch/`）。
- 不介绍 Qt 控件、布局、信号槽的用法（读者本来就会 PySide6）。
- 不做 Linux 上 PySide6 与本机 Qt 的共存（仍是独立 spike），也不动 wheel 的 pin、记录与剪裁。

## 验收

- `api_doc_problems` / `skill_doc_problems` 对真出口为空；`mise run test --pattern 'test_34*'` 绿（随包逐字节）。
- `mise run setup --plan` 列出新步骤，且 Qt 仍是最后一步。
- `fetch_pyside6` 在没有 wheel 记录的平台上打印 `[SKIP]` 并退 0；有记录的平台行为不变。
