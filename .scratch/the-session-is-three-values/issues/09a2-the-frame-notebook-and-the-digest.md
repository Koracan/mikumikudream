# 09a2: 帧记事本与 frame 摘要

**What to build:** 时间线机器的第三块——帧记事本与"这一帧的字节"那一份摘要。帧记事本那一格（`frames`）进来，键由帧号、起始帧、预览、视图帧键与编辑数据身份组成（**没有会话序号**：会话代号已废），`digest --scope frame` 重新答得出；同时把世界回退与记事本之间的那一段自证搬过来。

**Blocked by:** 09a1（世界进存储）落地

**Status:** ready-for-agent

- [ ] 帧记事本那一格按上面那五个键命键；`digest --scope frame` 答得出（旧树那一条拒答关掉）
- [ ] `TimelineFrameState` 的记名在键相等时还算答案，键不相等时不算（一条记名只在它是手上这份值的那一帧时才算）
- [ ] 世界回退之后的那一段自证搬过来（见 Comments 第一条）：从快照重放出来的那一帧，若与记事本里那一帧的姿态水印不一致，只丢那一条记事，不上升为错误、也不让世界为它重建一次
- [ ] 快照环那格（`snapshot_readings().interval`）是这段自证的唯一开关：环关着（实时预览）时它什么都不判
- [ ] 旧树一行未动
- [ ] 器械：`probe_the_world` 或新增一段读它——回退之后重放的一帧与记事本的记名一致时绿、把水印改坏时只丢那一条

## Comments

**这一条是 09a1 留在这里的欠账，原文如下。** 旧树 `seek_world` 在"把世界放到快照上、把中间那几帧重放一遍"之后还有一段自证（`timeline_world_snapshot.cpp` 的 `note_the_replayed_frame`）：这一帧已经有一条答案记着它第一次交出来的字节（`pose_sha256`），而从快照回来重放交出来的如果不是那一份，就只丢那一条（`frames.forget(frame)`）并记下"这一条不再算答案"。它判的是**帧记事本的一格**，于是判据是"这一格若没有读者，这一条自证也没有读者"。

**为什么 09a1 不能搬：** 09a1 只把世界那一格（`PhysicsStepper` + 读数 + 账）搬进存储；帧记事本那格（`frames`）这一层今天没有读者——记名的类型与格子都在存储里，但没有人写它、也没有人读它（`digest --scope frame` 仍是 05a4 留下的按名拒答）。把这段自证搬过来而没有记事本可判，就是一条永远绿的空判：判据不取负载、也不许是空判，所以 09a1 把它写在这张票上而不是写进代码。

**接点：**

- `DerivedStore::frames` 与 `the_frame_recorded_at` / `note_the_frame_recorded_at` 已经在存储里（05a4/05a5 搬过来的），这一票给它读者与写者。
- `set_frame` / `step_frame` 是"走到某一帧"的两个入口（09a1 落的），记名的写点在这里；`the_world_stands_on_the_frame` 返回的 `WorldRead` 已经带着 `restored`（快照的帧）与 `replayed`（重放了几帧），自证要的两件事都在里面，不必再问世界一次。
- `digest --scope frame` 的键在 09a 那张票里已经写死（帧号、起始帧、预览、视图帧键、编辑数据身份）；`digest_family.cpp` 的按名拒答是它的入口。
- 世界那一格不参与丢弃（`kDroppableCellCount` 里没有它），帧记事本的条目参与（表里那一档是 `let_a_frame_go()`）：自证要丢的是**一条记事**，不是世界。
