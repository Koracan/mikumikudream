# 10: 视口尺寸与像素比随借条来

**What to build:** 视口尺寸与像素比不再住在会话上：它们进借条，装配、拾取相机、平移算术从借条读；前端不再在每次调用之前把它们写进会话。跨调用要用尺寸的那一处（手柄拖动）按次交给它。

**Blocked by:** 08.

**Status:** resolved

- [x] 会话身上没有视口尺寸与像素比这几格
- [x] 同一份会话被两个不同尺寸问，装配与拾取给出各自的答案，而会话的其余答案逐字节不变
- [x] 前端那条「调用前先同步一次尺寸」的写法只剩一处（借条构造那一处），不再是十来个调用点各写一次
- [x] 手柄拖动仍然用对尺寸（判据取已有的拖动那一条）
- [x] 判据：既有装配/拾取/拖动判据不改仍全绿

## Comments

做了什么：

- 借条上多了「这一次调用的现场」：`ViewportSite`（宽、高、像素比，附 `known()` / `aspect()`），住在
  `ReadingContext::viewport`。`SessionBorrow::borrow(name, site)` 在借条构造那一处写进去，同一份也交给那份
  摘要读数（`AppSessionDigests`），因为 viewport 作用域的摘要要装配一批字节。
- 会话上那几格删掉：`AppSession` 的 `viewport_width_` / `viewport_height_` / `viewport_pixel_ratio_` 与
  `set_viewport_size()` / `set_viewport_pixel_ratio()` / `viewport_width()` / `viewport_height()` /
  `viewport_size_known()` / `viewport_aspect()`；`GizmoSessionRequest` 的 `width`/`height` 与
  `GizmoSession::set_viewport_size()` / `viewport_width()` / `viewport_height()` 一并删掉（拾取会话不再是第二个存处）。
- 装配、拾取相机、平移算术改读借条：`assemble_the_view(site)` / `the_view_of_this_call(site)` /
  `appearance(site)` / `view_camera(site)` / `pick(px, py, site)` / `pan_view(…, site)`（`editor_camera_pan`
  拿 `site.height`）/ `align_view(site)`（aspect）/ `navigate_view(event, site)` / `note_bone_pixel(bone, site)` /
  `digest_command(…, site)`，以及 `render_frame` 那一条（`ctx.viewport`）。
- 一行算子收的就是借条：`SessionDeclImpl::run` / `refusal` 的参数从 `Session&` 换成 `ReadingContext&`
  （46 行一对，纯签名），于是要尺寸的那几行从 `ticket.viewport` 取，而不是从会话上问。
- 拾取会话按次收尺寸：GizmoSession 的每个指针入口各多一格 `ViewportSite`
  （press / move / release / press_grab / press_pointer / hit_test / begin_modal / run_op / drawn_handles /
  project_bone_pixel），内部只读「这一次手势的那一对」（`site_`），`viewport_aspect()` 从它算。
- 前端那一处：`MainWindow::the_viewport_site()`（读控件的 width()/height()/devicePixelRatio()）。
  `WindowSessionAccess::borrow_interaction_context` 在借条构造那一处用它；`HostSessionAccess` 没有窗口时用
  这一台宿主自己的画布（`SessionHost::the_canvas_is` ← `kCanvasWidth`/`kCanvasHeight`），有窗口时问
  `HostView::the_viewport_site()`（窗口那一份实现问窗口）。
- 手柄拖动按次交给它：`Viewport` 的鼠标与键盘路径把 `the_site()` 交给每一次 press / move / release / begin_modal，
  窗口的每一条调用不再先写一次尺寸。

量到的前后数字：

- 前端「调用前先同步一次尺寸」：改前 11 处调用 `sync_viewport_size()`（shell.cpp 7 处、the_catch_up_seam.cpp 2 处、
  properties_dock.cpp 1 处、window_probe.cpp 1 处）加 1 处定义；改后 0 处，`src/` 里再没有这个名字。
- 那 11 处各自变成了什么：时间视图的 select_key 与 delete_key、结构视图的 select_row、菜单/键盘动作
  `run_named_action`、视口导航 `navigate_view`、控件像素变了那一处、窗口缩放、跟上的那一处、常驻拍那一处、
  属性面板落笔那一处、探针起脚本那一处 —— 前四处与属性面板、探针那两处**什么都不再做**（尺寸随借条走），
  `navigate_view` 改成把 `the_viewport_site()` 交给那一次调用，控件像素变了与窗口缩放改成把控件那一对记进
  窗口自己的两格（`pixels_width_`/`pixels_height_`）并照旧重交手里那一批，跟上的那一处与常驻拍那一处改成
  把 `the_viewport_site()` 交给 `assemble_the_view`/`the_view_of_this_call`。
- 同一份会话被两个尺寸问（`test_212` 新增的一臂，真显示窗口、同一次跑）：拾取 `pixel_of` 的答案
  (702, 529) → (702, 494)；装配 `render_frame` 落在盘上的两张图 (702, 529) → (702, 494)；两次 `state` 的规范
  JSON 逐字节相同，sha256 `3d94356051743523…` == `3d94356051743523…`；那一条分隔把视口面板从 529 px 改到
  494 px（窗口自己报的 `viewport_height`）。两次 `appearance` 的 `upload_batch_sha256` 相同，因为那一批几何
  不跟 aspect 走：尺寸进的是相机矩阵，读它的是 `pixel_of` 的 `camera_matrix_sha256` 与投影出来的像素。
- `git grep 'viewport_width\|viewport_height\|viewport_pixel_ratio\|viewport_size_known\|set_viewport_size\|set_viewport_pixel_ratio' -- src/session`
  命中 0 条；`git grep 'sync_viewport_size' -- src` 命中 0 条。

删掉 / 改写的判据文件与为什么：

- `tests/test_212_the_divider_between_the_viewport_and_the_time_view.py`：同一个窗口脚本里加了两臂（拾取、装配、
  状态各读一对），新增 `TheSameSessionAnswersTwoSizesTest`（一条正控加两条反证：把两次拾取改成同一对、把状态
  挪一格，都要红）。为什么：这是「同一份会话被两个尺寸问」唯一能从外面判的形状，而且不新起窗口（预算不变）。
- `tests/test_185_the_window_readings_and_the_catch_up_seam.py`：`pixels` 那一家族去掉 `picking_width` /
  `picking_height`。这两格判的是「装配与拾取用的是同一对」，而拾取现在没有第二份可对（它按次拿控件那一对）；
  留下的 `matched` 判的是「窗口手上那一批是按控件自己那一对装出来的」。
- `tests/test_377_the_deleted_names_move_no_answer.py`：`[PIXELS]` 那一条正则同样去掉两个 picking 格，判的
  `matched` 不变。
- `tests/test_148_the_session_actions_are_the_library_private.py`：宿主面见证按新形状改 —— `set_viewport_size` 删掉，
  `borrow_interaction_context` / `appearance` / `view_camera` / `note_bone_pixel` / `navigate_view` / `mouse_op` /
  `note_viewport_ledger` 各多一格 `mmdm::ViewportSite`。
- `tests/test_123_session_state_shape.cpp`：两份函数指针 typedef 跟着 `SessionDeclImpl` 换形。
- 手柄拖动那条既有判据（`tests/test_203_a_drag_moves_the_selected_group.py`）一个字都没改，仍然绿。

与票文的偏差与原因：

- 像素比在会话上早就是一个没有读者的格子（骨骼叠加层退场之后）。它现在随借条来、由窗口那一处填，仍然没有
  读者；我没有为了给它一个读者而新开读数。
- `AppSession::note_viewport_ledger()` 在产品里没有调用者（只有 test_148 的见证按名拿起它），它也跟着收一格
  site。没有删它：那是另一张票的事。
- `load_project()` / `open_an_empty_project()` 不再在像素还未知时具名拒绝：装载不再需要那一对，装配与拾取
  各自在自己那一次调用上按名拒绝 0x0。
- `gizmo` 入口的 `--viewport-size` 语义没动：没给时仍是这条入口自己那一对（1280x800，与改前一样），只是它
  现在按次交出去，而不是写进拾取会话。

验收跑的命令与读数：

- `mise run build` → `[OK] …\build\mmdm.exe`（无 error、无 FAILED）。
- `mise run lint` → 无输出（源码卫生干净）。
- `mise run test --tier fast --no-build -j 2 --pattern 'test_203*'` →
  `[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0`；`counts: cases=9 passed=9 … => green`。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_1[69][0-9]*'` →
  `counts: cases=106 passed=106 failed=0 errored=0 skipped=0 unknown=0 => green`（指针、拖拽、候选姿态那一族）。
- 收尾整趟：`mise run test --tier fast -j 4` →
  `[RESULT] passed 1095, failed 0, errored 0, skipped 6, unknown 0`；
  `counts: cases=1101 passed=1095 failed=0 errored=0 skipped=6 unknown=0 => green`。
  那 6 条 skip 是 `build/portable-build/mmdm.exe` 不在（要 `mise run portable-build`），与这次改动无关。
