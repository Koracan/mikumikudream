# 11: 那些没打自称、也没人审过的开关

**Status:** claimed

票 06 收尾时量到一件事：产品里还有 **12 个开关**，它们不打 `TEST INJECTION` 字样（所以按字面量扫的那几轮都没碰到），但名字就在交付产物的字节里：
两份产物各 11 处 / 14 处。票 06 的 Report 第五节逐名列了它们。

## 名单

物理（8）：`$MMDM_PHYSICS_NO_WRITEBACK_GATE`、`$MMDM_PHYSICS_CONTINUE_RESETS`、`$MMDM_PHYSICS_SNAPSHOT_NUDGE`、`$MMDM_PHYSICS_NO_INERTIA_UPDATE`、
`$MMDM_PHYSICS_SNAPSHOT_INTERVAL`、`$MMDM_PHYSICS_SNAPSHOT_CAPACITY`、`$MMDM_PHYSICS_SNAPSHOT_SKIP`、`$MMDM_PHYSICS_SNAPSHOT_LIFECYCLE`（`src/physics/bullet_physics_stepper_{snapshot,contacts,internal}.cpp`）
焙焙（1）：`$MMDM_BAKE_NO_NONFINITE_GATE`（`src/bake/bake_operator.cpp`，函数就叫 `no_nonfinite_gate_red_arm()`）
另三（一张票都没点过）：`$MMDM_SESSION_HOST_CLAIM_HOLD`、`$MMDM_SESSION_HOST_PUBLISH`（`src/cli/session_host.cpp`）、`$MMDM_UI_LANG_CLICKS`（`src/gui/entry_commands.cpp`）

## 要做的

1. 逐条判：它是“为了让判据变红而留的错误逻辑分支”，还是“配置旋钮 / 外部模拟 / 器械自检”（后三类留）。
   判完列表写进 Report：名字 / 在哪个文件 / 删还是留 / 一句理由。
2. 删的那些：连它读的变量、分出去的路、以及**指着它变红的那几条臂**一起删；从外面伪造不出来的，整条连正控一起删并写清原来拦什么。
3. 把 `tests/test_379_the_artifact_claims_no_test_injection.py` 扩成**两份产物都不允许出现任何活着的开关名**（以你判完之后的那个名单为准），红里点名文件、名字与偏移；B、C 两臂对两份各判一次。
   这一步是 spec 里“交付产物里不许出现任何一个注入名”那半句的守门人。
4. 票 01 的 Report 有一处事实错误（“快照那一族从来没打过 `TEST INJECTION`”——这正是它们躲过字面量扫的机制）：在 01 票面末尾追一句更正，写清是主控要求补的。

## 验收

`mise run build` 绿（两份产物）；`test_379*` 绿；整档 `mise run test --tier fast --no-build -j 4` 绿（`unknown` 也不许有）；`mise run lint` 绿。

## 判不了什么

写清哪些开关的臂消失了、原来拦什么、现在谁保证；以及“产物里没有那个名字”与“产品里没有那条分支”之间的距离。

## Report

分支 `hook-nine`，基点 `3d4fd02b`（开工时它就是最新 main 上的本票面；没有 merge）。产品改动、判据改动、票 01 的更正与本 Report 在同一个提交里。

### 一、12 条逐条判：删/留表

| 名字 | 在哪 | 删还是留 | 一句话理由 |
| --- | --- | --- | --- |
| `$MMDM_PHYSICS_NO_WRITEBACK_GATE` | `src/physics/bullet_physics_stepper_internal.h`（用在 `bullet_physics_stepper.cpp` 的 `end_frame()`） | 删 | 它把产品自己的"非有限就不写回"那道闸门短路掉，让 NaN 进姿态通道 —— 把真的写成假的。 |
| `$MMDM_PHYSICS_CONTINUE_RESETS` | `src/physics/bullet_physics_stepper.cpp`（`continue_substeps()`） | 删 | 续走之前先把世界丢掉、从当前帧重建一次：省下的那一份改成每次都付。 |
| `$MMDM_PHYSICS_SNAPSHOT_NUDGE` | `src/physics/bullet_physics_stepper_snapshot.cpp`（`restore_world_snapshot()`） | 删 | 放回快照时把最快刚体的线速度 x 挪 1e-3：放回去的就不是它取走的那一帧。 |
| `$MMDM_PHYSICS_NO_INERTIA_UPDATE` | 同上 | 删 | 变换放回之后不重算世界空间逆惯量张量：世界拿着别人姿态的张量继续跑。 |
| `$MMDM_PHYSICS_SNAPSHOT_SKIP` | `bullet_physics_stepper_contacts.{h,cpp}` + `bullet_physics_stepper_snapshot.cpp` | 删 | 按名单少放回接触状态的一部分（pairs / pair-order / manifold-order / proxies / trees）：快照不再是它取走的世界。 |
| `$MMDM_PHYSICS_SNAPSHOT_LIFECYCLE` | 同上 | 删 | 把整套接触状态连同它的字节账一起关掉（环退回 64、没有字节格）：快照装不下世界，读数退回一个历史形状。 |
| `$MMDM_BAKE_NO_NONFINITE_GATE` | `src/bake/bake_operator.cpp` | 删 | 关掉烘焙的非有限数那道门：非有限值既不计数也不点名，直接写进烘焙行（settling 那三格也不再检查）。 |
| `$MMDM_PHYSICS_SNAPSHOT_INTERVAL` | `src/physics/bullet_physics_stepper_snapshot.cpp` | 留 | 只为取读数存在：它摆的是"多久拍一份"，不改任何一帧的答案（test_303 的间隔 60 那一趟、test_304 的饱和那一趟靠它才读得到）；它不把任何一件真事写成假的。 |
| `$MMDM_PHYSICS_SNAPSHOT_CAPACITY` | 同上 | 留 | 同一族旋钮的另一半（环的容量：成本与覆盖的配置）。今天没有判据读它，但它是这两格读数的配置面、不改答案；按"分不清就留"留着。 |
| `$MMDM_SESSION_HOST_CLAIM_HOLD` | `src/cli/session_host.cpp` | 留 | 外部模拟：在抢端口文件之前先等一段，模拟"另一个宿主正在抢 / 这台机器慢"。产品自己的判定、答案、退出码一个字没动；test_136 靠它让两次 start 真的同时走到"这里有没有别人"那一步。 |
| `$MMDM_SESSION_HOST_PUBLISH=silent` | `src/cli/session_host.cpp` | 留 | 外部模拟：让宿主进程不报自己那一行端口，模拟"子进程没来得及广播就消失了"。父进程那条有界等待是产品自己的路，没被它改；test_133 的 bounded-wait 臂靠它。 |
| `$MMDM_UI_LANG_CLICKS` | `src/gui/entry_commands.cpp`（`language_clicks()`，用在 `window_probe.cpp`） | 留 | 外部模拟：人按下状态栏语言按钮 N 次 —— 走的是真的 `QToolButton::click()`；test_82 判语言切换那一族靠它。 |

结论：**7 删 / 5 留**。留下的 5 条里没有一条改答案：2 条摆快照环的形状，3 条让外部（抢宿主的人、不广播的子进程、按按钮的人）出场。

### 二、产品改了什么（全部是删，没有加任何一条路）

- `src/physics/bullet_physics_stepper_internal.h`：删 `no_writeback_gate_red_arm()`；`core/env.h` 与 `<cstring>` 两行 include 随之不再需要，删。
- `src/physics/bullet_physics_stepper.cpp`：`end_frame()` 的非有限写回闸门去掉短路（只剩"不有限就跳过并点名"这一条路）；删 `continue_resets_red_arm()` 与 `continue_substeps()` 里"先丢掉世界重建"那一段；`core/env.h`、`<cstring>` 两行 include 删。
- `src/physics/bullet_physics_stepper_snapshot.cpp`：删 `no_inertia_recompute_red_arm()` 与 `nudged_snapshot_red_arm()`；放回时不再挪任何一个速度，`updateInertiaTensor()` 无条件重算；删 `snapshot-contact-skip` 那条警告；`snapshot_interval_setting()` / `snapshot_capacity_setting()` / `keep_snapshot()` / `snapshot_readings()` / `set_world_snapshots()` 里 `contact_lifecycle_on()` 的分叉删掉（字节账与墙钟永远记，`measured` 恒真），`kSnapshotCapacityWithoutContacts` 那个 64 删掉。
- `src/physics/bullet_physics_stepper_contacts.{h,cpp}`：删 `contact_lifecycle_on()`、`contact_state_skip_list()`、`snapshot_category_skipped()` 三个函数；`capture_contact_state()` / `restore_contact_state()` 里每一处 lifecycle 早退与 `!snapshot_category_skipped(...)` 删掉（接触状态永远进快照、永远放回）；`restore_contact_state()` 改成 `void` —— 于是 `restore_world_snapshot()` 里那段"接触状态没放回就自己写流形"的兜底循环整条删掉（产品里只剩一条路）；`core/env.h`、`<cstring>`、`<string>` 三行 include 删。
- `src/bake/bake_operator.cpp`：删 `no_nonfinite_gate_red_arm()`；非有限值永远计数、点名并 `continue`；退出时 settling 那三格永远检查；`core/env.h` 那一行 include 删。
- `src/cli/session_host.cpp`、`src/gui/entry_commands.cpp`：没动（留下那三条）。

正的读数一格没动：七条删的都是"关掉 / 写坏"的那一支，默认那一支逐行保留。证据是整档快档全绿（第六节），其中快照族自己的正控（`test_290` 四条、`test_303` 四条、`test_304` 三条、`test_291` / `test_292` / `test_318` / `test_77_rewind_and_the_layer` / `test_103` / `test_111`）与 `--world-snapshots=off` 那一臂的读数都没有变。

### 三、因删而消失的臂（原来拦什么 / 现在谁保证 / 删完没人拦什么）

| 判据 | 消失的臂：原来拦什么 | 现在 |
| --- | --- | --- |
| `test_290` | `test_a_restore_that_skips_the_inertia_recompute_is_caught_and_named`：NO_INERTIA_UPDATE 让放回去的世界拿着旧的逆惯量张量，产品自己的兜底必须发现、丢掉世界、从起始帧重跑一次、点名 `snapshot-mismatch`，而字节仍是直线跑的那一份 | 整条删。从外面伪造不出"放回去的世界坏了一格"（那一步在产品里）。产品的干净那一趟仍由本模块另外三条判（`reason=none`、`rewinds=0`、尾段长度与字节逐位相同）。**"兜底真的会叫"今天没人拦** |
| `test_290` | `test_a_snapshot_whose_fastest_body_was_moved_by_1e_3_is_caught_and_named`：NUDGE 同上（挪 1e-3 也要被抓住） | 同上，整条删，没人拦 |
| `test_303` | `test_leaving_one_part_of_the_contact_state_out_is_caught_and_named`：SKIP 逐个少放回 pairs / manifold-order / pair-order / trees，自证必须发现并点名、且只重跑一次、兜底之后字节仍对 | 整条删。**没人拦** |
| `test_303` | `test_the_switch_off_is_the_world_of_before_this_state_set`：LIFECYCLE=0 时四趟走法都退回"间隔 10 / 环最多 64 份 / 没有字节格"的世界，字节仍逐位相同 | 整条删。那个世界在产品里已经不可达 |
| `test_304` | `test_the_switch_off_reads_like_the_world_of_before_this_state_set`：同上的读数那一半 | 整条删；同上 |
| `test_77_non_finite_readings` | `test_without_the_gate_the_non_finite_lands_in_the_channel`：NO_WRITEBACK_GATE=1 时 NaN 落进姿态通道（JSON 把非有限值洗成 0、`physics_driven=1`） | **换成从外面伪造资产**：同一份夹具的副本里把刚体旋转写成 NaN，产品必须拒绝写回（通道仍是有限的单位四元数、`physics_driven=0`）**并且点名**（`non-finite write-back refused at frame` + 骨号 + `NOT finite`）；没改过的夹具那一跑不许出现这一行。原来拦"闸门拿掉之后会写坏"的那一半随开关消失（产品里只剩一条路） |
| `test_77_non_finite_readings` | 烘焙那条红臂（`BAKE_GATE_ENV=1` 那一趟） | 它**本来就没有用例指着它**：`setUpClass` 跑了一份 `nan-bake-red` 的读数，没有任何断言读它。随开关一起删，覆盖一个字节都没少（烘焙那两条正控仍在：拒绝烘焙并点名、被拒的那一趟不落产物） |

### 四、`test_379` 扩成了什么

原来只判那 14 个字节（`TEST INJECTION`）。这一票接上了 spec 的另一半："交付产物里也不许出现任何一个注入名"。

- 名单 = 上面判成"删"的那 7 个名字（`INJECTION_NAMES`）。名单是**判完之后**的；留下的 5 个不在里面 —— 它们照样住在产物字节里，所以这把尺子必须只认名单。
- A2 臂 `test_neither_delivered_artifact_carries_a_judged_switch_name`：两份产物逐字节数这 7 个名字，任何一处都红，红里点名**文件、名字、偏移**与该偏移前后 64 字节。
- B2 臂 `test_every_judged_switch_name_spliced_in_turns_the_rule_red_and_names_it`：**两份产物各判一次**，每一份把 7 个名字逐个塞进产物副本的正中间（盘上的字节），尺子必须红并点名文件、名字、偏移，而且那份副本里这个名字正好出现一次（就在塞进去的偏移上）。
- C2 臂 `test_the_same_offset_carrying_a_kept_switch_name_stays_green`：同一个偏移改塞一个**留下的**旋钮名（`MMDM_PHYSICS_SNAPSHOT_INTERVAL`），同一把尺子必须仍绿 —— 证明它判的是"判过的注入名"，不是"所有 `$MMDM_*`"。原来的 C 臂（换一种合法措辞仍绿）留着没动。
- 判不了什么：名字不在产物里 ≠ 产品里没有那条分支（名字与分支是两件事）；一条改了名、仍在的注入它判不出来。这一条由本页的表守。

### 五、两份产物前后的开关名（逐字节数，`bytes.count`）

| 产物 | 字节 | 这 12 个名字里出现过几个 | 出现次数 | `TEST INJECTION` |
| --- | --- | --- | --- | --- |
| `build/mmdm.exe` 改之前 | 10821632 | 11（12 个里除 `UI_LANG_CLICKS`，它只在窗口那一份） | 16 | 0 |
| `build/mmdm.exe` 改之后 | 10809856 | **4**：`SNAPSHOT_INTERVAL` ×2、`SNAPSHOT_CAPACITY` ×2、`SESSION_HOST_CLAIM_HOLD` ×1、`SESSION_HOST_PUBLISH` ×1 | **6** | 0 |
| `build/mmdm_gui.exe` 改之前 | 13308928 | 12 | 18 | 0 |
| `build/mmdm_gui.exe` 改之后 | 13295616 | **5**：`SNAPSHOT_INTERVAL` ×2、`SNAPSHOT_CAPACITY` ×2、`UI_LANG_CLICKS` ×2、`GIZMO_WIDGET_CORRUPT` ×1、`SKIN_ARMS_CORRUPT` ×1 | **8** | 0 |

- 删掉的那 7 个名字在两份产物里都是 **0 处**（这就是 A2 臂判的东西）。
- 顺带更正票 06 第五节第 3 条的一处计数：它把 `mmdm_gui.exe` 记成 14 个名字（"同样这 11 个，再加三个"），实测 gui 那一份里 `SESSION_HOST_CLAIM_HOLD` / `SESSION_HOST_PUBLISH` 是 **0 处**（它们只在 `src/cli`，只进 `mmdm.exe`），所以改之前 gui 是 **12** 个名字、18 处。
- `GIZMO_WIDGET_CORRUPT` / `SKIN_ARMS_CORRUPT` 是 08 / 07 已经判过的（外部模拟 / 器械自检），不在这一票的 12 个里，我没有动。

### 六、跑过的命令与读数

```
$ mise run build            # 改之前先建一次基线，量"改之前"那两行
[519/520] Linking CXX executable mmdm_gui.exe; copy .../python3.dll next to mmdm_gui.exe
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\hook-nine\build\mmdm.exe

$ mise run build            # 改之后
[15/16] Linking CXX executable mmdm_gui.exe; copy .../python314.dll next to mmdm_gui.exe
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\hook-nine\build\mmdm.exe
```

```
$ mise run test --tier fast --no-build -j 4 --pattern "test_379*|test_77_non_finite_readings*|test_290*|test_303*|test_304*"
[RESULT] passed 23, failed 0, errored 0, skipped 0, unknown 0
[FILE] build/test-results/20261030T221842Z-pattern-j4.txt
counts: cases=23 passed=23 failed=0 errored=0 skipped=0 unknown=0 => green
```

```
$ mise run test --tier fast --no-build -j 4
[RESULT] passed 2458, failed 0, errored 0, skipped 0, unknown 0; not run full tier 175 cases; self-test tier 401 cases; foreign build 0 cases; prestage not run
[FILE] build/test-results/20261030T223053Z-fast-j4.txt
counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green
```

比票 06 的 2460 少 2 例：删掉 6 条臂（290 两条、303 两条、304 一条、77 一条），补上 4 条（`test_379` 的 A2/B2/C2 与 `test_77` 那条"伪造资产必须被拒绝并点名"）。

```
$ mise run lint
[lint] $ python scripts/lint/source_hygiene.py --all
EXIT=0
```

判据自己打印的读数（`test_379`，原样节选）：

```
[T379] A2: 10809856 bytes of ...\build\mmdm.exe, not one of the 7 judged switch names is among them
[T379] A2: 13295616 bytes of ...\build\mmdm_gui.exe, not one of the 7 judged switch names is among them
[T379] B2: mmdm-name-mmdm_physics_no_writeback_gate-at-5404928.exe -> ... carries 1 judged switch name hit(s): the switch name MMDM_PHYSICS_NO_WRITEBACK_GATE at offset 5404928
[T379] B2: mmdm-name-mmdm_physics_snapshot_lifecycle-at-6647808.exe -> ... MMDM_PHYSICS_SNAPSHOT_LIFECYCLE at offset 6647808
（7 个名字 × 2 份产物，逐条都红并点名）
[T379] C2: mmdm-kept-switch-at-5404928.exe, the same offset 5404928 carrying MMDM_PHYSICS_SNAPSHOT_INTERVAL adds no hit
[T379] C2: mmdm-kept-switch-at-6647808.exe, the same offset 6647808 carrying MMDM_PHYSICS_SNAPSHOT_INTERVAL adds no hit
```

### 七、判不了什么

1. **"一份放回去的快照坏了一格时，产品自己的兜底会叫"**：原来由三条臂拦（`test_290` 两条、`test_303` 一条），今天 **没有人拦**。产品里只剩"永远放回完整接触状态、永远重算逆惯量张量、不挪任何速度"这一条路 —— 那是结构保证，不是判据。要重新立它，得有一条从外面能让世界坏掉的门，今天没有。
2. **"关掉整套接触状态之后的世界长什么样"**（环 64、间隔 10、没有字节格）：那个世界不可达了，判不了也不需要判。
3. **"拿掉写回闸门之后 NaN 会落进通道"**：不可达；今天判的是反面（带 NaN 的资产会被拒绝并点名）。
4. **"烘焙的非有限门会叫"从来没有判据拦过**：那条红臂是空跑的（没人读它的读数）。今天由"拒绝烘焙并点名 + 被拒的那一趟不落产物"这两条正控判；"门被拿掉之后会怎样"判不了。
5. **名字与分支之间的距离**：产物里没有那个名字，不等于产品里没有那条分支。`test_379` 判的是字节（名字），"产品里没有只为判据存在的分支"由本页的删/留表守。
6. `src/core/physics_snapshot.h` 里 `measured` 上面那三行注释（"只在 contact-lifecycle 那套状态开着时才量"）在删掉那条开关之后变成一句空话（那套状态永远开着）。`src/core` 不在本票的"可动"边界里，所以没改；它不影响任何读数。
7. 删掉的 7 个名字仍出现在 `tests/` 里：`preroll_host_bones_support.py`、`test_111`、`test_291`、`test_292` 的"跑之前先清掉"元组，以及我改过的 290 / 303 / 304 / 77 的 docstring（写的是"这些开关删了、原来拦什么"）。清一个不存在的环境变量是无操作。`test_379` 的名单里那 7 个名字是**故意**留的（它判的正是"产物里没有它们"）。

### 八、风险与回滚点

- 七条都是"删掉 off 那一支、留下 on 的那一支"：默认路径逐行保留，所以快照族与两层整跑的正控读数与删之前相同。代价是第三节那几条"坏的时候会叫吗"的覆盖消失了。
- `SNAPSHOT_INTERVAL` / `SNAPSHOT_CAPACITY` 我判成"只为取读数存在"而留下；若主控认为"只为判据存在的开关一个都不许留"，回滚点是 `bullet_physics_stepper_snapshot.cpp` 的 `env_int` 两个 setting 函数与 `set_world_snapshots()` 的环形状警告，加上 `test_303` 的间隔 60 那一趟与 `test_304` 的饱和那一趟（后者要跑 9000 帧才读得到 900 格）。
- `SESSION_HOST_CLAIM_HOLD` / `SESSION_HOST_PUBLISH` / `UI_LANG_CLICKS` 判成外部模拟而留下；若主控不同意，回滚点是 `session_host.cpp` 那两处与 `entry_commands.cpp` 的 `language_clicks()`，加上 `test_136` / `test_133` / `test_82` 对应的那几条臂（它们没有等价的伪造口）。

