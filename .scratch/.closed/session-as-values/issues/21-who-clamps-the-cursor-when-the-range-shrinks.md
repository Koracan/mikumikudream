# 21: 游标落在范围之外时谁来夹

**What to build:** 一条让 live 范围缩小的编辑（例如删掉最后一帧上的键）之后，游标可以落在范围之外；今天下一条读它的调用按名拒绝（`out_of_range_text`），窗口那一拍就报这一句。这条要么有个明确的形状，要么有一个明确的拒绝面，不许悬着。

**Blocked by:** 10

**Status:** resolved

- [x] 先把今天的行为量出来：一条把范围从 N 缩到 M 的编辑之后，①窗口那一拍报什么；②控制口上 `state` / `render_frame` / `beat_viewport` 各报什么；③撤销之后游标回到哪里
- [x] 选一个形状（**不许两个都留**）：
      (a) **读者不夹**：超出范围是一次明确拒绝，但拒绝面必须在**写入侧**（`take_the_edit` 里一次视图写把游标收到范围内）——代价是"编辑顺手挪游标"回到了产品里，与票 02/10 的口径冲突；
      (b) **读者夹**：读的时候按范围夹，答案里写明"夹过"（一格读数，不进判据）——代价是多一格会被当成位置的读数；
      (c) **值自己夹**：`View` 的构造不变量收"游标在范围内"，越界的值造不出来——代价是每次拿到编辑数据的新末尾就要重造视图，写门那一侧要多一步
- [x] 判据：删掉最后一帧的键之后，①窗口不打印"范围外"那一句；②`state` 与那一帧的姿态都答得出；③撤销之后与被删之前逐字节相同
- [x] 读数：三种形状各要付几次写、几格；把选中那一种与另两种的代价写进票面

## Answer

**形状 (b)：读者夹，一次写也不付。** 游标那一格不写；会话站着的那一帧是读出来的（游标收进实时范围，越界时
落在最近的那一端）。答案里多一格：`state.frame` 是它站着的那一帧，`state.cursor` 是它问的那一帧 —— 两格不同
就是"夹过"，那一格不进判据。范围那一边的拒绝面没有消失：点名范围外的 `set_frame` 仍旧按名拒绝。

### 今天的行为（修之前，开工那一棵 = main `589a060c`）

一场：三帧键（0 / 10 / 20）写在"支点"上、游标站在 20、删掉 20 那条键 → 实时范围 [0, 20] → [0, 10]，游标
停在 20（谁也没写它）。

- 窗口那一拍（真显示窗口，实时预览 + 物理开）：`beat_viewport` 自己答 `ok=true, walked=false, frame=20,
  instances=0, identity=""` —— 装配被拒之后交下去的那一批是**空**的（控件手里那张画面被换成 0 个实例）；它
  自己那行 log 说 "the live preview walked nothing (it is stopped, or it stands on the last frame)"，一句假话。
  那一句"范围外"落在 `appearance` 上：`[FAIL] appearance: [FAIL] timeline: frame 20 is not in [start, end] =
  [0, 10] …`。窗口进程的 stdout 上没有那一句（窗口每一拍不印）。
- 控制口：`state` 答得出（`frame=20, end_frame=10`）；`render_frame` 拒绝 "the frame this session stands on
  cannot be assembled ([FAIL] timeline: frame 20 is not in …)"；`dump_bones` 拒绝 "the session cannot reach
  frame 20:…"；`set_frame(20)` 拒绝，同一句；`beat_viewport` 在无窗口宿主上按名拒绝（那台宿主没有窗口），
  所以那一格只能在窗口宿主上量。
- 撤销：游标一次都没被写，撤销之后 `frame=20, end_frame=20`、编辑数据身份回到删之前那一份，姿态与那张图逐
  字节相同。③ 今天就是绿的 —— 它是**不许被弄红**的那一条，不是这一票要修的。

### 三种形状各付几次写、几格

| 形状 | 写 | 格 | 判据 ③ |
|---|---|---|---|
| (a) 写入侧夹（`take_the_edit` 里一次视图写） | 每一条让范围缩小的编辑 1 次视图写 | 0 | 红：夹过的那一下是一次游标移动，撤销不还它，撤销落在另一帧上，字节不是删之前那一份。而且这条形状今天已经住在一处（`follow_the_current_model`：换模型时把游标收到 end），选它等于两个夹点都留 |
| (b) 读者夹 | 0（夹是每次读出来的；范围本身早就缓存在 `live_end` 里，不添一次求值） | 1（`state.cursor`，游标问的那一帧） | 绿：游标一次都没写，撤销之后它就在原处 |
| (c) `View` 的构造不变量 | 每一条编辑 1 次视图写（每条编辑都带来新的末尾，写门要重造视图） | 0 | 红：夹过的那一格住在值里，撤销不还它；而且范围得成为视图的一格 = 编辑数据派生量的镜像 |

选 (b)。判据 ③ 是分水岭：只有不写的夹能让撤销交出同一份字节；(a) 与 (c) 都把"编辑顺手挪游标"请回来，与票
02/10 的口径冲突。付掉的代价就是票面写的那一格：多一格位置读数（`state.cursor`），谁读它谁可能把它当成"会话
站在哪"；它不进判据。

落地：`TimelineSession::display_frame()` 把游标收进 `[start, timeline_end()]`（越界落最近那一端）；`stand_on`
比的是这一格，于是"读它站着的那一帧"不写视图，而一条点名另一帧的 `set_frame` 照旧写并照旧按名拒绝；世界那一
拍、帧缓存的键、图片那一版里的相机、播放、`reload_with_profile`、存盘写下的 viewport.frame、`switch_preview`
与 `reset_physics` 都改读这一格。`follow_the_current_model` 整个删掉（它唯一的身体就是那个写侧夹）与它四个调
用点，`follow_the_current_model_identity` 留下来（它答的是"落在哪一份模型上"，与游标无关）。

### 读数（修之后，判据自己印的那几行）

```
[T428] after the edit: frame=10 range=[0, 10] pose=c06bff6c9eba5bd0
[T428] the pose before the edit 8f66bfbc051df659, after the undo 8f66bfbc051df659
[T428] the beat after the edit: frame=10 instances=1 identity='frame:10/start:0/preview:real-time/pose:24/edit:c57c7d6fef48'
[T428] the answers of that beat carry 3 line(s) and none of them names the range
[T428] set_frame(20) after the edit: [FAIL] set_frame(20) was refused:[FAIL] timeline: frame 20 is not in [start, end] = [0, 10] …
```

删完之后站在 10 上交出来的那一份姿态，就是删之前站在 10 上取的那一份参照（两枚 sha256 相同）；撤销之后两份
盘上产物（姿态与那张图）都回到删之前那两枚。

### 判据

`tests/test_428_the_range_shrinks_and_the_cursor_stays.py`（10 例：一扇真显示窗口 + 一台无窗口宿主，窗口冷启
1 次）。红一次（改一处：`display_frame()` 退回 `view_.cursor()`，重编，跑本模块，四例红）：

```
[FAIL] ...TheWindowBeatAnswersAtTheFrameItCanStandOnTest.test_the_beat_hands_over_the_frame_it_stands_on: the window after the edit: the picture in hand did not answer after that beat: [FAIL] appearance: [FAIL] timeline: frame 20 is not in [start, end] = [0, 10] …
[FAIL] ...TheWindowBeatAnswersAtTheFrameItCanStandOnTest.test_the_window_prints_no_out_of_range_sentence: the window after the edit: an answer of this run carries the out-of-range sentence ('[FAIL] appearance: [FAIL] timeline: frame 20 is not in [start, end] = [0, 10] …')
[FAIL] ...TheStateAndThePoseAnswerTogetherTest.test_the_state_and_the_pose_name_the_same_frame: the session after the edit: the pose of the frame the session stands on did not answer: [FAIL] the bone exit '…export-after.jsonl': the session cannot reach frame 20:[FAIL] timeline: frame 20 is not in [start, end] = [0, 10] (not one byte was written)
[FAIL] ...TheDoctoredReadingsGoRedTest.test_a_pose_of_another_frame_is_red: 'not the bytes that same frame answered' not found in "…the state after the edit says the session stands on frame 20, outside the live range it reports as [0, 10]…"
```

改回、重编、再跑：`passed 10, failed 0`。五条反证（答案里多一句出界、交出去的空批、state 点范围外的帧、
姿态交另一帧的字节、撤销交另一份字节）各自在绿的那一跑上把读数改坏，红并点名。

### 最可能被推翻的一个决定

"游标那一格是它**问**的那一帧，读不写它。" 由这一点：范围缩小时时间轴游标（窗口读 `state.frame`）跟到它站
着的那一帧，而会话里记着的"问"停在原处；等范围长回来（撤销），游标跳回原处 —— 与今天撤销之后回到原处同
形，但中间那一段"问"在界面上看不见。让读者顺手把游标写下来就没有这一段，可那就落到 (a) 的代价上，③ 红。要
翻这条决定，先翻 ③ 的口径。

## Comments

来源：票 10（分支 `mig/d10`，并入 main `d86be724`）删掉 `reevaluate_at_the_live_frame` 之后没有补游标夹取。它按"编辑不挪游标、读者按键取"的口径做了，并且如实报了"没有判据覆盖它"。这是票 10 的最可能被推翻的那一条，我把它单独立在这里，先量再选。
