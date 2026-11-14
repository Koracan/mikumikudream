# 25: 一次调用的记录替代会话上的 carried 与 write-back

**What to build:** "这一次调用做了什么"由调用自己的结局（`answer.record`）说，会话上不再有 `carried_` 七格、`write_back_`、`note_console` 那一族；窗口的跟上读值，不读"这一次调用改了什么"。

**Blocked by:** 10

**Status:** open

- [ ] 票 03 表里这 10 行归零：S20 `begin/finish` 的 carried 七格、O3 `note_what_this_call_did`、F3 `run_the_operator_call`、F23 `close_the_window_now`、F24 `note_what_this_call_did`、F25 `close_window/help/console`、F27 `run_the_window_key`、F28 五处输入算子、F29 `structure_menu`、F43 `run_the_code_request`；另加 S21 `GizmoRun/gizmo_run_json`（09）与 S10 `render_device_/the_device_was_asked_`（07/09，宿主事实要有宿主侧落点）
- [ ] 会话上属于"这一跑"而不是"这两份输入"的格子只剩：宿主事实、派生存储、导出作业与它自己的锁、`last_error_`——逐条写清为什么它们不是输入
- [ ] 判据：那 10 条会红的判据逐条交代（改判据要说清不是放松）；`carried` 这个名字在 `src/` 零出现

## Comments

来源：票 03 第三遍，10+2 行。这一票是"会话只持两份输入"这条总验收的最后一块：把它做完，`AppSession` 上不属于两份输入、也不属于宿主事实的格子应当为零。
