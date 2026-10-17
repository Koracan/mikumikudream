# 01: 世界怎么推进是一套公共结构，两条预览平等站在上面

**What to build:** 把"世界怎么推进"从物理层里抽出来，成为两条预览**平等依赖**的一套公共结构；"什么时候重建"不再由物理层从一个参数推出来，而是由策略**显式请求**。做完之后：公共结构里读不到任何模式的名字与取值；导出预览那条路的行为（含它的三条重建判定）一个字都不变；实时那条路已经有一条明确的"在同一帧上续走"的口，而不是靠"再求值一次"（那会把世界重置掉）。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 公共结构只提供：建世界 / 重置 / 走子步 / 预滚 / 报告 + 世界帧号那一格。
- [x] 三条重建判定（帧号倒回 / 世界水印变 / 同一帧重跑）仍旧生效，且各有一条判据，行为与改动前逐位相同。
- [x] "要不要重建"由策略显式请求；物理层不再接受任何模式参数、不再自己判模式。
- [x] 公共结构里不出现模式的名字与取值（一条文本判据钉住，照本仓既有的"对源文本下判据"先例）。
- [x] 导出预览的读数与这一族之前那份基线二进制**逐条相同**（真资产、同一份命令脚本）。
- [x] "世界的起点"这个名字与它的两个取值保留，"从名字到策略"的映射仍然只有一处。

## 落地形状（给下一条车道）

* **公共结构** = `src/core/physics_stepper.h` 的 `PhysicsStepper`：`build_world` / `request_rebuild` /
  `reset_world` / `preroll` / `begin_frame` + `substep` + `end_frame`（这三件是一帧的推进）/ `continue_substeps`
  + `report` / `readings`。里面**没有** `WorldStartPoint`（搬到了 `src/gui/timeline.h`）。
* **三条重建判定**只在 `src/gui/timeline.cpp` 的 `ExportWorldPolicy::rebuild_reason` 里，判定读
  `PhysicsWorldReadings`（世界帧号 / 步数 / 建库水印），判完 `request_rebuild()` **显式请求**；
  请求是**延期**的——在下一帧 `begin_frame` 执行（世界的种子是那一帧发布的姿态，早一步读到的还是上一帧的）。
* **续走那一口**：`continue_substeps(scene, k, dt)` 在世界已经在的那一帧上再走 k 个子步，不重置、不换帧。
  今天**没有生产调用方**（常驻循环是票 03/04 的事），判据由 `physics_probe --continue_substeps` 这条缝给。
* **新读数**：timeline_dump 每条 request 多一格 `world_rebuild_reason`（none / frame-rewound /
  world-inputs-changed / same-frame-rerun），日志里也多一行 "the physics world was rebuilt at frame N (reason)"。
* **三条判据的开关**（产品代码里，照 no_ground_red_arm 的先例）：
  `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT=frame-rewound|world-inputs-changed|same-frame-rerun`（关掉指定那一条）、
  `$MMDM_TIMELINE_INJECT_WORLD_INPUT=gravity|profile-identity` + `$MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME=N`
  （在导出这条路上造出一次"世界输入换了"）、`$MMDM_PHYSICS_CONTINUE_RESETS=1`（把续走那一口退化成重置+重放）。
* **搬走的判据**：test_77 的 `TheRebuildRuleIsWrittenOnTheWorldInputsTest`（形状那一半）搬到了
  `tests/test_111_one_world_machinery_two_policies.py` 并对准 `src/gui/timeline.cpp`；test_77 留行为那一半。
  test_78 的 "注入不改记账" 那条现在按驱动器自己的账判（`stepper_steps` 是**世界**的账，注入多走一步它就多一）。
  test_80 的物理模块表把 test_111 记进 `NOT_PHYSICS_JUDGEMENT`（它判导出读数，physics_probe 那一臂用合成场景）。

## 实测读数（都是这一族要在机上重量的数）

* 快档：`mise run test`，2211 passed / 0 failed / 0 skipped（结果文件 `build/test-results/20261010T102351Z-fast-j8.txt`）。
* 268 条命令收尾对照（`tools/per_command_baseline.py --once`，同机同时段， awake machine）：

| 臂 | 二进制 | wall_s | duration_ms | ok/exit_code | state.commands | state.undo_depth |
|---|---|---|---|---|---|---|
| 基线（族前） | pre-pcc-mmdm_gui.exe | 202.328 | 202263 | true / 0 | 273 | **127** |
| 当前（本分支） | build/mmdm_gui.exe | 148.083 | 147956 | true / 0 | 273 | **131** |

  逐格对账：`surface / has_window / has_session / has_model / has_motion / model_path / motion_path /
  model_name / frame / start_frame / end_frame / selected_bone / selected_bone_name / bones / commands /
  from_project / project_path / profile / substeps / step_seconds / physics` **全部相同**；`ok / refused /
  exit_code / traceback / refusal` 全部相同。两处已知差：
  1. `undo_depth` 127 → 131：**上一族（per-command-cost）已经裁决过的那一条**（report §5.2：SelectBone 从前
     会把显示帧挪回装载帧，编辑于是落进帧 0）。本族没碰撤销栈，这个差是继承来的，不是新差异。
  2. `world_frame`：当前臂多出来的**新格子**（上一族落的"世界帧号如实报出"），基线二进制没有它是应该的。
  3. `queue.waited_ms` 0 → 64：端口线程自己记的等待，随负载动，不是语义读数。
* 三条判定的读数（一次真跑，真资产 miku + lamb-long，`tests/test_111...` 的 `[T111]` 行）：
  * 帧号倒回：export `--scrub 40,3` ⇒ `world_rebuild_reason[1]='frame-rewound'`、`rewinds=1`、
    `evaluations_delta=4`、末帧指纹 `309217421f660c05…` 与直接 `--scrub 3` **逐位相同**；real-time 同一条命令
    ⇒ 理由全 `none`、`rewinds=0`、`evaluations_delta=1`、指纹不同。反证（只关这一条）⇒ 理由全 `none`、
    `rewinds=0`、末帧指纹与直接擦**不同**。
  * 世界输入换了：`--play 0-20` + 第 8 帧注入重力 ⇒ 第 8 帧理由 `world-inputs-changed`，第 0..7 帧与不给缝的
    对照臂**逐位相同**，第 8..20 帧**都不同**（注入只从那一帧起生效，且只重建一次）；`mode=none` 那一跑与
    对照臂逐位相同。反证（只关这一条）⇒ 第 8 帧理由 `none`，且整条曲线与对照臂逐位相同（输入换了而世界没换）。
  * 同一帧重跑：三条臂（real-time / export / export 起始帧=20）编辑之后，real-time 与"起始帧=20"那一臂
    `644cc93b95f04c55` **逐位相同**，与 export 臂 `21fe17e11d508a53` 不同。反证（只关这一条）⇒ `5fd8974bac324a0b`，
    与"起始帧=20"那一臂不同。
* 续走那一口：`physics_probe --frames 5 --substeps 2 --continue_substeps 3` ⇒ `world_frame=4`（一格不动）、
  `steps_delta=3`（恰好 k）、`stepper_steps=233`（= 预滚 220 + 可见帧 10 + k 3）、`world_rewound=0`。
  反证（`$MMDM_PHYSICS_CONTINUE_RESETS=1`）⇒ `world_frame=-1`、`steps_delta=-7`、`stepper_steps=223`（预滚重跑）。

## 收尾验收时看到的、与本票无关的环境抖动（如实点名）

整跑里 `test_28_gui_screenshot` / `test_33_write_back` / `test_87_gui_entries` / `test_82_i18n_catalog` /
`test_16/17/18` 先后出现过 "QRhiWidget: No QRhi"、"连接被积极拒绝"、`rc=1` 空输出这类**窗口启动失败**，
每次落在不同模块、单跑必绿（本票据机时 `mise run test` 有 2211 passed / 0 failed 的干净一跑，结果文件
`build/test-results/20261010T102351Z-fast-j8.txt`）。它们是 GPU/进程创建争用，不碰产物字节、不碰读数。

## §10 独立复核（tech lead，在合并后的 main 上/车道工作树里）

* **源码复核**：公共结构只剩建世界 / 重置 / 走子步 / 预滚 / 报告 + 世界帧号那一格；`WorldStartPoint`
  与三条重建判定都不在里面（在合并后的树上自己 grep 过：`src/core/physics_stepper.h` 与
  `src/physics/*` 里没有模式名、没有模式值）。三条判定在 `ExportWorldPolicy::rebuild_reason`，
  与改动前的三个布尔逐条等价（`world_frame < 0` ⇔ 旧的 `!has_last_frame`；`starts_over() &&
  target < world_frame` ⇔ 旧的 `world_start_ == StartFrame` 那一条；另两条无条件，同旧）。
* **`test_111` 在车道工作树里自己跑过**：20 passed / 0 failed。
* **我自己重跑了两臂 268 条命令**（`tools/per_command_baseline.py --once`，真资产 miku + lamb-long，
  同一份脚本 sha256 `3fa16fac…`；基线臂 = 抢救出来的 `pre-pcc-mmdm_gui.exe`）：两台二进制
  （wall 180.0 s / 148.1 s 同机压下）的**每一个可比格子相同**——`ok/refused/exit_code/refusal/
  traceback`、`state` 除下面三条外的全部 23 格、两条 setup 的 ok/refused/text。三条差都已裁决：
  `undo_depth/undo_cursor` 127→131（上一族 §5.2 的裁决，继承而非新差异）、`world_frame`
  （上一族新加的那一格，基线二进制没有）、`phases_*`（基线二进制上没有这个 op，它按设计拒绝）。
  我的原始输出与比较脚本：`C:/Users/korac/.playground/real-time-preview-scratch/verify-01/`。
* **合并后 main 的快档**：2236 passed / 0 failed / 0 errored / 0 skipped
  （`build/test-results/20261010T112303Z-fast-j8.txt`）。中间一跑 `test_98_mcp_can_act` 红过一次，
  是本票票面记过的窗口启动争用那一类；单跑 33/33 绿，重跑整档干净。