# 03: 画出去那半有个名字，每拍无名的钱看得见

**What to build:** 相位账加一格 **`viewport_beat_present`**（常驻那一拍里“交给窗口 + 画出去”那半），端口声明的 `meaning` 与生成的端口文档一起改；目的是把每拍剩下的无名开销点名（真资产上的最新读数与无名那一格的大小见票 01 的「收尾后重量」一节；那一页只要一处来源）。

**Blocked by:** 01

**Status:** landed（收尾：main `72fc977`；每条的验收帐见 Comments）

- [x] 新相名出现在按需读数里，有 `calls` 与 `ms` 两格；相名与端口声明、生成的端口文档逐字一致（生成物重跑一次并核对）。
- [x] 真资产上跑一段括号，报出四相 ms 之和、每拍进程 CPU、以及**无名那一段**的大小（改前改后对照）。
- [x] 反证：把新相位那一段记成 0 ⇒ 无名那一段会重新出现（读数的形状必须能看见这件事），并点名判的是什么。
- [x] 既有按相名取值的判据照旧绿；**相名一个都不许改名**。

## Comments

- 落地：分支 `feat/pr-03-the-beat-present-half-gets-a-name`（`6f35121`，父 = main `9ac9084`，fast-forward 进 main）。改动面 11 个文件、+239/−35：`src/gui/phase_ledger.{h,cpp}`、`src/gui/shell.cpp`、`src/gui/viewport.{h,cpp}`、`src/control/control_port_declaration.{h,cpp}`、`src/gui/control_port.cpp`、`benchmarks/session_command_cost.py`、`tests/test_102_command_phases.py`、`tests/test_109_*.py`。
- **新那一格只加不改**：`viewport_beat_present` 排在 `real_time_world_advance` 之后，既有七个名字与顺序一个字未动（`test_102` 按名字取值照旧绿）。
- **两处计时点都在它真的发生的地方**（一拍两次 calls、毫秒是两段之和；两段都与 `viewport_assembly` 不重叠）：①"交给窗口"那半在 `MainWindow::resident_world_beat`（`arm_beat_present()` + `PhaseTimer` 包住 `hand_over_session_scene`）；②"画出去"那半在 `Viewport::render`（被 arm 的那一次 render 整段计时；RHI 没起来 / 什么都没画出去就**不记**）。这是一处**设计裁决**（我判的）："画出去"发生在后面那个事件循环回合里，拿一次空的 `update()` 冒充就不算点名；两段共用一个名字，`calls` 因此是一拍两次、`ms` 是两段之和 —— 声明里那一行 meaning 逐字写清了这件事（"two timed sections per beat, one total in milliseconds"）。
- **声明与生成的端口文档**：`op=phases` 那条 summary 把相位清单补齐、"七个"→"八个"；`control_port_prose.md` 与生成文档都由出口渲染（`control_port_doc_problems = []`，文档 == 包内二进制的渲染）。我复核过包内生成文档那一行（`build/dist/stage/MikuMikuDream-0.1.0-win64-portable/docs/CONTROL-PORT.md:191` 逐字含 `viewport_beat_present`）。
- **真资产读数（T03 自己量，两个二进制各 3 跑 x 3 x 6 s = 九条括号，机器干净）**：
  * 改后（`ee6c25c9…`）池化：`viewport_beat_present` calls = **2 x 拍数**（364/182、366/183、362/181 … 逐条都是两倍）、**0.729 ms/拍**（单条 0.595~0.881）；有名各相之和 4.579 = 工作（resident+assembly）3.850 + 这一格；每拍进程 CPU 6.898；**无名那一段 2.320 ms/拍**。
  * 改前（main 的 `203a43ae…`，同机器同器械九条）：工作 4.079 / 每拍进程 CPU 6.347 / 无名 2.268（那一支没有这一格，`named == work`）。
  * **与票 01 的锚对照**：`2.320 + 0.729 = 3.049` ≈ 票 01「收尾后重量」池化的无名 `3.06`（工作 4.202 / CPU 7.263）⇒ **那一笔钱是被点了名，不是变小**。
- **一处诚实的"没做到"**：票面要的"无名那一段因此**变小**"在同一台机器同一会话里**量不出来** —— 改前/改后两支的每拍进程 CPU（6.898 ± 0.404 对 6.347 ± 0.314，t ≈ 1.1）与无名那一段（2.320 对 2.268）分不出差，而同一支二进制单条括号自己就摆 0.70~4.98 ms/拍。0.73 ms/拍 这个大小的墙钟结论一个会话里解决不了（与票 01 对 3% 的差的判法同一条理由：ADR-0037 / ADR-0040 决定 5）。要看见它得加大括号数或换更安静的机器 —— **不登记成"已达成"**。
- 判据（`test_102`）：新名字在按需读数里（calls/ms 两格）、只有问它的那条答案带它、累计只增不减、名字三条缝同一组（相位块 == `mmdm --api-json` 的 `control_port.phase_fields` == 本模块写的期望）；纯函数 + 喂坏读数的反证（把这一相记成 0 ⇒ "无名那一段"重新出现：控制臂打印无名 1.500 ms/拍、抹成 0 后 3.100 ms/拍）—— 射程是"**读数的形状**能看见这件事"，不判机器上那一段有多大。反证先红那一次（`20261012T123819Z-pattern-j8.txt`，`8 cases / 6 pass / 2 fail`）逐字点名 `viewport_beat_present` 在读数与声明两边都缺席。
- **复核（tech lead）**：我在工作树上用**带通配**的 pattern 自己重跑了一趟（`test_102_command_phases|test_106_*|test_109_*|test_114_*|test_117_*|test_15_*|test_122_*`）：`[RESULT] passed 137, failed 0, errored 0, skipped 0`；包内生成文档那一行我逐字核过；`mise run pack`（T03 跑的）绿，zip 71 entries；`MMDM_TEST_LOAD=idle mise run bench` 绿（8 item(s), 8 measured, 0 void, 0 invalid —— 它按 AGENTS.md 改了 bench 守护的名字表就必须跑一次）。全量档 + 自检档由我在四票全部落地之后在 main 上跑。
- **登记（给票 04 / 我）**：runner 的 pattern 会把**不带后缀**的段补成 `.py` ⇒ `|test_106|` 会被归一成 `test_106.py`（不存在）而静默少收模块（T03 第一次就撞上：`in 1 modules`、8 例、看着像绿）。命令里一律写 `|test_106_*|` 这种带通配的段。
- 登记（票 04 会收）：三处过期措辞不在票 03 的边界里 —— `src/gui/control_port.cpp`（"那六相"那句注释）、`src/gui/timeline.cpp:8`（"那七个相位名"）、`tools/per_command_baseline.py:20`（"那六个相位"）。
