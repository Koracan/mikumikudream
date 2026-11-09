# 10: 删旧路

**What to build:** 删掉已经没有引用者的类型与函数。这一步的编译面必须是零：开始这张票时树就该编译通过，如果编译不过，说明前面某张批票留了东西，回到那张票修，而不是在这张票里补一层。

**Blocked by:** 07, 09

**Status:** done-for-the-named-list

- [x] 这张票开工时全树编译通过（若不然，回到对应的批票修）：开工那一棵是 `ddadd2db`，构造与快档 1474/1474 全绿
- [ ] 借条的第二份、会话下转、两半缝、旧的四条入口（常驻拍、flush、刷新控件、口上的监听者）换成 beat_viewport 与 refresh_widgets 之后剩下的空壳、会话上那些"收敛"全删（点名：`refresh_after_edit`、`recompute_the_range`、`write_the_asked_edit` 的收尾、`load_motion_into` 的收尾、`move_the_model` 手清 `derived_.frames`/`derived_.records`；以及 `go_to` 的 `scratch_` 引用、`clear_gesture_override` 的 republish、`drop_the_gesture`——账本批 02 的 B 五行与 E 三行）：点名的那几样都删了（`refresh_after_edit` 与 `recompute_the_range` 那两个门、`recompute_the_numbers` 那一对永远相等的数字、两处收尾、`move_the_model` 的两格手清、`go_to`/`advance` 的 `scratch_`、`clear_gesture_override` 的 republish 与 `drop_the_gesture`、`AppSession::refresh_after_edit` 那条公开的门、`reevaluate_at_the_live_frame`/`reevaluate_after_edit`、`it_may_write` 与 `a_writing_implementation`/`a_call_that_writes_ran`），但"全删"没有做到：票面自己那张表里还有 7 行在树上（`the_world_and_the_cursor_text`、`set_named_frame_checks` 与 `named_frame_checks_`、`the_load_is_finished_` 与 `finish_the_load`/`check_the_injected_frames`、`apply_world_input_injection` 与它那几个环境变量、`hand_the_batch_in` 与 `handed_batch_`、`the_picture_is_the_one_in_hand` 与 `picture_version_`、`assemble_the_view`/`the_view_of_this_call`/`the_view`）
- [x] 没有新增任何别名、转发函数或兼容重载（删除处只留调用点自己的那一句读数：live range 现在在一个地方读一次 `timeline_end()`）
- [x] 旧名字在全树不存在：`refresh_after_edit`、`recompute_the_range`、`recompute_the_numbers`、`MotionRange`、`reevaluate_at_the_live_frame`、`reevaluate_after_edit`、`drop_the_gesture`、`it_may_write`、`a_writing_implementation`、`a_call_that_writes_ran`、`scratch_`（`TimelineSession` 上那一格）全树 0 处；`flush` 只剩 stdio 的 `std::fflush` / `flush()` 与 Python 的 `flush` 方法（逐条见报告）
