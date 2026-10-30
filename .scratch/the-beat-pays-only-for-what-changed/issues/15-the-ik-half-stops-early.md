# 15: IK 半边先数约束再动手

**What to build:** 先数 controller 来源的约束、为零直接返回；复用求值器自己的采样器；每个控制器每帧只采样一次，goal 与 pole 共用那份采样。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 只带 model 约束的图：复制整份姿态次数为 0、新建采样器次数为 0（02 那两格）。
- [ ] 带 controller 约束的图：每个控制器每帧采样恰好 1 次（今天 goal 被读两遍）。
- [ ] 语义不变：开关能不能关（`a_switch_can_be_off`）那一族的语义与 outcome、residual 读数逐字相同。
- [ ] 反证：把早退去掉（注入），第一条必红。

## 判不了什么

不判求解迭代的代价。采样器复用只在求值器与 IK 半边之间证明，跨模型不共享。

## Report

### 一、做了什么（逐条对验收点）

1. **先数约束再动手（第 1、4 条）**：`apply_controller_ik` 先把 `graph.constraints` 里 source=kController
   的条数数出来（`out.controller_sourced`，原来是在循环里一条一条加的，现在只有这一份来源），姿态的整份复制
   与后面所有控制器读都排在它之后：一个 controller 来源的约束都没有时，除了这两个数以外这一半什么都不做
   （不复制姿态、不采样、不建采样器）。反证缝 `$MMDM_IK_HALF_ALWAYS_COPIES=1`：先复制再数，就是改动前的
   样子；产品自己往 stderr 打一行 `[WARN] ... TEST INJECTION ...`（形状照 `src/eval/gesture_override.cpp`）。
2. **复用求值器自己的采样器（第 1、5 条）**：哪一份采样器 = 求值器按模型各留一份的那一个
   （`SkeletonEvaluator::samplers_`，键是模型下标 + 这份模型的骨架/动作身份 `MotionIdentity`）。新加的
   `SkeletonEvaluator::the_sampler_of_the_beat(i)` 是**只读**入口（不建、不换、不丢那一份 resident 状态），
   最新一拍求值这份模型用的就是它；IK 半边拿它读控制器值，也为"链末端是 IK 骨"那一族拿它采样。
   `read_controller_value` 多一个可选的借用采样器参数（`nullptr` = 调用方没有，仍为这一次读自己建一份，
   其它调用方一字未动）。**跨模型不共享**：采样器绑的是那一份模型自己的骨架与动作（骨/形态/轨道的地址与条数），
   两份模型的这些容器不同，一份采样器读不出另一份模型的值——所以共用只发生在"求值器这一拍给这份模型采过的那
   一份"与"IK 半边这一帧"之间，同一帧同一份模型。
3. **每个控制器每帧采一次（第 2 条）**：`TheFrameControllers`（`ik_apply.cpp` 的匿名命名空间）按控制器
   名字缓存这一帧的读数：同一条约束的 goal 与 pole 共用一份，多条约束点同一个控制器也只采一次。新读数一格
   `IkApplyReadings::controller_samples`（这一半采了几次样 = 缓存里有几个名字），会话累进
   `IkHalfTotals::controller_samples`，dump 报 `ik_half_controller_samples`（报告 JSON 与摘要行各一处）。
   采样器那一格 `ik_half_sampler_builds` 现在是 0：这一半只在"调用方没有采样器可借"时才建（那个分支今天
   走不到，读数会说出来）。
4. **语义不变（第 3 条）**：索解、写回、开关判定、`outcome` / `residual` / `end` / `goal` 的算法一格没改；
   改动只在于"读到的那一份值从哪来"。`a_switch_can_be_off` 那一族由 test_348 逐条钉住（见第三节：它在改动
   前的产品上就已经是绿的，改动后仍旧绿）。
5. `controller_value_samplers()` 这个进程级计数这票之后没有读者了（唯一读它的是 IK 半边的差），按"一处事实、
   一处来源"删掉：声明、实现、原子量与自增各一处。`read_controller_value` 的骨型分支不再计数。

改动文件：`src/eval/ik_apply.{h,cpp}`、`src/eval/motion_edit.{h,cpp}`、`src/eval/skeleton_evaluator.h`、
`src/session/timeline.h`、`src/session/timeline_gesture.cpp`、`src/session/timeline_run.cpp`、
`src/session/timeline_dump_operator.cpp`、`tests/test_319_the_evaluation_readings_land.py`，新增
`tests/test_347_the_ik_half_counts_first.py`、`tests/test_348_the_switch_still_decides.py`。

### 二、改判据的清单与理由

| 判据/读者 | 原来判什么 | 现在判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `test_319` 的 C 臂（只带 model 约束的图） | 整份姿态复制数 = 求值次数（改前 2 = 2），采样器 0 | 整份姿态复制数 = 0（仍旧要求采样器 0，并把"这一格改前就已经是 0"写进判词） | 这一格是**上界收紧**（从"每帧一份"改成"一份都不许"），不是放宽：同一条判据仍然读同一个格、同一个臂，只是期望值跟着票面从非 0 变成 0。红的原话见第三节 RED-A |
| `test_319` 的 D 臂（带 controller 约束的图） | 采样器数 > 0（改前 48），整份姿态 = 求值次数 | 采样器数 = 0（这一半借求值器那一份），整份姿态 = 求值次数不变 | 采样器那一格是这一票的成果本身（48 → 0）：留 "> 0" 等于留着一条会红在本票产品上的判据。姿态那一半一字未动，它仍钉着"解算器要的那一份姿态照付" |
| 同上（docstring） | 二、三两条的散文说的是改前的两格 | 写清"两格都是 0"的由来与"采样器改前就是 0 是起点"，并把"采了几次样"指到新格 `ik_half_controller_samples` 与它的读者 test_347 | 散文跟着判据走；判据只判事实，这里改的是它对射程的说明 |

- 没有删任何判据；`test_02` 的 Report 里"进程级计数 `controller_value_samplers()`"那一条旧账随这次删除失效
  （那个计数不再存在）。
- `tests/test_265*`、`test_320`、`test_176` 读的是器械行，不读 dump 的这几格，一字未动（都跑过，见第五节）。

### 三、反证那一枪的原始红输出

**RED-A（改前的产品，`exe-sha256=f6f2e350e94e300eb74fc21d6c39c8bc720bbdbd6df674d50c2838254c2f54a5`）**

`test_319`（改过的两条臂在旧产品上红，红的正是本票要改的那两个数）：

```
FAIL: test_the_ik_half_reads_its_pose_copies_and_its_samplers
AssertionError: the model-only graph: the IK half copied the whole pose 2 time(s) on a graph whose constraints all
come from the model, expected 0: it counts the controller-sourced constraints before it copies anything
FAIL: test_the_internal_solver_reads_its_hierarchies_and_its_pose_copies
AssertionError: the controller graph: a graph with a controller-sourced constraint reports
ik_half_sampler_builds=48, expected 0: this half samples the model through the sampler the evaluator already
samples it with
```

`test_347`：改前产品没有 `ik_half_controller_samples` 这一格、也没有那条注入：

```
FAIL: test_a_graph_of_model_constraints_copies_nothing
AssertionError: Lists differ: ['the model-only graph: the IK half copied[280 chars]es'"] != []
  'the model-only graph: the IK half copied the whole pose 2 time(s) on a graph whose constraints all come from the
   model, expected 0: it copies before it has counted a single controller-sourced constraint'
  'the model-only graph: the report carries None where this reading wants a whole number in
   'ik_half_controller_samples''
FAIL: test_one_sample_per_controller_per_frame
AssertionError: Lists differ: ["the controller graph: the report carries[245 chars]ith'] != []
  "the controller graph: the report carries None where this reading wants a whole number in
   'ik_half_controller_samples'"
  'the controller graph: the IK half built 48 sampler(s) to read a controller, expected 0: it samples this model
   through the sampler the evaluator already samples it with'
FAIL: test_the_injection_says_what_it_is
AssertionError: 'TEST INJECTION' not found in '' : the injected run printed no '[WARN] ... TEST INJECTION ...' line
FAIL: test_the_summary_line_carries_the_same_cells (arm='model-only')
AssertionError: the arm 'model-only': the summary line carries no 'ik_half_controller_samples' cell
FAIL: test_the_summary_line_carries_the_same_cells (arm='controller')
AssertionError: the arm 'controller': the summary line carries no 'ik_half_controller_samples' cell
```

同一趟里 `test_348`（开关那一族）在**改前的产品上就已经 5/5 绿**：这一票没有改那族语义，这一条是"语义不变"
在判据面上的证据（读数见第四节 A/B）。

**RED-B（产品级注入 `$MMDM_IK_HALF_ALWAYS_COPIES=1`，改后的产品）**：产品自己的那一行（stderr）：

```
[WARN] $MMDM_IK_HALF_ALWAYS_COPIES=1 is injected: the IK half copies the whole pose before it has counted a
controller-sourced constraint, so a graph whose constraints all come from the model pays a copy it never needed.
This is a TEST INJECTION (the counter-proof of the early return), not a normal path.
```

同一条判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么）：

```
[T347] D: the injected run: the IK half copied the whole pose 2 time(s) on a graph whose constraints all come from
         the model, expected 0: it copies before it has counted a single controller-sourced constraint
```

两臂逐位相同（只差那一格）：`[T347] E: 2 frame(s) byte-identical; 82 cell(s) identical but ik_half_pose_copies
(0 vs 2)`，以及解算那一臂的 outcome / residual / 姿态（同一帧、同一张图，注入与不注入两趟）：

```
[T347] F: outcome='stalled' residual=0.669999957 solved=1 pose=e90f0b8019fb84e7 on both arms
```

另外一条"改答案里的值"的反证：`[T347] G: a doctored reading: the IK half sampled controller values 32 time(s)
over 16 evaluated frame(s), expected at most one per frame`。

### 四、关键读数（这一趟真跑的）

同一份样机（`single-leg-ik.pmx`）、同一张图、同一串帧（`--scrub`），改前 / 改后：

| 臂 | `ik_half_pose_copies` | `ik_half_sampler_builds` | `ik_half_controller_samples` |
| --- | --- | --- | --- |
| 只带 model 约束的图（帧 0,1） | 2 → **0** | 0 → 0（**起点**：这条路不为控制器读一次值） | 无这一格 → **0** |
| 带 controller 约束的图（帧 0..15；goal 与 pole 点同一个骨型控制器） | 16 → 16 | 48 → **0** | 无这一格 → **16**（= 16 帧，每帧一次；改前是每帧三次） |

改前那 48 = 16 帧 × 3 次读（goal 的"有没有键"一次、goal 的位置一次、pole 的位置一次），每次读都现建一份
采样器；改后 16 = 16 帧 × 1 个控制器名字。证据说这 0 不是"什么都没干"：`ik_half_controller_samples ==
evaluations` 且 `pose_copies > 0`（test_347 B）。

摘要行（`timeline dump` 那一行，新格在 `ik_half_sampler_builds=` 后面）：

```
... ik_half_pose_copies=16 ik_half_sampler_builds=0 ik_half_controller_samples=16 internal_ik_hierarchy_builds=1 ...
```

开关那一族（test_348，帧 0，末端是 `左足ＩＫ` 那根 IK 骨，链是根骨）：

```
[T348] A: switch on: solved=1 switched_off=0 outcome='converged' residual=0
[T348] B: switch off: solved=0 switched_off=1 applied=False
[T348] C: pose=e90f0b8019fb84e7 (on, with and without the graph), e90f0b8019fb84e7 (off)
[T348] D: hierarchies on=1 off=0
```

### 五、验收读数（这一趟真跑的，命令与原样的行）

- 开工前 `git merge main` 一次（4e632dbd 之后继续）；交付前按主控要求再快进一次到 `4bc94c96`（19 与 05
  两个 Ticket 的提交，见第六节）。
- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] ...build/mmdm.exe`，
  `exe_sha256 = 753f8e5f52cac1f04a3a66b3e8e191fba69fbf13348f04483aed1bebb75db126`（下面全部测试都跑在这一枚上）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_347*|test_348*|test_319*|test_320*|test_287*|test_288*|test_289*|test_301*|test_321*|test_324*'`
  -> `passed 62, failed 0, errored 0, skipped 0, unknown 0 => green`
  （`build/test-results/20261030T115648Z-pattern-j4.txt`；这一片是读 dump 报告 / 摘要行 / 器械行的既有消费者）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_237*|test_240*|test_241*|test_242*|test_243*|test_244*|test_245*|test_193*|test_37*|test_42*|test_30*|test_28*|test_10*|test_19*'`
  -> `passed 467, failed 0, errored 0, skipped 0, unknown 0 => green`
  （`build/test-results/20261030T120054Z-pattern-j4.txt`；既有 IK 判据一支未改，全绿）。
- `mise run lint` -> 无输出（干净）。
- 先红后绿走过一遍：把 `src/` 那 9 份 `git stash` 掉、重建出改前产品，上面两条 `test_319` 臂与 `test_347`
  的六条红（第三节 RED-A），`git stash pop` 重建之后转绿（上面的 counts）。

### 六、留了什么旧账、判不了什么、需要主控定的

- **`src/eval/motion_edit.cpp` 在改动前就已经 1505 行**（超过 1500 的上限，不是这一票造的）。这一票净 +1 行
  （借采样器的那个分叉 +5、删掉进程级计数 −4）到 1506 行。按概念拆它（例如把"控制器值"那一簇搬到新文件）
  是另一件改动，我没有在票里做——要不要现在做，请主控定。
- **"零"那一臂判不出"这一半被调用过"**：一张只带 model 约束的图上，0 也可以来自"会话根本没调这一半"。
  两种写法在这一半的账上都是 0，而这一票要的就是这个 0（test_347 的 docstring 已写）。
- **采样那一格是上界**：判的是"每帧每个控制器至多一次"（比较基准是产品自己的 `evaluations`），不是"每帧
  非采不可"。一份同样正确的实现可以在没有键的帧上不采样，那只会让这一条更松；"有值时确实采到了"由
  `samples > 0` 与 test_348 的 solved/outcome 覆盖。
- **不判跨模型共享**：这一半借的是求值器按模型各留一份的采样器；两模型工程上"各借各的"没有判据（那需要在
  两份模型各自的图上读同一格，本票的读者只有单模型臂）。
- **不判求解迭代的代价**（票面已写）：内部 IK 的层级与整份复制两格这一票一字未动。
- **两条 dump 不是逐字节可比的文档**：报告 `log` 里有一行"`parsed in 0.168600 ms`"（墙钟），所以注入两臂的
  逐位比对把那一段日志与 `ik_half_pose_copies` 那一格一起排除在外（82 格其余全同）。这是既有产品面的旧账，
  不是这一票造的。
- **`a_switch_can_be_off` 那一族的样机限制**：`single-leg-ik` 上唯一带键的控制器就是那根 IK 骨自己，所以
  末端 = 目标时 `residual` 恰好是 0（资产自己回答这个 0 是对的）。"目标挪开之后解到什么"这一半没有判据，
  要另造样机（写进 test_348 的判不了什么）。
- **交付前多合了一次 main**：主控要求把 19 与 05 合进来（`4e632dbd..4bc94c96`）。这次合并没有碰这一票改的
  任何一行（它动的是 `timeline.cpp` / `timeline_digest.cpp` / `bone_overlay*` / `render*` / 新增测试）；
  合并之后重建、重跑了上面两条 pattern 片与 lint，读数就是第五节那两次。
