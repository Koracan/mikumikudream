# 06: 导出预览里，没点名就不重放

**What to build:** 在**导出预览**模式下，"世界从起始帧重放到你那一帧"只在**有人点名要读数**时发生；没点名时它停在原地。端口那条路**默认什么都不算**（不建世界、不装配视口、不算摘要、不编码产物）。

**Blocked by:** 02

**Status:** done（实现与读数见 ## Comments）

- [x] **形状判据**（快档、秒级）：没点名时世界不动——连续两条"什么都没改"的命令之后，世界的帧号与那份读数不变；**点名时**才重放到你那一帧
- [x] 一条只读命令不再引发重放：01 那套相位读数里"求值重放"那一相**不增长**
- [x] 点名那条路的读数与今天**逐位相同**（同一帧、同一 profile）
- [x] 反证：把"点名才重放"改回"每条都重放"，形状判据必须红
- [x] 红线：交付那几条路（导出 / 烘焙）照旧自带世界、照旧从起始帧跑到末帧
- [x] 这一条**不靠斜率**判：位置项在固定帧深上对规模是平的，斜率测不出来——所以它的判据是**形状**

## Comments

**两条改动，各自把"没点名的那一笔"从常规命令里拿掉：**

1. `AppSession::finish()` 不再 `read_pose()`（那条尾巴每一条命令都走）：属性面板那个姿态读数是**现算**的一步（要拿到选中骨此刻的姿态，就得让求值器真的停在这一帧上）。谁要谁点名 —— `MainWindow::apply_outcome()`（窗口这一条命令路，也就是探针那条路）当场问一次 `session_.selected_pose()`，写回同一份结论的 `outcome.pose` 里，所以 `[PROPS]` 那几格的读数逐格不变。
2. `GizmoSession::run_op_inner` 的 **SelectBone** 那一条不再 `ensure_frame()`：选一根骨要的是**骨架**（下标与名字），不是"求值器停在哪一帧上"，而 `ensure_frame()` 走的是 `go_to()` —— 副作用是把**会话的显示帧**挪到滑动条那一帧。于是"选骨"这条什么都没改的命令会替别人重放世界、也把"你站的那一帧"改掉。

**怎么找到的（不靠猜，用相位读数）**：一个括号（读一次 `phases` → 跑**一条**命令 → 再读一次）里，`evaluation_replay` 在普通只读命令上**本来就是 0**（它自己那条 `go_to(0)` 是帧缓存命中）；重放出现在**下一条点名要读的人**身上 —— 序列 `set_frame(600)`（世界自己跑到 600，replay=2）→ `set_frame(5)`（帧缓存答得出，replay=0，世界留在 600）→ 普通命令（frame=**0**、replay=0）→ `appearance()`（frame=0、**replay=2**：窗口要画，它得把世界跑回"你站的那一帧"，而那一帧是别人挪的）。所以"没点名"的那一笔是**挪帧**（+ 尾巴里那次现算），不是那条命令自己的重放循环。

### 1. 形状判据（窗口那条路）：世界的帧号与那份读数

生产者（两条构建、同一条命令）：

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
| `frame:5` | 5 / 5 / `30f4e0d2…4d54` | 同左（不变） |
| `select:3` | **0 / 0 / `b5f589f1…4638`** | **5 / 5 / `30f4e0d2…4d54`** |
| `select:4` | **0 / 0 / `b5f589f1…4638`** | **5 / 5 / `30f4e0d2…4d54`** |

世界那一行的四枚 sha256 跟着帧跑（改动前 `world 066d…→fcc6…`、`bone 8a7d…→d00b…`、`pose bdbb…→0ee4…`、`vertex 2d52…→9e45…`；改动后三条 op 逐格相同：`066d… / 8a7d… / bdbb… / 2d52…`）。判据按**格**比（`frame`、world/bone/pose/vertex 四枚 sha256、`upload_frame`、`upload`），不按整行文本比。

### 2. 形状判据（端口那条路）：一个括号里求值重放那一相不增长

生产者：`python tests/test_107_nothing_replays_unless_someone_names_it.py -v`（原始输出见 §5）；手动那一跑是 `python build/test-tmp/pcc0506/six4.py`。

| 命令 | 改动前 frame / replay calls | 改动后 frame / replay calls |
| --- | --- | --- |
| `select_bone(2)`（什么都没改） | **0** / 0 | **5** / **0** |
| `set_frame(5)`（同帧，什么都没改） | 5 / 0 | 5 / 0 |
| `set_frame(600)`（它自己该跑：世界到 600） | 600 / 2 | 600 / 2 |
| `set_frame(5)`（帧缓存答得出，世界留在 600） | 5 / 0 | 5 / 0 |
| `select_bone(3)`（世界在后面时，普通命令） | **0** / 0 | **5** / **0** |
| `appearance()`（**点名**那条路） | 0 / **2** | **5** / **2** |

读法：普通命令那两行 `replay` 一直是 0（"没点名就不重放"），而"点名时才重放到你那一帧"在最后一行 —— 世界在 600、你站在 5，只有点名那条路把它跑回 5（`evaluation_replay` 2 次）。改动前那一跑里，**最后一行答的是 frame 0**：那一笔重放是在替"被别人挪过的帧"买单。

### 3. 点名那条路的读数逐位不变

同一个会话上：点名读一次 → 跑一条什么都没改的命令（`select_bone(2)`）→ 再点名读一次，四格逐位相同：

```
upload_fingerprint=30f4e0d2f9533fd0ec89df4d87f6922bd55c25304a7d3d37d35eb327461d4d54
upload_frame=5   upload_vertices=25164   upload_indices=100233      （两次一模一样的读数）
```

这也是票 05 记下的那一枚指纹（同一个 profile、同一帧）⇒ 06 一个字节都没动它。

进程内（`python` 入口 + `perf_counter`，同一条命令）顺带记一份：`select_bone` 0.074 / 0.028 / 0.086 ms、同帧 `set_frame` 0.035 / 0.039 / 0.043 ms、`appearance()` 14.2 ms（点名），与 05 之后那一跑同量级 —— 那个数在 05 就已经落到个位数毫秒了。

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

这一段没有任何改动（06 没碰交付那几条路），产物的 sha256 与我改动**之前**那一跑逐位相同（`4827a15c…`）。判据判的是形状：`frames == end - start + 1`（整段）、`physics` 那块自己带（profile + substeps + `start_frame == start`）、产物那份文件真的在盘上且 sha256 与 manifest 报的相同。

### 5. 判据：`tests/test_107_nothing_replays_unless_someone_names_it.py`（快档，7 条）

`mise run test --no-build --pattern "test_107*" -j 4` ⇒ **7/7 绿**；`[MODULE] module=test_107_nothing_replays_unless_someone_names_it cases=7 blocks=1 window_cold_starts=2 window_cold_start_budget=2`（两次冷启：一台离屏窗口跑整串请求 + 一次 `window_probe`；`mmdm bake` 是命令行进程，不进这笔预算）。

```
[T107] bracket mmdm.session.select_bone(2): frame=5 duration_ms=22 evaluation_replay={"calls": 0} ...
[T107] bracket mmdm.session.set_frame(5):   frame=5 duration_ms=21 evaluation_replay={"calls": 0} ...
[T107] bracket mmdm.session.set_frame(600): frame=600 duration_ms=738 evaluation_replay={"calls": 2} ...
[T107] bracket mmdm.session.set_frame(5):   frame=5 duration_ms=23 evaluation_replay={"calls": 0} ...
[T107] bracket mmdm.session.select_bone(2): frame=5 duration_ms=31 evaluation_replay={"calls": 0} ...
[T107] bracket mmdm.session.appearance():   frame=5 duration_ms=163 evaluation_replay={"calls": 2} viewport_assembly={"calls": 2} ...
[T107]   op 2 frame:5   step {"upload_frame": "5", "upload": "30f4e0d2…"}  world {"frame": "5", "world_sha256": "066d5d15…", ...}
[T107]   op 3 select:3  step {"upload_frame": "5", "upload": "30f4e0d2…"}  world {"frame": "5", "world_sha256": "066d5d15…", ...}
[T107]   op 4 select:4  step {"upload_frame": "5", "upload": "30f4e0d2…"}  world {"frame": "5", "world_sha256": "066d5d15…", ...}
[T107] bake rc=0 [OK] bake (model '鎖', 7 bones, frames 0..60, profile 'stable' v2, 2 substep(s), physics on)
[T107] the world was pushed away by mmdm.session.set_frame(600) (replay=2) and answered again by mmdm.session.set_frame(5) (replay=0)
[T107] the named reading before the command: {… "upload_frame": 5, "upload_vertices": 25164, "upload_indices": 100233}
[T107] the named reading after the command:  {… 同样的四格}
[T107] the premise: Windows-11-10.0.29683-SP0, 14 cpu(s), offscreen window, the real fixtures (miku.pmx / lamb-long.vmd)
```

### 6. 反证：把"点名才重放"改回"每条都重放"（真的跑过）

把 06 的两条改动都放回去（`finish()` 加回 `outcome.pose = read_pose()`、SelectBone 那一条加回 `ensure_frame()`）⇒ **4 条红**，原文（节选）：

```
[FAIL] test_the_window_keeps_the_frame_and_its_reading_over_two_commands_that_changed_nothing:
  the window op 'select:3': ... one cell moved: frame was '5' and is now '0'; one cell moved:
  world_sha256 was '066d5d154a025bd894a17d278825dd9b39c8abc81c6d9d71cc7d323e944db60c' and is now
  'fcc6893f79131b7f3b9b1a19dd53a076dff81d7d775b90738722062b9ebb7aba'; ... upload_frame was 5 and is now 0
[FAIL] test_naming_it_runs_the_world_to_the_frame_you_stand_on:
  0 != 5 : the command that changed nothing moved the frame the session stands on (0 instead of 5)
[FAIL] test_the_named_reading_is_bit_for_bit_the_same_across_a_command_that_changed_nothing:
  one cell moved: upload_fingerprint was '30f4e0d2…4d54' and is now 'b5f589f1…4638'; upload_frame was 5 and is now 0
[FAIL] test_every_command_moving_the_frame_turns_that_criterion_red: the control arm is red to begin with: [... 五格全动 ...]
```

**如实记一件**：`test_a_command_that_changed_nothing_leaves_the_replay_phase_alone` 在这一臂里**仍然绿** —— 普通命令自己那条 `go_to(0)` 是帧缓存命中，所以它自己不重放；重放落在**下一条点名要读的人**身上（上面第二条红里的 `appearance()`：frame 0 / replay 2）。这与 §"怎么找到的"是同一件事，也正是这一票判据用**形状**（帧号 + 读数 + 谁付了那一笔）而不是用"这一条命令自己重放了没有"的原因。

**常驻反证臂**（不用重建就能红的那一臂，跟着模块一起留在快档里）：同一条判据函数喂给"帧被挪了"的那一份读数必须红（并点名 `frame` 那一格），喂给"普通命令也在重放 / 点名那条路一次都不跑"的那一份必须红（并点名 `replay`）；两条控制臂先自证本跑读到的真实读数（`frame=5`、普通括号 `replay=0`）本来是绿的。

### 7. 顺带对上的账

| 面 | 改动前 | 改动后 |
| --- | --- | --- |
| 快档 | 2164 passed（含 106 的 9 条） | **2171 passed / 0 failed**（`build/test-results/20261009T141830Z-fast-j8.txt`） |
| `[PROPS]` 那几格（探针与我改之前逐格相同） | 见 `test_62/test_41` 的快档绿 | 同左（`apply_outcome` 当场问一次 `selected_pose()` 写回同一份结论） |
| `outcome.pose` 的读者 | 只有探针的 `[PROPS]` 那一处（`src/gui/main.cpp`） | 同左，窗口那条路自己填，别的调用方（端口 / 脚本 / 命令行）不再被顺手收一笔 |
