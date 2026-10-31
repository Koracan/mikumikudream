# 02: 求值侧先长出自己的账

**What to build:** 求值一侧的账：这一拍更新了几次世界矩阵（今天完全没有记）、逐模型的 FK 次数（今天只有全局那三格，产品自己从不报，只有一支库层器械在读）、IK 半边复制整份姿态与新建采样器的次数、内部 IK 每次构建层级与复制姿态的次数。逐模型 FK 挂进既有库层器械那一行机读行，其余三族挂 dump。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [ ] 既有的库层逐拍器械那一行多一列逐模型 FK 次数，各模型之和**逐位等于**原有的全局那一格（不是近似，不是"约等于"）。
- [ ] dump 多一格"这一拍世界矩阵更新次数"。一个没有刚体的模型在一次 after-physics 趟里贡献 0——今天不是 0，这就是起点。
- [ ] dump 多两格 IK：复制整份姿态的次数、新建采样器的次数。只带 model 约束的图今天**复制整份姿态**非 0、新建采样器是 0（见下面"主控改的票面一处"），这就是起点。
- [ ] dump 多两格内部 IK：构建层级次数、复制姿态次数。
- [ ] 每一格有读者（各自至少一条测试读它）。
- [ ] 反证：把逐模型 FK 那一列冻成 0，第一条必红（和不再等于全局那一格）。

## 判不了什么

只到"次数"，不区分骨数规模；不回答这些次数该不该有——那是各票自己的判据。"世界矩阵更新次数"分不出"从根走整棵树"与"从某个根只走子树"的成本差，只能判次数。

## Report

### 做了什么（逐条对验收点）

1. **逐模型 FK 一列（第 1、6 条）**：`SkeletonEvaluator::ModelUsage` 多一格 `fk_passes`，在 `fk_pass_of`
   里随那一趟 FK 一起涨（一份模型一次）；整批访问器 `fk_passes()` 改成这些行的和，原来的 `fk_passes_`
   字段删掉（没有第二份计数，"和等于整批"是结构而不是判据）。既有器械那一行在 `fk=` 后面多一列
   `fk_per_model=`（逗号分隔、一份模型一个数），行尾 `cells=17` 改 `cells=18`；读者
   `tests/instrument_self_report.py` 同步认这一格。
   器械另多一个 `--project <file>`（`open_and_load` 的 `project_load_path`）：两份模型的工程只能这样装进来，
   否则"逐模型"只有一个数可读、这一列的形状判不了。`--model/--motion` 那一支一字未动。
   反证缝 `$MMDM_MODEL_FK_FROZEN=1`：`fk_passes_of()` 冻成 0，而 `fk_passes()` 仍照实数求和（这样"不再等于
   整批那一格"读得出来）。产品打开时自己往 stderr 打一行 `[WARN] ... TEST INJECTION ...`，形状照
   `src/eval/gesture_override.cpp` 那条现成的。
2. **世界矩阵更新（第 2 条）**：`ModelUsage` 多两格 `world_matrix_updates` /
   `after_physics_world_matrix_updates`。计的是写进 `BoneState::world` 的次数：`Runtime::update_globals_from`
   每写一根骨加一；`evaluate_pass` 与 `apply_physics_pose` 各自在开头清零、结尾把这一趟的数交回去，
   写回之后那一趟 = `apply_physics_pose()` + `evaluate_pass(true)` 两笔之和。dump 的 `model_usage` 行多这两格，
   `model_usage_totals` 多这两格（合计就是逐模型之和），摘要行加 `world_matrix_updates=` /
   `after_physics_world_matrix_updates=` 与两条 `*_per_model=`。
   起点读数：`single-leg-ik`（`physics_bodies=0`、stable 剖面）一拍 `world_matrix_updates=12`、
   `after_physics_world_matrix_updates=6`（6 根骨：FK 那一趟 6 次、写回之后那一趟 6 次），所以"没有刚体的模型
   在一次 after-physics 趟里仍写 6 次世界矩阵"就是今天的现场，票 12 才让它变 0。
3. **IK 半边两格（第 3 条）**：`IkApplyReadings` 多 `pose_copies` / `sampler_builds`。
   `apply_controller_ik` 里整份姿态复制一次算一格（`world_pose_of` 那一处）；采样器两处来源都算：
   这一半自己 `make_unique<MotionSampler>` 那一处，与它读控制器值引起的那些（`read_controller_value` 给骨型
   控制器现建采样器；进程级计数 `controller_value_samplers()`，这一半取自己那一段前后的差）。会话把每帧每
   模型的四格累进 `TimelineSession::IkHalfTotals`，dump 报 `ik_half_pose_copies` / `ik_half_sampler_builds`。
   **票面这一句与现场不符，记在这里不改票面**：只带 model 约束的图今天"新建采样器"是 **0**，不是非 0。
   这一半只在 controller 来源的约束上才读控制器值（model 来源的约束在循环里 `continue`），而
   `apply_controller_ik` 自己那份采样器也只在"链末端本来就是一根 IK 骨"时才建。所以这条路上今天的成本是
   复制一份整份姿态（非 0），采样器是 0。判据按现场判（model-only 图：`pose_copies == evaluations`、
   `samplers == 0`；controller 图：两格都 > 0），要不要改票面请主控定。
4. **内部 IK 两格（第 4 条）**：`solve_internal_ik` 自己数——`build_hierarchy` 每建一次加一
   （`the_hierarchy_builds`），`result.bones = initial` 那两处各加一（`the_pose_copies`）；进程级原子计数、
   `internal_ik_account()` 读。`apply_controller_ik` 取自己那一段前后的差，汇总进 `IkApplyReadings` 的
   `hierarchy_builds` / `internal_pose_copies`，dump 报 `internal_ik_hierarchy_builds` /
   `internal_ik_pose_copies`。
5. **每一格有读者（第 5 条）**：`tests/test_319_the_evaluation_readings_land.py`（9 条）读 dump 的六格、
   两个合计与逐模型之间的关系、以及摘要行与报告同数；`tests/test_320_the_per_model_fk_column.py`（6 条）
   读器械那一列的形状、"和等于整批"、换帧/同帧两种拍、以及注入那一臂。每一族另配一条"改答案里的值"的
   反证（319 的 F/G/H/I）。
6. **反证（第 6 条）**：见下一节。

改动文件：`src/eval/skeleton_evaluator.{h,cpp}`、`src/eval/ik_apply.{h,cpp}`、`src/eval/internal_ik.{h,cpp}`、
`src/eval/motion_edit.{h,cpp}`、`src/session/timeline.h`、`src/session/timeline_gesture.cpp`、
`src/session/model_usage_cells.{h,cpp}`、`src/session/timeline_run.cpp`、
`src/session/timeline_dump_operator.cpp`、`tests/instrument_self_report.py`、
`tests/test_265_the_beat_keeps_its_state.cpp`、`docs/agents/instrument-self-report.md`，新增
`tests/test_319_the_evaluation_readings_land.py`、`tests/test_320_the_per_model_fk_column.py`。
求值与装配的行为一格没动：所有增量都落在计数器上（`world_writes` 那次 +1 在写世界矩阵之后，同一次写入
本来就有的那份字节一字未改）。

### 改判据的清单与理由

| 判据/读者 | 原来判什么 | 现在判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `tests/test_265_the_beat_keeps_its_state.cpp`（器械行） | KEEP 行 17 格，没有逐模型那一列 | 18 格，`fk=` 后面多 `fk_per_model=`；另多一个 `--project` | 既有 17 格的名字、次序、数一字未动，也没有一条断言被改；新增的是"同一个事实在逐模型那一维上的投影"与一条只能装两份模型的入口（原来的两支仍走 `--model/--motion`） |
| `tests/instrument_self_report.py`（行的唯一读者） | 只认 17 格，多一格少一格当场抛错 | 只认 18 格（名字与次序逐格对） | 不是弱化：它仍逐格判名字与次序，少一格照样红（下面的 RED-A 就是它红的原话）；单为这一格加，没有放宽任何其它行 |
| `docs/agents/instrument-self-report.md` | KEEP 的行形写着 `cells=14`（早就与实际的 17 漂开） | 改成 18 并写上 `fk_per_model` 的含义 | 那份文档自己规定"同一行多一格要在同一次改动里把行形改掉"；这次只是把它改对 |

- `tests/test_265_the_beat_stops_rebuilding_what_it_could_keep.py` 与
  `tests/test_266_the_counts_take_over_from_the_stopwatch.py` **没有改**：它们读的还是原来那些格（单模型样机，
  `fk` 的数与原来逐位相同）。
- `fk` 那一格的**含义**变了（判据没变）：它现在是逐模型那一列的和；单模型场景上与原来逐位相同，N 份模型的
  场景上从"FK 趟数"变成"模型数 × 趟数"。今天读 `fk` 的只有 test_265（单模型样机）与 test_176 的 BEAT 行
  （也是单模型），我核过这两处都不受影响，也都跑过（见验收读数）。
- 没有删任何判据。

### 反证那一枪的原始红输出

**RED-A（改前：这些格子与这一列都还不存在）**

`test_319` 的六条读数判据（产品还只报原来那几格）：

```
FAIL: test_a_model_without_rigid_bodies_still_writes_world_matrices_in_that_trip
AssertionError: the model without rigid bodies: a model_usage row carries None where this reading wants a whole number in 'after_physics_world_matrix_updates'
FAIL: test_the_per_model_world_cells_are_the_models_own_share
AssertionError: the two-model run: a model_usage row carries None where this reading wants a whole number in 'world_matrix_updates'
FAIL: test_the_ik_half_reads_its_pose_copies_and_its_samplers
AssertionError: the model-only graph: the report carries None where this reading wants a whole number in 'ik_half_pose_copies'
FAIL: test_the_internal_solver_reads_its_hierarchies_and_its_pose_copies
AssertionError: the controller graph: the report carries None where this reading wants a whole number in 'ik_half_pose_copies'
FAIL: test_the_summary_line_carries_the_same_cells (arm='still')
AssertionError: Lists differ: ["the arm 'still': the summary line carries no 'world_matrix_updates' cell ...
FAILED (failures=8, errors=2)
```

`test_320`：改前那一版器械不认 `--project`（那条参数是这一票才加的，它当场退出、stdout 一行也没有），
所以新判据在它上面连读数都拿不到：

```
ERROR: setUpClass (tests.test_320_the_per_model_fk_column.ThePerModelFkColumnTest)
AssertionError: the instrument printed nothing at all: this run has no reading to judge
ERROR: setUpClass (tests.test_320_the_per_model_fk_column.TheFreezeIsRedTest)
AssertionError: the instrument printed nothing at all: this run has no reading to judge
FAILED (errors=2)
```

同一支器械在改前（`--model/--motion` 那一支）打出来的那一行，与新读者对它的判决（这是"这一列确实不在"的原话）：

```
KEEP name=beats/opened frames=0 beats=0 runtime_builds=1 sampler_builds=1 fk=1 write_backs=1 after_physics=1
     pose_serial=1 skin_count=1 skinned_vertices=0 skin_containers=0 bone_matrix_rows=5 bone_matrix_bytes=320
     morph_weight_bytes=16 streams=1 batch=d8e89c91...a99274 cells=17
AssertionError: a KEEP line carries the cells ['name', ..., 'fk', 'write_backs', ...], this reader reads
                ['name', ..., 'fk', 'fk_per_model', 'write_backs', ...]: 'KEEP name=beats/opened ... cells=17'
```

**RED-B（产品级注入 `$MMDM_MODEL_FK_FROZEN=1`：把逐模型 FK 那一列冻成 0）**

产品自己的那一行（stderr，打开时一次）：

```
[WARN] $MMDM_MODEL_FK_FROZEN=1 is injected: every model reports 0 FK passes while the batch cell keeps
counting, so the per-model column cannot say which model paid. This is a TEST INJECTION (the counter-proof
of the per-model FK column), not a normal path.
```

同一份判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么）：

```
RED: the injected run: at 'beats/opened' the per-model FK column [0, 0] sums to 0 and the batch fk cell
     reads 2: the batch cell is the sum of the models' own passes, not a second count that can disagree
     with them
RED: the injected run: at 'walk/frame-3' the per-model FK column [0, 0] sums to 0 and the batch fk cell
     reads 8: ...
```

同一条判据在不注入时是绿的（`[T320] A: 2 model(s) -> [('beats/opened', [1, 1]), ...]`、
`[T320] B: at 'walk/frame-3' the column [4, 4] sums to 8 and fk reads 8`），所以红的不是判据本身。
两臂的其它格逐位相同：`[T320] F: 11 point(s) x 16 cell(s) identical, only fk_per_model differs` —— 注入只改这一列
读数，不改产品的任何一个字节（每一批的 `batch=` 摘要也在那 16 格里）。

另外三条"改答案里的值"的反证（`test_319`）：

```
[T319] F: a doctored reading: model 0 reports after_physics_world_matrix_updates=0, expected more than 0:
          this beat ran the trip after the physics write-back on every bone of the model, and nothing was
          written back (today that trip still walks the whole tree)
[T319] G: a doctored reading: the batch world_matrix_updates=24 and the per-model rows sum to 48: the batch
          cell is the sum of the rows, not a second count of the same thing
[T319] H: a doctored reading: the solver built 1 hierarchy/hierarchies and copied the whole pose 1 time(s),
          expected two copies per solve: today it hands the initial pose to the result twice
[T319] I: a doctored summary: the summary line says ik_half_pose_copies=999 and the report says 0: the two
          faces of one reading disagree
```

### 关键读数长什么样

摘要行（`single-leg-ik`，stable 剖面，`--scrub 0`；新列在 `edit_records=` 与 `asset_parses=` 之间）：

```
models=1 runtime_builds=1 sampler_builds=1 skins=0 runtime_builds_per_model=1 sampler_builds_per_model=1
skins_per_model=0 world_matrix_updates=12 after_physics_world_matrix_updates=6
world_matrix_updates_per_model=12 after_physics_world_matrix_updates_per_model=6
ik_half_pose_copies=0 ik_half_sampler_builds=0 internal_ik_hierarchy_builds=0 internal_ik_pose_copies=0
asset_parses=1 ...
```

报告 JSON 的那几段（同一跑）：

```
"model_usage": [{"index": 0, "runtime_builds": 1, "sampler_builds": 1, "skins": 0,
                 "world_matrix_updates": 12, "after_physics_world_matrix_updates": 6,
                 "edit_version": 1, "pose_serial": 1}]
"model_usage_totals": {"runtime_builds": 1, "sampler_builds": 1, "skins": 0,
                       "world_matrix_updates": 12, "after_physics_world_matrix_updates": 6}
"ik_half_pose_copies": 0, "ik_half_sampler_builds": 0,
"internal_ik_hierarchy_builds": 0, "internal_ik_pose_copies": 0
```

`test_319` 的四臂（原样行）：

```
[T319] A: bodies=0 world=12 after_physics=6 for one model (6 bone(s))
[T319] B: 2 model(s) -> [(12, 6), (12, 8)]
[T319] C: model-only graph: pose_copies=2 evaluations=2 samplers=0 hierarchies=0 internal=0
[T319] D: controller graph: pose_copies=16 samplers=48 hierarchies=1 internal=2
[T319] E: {'world_matrix_updates': 1128, 'after_physics_world_matrix_updates': 96, 'ik_half_pose_copies': 16,
           'ik_half_sampler_builds': 48, 'internal_ik_hierarchy_builds': 1, 'internal_ik_pose_copies': 2}
```

（B 的两份模型骨数不同：6 根那份 `12/6`，8 根那份 `12/8`，逐模型确实各报自己那一份。
D 的 48 = 16 帧 × 3 次控制器读；hierarchies=1 / internal=2 就是"只有那一帧控制器有键"。）

`test_320` 的两份模型工程（原样行）：

```
[T320] A: 2 model(s) -> [('beats/opened', [1, 1]), ('beats/beat-1', [1, 1]), ('beats/beat-2', [1, 1])]
[T320] B: at 'walk/frame-3' the column [4, 4] sums to 8 and fk reads 8
[T320] C: opened [1, 1] -> walk/frame-3 [4, 4]; beats/beat-3 [1, 1]
```

### 验收读数（这一趟真跑的）

- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] ...build/mmdm.exe`
  （`exe_sha256 = 615a7d9439f043406701edb8a6ff558e27a54f3e1090d5030d628c67269fbaa8`，全部测试都跑在这一枚上）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_319*|test_320*|test_265*'` ->
  `cases=26 passed=26 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T045332Z-pattern-j4.txt`）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_287*|test_288*|test_289*|test_111*|test_290*|test_292*|test_297*|test_172*|test_239*|test_266*|test_272*'`
  -> `cases=80 passed=80 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T045414Z-pattern-j4.txt`；这一片是读 dump 报告/摘要行与那支器械的既有判据）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_176*|test_313*'` ->
  `cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T045630Z-pattern-j4.txt`；test_176 读同一支器械的 BEAT 行与 `fk` 那一格）。
- `mise run lint` -> 无输出（干净）。
- 先红后绿走了一遍：把 `src/` 与器械那一份 `git stash` 掉、重建出改前产品，两个新模块红（上面 RED-A 的原话），
  `git stash pop` 重建之后转绿（上面那三行 counts）。

### 留了什么旧账与判不了什么

- **器械那一行的版本号没有加一**（还是 `version=1`）：加一格按 `docs/agents/instrument-self-report.md` 的
  "谁能长"应该换一版，但版本号是**所有**器械行共用的（`LINE_VERSION` 与每一支器械 exe 的 `INSTRUMENT` 行），
  改它要同时动别的票正在写的那几支器械。这一批里它是既有事实（上一批也从 14 格加到 17 格没有换版）。
  等这一批收尾时一并换版更省事；记在这里免得下一趟把它当成"没漂开"。
- **进程级计数**：`internal_ik_account()` 与 `controller_value_samplers()` 是进程累计（照 `model_parses()`
  那条现成的形状）；一趟 `timeline_dump` 里它们只属于这一趟，因为一个进程只跑一个入口。同一个进程里连着
  跑第二个入口时那两格会接着涨，这一票没有做"逐趟归零"。
- **IK 那两格是"这一半自己新建了几个采样器"，不是"采了几次样"**：同一个采样器采样两次只算一格。票 15 的
  "每个控制器每帧只采样一次"要另立一格（采样次数），不在这一票。
- **逐模型 FK 那一列不判顺序也不判并行**：多线程下谁先跑完不进判据（那一族由 test_313 与器械的开关看着）。
- **两模型工程里两份是同一份资产的两次实例**（test_320）：两份骨数一样，所以"和等于整批"抓得住"整批被抄了
  两遍"，抓不住"其中一份替另一份背了账"——后者要两份不同资产。test_319 的两模型那一臂用的是两份不同资产
  （`single-leg-ik` + `single-joint-pendulum`，12/6 对 12/8），世界矩阵那两格有那份分辨力；FK 那一列没有。
- **不判这些次数该不该有**：这一票一格行为都没改（"省掉"是 12/15/16 的事）。"世界矩阵更新次数"也分不出
  "从根走整棵树"与"从某个根只走子树"的代价差。
- **采样器那一族与票面的偏差**见"做了什么"第 3 条：model-only 图今天采样器是 0。这一票按现场判，
  票 15 的第一条（"只带 model 约束的图复制整份姿态次数为 0"）仍然成立，后半句（"新建采样器次数为 0"）在今天
  就已经是 0，那条臂对采样器这一格是空的。
- `model_usage` 那条**活会话**读数（`session_rows.cpp` 的 `model_usage` 算子）没有跟着多这两格：它答的是
  "重建"那一族（连 `skins` 都不在里面），这一票的六格只在 dump 那一面。要判活会话上的逐模型世界矩阵得给
  它另开一格，不在这一票。

## 主控改的票面一处（随 02 落地）

原第 3 条写着"只带 model 约束的图今天两格都非 0"。实现时摸清了现场：这一半只在 controller 来源的约束上读控制器值，
它自己那份采样器也只在"链末端本来就是 IK 骨"时才建，所以只带 model 约束的图上新建采样器今天就是 0，非 0 的只有
整份姿态复制。改判据跟着现场走：model 约束那一臂判"复制数 = 求值次数、采样器 0"，controller 图那一臂判两格都 > 0。
这不是给一条红让路——两格各自的读者、各自的反证都在 test_319 / test_320 里。
