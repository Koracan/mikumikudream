# 25: 那一格姿态水印没有来源了

**What to build:** 修掉这条回归：窗口的 `[PHYSICS] … pose=` 那一格现在是 `-`（`AppState::pose_sha256` 为空），于是 `test_65` 的 `test_the_preroll_really_reaches_the_window` 与 `test_66` 的 `test_orbit_turns_the_camera_and_keeps_the_object_still` 红。

**Blocked by:** None (can start immediately)

**Status:** closed

- [x] 先确认二分结论：`a9dbb695`（"an edit does not move the cursor, and no door re-evaluates the frame it stands on"）删掉了 `AppSession::reevaluate_at_the_live_frame()`；它原来经 `go_to(...)` 让那一帧被求值并 `note_the_frame_as_reached(...)` 记进 `derived_.records`
- [x] 今天 `TimelineSession::frame_state()` 只查缓存与 `derived_.records`，**不推导**；缓存空、记录空 → `present=false` → 水印空
- [x] 修法只准一条方向：**不要**把"写完之后重新求值"加回来（那是这一轮拆掉的形状）；让**读者**拿到来源。候选①`frame_state()` 查不到时按三份值推导一次并记下（懒算，对外不可见）——**实测否决，见下"修法"一节**；候选②读状态那一处改问 `pose_watermark()`——同样不足（读者拿到的答案被记忆化挡在门外）。按实测，真正的成因是第三处：读状态那条答案的**键里少了一格事实**
- [x] 两条判据（`test_65` 那条、`test_66` 那条）改回绿，并贴原文；`test_66` 与 `test_65` 是同一个成因，不单列（见"修法"）
- [x] 跑一次**整档** `--tier full`（1628 例）绿；三样绿；`--api-json` 两跑逐字节不变
- [x] 不许为了让判据绿去改判据（一条都没动）；不许加"临时求值"的开关或 accessor（一个都没加）

## 修法

改的是 `AppStateStamp`：它是 `AppSession::state()` 那条记忆化答案的键，也就是"这份答案取决于什么"的唯一声明。答案里有 `pose_sha256` 与 `physics_advanced` 两格，它们的主人是帧求值；而戳里没有求值的号。所以"编辑完、还没人再求值过"这一段时间里，同一个键给出过**两份不同的答案**：先算出来的那一份（水印 `-`）一直答下去，哪怕之后 `go_to` 已经把这一帧算出来并记进了 `derived_.records`。

补的两格都是既有的号，没有新增计数器：`evaluator().pose_serial()` 与 `world_steps()`——正是 `AppPictureVersion`（画面那一版的键）已经在用的那一对。

实测（每一站都 `mise run build` 重建，`--tier full --no-build -j 4 --pattern 'test_65_physics_in_the_window|test_66_viewport_navigation'`）：

| 改动 | 那两条 | counts |
|---|---|---|
| 无（`034ae5f8`） | 红 | `cases=45 passed=43 failed=2 errored=0 skipped=0 unknown=0 => not green` |
| 只做候选①（`frame_state()` 懒推导） | **红，一字不变** | `cases=45 passed=43 failed=2`（同一条 `'-' == '-'`） |
| 只补戳 | 绿 | `cases=45 passed=45 failed=0` |
| 候选① + 补戳 | 绿 | `cases=45 passed=45 failed=0` |

候选①为什么不足、为什么不留：

- 它要的门是"驻留的那一份求值就是这一帧、这份编辑、这个视图键"（`seek_world` 那条 hit 分支的条件）。`test_65` 那一路读状态时编辑身份已经因为 `add_model` / `open_motion` 变了、还没有人再求值过，门不开，所以它一次都不推导。
- 补上戳之后它不可观测：唯一走得到的是 `swap_the_project()` 把新会话刚写下的记名抹掉之后、而下一次 `go_to` 又走 hit 分支早退的那一刻；那条路的读者只有"开工程之后、脚本第一句之前"那一次 `say_one_call`，而脚本第一句自己会 `go_to` 重算并写记名，于是它的答复永远没人读到。
- 开空工程时 `poses_` 是空的（0 份模型），它会答 `sha256("")=e3b0c442`——给一个没有姿态的会话发一枚水印，比 `-` 更糟。

留一段只有假设路径才走得到的代码，和为假设写判据是同一种错；"一处事实一处来源"也不该为它加第二个计算时刻。所以它没有进仓库。

## 先红（原文）

`build/test-results/20261110T172256Z-pattern-j4.txt`：

```
[FAIL] test_65_physics_in_the_window.PrerollFaithfulnessTest.test_the_preroll_really_reaches_the_window: AssertionError: '-' == '-' : the window start frame carries the same pose watermark with preroll on and off => preroll never reached the window path
[FAIL] test_66_viewport_navigation.GestureTest.test_orbit_turns_the_camera_and_keeps_the_object_still: ... AssertionError: 'be08e01e4994ee966da371e019c96366429b1cac7e60d87ea8c1b082e352a7ba' != '-'
counts: cases=45 passed=43 failed=2 errored=0 skipped=0 unknown=0 => not green
```

`test_66` 那一条期望姿态水印没变（`be08e01e…`），实际开场那一步读到 `-`：同一把键、同一个事实，开场那次读算出的是"没有水印"，转过一次视角（视图键动了、记忆化失效、重算）之后才读到 `be08e01e…`。两条判据同一个成因。

## 转绿（原文，`build/test-results/20261110T181440Z-pattern-j4.txt`）

```
[CASE] module=test_65_physics_in_the_window case=test_65_physics_in_the_window.PrerollFaithfulnessTest.test_the_preroll_really_reaches_the_window status=pass elapsed=0.001s
[CASE] module=test_66_viewport_navigation case=test_66_viewport_navigation.GestureTest.test_orbit_turns_the_camera_and_keeps_the_object_still status=pass elapsed=0.011s
counts: cases=45 passed=45 failed=0 errored=0 skipped=0 unknown=0 => green
```

同一趟里那两条判据印出来的读数（preroll 开与关，同一帧 0，水印不同）：

```
[T65] preroll (the default profile stable): over 4 bones at the start frame the window dump is there; the window [PHYSICS] pose watermark with the default preroll f95343d1720c99dbc07471f446340a2b1dd91ad1c5bc842e8aef66470b6bab2e vs with it off (preroll-0-0.json) 91930c9af0060694828f86030e3cad03f4cc8056aa953c53653ee461121748f4
```

## 整档（原文，`build/test-results/20261110T181354Z-full-j6.txt`）

```
[INFO] tier=full jobs=6 pattern=test_*.py elapsed=475.5s perf=2
[RESULT] passed 1628, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run self-test tier 398 cases (run them with: mise run test --tier self-test); foreign build 0 cases
#20261110T181354Z-full-j6 full …@034ae5f8 …\build\mmdm.exe (dirty=yes, branch=mig/v25, exe-sha256=500c71d86c03d98879ced4d0ff8b4b2c4a9b38498c3f8e8e99aa0c37a3cac0a3, cpus=14, stale=no)
counts: cases=1628 passed=1628 failed=0 errored=0 skipped=0 unknown=0 => green
```

件数：1628 → 1628，净增减 0。一条判据都没有新增、没有改动、没有删除。

## 三样绿（原文）

```
$ mise run build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v25\build\mmdm.exe

$ mise run test --tier fast --no-build -j 6
[INFO] tier=fast jobs=6 pattern=test_*.py elapsed=242.0s perf=1
counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier self-test --no-build -j 6
[INFO] tier=self-test jobs=6 pattern=test_*.py elapsed=142.2s perf=0
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
```

整档那趟之前先 `mise run portable-build` 建了 `build/portable-build\mmdm.exe`（全量档消费它）；`build/` 里没有不属于本图目标的 exe（那一趟 `foreign build 0 cases`）。

## 收尾 rebase 之后重跑（主干 `2423af0f`，工作树 `dirty=no`）

rebase 进来的是票 24 那一整段（22 个文件，程序侧 545 行删、66 行加），所以三样与整档在 rebase 之后各重跑了一遍。四趟的 `head` 都是 `b8f0d6ca`、`exe_sha256` 都是 `aa631aaa…`，`head` 之外只差 `portable-build` 那份便携 exe 也是同一次重建的。

```
$ mise run build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v25\build\mmdm.exe

$ mise run test --tier full --no-build -j 4 --pattern 'test_65_physics_in_the_window|test_66_viewport_navigation'
[CASE] module=test_65_physics_in_the_window case=test_65_physics_in_the_window.PrerollFaithfulnessTest.test_the_preroll_really_reaches_the_window status=pass elapsed=0.002s
[CASE] module=test_66_viewport_navigation case=test_66_viewport_navigation.GestureTest.test_orbit_turns_the_camera_and_keeps_the_object_still status=pass elapsed=0.015s
counts: cases=45 passed=45 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier fast --no-build -j 6
[INFO] tier=fast jobs=6 pattern=test_*.py elapsed=280.2s perf=1
counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier self-test --no-build -j 6
[INFO] tier=self-test jobs=6 pattern=test_*.py elapsed=146.8s perf=0
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run portable-build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v25\build\portable-build\mmdm.exe

$ mise run test --tier full --no-build -j 6
[INFO] tier=full jobs=6 pattern=test_*.py elapsed=440.9s perf=2
counts: cases=1628 passed=1628 failed=0 errored=0 skipped=0 unknown=0 => green
```

（整档那趟的读数文件：`build/test-results/20261110T183959Z-full-j6.txt`；快档 `20261110T182641Z-fast-j6.txt`；自检 `20261110T182924Z-self-test-j6.txt`；两条判据 `20261110T182143Z-pattern-j4.txt`。这些文件的 `head` 都是 `b8f0d6ca`、`dirty = no`。）

rebase 之后 `--api-json` 两跑也重做了一次，与 rebase 之前逐字节相同（`a9aa73ed…`，67763 字节）：主干那一段不碰算子面。

## --api-json 两跑

```
$ build/mmdm.exe --api-json > api1.json   # rc=0
$ build/mmdm.exe --api-json > api2.json   # rc=0
$ cmp api1.json api2.json && echo identical
identical
a9aa73ede40bf69ff866217a65805c0f60bf628ab30a5b4c92527df29e86952a  api1.json
a9aa73ede40bf69ff866217a65805c0f60bf628ab30a5b4c92527df29e86952a  api2.json
```

67763 字节。这一票不碰任何算子面，两跑逐字节相同是复述，不是新事实。

## 记忆化答案 → 键 → 它读的所有事实

扫的是 `src/session` 下每一处"一份答案记着自己是按哪一份值算出来的"。同一类缺陷（键少一格）会被整档一次抓一个，所以这张表留在这里。

| 答案 | 键（"这份答案取决于什么"的声明） | 它读的事实 | 键是否说全了 |
|---|---|---|---|
| `SessionCache::state`（`AppState`） | `AppStateStamp`：会话代号、保存点、模型数、编辑身份、会话序号、视图身份、撤销深度/游标、渲染设备、工程路径、**姿态序号、世界步数** | 全部 `AppState` 的格；其中 `pose_sha256` / `physics_advanced` 来自"站着的那一帧的求值" | 本票补上最后两格；其余各格的主人都已经在戳里 |
| `SessionCache::row_model` | 编辑身份 | `edit()` + `assets()` | 说全了，前提是"资产是这份编辑数据的函数"（模型值里记着路径，装资产只有一处） |
| `SessionCache::product_evidence`（逐模型） | 编辑身份 | 那份模型的值与它的动作 | 同上 |
| `SessionCache::camera_digest` | 宽高比 + 相机矩阵 | 只由这两个输入算 | 说全了：键就是算式的输入本身 |
| `SessionCache::parsed_graphs` | 那段图文本的身份 | 文本 | 说全了 |
| `SessionCache::camera_track_end` / `live_end` | 镜头轨叶的身份 / 整份编辑数据的身份 | 那份动作的键 | 说全了 |
| `DerivedStore::frames`（帧缓存） | 帧号 + 起始帧 + 视图帧键 + 会话序号 + 编辑身份 + 逐模型键，外加"世界结果陈旧"那一问 | 那一趟求值算出来的姿态与蒙皮 | 说全了（视图帧键那格是这一族里唯一非模型的） |
| `DerivedStore::records`（每帧记名） | 帧号 + 编辑版本 + 会话序号 | 那一帧的姿态水印与"世界走了没有" | 说全了（但只有 `go_to` 的 recomputed 分支写它；hit 分支不写——本票没有动它，因为帧缓存那一格在同一条路上答得出同样的答案） |
| `AppPictureInHand`（手里那一张画面） | 视图画面键 + 姿态序号 + 世界步数 + 编辑身份 + 相机摘要 | 那一批字节 | 说全了；本票补的那两格就是从这里取的先例 |
| `derived_.world`（唯一那份世界） | `WorldKey`（物理输入摘要 + 按物理骨集投影的求值），外加"这一份是从起始帧走出来的吗" | 世界自己的内部账 | 说全了 |
| `physical_bone_sets` | 那几张约束图叶 + 物理叶的身份 | 资产骨架里的物理骨 | 说全了 |
| `derived_graphs_`（逐模型派生的 IK 图） | 资产指针（`slot.asset == asset`） | 资产骨架（PMX IK 链与骨名） | 说全了：图确实只由资产决定。但它存的 `made.model_identity` 一格**没有任何读者**——一处死了的事实，另开票处置，本票不碰 |

## Comments

二分结论（215 个提交、每站清 `build` 重建、只要有 `failed=0` 即判绿）：`a9dbb695` 是第一个坏提交。11/06 的全绿点（`1b22e0c3`）上这两条是绿的，本轮主干上红；`4cf88d58`（票 18 之前）也红，所以与本轮 01–24 的改动无关——它在上一段 slug 的落地里。

记一笔概念上的账：记忆化的键与"答案取决于什么"是同一件事的两处；键少了，答案就从别处来。所以这次修正的名字不是"修缓存"，是"把键补全到与答案的依赖一致"。
