# 23: 读数不再下转成 AppSession

**What to build:** 读数算子的答案由值回答：`run_state`、`run_timeline`、`run_export_progress` 与它们的读者不再 `static_cast<const AppSession &>`，也不再从会话上取"快照"；读上下文里没有通往可写会话的路，也没有第二份会话。

**Blocked by:** 03

**Status:** open

- [ ] `ReadingContext` 里没有会话（也就不再有 `static_cast<const AppSession &>` 那一步）：`state` / `timeline` / `row_model` / `export_progress` 的答案由 `const EditData &`、`const View &`、`const DerivedStore &` 三者算出
- [ ] 票 03 表里这 7 行归零：S1 `run_state`、S7 `run_timeline`、O14 `AnswerShape/OperatorAnswer` 的 State 那一份、O23 `the_session_read` 三处、F4 的 `state()`、F8 的 3 处、F11 的 `state()`/`row_model()`；另加 F9 的播放那一条（等票 08 的播放读数落成值）
- [ ] `the_session_read` 与 `the_session_of` 在这个面上零出现（今天 4 / 22 行）
- [ ] 判据：`state` 的答案在一次调用里算两次、跨进程都逐字节相同；删掉派生存储之后仍相同（票 11 的那一条会覆盖，别重复造）
- [ ] 行为若变（例如 `state` 不再报 `carried` 那几格）逐条说明是哪条判据跟着改、为什么不是放松

## Comments

来源：票 03 第三遍的逐行重数（59 已迁 / 38 未迁 / 4 过期）。这 7+1 行等的不是"某一张票落完"，而是"读数那一侧不再从会话取"这一刀，所以单独立票。
