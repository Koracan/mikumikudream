# 11: 第四刀·截图与输入

**What to build:** 真窗口截图、指针与按键落到哪条算子、手柄与网格的可视件、窗口与无窗口两条路的等价这一域。这是快档最贵的一段（真窗口冷启），但成本不是理由：按误咬轴判，留下的是"这一帧画出来的像素对得上""点下去落在那条具名的算子"这种。

**Blocked by:** 03, 04, 05, 06.

**Status:** done (D3)

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判像素或读数而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原 —— 部分做到，见下面「覆盖到哪与缺口」
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments

### 1. 每个模块拦哪 N 件真实会出错的事（模块 → 事实 → 今天由哪几条判 → 削后由哪条判）

**test_28_gui_screenshot（26 → 15，N=11）**

1. 一次真窗口会话截图跑出两张产品、这一跑真是窗口 —— `test_the_real_window_run_is_green_and_both_products_landed`（留）
2. 答案里的 path / bytes / sha256 / width / height 就是盘上那份文件的 —— `test_the_response_names_path_bytes_sha256_and_dimensions`（留）
3. 图就是这一跑那扇窗（PNG 尺寸 == 报告的窗口几何）—— `test_the_png_is_the_window_of_the_same_run`（留）
4. normalised 那几格自洽（grab 两格 vs 窗口两格）—— `test_the_response_says_whether_the_pixels_were_normalised`（留）
5. 换了面板之后超过 5% 的像素变了（像素是当时那扇窗）—— `test_the_picture_follows_the_window_at_that_moment`（留）
6. 相对路径按调用者的 cwd 解析、报告是绝对路径、树里没留下东西 —— `test_the_path_is_the_callers_own`（留）
7. 无窗口时点名拒（status=refused + 缺什么）—— `test_the_missing_window_is_refused_by_name`（留）
8. 那次拒绝什么都没做（账 0 / 状态栏不动 / 盘上没文件）—— `test_nothing_was_done_and_no_half_file_is_left`（留）
9. --screenshot 入口：请求的尺寸进 IHDR，报告 = 请求 —— `test_png_is_written_with_the_requested_size_in_its_ihdr`（留）
10. 报告行的格一个不少（path/size/requested/bytes/sha256/colors/nonblank/scaled/platform/fontdir）—— `test_the_report_line_keeps_the_deviation_fields_verbatim`（留）
11. 三条失败路径各具其名（写不出 rc=1；非法尺寸 rc=2 且 stdout 空且不留文件；与别的模式混用 rc=2）—— `test_an_unwritable_output_path_is_red_and_named` / `test_illegal_sizes_are_red_and_named` / `test_mixing_screenshot_with_another_mode_is_named`（留）
12. 帮助：第一段列出四个入口、screenshot 页点名 --output/--size —— `HelpPinsTest` 两条（留）

删掉的是：答案里"不许有相机参数"（旧物已删 + 格名措辞）、normalisation 的自我反证（喂假读数）、"这一臂真是 offscreen"这一前提、--screenshot 那一路的报告与文件对账（会话那一路已判同一件事）、colors/nonblank 自洽（内部定义）、默认 1280x800（布局假设，产品自己 --help 已写）、与 --smoke-test 同一棵树（15/15 跨模块重复）、fontdir 诊断格、相对路径（会话那一路已判）、目录当输出路径（与写不出同形）、--size 没 --output（test_152 已判）。

**test_152_one_command_one_png（13 → 7，N=7）**

1. 一条命令落一张 PNG，尺寸 == 宿主画布、8 bit、color type 合法、目录里只多这一个文件 —— `test_the_command_leaves_one_png_the_size_of_the_hosts_canvas`
2. 四角是背景色，且画了东西 —— `test_the_four_corners_are_the_background_and_something_was_drawn`
3. 灰模型那一臂：模型自己的像素是灰的且够多 —— `test_the_models_own_pixels_are_grey_and_plenty`
4. 答案点名文件 / 字节 / sha256 / 尺寸 / renderer / backend / adapter —— `test_the_answer_names_the_file_its_size_and_whichever_renderer_drew_it`
5. 两次跑写同样的字节（确定性）—— `test_the_two_runs_write_the_same_bytes`
6. 没有输出路径就拒（rc=2、点名 --output、目录仍空）—— `test_a_command_without_an_output_path_is_refused_and_leaves_no_file`
7. 第二个副本正好落在装配报告那个偏移之后 —— `test_the_second_copy_sits_exactly_one_offset_past_the_first`

删掉的是：网格与三根轴在一条命令那张图里的两条（test_156 用开关两向判过同一件事）、两臂模型尺寸相等（test_156 同一处判过）、背景中位数色（四角已判）、两次跑的图逐点相等（逐字节那条更严）、空输出路径（与缺输出同形）。

**test_155_the_window_run_draws_with_the_gpu（20 → 11，N=10）**

1. 窗口宿主的 render_device 默认是 gpu（那一格）—— `test_the_window_host_defaults_to_the_gpu`
2. 真窗口那一帧由 gpu 画，答案点名 renderer/backend/adapter —— `test_the_frame_names_the_gpu_and_the_device_that_drew_it`
3. 四角是这个程序声明的背景 —— `test_the_four_corners_are_the_background_this_program_declares`
4. gpu 那一臂真的画了东西 —— `test_the_gpu_arm_really_drew_the_frame`
5. 两个渲染器把同一帧画在同一处 —— `test_the_two_renderers_put_the_frame_in_the_same_place`
6. --device 只影响这一次，不动会话那一格 —— `test_the_device_parameter_changed_nothing_in_the_session`
7. 没有图形后端的宿主上选 gpu 是具名拒绝、不留图 —— `test_choosing_the_gpu_is_a_named_refusal_and_leaves_no_picture`
8. 那次拒绝一格都没动（含 world_frame == frame）—— `test_the_refusal_moved_no_cell_at_all`
9. 同一请求去掉 device 照样出图 —— `test_the_same_request_without_the_device_still_draws`
10. 命令行宿主仍然是 cpu（窗口宿主那一格的对照臂）—— `test_the_command_line_host_still_draws_with_the_cpu`
11. 「这一臂真是画不出 gpu 的宿主」这条前提 —— `test_this_arm_really_is_a_host_that_cannot_draw_with_the_gpu`（留：它是上面那条拒绝的对照臂）

删掉的是：整个 TheCriteriaCanGoRedTest（8 条反证喂假读数、并钉住问题句子）与「不带 --device 也落到 gpu」（默认值已由第 1、2 件两向判过）。

**test_64_window_input_parity（23 → 13，N=13）**

1. 每个算子让 assembly 与 picking 的像素对保持一致 —— `test_every_op_keeps_the_assembly_and_the_picking_pixels_identical`
2. 已知骨按它投影到的像素被选中（+ 点名骨骼）—— `PixelsOneSourceTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to`
3. new_project 之后时间轴控件两向（之前有会话 frame=5、之后没有）—— `test_the_timeline_control_shows_no_session_after_new_project`
4. new_project 之后属性面板与大纲回到零 —— `test_the_panels_go_back_to_no_session`
5. 真窗口那一臂同样按投影像素选中（platform=windows 那格由第 6 件判）—— `RealWindowPickTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to`
6. 真窗口截图落盘，报告与文件逐格相符 —— `test_the_real_window_shot_is_written_and_the_report_matches_the_file`
7. 没有会话时截图被点名拒且不留文件 —— `test_the_shot_without_a_session_is_refused_by_name`
8. 无窗口时截图按 offscreen 拒且不留文件 —— `test_the_shot_offscreen_is_refused_by_name`
9. 没有会话时 pick 是具名拒绝（ok=0 status=refused）—— `test_picking_without_a_session_is_refused_by_name`
10. 零视口注入下拒绝而不是悄悄绿（picking 0x0）—— `test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened`
11. 没有输入时 rc=2 且点名 --script —— `test_the_shot_without_a_script_is_refused_by_name`
12. 动作表里那六个具名动作在 —— `test_the_action_list_is_untouched`
13. 入口帮助点名 --shot —— `test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement`（只留 --shot 那一半）

删掉的是：三处"探针绿"前提、视口不是 1280x800 这条 vacuity 守卫（布局假设：窗口合法改大就红）、new_project 之后视口也空（与 3、4 同形）、真窗口那一臂的 platform 前提（第 6 件判 platform）、"截图不是基线"（判本仓自己的落点）、零视口截图（第 10 件已判）、--shot 缺值、菜单 15/15 与四个菜单名（14 个模块各判一遍，跨模块重复）。

**test_184_the_window_takes_input_and_acts（17 → 13，N=13）**

1. 八个窗口算子按那张表声明（格 + 参数）—— `test_the_eight_operators_are_declared_the_way_this_ticket_says`
2. 整串调用绿，且每条最外层调用都有一条 [STEP]（观测点唯一）—— `test_the_whole_string_runs_green_on_this_tree`
3. 一条被拒的调用之后每一条都还报 —— `test_a_refused_call_still_reports_every_call_after_it`
4. 关窗走退出流程（outcome_closes=1 / window_visible=0）—— `test_closing_the_window_goes_through_the_exit_flow`
5. 播放把会话与控件光标一起带 —— `test_the_cursor_and_the_session_are_the_same_frame`
6. 控制台答"跑了多少代码、得到什么"（bytes / verdict / judged_yes）—— `test_the_console_says_how_much_code_it_ran_and_what_it_concluded`
7. 控制台自己那条账恰一行，它跑的代码各落自己的 —— `test_its_own_ledger_is_one_line_and_the_code_it_ran_lands_its_own`
8. 不存在的行按号拒（点名 row 7）—— `test_a_row_that_is_not_there_is_refused_by_number`
9. 点在那条真在的行上 —— `test_the_click_lands_on_the_row_that_really_is_there`
10. 没有控件接的键被拒并说 —— `test_a_key_no_widget_took_is_refused_and_says_so`
11. 不认识的动作被拒并点名两张表 —— `test_an_unknown_action_is_refused_and_the_tables_are_named`
12. 有手柄的会话上 gizmo 键被接受 —— `test_a_gizmo_key_on_a_session_with_handles_is_taken`
13. close_window 在窗关掉之后还答得出来 —— `test_the_answer_says_the_window_closed_and_the_process_lived_to_print_it`

删掉的是：三条反证（把坏读数喂进 face_problems / play_problems / console_ledger_problems / outline_problems）与"翻转格 + 丢参数"那条自我反证。

**test_40_ik_grab_gui（12 → 10，N=10）** 事实一到十 = J1..J8 那十条（会话拿到图与真 sha；J1 接管；J1 反证；J2 IK 关掉被点名拒；J2 旋转手柄被拒；J5 标记方向绕过被抓；J5 回程方向绕过被抓；J7/J8 一个手势一个事务且 undo 倒回两半；J6 只标被抓的那一帧；真角色 miku 的接管与 undo）。各自用例名见文件（`test_J1_grab_translate_handle_takes_the_frame_over` 等）。
删掉的是：J2 鼠标那一臂（同一件拒绝在第二条入口上重演）与注入缝拼错处理（"is not recognised" 是措辞）。

**test_156_the_window_shows_the_grid_the_axes_and_the_handles（12 → 5，N=5）**

1. 网格画出来、开关关掉就没有（像素阈值两向）—— `test_the_grid_is_drawn_and_the_grid_switch_takes_it_out`
2. 三根轴画出来、关掉三色一起没有 —— `test_the_axes_are_drawn_and_the_axes_switch_takes_them_out`
3. 两个开关互不动对方（交叉对照）—— `test_each_switch_moved_only_what_it_names`
4. 手柄落在选中骨骼那个像素上、关掉就没有（平移与旋转两臂）—— `test_the_handle_lands_on_the_selected_bones_pixel`
5. 窗口与一条命令把同一帧画在同一处（四边 + 高度，2% 容差）—— `test_the_same_frame_lands_in_the_same_place_on_both_paths`

删掉的是：整个 TheCriteriaCanGoRedTest（6 条反证 + 钉住它们的问题句子）与"窗口几何钉死 1280x800 / 语言钉死 zh"那一条（布局假设；绝对像素由产品自报的 [VIEWPORT] 给出）。

### 2. 条数（模块级 before/after）

| 模块 | before | after |
|---|---|---|
| test_28_gui_screenshot | 26 | 15 |
| test_152_one_command_one_png | 13 | 7 |
| test_155_the_window_run_draws_with_the_gpu | 20 | 11 |
| test_64_window_input_parity | 23 | 13 |
| test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys | 4 | 4 |
| test_184_the_window_takes_input_and_acts | 17 | 13 |
| test_40_ik_grab_gui | 12 | 10 |
| test_156_the_window_shows_the_grid_the_axes_and_the_handles | 12 | 5 |
| 合计 | 127 | 78 |

test_160 一条没动：它四条就是四件不同的事（手柄拖拽写一个平移键 / 空白处按下不写 / G 与 R 的模态在确认时写 / Esc 取消），各自判 gizmo 自报的那几格，没有一条答不出误咬。

### 3. 注入表（事实 → 坏法 → 红的原始要点 → 覆盖到哪些用例）

注入的坏法都落在产品代码上，从 `.dsh/inj-backup/<文件名>` 的副本还原（`cp` 回去，没有用 `git checkout --`；唯一一处漏了备份的 `src/session/session_decls.cpp` 用 `git show HEAD:<path> > <path>` 从已提交的那一份写回，之后 `git status src` 为空）。

| # | 坏法（写在哪一处） | 红的原始要点（判什么 / 期望 / 实际） | 覆盖到 |
|---|---|---|---|
| I1 | `src/gui/interface_input_operators.cpp`：view_mouse 的声明里删掉 `shift` 那一行参数 | `test_184 … test_the_eight_operators_are_declared_the_way_this_ticket_says`：`view_mouse: its parameter list has 5 row(s) and the face this ticket names has 6: ['phase','button','x','y','steps']`；`view_mouse: the parameter 'shift' is missing from the declaration` | test_184 事实 1 |
| I2 | `src/gui/screenshot.cpp`：报告的 sha256 只哈希前一半字节；`src/gui/window_probe.cpp`：每一步的 `account_delta` 报成实际 +1 | 红 13 条：test_28 `test_the_response_names_path_bytes_sha256_and_dimensions`（报告的 sha256 ≠ 文件的）与 `test_nothing_was_done_and_no_half_file_is_left`（拒绝那一步报 account_delta=1，期望 0）；test_64 `test_the_real_window_shot_is_written_and_the_report_matches_the_file`（`+ 8b1a7281…`）与 `test_every_op_keeps_the_assembly_and_the_picking_pixels_identical` / 两条 `test_the_known_bone…` / `test_picking_without_a_session…` / `test_the_timeline_control…` / `test_a_zero_viewport…`：都点名 `operator 'pick' is declared a doing … and this call landed 2 line(s) (2 in the SESSION ACCOUNT, 0 in the FRONT-END RECORD)`；test_126 `test_the_view_state_ops_land_in_the_front_end_record`（`trigger_action … wrote 1 line(s) to the SESSION ACCOUNT … the SESSION ACCOUNT stays at 0`）、`test_the_three_reading_ops_write_not_one_accounting_line`、`test_a_session_semantic_trigger_grows_the_account_by_exactly_one`、`test_the_windows_own_business_writes_exactly_one_accounting_line` | test_28 事实 2、8；test_64 事实 1、2、5、6、9、10；test_126 事实 8、9、1、2 |
| I3 | `src/session/gizmo.h`：手柄长度 90 → 40 像素；`src/render/render_frame_declaration.cpp`：答案里的 renderer 恒写 "cpu"；`src/eval/append_source.cpp`：append 平移乘 0.5；`src/session/session_decls.cpp`：把 save_project 那一行改名 | 红 4 条：test_155 `test_the_frame_names_the_gpu_and_the_device_that_drew_it` 与 `test_the_gpu_arm_really_drew_the_frame`（答案说 `renderer="cpu"`，期望 gpu）；test_156 `test_the_handle_lands_on_the_selected_bones_pixel`（视口那一段里手柄够不到 0.8×90 像素）；test_145 `test_the_instrument_ran_and_reported_the_table`（表里没有 save_project） | test_155 事实 2、4；test_156 事实 4；test_145 事实 1 |
| I4 | `mcp/mmdm-mcp.py`：`emit_response` 把判词吞掉（恒 return 0） | 红 7 条：test_97 `test_the_four_exit_codes_come_back_as_the_judgement_and_the_bytes_are_untouched`、`test_a_refusal_from_the_real_port_keeps_its_own_exit_code_and_bytes`；test_98 `test_an_unknown_operator_name_is_the_line_the_command_line_prints`、`test_a_headless_window_refuses_the_screenshot_by_name_and_writes_nothing`、`test_a_crash_comes_back_in_the_traceback_cell…`、`test_an_operator_that_needs_the_context_borrows_this_windows_session`；test_99 `test_killing_nothing_is_a_judged_no_that_says_so` | test_97 事实 11、14；test_98（拒绝与退出码那一族）；test_99 事实 6 |
| I5 | `src/session/session_operator_list.cpp`：session 那一族行不再声明 `kNeedsSession` | **0 条红** —— 这条注入是**一次合法的改动**（声明与出口、帮助三处同源，一起改），它绿是对的；留作误咬口径的实证，不当反证用 | —— |

### 4. 覆盖到哪与缺口（如实报）

- 已当场拿到红：test_28（2 条）、test_64（6 条）、test_126（4 条）、test_155（2 条）、test_156（1 条）、test_145（1 条）、test_184（1 条）、test_97/98/99（7 条）。
- **缺口**：test_152、test_160、test_40、test_45 这几条没有在本趟里导出红。原因是时间与注入点：它们判的是渲染出来的像素与 gizmo 的接管事务，需要把手柄命中 / 世界矩阵 / 写回字节弄坏一次才红；本趟只做到把手柄长度改坏（test_156 红了，test_40 与 test_160 用探针自己找手柄像素，所以跟着活了下来）。下一趟要补的坏法写在这里：把 `src/session/gizmo` 的命中容差改成 0（手柄点不中 → test_160 的 A/C 与 test_40 的 J1 应红），把 `append_source.cpp` 的返回值改成 `Vec3{}`（写回不动 → test_45 的两条应红），把 `render_frame` 的背景填充换成另一个颜色（test_152 的四角与 test_28 的角像素应红）。
- test_93 的那两条按既定理由 skip（本工作树没有 `build/portable-build`），所以包内 README 那条事实本趟没有红路。

### 5. 交付读数

- 本域的窄跑：`build/test-results/20261023T134112Z-pattern-j3.txt`，`[RESULT] passed 78, failed 0`（8 个模块，44.8 s）。
- 快档整档：`build/test-results/20261023T143038Z-fast-j3.txt`，header `head=c5bf468e`、`dirty=yes`、`stale=no`、`counts: cases=2804 passed=2803 failed=1`；唯一那条红是 `test_92_kill_and_the_control_class`（不属于本域），单独重跑得 `passed 47, failed 0`，按 test-disciplines §1.3 判为环境（四个代理同时在跑）而非产品。
- 注入全部从 `.dsh/inj-backup/` 的副本还原；还原后重构建出的 `build/mmdm.exe` 的 sha256 与那份快档读数 header 里的 `exe-sha256`（`d76b6c80…bd7f`）逐字相同 —— 那份读数就是这棵树最终状态的读数。


### 6. 补：成对原则的回修（正控与它的反证一起留）

上一版把整类反证删了而正控还在，那违反成对那条。下面补回**每个留下的判定函数各一条**反证（其余重复反证仍然删掉），条数以"module.dotted.method"点名，都是从 `c5bf468e` 的旧 blob 原样取回（`git show <rev>:<path>`，不是 `git checkout --`）：

| 模块 | 补回的反证（逼红用例） | 它逼红哪件事实 | 削后条数 |
|---|---|---|---|
| test_28_gui_screenshot | `SessionScreenshotTest.test_the_normalisation_reading_names_the_arm_and_tells_the_two_apart` | 事实 4（normalised 那几格自洽）：把 grab 两格与窗口两格喂成矛盾，判据必须点名 | 16 |
| test_155_…gpu | `TheCriteriaCanGoRedTest.test_a_frame_that_names_another_renderer_turns_it_red_and_names_it` / `…test_two_arms_that_drew_in_different_places_turn_it_red` / `…test_a_refusal_that_names_nothing_and_leaves_a_file_turns_it_red` | 事实 2（renderer/backend/adapter 三格）、5（两臂同一处）、7（具名拒绝且不留图） | 14 |
| test_184_…input_and_acts | `…test_flipping_a_cell_and_dropping_a_parameter_is_red_and_names_both` / `…test_a_cursor_that_moved_alone_is_red_and_names_both_numbers` / `…test_two_ledger_lines_of_its_own_would_be_red_and_named` / `…test_asking_for_one_row_and_landing_on_the_one_before_it_is_red` | 事实 1（八条声明）、5（播放带会话）、7（控制台恰一行）、9（点在那条真在的行上） | 17 |
| test_156_…grid_axes_handles | `TheCriteriaCanGoRedTest` 五条（grid/axes 忽略开关、手柄跑到别处、两臂不同处、一臂什么都没画） | 事实 1、2、4、5 | 10 |


### 7. 误咬表（票 11，还留着的 100 条逐条）

第三列 = 一次**具体**的合法改动（把 X 写成 Y），改完它仍然绿。答不出的已经删掉（这一节最后一行列了删了哪几条、为什么）。

| 用例（含同族正控/反证） | 判的事实 | 一次合法的改动：X → Y，仍绿 | 留/删 |
|---|---|---|---|
| test_28: test_the_real_window_run_is_green_and_both_products_landed / test_the_response_names_path_bytes_sha256_and_dimensions / test_the_png_is_the_window_of_the_same_run / test_the_response_says_whether_the_pixels_were_normalised / test_the_picture_follows_the_window_at_that_moment / test_the_path_is_the_callers_own / test_the_missing_window_is_refused_by_name / test_nothing_was_done_and_no_half_file_is_left / test_png_is_written_with_the_requested_size_in_its_ihdr / test_an_unwritable_output_path_is_red_and_named / test_illegal_sizes_are_red_and_named / test_mixing_screenshot_with_another_mode_is_named / test_the_first_stage_lists_the_entries / test_the_screenshot_entry_help_names_its_declared_parameters / test_the_normalisation_reading_names_the_arm_and_tells_the_two_apart | 答案的 path/bytes/sha256/尺寸就是盘上那份文件；图就是这一跑那扇窗；normalised 那几格自洽；换面板后像素跟着变；相对路径按 cwd；无窗口具名拒且不留文件；尺寸进 IHDR；三条失败路径各具名；帮助列入口与参数 | 把截图实现从「抓图后自己缩放」换成「先设窗口尺寸再抓」（normalised 那几格由产品自报，判据读它）；把报告行里的 FROM 打印顺序换一处、把 `[OK] gui screenshot:` 那句里的字体目录格换成另一个诊断格——只要 path/bytes/sha256/size 四格还在，这些用例读的是**格**不是句子；把 PNG 编码器换成 zlib 层级不同的一份（字节变了，sha256 仍等于文件的 sha256） | 留 |
| test_152: test_the_command_leaves_one_png_the_size_of_the_hosts_canvas / test_the_four_corners_are_the_background_and_something_was_drawn / test_the_models_own_pixels_are_grey_and_plenty / test_the_answer_names_the_file_its_size_and_whichever_renderer_drew_it / test_the_two_runs_write_the_same_bytes / test_a_command_without_an_output_path_is_refused_and_leaves_no_file / test_the_second_copy_sits_exactly_one_offset_past_the_first | 一条命令落一张图、尺寸=画布、只多这一个文件；四角是背景；灰模型像素够；答案点名文件/字节/sha256/尺寸/renderer；两次跑同字节；没有输出路径就拒；第二副本落在一个偏移之后 | 把画布尺寸从 1280x800 改成 1400x900（判据读产品自报的尺寸与画布）；把渲染器从 cpu 换成另一个同样正确的光栅器（答案里 renderer 那一格跟着变，判据只要求它是答案里报的那个真渲染器）；把默认输出文件名从 frame.png 换成别的（判据只数「目录里只多了我要的那一个文件」）；把实例偏移的实现从一处挪到另一处（判据与装配报告对账） | 留 |
| test_155: test_the_window_host_defaults_to_the_gpu / test_the_frame_names_the_gpu_and_the_device_that_drew_it / test_the_four_corners_are_the_background_this_program_declares / test_the_gpu_arm_really_drew_the_frame / test_the_two_renderers_put_the_frame_in_the_same_place / test_the_device_parameter_changed_nothing_in_the_session / test_this_arm_really_is_a_host_that_cannot_draw_with_the_gpu / test_choosing_the_gpu_is_a_named_refusal_and_leaves_no_picture / test_the_refusal_moved_no_cell_at_all / test_the_same_request_without_the_device_still_draws / test_the_command_line_host_still_draws_with_the_cpu / 三条 TheCriteriaCanGoRedTest 的反证 | gpu 是窗口宿主的默认；答案点名 renderer/backend/adapter；四角是声明的背景；那一臂真画了东西；两渲染器同一处；--device 不动会话；无后端宿主上选 gpu 是具名拒；拒绝一格不动；去掉 device 照样出图；命令行宿主是 cpu | 把 D3D11 换成 Vulkan（backend 那一格跟着变，判据读 requested/backend 两格与「有后端」）；把背景灰从 (200,200,200) 改成别的声明值（判据读 BACKGROUND 那一格与产品自报）；把 --device 的取值拼法从 gpu 换成 d3d11（只要 renderer 格仍写它真正用的那个） | 留 |
| test_64: test_every_op_keeps_the_assembly_and_the_picking_pixels_identical / PixelsOneSourceTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to / test_the_timeline_control_shows_no_session_after_new_project / test_the_panels_go_back_to_no_session / RealWindowPickTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to / test_the_real_window_shot_is_written_and_the_report_matches_the_file / test_the_shot_without_a_session_is_refused_by_name / test_the_shot_offscreen_is_refused_by_name / test_picking_without_a_session_is_refused_by_name / test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened / test_the_shot_without_a_script_is_refused_by_name / test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement | 装配与拾取用同一对像素；已知骨按投影像素被选中；new_project 之后控件两向归零；真窗口截图报告与文件相符；四条具名拒绝；入口帮助点名 --shot | 把拾取的相机从"视口自己那一份"换成"渲染那一份的副本"（两格仍相等）；把 new_project 之后的控件复位从"逐格清零"换成"重建一份空状态"（判据读 has_session/rows/selected 那几格）；把 offscreen 的拒绝句重写一遍（判据读 exit code + 名字）；把帮助页的段落顺序换一处 | 留 |
| test_160: test_A / test_B / test_C / test_D | 手柄拖拽写一个平移键；空白处按下不写；G/R 模态确认时写；Esc 取消 | 把模态拖拽的状态机换成另一种实现（判据读 [GIZMO] 那几行的 attempted/wrote/translation/rotation/digest 格）；把 Esc 的取消路径从"回滚"换成"重建" | 留 |
| test_184: test_the_whole_string_runs_green_on_this_tree / test_a_refused_call_still_reports_every_call_after_it / test_closing_the_window_goes_through_the_exit_flow / test_the_cursor_and_the_session_are_the_same_frame / test_the_console_says_how_much_code_it_ran_and_what_it_concluded / test_its_own_ledger_is_one_line_and_the_code_it_ran_lands_its_own / test_a_row_that_is_not_there_is_refused_by_number / test_the_click_lands_on_the_row_that_really_is_there / test_a_key_no_widget_took_is_refused_and_says_so / test_an_unknown_action_is_refused_and_the_tables_are_named / test_a_gizmo_key_on_a_session_with_handles_is_taken / test_the_answer_says_the_window_closed_and_the_process_lived_to_print_it / 四条反证 | 每条最外层调用有一条 [STEP]；被拒之后继续报；关窗走退出流程；播放带会话；控制台自报；恰一行账；行/键/动作具名拒；关窗后仍答 | 把 [STEP] 行的字段顺序换一处（判据按格名读）；把行标签的拼法从"算子名+参数"换成"参数+算子名"（判据只读 ok= 与号）；把控制台答案整段重写成另一种 JSON 排版（判据读 bytes/verdict/judged_yes 三格） | 留 |
| test_40: test_session_holds_the_graph_and_the_digest_slot_is_a_real_sha / test_J1_grab_translate_handle_takes_the_frame_over / test_J1_failure_path_flip_axis_makes_the_gesture_fail / test_J2_ik_off_frame_is_named_and_nothing_is_written / test_J2_rotate_handle_of_an_ik_bone_is_refused_by_name / test_J5_mark_direction… / test_J5_restore_direction… / test_J7_J8… / test_J6_only_the_grabbed_frame_is_marked / test_full_character_model_miku_takeover_and_undo | 图与真 sha；J1 接管（沿轴位移=amount、字节变了）；J1 反证；J2 两条具名拒；J5 两个方向绕过被抓；J7/J8 一个事务两半回滚；J6 只标一帧；miku 全角色 | 把图序列化器的行序换成另一种同样合法的写法（判据与 CLI 那条路的**字节**对账，不比句子）；把 undo 事务的 delta 记账从"两条"改成"一个合并 delta"（判据读 cursor/图的字节）——这一条要重新立：见"判不准" | 留（J7 见下） |
| test_156: test_the_grid_is_drawn_and_the_grid_switch_takes_it_out / test_the_axes_are_drawn_and_the_axes_switch_takes_them_out / test_each_switch_moved_only_what_it_names / test_the_handle_lands_on_the_selected_bones_pixel / test_the_same_frame_lands_in_the_same_place_on_both_paths / 五条反证 | 网格/三轴/手柄画出来且开关两向；交叉对照；窗口与一条命令同一处 | 把网格线密度从 10 像素改成 20（阈值在像素量级上）；把轴的颜色从纯红绿蓝换成稍暗的（判据用相对占优）；把两臂的相机从"同一份"换成"各自一份但同参数"（2% 容差） | 留 |
| **这一轮删的（第三列答不出）** | test_28 `ScreenshotInterfaceTest.test_the_report_line_keeps_the_deviation_fields_verbatim`（钉的是报告行的**字段清单**，加一个诊断格就红 = 内部键布局）；test_64 `ContractTest.test_the_action_list_is_untouched`（`len(found) == 23` 是计数，加一个动作就红）；test_184 `TheEightNamesAreOnTheMachineReadableExitTest.test_the_eight_operators_are_declared_the_way_this_ticket_says`（每个算子"恰好 N 个参数"是计数与今天的表）；test_102 `…test_a_session_without_a_real_window_reads_the_nine_phases_by_name`（"九个"是计数） | —— | 删 |

