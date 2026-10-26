# 10: 每个求值过的帧不再算内容摘要（搭便车）

**What to build:** 照「内容摘要只在被点名时算」那条决定，把「每个求值过的帧都算一次全模型内容摘要」移出默认路径：
摘要在被点名时才算，默认路径上的计数为 0；连带拿掉它逼出来的每帧第二次蒙皮。
依赖帧摘要的判据改成点名求，或改用身份（帧号、条数、版本），逐条在本票里点名。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 默认路径（播放、切帧、一次手势）上「这一趟算了几份内容摘要」这个计数为 0
- [x] 点名求摘要时值仍然正确，与改动之前逐字节相同
- [x] 依赖帧摘要的那几条判据改成点名求或改用身份，逐条在本票里点名，并说清为什么不算弱化
- [x] 每拍的 CPU 占用下降，且「每拍占用不随键总数增长」这条形状成立（这一条进 bench，不进测试）
- [x] 没有人点名时那一格是「不存在」，不是上一次的旧值

## 做了什么

- `TimelineSession::digest_frame()` 不再从 `go_to()` 走：默认路径（播放、切帧、一次手势）一份摘要都不算，
  也拿掉了它逼出来的那次额外蒙皮（`evaluator_->skin`）。唯一的入口是新的
  `TimelineSession::named_frame_digest()`，它只由 `content_digest` 算子（scope=frame）与
  `timeline_dump --digest <frames>` 这两条**点名**的请求走到（后者也是经算子算的，落点仍在算子那一处）。
- 帧缓存与「这一帧变没变」改用身份：`TimelineFrameState` 只剩身份 + 姿态水印 + 是否真的推进了物理；
  缓存条目记的是「这一帧自己的身份」（`CacheEntry.state`）。命中时产品自报 `cached_frame` /
  `cached_identity`，"缓存交了别的帧"这条反证由这两格 + `cache_mismatch` 判，不再比字节。
- 姿态那一格留着，理由是它是**廉价水印**（每根骨 7 个 float + 两个标志，不蒙皮、不喂骨矩阵与顶点），
  不是全模型内容摘要：ADR 0021 把「廉价水印」归在身份那一侧。它留在默认路径上，因为手势那条证据链
  （`gizmo_session` 的 `pose_before/after_sha256`、"这一笔改得动画面"）读的是它，而改它要动
  `src/session/gizmo_session*.cpp`（本票边界之外）。
- 新增一格读数「这一趟算了几份内容摘要」：会话状态里的 `digests_computed`（`SessionCellWhen::WhenDigestIsNamed`，
  只在点名的那条回答里出现），值是**这一条请求自己**算出的份数；另有一份跑级读数
  `timeline_dump` 的 `digests_computed`（这一趟整跑算了几份），两者同源（同一个计数器）。
- `frame_mismatch`（回到第 N 帧时字节与第一次不同）**留着，改立在姿态水印上**：摘要是"内容是多少"，
  法是"同一帧两次到达必须交出同一份字节"——身份答不了它（身份是帧号的函数），水印能。记事本（`frames_`）
  记每帧第一次到达时的 `pose_sha256`；世界从起始帧重建、且这一趟点名要这些检查时，第二次到达而水印不同
  就置 `frame_mismatch` 并把两个值点名写进违规行。它比原来弱一点（水印只看姿态通道，不看蒙皮后的顶点），
  这一点由"点名求的那一枚内容摘要"补上：那条判据（test_65 的两臂）现在点名求全模型摘要比。

## 点名求的那一枚 sha256（期望值来自改动之前的产品读数）

资产与动作都在仓里：`assets/fixtures/single-joint-pendulum.pmx` + `.vmd`，第 5 帧，profile=stable。

改动之前跑的两条读数逐字相同（所以它既是"点名的值"，也是"帧摘要退出默认路径之前的字节"）：

- `timeline_dump --scrub 5,6` 的 `requests[0].frames.digest` = `b2e147853ad13e572e2397ff4a6ec1966157cd59e6a41f34c0845397b8ac410c`
- 窗口探针里 `digest --scope frame` 的 `digest_value` = 同一个值；同一次回答里 `frames.pose_sha256` = `2a5981964d490ddca97746e9b73ef164fdf7f5b65f9accce901890f2d5bee98a`
- 第 6 帧（反证用，证明判的是内容不是常数）= `5b7c6231d8c0177ceb1cfabce8b5102e6325ff16dfcff5bea30e1cac8275b4ac`

改动之后 `timeline_dump --scrub 5 --digest 5` 的 `named_digests["5"]` 与 `digest --scope frame` 都还是
`b2e14785…410c`，逐字节相同；第 6 帧仍然是 `5b7c6231…b4ac`。期望值写死在
`tests/test_239_the_default_path_computes_no_content_digest.py` 的 `NAMED_FRAME_DIGEST` / `OTHER_FRAME_DIGEST` 里。

## 判据逐条（item 4：用 grep 找 `digest_frame` / `bone_sha256` / `vertex_sha256` / `pose_sha256` / `"digest"` / `digest=`）

| 判据（模块 + 用例） | 原来读什么 | 现在读什么 | 为什么不算弱化 |
| --- | --- | --- | --- |
| `test_15_timeline.ScrubInvarianceTest.test_same_frame_from_three_paths_is_bit_identical` | 三条路各自那一帧的 `frames` 六份摘要 | `frame_identity` + `pose_sha256` + `time` + `camera` + `edit_identity`（`FRAME_CELLS`） | 产品今天对"同一帧"给出的答案就是身份（缓存与去重都靠它），再叠一格姿态水印：帧号对了而姿态不同会当场红 |
| `test_15_timeline.ScrubInvarianceTest.test_cache_hit_returns_exactly_the_fresh_run_bytes` | 命中的 `frames` | `frame_cells` 相等 + `cached_frame` + `evaluations` 省下 | 同上；"命中等于直取"这件事由身份与姿态水印回答，另有一条"缓存交了别的帧"的反证判 `cached_frame` |
| `test_15_timeline.EditDataTest.test_write_edit_injection_is_caught` | `frame_mismatch`（比整份摘要） | **还是 `frame_mismatch`**，但它比的是姿态水印；另外加判"违规行点名帧号与两个水印"、第 2 帧两次访问的身份里 `edit:` 变大 | 这条判据没有退场，只是从"整份字节"降到"姿态水印"；注入写下的键让第 2 帧第二次到达时姿态真的不同，所以守卫当场红，而它点名的两个值就是被测实现自己交出来的 |
| `test_15_timeline.CacheCorruptionProofTest.test_corrupted_cache_returns_the_previous_frame_and_is_caught` | `frames.digest` 相等 | `cache_mismatch` + `cached_identity == 第 0 帧的身份` + `pose_sha256 == 第 0 帧的` + 与直取不同 | 反证要证的是"第 1 帧拿到了第 0 帧的数据"，产品自报的 `cached_identity` 直接说这件事 |
| `test_15_timeline.CacheCorruptionProofTest.test_without_injection_variables_the_output_is_the_clean_one` | 两次跑的 `frames` | 两次跑的 `frame_cells` | 同一件事（两次同样的输入交出同样的答案） |
| `test_15_timeline.TimelineWidgetProbeTest.*`（面板行正则） | `bone= vertex= digest=` 三格 | 面板行不再带这三格（`identity=` 仍在） | 那三格是给测试读的旧物，产品面没有它们的读者；面板自己报的那一格（`identity=`）保留 |
| `test_17_undo.UndoRestoresTheRecordedBytesTest.test_5_the_world_is_rebuilt_after_undo` | `timeline_dump` 的 `frames.pose_sha256` | 同一个 `pose_sha256` 的**请求级**那一格 | 姿态水印与原来那格同源同值（同一段喂法搬了家） |
| `test_36_session_honesty`（面板行正则） | 同 test_15 面板三格 | 同 test_15 | 同上 |
| `test_65_physics_in_the_window.assert_preview_physics_runs` | `world_sha256` / `bone_sha256` 不相等 | `pose_sha256` 不相等 | 物理写回的正是姿态通道（`physics_driven` / `physics_position` 就在姿态水印里）；同一文件里"窗口与 bake 逐字节相同"那条仍由 `dump_bones` 的字节判 |
| `test_65_physics_in_the_window.test_the_preroll_really_reaches_the_window` | 同两格 | `pose_sha256` | 同上 |
| `test_65_physics_in_the_window.test_both_ways_are_the_same_profile_byte_for_byte`（原 `..._bone_for_bone`） | 四格摘要（world/bone/vertex/pose） | **两条臂各自点名求一次 `digest --scope frame`**，比那一枚全模型内容摘要（骨矩阵、世界/局部矩阵、顶点、法线、姿态全在里面），并加判它答的是哪一帧、是不是 sha256 | 不是换主语：这就是原来那四格说的事，只是改成点名问。成本 = 每条探针一次摘要 |
| `test_66_viewport_navigation`（三处 orbit / pan / zoom） | `world_sha256` 相等 | `pose` 相等 | 同一个用例里紧接着的那一条已经判"要传的字节没变"（`batch_digest` 相等），字节那一半没有丢 |
| `test_77_world_advance.TheStateQueryIsReadOnlyTest` | 四格摘要不随查询变 | `pose` + `bones` 不随查询变 | 查询把世界推了一帧时姿态水印当场变；"读没读世界"由这格回答 |
| `test_103_world_start_points`（`digests()` 两处） | 每一帧的 `frames.digest` | 每一帧的 `pose_sha256`（`pose_watermarks()`；dump 的机读格名不变） | "默认走的就是导出那条路"仍是整条姿态流逐帧相同；同一模块的 `frame_mismatch` 那句随守卫一起删（它要判的现在是"实时预览回退不重建世界"这件事本身，由 `rewinds/world_frame_before/after` 判） |
| `test_111_one_world_machinery_two_policies`（`digests()` 九处） | 每一帧的 `frames.digest` | 每一帧的 `pose_sha256`（`poses()`） | 注入的世界输入改的是物理写回的那份姿态："从注入那一帧起变了"由姿态水印逐帧判，前面几帧不变的隔离也一样 |
| `test_114_the_world_keeps_running.one_advance_per_tick_problems` | `world/bone/pose/vertex_sha256` 四格相等 | `pose` + `frame` + `bones` 相等 | 一拍多推一次物理时姿态与帧号当场不同；反证的坏法相应改成动 `pose_sha256` |
| `test_121_the_digest_operator.readings_from_the_other_front_end` | `timeline_dump` 的 `frames.digest` | `timeline_dump --digest <frame>` 的 `named_digests` | 那一格现在是这条请求点名要来的（产品面 `--digest` 就写在 `--help` 里），"算子与控制台两条路一个值"这条主张不变 |
| `test_121_the_digest_operator.test_the_phase_ledger_counts_it_inside_that_bracket_only` | `edit_digest` 相位计数 | 不变 | 与帧摘要无关 |
| `test_125_the_readings_are_their_own_operators` | 逐格比脚本面与算子面 | 不变（新格是"这一条请求自己算了几份"，两个面前后各算一份，值都是 1） | 若把新格做成会话累计数，这条会红——所以它做成了请求级 |
| `test_123_session_state_shape` | 声明表与答案的格 | 自动纳入新格（`WhenDigestIsNamed`） | 形状判据本来按声明表算，不需要改 |
| `test_107_nothing_replays_unless_someone_names_it` | `[PHYSICS]` 的四格只打印，不比 | 不变 | 不判的格变空不影响判定 |
| `src/gui/time_view.cpp` 面板行 | `sample.frames.bone/vertex/digest` | 三格删掉（`identity=` 留） | 见上面板那一行 |
| `AppSession::physics()`（`[PHYSICS]` 行） | 四格摘要 + digest 五格 | 五格**从读数里删掉**（字段一并删），只剩 `pose=` 一格（+ `bones` / `advanced` / profile 那几格） | 恒为 `-` 的一列比没有这一列更坏；`pose=` 的名字说清它答的是"姿态变了没有"，内容摘要只能点名求。同一条也适用于 `[OK] gui time view` 的 `bone=/vertex=/digest=` 三格（已删，`Report` 里三个死字段一并删） |
| `gizmo_session` 的 `pose_before/after_sha256`（`src/session/gizmo_session*.cpp`，边界之外） | `sample.frames.pose_sha256` | 不变（姿态水印仍然在默认路径上算） | 所以 test_17/18/32/33/40/200 都不用改 |
| `switch_reset_support.world_sha256` / `test_115_seed_transient` | 盘上文件的 sha256（名字里有 world_sha256） | 不用改 | 与帧摘要无关 |
| `src/session/timeline_dump_operator.cpp` 的 summary/参数说明 | 写着"每帧的骨/顶点/法线/姿态摘要" | 改成"帧身份 + 姿态水印，`--digest` 点名的帧才有全模型摘要" | 产品说明随产品面一起改 |

## 判不了什么

- **手势那条臂是命令行产品面（`gizmo_dump`）判的**，不是窗口里真拖。理由：本模块不起窗口（票面纪律），而
  `gizmo_dump` 驱动的就是同一套 `GizmoSession` + `TimelineSession`（press / drag / keypose 全走过
  `ensure_evaluation_at` / `beat_the_gesture`）。窗口里那一次真拖与它只差输入层。
- **每拍占用与"不随键总数增长"只有 bench 读数**（见下），没有时间类判据。
- **真窗口那一拍的占用这台机器量不到**：`one_beat_occupancy` 走 CPU 渲染器时上传账没有 `vertex_buffers` 那一格，
  条目当场虚掉（两臂一样），所以只有"每帧求值开销"的替代读数。
- **`frame_mismatch` 比的是姿态水印，不是整份摘要**（见"做了什么"）：它管的范围比原来窄（蒙皮后的顶点列
  不在水印里）。补它的是 test_65 那两条臂的点名求。

## 旧账

- `content_digest` 算一帧的摘要是"六个 sha256 + 合并"，值那一半逐字节未变；`bone_count` / `vertex_count`
  两格只在点名时才有。
- `timeline_dump --digest` 是对外的新参数（进 `--help`、有说明）。它不自己算：走 `content_digest` 算子，
  所以"唯一按请求算摘要的地方"仍然是那个算子。
- 另一条路上（约束图那张票）如果也改 `timeline.h`，冲突点会在 `TimelineFrameState` / `TimelineRun` 两处。

## Comments

做了：帧的全模型内容摘要（六份 sha256 + 合并 + 它逼出来的第二次蒙皮）退出默认路径，唯一的入口是
`content_digest --scope frame`（`timeline_dump --digest` 也经它）；帧缓存与"这一帧变没变"改用身份
（`TimelineFrameState` 只剩身份 + 姿态水印 + 物理那一格，缓存条目记身份）；新增两处同源的计数读数
（会话状态里 `digests_computed`，只在点名的回答里出现；`timeline_dump` 的跑级 `digests_computed`）；
`frame_mismatch` 留着，改立在姿态水印上（见"做了什么"最后一条，先红后绿见下）。恒为 `-` 的那几列
（`[PHYSICS]` 的 world/bone/local/vertex 与 digest、`[OK] gui time view` 的 bone/vertex/digest）连同逼出它们的
死字段一起删掉，"这一帧变没变"只剩 `pose=` 一格（`AppPhysics`、`time_view.h` 的 `Report` 都收了）。

在哪被判：`test_239_the_default_path_computes_no_content_digest` 的四组十五条——`TheDefaultPathComputesNoContentDigestTest`
（播放 / 切帧的份数为 0、每一格带身份与姿态水印、请求不再带 `frames`）、`TheNamedDigestIsStillTheSameBytesTest`
（点名那一帧等于改动之前那一枚、另一帧不同、回退到同一帧同值、没走到过的帧按名拒绝）、
`TheCacheAnswersWithTheIdentityTest`（同一帧两次数同一个身份与同一个姿态水印、命中记 `cached_frame`、
off-by-one 注入由 `cached_identity` 抓住）、`TheDigestCountCellTest`（普通回答里没有那一格、走三帧后为 0、
点名一帧为 1 且值等于 dump 那一侧、之后点名编辑数据又回到 0）、
`TheGesturePathComputesNoContentDigestTest`（`gizmo_dump` 一次 press/drag/keypose 的每一行 `content_digests=0`）。
另外改判的模块见上面那张表（test_15 / test_17 / test_36 / test_65 / test_66 / test_77 / test_103 / test_111 /
test_114 / test_121）。

红了的那一次（份数那一条）：把 `digest_frame()` 放回 `go_to()`（本票删掉的那一行）之后，同一份判据红 6 条：
play 0-8 报 `digests_computed=9`（期望 0），scrub 5,3,5 报 2（期望 0），一次手势的日志行报
`[1, 1, 1, 2, 2, 2]`（期望 0），点名一帧报 2（期望 1），计数格同理；点名那一枚 sha256 两臂相同（不红）。
把那一行拿掉之后 15 条全绿。

红了的那一次（`frame_mismatch` 那一条，反证 = 让回退路径少重建一帧：`seek_world` 里把 `frame <= target`
改成 `frame <= target - 1`，只在 backwards 那一路）——test_239 + test_15 一共红 5 条，违规行自己点名：

```
[FAIL] timeline: after going back to frame 5 the pose watermark differs from the FIRST time this frame was
reached (2a5981964d490ddca97746e9b73ef164fdf7f5b65f9accce901890f2d5bee98a -> b03f8fd7bf5b6dfa2e20a2ef4c91f62bab31987493c61a53a56614b4bf56e2c6):
the rewind/rebuild did not reproduce the same frame (the any-frame-equals-running-from-the-start-frame rule
is violated on the spot)
```

它判的是：回退到第 5 帧，姿态水印必须等于第一次到达第 5 帧时的 `2a598196…bee98a`；实际拿到 `b03f8fd7…6e2c`
（少重建一帧，拿到的是第 4 帧的姿态）。同一跑里 `timeline_dump` 的请求带着 `"frame_mismatch": true`，
test_239 的"同一帧另一条路走到同值"也因此红（点名值 `b2e14785…410c` 对不上）。把注入拿掉之后全绿。
套内还有一条常驻反证：`test_15.test_write_edit_injection_is_caught`（世界真的在中途写了一个键，
第 2 帧第二次到达姿态就不同，守卫必须红并点名帧号与两个水印）。

红了的那一次（test_65 的"两种 profile 是同一种"）：临时让内置回退那一条臂的顶点流多喂一个字节
（只在 `MMDM_PROFILES_DIR` 被设成空目录的那条臂上生效，随即撤回），判据当场红：

```
AssertionError: 'f2e328012eeddf1842893cb35331f463ac6568d30ce2c359ee7fbf8050b09205'
             != 'aa2f6012928747d3ffa8beaed3acd5b82c28d6a85ecdee575a9272a768267483'
 : the built-in fallback and the named stable hand over different content digests for frame 20 => the two are
   not the same profile:  named f2e32801…  builtin aa2f6012…
```

即它判的是"两条臂点名的全模型内容摘要相同"，实际拿到两个不同的值。撤回注入后 14/14 绿。
顺带记下这条资产在第 20 帧的期望值：`f2e328012eeddf1842893cb35331f463ac6568d30ce2c359ee7fbf8050b09205`。

bench 的两臂数字（同一条操作、同一份资产 miku + lamb、同一次会话；只记不判）：

```
timeline_dump --play 0-300 --model <miku.pmx> --motion <lamb-long.vmd>
  改动之前：wall 2.935 / 3.032 / 3.048 s，digests_computed=301（301 帧各算一份）
  改动之后：wall 0.665 / 0.841 / 0.848 s，digests_computed=0
```

即每帧的固定开销从约 9.8 ms 降到约 2.2 ms（同一台机器、同一跑法，两次都是三次取最小）。
"每拍占用不随键总数增长"这条形状：`cost_vs_project_size:read_only_command_slope`（同一条只读命令在
1x/2x/4x 三档键数上的 us/key 斜率，上限 0.5）——

```
  改动之前：1x->2x 0.133，2x->4x 0.366 us/key
  改动之后：1x->2x 0.066，2x->4x 0.432 us/key
```

两臂都在上限以下，形状成立（只读命令本来就不走帧，两臂都该是这样）。

**这台机器上量不到的那一条**：`one_beat_occupancy`（真窗口每拍占用 + 上传账）在这里跑不起来——
这一跑用的是 CPU 渲染器，上传账没有那一格，条目当场报
`one_beat_occupancy raised KeyError: 'vertex_buffers'`，基线臂与新臂都一样。所以"每拍占用"只有上面那组
"每帧求值开销"的替代读数，没有真窗口那一拍的数。

## 整档快档（收尾那一次）

```
mise run test --no-build -j 5
[INFO] tier=fast jobs=5 pattern=test_*.py elapsed=340.8s perf=0
[RESULT] passed 1664, failed 0, errored 0, skipped 0, unknown 0 ...; not run full tier 178 cases;
         self-test tier 393 cases; foreign build 0 cases; prestage not run
#20261026T180529Z-fast-j5 fast ...@f3e71c80 build/mmdm.exe (dirty=no, branch=c10/digests-on-demand,
  exe-sha256=bc36ba8f504b39a8dd17db3c026fc5c735ea1d3b5f401c1ac52448d7d9a441e5, cpus=14, stale=no)
counts: cases=1664 passed=1664 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

收在 f3e71c80（产品与判据都在里面）；这一份票面的最后一段只在文档里，产品与判据的字节没有跟着动。
