# 03: 起始帧成为可写的一格

**What to build:** 一条算子改会话起始帧：进撤销、进工程文件；改高时把当前帧一起夹过来。取值域从 0 到可表示的最大帧号，超出拒绝而不是钳住。时间视图那一行给一格可编辑的起始帧，改了之后标尺从新起始帧起画，起始帧之前的键看不见但还在——把它改回去就回来。

**Blocked by:** 01

**Status:** resolved

- [x] 算子把起始帧改到 50 之后，读数里起始帧是 50、当前帧被夹到 50
- [x] 撤销一次之后起始帧回 0，当前帧停在 50 不回退
- [x] 起始帧给 -1 被拒绝；给超出可表示范围的数被拒绝；两种都不改动任何值
- [x] 存盘再读回，起始帧还是 50
- [x] 真窗口里改那一格，标尺从 50 起画，0–49 的键看不见；改回 0 之后那些键回到画面上

## Answer

已实现并合并到 main（`ddb96187`，合并提交 `3ba8af8b`）。判据：`tests/test_85_the_start_frame_becomes_writable.py`（9 例）。新算子：`set_start_frame(frame)`（可见；写编辑数据与视图，一笔写）。

真窗口复核（主检出 3ba8af8b）：当前帧 10 时把起始帧改到 50 → 答案 `{start_frame:50, frame:50, written:true}`，读数 `frame=50 start_frame=50 max_key_frame=100`，时间视图 `start=50 end=100 scroll=50 frame=50`；键仍在值里 `[0,40,100]`（0–49 的键在网格上不见）。跨 scope 撤销一次 → `start_frame=0 frame=50`（当前帧不回退）。起始帧给 -1 被拒：`the start frame -1 is not a frame this timeline can hold (the range is 0 to 2147483647); nothing was written, and both the start frame and the cursor are kept as they were`；给 2147483648 同样被拒、前后读数逐项相等。存盘再读回仍是 50。

读数：fast 114 passed（本票与 02 的 15 例在内）、self-test 385 passed、lint 绿。
