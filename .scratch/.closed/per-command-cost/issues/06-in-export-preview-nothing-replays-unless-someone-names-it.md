# 06: 导出预览里，没点名就不重放

**What to build:** 在**导出预览**模式下，"世界从起始帧重放到你那一帧"只在**有人点名要读数**时发生；没点名时它停在原地。端口那条路**默认什么都不算**（不建世界、不装配视口、不算摘要、不编码产物），只在点名时算。

**Blocked by:** 02

**Status:** done（实现与读数见 ## Comments；这一版按退回意见把"只挪游标 ≠ 推进世界"分开）

- [x] **形状判据**（快档、秒级）：没点名时世界不动——连续两条"什么都没改"的命令之后，世界的帧号与那份读数不变；**点名时**才重放到你那一帧
- [x] 一条只读命令不再引发重放：01 那套相位读数里"求值重放"那一相**不增长**
- [x] 点名那条路的读数与今天**逐位相同**（同一帧、同一 profile）
- [x] 反证：把"点名才重放"改回"每条都重放"，形状判据必须红
- [x] 红线：交付那几条路（导出 / 烘焙）照旧自带世界、照旧从起始帧跑到末帧
- [x] 这一条**不靠斜率**判：位置项在固定帧深上对规模是平的，斜率测不出来——所以它的判据是**形状**
- [x] **只挪游标的命令不推进世界**（退回补的那一条）：`set_frame` 把游标真的挪到你点的那一帧，而世界的帧号一个数都不动、那一相不增长、状态里那两格**分开报**；**点名**那条路自己把世界带到你那一帧；越界照旧具名拒绝
- [x] 反证（这一条自己的）：把"set_frame 自己跑世界"放回去，上面那条判据必须红

## Comments

**分界：只挪游标的命令（`set_frame`）不推进世界；世界只在有人点名要一个需要它的读数时才走过去。**

1. `AppSession::finish()` 不再 `read_pose()`（那条尾巴每一条命令都走）：属性面板那个姿态读数是**现算**的一步，谁要谁点名 —— `MainWindow::apply_outcome()`（窗口这一条命令路，也就是探针那条路）当场问一次 `session_.selected_pose()`，写回同一份结论的 `outcome.pose`。
2. `GizmoSession::run_op_inner` 的 **SelectBone** 那一条不再 `ensure_frame()`：选一根骨要的是**骨架**（下标与名字），不是"求值器停在哪一帧上"；`ensure_frame()` 走的是 `go_to()`，副作用是把会话的显示帧挪到滑动条那一帧。
3. **`AppSession::set_frame` 改走新的 `TimelineSession::move_cursor()`（只挪游标）**：越界判据与 `go_to()` 用**同一处**（`frame_in_live_range` / `out_of_range_text`，跳过求值不跳过检查），随后只写 `display_frame_`，**不建世界、不重放、不算这一帧**。谁要这一帧的读数谁点名：装配那条路（`appearance()` / 要画的窗口）走 `ensure_evaluation_at()`，一次**有界**的追赶。
4. **状态里那两格分开报**：`AppState.world_frame`（世界真的停在哪一帧；-1 = 还没建 / 编辑后作废）跟答案一起出去 —— 不把"这一帧还没算"答成"世界就在这里"。(`set_frame` 的 message 也照实说："the cursor stands at frame N and the world stands at frame M (this frame has NOT been run yet: the world runs when a read that needs it is named)"。）
5. 窗口那条路（要画的那一份）**自己点名**，所以拖滑块照旧看得见那一帧：探针那一跑的 `[STEP]`/`[PHYSICS]` 读数逐格不变（见 §1）。

### 0. 那条"set_frame 到别的帧"的旧读数，现在是什么

| 面 | 这一版之前（cb5d767） | 现在 |
| --- | --- | --- |
| 普通 `set_frame(600)`（端口那条路） | `evaluation_replay` **2 次 / 742–853 ms**、cursor 600、世界被推到 600 | **0 次 / 24 ms**、cursor **600**、`world_frame` 留在原处 |
| 普通 `set_frame(5)`（世界在别处时） | 它自己把世界跑回来 | 0 次；世界一步不动 |
| 点名 `appearance()`（世界在 5、你站 600） | 0 次（世界早被 set_frame 推过去了） | **2 次**（一次有界的追赶 5→600） |
| 点名那条答的四格 | 逐位 | **逐位相同**（见 §3） |

规格 §四那句"端口那条路默认什么都不算（不建世界…）"说的就是这个：这条命令不再建世界。

### 1. 形状判据（窗口那条路）：世界的帧号与那份读数

生产者（同一条命令，两条构建）：

```
export PATH=<主检出>/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH; export QT_QPA_PLATFORM=offscreen
./build/mmdm_gui.exe window_probe --profile stable \
  --op open-model:C:/Users/korac/.playground/tda/miku.pmx \
  --op open-motion:C:/Users/korac/.playground/lamb/lamb-long.vmd \
  --op frame:5 --op select:3 --op select:4
```

机器前提：`Windows-11-10.0.29683-SP0 / 14 cpu(s)`，离屏窗口，真资产（miku.pmx 206 骨 / 25164 顶点，lamb-long.vmd 0..7191）。

| op | 改动前 frame / upload_frame / upload | 改动后 |
| --- | --- | --- |
| `frame:5` | 5 / 5 / `30f4e0d2…4d54` | 同左（**逐格不变**） |
| `select:3` | **0 / 0 / `b5f589f1…4638`** | **5 / 5 / `30f4e0d2…4d54`** |
| `select:4` | **0 / 0 / `b5f589f1…4638`** | **5 / 5 / `30f4e0d2…4d54`** |

世界那一行的四枚 sha256 跟着帧跑（改动前 `world 066d…→fcc6…`、`bone 8a7d…→d00b…`、`pose bdbb…→0ee4…`、`vertex 2d52…→9e45…`；改动后三条 op 逐格相同：`066d… / 8a7d… / bdbb… / 2d52…`）。判据按**格**比（`frame`、world/bone/pose/vertex 四枚 sha256、`upload_frame`、`upload`），不按整行文本比。
窗口那条路的 `frame:5`（= 挪游标）**自己**也要走世界 —— 但它的 `apply_outcome` 紧接着就点名了，所以 `[PHYSICS]` 那几格与从前逐格相同（上面这张表就是它）。

### 2. 形状判据（端口那条路）：挪游标 0 次、点名一次有界的追赶

生产者：`python tests/test_107_nothing_replays_unless_someone_names_it.py -v`（原始输出见 §5）。

| 走法（每一步都是"先挪游标、再点名"） | 挪游标：cursor / world / `evaluation_replay` | 点名：world / `evaluation_replay` / duration_ms |
| --- | --- | --- |
| 到 5（世界在 0） | 5 / 0 / **0 次** | 5 / **2 次** / 59 ms |
| 到 900（世界在 5） | 900 / 5 / **0 次** | 900 / **2 次** / **1117 ms**（从起始帧走过来那一笔） |
| 到 100（世界在 900，往回） | 100 / 900 / **0 次** | 100 / **2 次** / 359 ms（导出预览往回 ⇒ **重建**，照旧） |
| 到 900（世界在 100） | 900 / 100 / **0 次** | 900 / **2 次** / 1117 ms（只补 100→900 那一段） |
| 到 200（世界在 900，往回） | 200 / 900 / **0 次** | 200 / **2 次** / 335 ms（重建） |
| 到 800（世界在 200） | 800 / 200 / **0 次** | 800 / **2 次** / 797 ms（只补 200→800） |
| 到 900（世界在 800） | 900 / 800 / **0 次** | 900 / **2 次** / **195 ms** |

**哪几次付了、付了多少（如实）**：七次点名里每一次都付了自己那一段（上表那一列就是它）—— 0→5 是 5 帧、0→900 是 900 帧、900→100 与 900→200 是**往回**（导出预览按 ADR-0009 重建 + 连续跑到目标帧，帧数就是目标帧本身）、100→900 是 800 帧、200→800 是 600 帧、800→900 是 100 帧。**世界不是"永不重建"**：往回擦仍要重建，这是 02 那条预览语义，06 一个字节都没动它。判据判的形状是：**同一个目标帧（900）第一次（从起始帧起 1117 ms）与最后一次（只补 800→900 那一段 195 ms）差 5.7 倍** ⇒ 追赶只付自己那一段（闸：最后一笔 × 3 ≤ 第一笔；反证臂喂一对等值读数必须红）。
世界已经在那一帧时点名那条路**一次都不跑**（走法最后一条之后紧接着的那次 `appearance()`：0 次 / 86 ms）。

### 3. 逐位相同 + 越界照旧具名拒绝

同一个会话、同一条命令，两版构建各跑一遍（生产者 `python build/test-tmp/pcc0506/nine.py <exe> <label>`）：

| 那一帧 | 旧（`set_frame` 自己跑世界）答的指纹 | 现在（挪游标 + 点名追赶）答的指纹 |
| --- | --- | --- |
| 5 | `30f4e0d2f9533fd0ec89df4d87f6922bd55c25304a7d3d37d35eb327461d4d54` | **同左** |
| 900 | `a334945c5f3b83a651f6460a384d17cff711839f2eb3eac645f9d2f52e22a8f0` | **同左** |
| 100 | `f3414bab6147c933a823e9408ba614cf190e21abd465b5ede8df4a25bd03bfd3` | **同左** |

（`upload_frame` / `upload_vertices=25164` / `upload_indices=100233` 两版也逐位相同。）
`set_frame(999999)` ⇒ `ok=false`、具名拒绝里报出 `not in [start, end] = [0, 7191]`，**游标与世界都留在原地**、那一相 0 次。

### 4. 红线：交付那几条路照旧自带世界、照旧从起始帧跑到末帧

生产者：

```
./build/mmdm.exe bake --model assets/fixtures/chain-hang.pmx --motion assets/fixtures/chain-hang.vmd \
  --profile profiles/stable.json --output-dir build/test-tmp/t107-export-preview-replay/bake
```

```
[OK] bake (model '鎖', 7 bones, frames 0..60, profile 'stable' v2, 2 substep(s), physics on)
manifest timeline={"fps": 30, "start": 0, "end": 60, "frames": 61}
manifest physics={"profile_name": "stable", "substeps": 2, "start_frame": 0}
product chain-hang_baked.vmd bytes=34151 sha256=4827a15c523d7b14f53c49772d442130e87c18f9020828ea9a3929f2e8522408（盘上那份逐位相同）
```

这一段没有任何改动（06 没碰交付那几条路），产物的 sha256 与我改动**之前**那一跑逐位相同（`4827a15c…`）。判据判形状：`frames == end - start + 1`（整段）、`physics` 那块自己带（profile + substeps + `start_frame == start`）、产物那份文件真的在盘上且 sha256 与 manifest 报的相同。

### 5. 判据：`tests/test_107_nothing_replays_unless_someone_names_it.py`（快档，10 条）

`mise run test --no-build --pattern "test_107*" -j 4` ⇒ **10/10 绿**（`build/test-results/20261009T144456Z-pattern-j4.txt`）；`[MODULE] module=test_107_nothing_replays_unless_someone_names_it cases=10 blocks=1 window_cold_starts=2 window_cold_start_budget=2`（两次冷启：一台离屏窗口跑整串请求 + 一次 `window_probe`；`mmdm bake` 是命令行进程，不进这笔预算）。

判据清单：挪游标不跑世界（含"很远的一帧"那一条：`world != cursor`）／点名那条路一次有界地追到你站的那一帧（世界已在则 0 次）／追赶只付自己那一段（同一个目标帧的两笔账）／越界照旧具名拒绝／什么都没改的命令那一相不增长／点名读数逐位不变／窗口那条路（探针三条 op 逐格相同）／交付那条路（bake 形状）／两条常驻反证臂（挪游标也跑世界 ⇒ 红；点名不跑世界 ⇒ 红）。

```
[T107] bracket mmdm.session.set_frame(900)        ok=True  cursor=900   world=5     duration_ms=26     replay=0    ...
[T107] bracket mmdm.session.appearance()          ok=True  cursor=900   world=900   duration_ms=1117   replay=2    ...
[T107] bracket mmdm.session.set_frame(800)        ok=True  cursor=800   world=200   duration_ms=42     replay=0    ...
[T107] bracket mmdm.session.appearance()          ok=True  cursor=800   world=800   duration_ms=797    replay=2    ...
[T107] bracket mmdm.session.set_frame(900)        ok=True  cursor=900   world=800   duration_ms=30     replay=0    ...
[T107] bracket mmdm.session.appearance()          ok=True  cursor=900   world=900   duration_ms=195    replay=2    ...
[T107] bracket mmdm.session.set_frame(999999)     ok=False cursor=900   world=900   duration_ms=75     replay=0    ...
[T107] the two visits to frame 900: from the start frame 1117 ms, from frame 800 195 ms
[T107] the named reading before the command: {"upload_fingerprint": "30f4e0d2…4d54", "upload_frame": 5, "upload_vertices": 25164, "upload_indices": 100233}
[T107] the named reading after the command:  {… 同样的四格}
[T107] probe op 2 frame:5 / op 3 select:3 / op 4 select:4：upload_frame=5、upload=30f4e0d2…、world 066d…/8a7d…/bdbb…/2d52… 三条逐格相同
[T107] bake rc=0 [OK] bake (model '鎖', 7 bones, frames 0..60, profile 'stable' v2, 2 substep(s), physics on)
[T107] the premise: Windows-11-10.0.29683-SP0, 14 cpu(s), offscreen window, the real fixtures (miku.pmx / lamb-long.vmd)
```

### 6. 反证（真的跑过，红过的原文）

**(a) 退回意见要的那一条**：把"`set_frame` 自己跑世界"放回去（`AppSession::set_frame` 再走 `go_to()`）⇒ **5 条红**：

```
[FAIL] test_moving_the_cursor_does_not_run_the_world: moving the cursor to frame 800: moving the cursor
  left the evaluator replaying 2 time(s) ({"evaluation_replay": {"calls": 2}, ...})
[FAIL] test_a_command_that_changed_nothing_leaves_the_replay_phase_alone: the command
  'mmdm.session.set_frame(5)' left the evaluator replaying 2 time(s)
[FAIL] test_the_catch_up_pays_only_the_segment_it_walks: the second visit to frame 900: the visit that
  only had to catch up over the last segment cost 202 ms while the first visit (from the start frame)
  cost 53 ms ... (ratio 3.811 > 3.0)
[FAIL] test_moving_the_cursor_and_watching_the_world_move_turns_that_criterion_red: the control arm is
  red to begin with: ['... world_frame was 5 and is now 900 ...']
[FAIL] test_a_cursor_move_that_answers_the_worlds_frame_turns_the_named_criterion_red: ... the control
  arm is red to begin with
```

**（b）第一版那两条改动各自的**：回退 SelectBone 的 `ensure_frame` + 收尾的 `read_pose` ⇒ 探针那条判据五格全点名（`frame was '5' and is now '0'` …）、"世界在后面时点名"那条判据红（`0 != 5`）、点名读数那条红（`upload_frame was 5 and is now 0`）。两次都`touch`源文件、重建、跑完还原并重跑成绿（windows-pitfalls 第 1 条）。

### 7. 重锚：`tests/test_102_command_phases.py` 那一条读命令

它原来拿 `mmdm.session.set_frame(500)` 当"有真活的读命令"来判"相位和与 duration_ms 同量级"。这一版的规矩里 `set_frame` **什么都不算**（世界只在点名时走过去），于是那个括号里只剩下**每次调用**的地板（Python 层 / 端口 / 收尾），相位和 0.031 ms 对 duration_ms 40 ms ⇒ 那条闸红（这就是它该红的样子：判的已经不是它要判的事）。
**重锚**（不放松闸门）：括号里那一条请求改成 `set_frame(500)` + `mmdm.session.appearance()`（点名要那一帧要画的那批字节）—— 它判的还是"这条请求的耗时花在哪一相上"（相位和里是真的那几步：连续重放到 500 + 装配），闸门、系数与反证臂一个字都没动。

### 8. 顺带对上的账

| 面 | 这一版之前 | 现在 |
| --- | --- | --- |
| 快档 | 2171 passed / 0 failed | **2174 passed / 0 failed**（`build/test-results/20261009T144752Z-fast-j8.txt`；恢复那一版之后重跑的） |
| `tests/test_107` | 7 条 | **10 条**（新增：挪游标不跑世界 / 追赶只付自己那一段 / 越界具名拒绝 + 对应反证臂） |
| `tests/test_102` | 6 条 | 6 条（读命令那个括号重锚，见 §7） |
| 会话状态那一格 | 24 格（票 05 的票面记的那个数） | **25 格**：多了 `world_frame`（"世界停在哪一帧"）—— 票 05 那**四格点名读数**的名字与值一个都没变，普通答案多出来的这一格是这一票要的"如实说世界停在哪一帧" |
| `outcome.pose` 的读者 | 只有探针的 `[PROPS]` 那一处（`src/gui/main.cpp`） | 同左，窗口那条路自己填，别的调用方（端口 / 脚本 / 命令行）不再被顺手收一笔 |

### 验收之后补记：这一票改掉的那条副作用是**一条潜伏缺陷**（tech lead 裁决 + 实测）

票 09 在验收那条 268 条脚本上量到两版二进制的撤销深度不同（旧 127 / 新 131），第一处分岔在 `keypose(None, 300)`。查到底的结论就是这一票把 `SelectBone` 的 `ensure_frame()` 拿掉：`ensure_frame()` = `evaluate_at(request_.frame)`，而 `request_.frame` 是**会话装载那一刻**的帧（端口的脚本路上没人再更新它），`go_to` 顺手把**会话的显示帧**写成它。

实测（控制端口一条 `run_script`，读命令日志那一行的 `frame N written`）：

| 命令串 | 旧版写进哪一帧 | 新版写进哪一帧 |
| --- | --- | --- |
| `set_frame(300)` → `select_bone(0)` → `edit_pose('rx', 0.3)` | **帧 0**（并把会话的帧挪成 0） | **帧 300** |

即：从前「选一根骨」会把你要编辑的那一帧**悄悄挪回装载帧**，于是脚本明明写了 `set_frame(300)`，编辑却落在帧 0。新版按脚本点名的那一帧写。所以规格那条红线（同一串命令后撤销深度逐字相同）在这条脚本上**按字面不成立**，而这是**有意修缺陷**、不是语义倒退；规格 §五 已把这条具名例外与实测写进去，差异由本模块的形状判据（什么都没改的命令不许把帧挪走）钉住。对验收的影响方向是**有利的**：旧臂把那些编辑写在帧 0（零帧重放），新臂写在脚本点名的帧（要重放），所以比例闸 1.376 是**下界**。
### 9. 全量档那条缝：点名那次交换**发生得太晚**（第一次快门照的是没被交过的窗口）

这一票把"窗口跟着会话走"钉在**端口那条收尾**上（`WindowSessionBinding::take_the_naming()` → `MainWindow::show_the_session_now()`），而那条收尾跑在整条请求**之后**。抓窗口那条命令（`session screenshot`，也就是 `shot` 那个动词）手里就是那个窗口，它本来就点名（`names_the_appearance()` 里一直有它），可是它抓的是**收尾之前**的窗口树 —— 于是第一次快门照的是一棵从来没被交过会话的窗口，它自己那次收尾又把窗口交上了，第二张才稳定（全量档那条判据判的正是"第一次与第二次是同一批字节"；红的那一条、快档为什么看不见它、以及红/绿原文见票 05 §9）。

**改法（一句）**：那条命令在抓之前自己把会话交给窗口，并且这一次点名就地付掉（清掉 `named_the_appearance_`，端口那条收尾不再交第二遍 —— `widgets` 的 `handovers` 因此仍然"一次点名走一格"）。**只把次序换过来还不够**：交出去的那批字节排在事件队列里（视口那份场景的 GPU 上传、面板重排都是），所以抓之前还要抽一遍事件（`QCoreApplication::processEvents(QEventLoop::AllEvents, 50)`）。实测只换次序那一版：第一次快门 63748 字节、视口一片空；第二次 84385 字节、画着模型（同一台窗口，`build/test-results/20261010T045623Z-pattern-j2.txt`）。

**与新判据的分工**：票 05 §9 那条常驻判据（`tests/test_110_first_press_shows_the_session.py`）判的就是这一票这条收尾的**时机**：挪一次游标之后第一次快门必须与第二次逐字节相同，而窗口手里那份场景必须与会话此刻那一帧相同、`handovers` 一次点名走一格。
