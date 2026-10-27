# 19: 判据读计数，不读秒表

**What to build:** 把"不卡"翻成三条计数判据，读产品自报的那几格：暂停且物理关时一拍不重蒙皮；行没变时格子不重建；一拍的上传字节数不随键总数增长。每条带一条产品级反证。

**Blocked by:** 17, 18

**Status:** resolved

- [x] 第一条：暂停且物理关时连推十拍，`skin_count` 增量为 0
- [x] 第二条：同一帧连推十拍，格子重建次数增量为 0
- [x] 第三条：把键总数翻倍，一拍的上传字节数不变（同一次跑内两臂之差由 bench 给，判据只判"不随键数增长"这条形状）
- [x] 三条各自的反证：把对应的工作塞回每一拍，那一条必须红，且红里点名判什么、期望什么、实际拿到什么
- [x] 三条都不读时钟、不设超时：它们只读计数
- [x] 每条都答得出"产品换一种同样快的写法时它仍然绿"（票里写清）

## 今天的样子

没有产品帧时间判据：`tests/` 里没有任何一拍多少毫秒的断言，bench 条目一律只记不判。存在的是节拍速率与落后（`tests/test_122`）、相位调用次数（`tests/test_102`）、读命令的微秒/键斜率（`benchmarks/cost_vs_project_size.py:139`）。

## 判不了什么

- 三条合起来不等于"不卡"：它们判的是"没做不该做的事"。真正的时长由 16 建立的 bench 读数回答，且永不作判据——这是 spec 里"判据不读负载"那一条的直接后果。

## Comments

### 做了什么

`tests/test_266_the_counts_take_over_from_the_stopwatch.py`（七条用例）与 `tests/window_ledger.py` 里两格登记（一台窗口的冷启预算 + 宿主类别）。产品源码一个字节没动（`git diff -- src/` 为空）；没有新造读数，三格的来源都是既有那几格：

| 计数 | 那一格 | 谁印的 | 本模块怎么读 |
| --- | --- | --- | --- |
| 一、`skin_count` | KEEP 行的 skin_count | 器械 `beat_keeps_its_state_test.exe`（18 号那个） | `--steps 10`，读 `beats/beat-1..10` 这十行 |
| 二、`cell_rebuilds` | time_view 的 cell_rebuilds / cells_built / cells_total / frame / playing | 真窗口的 `time_view` 算子 | 一拍读一次，十拍连读 |
| 三、`uploaded_vertex_bytes` | viewport_ledger 的 uploads / uploaded_vertex_bytes / last_identity | 真窗口的上传账 | 两臂各三拍，每拍读一次 |

- 第一条为什么不读上传账那一格：上传账的 `skin_count` 是**最后一次上传的那一批**的装配账。姿态逐位不动的一拍连一条上传记录都不产生（画面没变，窗口不重交那一批），所以那一格会一直答上一批的那个数 —— 拿它判这一条就是拿一个陈旧值判"这一拍"（本票探过：`single-leg-ik` 上十拍，`uploads` 停在 3、`skin_count` 停在 0，那是装载那一批的账）。器械的 KEEP 行是每一拍现装配一次再数的，所以这一条走器械。上传账那两格仍归第二 / 第三条与 `test_178`。
- 第一条的现场："物理关"在窗口那一侧没有可判的拍。用产品自己的物理预览开关把它真的关掉（`toggle_physics`，profile 从 stable 变成 none、physics=false）之后世界不再站在游标上，驻留节拍一拍都不来了：探针十次泵，`beat_count` 停在 2（2 → 2）。所以这一条的现场是"物理在走、而刚体一根都不在骨上"（`single-leg-ik`，6 骨、0 刚体）：世界每拍往前，姿态逐位不动 —— 正是"这一拍没有东西该被重蒙"。判据里连"姿态真的没动"（`pose_serial` 与起点相同）与"拍真的走了"（`beats` 逐拍 +1、物理写回逐拍 +1）都一起判，否则那个 0 是"零拍"的 0。
- 第二 / 第三条共用一扇真窗口、一份会话：十拍读一次 `time_view` 与 `widgets`（第二条），换一次行过滤档读一次（那些计数器的"活着"对照），再在同一份会话里换两份键数翻倍的动作各走三拍（第三条）。样本由 `tools/mmd_harness/scale_motion.py` 造（每轨 4 / 8 键，帧域 0..30），骨名来自 `mmdm inspect`，落点 `build/test-tmp/t266-counts/`。
- 两臂的键总数由判据自己核：行模型的骨行 `key_frames` 加起来是 16 与 32（恰好 2 倍）。
- 窗口预算：这一跑 `window_cold_starts=1 window_cold_start_budget=1`；两次器械各是一个控制台进程，不起窗口。

### 判据在哪

- 一、`test_ten_paused_beats_skin_nothing`：十拍逐拍 `skin_count=0`，十拍之和（增量）为 0。
- 一（对照臂）、`test_the_control_arm_skins_every_beat_the_physics_moves_a_bone`：物理真的在推骨的那一份样机（`single-joint-pendulum`）十拍逐拍 ≥1 —— 这一格不是死钉子。
- 二、`test_ten_same_frame_beats_rebuild_no_cell`：十拍（每拍一次"产品自报的拍数真的 +1"的事件等待）`cell_rebuilds` 与 `cells_built` 的增量都是 0；`frame` 十拍不变；`cells_total`=3（面板里真的有格子）；换一次行过滤档恰好 +1（计数器活着）。
- 三、`test_doubling_the_keys_does_not_grow_one_beats_upload`：两臂键数 16 / 32，两臂三拍都真的交了新批（`uploads` 逐拍 +1），字节数 `many <= few`，且 `few > 0`（不是"零对零"）。
- 三条只喂坏读数的反证（不起窗口、不改产品）：`test_a_re_skin_that_follows_the_beat_is_named`、`test_a_cell_rebuild_that_follows_the_beat_is_named`、`test_upload_bytes_that_follow_the_keys_are_named`。

### 先红后绿（三份原始输出 + 绿）

三次都是**把对应的工作塞回每一拍**（改盘上的源码、重编、跑本模块、跑完改回去），每次只有那一条红，另外六条绿：

一、装配每拍都重蒙（`src/session/viewport_scene.cpp` 的 `the_pose_holds` 恒 false）。`build/test-results/20261027T154041Z-pattern-j3.txt`：

    [RESULT] passed 6, failed 1, errored 0, skipped 0, unknown 0
    [FAIL] ...test_ten_paused_beats_skin_nothing: the 10 same-frame beat(s) skinned 10 time(s) in all,
           expected an increment of 0
    beats/beat-1: the beat skinned 1 time(s), expected 0: the world advanced and no rigid body pushes a
           bone, so every pose value is bit for bit where it was ... (the beats so far stand at 1)
    beats/beat-10: ... (the beats so far stand at 10)

二、格子每拍都重建（`src/gui/time_view.cpp` 的 `sync_view` 把 `rows_revision_ + beat_count_` 交给格子）。`build/test-results/20261027T154109Z-pattern-j3.txt`：

    [RESULT] passed 6, failed 1, errored 0, skipped 0, unknown 0
    [FAIL] ...test_ten_same_frame_beats_rebuild_no_cell: the 10 same-frame beats rebuilt the cell list
           10 time(s) in all, expected an increment of 0
    the paused beat 'beat-1': the cell list was rebuilt 1 time(s) over the ten same-frame beats, expected
           an increment of 0: no row and no visible range changed, so there is nothing to rebuild
           (7 before, 8 now)
    the paused beat 'beat-10': ... (7 before, 17 now)

三、顶点流按键数长（`src/session/viewport_scene.cpp` 装配完再往流里按每个键加一个顶点）。`build/test-results/20261027T154153Z-pattern-j3.txt`：

    [RESULT] passed 6, failed 1, errored 0, skipped 0, unknown 0
    [FAIL] ...test_doubling_the_keys_does_not_grow_one_beats_upload: one beat uploaded 1280 byte(s) on
           the arm with 16 key(s) and 1792 byte(s) on the arm with 32 key(s): the bytes one beat transfers
           must not grow with the motion's key count

四、绿（改回去、重编之后，本模块与相邻面一起跑）。`build/test-results/20261027T154241Z-pattern-j6.txt`：

    [T266] the arms: few=16 keys many=32 keys (per track 4 / 8, span 30)
    [T266] 'single-leg-ik', 10 beat(s) on one frame: the world advanced [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
           skin_count per beat [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    [T266] the control arm 'single-joint-pendulum': skin_count per beat [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
    [T266] ten paused beats: cell_rebuilds 5 -> 5, cells_built 3 -> 3, cells_total 3, beat_count 2 -> 12;
           one filter switch 5 -> 6
    [T266] one beat, two arms in one window: keys 16 -> 32, uploaded_vertex_bytes/beat
           [768, 768, 768] vs [768, 768, 768]
    [T266] the doctored re-skin: ['beats/beat-2: the beat skinned 1 time(s), expected 0: ...']
    [T266] the doctored rebuild: ["the paused beat 'beat-4': the cell list was rebuilt 1 time(s) ..."]
    [T266] the doctored bytes: ["one beat uploaded 768 byte(s) on the arm with 16 key(s) and 1536 byte(s)
           on the arm with 32 key(s): the bytes one beat transfers must not grow with the motion's key count"]
    [RUN] tier=pattern jobs=6 elapsed=15.1s cases=42 pass=42 fail=0 error=0 skip=0 unknown=0
    counts: cases=42 passed=42 failed=0 errored=0 skipped=0 unknown=0 => green

同一跑里的相邻面：`test_263`（7）、`test_265`（11）、`test_178`（5）、`test_197`（7）、`test_run_all_cold_start_budget`（5）。

### 每条为什么"产品换一种同样快的写法时它仍然绿"

- 一、只判"这一拍蒙了没有"，不判凭什么不蒙：记住姿态、比一份摘要、比顶点流、把缓存放进会话或求值器、把"没变"的判定换一处做，都行 —— 只要那一拍没重算顶点，它读 0；重算了就是 ≥1。它也不判装配几次、不判顶点流的字节（那是 18 与 `test_178`）。
- 二、只判"格子那一版变了几次"，不判格子长什么样、存在哪、按什么寻址：换成别的容器、不再存身份字符串、按需算 x，都行；它红的唯一情形是"一拍就是一次重建"（包括只重建看得见的那一段 —— 那仍是每拍付一遍的同一笔活）。
- 三、只判"这一拍传上去的字节跟不跟键数走"：整条流重传今天是绿；将来只传动过的顶点（每一笔跟顶点数走、不跟键数走）也是绿；换顶点布局、换打包、换缓冲策略都绿。它红的唯一情形是每拍传的量里有一项乘上了键数。判据不比任何一个绝对数，也不与任何存盘基线比。

### 三条都不读时钟、不设超时

本模块里没有 `import time`、没有 `sleep`、没有 `timeout=`、没有一处 `elapsed`（`grep` 为空）。唯一等待的形状是"产品自报的 `beat_count` 真的走过一拍"这个可判事件：等不到就红并点名"the resident beat did not come at all (beat_count stayed at ... over N pump(s))"，不按秒退；器械那一侧同样只有"拍走了几拍"的计数。

### 判不了什么

- 三条合起来不等于"不卡"：它们判的是"没做不该做的事"。一拍的时长只进 bench，绝对读数只记不判。
- 第一条的"物理关"不是 profile `none`（那一档没有拍），是"世界在走、刚体一根都不推骨"。真正 profile=none 的会话里驻留节拍一拍都不来，那一侧的"没做不该做的事"是本模块判不了的空集。
- 第三条的两臂是 16 / 32 键（4 骨的小样机）：真资产上 98.5 倍那一档只有 bench 的 `cells_total`（73 / 7192）在看着，它不在测试里。判据判的是形状，不是斜率。
- 上传账要真窗口的 RHI；离屏空壳按缺窗口具名拒绝。渲染后端之间的差别不在本模块（那一族各有主人）。
- 本模块不判"重建得像不像"：它只看次数与字节数；一次"重建了 1 次但造错了格子"要由 `test_263` 的像素往返接住。

### 越界与跨票

- 产品源码一个字节没动（三次注入都已改回去，`git diff -- src/` 为空）。
- 新增 `tests/test_266_the_counts_take_over_from_the_stopwatch.py`（563 行）；改 `tests/window_ledger.py`（两处登记：`WINDOW_COLD_START_BUDGETS` 的 1 与 `WINDOW_HOST_REASONS` 的一条 `[window-run]`）。没有第二份读数格子，没有新器械，`tests/run_all_graph.py` 与 `test_85_link_determinism_flag.py` 的链接边表不动（用的是 18 已经建好的那个器械）。
- 与 17 的关系：17 判的是"暂停的一拍不重建格子"（三拍）与三条像素往返；本票判同一格计的十拍与"计数器活着"的对照，并把这一条接到"不卡"那句验收话上。
- 与 18 的关系：18 判三拍与那五个计数格；本票只读它的 `skin_count` 一格、十拍，并把它与另外两条计数并成一组。
- 16 的 bench 读数不变（本票不加一格读数、不改样本）：同一跑里 `light` 15038 键 `cells_total`=73、`dense` 1481552 键 `cells_total`=7192，上传账两臂 `uploaded_vertex_bytes=805248`、`skin_count=1`、新建缓冲 0。
- 要拍板的一点：第一条落在器械的 KEEP 行上，而不是上传账。理由是上面那条（上传账的 `skin_count` 在"什么都没变的一拍"上是陈旧值）。如果将来上传账长出一格"这一拍装配蒙了几次（每次装配都记一条，不随上传走）"，这一条可以搬回窗口那一侧，判据本身一格不用改。

### bench（只记，不判）

`mise run bench --no-build -- --label t19` → `build/bench-results/20261027T153923Z-t19.txt`：13 条待测项 13 measured、0 void、0 invalid、`[RUN] elapsed=207.655s`；本次自己的标定 26.926 ms（五轮 30.816 / 26.926 / 27.309 / 29.392 / 29.742，机器上同时有别的活）。`one_beat_occupancy` 两臂（真显示窗口、`miku.pmx`、25164 顶点）：

| 读数（ms/拍） | light 15038 键 pass1 / pass2 | dense 1481552 键 pass1 / pass2 |
| --- | --- | --- |
| real_time_world_advance | 0.870 / 0.869 | 0.989 / 0.815 |
| viewport_assembly | 2.168 / — | 2.391 / 2.150 |
| viewport_beat_hand_over | 0.032 / — | 0.032 / 0.031 |
| viewport_beat_upload_and_draw | 0.561 / — | 0.644 / 0.635 |
| 一拍（四格之和） | 3.631 / 3.580 | 4.055 / 3.632 |

两臂之差（+0.42 ms 的 pass1、-0.05 ms 的 pass2）仍在同臂两遍之间的抖动那一量级，结论与 16 / 17 / 18 三次一样：四格相位里没有一笔随键数增长；`cells_total` 73 vs 7192 仍是那一格里唯一与键数成正比的东西，而它现在每拍重建 0 次。只记不判：绝对毫秒不进任何判据。
