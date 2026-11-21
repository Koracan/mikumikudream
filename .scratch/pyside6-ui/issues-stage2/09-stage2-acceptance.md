# 09: Stage 2 验收

**What to build:** 整个菜单在 QML 里可用：30 行都有稳定 objectName，文字随语言走，勾选随会话走，键盘与点击同路，失败有状态行，commands 模块坏掉时窗口仍可用，右键 attach 仍在，便携包里也成立。

**Blocked by:** 08

**Status:** ready-for-agent

- [ ] 30 个 `Action` 都有 objectName；每个都能被 `findChild` 找到并 `trigger()`。
- [ ] en/zh 切换后四菜单标题与 30 行文字正确；快捷键文字正确。
- [ ] 每个勾选行的 `checked` 与状态一致；undo/redo 的 `enabled` 正确。
- [ ] keymap 的每个键触发同一 `Action`。
- [ ] 失败命令在 `statusText` 留一行；坏 commands 模块下窗口启动、C++ 行可用。
- [ ] 结构视图右键的 attach 行工作；`--api-json` 的版本与字段正确；便携包跑一遍。
