# 10: 删旧路

**What to build:** 删掉已经没有引用者的类型与函数。这一步的编译面必须是零：开始这张票时树就该编译通过，如果编译不过，说明前面某张批票留了东西，回到那张票修，而不是在这张票里补一层。

**Blocked by:** 07, 09

**Status:** ready-for-agent

- [ ] 这张票开工时全树编译通过（若不然，回到对应的批票修）
- [ ] 借条的第二份、会话下转、两半缝、旧的四条入口（常驻拍、flush、刷新控件、口上的监听者）换成 beat_viewport 与 refresh_widgets 之后剩下的空壳、会话上那些"收敛"全删（点名：`refresh_after_edit`、`recompute_the_range`、`write_the_asked_edit` 的收尾、`load_motion_into` 的收尾、`move_the_model` 手清 `derived_.frames`/`derived_.records`；以及 `go_to` 的 `scratch_` 引用、`clear_gesture_override` 的 republish、`drop_the_gesture`——账本批 02 的 B 五行与 E 三行）
- [ ] 没有新增任何别名、转发函数或兼容重载
- [ ] 旧名字在全树不存在
