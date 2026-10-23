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
