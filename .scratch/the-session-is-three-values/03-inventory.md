# 判据面普查（stage ii，票 03 的先行普查）

这一份只清点，不动手。依据是规格与票，不是旧判据：全程只读了文件名、每个模块最前面的那句说明（找承诺原话时多读了同一段说明的开头几行）、以及跑测试的机器（`tests/run_all*.py`、档位表、`tests/window_ledger.py` 的登记表）；没有打开任何用例体，没有读 `src/`，没有跑构建，没有跑测试。跑过的命令只有两类：python 的静态清点（AST 数 case、正则数入口），和读 `build/test-results/` 里已有的读数文件。

## 总数

模块与器械：

- `tests/` 下的 `.py`：顶层 305 个，子目录 5 个（`blender/` 1、`fake_mmdbridge_for_tests/` 3、`fake_ninja_for_tests/` 1），合计 310 个。顶层 305 个里，271 个是 `test_*.py`（被判据机器收集），34 个是不收集的支撑模块（`run_all_*` 10 个、`door_support`、`window_ledger`、`tmp_root`、`not_judged` 等）。
- `.cpp` 器械：21 个，其中 18 个 `test_*.cpp`、3 个 `witness_*.cpp`；另有 1 个头 `no_session_lender.h`。14 个 `.cpp` 与同名 `.py` 配对，4 个没有同名 `.py`（`test_12_motion_sampler_key_order`、`test_265_the_beat_keeps_its_state`、`test_311_the_model_arms_hand_over_the_same_bytes`、`test_384_every_call_reaches_the_door`），3 个 witness 与 `no_session_lender.h` 由 `test_144_the_internal_headers_are_guarded` 与 `test_148_the_session_actions_are_the_library_private` 用。

三档的 case：

```
$ cd tests && find . -name '*.py' -not -path '*__pycache__*' | wc -l
310
$ find . -maxdepth 1 -name '*.py' | wc -l
305
$ find . -maxdepth 1 -name 'test_*.py' | wc -l
271
$ find . -name '*.cpp' | wc -l
21
$ find . -name '*.h' | wc -l
1
```

```
$ cd tests && python - <<'PY'
import ast, sys
sys.path.insert(0, '.')
import run_all_collect as C
def count(name):
    tree = ast.parse(open(name + '.py', 'rb').read())
    return sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef)
               for b in n.body if isinstance(b, ast.FunctionDef) and b.name.startswith('test_'))
for tier in ('fast', 'full', 'self-test'):
    mods = C.tier_modules('test_*.py', tier)
    print(tier, len(mods), 'modules', sum(count(m) for m in mods), 'cases')
print('collected', len(C.module_names('test_*.py')), 'modules', sum(count(n) for n in C.module_names('test_*.py')), 'cases')
PY
fast 212 modules 1484 cases
full 227 modules 1623 cases
self-test 44 modules 398 cases
collected 271 modules 2021 cases
```

档位语义（`tests/run_all_collect.py` 的 `FULL_TIER_ONLY` 15 条、`SELF_TEST_ONLY` 44 条、`TIER_SCOPE`）：fast = 除去全量专属与自检专属之外的全部；full = fast + `FULL_TIER_ONLY`（227 = 212 + 15）；self-test 只收 `SELF_TEST_ONLY`。三档不叠加，2021 是 271 个模块的 case 总和。

用今天已有的读数交叉核对（读文件，不是跑出来的）：

```
$ grep -h '^\[RUN\]' build/test-results/20261112T044255Z-full-j8.txt build/test-results/20261112T043233Z-fast-j8.txt | tail -2
[RUN] tier=full jobs=8 elapsed=378.0s cases=1623 pass=1623 fail=0 error=0 skip=0 unknown=0
[RUN] tier=fast jobs=8 elapsed=194.4s cases=1484 pass=1484 fail=0 error=0 skip=0 unknown=0
$ grep -h '^\[RUN\]' build/test-results/20261111T101827Z-self-test-j14.txt | tail -1
[RUN] tier=self-test jobs=14 elapsed=104.4s cases=398 pass=398 fail=0 error=0 skip=0 unknown=0
```

静态数与读数逐格相同（1484 / 1623 / 398），所以下面的分组计数可以当账用。

## 分组

按文件名分，271 个模块一个不落。每组后面是组的模块数、case 数与一句判词。

环境与打包（15 个模块，82 case）：判的是随包产物、随包文本、便携根、vendor 与夹具的出处。判词：旧形状——它把"包里的副本"与"机器上怎么布置"当产品面判，而这一轮改的是会话；打包本身在规格的 Out of Scope 里。

- `test_01_python_home`、`test_03_qt_whitelist`、`test_04_crt_app_local`、`test_05_portable_data`、`test_06_portable_package`、`test_15_packaged_acceptance_extended`、`test_26_saba_harness_recipe`、`test_71_environment_boundary`、`test_80_asset_policy`、`test_84b_packaged_api_doc`、`test_93_control_port_notices_in_the_package`、`test_108_the_packaged_texts_say_what_an_ordinary_answer_carries`、`test_118_the_packaged_texts_say_which_copy`、`test_379_the_artifact_claims_no_test_injection`、`test_c3c5_collect_assets`

外部参照与夹具（20 个，104 case）：判的是 oracle 采集、真 MMD 的样本、VMD 的字节序、夹具形状与规格书写器。判词：旧形状——它让"参照物与录下来的字节"当权威，正是规格里说"现在的产品输出不是权威"要退掉的那一层。

- `test_09_oracle`、`test_09_oracle_vertices`、`test_12_key_order`、`test_13_oracle_samples`、`test_19_vertex_oracle_samples`、`test_23_vmd_key_order`、`test_24_camera_interp_byte_order`、`test_27_collect_semantics`、`test_28_clean_ik_truth_ingest`、`test_39_append_fixture_shape`、`test_42_ik_chain_matches_real_mmd`、`test_43_near_reach_motion`、`test_50_lamb_witness`、`test_55_fixture_shape`、`test_58_real_mmd_attribution`、`test_170_the_standard_asset_through_both_renderers`、`test_232_a_spec_writes_the_first_sample`、`test_233_the_camera_section_enters_the_spec`、`test_234_the_rest_of_the_surface`、`test_235_the_channel_discipline_moves_to_authoring_time`

机器自检与工具链（46 个，406 case）：判的是跑测试的机器自己（`run_all` 的块/档/读数/停滞/锁/子树）、读数机器、`mise` 三个入口、工具链的 pin、以及仓库自己的文本规则。判词：不是产品面——它不判会话，也不判算子；删不删是另一个决定，见"需要我拍板的"第一条。

- `test_02_dsh_root`、`test_02_fixture_provenance_pins`、`test_02_fixtures`、`test_02_python_embed`、`test_02_python_pin`、`test_02_vendor_verify`、`test_60_sha256_single_implementation`、`test_61_recorded_bytes_eol`、`test_71_comments_carry_no_ticket_or_doc_pointer`、`test_81_engine_math_single_implementation`、`test_85_link_determinism_flag`、`test_86_deterministic_relink`、`test_140_the_criteria_take_no_time`、`test_141_the_counter_proofs_are_arithmetic`、`test_141_the_sources_say_it`、`test_157_the_pre_commit_hook_judges_the_comments`、`test_158_the_source_read_audit`、`test_159_the_source_tree_is_formatted`、`test_179_the_one_beat_occupancy_bench_item`、`test_267_the_read_only_bench_item_only_records`、`test_296_the_two_model_bench_item`、`test_fixture_channel_discipline`、`test_no_machine_local_paths_in_tests`、`test_readings_report`、`test_readings_report_writers`、`test_run_all_bench_machine_face`、`test_run_all_blocks`、`test_run_all_cold_start_budget`、`test_run_all_foreign_binary`、`test_run_all_lock`、`test_run_all_not_judged`、`test_run_all_parallel`、`test_run_all_perf`、`test_run_all_prestage`、`test_run_all_result_file`、`test_run_all_result_file_header`、`test_run_all_skip_path`、`test_run_all_stale_guard`、`test_run_all_stall`、`test_run_all_subtree`、`test_run_all_tiers`、`test_scratch_files_have_one_root`、`test_sha256_guard_runs_in_self_test`、`test_tools_mise_build`、`test_tools_mise_clean`、`test_tools_mise_test`

命令行与端口（15 个，124 case）：判的是命令行手势、`--help`、`--api-json`、控制口、MCP 的骨架与执行、排队请求、kill。判词：旧形状——它判的是"算子调用口之外的那几扇门"，而这一轮的承诺只从算子调用口进。

- `test_11_cli_gestures`、`test_67_help_is_visible`、`test_82_i18n_catalog`、`test_84_api_json_control_port`、`test_84_api_json_documents`、`test_84_api_json_exit`、`test_91_console_and_executor`、`test_92_control_port`、`test_92_the_preference_switch`、`test_97_mcp_skeleton`、`test_98_mcp_can_act`、`test_99_mcp_kill`、`test_101_the_queued_request_gets_its_answer`、`test_381_the_wire_runs_one_request`、`test_383_the_kill_reaches_a_stuck_host`

会话形状与声明面（23 个，144 case）：判的是"答案形状是一份声明""会话状态有几格""会话上哪些动作是算子""内部算子表随包发出""能力表""接口层不在""每个调用都到门口"。判词：旧形状——票里点名的"表等于类型""会话上有哪些方法""某一层怎么实现的"就是这一组。

- `test_112_the_mode_is_a_session_cell`、`test_122_the_answer_shape_is_one_declaration`、`test_123_session_state_shape`、`test_124_session_actions_are_operators`、`test_125_the_readings_are_their_own_operators`、`test_128_one_module_and_the_two_asking_operators`、`test_137_the_interface_layer_is_absent`、`test_142_operators_install`、`test_144_the_internal_headers_are_guarded`、`test_145_one_row_is_a_declaration_and_its_implementation`、`test_146_the_window_paths_are_whitelisted`、`test_148_the_session_actions_are_the_library_private`、`test_150_the_view_state_names_are_operators`、`test_151_the_render_core_is_the_only_way_to_draw`、`test_153_the_session_frame_and_its_device`、`test_154_the_display_switches_are_operators`、`test_182_the_internal_operator_list_ships`、`test_199_the_capability_table_lands`、`test_285_a_session_with_no_model_is_a_session`、`test_286_a_session_with_no_model_reads_the_same`、`test_380_the_python_side_grows_three_cells`、`test_384_the_door_reports_every_call`、`test_425_the_inputs_are_values_and_the_doors_are_one_place`

答案与读数（23 个，87 case）：判的是答案里多一格少一格、证据/外观离不离开普通答案、摘要是否只算一次、派生存储的预算、相位表、登记表忽略哪条臂。判词：旧形状——"缓存在不在""答案里那几格叫什么"是票里点名要删的那一类。

- `test_102_command_phases`、`test_104_edit_digest_once`、`test_105_evidence_leaves_the_ordinary_answer`、`test_106_the_appearance_leaves_the_ordinary_answer`、`test_107_nothing_replays_unless_someone_names_it`、`test_109_the_cost_stops_growing_with_the_project_size`、`test_119_nothing_replays_unless_named_in_real_time`、`test_127_the_answer_says_it_refused`、`test_312_the_warnings_keep_one_order`、`test_313_one_round_per_beat`、`test_320_the_per_model_fk_column`、`test_331_the_writes_are_in_the_key`、`test_335_the_republish_asks_each_model`、`test_337_the_overlay_is_a_template_and_an_instance`、`test_338_the_ledger_carries_the_overlay_cells`、`test_341_the_edit_digest_is_computed_once_per_version`、`test_342_the_edit_digest_key_covers_what_moves_it`、`test_349_the_product_evidence_is_encoded_once_per_version`、`test_377_the_deleted_names_move_no_answer`、`test_378_the_registry_ignores_the_reading_arm`、`test_382_the_phase_table_is_a_reading_operator`、`test_409_the_key_neighbourhood_is_the_scan`、`test_419_the_derived_store_has_a_budget`

闸门与拒绝（8 个，41 case）：判的是拒绝的落点与闸门本身（不能画的门、离屏设备建在门里、取消不进门口、无效参数退出码、伪造读数要红、清单打勾）。判词：旧形状——判的是"哪一句被拒、哪个门先开"，不是三条承诺。

- `test_166_the_textures_alpha_test_and_the_cannot_draw_gate`、`test_27_invalid_params_exit_code`、`test_284_the_product_belongs_to_the_model_it_names`、`test_295_the_offscreen_device_is_built_inside_the_gate`、`test_365_the_checklist_is_ticked`、`test_369_the_forged_reading_goes_red`、`test_371_the_forged_paints_go_red`、`test_430_the_cancel_never_enters_the_door_on_the_wire`

史与撤销（5 个，35 case）：判的是"史是一串值"、值与它那一格不分叉、一次拖拽一条撤销项、检查点。判词：混合——`test_431_the_checkpoint_writes_the_history` 是承诺（一步一层作用域），其余四条判的是史与游标的形状。

- `test_192_a_drag_is_a_beat_per_displayed_frame`、`test_203_a_drag_moves_the_selected_group`、`test_413_the_history_is_a_string_of_values`、`test_414_the_value_and_its_cell_never_fork`、`test_431_the_checkpoint_writes_the_history`

物理与烘焙（8 个，64 case）：判的是世界是资源、重力只有一个家、两臂交出的字节、同帧重跑只属于导出、导出 VMD、窗口里的物理、导出进度、原子产物。判词：旧形状——判的是世界与派生存储今天怎么被持有、烘焙今天怎么写盘。

- `test_311_the_parallel_arms_hand_over_the_same_bytes`、`test_351_the_same_frame_rerun_belongs_to_export`、`test_415_the_gravity_has_one_home`、`test_417_the_world_is_a_resource`、`test_63_export_baked_vmd`、`test_65_physics_in_the_window`、`test_68_export_progress`、`test_70_atomic_bake_products`

编辑与写门（22 个，213 case）：判的是一条门是一个函数、值门来回、控制器值只有一处、折叠成 FK、曲线能写、镜头键能写/删/拖、键落到选中的模型、新字节立刻在。判词：混合——`test_427_a_saved_project_opens_on_its_own_identity` 是承诺（同一份内容同一份字节），`test_426_one_key_gives_the_same_bytes` 也接近；其余判门的形状与落点。

- `test_241_controller_value_lives_in_one_place`、`test_244_collapse_turns_controllers_into_fk`、`test_257_the_morph_weight_becomes_something_you_can_write`、`test_269_a_key_can_extend_the_span`、`test_276_a_curve_can_be_written`、`test_278_the_typed_rotation_follows_the_fixed_axis`、`test_283_the_camera_track_has_its_own_door`、`test_389_the_camera_key_is_written_on_the_return`、`test_390_the_camera_drag_holds_a_candidate`、`test_391_the_camera_key_can_be_deleted`、`test_392_the_camera_numbers_are_editable`、`test_393_the_camera_page_is_writable`、`test_410_the_bone_key_door_is_a_function`、`test_411_the_value_doors_round_trip`、`test_412_the_controller_track_drop_is_a_door`、`test_416_the_new_bytes_are_there_at_once`、`test_421_the_key_lands_on_the_selected_model`、`test_423_the_rows_follow_the_delete`、`test_426_one_key_gives_the_same_bytes`、`test_427_a_key_write_moves_its_own_row`、`test_427_a_saved_project_opens_on_its_own_identity`、`test_429_a_bone_named_is_the_bone_numbered`

视图与帧键（73 个，595 case）：判的是窗口那一侧的一切——拍、探针、控件、像素、时间视图、结构视图、标记、相机、IK 的一半、以及"一拍就是一次调用"。判词：混合——`test_428_the_range_shrinks_and_the_cursor_stays` 的第三臂是承诺（撤销之后姿态与画面字节一致），其余 72 个判窗口与控件今天的接线。

- `test_115_menu_face`、`test_115_start_frame_hint`、`test_115_switching_and_resetting`、`test_122_the_beat_clock_keeps_its_schedule`、`test_13_gui_shell`、`test_144_the_cursor_parks_on_the_old_frame_or_the_named_one`、`test_155_the_window_run_draws_with_the_gpu`、`test_156_the_window_shows_the_grid_the_axes_and_the_handles`、`test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys`、`test_161_the_menu_turns_the_display_switches`、`test_162_the_material_segments_of_an_instance`、`test_163_the_gpu_draws_once_per_material`、`test_174_the_beat_hands_over_and_draws_in_two_cells`、`test_176_the_same_frame_beat`、`test_177_the_viewport_rebuilds_only_what_changed`、`test_178_the_camera_move_does_not_skin`、`test_180_the_batch_is_reconciled`、`test_184_the_window_takes_input_and_acts`、`test_185_the_window_readings_and_the_catch_up_seam`、`test_186_the_probe_takes_a_script`、`test_188_the_probe_is_the_python_entry`、`test_189_the_bone_line_is_a_cone_between_two_markers`、`test_190_the_row_model_reads_the_disk`、`test_191_the_structure_view_selects_only`、`test_194_the_time_view`、`test_195_the_keymap_and_the_window_key`、`test_196_the_menu_opens_the_bone_overlay`、`test_197_the_properties_follow_the_number`、`test_198_frame_stepping`、`test_201_the_candidate_waits_for_the_return`、`test_202_the_selection_is_a_set`、`test_204_the_time_view_shows_the_selected_rows`、`test_210_the_status_line_and_the_star`、`test_211_the_structure_columns_can_be_dragged`、`test_212_the_divider_between_the_viewport_and_the_time_view`、`test_213_the_structure_view_shows_the_whole_selection`、`test_214_the_time_view_draws_the_whole_selection`、`test_220_the_marker_measures_what_it_picks`、`test_221_the_marker_is_a_circle_or_a_square`、`test_231_the_marker_wears_the_colours_of_its_bone`、`test_247_the_keymap_owns_g_and_r`、`test_250_the_gesture_keeps_its_keys_wherever_the_focus_is`、`test_251_the_window_hands_the_keyboard_to_a_widget`、`test_252_the_pole_has_a_declared_direction`、`test_255_the_row_model_says_whether_a_morph_changes_the_picture`、`test_265_the_beat_stops_rebuilding_what_it_could_keep`、`test_270_the_fixed_axis_bone_draws_a_cross`、`test_275_the_panel_closes_the_cells`、`test_28_gui_screenshot`、`test_293_the_offscreen_pictures_keep_their_device`、`test_294_a_new_size_rebuilds_the_target_and_keeps_the_geometry`、`test_368_the_outline_holds_every_model`、`test_370_the_two_blues_and_the_indicator`、`test_386_the_beat_owns_the_picture`、`test_387_the_camera_row_is_the_selection`、`test_387_the_outline_switches_the_model`、`test_388_the_camera_is_in_the_viewport`、`test_394_the_view_attaches_to_the_scene_camera`、`test_395_the_attached_view_leaves_the_export_face_alone`、`test_396_the_outline_has_a_context_menu`、`test_397_the_panel_shows_only_the_page_that_applies`、`test_398_the_overlay_switch_owns_both_layers`、`test_399_the_two_drags_do_not_fork`、`test_400_the_ik_half_draws_the_chain`、`test_401_the_goal_lands_in_the_reach_band`、`test_402_the_turn_reaches_the_hand`、`test_418_the_frame_keys_follow_the_view`、`test_420_the_beat_is_one_call`、`test_422_a_render_frame_is_the_reproducible_picture`、`test_424_the_gesture_ends_with_the_call`、`test_428_the_range_shrinks_and_the_cursor_stays`、`test_59_window_wiring`、`test_62_viewport_timeline_binding`

宿主与运行方式（13 个，126 case）：判的是无窗口宿主、宿主每个数据根只活一次、跑一段脚本、退出时存盘提示、运行方式来自宿主形状、换工程前后的读数、失败换工程、新工程即出生态、持久向量的路径、视口导航。判词：旧形状——它判的是今天这层宿主的 API 与换工程的流程。

- `test_130_quit_with_save_prompt`、`test_133_the_first_windowless_host`、`test_135_the_windowless_host_edits`、`test_136_the_host_lives_once_per_data_root`、`test_138_run_script_really_runs_on_a_windowless_host`、`test_139_the_flight_can_be_held_open`、`test_403_the_run_mode_comes_from_the_host_shape`、`test_404_after_a_swap_the_readings_are_the_new_project`、`test_405_the_generation_says_the_call_changed`、`test_406_a_failed_swap_leaves_the_project`、`test_407_a_new_project_is_the_birth_state`、`test_408_the_persistent_vector_keeps_its_paths`、`test_66_viewport_navigation`

## 三条承诺的候选

入口怎么认：模块里出现 `mmdm.invoke_operator(...)` 记作算子调用口（139 个模块）；出现 `instrument_self_report` 记作器械自报（19 个）；出现 `portable_support` 记作打包产物（10 个）；`operator_script_support`（8 个）是"把名字与参数交给一段脚本，脚本按算子结论退出"，也算算子调用口那条路。

一、同一份内容同一份字节：`test_427_a_saved_project_opens_on_its_own_identity`

- 入口：算子调用口（只出现 `invoke_operator`，没有器械、没有打包产物）。模块说明里写着"这一条从算子调用口进"。
- 为什么算这一条：它判的是"一份工程存下去再打开，编辑数据的身份必须是存盘前那一刻的那一个"，说明里逐字引 ADR 0058 的"同一份内容同一份字节，解析回来是同一份内容"；四件事里还有"存盘本身不动身份"。这正是规格第一条用户故事（同一份内容永远给出同一份答案，保存的东西与别人打开看到的一样），也是票里"同一份内容同一份字节"那句话的来源。
- 次选：`test_426_one_key_gives_the_same_bytes`（7 case，同样只走算子调用口，说明里也写"这一条从算子调用口进"）。它判的是"同一把键给出相同的字节"，键是编辑数据身份 + 视图三格。它比 427 更贴"字节"，427 更贴"内容与身份"；两条都是候选，选哪一条要你拍板，不要两条都留（它们判的是同一件事的两半）。

二、一步一层作用域：`test_431_the_checkpoint_writes_the_history`

- 入口：算子调用口（只出现 `invoke_operator`）。
- 为什么算这一条：它只有一条不变量、两个臂，读的都是产品自报的读数：一段脚本（一层最外层作用域）不管写几次只有一个检查点；脚本里那几条写都是内层调用，收尾时一格都不写；口的监听者在作用域收尾时推检查点、身份没动就不推。这正是规格里"一步就是一层作用域"那一句，也正对第二条用户故事（撤销的步子与我做的动作、脚本里写的一段对齐）。
- 旁注：说明自己写着"撤销之后三份值一起回来那一条不在本模块，在 test_428"。

三、撤销之后姿态与画面字节一致：`test_428_the_range_shrinks_and_the_cursor_stays`

- 入口：算子调用口（`invoke_operator`，而且是窗口那一臂：探针按名字调算子，答案与它自己的 log 落在读数里）。
- 为什么算这一条：它的第三臂写的正是这句承诺——"撤销之后与被删之前逐字节相同：姿态与那张图都回到删之前那两枚 sha256"。姿态那一份与那张图各有自己的 sha256，两枚都回到删之前。`test_431` 的说明也把这条指给了它。
- 但它的主语不是这条承诺：模块名与说明的大半是"一条让实时范围缩小的编辑之后谁把游标收进范围"，那是一条旧形状。留下的若是它，就是整块留下、不改造（票要求"留下的都是没动过的"）。
- 第二近的是 `test_413_the_history_is_a_string_of_values`（14 case，算子调用口），它有一条 case 叫 `a_write_that_was_undone_is_the_frame_of_the_untouched_process`，但它的主语是"史是一串值"（旧形状）。如果按"主语必须是这条承诺"来卡，这一条今天没有任何模块对应，那就写"没有"——本轮不许新写一条。

## 建议删除清单

按组删，删的分母是 271 个模块 / 2021 个 case。case 数是静态数（与今天读数逐格相同）。

| 组 | 模块 | case | 处置 |
| --- | --- | --- | --- |
| 环境与打包 | 15 | 82 | 删 |
| 外部参照与夹具 | 20 | 104 | 删 |
| 机器自检与工具链 | 46 | 406 | 待拍板（见下） |
| 命令行与端口 | 15 | 124 | 删 |
| 会话形状与声明面 | 23 | 144 | 删 |
| 答案与读数 | 23 | 87 | 删 |
| 闸门与拒绝 | 8 | 41 | 删 |
| 史与撤销 | 5 | 35 | 删 4，留 `test_431`（1 case） |
| 物理与烘焙 | 8 | 64 | 删 |
| 编辑与写门 | 22 | 213 | 删 21（含 `test_426`，见拍板），留 `test_427_a_saved_project`（9 case） |
| 视图与帧键 | 73 | 595 | 删 72，留 `test_428`（10 case） |
| 宿主与运行方式 | 13 | 126 | 删 |

两个总数，取决于两处拍板：

- 主线（机器自检与工具链先留着、`test_426` 删）：删 222 个模块 / 1595 个 case，留 49 个模块 / 426 个 case（46 个机器自检 + 3 个承诺）。`tests/` 从 271 个 `test_*.py` 落到 49 个。
- 一路删到底（机器自检也删、`test_426` 也删）：删 268 个模块 / 2001 个 case，只留 3 个模块、20 个 case，`test_*.py` 只剩 3 个。

留着的那几个，逐个说理由：

- `test_427_a_saved_project_opens_on_its_own_identity`（9 case）：承诺一。走的只有算子调用口；它判"存一次盘不改变任何语义"（规格第 3 条用户故事）与"打开回来是同一份内容"（第 1 条），两件事都在这一块里，正是这一轮要的对外承诺。
- `test_431_the_checkpoint_writes_the_history`（1 case）：承诺二。一段脚本 = 一层最外层作用域 = 一个检查点，内层收尾一格不写；1 条 case 就够：说明自己写的是一条不变量、两个臂。
- `test_428_the_range_shrinks_and_the_cursor_stays`（10 case）：承诺三。撤销之后姿态与画面各自回到删之前那两枚 sha256。留的是整块，不改造；它的旧形状主语（范围与游标）跟着一起留下，这一点见拍板第三条。
- 那些名字就写着"伪造的读数要红"的模块（`test_369_the_forged_reading_goes_red`、`test_371_the_forged_paints_go_red`）不单独保留：它们是旧形状的反证，旧形状走了，反证没有对象。`test_212` 里也有一条私有判定臂，同样跟着它的模块走。

## 需要我拍板的

1. 机器自检与工具链那 46 个模块 / 406 个 case 删不删。它们不判会话、不判算子，判的是跑测试的机器（runner 的块、档、读数、停滞、锁、子树）、读数机器、`mise` 三个入口与仓库自己的文本规则。票说"只留三条"，按字面它们也在删的范围里；但删掉之后 self-test 档就是 0 个模块，`mise run test --tier self-test` 没有东西可跑，而规格的 Testing Decisions 只谈了产品判据这一面。我没有替你定。
2. 环境与打包（15）、外部参照与夹具（20）这两组删不删。它们判的是随包产物、随包文本、oracle 与真 MMD 的样本，不是会话；规格把打包与发布字节列进 Out of Scope，这一轮也不动它们。按票的"只留三条"是删，按"删的是钉住旧形状的判据"又不是非删不可。另外外部参照那一组把参照物当权威，与"现在的产品输出不是权威"同向，我倾向删。
3. 承诺一留 427 还是 426，还是两条都留。427 贴"同一份内容"（存盘/打开身份，引 ADR 0058），426 贴"同一份字节"（同一把键给出相同字节）。它们判同一件事的两半；我建议留 427、删 426，但没有把握，因为"字节"两个字在 426 那边。
4. 承诺三算不算"有"。今天没有一条模块的主语是"撤销之后姿态与画面字节一致"；唯一真的判它的是 428 的第三臂，而 428 的名字与大半说明是"范围收缩与游标"（旧形状）。两条路：整块留 428（不是改造，但旧形状的主语跟着留），或者按"主语必须是承诺"判"没有"（本轮不许新写，于是这条承诺就空着）。我倾向前者，但这是你的口径。
5. 21 个器械与 34 个支撑模块怎么办。留下的三条不读任何器械（都不出现 `instrument_self_report`），21 个 `.cpp` 与 `no_session_lender.h` 全部失去消费者，3 个 witness 与 `no_session_lender.h` 的消费者（`test_144`、`test_148`）也在删除清单里。同理 `bone_overlay_pixels`、`oracle_common`、`fixture_bytes`、`portable_support`、`api_json_support`、`build_link_set`、`control_port_support`、`swap_support`、`switch_reset_support`、`toon_lighting_support`、`two_model_project_support`、`windowless_host_support`、`readings_report_support` 等支撑模块会没有消费者；而 `tmp_root`、`not_judged`、`run_all_*`、`window_ledger`、`src_read_audit` 是机器本身要用的。删不删器械与孤儿支撑模块，票里没写。
6. 删模块必须连带清登记表，这一步要不要现在就做。`tests/run_all_collect.py` 的 `FULL_TIER_ONLY`（15 条）、`SELF_TEST_ONLY`（44 条）、`PACKAGE_STAGE_CONSUMERS`（7 条）与 `tests/window_ledger.py` 的宿主分布表都按名字点名模块，并且有"登记了但文件不存在就红"的检查（`registry_problems`、`host_distribution_problems`）；模块源码里还有 107 个 `WINDOW-MODULE:` 与 44 个 `SELF-TEST-MODULE:` 标记。按上面的清单删下去，这些登记表会点名不存在的模块，测试机器自己的登记检查会红。也就是说"删"不是只删文件，票的"没有改动任何产品代码"能成立，但测试机器那一半要跟着改，这一点票里没算进去。
