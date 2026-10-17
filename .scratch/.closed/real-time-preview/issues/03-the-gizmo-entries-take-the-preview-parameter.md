# 03: 视口那几个入口也收得到预览模式

**What to build:** 视口那族入口（拾取 / 拖拽 / 打键那几条）今天**收不到**模式这一档参数，所以"同一次拖拽在两种模式下写出的字节逐位相同"这条判据根本写不出来。让它们收下同一档参数、走**同一处**名字到策略的映射。

**Blocked by:** 02

**Status:** done（2026-10-10，分支 rtp/03-viewport-entries）

- [x] 视口那族入口能收下与时间轴那族同一个模式参数（同一档声明，不是第二份真相）。
- [x] 不认识的名字**点名拒绝**，与别处同一句文本形状。
- [x] 一条判据：同一个视口脚本在两种模式下各跑一遍，都能跑完并各自报出自己那一份模式。
- [x] 本仓既有的"哪些入口实现了哪一档"那条判据跟着更新（改动要会被它看见）。

## 落在哪儿

* `src/gui/entries.cpp`：手柄那三个入口各拼一行 `member_param("session_load_params", "preview")` ——
  **整行读那份共享声明**（名字 / 必填 / 帮助句一个字都不在调用点重写），所以这一行与时间轴那一族
  **逐字相同**。另写一句 `--preview` 的帮助文本这件事没有发生。
* `src/gui/gizmo_cli.cpp`：`--preview` 的取值判定 —— 合法与否**只由** `world_start_point_for()` 判
  （一处映射），不认识的名字点名拒绝、rc=2、什么都不做，措辞与 `timeline_cli.cpp:127-129` 同一形状。
* `src/gui/gizmo_session.h`：`GizmoSessionRequest::preview`（不点名时缺省导出预览：这一族没有"会话此刻
  那一格"可问）、`GizmoRun::preview` / `::world_start`（两格都**取会话自己的读数**）。
* `src/gui/gizmo_session.cpp`：`timeline_request_of()` 把 `request.preview` **原样**填进
  `TimelineRequest::preview`（`kPreviewExport` 的写死没有了）；`run_gizmo_session()` 从
  `session.meta().preview / .world_start` 取那两格；`gizmo_run_json()` 多出 `preview` / `world_start` 两格。
* `src/gui/app_session.cpp`：GUI 那条路拿的是**手上这个会话**（下面 `adopt` 借的也是它）⇒
  `gizmo_request_for()` 把那一格也带上，"这一份请求描述的是哪个会话"与"哪一份预览"因此不会分家。
* 每条路各自报出自己那一份：`gizmo_dump` 的收尾行（`... preview=... world_start=...`）、
  `gizmo_window` / `gizmo_probe` 各一行 `[INFO] ... preview=... world_start=...`。
* `tests/test_113_the_viewport_entries_take_the_preview.py`（新，12 条）：同一个视口脚本两种模式各跑一遍、
  两个面读到同一份、点名拒绝、与时间轴那一行逐字相同；每条判据都配反证。模块头声明 **7** 次窗口进程，
  `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS` 里有它自己那一行。
* `tests/test_89_session_source_group.py`：手柄那三族从 `NOT_A_TIER` 挪进 `NOT_JOINED_YET`（半层不算一层），
  并写清它们**真的**实现了这一项。视口那两条（`viewport_dump` / `viewport_render`）**没有**声明它，
  理由改写成实话：那两条**只装配一帧**、连会话都不开（没有要建的世界）⇒ 声明它就是声明一个自己用不到
  的参数。一条反证的落脚点从"名单里排第一的那一族"改成"只接了一项的那一族"（那张名单不止一条了）。
* `tests/test_87_gui_entries.py` / `tests/run_all_collect.py`：被这次改动推动的数字（拒绝臂 436 → 433、
  模块冷启 535 → 532 与 192 → 196）按实测改；判据的严格度一个字没动。

## 实测读数（全部从一次真跑里取；机器：Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus，醒着）

同一个视口脚本（拾取 / 拖拽 / 打键）：`--op pick:640,300 --op drag:translate_x:world:axis:0:600,150:700,150
--op hit:translate:640,300 --op keypose:センター:1`，真资产 miku.pmx + lamb-long.vmd，视口缺省 1280x800。

| 读数 | 值 |
|---|---|
| `gizmo_dump ... --preview export` | rc=0；报告 `preview=export` / `world_start=start-frame`；收尾行同样两格 |
| `gizmo_dump ... --preview real-time` | rc=0；报告 `preview=real-time` / `world_start=current-state`；收尾行同样两格 |
| 两次都跑完 | 4 条 op 全 ok，pick / drag / keypose 三类操作器都真的跑过 |
| `--preview realtime` | rc=2、stdout 空、没有产物：`[FAIL] entry 'gizmo_dump' needs --preview export or real-time (the two starting points of the world), got 'realtime'; nothing was done` |
| 那一句的跨族同一性 | 手柄三个入口各给全自己必填的那一项之后，拒绝句与时间轴那族（timeline_dump / python）**逐字相同**（只差入口名）：`needs --preview export or real-time (the two starting points of the world), got 'realtime'; nothing was done` |
| `--help gizmo_dump / gizmo_probe / gizmo_window` 的 `--preview` 那一行 | 与 `--help timeline_dump` **逐字相同**（名字 / 必填 / 帮助句三样；列宽由本入口内最长的名字决定，那不是含义） |

验收线（逐条跑过，都是这一棵树上的读数）：

| 命令 | 结果 |
|---|---|
| `mise run build` | rc=0 |
| `python tests/test_113_the_viewport_entries_take_the_preview.py` | 12 passed / 0 failed |
| `python tests/test_89_session_source_group.py` | 23 passed / 0 failed |
| `python tests/test_87_gui_entries.py` | 35 passed / 0 failed |
| `python tests/test_90_help_matches_the_binary.py` | 10 passed / 0 failed |
| `python tests/test_103_world_start_points.py` | 0 failed |
| `python tests/test_88_viewport_entries.py` | 23 passed / 0 failed |
| `mise run test --pattern "test_16_*"` | 32 passed / 0 failed；冷启 79/79 |
| `mise run test --pattern "test_40_*"` | test_40_ik_grab_gui 12 passed / 0 failed；冷启 23/23 |
| `python tests/test_19_ik_grab_key_space.py` | 9 passed / 0 failed |
| `mise run test --pattern "test_113_*"` | 12 passed；`window_cold_starts=7 window_cold_start_budget=7` |

冷启那一笔（worker 里真的数出来的）：

* `test_113`：**7** = 两次模式臂 + 一次拒绝臂 + 四次 `--help`（三个手柄入口 + 时间轴那一族的参照入口）。
* `test_87`：**532**（预算 532）。四块各跑一遍数出来：拒绝臂 433 + 照着声明真跑 13 + 要真窗口不留产物 2 +
  其余 84；把这 35 条放**一个**进程里跑是 516，差 16 是"逐字一样只起一次"那本账按进程分的既有事实。
* `test_90`：**196**（预算 196；本票之前 192，同一个计数器量的）。

## 反证在哪里红的

模块内那几条臂（喂弄坏读数；控制臂先自证真实读数本来是绿的）：报告报成另一份、两个面不一致、拒绝句少
一个合法名字 / 坏名字被接受（rc=0）、`--preview` 那一行漂一个词（或整个缺行）—— 每一条都点名它比的
是哪两样（哪两个名字 / 哪两个面 / 哪一个字段 / 从第几个字符起）。

源码级两条（真的改回去、再转绿）：

1. 把 `gizmo_dump` 的 `member_param(...)` 从声明里摘掉（只改源码，二进制不重建）⇒ `test_89` rc=1，
   红里点名 `gizmo_dump: the list carries it but it now declares not one group member (cross it off)` 与
   `gizmo_dump / session_load_params: it declares not one member of this tier yet is not on the 'not joined yet' list`；
   装回去 ⇒ 23 passed。
2. 把 `timeline_request_of()` 里的 `timeline.preview = request.preview;` 换回写死的 `kPreviewExport` ⇒
   `test_113` rc=1、4 条红，其中两条正是本票的判据：
   `the --preview real-time run: this run reports preview='export' while the entry was asked for 'real-time'`、
   `the --preview real-time run: the world starts at 'start-frame' while the preview 'real-time' means 'current-state'`；
   换回去 ⇒ 12 passed。

## 收尾时看到的两条自检档红（与本票无关，如实点名）

`mise run test --tier self-test` 在本工作树上是红的（结果文件
`build/test-results/20261010T123230Z-self-test-j8.txt`），两条都不是本票动的面：

* `test_run_all_tiers.ThreeTiersCoverEverythingTest.test_the_three_tiers_cover_the_whole_tests_directory_both_ways`：
  这条判据把"一个用例都没有的模块"算进"本环境导入不进来"那一类逐个抵掉，而本族还有六个只占号、还没有
  用例的占位模块（`test_114`..`test_119`）。实测这一档 excused=6、`--list` 报 2248 条、它列出来的模块
  自己也是 2248 条 ⇒ 差额就是那六个模块。本票之前 `test_113` 也是这样一个占位模块（那一格抵掉的是七
  个），所以这条在基线提交上同样红；本票把它从占位变成 12 条，方向是差额**变小**。
* `test_run_all_stale_guard.RealBuildGraphTest.test_directory_census_forces_a_decision`：mmdm.exe 的
  构建图里有 `src/gui`，而 `tests/run_all.SOURCE_DIR_OWNERS` 里没有 gui 这一格。本票没有动 CMake、也
  没有动那张登记表（改的是 `tests/run_all_collect.py` 的冷启预算表），所以这是构建图与那张表的既有不一致。

## 给下一条车道的边界

* 拖拽的**跨模式字节逐位相同**那条覆盖不在本票：本票只让这一档流得进来、读得到，判据只判"两次都跑完 +
  各自报出自己那一份"。
* `viewport_dump` / `viewport_render` **不收** `--preview`（它们只装配一帧、没有世界）；理由在
  `tests/test_89` 的 `NOT_A_TIER` 里，动这一条要连着改那条判据。
* `gizmo_probe` / `gizmo_window` 各自印自己那一份模式，但**没有判据读它们**：无头下那两条走不到那一步
  （RHI 那一关先拒）。它们收不收 `--preview` 由 `test_90` 真跑着判。
* 缺省仍是导出预览（这一族没有"会话此刻那一格"可问）。GUI 那条借会话的路把借来的那一格带上，但
  "真窗口的手柄会话跟不跟会话那一格"不属于本票。

## §10 独立复核（tech lead，合并进 main 之后）

* **源码复核**：三个手柄入口各拼的是一行 `member_param("session_load_params", "preview")`（整行取自那份共享声明，
  与时间轴那族同一行、没有第二句手写帮助）；名字到策略的映射只有 `world_start_point_for()` 一处
  （`timeline_request_of()` 里原先写死的 `kPreviewExport` 已经没了）；报告的两格
  （`preview` / `world_start`）取的是 `TimelineSession::meta()` 自己那两格，不是在入口处重新推一遍；
  `viewport_dump` / `viewport_render` **没有**声明这一档（它们只装配一帧、连会话都不开）—— 理由写在
  `tests/test_89` 的 `NOT_A_TIER` 里，是实话。`test_89` 把"半层"（只接某一层里的一项）与"一层都不接"
  分成两张表，反证的落脚点也从"名单里排第一的那一族"改成"只接了一项的那一族"（那张名单不止一条了）。
* **我自己跑的（不用车道的判据）**，在车道工作树的 `build/` 二进制上：
  * `gizmo_dump --help` 里 `--preview` 那一行与 `timeline_dump --help` 那一行**逐字相同**（只有列宽与 usage 行
    随各自参数集不同，那不是含义）；
  * 同一个脚本（`--op pick:640,400`）两种模式各跑一遍：收尾行与 JSON 都是
    `preview=export world_start=start-frame` / `preview=real-time world_start=current-state`；
  * `--preview nope`：rc=2、什么都没做，那一句是
    `[FAIL] entry 'gizmo_dump' needs --preview export or real-time (the two starting points of the world), got 'nope'; nothing was done`。
  * `python tests/test_113_the_viewport_entries_take_the_preview.py` 我自己跑过：12 passed / 0 failed。
* **合并进 main 之后的整跑**（`20a2f84`）：`mise run test --pattern "test_87_*|test_88_*|test_89_*|test_90_*|test_103_*|test_113_*"`
  ⇒ **114 passed / 0 failed**（`20261010T124919Z-pattern-j8.txt`）。冷启预算按 worker 自己的计数器对上了：
  `test_87` 532/532、`test_90` 196/196、`test_113` 7/7、`test_88` 28/28、`test_89` 52/52、`test_103` 11/11
  —— 本票改的那三个数字是真的，不是把预算放宽。
* **记下来的边（不挡合并）**：`gizmo_probe` / `gizmo_window` 各印自己那一份模式，但**没有判据读它们**（离屏走到那一步之前
  RHI 先拒）；它们收不收 `--preview` 由 `test_90` 真跑着判。拖拽的"跨模式字节逐位相同"那条覆盖不在本票
  （票 06 / 07 的接缝，票面已经写明）。
