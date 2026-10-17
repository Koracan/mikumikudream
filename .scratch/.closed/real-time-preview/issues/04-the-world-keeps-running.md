# 04: 实时预览下世界自己往下走（不追补、不可见就停、导出下必停）

**What to build:** 实时预览下世界**常驻**往下走：按节拍每 tick 推一帧的物理量，不推播放头；卡了就慢一点、**不追补**；窗口不可见就停；切到导出预览（或没有会话）必须停。播放、擦洗、撤销/重做都不再重置世界。

**Blocked by:** 01, 02

**Status:** done（2026-10-10，分支 rtp/04-world-keeps-running）

- [x] 静置一段时间（没人操作）：世界确实在走，而**帧号一个字不变**；导出预览下同样静置时**什么都不走**。
- [x] 一个循环：播放时推帧、实时下推世界；同一 tick 这两件事互斥（物理不会被走两次）。
- [x] 不读挂钟：落后现实时间就落后，落后的部分丢掉；步长绝不放大（步长的合法性仍然被拒绝那条守卫看着）。
- [x] 窗口不可见（最小化/隐藏）即停；重新可见后继续（世界时间落后一段，符合"不追补"）。
- [x] 切到导出预览时循环必停；没有会话或没有模型时没有循环。
- [x] 实时下播放、擦洗、撤销、重做都**不**重置世界。
- [x] 常驻那一笔耗时在相位读数里有**自己的名字**，不被记成"重放"；那两格计数与毫秒都能被点名读到。
- [x] 一条判据：常驻运行时"点名的读数"（视口指纹 / 移交计数）在变，而帧号与世界步数不需要变。

## 落在哪儿

- `src/gui/timeline.h/.cpp`：`TimelineSession::continue_the_world_one_beat()` 与
  `world_stands_on_the_cursor()`。那一拍走的是既有那条 `PhysicsStepper::continue_substeps`
  （**同一帧上多走 k 个 substeps**：不新开帧、不动世界帧号、不重置世界），走完把结果重新播出来
  （`SkeletonEvaluator::republish_after_physics`）—— 而 `frames_` 与 `fingerprint_frame()` 一个都不动，
  所以它**不是**一次重放、也不碰导出策略那三条判决。
- `src/eval/skeleton_evaluator.h/.cpp`：`republish_after_physics()`（物理刚写进姿态通道、画的人读的是
  `results()`，这一笔把那一份重新算出来；写回与收集那一半与 `evaluate()` 收尾共用同一处实现）。
- `src/gui/timeline.*`：**帧指纹那一笔算在哪一相上由调用方说** —— `fingerprint_frame()` 自己不再带计时器
  （从前它自己记在 `evaluation_replay` 那一相里，因为两条重放路径都紧跟重放），两个重放调用点各自套一层
  计时器（记账与从前逐字相同），而**常驻那一拍**在自己那一相里算一次并存下来（`beat_fingerprint_*`）：
  这一拍的"点名"（`ensure_evaluation_at` → `go_to`）**复用**那一份（一份指纹只认一次：用过 / 重算过 /
  世界真的动过的 `seek_world` 都把它清掉）。于是静置时那一拍一笔都不落在"重放"那一相上，而且每拍只哈希一遍。
- `src/gui/app_session.h/.cpp`：`resident_world_beat()`（这一格是实时预览、且有会话才走）与
  `resident_loop_wanted()`（外加"世界站在游标那一帧上"）。
- `src/gui/timeline_panel.h/.cpp`：**同一个 tick** 的两个分支 —— 没在播放 ⇒ 走常驻那一拍；在播放 ⇒ 推帧。
  `set_resident_beat()` 是那一台窗口挂上/摘掉这一拍的口子（挂上就起表，摘掉而没在播就停表）。
- `src/gui/shell.h/.cpp`：窗口那一侧只做三件事 —— 看得见才要（`isVisible() && !isMinimized()`）、
  把常驻那一拍交给时间轴、那一拍走完把世界交给视口（`hand_over_session_scene`，不碰 `cache_`：
  实时下 `cache_in_play` 照旧为假）。`showEvent` / `hideEvent` / `changeEvent(WindowStateChange)`
  之后重新同步。
- `src/gui/session_executor.cpp`：一条会话命令跑完（端口/控制台那条收尾）之后同步一次 —— 这就是
  "在控制端口那条路上点名实时预览，循环才开始走"的落点。
- `src/gui/phase_ledger.h/.cpp` + `src/control/control_port_declaration.h/.cpp` + `src/gui/control_port.cpp`：
  相位多一个名字 `real_time_world_advance`（**不是** `evaluation_replay`），声明表与散文一起改成七个。
- 器械（本票唯一一件，而且它自己点名）：`$MMDM_WINDOW_HIDDEN_MS=<n>` —— 窗口建好时读一次（上限 600000 ms），
  先把窗口隐藏 n 毫秒再显示回来，stderr 上一行 `[WARN] $MMDM_WINDOW_HIDDEN_MS=… is injected: … This is a
  TEST INJECTION …`。不设这个变量时零影响；它让"不可见即停"与"重新可见后接着走"落在**同一台窗口**上。
- `tests/test_114_the_world_keeps_running.py`（新，25 条）+ `tests/run_all_collect.py` 一行冷启预算（2 次）。
- `tests/test_102_command_phases.py`（PHASE_NAMES 与散文）与 `tests/test_109…` 里同一份名单跟着改成七个相位。

## 实测读数（机器：Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus）

一台**真显示**控制端口窗口（字节节拍 33 ms），夹具 `single-joint-pendulum.pmx/.vmd`：

| 读数 | 值 |
|---|---|
| 隐藏着的那一段（≈1.5 s，器械先把它藏起来） | 移交 `1 -> 1`、视口指纹 `(空) -> (空)`、`real_time_world_advance` calls `0` |
| 同一段里"推帧那一半"那个括号（一次请求：`set_frame(5)` + 点名外观） | `evaluation_replay` calls `4`、常驻 calls `0`、游标 `0 -> 5`、世界帧号 `5` |
| 重新可见后 ≈1.06 s（**静置一个括号**：括号里只有节拍） | 移交 `18 -> 39`、指纹变了、**帧号 0 与世界帧号 0 都不动**、`real_time_world_advance 26 次 / 2.74 ms`、`evaluation_replay 0 次`、`viewport_assembly 26 次`（一次移交 = 一次装配，一格不差；括号的"没有请求"由 `commands 11 -> 12` 钉住 —— 只多出收尾那次读数自己） |
| 切到导出预览后 ≈1.63 s | 移交 `40 -> 40`（一个都没动）、指纹不变 |
| 切回实时预览后 ≈0.87 s | 移交 `44 -> 61`（21 拍；"把停住那一段补回来"那种实现会给出约 45 拍 ⇒ 红） |
| 擦洗 / 编辑 / 撤销 / 重做之后 | 游标与世界帧号都是 `5`（不是 `-1`、不是起始帧） |
| 新建工程之后 ≈0.8 s（没有会话） | 移交 `106 -> 106`；修复后重新装载 ≈0.6 s ⇒ `112 -> 125`（19 拍） |
| 窗口探针（离屏）`play:5` | 帧 `0 -> 5`、那一帧 `stepper=1 advanced=1`、骨与世界两串 sha 都与帧 0 那份不同、`[TIMELINE] matched=1` |

本轮跑过的模块（每条都真跑，退出码 0）：`test_114`（25 条）、`test_102`（21 条）、`test_112`（22 条）、
`test_110`（7 条）、`test_28`、`test_62`（23 条）、`test_64`（23 条）、`test_66`（35 条）、`test_98`、
`test_107`、`test_103`、`test_61`（40 条）。全量快档是技术负责人的事，本票没跑。

## 复核退回的一条：常驻那一拍被记成了"重放"（已收口）

退回的读数（技术负责人自己起真显示窗口读的）：静置 0.8 s 里 `real_time_world_advance 6 -> 26`，而
`evaluation_replay 9 -> 29` —— 每一拍都在重放那一相上多记一笔，而那段时间里没有一次重放。

机制：窗口那一拍的第二半（点名 = 装配）走 `ensure_evaluation_at -> go_to`，而世界已经站在那一帧上时
`seek_world` 提前返回（那一笔不在重放相里），于是剩下唯一的重放相记账就是那次**帧指纹** —— 而
`fingerprint_frame()` 从前自己带 `PhaseTimer(EvaluationReplay)`，**嵌在常驻那一拍里也照记重放那一相**。

收口（两半都要）：

1. **帧指纹那一笔算在哪一相上由调用方说**：`fingerprint_frame()` 自己不带计时器；两条重放路径各自套一层
   `PhaseTimer(EvaluationReplay)`（记账与从前逐字相同 —— 导出那条路一个数都不变）；常驻那一拍在
   `Phase::RealTimeWorldAdvance` 里算一次并**存下来**（同一相里只套一层：嵌套两层会把"几次"数成两倍）。
2. **这一拍的点名复用那一份**，不再哈希第二遍：`go_to` 见"那一拍刚算过、世界此刻就站在这一帧上、手里那份
   没被作废"就直接用它（一份指纹只认一次）。

判据：`test_114` 里那一条从放宽的 `replay.calls <= resident.calls` 改成**严格**的"静置一个括号里
`evaluation_replay` 一格都不许动"，并先钉住那个括号真的没有请求（`commands` 两次读数之差 = 1）；
反证两份：把这一拍记成重放的那份读数（常驻 0 / 重放跟着节拍涨）必须红并点名"重放记了几笔"与"走了几步"，
以及常驻那一相整个缺席也必须红。

## 与票 07 的接缝（真窗口那几条判据的锚点）

常驻循环改变了"真窗口上点名读数"的语义：世界每按一次节拍就把自己交给窗口一次，于是
"窗口手里那一批字节 == 这一条 op 的结论那一批"这种比法在实时预览下不再成立。本票按票 07 的形状
给三条**必须静止**的既有判据重新锚定（缺省值不参与）：

- `tests/test_59_window_wiring.py`：「显示会话此刻的样子只有一处」那一条从"3"（一个定义 + 两个调用点）
  改成**点名的 4**（一个定义 + **三个**调用点：擦洗那条路 `sync_viewport_to_session` / 两条路都走的
  `show_the_session_now` / 实时预览那一拍的常驻推进 `resident_world_beat`）。没有放松：总数钉死 1 + 3、
  定义恰好一处、三个宿主函数**各点名一处**，而且"除了那三处与定义别处都没有"会在红臂里**点名**多出来的
  那一处落在哪个函数体里。补了两条反证：窗口里多出第四处调用 ⇒ 红并点名（整档被抓的正是这一格旧期望值 3）；
  三个调用点少一个 ⇒ 红并点名是哪个宿主函数。既有的两条反证（第二份判据 / 缺控制端口入口）与"那一串
  判据只许住在 shell.cpp"那半一个字都没动。`resident_world_beat` 那一处**不动**时间轴面板、也不刷那两个
  面板（游标没动）—— 理由写在它的注释里。
- `tests/test_110…`：装载（模型 + 动作）与 `set_preview('export')` 落在**同一条请求**里（一条请求是原子的，
  节拍器插不进中间）。声明必须跟在**最后一次装载**后面 —— 每一次装载都会把这一格翻回缺省。
- `tests/test_64…`：拾取与快门那几条判据显式声明 `--profile none`（"没有世界"那一档 ⇒ 没有常驻推进），
  拾取像素也从同一档里量（`gizmo_dump --profile none`），两边才是同一个点。
- `tests/test_15_packaged_acceptance_extended.py`（**全量档**，本票没跑）：它的
  `TheAgentDrivesThatWindowThroughTheShimTest.the_drive()` 驱动的是一台**真窗口**（缺省实时预览），而
  `test_the_bytes_that_window_hands_over_are_fingerprinted` 要的是"同一状态下两次快门逐字节相同"
  —— 与 `test_110` 那一条同形，所以它也要显式声明导出预览（在这条 t 上落成 `the_drive()` 里
  `open_motion` 之后那一条 `set_preview` 的会话命令）。它要打包才能跑，本票没有那一格。
- `tests/test_62…` / `tests/test_66…` 的真窗口那几条本来就跑在 `--profile none` 下（无世界），零改动；
  它们另一处红的是**票 02 漏更的名单数**：动作表 16 变 18（多出两条预览格子的动作），
  `test_61` / `test_62` / `test_66` 三处计数一处都没跟上 —— 本票顺手改齐（这不是本票买的东西）。

## §10 独立复核（tech lead，合并进 main 之后）

* **源码复核**：一个节拍器（`TimelinePanel::tick`）两个互斥分支 —— 播放中推帧、**没播放才轮到常驻那一拍**；
  装 / 卸常驻那一拍只有 `MainWindow::sync_resident_beat()` 一处（`isVisible() && !isMinimized()` 与
  "这一格是实时预览 + 世界站在游标那一帧上"两半合成一个答案，`showEvent` / `hideEvent` / `changeEvent` 都走它）；
  常驻那一拍 = `PhysicsStepper::continue_substeps`（同一帧、不重置、不经过导出策略那三条判定）+
  `SkeletonEvaluator::republish_after_physics`，不推播放头、不动世界帧号；它有自己的相位名
  `real_time_world_advance`（相位声明表与"六个 / 七个"的散文一起改对）。模式判断一个字都没进公共结构。
* **我自己写的探针**（不看车道的判据；真显示控制端口窗口，脚本留在
  `C:/Users/korac/.playground/real-time-preview-scratch/verify-04/probe_t04.py` 与 `probe_hidden.py`）：
  * 静置 0.8 s 没人操作：handovers 9 -> 31、`viewport.fingerprint` 在变、**`viewport.frame` 0 -> 0**、
    `real_time_world_advance` 8 -> 29、**`evaluation_replay` 3 -> 3（冻住）**；
  * `set_preview('export')` 之后静置 0.8 s：移交与常驻那一相一动不动；切回 real-time 接着走；
  * `$MMDM_WINDOW_HIDDEN_MS=6000` 那台：藏起来那一段常驻 calls 0 -> 0（移交也不动），窗口回来之后 80 拍，
    而"把藏起来那段补回来"会给约 182 拍 —— 停得住、回来接着走、**不追补**。
* **我自己跑过的判据**（车道工作树里）：`test_114` 25 OK、`test_107` 10 OK、`test_102` 6 OK、`test_59` 46 OK。
* **退回并收口的两条**：
  1. 常驻每一拍在 `evaluation_replay` 上多记一笔（我的探针量到静置 0.8 s：resident 6 -> 26 而 replay 9 -> 29，
     那段时间一次重放都没有）。收口 `cff1a9b`：帧指纹那一笔算在哪一相上**由调用方说**（`fingerprint_frame()`
     不再自带计时器），常驻那一拍在 `real_time_world_advance` 里算一次并存下来、点名（`go_to`）复用它
     —— 每拍只哈希一遍，而那一笔工时落在"这一拍走了多少"上；导出那条路的记账一个字没变。重跑同一探针 ⇒
     replay 3 -> 3。
  2. **整档抓到**：`test_59` 那条"显示会话只有一处"的结构判据数到 `shell.cpp` 里 4 处（期望 3）——
     第 4 处正是本票新加的 `resident_world_beat`。收口 `33e25f6` 把钉子改成**点名的 1 + 3**（定义恰好一处、
     三个调用点各自的宿主函数各一处、别处多一处要点名落在哪个函数体里），并补了两条反证；既有两条反证与
     "那一串判据只许住在 shell.cpp"那半一个字没动。我独立跑 `test_59` = 46 OK。
* **合并后 main 的快档**：**2275 passed / 0 failed / 0 skipped**（`20261010T132732Z-fast-j8.txt`）；
  与基线（`20261010T112303Z-fast-j8.txt`，2236）逐模块比过：138 个模块一个不少，
  只有 `test_113` 0 -> 12、`test_114` 0 -> 25、`test_59` 44 -> 46，**没有模块掉用例**。
  合并提交：`f69c364`（本票主体）+ `50069f9`（test_59 那条钉子）。
* **记下来的边（不挡合并）**：
  * test_61 / test_62 / test_66 的"动作表 16 -> 18"是票 02 漏更的名单数 —— 我在基线上独立复现过 `test_61` 红
    （`actions=18 != 16`），本票顺手改齐，不是本票买的东西。
  * `test_110` / `test_64` 的重新锚定是按票 07 的形状做的（显式声明导出预览 / `--profile none`），票 07 可以统一。
  * `tests/test_15_packaged_acceptance_extended.py`（全量档、要打包）里那条同形判据**还没重新锚定**：
    本票没改也没验证（票 07 的接缝，票面已经写明）。
  * 自检档两条红是**基线起**就红的（占位模块被逐条抵账：`test_run_all_tiers`；mmdm.exe 构建图有 `src/gui`
    而 `SOURCE_DIR_OWNERS` 没有 gui：`test_run_all_stale_guard`）。前一条会随着 114..119 各自落地而消失。
  * `test_92` 的 `TheKillCancelsTheCancellableLongWorkTest` 有既有的时序竞态（kill 落在烤完之后）：
    单跑绿、整档可能撞上 —— 与本票无关，撞上时重跑（本族合并后的整档这一次没撞上）。
