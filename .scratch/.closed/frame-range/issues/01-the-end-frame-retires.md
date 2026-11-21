# 01: 末尾帧退场，最大有键帧登场

**What to build:** 当前帧只受起始帧限制，可以走到任何一帧；读数里原来报末尾帧的那一格改报最大有键帧（镜头轨与全部模型的键里最大的那个，全部键都在起始帧之前时报起始帧）；工程文件的时间轴段只剩帧率与起始帧，旧文件里的两个末尾成员被认出来就丢；开会话不再收钉住末尾那个参数；单步只钳左端；播放停在最大有键帧、不绕回。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 把当前帧设到所有键之后很远的一帧答 ok，读数里当前帧就是它，最大有键帧不变
- [x] 全部键都落在起始帧之前时，最大有键帧报的是起始帧
- [x] 往右单步越过最大有键帧不被挡住；往回退到起始帧被钳住，答案里说明被钳住
- [x] 播放走到最大有键帧停下，不绕回
- [x] 存盘之后时间轴段只有帧率与起始帧
- [x] 读一份带末尾成员的旧工程成功，再存回时那两格不见、也不进不认识的那一组
- [x] 开会话点了钉住末尾那个参数被拒绝，答案里点名它没有这个参数
- [x] 写一个键之后最大有键帧立刻正确；十万键的工程里读一次与十个键的工程同量级

## Answer

已实现并合并到 main（`89d75cbb`，分支 `frame-range/01-end-frame-retires`）。

读数（main 89d75cbb，14 核）：

- fast 86 passed / 0 failed（`build/test-results/*-fast-j14.txt`），基线 83（删 test_50 十例、加 test_81 十三例）
- full 148 passed / 0 failed，基线 145
- self-test 385 passed / 0 failed，与基线同数
- lint 绿

八条判据在 `tests/test_81_the_max_key_frame_is_the_last_key.py`，全部只走算子调用口，且各带一条反证：

1. 键在 3/7/40，`set_frame(400)` 答 ok，读数 frame=400 而 max_key_frame 仍是 40
2. `open_session(start=100)` 后在帧 10 写键，时间轴与状态都报 max_key_frame=100
3. 从最大有键帧 5 往右 `step_frame(1)`→6、`step_frame(10)`→16（无 clamped）；回 0 再 `step_frame(-1)` 报 clamped、asked_frame=-1、frame=0
4. 真窗口里连打 8 次 `beat_viewport`：帧号走到 5 停住，落到 5 的那一拍 playing 已是假，之后不前进也不回 0
5. 存盘的 scene.timeline 键就是 ["fps","start"]
6. 塞进 end=400/end_live=400 的旧工程能打开、max_key_frame 报键算出的 5，存回后时间轴仍是 ["fps","start"]
7. `open_session(start=0, end=30)` 被拒，答案点名 has no parameter --end
8. 乱序写键每步都正确；10 万键工程 0.047 ms/轮、10 键工程 0.024 ms/轮（同量级，阈值 8 倍）

取舍：播放落在"走到最大有键帧的那一拍"就把 playing 写成假；`export_camera` 与时间视图自己的 `end_frame` 报的是产物/绘制跨度，不是时间轴末尾，未改名（形状归 02/03）。
