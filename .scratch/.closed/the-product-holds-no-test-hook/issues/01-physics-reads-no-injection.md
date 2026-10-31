# 01: 物理层不再读注入

**Status:** ready-for-agent

`src/physics/bullet_physics_stepper_assembly.cpp` 里那六条：`$MMDM_PHYSICS_ALL_BONES`、`$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT`、`$MMDM_PHYSICS_EAGER_REPORT`、`$MMDM_PHYSICS_NO_GROUND`、`$MMDM_PHYSICS_NO_POSE_SEED`、`$MMDM_PHYSICS_STUCK_BONE_ACCESS`（还有 `$MMDM_PHYSICS_EAGER_BONE_REPORT` 若在别的文件里）。连同它们打的那几行 `[WARN] … TEST INJECTION …` 与分支一起删掉。

## 要做的

删的只是**错误逻辑分支**（用户定的）：读那个变量的代码、它分出去的那条路、`[WARN] … TEST INJECTION …` 那一行，以及判据里指着它变红的臂。

按名字看，这一片里属于“错误逻辑”的：`$MMDM_PHYSICS_ALL_BONES`（把每根骨都当宿主骨）、`$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT`、`$MMDM_PHYSICS_EAGER_REPORT`、`$MMDM_PHYSICS_EAGER_BONE_REPORT`、`$MMDM_PHYSICS_STUCK_BONE_ACCESS`。

两条要先判再动（判完写进 Report）：`$MMDM_PHYSICS_NO_GROUND` 与 `$MMDM_PHYSICS_NO_POSE_SEED` —— 它们看起来是“把世界的一部拿掉”（模拟一个更简单的世界），而不是“把产品逻辑写错”；若它们只是取读数/造样机用的环境模拟，就留下并写理由。

判据侧：指着上面那四条变红的臂全部删掉（`test_314`、`test_315`、`test_359`、`test_360`、`test_363`、`test_364` 与物理族）；**正面读数一格不许改**。唯一反证就是那条注入的，换成“把读数在内存里改坏”那一档，或删掉并写清它判不了什么。

## 验收

`mise run build` 绿；物理族全部判据绿（`test_01*`、`test_06*`、`test_07*`、`test_10*`、`test_11*`、`test_314*`、`test_315*`、`test_359*`、`test_360*`、`test_363*`、`test_364*`，以及探针与烘焙带物理的那几族）；`mise run lint` 绿。

## 判不了什么

写清哪些臂因为删掉注入而消失、它们原来拦的是什么、现在由谁拦（或没人拦）。
## Report

分支 `hook-physics`；开工时 `git merge main` 一次（快进到 `cb4f6835`），此后没有再 merge。产品改动、判据改动与本 Report 在同一个提交里。

### 删/留表（七条，逐条判过）

| 名字 | 删还是留 | 为什么 |
| --- | --- | --- |
| `$MMDM_PHYSICS_ALL_BONES` | 删 | 把"这个世界只驱动挂着刚体的那几根骨"写成"每个模型的每根骨"，是把真的写成假的（同一个索引的两处半句各算一遍）。 |
| `$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT` | 删 | 把"点名才建"改成"每到一个点就建"——把省下的那一份改成每次都付。 |
| `$MMDM_PHYSICS_EAGER_REPORT` | 删 | 同上，刚体与关节两族行随世界一起建。 |
| `$MMDM_PHYSICS_EAGER_BONE_REPORT` | 删 | 同上，骨那一族每拍重建（在 `bullet_physics_stepper.cpp`，不在票面点的那一个文件里）。 |
| `$MMDM_PHYSICS_STUCK_BONE_ACCESS` | 删 | 把数出来的骨访问写死成 0 —— 把真的写成假的。 |
| `$MMDM_PHYSICS_NO_GROUND` | 判后删 | 它拿掉的不是"外部的世界"，而是产品自己按 profile 建出来的那一个静态平面：同一份资产、同一个 profile，答案从"落到 y=0"变成"掉穿"。它不模拟任何外部输入（没有对话框、没有端口、没有盘上文件），也不是"要先走到某一步才读得到某个读数"的那一类（那格读数就在世界的常规路径上）。留着它就意味着交付的 exe 里有一个能把地面关掉的旋钮 —— 那正是这一批要清掉的东西。 |
| `$MMDM_PHYSICS_NO_POSE_SEED` | 判后删 | 它把"这个世界的姿态种子来自姿态通道"这一件事的两个来源互换：真的那个是通道，它换成"静置姿态 + 上一帧写回"，于是同一个 model/motion/profile 种出来的世界与 bake 不是同一个。那不是"世界更简单"，是产品读错了来源。 |

表格之外、我这一片没动的（票面没点名，属于同批别的票）：`MMDM_PHYSICS_NO_WRITEBACK_GATE`、`MMDM_PHYSICS_CONTINUE_RESETS`、`MMDM_PHYSICS_SNAPSHOT_NUDGE`、`MMDM_PHYSICS_NO_INERTIA_UPDATE`、`MMDM_PHYSICS_SNAPSHOT_INTERVAL` / `_CAPACITY` / `_SKIP` / `_LIFECYCLE`。它们在 `src/physics/` 里仍读环境变量、仍打印 `TEST INJECTION`，所以本票的 grep 只在"我删掉的那七条"这一片上归零，整个 `src/physics/` 不是零。

### 产品改了什么（逐个文件）

全部是删：没有加任何一条路、任何一格读数。

- `src/physics/bullet_physics_stepper_internal.h`：删掉六个读环境变量的小函数（`no_ground_red_arm` / `no_pose_seed_red_arm` / `all_bones_red_arm` / `eager_box_snapshot_red_arm` / `stuck_bone_access_red_arm` / `eager_report_red_arm`）。`no_writeback_gate_red_arm` 留着（不是本票的名字）。
- `src/physics/bullet_physics_stepper_assembly.cpp`：`build()` 里五段"读开关 → 打一行 `[WARN] … TEST INJECTION …`"删掉；`build_the_host_index()` 的 `every_bone` 分支删掉（只剩宿主骨那一份索引）；`build_ground()` 的早退删掉（地面只有一条路：建）；`the_channel_poses_the_model()` 的开关短路删掉；`build()` 末尾"随世界一起建报告"的两行删掉。
- `src/physics/bullet_physics_stepper.cpp`：`eager_bone_report_red_arm()` 与它的两处用点删掉（`end_frame()` 只剩 `bone_report_dirty_ = true`）；`readings()` 里 `bones_touched` 直接取 `impl_->bones_touched`。
- `src/physics/bullet_physics_stepper_preroll.cpp`：`capture_blend_target()` 的开关删掉；`apply_blend_pose()` 的 `every_bone` 分支删掉（只插值宿主骨）；`reach_the_preroll_end()` / `reach_the_start_frame()` 的"顺手建一份快照"删掉；`walk_bone_poses()` 的 `every_bone` 退回 `the_whole_storage` 这一个条件。

正的读数一格没动：同一份场景、同一个 profile 上，`bones_touched` / `models_skipped` / `preroll_bone_reads` / `box_snapshots` / `report_builds` / `world_builds` / 帧字节 / `--ground-truth` 与删之前逐位相同（判据自己的正控臂就是证据：`test_314` A/B、`test_317` A、`test_333`、`test_359` A/B、`test_363` A/B/C 全绿，读数见下）。

### 因删而消失的臂，换成了什么

| 判据 | 消失的臂（原来拦什么） | 现在 |
| --- | --- | --- |
| `test_314` | `TheFrozenBoneAccessCellIsRed` 三条：STUCK_BONE_ACCESS 把骨访问冻成 0 时第一条必红 / 注入只动那一格 / 注入自报身份 | 换成 `TheDoctoredBoneAccessCellIsRed` 三条（doctored：把每帧 `bones_touched` 在内存里改成 0；另加一条把帧里的 `box_snapshots` 与收尾份数改坏，让第二条也有自己的反证）。第三条（自报身份）随注入一起删，没有替代 |
| `test_317` | `TheAllBonesIndexIsRed` 三条：ALL_BONES 时前两条必红 / 注入不动帧字节 / 注入自报身份 | 换成 `TheEveryBoneIndexIsRed` 两条（doctored：`bones_touched` 改成全部骨行、`models_skipped` 改成 0，帧字节逐位不变） |
| `test_334` | 整条（四条）：ALL_BONES 让预滚走全部骨时 `cost_problems` / `invariance_problems` 必红、那一格的价是"全部骨"、注入不动帧字节与 ground-truth、注入自报身份 | 整条重写成 doctored 三条：那一格改回"全部骨"的价（总骨数 × 这一趟最多摆几次）后两条判词必红；那个数就是全部骨的价；改坏只动那一格、帧字节逐位相同。ground-truth 与"两臂"那半句删掉 |
| `test_172` | （二）"按需建的骨行与逐拍重建的骨行逐字相同"、（三）"两臂的物理推进相同"两条（需要 EAGER_BONE_REPORT 那一趟） | 两条整条删掉（它们没有第二趟可跑，也不许只剩正控那一半）；（一）保留，并加一条 doctored：把 `report_builds.bones` 改成 5（每拍都建）后同一句判词必红 |
| `test_77` | `test_removing_the_ground_makes_the_same_reading_red`：NO_GROUND 那一跑里球体掉穿、终点高度不是半径 | 换成 doctored：把同一份读数里 `implicit_ground.present` 改成 false、`filter_exempt` 改成 false、每一帧的球体 y 压 -5，两条判词必红并点名 |
| `test_359` | （C）"同一个世界的两份快照共用一次静态几何，且重建之后两个世界也只算一次几何（eager 那一行 4/1/3）"、（D）"两臂的命名读数、bake manifest 字节、帧字节、`box_builds` 逐位相同" | 两条整条删掉（D 的"两臂"没有第二臂；C 的"重建那一趟"读数与第二条相同、又只剩正控，所以连它那一趟一起删）。第二条现在有自己的反证 `test_a_build_count_that_moves_turns_the_second_item_red`（把帧里的 `box_snapshots` 与 `box_builds` 改坏，同一句判词必红） |
| `test_360` | 整条（三条）：EAGER_BOX_SNAPSHOT 时预览那三条判词必红 / 两臂字节相同 / 注入自报身份 | 整条重写成 doctored 三条：干净预览先绿；把两份预览的 `box_snapshots` 改成 2 后 `preview_problems` 必红（点名 cell / 期望 0 / 实际 2）；改坏只动那一格 |
| `test_363` | 无（它自己没有注入臂） | 一臂未动；只改了两句 docstring（原来指向 `test_364` 的"同一个二进制内部两种构建时机的对比"已不成立） |
| `test_364` | 整条（五条）：EAGER_REPORT / EAGER_BONE_REPORT 时两条判词必红 / 两臂读数与烘焙字节相同 / 注入自报身份 | 整条重写成 doctored 三条：干净读数先绿；把预览的 `report_builds` 改成"一个刚体一行 + 1 个关节"后第一条判词必红（点名 `report_builds.bodies` / `report_builds.joints` / expected 0）；把骨那一格改成 5 后第二条判词必红（点名 `report_builds.bones`） |
| `tests/preroll_host_bones_support.py` | 清理表里那五个名字与 `ALL_BONES_ENV` 常量 | 只留本片之外那几个名字；docstring 说明 334 现在改的是内存里的读数 |
| `tests/test_344` / `test_345` / `test_346` | 清理表里的 `MMDM_PHYSICS_ALL_BONES` | 删掉这一项（其余不动） |
| `tests/test_290` | docstring 里"和 MMDM_PHYSICS_NO_GROUND 那一族同形"那半句 | 改成"产品的一个具名反证开关（进 --help 的不是它们）" |

`test_315` 本来就没有注入臂（它的反证是同一份判据里的"有世界 / 没有世界"两趟），一臂未动。

### 跑过的命令与原样读数

```
$ mise run build
[519/520] Linking CXX executable mmdm.exe; copy .../python3.dll next to mmdm.exe; copy .../python314.dll next to mmdm.exe
[INFO] compiler cache: 486 requests: 479 hit / 7 miss (98.6%)
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\hook-physics\build\mmdm.exe
```

```
$ mise run test --tier fast --no-build -j 3 --pattern "test_01*|test_06*|test_07*|test_10*|test_11*|test_77_implicit_ground*|test_172*|test_290*|test_314*|test_315*|test_317*|test_333*|test_334*|test_344*|test_345*|test_346*|test_359*|test_360*|test_363*|test_364*"
[RESULT] passed 195, failed 0, errored 0, skipped 16, unknown 0 (per-item reasons are in the result file)
counts: cases=211 passed=195 failed=0 errored=0 skipped=16 unknown=0 => green
[FILE] build/test-results/20261030T162113Z-pattern-j3.txt
```

16 条 skip 全部是 `test_06_portable_package` 的 portable-build 产物不在（`build/portable-build` 缺 `mmdm.exe` / `mmdm_gui.exe`），与本票无关，删注入之前也 skip。

同一条 pattern 在最后这两次改动之前跑过一次，也是绿（`[RESULT] passed 194 ... => green`，`build/test-results/20261030T160424Z-pattern-j3.txt`）。中间有一次 `test_110_first_press_shows_the_session.test_the_window_holds_nothing_until_a_request_names_the_appearance` 红了一次（`build/test-results/20261030T161624Z-pattern-j3.txt`：那条判的是窗口在前台没有任何请求时不持任何东西，本票没有碰 `src/gui/**` 与 `src/session/**`）；单独跑那一族 `[RESULT] passed 7 ... => green`，随后同一条 pattern 整档重跑也绿。判它是一次并行下的抖动，不是本票的改动。

```
$ mise run lint
[lint] $ python scripts/lint/source_hygiene.py --all
EXIT=0
```

doctored 那几条臂自己打印的读数（直接跑模块，`cd tests && python -m unittest -v …`）：

```
[T77]   doctored arm: implicit_ground.present=False, lowest y -4.800000 (dropped by 5.0); the red names: implicit_ground.present reads False, expected true: this world's own static plane y=0 is what this criterion is about
[T77]   collision-demo: the masks of 2 spheres exclude the ground（地面组/掩码 (2, -3)），and it still rests at y=0.200000 (radius 0.200)
[T172]  A: 5 frame(s) x 2 substep(s) driven, report_builds={'bodies': 4, 'joints': 0, 'bones': 1}
[T172]  B: doctored report_builds={'bodies': 4, 'joints': 0, 'bones': 5} -> the per-bone report was built 5 time(s) in the run that asks for no bone row (expected exactly 1: none while the frames were driven, the one the probe's own closing report reading asks for)
[T314]  A: bones_touched=2 models_skipped=1 against 9 bone row(s) over both models and 4 bone(s) in the one model that holds the rigid bodies
[T314]  B: preroll_bone_reads 0 without a pre-roll, 12 with 2,3; box_snapshots 0 on every driven frame and 2 built when asked, over 3 and 6 frame(s)
[T314]  C: the doctored arm is red on the cell it changed: the doctored run: frame 0 reads bones_touched=0, expected a whole number from 1 to 3 (more than none, and fewer than the 4 bone(s) the one model that holds the rigid bodies carries): got 0
[T314]  D: doctored box_snapshots=2 -> the run without a pre-roll reads box_snapshots=[2, 2, 2], expected 0 on every frame: a frame end asks for no named reading, so no box snapshot is built inside the driven frames | doctored snapshots=4 -> the box snapshot count reads 2 over 3 frame(s) and 4 over 6: it is paid when somebody asks for the reading, not once per frame
[T317]  A: bones_touched=2 models_skipped=1 (host bones [1, 2] of 4 bone(s), 9 row(s) over both models)
[T317]  B: doctored -> bones_touched=9 models_skipped=0 (clean: 2 and 1); the red names: the doctored run: frame 0 reads bones_touched=9, expected 2 (...): got 9
[T317]  C: 4 frame(s) of 2 rigid body row(s) and 9 bone row(s) each, byte for byte the same in the clean reading and the doctored one
[T334]  A: doctored base reads=24 and wide=48 (clean: 12 and 12); the red names: the doctored base model: preroll_bone_reads=[24, 24, 24], expected at most 12 (the 2 host bone(s) ... times the 6 time(s) this pre-roll of 2,3 can put a pose in place ...)
[T334]  B: doctored two-model reads=54 and models_skipped=0 (clean: 12 and 1)
[T334]  C: 3 frame(s) of 2 rigid body row(s) and 9 bone row(s) each, byte for byte the same in the clean reading and the doctored one
[T359]  A: preview box cells [0, 0, 0] (play) and [0, 0, 0] (a rebuild, rewinds=1) with physics_bodies=2
[T359]  B: frames read box_snapshots=[0, 0, 0], then the report asks: box_builds={'snapshots': 2, 'joint_geometry': 1, 'joint_geometry_reuses': 1} | [INFO] box snapshots: built=2 | joint geometry: built=1 reused=1
[T359]  C: doctored box_builds={'snapshots': 4, 'joint_geometry': 2, 'joint_geometry_reuses': 2} -> a doctored reading: reads box_snapshots=[2, 2, 2] on its frames, expected 0 on every one of them: the probe names the reading once, when it writes its report, so no frame end has asked for it
[T360]  A: the clean previews read box_snapshots=0 and 0 and the first item is green on both
[T360]  B: the doctored preview of a play: reads box_snapshots=2, expected 0: a preview names no feasibility reading, ...
[T360]  D: both doctored readings differ from the clean ones only in box_snapshots=2
[T364]  A: the clean reading carries 2 rigid bod(y/ies) and report_builds={'bodies': 0, 'joints': 0, 'bones': 0}
[T364]  B: doctored report_builds={'bodies': 2, 'joints': 1, 'bones': 0} -> a doctored reading: report_builds.bodies reads 2, expected 0: ...
[T364]  C: doctored report_builds={'bodies': 0, 'joints': 0, 'bones': 5} -> a doctored count path: report_builds.bones reads 5, expected 0: ...
```

### 收尾 grep（我这一片）

```
$ grep -rn "MMDM_PHYSICS_(ALL_BONES|EAGER_BOX_SNAPSHOT|EAGER_REPORT|EAGER_BONE_REPORT|STUCK_BONE_ACCESS|NO_GROUND|NO_POSE_SEED)" src/physics
（无匹配）
$ grep -rn "TEST INJECTION" src/physics
（无匹配）
$ grep -rn "<同样那七个名字>" tests
（无匹配）
$ grep -rn "TEST INJECTION" tests/test_77_implicit_ground.py tests/test_172_*.py tests/test_314_*.py tests/test_315_*.py tests/test_317_*.py tests/test_333_*.py tests/test_334_*.py tests/test_359_*.py tests/test_360_*.py tests/test_363_*.py tests/test_364_*.py tests/test_290_*.py tests/preroll_host_bones_support.py
（无匹配）
```

`tests/test_344_an_edit_that_misses_physics.py` 里还剩一处 `TEST INJECTION`，它点的是 `MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD`（时间轴那一族，不是本票的七个名字），所以留着。

交付物字节：`build/mmdm.exe` 里七个名字一个也搜不到（`MMDM_PHYSICS_ALL_BONES` … `MMDM_PHYSICS_NO_POSE_SEED` 全为 False）；`TEST INJECTION` 这个字面量仍在 exe 里（同批别的票的注入还没清），不是本票的射程。

### 判不了什么（逐条，删掉之后没人拦的是什么）

1. "按需建的骨报告读到的骨行与逐拍重建读到的一模一样"（原 `test_172` 二）。现在只剩一趟，没有第二份字节可比。
2. "两臂的物理推进相同（世界帧、步数、写回标记）"（原 `test_172` 三）。同上；单臂那几格仍由 `test_33_write_back` / `test_172`（一）这些正控读着。
3. "按需建的盒快照读出来的命名读数与 bake manifest 与'每到一个点就建'逐字相同"（原 `test_359` D）。没有第二臂。
4. "两个世界（重建前后）共用一次关节静态几何，4 份快照 / 1 次几何 / 3 次复用"（原 `test_359` C）。连"重建那一趟只问最后一个世界、读数仍是 `2/1/1`"这条正控也一起删了：它与第二条的读数相同，删掉注入之后没有反证可指。
5. "刚体与关节两族随世界一起建时，读数与烘焙产物字节不变"（原 `test_364` C 的半边）。没有第二趟。
6. "预滚只走宿主骨，但世界的字节与走全部骨时逐位相同"（原 `test_334` C 的第二侧）。现在只判改坏那一格时判词会红、以及改坏前后帧字节相同。
7. "真的没有地面时，这一份碰撞场景的球体会掉穿"（原 `test_77` 第三条）。现在只判读数被改坏时判词会红；产品那条路只有一条（地面总是建），所以"没有地面"这件事在产品里已经不可达。
8. 那几条"注入自报身份"的断言（原 314/317/334/360/364 各一条）：随注入一起消失，没有替代 —— 交付物里不再有它们可自报的东西。

前六条现在的性质是：行为由结构保证（产品里只有一条路），所以按本批的规矩不再为它们留"只剩正控"的半条判据，改成"判词对那一格敏感"的 doctored 反证（凡是有判词可指的都换了，列在上面的表里）。

### 风险

- doctored 臂只证明判词对那一格敏感，不证明产品不会走错路：产品里已经没有能走到那条错路的东西了，这是本批换来的代价，不是遗漏。
- `NO_GROUND` / `NO_POSE_SEED` 我判成"写错答案"而不是"世界模拟"。若主控不同意，回滚点是本提交里 `bullet_physics_stepper_assembly.cpp` 的 `build_ground()` / `the_channel_poses_the_model()` / `build()` 那三处 hunk，加上 `bullet_physics_stepper_internal.h` 的两个小函数、`test_77` 的 doctored 臂与 `test_290` 的 docstring 那半句。
- `test_334` / `test_360` / `test_364` 是整条重写：它们原来的判词函数（`support.cost_problems` / `t359.preview_problems` / `asked.the_preview_builds_no_row` 等）一个字都没改，改的只是喂给它们的读数来自哪一趟。
- 同批还有别的票在 `src/physics/` 里读环境变量（快照那一族与 `NO_WRITEBACK_GATE`、`CONTINUE_RESETS`）：本票没有碰它们，所以 `src/physics/` 整体仍有 `TEST INJECTION`。

### 更正（主控要求补的，票 11 追记）

上面两处的最后半句是错的，更正如下：

- "产品改了什么"末尾那张表外名单说快照那一族"仍读环境变量、仍打印 `TEST INJECTION`"—— 它们**从来没打过这句话**。在 `cb4f6835` 上实测：整个 `src` 里打 `TEST INJECTION` 的只有 29 行，`src/physics` 里只有 `bullet_physics_stepper_assembly.cpp` 的 3 行；快照那一族（`SNAPSHOT_NUDGE` / `NO_INERTIA_UPDATE` / `SNAPSHOT_INTERVAL` / `SNAPSHOT_CAPACITY` / `SNAPSHOT_SKIP` / `SNAPSHOT_LIFECYCLE`）当时的警告就已经写着 "This switch exists only to give … a red arm; no production entry point sets it"。
- 所以 `src/physics/` 在本票之后并不"仍有 `TEST INJECTION`"：本票删完那七条之后，这个目录里那句话是零命中；本票之后仍留在 `src/physics/` 的是快照那一族与 `NO_WRITEBACK_GATE`、`CONTINUE_RESETS` 这些**从来自称测试注入、按字面量扫一次也没碰到过**的开关，它们的名字仍在两份产物的字节里。这正是它们能活到票 11 才被逐条判定的机制。
- 票 11 的处置：其中七条判成"为了让判据变红而留在产品里的错误逻辑分支"，连臂一起删掉（`NO_WRITEBACK_GATE`、`CONTINUE_RESETS`、`SNAPSHOT_NUDGE`、`NO_INERTIA_UPDATE`、`SNAPSHOT_SKIP`、`SNAPSHOT_LIFECYCLE`、`BAKE_NO_NONFINITE_GATE`）；`SNAPSHOT_INTERVAL` 与 `SNAPSHOT_CAPACITY` 判成"只为取读数存在的切换"（摆环的形状，不改任何一帧的答案）留下。
