# 12: 能力表闭环

**What to build:** 既有那张能力表从"只查名字存在"升级为"每一格都必须能真的落地"：每格指向一个真存在的算子，并且能经触发菜单或输入算子观察到会话状态的变化。再加一条与表同形的读数，能列出"哪一格没有落地"，这样"GUI 接没接上"从此是可判的。

**Blocked by:** 02 结构视图与行模型，04 时间视图，05 键位表与带修饰键的按键入口，06 帧步进，07 相机轨道修复，08 骨骼叠加层，09 拖动 = 一拍，10 属性面板跟手，11 从模型生成 IK 约束

**Status:** done（实现 commit `62e7e376`）

- [x] 能力表每一格都指向一个真存在的算子
- [x] 每一格都能经触发菜单或输入算子观察到会话状态变化，而不是只查名字存在
- [x] 有一条与表同形的读数，能点名"哪一格没有落地"
- [x] 新增的界面交互都被收进表里，没有"只有点了才知道"的入口

## Comments

### 交付的形状

- **表只有一份，住在产品里**：`src/gui/capability_table.cpp` 的 `capability_table()`，42 格，每格四件事
  —— 稳定点号名（`view.display_switches` 那种）、它落的算子名、怎么触发（`menu_row` 报菜单行的稳定名、
  `input_operator` 报输入算子的名字、`window_cell` 报窗口控件的 objectName）、以及一句"这两件为什么是一件事"。
- **两个读者**：读数算子 `capability_table`（`src/gui/interface_reading_operators.cpp`，Internal、要窗口、
  一次调用一行账都不写）与判据 `tests/test_199_the_capability_table_lands.py`。判据里没有第二份手抄名单：
  它读的是那条读数自己的答案。旧那张手抄表 `tests/test_147_*` 已删（它的条数与"清单至少 24 行"这类计数
  本来就是防空转，产品换成另一份同样正确的写法时它会误咬）。
- **读数答四问**：几格（`cells`）、几格落地（`landed`）、没落地的是哪几格（`not_landed`）、每格缺什么
  （`missing`：`operator` / `implementation` / `session_way` / `menu_row` / `menu_item` /
  `lands_elsewhere` / `input_operator` / `window_cell`），外加逐格那四件事与各格的三个真假
  （算子有实现没有、声明里有会话那条路没有、触发在不在）。"落地"= 那一条算子在注册表里、有实现、声明里有
  invoke 那条路，而且它的触发在盘上真的有（菜单行在表里、窗口里真有那一项、输入算子在注册表里、控件按
  objectName 找得到），菜单行点下去落的还得正是这一格点名的算子。

### 逐条验收与证据

1. **每一格都指向一个真存在的算子**。读数在 42 格上答 `landed: 42`（真窗口一跑：
   `[T199] 42 cell(s), 42 landed, not landed: []`）。另外两向对账：每一格的算子与每一条输入触发都在这一版
   窗口程序的机读出口里（`[T199] 42 cell(s) reconciled against 87 operator(s) the window program reports and
   30 live menu row(s)`）。
2. **每一格都能经触发菜单或输入算子观察到**。25 格菜单格在真窗口里各点一次，答案里报出它跑的是哪条算子：
   `[T199] 25 menu cell(s) clicked; the commands they ran: file.new_project->new_project, file.import_pmx->open_model,
   file.import_vmd->open_motion, … view.axes_switch->render_display, view.bone_overlay->render_display`
   —— 每一格的 `command` 都等于这一格点名的算子。16 格输入格各叫一次，产品以自己的名字回话（缺哪个参数
   点名哪个参数，不是"没有这条算子"）。
3. **读数能点名"哪一格没有落地"**，两次真实注入（产品级：删掉产品里的一处，重构建，读数点名，复原后绿）：
   - 删掉 `app_actions()` 里的 `mmdm_action_view_axes` 那一行 →
     `CAPS {"cells": 42, "landed": 41, "not_landed": ["view.axes_switch"]}`，那一格
     `missing: ["menu_row", "menu_item"]`；判据红并点名：`the reading names 1 cell(s) that did not land:
     view.axes_switch` 与 `view.axes_switch: the click on mmdm_action_view_axes reports the action trigger_action`。
   - 删掉界面层里的 `time_display` 那条输入算子 →
     `CAPS {"cells": 42, "landed": 41, "not_landed": ["time_view.zoom_scroll_filter"]}`，那一格
     `missing: ["operator", "input_operator"]`（这一格落的算子与它的触发是同一条）；判据红并点名：
     `time_view.zoom_scroll_filter is triggered by the input operator time_display, and the exit does not report it`。
   - 两次复原后重跑，同一支判据绿。
4. **这一批新增的界面交互都在表里**（对着 spec 的 Solution 段逐条核）：结构视图 → `structure.row` /
   `structure.group_row` / `structure.delete_key`；时间视图 → `time_view.scrub`（帧号输入框）/
   `time_view.key_click` / `time_view.key_delete` / `time_view.zoom_scroll_filter` / `time_view.play_pause`；
   叠加层 → `view.gizmo_switch` / `view.grid_switch` / `view.axes_switch` / `view.bone_overlay`；
   键位与撤销 → `edit.undo_keys`（Ctrl+Z / Ctrl+Shift+Z 走键位表）加既有的 `edit.undo` / `edit.redo`；
   帧步进 → `time_view.step`（菜单那四行）与 `time_view.step_keys`（方向键 / PgUp / PgDn）；
   相机 → `view.orbit_camera` / `view.pan_camera` / `view.zoom_camera` / `view.align_camera`；
   拖动 → `viewport.drag_handle`；属性跟手 → `properties.pose_field`；生成 IK → `edit.build_ik_graph`
   加既有的 `viewport.grab_handle`。另外 `viewport.click` 与四条显隐、三条预览/物理、语言一格也在表里。
5. `mmdm.api` `/11` → `/12`：声明在 `src/cli/api_json.cpp`，读它的四处（`tests/api_json_support.py`、
   `test_180`、`test_182`、`test_84` 的文档串）一起动，`grep -rn 'api/11' src tests tools` 一处不剩。
   决定与理由写在 `docs/adr/0041` 的补记里：这一批多了 6 条 Visible 名字、一格参数（`edit_pose.phase`）、
   一格取值（`render_display` 的 `bones`）；11 条 Internal 名字与四处"只加键"（`gesture_bone`、
   `ik_graph_*` 三格、`bone_overlay_*` 三格、`cursor_only`）各自不构成换号的理由，同一次说清。
   `mmdm.control` 停在 `/7`：端口收发字段与限额一格没变，`widgets` 块内的 `timeline` → `time_view`、
   `slider_value` 消失、`outline` 一族退场都是块内一族的增删，两条先例一致。

### 注入

上面第 3 条的两处。两处都用副本复原（`cp build/t12/*.orig`），没有用 `git checkout`。

### 判不了的东西（射程）

- 判据判的是"这一格指着的那条算子与那个入口都真的在，而且点下去落的就是它"，**不判**每一格在某个具体场景下
  改了多少会话状态 —— 那件事各自有一条判据（结构视图 194/61、骨骼叠加层 189/196、拖动 192、属性 184/61、
  IK 193、帧步进 198、相机 66、键位与撤销 17/184）。所以一格的"落地"是一次结构性事实，不是"这一格有用"。
- 16 格输入格在判据里是**叫一次、听它以自己的名字回话**，不是"带着一套参数真的改了会话"：它们的参数（点哪一行、
  哪个像素、哪一帧）属于那一次场景，写进表就是第二份事实。菜单格判到"点了它、答案里报的就是这一格点名的算子"。
- 一格 `window_cell`（状态栏语言那一格）：读数只在活控件树里按 objectName 找到那一项，判不了"点它确实换语言"
  —— 那件事由 `test_82` 与 `test_150` 判。
- 一块菜单行不在那张菜单表里：控制台那一行是 `panel_toggles()` 的（窗口自己的 QAction），所以读数对它只报
  "菜单行在表里 + 窗口里真有那一项"，它点下去落 `toggle_panel` 由判据那一次点击自己证明。

### 顺带修掉的一件

跑收尾快档时 `test_148_the_session_actions_are_the_library_private` 红：`step_frame`（票 06 加的会话动作）
被加在 `src/session/app_session.h` 一个 `public:` 段里，于是库外一份翻译单元够得到一条会话动作。它已在
`4c15a10a` 里挪回私有段（那扇门 `SessionLibraryDoor` 本来就有它），`test_148` 与 `test_198` 都绿。
这是 main 带过来的红，与本票的改动无关，记在这里是因为它是收尾那一趟快档发现的。
