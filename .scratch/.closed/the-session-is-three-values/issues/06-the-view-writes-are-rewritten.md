# 06: 写视图在新树上重写

**What to build:** 改视图的那一族在新树上重写，答案带视图载荷，落地走视图那一格；写完删掉旧树上那一段。

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] 视图算子不收会话（读数）
- [ ] 视图的落地只经过口（读数）
- [ ] 旧树上写视图那一段已删（贴文件与行数）
- [ ] 临时目标仍编得过
- [ ] 没有为迁移留下任何兼容口

## Comments

拖动与播放是最热的路径：每写一次视图就造一个新视图（三次内容哈希）。这一张不改身份的计算时机，只在票面记下这条读数。

## 技负责重切（2026-11-13，按"要不要机器"）

| 票 | 算子 | 要什么 |
| --- | --- | --- |
| **06a** 值级视图写 | attach_view、discard_candidate_pose、move_view、play_pause、select_bone、select_key、select_model、select_row、set_preview、switch_panel | 只要三份值（`write_the_*` 那些门是纯的） |
| **06b** 要机器的 | pick、render_display、set_frame、step_frame | 时间线机器（09a 之后） |

`switch_panel` 今天在旧树里声明写面为空但就地改视图——新树里它是 `AnswerWith<View>`。
