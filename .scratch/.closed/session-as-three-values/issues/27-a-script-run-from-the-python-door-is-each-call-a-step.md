# 27: 从 `python --script` 进来的那一段脚本，一条调用一步

**What to build:** `mmdm_gui python --script` 这条输入不开脚本作用域（它用 `ScriptAccess` 而不是 `ScriptScope`），所以那样跑的一段脚本是"每条调用一格"，不是"整段一格"。这是"一段脚本是一次编辑"这条话的一个例外。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] 先量：窗口侧有多少判据靠"一次调用一条 `[STEP]`"这个形状（票 10 的探针读数：9 条调用 9 条 `[STEP]`）
- [ ] 判：让这条输入也开一层作用域，是否会推翻那些判据的期望值；若会，**报我**，不要自己改期望值
- [ ] 若做：`ScriptAccess` 与 `ScriptScope` 两条路收成一条，并把"一段脚本 = 一层作用域 = 一步"写进 `docs/glossary/scene-editing.md`
- [ ] 三样绿；判据改动逐条；件数净增减 ≤ 0

## Comments

票 10 报告第 8 节点名这一处："它是「一段脚本是一次编辑」这条话的一个例外，值得单独一票"。

