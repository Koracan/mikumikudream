# 13: republish 逐个模型问要不要重跑

**What to build:** 节拍之后的 republish 只对物理写回、手势、IK 碰到的模型重跑 FK；静态模型直接复用上一拍的结果。

**Blocked by:** 12

**Status:** resolved

- [ ] 两模型、静态那一份：节拍之后它的逐模型 FK 次数不涨（02 那一列）。
- [ ] 被碰到的模型照常涨，结果逐位相同（既有的轮次与逐位判据口径不变）。
- [ ] 逐模型列之和始终逐位等于全局那一格。
- [ ] 反证：退回"所有模型都重跑"（注入），第一条必红。

## 判不了什么

静态模型的形态权重若被别的路改（例如读值触发），这一格的变化不在本票判据里。并行开关关闭时不判线程数。


## Report

分支 `bp-eval`（基线 `cb9a2b21`），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

写回之后那一趟（`the_trip_after_the_write_back`）仍然对每一份模型都跑——12 已经把它收成脏子树，没有写回的
模型那一趟写的世界矩阵是 0。变的是它前面那一趟 FK：`SkeletonEvaluator::republish_after_physics` 现在逐模型问
"这一份要不要重跑 FK"，留下的模型一格也不碰（`fk_passes` 与 `world_matrix_updates` 都不涨）。

1. **入口**：`republish_after_physics(scene, frame, the_pose_moved, skin, skin_model)` 多一个参数，是调用方那一半
   的答案（逐模型一格，1 = 这一份的姿态不能从驻留状态里拿；这一列没带到的下标读作 1）。求值器自己那一半在
   `SkeletonEvaluator::the_fk_pass_has_to_run(index)`。

2. **"被碰到"的定义（验收 5）**：一份模型重跑 FK 当且仅当下面任意一条成立。

   - **物理写回**：这一拍的 pose channel 里，这份模型至少有一根骨带 `physics_driven`
     （`a_bone_of_this_model_was_written_back`）。写回只有一个入口，它只由动力刚体（mode physics /
     physics-and-bone）产生，kinematic 刚体与没有刚体的模型都不在内。
   - **物理余留**：这份模型的 state 里还有 `has_physics_world` 的骨（`carries_the_physics_pose`）。写回只写它
     驱动的那些骨，别的骨保持上一趟的值；一份还带着上一拍物理姿态的 state 不能当这一拍的起步
     （`recompute_local` 对那种骨直接返回，`evaluate_pass(true)` 的脏判定也把它当成"写回已经走过"），
     所以它必须重跑。
   - **手势**：这一拍有候选姿态点名它、而且读的是骨或形态那两半（`the_gesture_reaches_the_fk_pass`；
     控制器那一半由 IK 那一半读，不进 FK）；或者它的 state 上一次 FK 就是带着点名它的候选姿态建的
     （`Runtime::the_gesture_is_in_this_state`，在 `fk_pass_of` 里写）。后者管的是撤销那一次：候选姿态没了，
     而 state 里还留着它。
   - **IK**：这份模型有控制器 IK 图（`ik_graph_of(model) != nullptr`）。IK 那一半每一拍都往它的
     `results` 那一行里写；跳过 FK 会让写回之后那一趟的 `collect_one(compare=true)` 把那一行当成"姿态变了"，
     `pose_serial` 多跳一格，于是"结果逐位相同"就不再成立。
   - **编辑数据**：它自己的 `model_edit_versions_` 与驻留状态记下的那一份不同（`resident_model_edit_versions_`）；
     编辑没点名任何模型（merged 动了、逐模型都没动）时回答"每一份都动"。
   - **帧**：`evaluator.resident_frame() != frame` 时每一份都动（驻留状态采样的不是这一帧）。
   - **state 不是 FK 建出来的**：identity 换了、采样器换了、runtime 刚重建、或者这一帧是从帧缓存里放回来的
     （`hold_the_frame` 把那几行放回 `results_` 时把这一格清回 false）——它没有这一帧的骨，必须跑。

   票面点名的三种（物理写回 / 手势 / IK）是主体；另外四条不是新的牵连，而是"这一份的 state 还算不算这一拍的
   那一份"：少一条就会把一次编辑、一次候选姿态撤销、或者一次帧缓存命中之后的姿态留在旧的那一份上。
   **这一处与票面不同，请主控定**（票面写的是三种，实现需要七条；每一条的理由见上面各条的括号）。

3. **静态模型复用的是哪一份结果（验收 5 的第二半）**：它的 Runtime state、`results_[index]`、
   `before_write_back_[index]` 一个字节都不动，就是上一拍"写回之后那一趟"留下的那一份。这一份之所以能用，
   是因为那一趟对它本来就是空转：`apply_physics_pose` 找不到 `physics_driven` 的骨、12 之后
   `evaluate_pass(true)` 找不到脏根，两趟都不写世界矩阵（`after_physics_world_matrix_updates` 那一格是 0），
   也没有第二处改动它的 local / world / 形态权重。`before_write_back_` 因此也不再刷（它本来只是"这一拍 FK
   出来的那一份"，对静态模型两拍逐位相同）。

4. **调用方那一半**（`TimelineSession::the_models_whose_pose_moved(frame)`，`src/session/timeline_world.cpp`）：
   一、`resident_frame() != frame`；二、这份模型自己的编辑版本与驻留状态记下的不同；三、编辑没点名模型；
   四、`ik_graph_of(model) != nullptr`。两个调用点（`continue_the_world_one_beat()` 的慢路与
   `republish_the_frame()`）都传它。记下逐模型编辑版本的那一处仍是
   `the_resident_state_holds_this_edit_version()`（多一行 `resident_model_edit_versions_ = model_edit_versions_`），
   与它已经记的那两个版本是同一个时刻、同一个入口。

5. **内部算子** `physics_fast_path_probe`（`test_173` 的见证）传的是"每一份都重跑"：它比的是"整趟求值"与
   "快路"两条臂的两格 digest，第二条臂必须是整趟本来那一份。

6. **反证缝** `$MMDM_REPUBLISH_EVERY_MODEL=1`：`the_fk_pass_has_to_run` 一律返回 true（就是这个改动之前的样子），
   产品打开时自己往 stderr 打一行 `[WARN] ... TEST INJECTION ...`。它只改 `fk` 与 `fk_per_model` 两格。

7. **器械**（`tests/test_265_the_beat_keeps_its_state.cpp`）多第四段测点 `held/*`：一次拖动配上播放——每一拍
   之前候选姿态换过一份，于是 `same_frame_conditions()` 里"候选姿态未变"每一拍都不成立，每一拍走的都是慢路。
   既有三段（`beats/*`、`walk/*`、`drag/*`）一字未动，行形还是 18 格。

写下的注释（成组列出，理由）：

- `src/eval/skeleton_evaluator.h`：`republish_after_physics` 上那四句（那份逐模型列表的语义，含"缺项读作 1"
  ——读签名看不出来）；`the_fk_pass_has_to_run` 一句；`fk_passes_of` 上那半句改成"跑一份它碰到的模型"。
- `src/eval/skeleton_evaluator.cpp`：`Runtime` 那两格一句（它们是"要不要重跑"的输入，代码里只看得见赋值，
  看不见谁读）；`carries_the_physics_pose` 两句（为什么带着物理姿态的 state 不能复用）；`the_gesture_reaches_the_fk_pass`
  两句（为什么控制器那半不算）；`a_bone_of_this_model_was_written_back` 两句（什么叫"这一拍写回了这份模型"）；
  `the_fk_pass_has_to_run` 定义上三句（这一格答的是哪四件事）；`hold_the_frame` 里那两句（帧缓存放回来的
  那几行背后没有这一帧的骨）。
- `src/session/timeline.h`：`the_models_whose_pose_moved` 三句与 `resident_model_edit_versions_` 一句；
  `src/session/timeline.cpp`：把既有的那一句从"两个版本"改成"这些版本"（同一次改动里跟着改对）。

### 二、改判据的清单与理由

只有两处，都不是放宽任何断言：

| 文件 | 原来判什么 | 改成判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `tests/test_265_the_beat_keeps_its_state.cpp`（器械，不是判据） | 三种"这一拍"：`beats/*`、`walk/*`、`drag/*` | 多第四段 `held/*`（一次拖动配上播放，3 拍 + 撤手那一拍） | 新增测点，既有三段的名字、格数（`cells=18`）、次序与全部断言一字未动；`lines=` 自己跟着涨，读者按键取行不按位置读 |
| `tests/test_320_the_per_model_fk_column.py` | `INJECTIONS` 清掉本批别的注入 | 多一条 `MMDM_REPUBLISH_EVERY_MODEL` | 不是判据，是环境清理那张表：让外面的一个环境变量不能替这一跑做决定（12 做过同一件事） |

- **没有改任何既有断言，也没有删任何判据。** 既有逐位判据（`test_265` 的 PICTURE 摘要、`test_311`/`test_313`
  的字节与轮次、`test_176` 的同帧那一族、`test_173` 的两臂 digest、`test_322` 的逐帧 sha256）一字未改，都跑过。
- 新增 `tests/test_335_the_republish_asks_each_model.py`（4 条）与
  `tests/test_336_the_all_model_republish_is_red.py`（4 条）。

### 三、反证那一枪的原始红输出

**RED-A（改前的产品）**：把七个 `src/` 文件换回 `HEAD` 那一份、重建（改前的产品），两个新模块的原话：

    [RESULT] passed 4, failed 4, errored 0, skipped 0, unknown 0
    [FAIL] test_335...test_the_model_nothing_touched_does_not_pay_the_beat: the two-model run: at 'held/beat-3'
           the per-model FK column reads [4, 4], expected [4, 1]
    [FAIL] test_336...test_the_control_arm_passes_the_criterion: the control arm: at 'held/beat-3' the per-model
           FK column reads [4, 4], expected [4, 1]
    [FAIL] test_336...test_the_injection_changes_nothing_but_the_fk_cells: AssertionError: '4,4' == '4,4' : the
           two arms report the same per-model column: this arm never took the FK pass away
    [FAIL] test_336...test_the_product_says_the_injection_is_on: AssertionError: 'MMDM_REPUBLISH_EVERY_MODEL' not
           found in '' : the injected arm's stderr does not name MMDM_REPUBLISH_EVERY_MODEL at all: ''

（改前那一版上，两模型工程的 `held/*` 是 `1,1 / 2,2 / 3,3 / 4,4`；改后是 `1,1 / 2,1 / 3,1 / 4,1`。）

**RED-B（产品级注入 `$MMDM_REPUBLISH_EVERY_MODEL=1`）**，产品自己的那一行（stderr）：

    [WARN] $MMDM_REPUBLISH_EVERY_MODEL=1 is injected: the trip after the physics write-back runs the FK pass again
    for every model, the ones no write-back, no candidate pose and no IK touched included, so its per-model column
    cannot say which model paid. This is a TEST INJECTION (the counter-proof of the per-model FK pass), not a
    normal path.

同一条判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么）：

    [T336] C: injected opened [1, 1] -> held/beat-3 [4, 4] -> the injected arm: after 1 beat(s) the model without
    rigid bodies (scene index 1) reads 2 FK pass(es) and the opened point reads 1: no write-back, no candidate
    pose and no IK touched it, so that trip has nothing to compute for it (expected 1)

同一份判据在不注入那一臂上是绿的（`[T336] B: the control arm holds`），所以红的不是判据本身。
注入前后两臂的其它格逐位相同：

    [T336] D: 16 point(s) x 15 cell(s) identical, only fk/fk_per_model differ

（那 15 格里包含每一批的字节摘要 `batch`、`pose_serial`、`bone_matrix_rows`/`bone_matrix_bytes`、
`morph_weight_bytes`、`streams`、`skin_count`/`skinned_vertices`/`skin_containers`、`write_backs`、
`after_physics`——注入只改读数，不改一个字节。）

另有一条"改答案里的值"的反证（`test_335` 的 D 臂）：把静态那一份的列加 1，判据红并点名
`scene index 1`、`expected 1`、`reads 2`。

### 四、关键读数（这一趟真跑的）

两模型工程（`single-joint-pendulum.pmx` 4 骨 2 刚体 + `append-keys.pmx` 5 骨 0 刚体，产品自己存盘），
`--frame 0 --steps 3`，`timeline` 那一段是"一次拖动配上播放"：

改前 -> 改后（`fk_per_model`）：

    held/opened   1,1 -> 1,1
    held/beat-1   2,2 -> 2,1
    held/beat-2   3,3 -> 3,1
    held/beat-3   4,4 -> 4,1
    held/dropped  5,5 -> 5,1        （撤手那一拍：候选姿态没了，第 1 份要把它从 state 里抹掉，所以再跑一次）

同一跑的 `fk`（整批）：`2 / 3 / 4 / 5 / 6`（改后）对 `2 / 4 / 6 / 8 / 10`（改前），逐拍就是逐模型那一列的和。
同一跑的 `after_physics` 是 `1 / 2 / 3 / 4 / 5`——两臂相同：省掉的是 FK 那一趟，不是整条节拍。

判据自己的读数（原样行）：

    [T335] A: opened [1, 1] -> held/beat-3 [4, 1] (model 0 = single-joint-pendulum with the rigid bodies,
              model 1 = append-keys without)
    [T335] B: 16 point(s), every per-model column sums to its own fk cell
    [T335] C: walk/opened [1, 1] -> walk/frame-3 [4, 4]
    [T335] D: a doctored reading -> the doctored reading: after 3 beat(s) the model without rigid bodies
              (scene index 1) reads 2 FK pass(es) and the opened point reads 1: no write-back, no candidate pose
              and no IK touched it, so that trip has nothing to compute for it (expected 1)
    [T336] A: [WARN] $MMDM_REPUBLISH_EVERY_MODEL=1 is injected: ...
    [T336] B: the control arm holds: the model without rigid bodies does not pay the beat
    [T336] C: injected opened [1, 1] -> held/beat-3 [4, 4] -> ...
    [T336] D: 16 point(s) x 15 cell(s) identical, only fk/fk_per_model differ

`[T335] C` 是这一条判据的反空转那一半：换帧那一支上同一列对第 2 份照样涨（`1,1 -> 4,4`），所以
`[T335] A` 的"不涨"不是"这一列对它永远是 0"。`held/opened` 那一格 `1,1` 也说明它在节拍之前跑过。

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] ...\build\mmdm.exe`
  （`exe-sha256=2de094cd7e8fc1bfd43cd17d78f0266323f59790e0dd1280915775ea720429ab`）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_335*|test_336*'`
  -> `counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T102600Z-pattern-j4.txt`）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_335*|test_336*|test_265*|test_266*|test_320*|test_176*|test_319*|test_321*|test_322*|test_323*|test_311*|test_313*|test_173*|test_172*|test_111*|test_102*|test_109*|test_114*|test_126*|test_287*|test_288*|test_289*|test_290*|test_291*|test_292*|test_297*|test_239*|test_272*|test_30_*|test_45*|test_75*|test_77*'`
  （这一票动到的读数面的全部既有消费者：那支逐拍器械的两行、dump 的报告与摘要行、两条并行臂的字节与轮次、
  同帧那一族、两臂 digest、世界与相位那几条）
  -> `counts: cases=201 passed=201 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T102934Z-pattern-j4.txt`）。整档留在主检出跑。
- `mise run lint` -> 一句也不说（`src/` 与 `fixtures/specs/` 零命中）。七个 `src/` 文件跑过 clang-format
  （`mise exec -- clang-format -i`），没有一个字节因此变化（重建说"nothing was rebuilt"）。
- 先红后绿走了一遍：见第三节。改前那一枚读数在 `build/red13.log`（不在提交里）。

### 六、留了什么旧账、判不了什么、需要主控定的

- **票面与现场的一处偏差（请主控定）**："被碰到"实现成七条（物理写回、物理余留、手势、IK、编辑数据、帧、
  state 不是 FK 建出来的），票面点名的是三条。多出来的四条里，前两条是物理那一侧的同义（"这一拍写回了它"
  与"它的 state 里还留着上一拍的物理姿态"），后三条是"这份 state 还算不算这一拍的那一份"。只留票面那三条
  会把一次编辑、一次候选姿态撤销、或一次帧缓存命中之后的姿态留在旧的那一份上——那不是省，那是另一个答案。
- 静态模型复用的那一份里，`before_write_back_[index]` 也不再刷新（第三节第 3 条）。今天读它的两处
  （`app_session_edit`、`gizmo_session`）都在`ensure_evaluation_at` 之后读，那时它刚被整趟求值写过；
  没有判据钉着"跳过 FK 的那一拍里它是新的"。要判它，得给这一份加一格读数，不在本票。
- 不判"被碰到"的三种牵连各自的分量：`held/*` 那一段里第 1 份同时被物理与候选姿态碰到，读数分不开它们。
  分开它们要另立两条注入（只退物理那条、只退手势那条），收益不成比例。
- 不判"物理余留"那一条自己的臂：需要一份"上一拍被写回、这一拍的世界照样推进而它不再被写回"的样机
  （`end_frame` 每一拍都给所有动力刚体写回，所以仓里造不出这个现场）。这一条今天是安全余量，不是被碰到的
  主路——主路由 `held/*` 的"每一拍都被写回"那一臂与 `beats/*` 的空转那一臂守着。
- 不判 `the_models_whose_pose_moved` 的"编辑没点名模型"那一支：仓里没有一条判据在两模型工程上改一份模型的
  键再走一拍。今天它按"每一份都动"回答，是保守的那一侧。
- 不判帧缓存与这一条的交叉：`hold_the_frame` 之后驻留的 Runtime state 不是那一帧的（这是既有的形状，12 与 09
  各有一半），本票只把"那几行背后没有这一帧的骨"记在 `the_fk_pass_built_this_state` 上，让那一趟照旧整份重跑。
  谁把帧缓存做成"连 state 一起放回"，这一格该跟着改。
- 不判时长：这一票一格墙钟也没有；省下的时间不进任何判据（bench 那边才有）。
- 不判线程数：并行开关关掉与打开在这一条上是同一份读数；跳过若干份模型之后这一趟的 job 数会变，但没有判据
  钉 `model_jobs()`（`test_311` 读的是 `model_arms_test` 那一支，不走这条路）。
- 自检档没跑：这一票只新增了两支判据模块并给一支器械多了一段测点，没有动 runner、读数机器或钩子。


## 主控改的票面一处（随 13 落地）

原 What to build 写“只对物理写回、手势、IK 碰到的模型重跑 FK”，列了三种牵连。落地时实测需要七条，否则会把“一次编辑、一次撤销、或帧缓存命中之后的姿态”
留在旧的那一份上——那是另一个答案，不是省：

1. 物理写回；2. 手势当下点名；3. 模型带 controller-IK 图；4. state 里仍有物理余留（has_physics_world）；
5. 手势撤掉那一次（state 里还留着候选姿态）；6. 逐模型编辑版本动了（含“没点名模型的编辑”）；7. 留驻的 state 不是这一拍 FK 建出来的（帧不同、runtime 重建、帧缓存放回）。

七条里后四条是安全余量：它们守的是“不把另一个答案当成省”。它们各自的分量分不开，已写进票面的「判不了什么」。
