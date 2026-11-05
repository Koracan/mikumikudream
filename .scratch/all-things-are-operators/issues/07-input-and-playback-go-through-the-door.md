# 07: 输入与播放走算子

**What to build:** 拖骨、滚轮、平移缩放、跳帧、播放走格都经口。视口与时间视图不再直接改会话，拖动期间的候选姿态与今天一模一样。

**Blocked by:** None (can start immediately)

**Status:** landed（main `12c4a0bd` + `4aad6527`）。

- [x] 视口的指针事件经口，效果与今天一致
- [x] 跳帧与播放走格经口，效果与今天一致
- [x] 控件不再直接改会话
- [x] 拖动期间的候选姿态、松手落笔与撤销层数与今天一致

**技术 lead 的独立复核**：
- 播放走格那条调用落在 `control/resident_beat.cpp`，`src/gui/` 一处都不开（grep）。
- 我自己用控制口驱动真窗口验了播放：0.8 s 里游标 0 → 26，暂停后 28、`playing=False`。
- "每拍整窗刷新"这一笔由它在 `note_the_call` 里收掉（`widgets.refreshes` 不随拍数涨）。
