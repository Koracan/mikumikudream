# 03: `ask_path` 成算子

**What to build:** 问路径是一次按名字可调的调用，答案是一格路径；未知种类按名拒绝并报全清单。文件对话框的答案队列从会话搬到宿主面，所以"问人"不再需要一块会话状态，无头注入照旧有效。

**Blocked by:** None (can start immediately)

**Status:** landed（main `33814d94`）。

- [x] `ask_path(kind)` 可按名调用，`kind` 是五个已声明种类之一
- [x] 未知种类按名拒绝，拒词报全那五个种类
- [x] 答案是一格路径；注入一条答案之后，同一条调用答出那条路径
- [x] 答案队列住在宿主面，会话上没有对话框答案那一格
- [x] 这条算子不读也不写会话，只读那一格成立

**技术 lead 的独立复核**：
- 自己起窗口、注入一条答案：`ask_path('save-project')` 答出那条路径、`answer 1/1 of $MMDM_FILE_DIALOG_ANSWERS`。
- 未知名按名拒绝并报全五个种类（原文见票面验收）。
- `--api-json` 里 `kind` 的五个 values 齐。
