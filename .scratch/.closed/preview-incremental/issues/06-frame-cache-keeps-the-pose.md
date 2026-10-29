# 06: 帧缓存存姿态与蒙皮，陈旧不再冒充命中

**What to build:** 后退到已经算过的帧，画面与摘要直接来自缓存里的求值结果，不再依赖驻留求值停在哪儿；同时"同一帧编辑过但世界结果陈旧"不再被判成命中。

条目存那一帧的骨骼与形态权重、以及逐模型的蒙皮结果，按帧号索引。世界不走缓存，命中之后"世界停在别处"要说出来，不许让"世界已到位"这句话说谎。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [x] 导出预览从 900 退到 800：重放计数不涨，而画面与摘要与"从起始帧跑到 800"逐位相同
- [x] 同一帧上改一根骨之后立刻读：装配拿到的是编辑后的姿态（今天可能拿到陈旧的）
- [x] 命中之后，任何读世界位置的读者拿到的仍是真实世界位置，或者读到一次具名的"世界陈旧"
- [x] 关掉帧缓存时，逐位结果与今天相同
- [x] 反证：注入"命中直接返回旧姿态"，第一条的画面比对必红

## 判不了什么

不判世界重放被省掉（那要世界快照，见 0032）；不判缓存的内存上限；不判实时预览——帧缓存只对导出预览生效。

## 条目换成那一帧的结果（条目现在长什么样）

一条缓存是`FrameCacheEntry`（`src/session/frame_cache.h`）：

- `state`：那一帧的 `TimelineFrameState`（帧号、身份、姿态水印、物理推没推）；
- `edit_identity`：算它时那一份编辑数据，拼法与 `TimelineSession::frame_identity` 相同；
- `evaluation`：逐模型那一份 `ModelEvaluation`（每根骨的 `BonePose` 与形态权重，加上蒙出来的
  `skinned_positions` / `skinned_normals`）；
- `poses`：逐模型那一份 `PoseChannel`（物理写回落在场景上的那一格）。

写点只有一个（`TimelineSession::remember_the_frame_in_the_cache()`），于是身份表那行的 `advanced_by` 从
`stand_on()` 改成它。读点三个：`go_to()`（命中就答）、`digest_frame()`（点名的那一帧直接从条目算）、
`frame_state()`（`physics` 那条读数的那三格）。

## 改形的既有判据（原来判什么 / 改成判什么 / 为什么不是弱化）

1. `tests/test_15_timeline.py` 的 `test_cache_hit_returns_exactly_the_fresh_run_bytes`：
   原来比 `frame / frame_identity / pose_sha256 / edit_identity / time / camera` 那六格，而且比的是**第一次**
   到第 5 帧那一格（那一次还是未命中）。改成：命中那一趟（`requests[-1]`）的六份流（骨 / 世界 / 局部 /
   顶点 / 法线 / 姿态）与点名的那一枚摘要，分别与"直接跑到第 5 帧""同一趟第一次到第 5 帧""关掉缓存的同一条路"
   逐位相同；再加两格——命中之后世界停在它站着的那一帧（`world_stands_on_the_frame` 是假、
   `world_frame_after` 是 3），关掉缓存那一臂则相反。原来那六格一个没少，多出来的是"交出来的就是那一帧"。
2. `tests/test_15_timeline.py` 的 `off-by-one` 反证：身份比较现在把"上一帧那一条"也挡住了，所以那条注入
   改成连身份一起冒充（`$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one` 跳过身份比较）——它仍然交回别的帧的字节、
   仍然由 `cache_mismatch` 当场点名、仍然 rc=1。不是弱化：坏法从"键错了"变成"键与身份一起错了"，
   而判据（`cache_mismatch` + `cached_identity`）一个字没动。
3. `tests/test_107_nothing_replays_unless_someone_names_it.py`：
   原来判"点名之后世界一定跑到游标那一帧"。算过的帧现在由缓存作答、世界停在它自己那一帧，所以这一句不再是
   事实。改成判"点名交出来的是游标那一帧的那一份字节"：`upload_frame` 是游标、那一批的 sha256 是这一帧
   这一趟的那一份，并且世界那一格与"这一帧是谁答的"一致（世界站在游标上，或者这一帧是这一趟早就算过的那一帧
   而重放次数是 0）。另加一条：同一帧被点名两次，两次交出来的批次必须相同（这一条走的就是缓存那一臂）。
   比原来多判了字节，不是弱化。
4. `tests/test_103_world_start_points.py` 的 `describe()` 那一行（这一票之前它红不了，两臂都走不到命中）：
   行里多两格 `stands=`（世界站在这一帧上）与它旁边那一格世界帧号——这一票把"世界在哪一帧"与"谁答的这一帧"
   分开了，证据行跟着分开写。判的东西一个没动。
5. `session_state` 与每请求格各加一格：状态里 `world_results_stale`（世界那一份结果旧了没有，与
   `world_frame` 是两件事），每请求里 `world_stands_on_the_frame`（`world_frame_after == frame` 的投影）。
   两格都进了声明表，所以 test_123 / test_126 / test_210 读声明那一族自动跟上。

## Report

### 做了什么（逐条对验收点）

1. **条目存那一帧的结果**：`src/session/frame_cache.h/.cpp`（`FrameCacheEntry` / `FrameCache` /
   `the_entry_still_answers` 一处答案）、`src/session/frame_cells.h`（一帧的身份 / 状态 / 六格摘要从
   `timeline.h` 搬出来，`frame_cache.h` 与 `digest_sources.h` 都要看它们而不成环）、
   `src/session/timeline_frame_cache.cpp`（写点 `remember_the_frame_in_the_cache()`、读点
   `hold_the_cached_frame()`、`the_frame_is_cached()`、`standing_of()`）。按帧号索引，一条也不挤出去。
2. **命中之后驻留姿态就是那一帧的姿态**：`SkeletonEvaluator::hold_the_frame()`（唯一的落点：`results_` 与
   场景的姿态通道一起换成条目那一份，姿态号只在逐位不同时前进——装配的"姿态没变就不蒙皮"仍然成立）。
   `go_to()` 命中时调它，于是 `pose_digest_at` 那一句答案里的两个来源（姿态水印、骨世界矩阵）来自同一份。
3. **摘要走缓存**：`digest_frame()` 在条目答得了这一帧时直接从条目算（不蒙皮），否则走驻留那一份；
   两条路共用同一个 `digest_of_the_results()`（喂法与次序只有一处），所以两边的六格逐位相同——
   test_239 里钉住的那个值（`b2e14785…`）在缓存这条路上分毫不差。
4. **陈旧不再冒充命中**：命中要过三关——`the_entry_still_answers()`（条目里的 `edit_identity` 与今天的
   `frame_identity()` 相同，而它含编辑版本、会话序号、起始帧与预览）、`world_results_stale_` 为假、
   条目与这份场景对得上（模型的份数、每份的骨数）。判身份那一关由 test_297 的编辑那一臂判，
   反证是 `$MMDM_TIMELINE_CACHE_CORRUPT=stale-entry`。
5. **"世界在别处"说得出**：命中不推世界，`world_frame` 就是世界真正站着的那一帧；每请求多
   `world_stands_on_the_frame`（世界站在这一帧上），状态里多 `world_results_stale`。
   `ensure_evaluation_at()` 命中时不再 seek 世界（命中要的字节已经在手里）；`move_cursor` 与 `set_frame`
   那两句"世界在哪"改成三档（世界算的就是这一帧 / 缓存答得了这一帧、世界不动 / 还没算过）。
6. **反证**：`$MMDM_TIMELINE_CACHE_CORRUPT=stale-pose`（命中只填格、不落姿态 = 改前那一版命中什么都不做）。
7. **`--no-frame-cache`**：`cache=off`、不写入、也不多蒙一次皮；逐位与开着缓存相同（test_297 第三条）。

### 命中之后那几格长什么样

`content-rich`（620 帧）`--scrub 500,600,500 --digest 500`，`-j 5` 本机：

```
frame 500  cache=miss world=-1->500  stands=True  replayed=0  evaluations=501
frame 600  cache=miss world=500->600 stands=True  replayed=0
frame 500  cache=hit  world=600->600 stands=False replayed=0  (cached_frame=500)
   bone/world/local/vertex/normal/pose 六格与 digest 与"直接跑到 500"逐位相同 (78121c470bba…)
```

关掉缓存那一条同路：三次都是 `cache=off`，最后一次 `world=500`、`stands=True`、`replayed=10`，
六格与上面那一次一字不差（`evaluations` 611 对 601）。

窗口那一侧（无窗口宿主的控制口，`single-joint-pendulum`）：`set_frame(5) -> appearance` 世界 5、
`set_frame(20) -> appearance` 世界 20、`set_frame(5) -> appearance` 世界**仍然 20**、
`evaluation_replay` 调用数 +0、交出来的批次与第一次那一份 5 一字不差；`set_frame(21) -> appearance`
世界跑到 21、重放 +3。

### 反证原始红（产品级，真跑出来的）

把 test_297 的两条控制臂临时换成注入的那一条（判据本身一字未改），跑出来的是：

```
[FAIL] test_297...TheCachedFrameIsTheFrameTest.test_the_hit_hands_over_the_frame_itself_bit_for_bit:
  the frame the cache handed back is not the frame of a continuous run: the cell(s)
  ['bone_sha256', 'world_sha256', 'local_sha256', 'vertex_sha256', 'normal_sha256', 'pose_sha256', 'digest'] differ
[FAIL] test_297...TheEditUnderTheCacheTest.test_the_frame_read_after_the_edit_is_the_edited_frame:
  'hit' == 'hit' : the frame read after a key was written on it was answered from the cache: the entry was made
  from the edit data BEFORE that write - {"frame": 5, "cache": "hit", "cached_frame": 5,
  "cached_identity": "frame:5/start:0/preview:start-frame/open:1/edit…", "world_stands_on_the_frame": false,
  "world_replayed": 0, …}
```

第一段就是票面点名的那一条（命中直接返回旧姿态）：七格全动，判据点名它们。第二段是"编辑数据在条目身下动过"
那一条：同一帧被编辑之后仍然由缓存作答，那个命中的 `cached_identity` 自己写着它是编辑之前那一份。
改回控制臂之后同一份判据是绿的（test_297 的 11 条全绿，见下面的收尾读数）。

`off-by-one` 那一条（沿用的产品注入）：`--play 0-8` 下第 1 帧拿到第 0 帧的数据，
`cache_mismatch` 为真、`cached_identity` 是第 0 帧的身份、rc=1；不注入时同一趟 `cache_hits=0`、rc=0。

### 改形的清单（见上面那一节）

test_15（两条：命中那条判据 + `off-by-one` 的坏法）、test_107（`named_run_problems` + 新增同帧两条路那条）、
test_103（证据行）。新模块 `test_297`（命令行：逐位、世界那一格、关掉缓存、编辑、两条反证）、
`test_298`（无窗口宿主：世界在别处与"缓存答不了才跑"）。

### 判不了什么（票面之外补的）

- **容量无上限**：一条也不挤出去，一份 `content-rich` 的一帧是 25k 顶点 × 两份 `Vec3` ≈ 0.6 MB；
  `--play 0-900` 会把 900 帧全留下。这一票只判"存的是那一帧的结果"，不判内存。
- **世界重放没被省掉**：命中不推世界，但世界也没有因此被省掉——下一次要一帧缓存答不了的，世界从快照回来
  重放尾段（那是 09 的一半）。`world_results_stale` 那一关今天在导出预览里没有可走到的现场（让世界结果
  变旧的两条正常路径要么把缓存一起丢掉、要么只属于实时预览，而换当前模型只在模型记下的末尾帧已经过期时才
  把它置真），所以它实现了、有出口、但**没有判据能判红它**——能判的那天是它第一次被一条正常路径置真的那天。
- **命中之后装配仍然会蒙一次皮**：驻留姿态就是那一帧的姿态，装配按姿态号决定要不要重蒙，所以那一次蒙
  算的是同一份字节（不是省掉的那一次）。条目里存的蒙皮结果是"摘要直接从条目算"与"票 10 换成骨矩阵流"
  这两件事的地基。
- **写一条条目要蒙一次皮**（存的是那一帧的画面）：导出预览下每一次"算出来的"请求多一次 `skin()`，
  `model_usage.skins` 因此比改前多一倍（一存一蒙）。墙钟不进判据，这一格记在这里。

### 给票 10 的契约

一帧的结果现在是：逐模型的 `ModelEvaluation`（`bones` 是每根骨的 `BonePose`——32 个 float 的局部矩阵与
世界矩阵、位移与旋转；`morph_weights`；`skinned_positions` / `skinned_normals`）+ 逐模型的 `PoseChannel`。
10 之后"蒙皮结果这一半"换成骨矩阵流：`evaluation[i].skinned_*` 不再进条目，消费方从 `bones` 的矩阵流自己蒙
（`digest_frame()` 那两格 `vertex_sha256` / `normal_sha256` 与 test_297 的逐位比对是它换完之后仍要成立的那两格）。

### 收尾的验收（本机 14 逻辑核，`-j 5`）

```
mise run build                             → 0
mise run test --tier fast --pattern 'test_29*|test_15*|test_107*|test_119*|test_201*|test_103*|test_159*' \n  --no-build -j 5                          → passed 160, failed 0, errored 0, skipped 7
mise run test --tier fast --no-build -j 5   → passed 2207, failed 0, errored 0, skipped 0
```

（`test_159` 是 self-test 层的那条，只因 `--pattern 'test_15*'` 点名才被带上：它红在 master 上 ticket 01
留在 `timeline_dump_operator.cpp` 里的一行未格式化代码，而这一票正好动了那个文件，提交之后它也就绿了。）
