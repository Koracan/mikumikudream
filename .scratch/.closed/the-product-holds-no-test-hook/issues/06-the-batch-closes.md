# 06: 这一批收尾

**Status:** claimed

删注入这一批（01–05）落地之后：三趟整跑、与起点的读数对照、"删/留"总表、"剩下没被证明的"集中一处。

## 起点

起点是 `70727957` 之前的 main（01 开工时基于 `cb4f6835`）。整档快档起点读数用 `build/test-results/20261030T145918Z-fast-j14.txt`（2533 例全绿，那一趟是上一批收尾票跑的，与本批只差 01–05 的改动）。

## 要做的

1. 三趟整跑：`mise run test --tier fast`、`--tier self-test`、`--tier full`（`-j 14`，独占机器）。记例数、结果文件名、提交 sha。任何一趟出现 `unknown`（"the sources changed while the run was going"）就不作数、重跑。
2. `mise run readings compare <起点快档> <你这一趟快档>`：分出"只有旧文件里有的"（被删/改形的判据，逐条指到票）与"只有新文件里有的"（新增，主要是 `test_379`）。**这一批删掉的臂很多，所以"只有旧文件里有的"会明显多于前两批——逐条要有归处。**
3. "删/留"总表：把 01–05 五张票 Report 里的表合成一张，按"删掉的错误逻辑 / 留下的合法三类"两栏排，每一行写名字与一句理由。数字要报：起点 `TEST INJECTION` 27 个源文件、60 多个名字；今天几处。
4. "剩下没被证明的"集中一处。至少要有：
   - 这一批删掉的那些臂原来拦什么、现在由哪个结构保证、哪些**没人拦**（每张票 Report 里都有，逐条搬过来）。
   - `test_324` 的"一次编辑让哪一份模型失效"与 `test_62`/`test_36` 的"live 末尾跟着删末帧键的编辑走"各丢一半：构造它们需要已删的那条注入，产品面没有等价的门。
   - 留下的那几条旋钮里，哪些是"产品面"（`TIMELINE_TIME_BASE`、`MODEL_THREADS`）、哪些是"外部模拟"（`TIMELINE_WORLD_INPUT_FROM_ENV`、`EXPORT_HOLD`、`EXPORT_PROGRESS`、对话框答案、端口故障）、哪一条其实该变成产品面但没做。
   - `src/eval/motion_edit.cpp` 仍是 1505 行（>1500 的硬线），本批没动。
   - `test_379` 判的是产物里没有那句话，它不证明产品里没有"只为判据存在的分支"——那一条由各票的"删/留"表守。
5. 不改产品、不改既有判据（除了本批各票已经改过的）。

## 判据

这一票不新增判据；守门人是 `test_379` 与三趟整跑本身。

## 验收

三趟整跑绿；两张清单与"剩下没被证明的"写进本票 Report。整档要独占机器：跑之前确认没有别的 agent 在跑（我会告诉你）。

## Report

状态：完成。三趟整跑（快档 / 自检档 / 全量档）都拿到了绿；快档两趟、全量档三趟，因为第一趟各有一条抖动（第五节第 1、2 条）。分支 `hook-close`，基点 `b8ceca94`，开工后没有 merge。产品与既有判据一个字没动——`git status` 里这一批只多出本页这一处改动。

### 一、三趟整跑（`-j 14`，独占机器）

| 趟 | counts（原样） | 结果文件 |
| --- | --- | --- |
| 快档第一趟（不作数） | `counts: cases=2460 passed=2459 failed=1 errored=0 skipped=0 unknown=0 => not green` | `build/test-results/20261030T212006Z-fast-j14.txt` |
| 快档第二趟（作数） | `counts: cases=2460 passed=2460 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T212659Z-fast-j14.txt` |
| 自检档（作数） | `counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T212937Z-self-test-j14.txt` |
| 全量档第一趟（不作数） | `counts: cases=2635 passed=2634 failed=0 errored=1 skipped=0 unknown=0 => not green` | `build/test-results/20261030T214448Z-full-j14.txt` |
| 全量档第二趟（不作数） | `counts: cases=2635 passed=2634 failed=1 errored=0 skipped=0 unknown=0 => not green` | `build/test-results/20261030T215404Z-full-j14.txt` |
| 全量档第三趟（作数） | `counts: cases=2635 passed=2635 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T220346Z-full-j14.txt` |

- 六趟里 `unknown` 全是 0；没有一趟打印 "the sources changed while the run was going"。
- 每一趟的 header 都是 `@b8ceca94 … dirty=no … exe-sha256=28e4bbf2a37055d00849ce5fe996997a8ae28a45af0c0a4fbc4be88a28d45114`：同一个提交、同一份产物。
- 票面点名的起点读数**不在主检出的 `build/test-results/`**（那里 826 份读数没有它）。它在 `.dsh/wt/bp-close/build/test-results/20261030T145918Z-fast-j14.txt`（`bp-close` 那棵树，`@a87579af`，2533 例全绿；header 里 `stale_binary=no`）。
- 开工前机器上有一个别的道留下的孤儿窗口（`hook-sweep` 那棵树的 `mmdm_gui.exe`，03:52 起），量之前收了；此后每趟开工前 `tasklist` 里没有别的 `mmdm*`。

### 二、起点 ↔ 今天：`mise run readings -- compare`

```
$ mise run readings -- compare <bp-close>/…20261030T145918Z-fast-j14.txt build/test-results/20261030T212659Z-fast-j14.txt
counts: a[passed=2533 failed=0 errored=0 skipped=0 unknown=0] -> b[passed=2460 failed=0 errored=0 skipped=0 unknown=0]
value: different (2370 case(s) identical and folded; 163 case(s) only in a; 90 only in b)
```

55 个模块的例数变了。两张清单都逐条给了归处：**表 A 163 条**（只有旧文件里有的）、**表 B 90 条**（只有新文件里有的）。归处用 `git log -S <用例名> a87579af..HEAD -- tests` 逐条查出来；同一模块被两张票先后改过的行在"票"那一栏写成 `04+08` 这样。

- 表 A：本批 145 条（01 27、02 16、03 3、04 66、08 51；其中 18 条被两张票先后改过，所以按票相加比 145 多）；**另一批 18 条**——基线之后 main 上还落了 "outline holds every model" 那一批，与本批无关（`aaadb584` / `92298cca`）。
- 表 B：本批 59 条（01 17、03 6、04 4、05 1、07 4、08 27）；另一批 31 条（outline 26、外观门 5）。
- 本批的 A 与 B 成对出现，形状就是这一批的做法：**删掉"指着注入变红"的臂，在同一模块里补一条 doctored 臂**（`test_the_injected_run_turns_the_first_item_red` → `test_the_doctored_run_turns_the_first_item_red` 这类）；`test_377`/`test_378`/`test_379` 是全新模块。

表 A（163 条，只有旧文件里有的）：

| 票 | 模块 | 条数 | 用例 |
| --- | --- | --- | --- |
| 01 | test_172_the_bone_report_is_built_when_asked | 2 | test_the_physics_advance_is_the_same_in_both_arms<br>test_the_two_arms_read_the_same_bone_bytes |
| 01 | test_314_the_physics_bones_are_counted | 2 | test_the_injected_run_turns_the_first_item_red<br>test_the_injection_moves_no_other_cell_and_no_frame_byte |
| 01 | test_317_the_physics_touches_only_the_host_bones | 2 | test_the_injected_run_turns_the_first_two_items_red<br>test_the_injection_moves_no_frame_byte |
| 01 | test_334_the_whole_bone_preroll_is_red | 3 | test_the_injected_preroll_visits_the_model_without_bodies<br>test_the_injected_run_turns_the_first_item_red<br>test_the_injection_moves_no_frame_byte |
| 01 | test_359_the_box_snapshot_is_built_when_asked | 2 | test_one_geometry_per_assets_however_many_worlds_ask<br>test_the_two_arms_read_the_same_named_reading |
| 01 | test_360_the_unconditional_box_snapshot_is_red | 2 | test_the_injected_preview_turns_the_first_item_red<br>test_the_injection_moves_no_named_reading_and_no_frame_byte |
| 01 | test_364_the_eager_report_goes_red | 4 | test_a_reading_that_builds_a_row_per_body_is_red<br>test_the_injected_count_path_turns_the_three_cells_red<br>test_the_injected_preview_turns_the_first_item_red<br>test_the_two_arms_read_the_same_values |
| 01 | test_77_implicit_ground | 1 | test_removing_the_ground_makes_the_same_reading_red |
| 01+04 | test_314_the_physics_bones_are_counted | 1 | test_the_injection_says_out_loud_that_it_is_one |
| 01+04 | test_317_the_physics_touches_only_the_host_bones | 1 | test_the_injection_says_out_loud_that_it_is_one |
| 01+04 | test_334_the_whole_bone_preroll_is_red | 1 | test_the_injection_says_out_loud_that_it_is_one |
| 01+04 | test_344_an_edit_that_misses_physics | 1 | test_the_injection_says_out_loud_that_it_is_one |
| 01+04 | test_357_the_frame_cache_forgets_one_model | 1 | test_the_injection_says_out_loud_that_it_is_one |
| 01+04 | test_360_the_unconditional_box_snapshot_is_red | 1 | test_the_injection_says_out_loud_that_it_is_one |
| 01+08 | test_347_the_ik_half_counts_first | 1 | test_the_injection_says_what_it_is |
| 01+08 | test_354_the_frozen_hierarchy_goes_red | 1 | test_the_injection_says_what_it_is |
| 01+08 | test_364_the_eager_report_goes_red | 1 | test_the_injection_says_what_it_is |
| 02 | test_16_selection | 3 | test_bypass_injection_is_caught_and_named<br>test_ignore_marker_injection_is_caught_and_named<br>test_nearest_bone_injection_is_caught_and_named |
| 02 | test_256_the_candidate_knows_which_model_it_belongs_to | 1 | test_with_the_model_dimension_taken_out_the_same_reading_goes_red |
| 02 | test_257_the_morph_weight_becomes_something_you_can_write | 2 | test_a_write_that_bypasses_the_seam_is_named<br>test_the_restore_that_bypasses_the_seam_is_named |
| 02 | test_264_the_morph_rows_can_be_selected_and_their_keys_deleted | 1 | test_a_write_that_bypasses_the_seam_is_named |
| 02 | test_295_the_offscreen_device_is_built_inside_the_gate | 5 | test_a_new_device_for_every_picture_is_what_the_injected_run_reports<br>test_the_one_device_rule_of_293_goes_red_and_names_the_cells<br>test_the_product_says_it_is_injected<br>test_the_step_rule_of_293_and_294_goes_red_and_names_the_cells<br>test_the_whole_run_is_red_under_the_judging_function_of_293 |
| 02 | test_311_the_parallel_arms_hand_over_the_same_bytes | 1 | test_a_result_moved_by_one_frame_is_named |
| 02 | test_337_the_overlay_is_a_template_and_an_instance | 2 | test_every_picture_is_the_same_on_the_injected_arm<br>test_the_expansion_injection_is_red |
| 02 | test_33_write_back | 1 | test_the_bypass_injection_is_still_caught |
| 03 | test_185_the_window_readings_and_the_catch_up_seam | 1 | test_taking_the_catch_up_seam_away_goes_red_and_names_the_cells |
| 03 | test_286_a_session_with_no_model_reads_the_same | 1 | test_6_putting_the_empty_name_back_makes_it_red |
| 03 | test_64_window_input_parity | 1 | test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened |
| 04 | test_111_one_world_machinery_two_policies | 1 | test_weakening_this_one_judgment_is_red_and_names_what_it_judged |
| 04 | test_14_viewport | 4 | test_bad_instance_spec_is_refused_by_name<br>test_injection_moves_exactly_one_vertex_and_changes_the_digest<br>test_injection_syntax_error_is_refused_by_name<br>test_out_of_range_injection_is_refused_by_name |
| 04 | test_15_timeline | 2 | test_corrupted_cache_returns_the_previous_frame_and_is_caught<br>test_write_edit_injection_is_caught |
| 04 | test_16_selection | 1 | test_flip_axis_injection_is_caught_and_named |
| 04 | test_178_the_camera_move_does_not_skin | 1 | test_the_stuck_pose_identity_freezes_the_picture_and_names_what_it_judged |
| 04 | test_17_undo | 1 | test_6_the_write_edit_injection_is_still_caught_and_does_not_enter_the_stack |
| 04 | test_18_keyframing_loop | 1 | test_injection_that_always_returns_the_nearest_is_caught_and_named |
| 04 | test_200_the_drag_produces_key_space_numbers | 1 | test_G_the_arm_that_flips_the_axis_does_not_answer_like_the_correct_one |
| 04 | test_239_the_default_path_computes_no_content_digest | 1 | test_a_cache_that_answers_with_another_frame_is_caught_by_that_frame_cell |
| 04 | test_274_the_handles_follow_the_selection | 1 | test_the_counter_arm_that_always_draws_both_turns_the_first_criterion_red |
| 04 | test_277_an_empty_scene_is_a_project | 1 | test_8_putting_the_pad_back_makes_the_round_trip_red |
| 04 | test_280_the_models_can_be_reordered | 1 | test_a_position_derived_identity_makes_the_last_two_criteria_red |
| 04 | test_292_the_world_is_rebuilt_only_when_it_must_be | 2 | test_weakening_that_judgment_leaves_the_world_on_its_old_history_and_goes_red<br>test_weakening_the_world_inputs_judgment_is_red |
| 04 | test_307_the_assembly_writes_one_instance | 1 | test_the_injection_that_uses_the_batch_number_is_red |
| 04 | test_308_one_instance_at_a_time | 1 | test_the_batch_identity_injection_is_red |
| 04 | test_309_the_beat_says_how_many_vertex_streams | 1 | test_the_batch_identity_injection_is_red |
| 04 | test_310_the_batch_identity_carries_the_per_instance_poses | 1 | test_the_batch_identity_injection_is_red |
| 04 | test_324_the_cache_answers_one_model_at_a_time | 3 | test_a_doctored_cell_is_red<br>test_one_edit_loses_the_entry_for_the_model_it_names<br>test_the_injection_that_reports_one_row_is_red |
| 04 | test_326_the_account_says_which_instance_hit | 1 | test_the_batch_identity_injection_is_red |
| 04 | test_327_the_version_reads_only_the_moved_instance | 2 | test_every_beat_is_bit_identical_to_the_batch_summary_shape<br>test_the_batch_version_injection_is_red |
| 04 | test_328_the_standing_says_the_version_held | 1 | test_the_batch_version_injection_is_red |
| 04 | test_331_the_writes_are_in_the_key | 2 | test_the_injection_changes_nothing_but_those_two_cells<br>test_the_injection_leaves_the_two_writes_out_of_the_version |
| 04 | test_336_the_all_model_republish_is_red | 3 | test_the_control_arm_passes_the_criterion<br>test_the_injected_arm_is_red_and_names_what_it_reads<br>test_the_injection_changes_nothing_but_the_fk_cells |
| 04 | test_337_the_overlay_is_a_template_and_an_instance | 1 | test_a_camera_move_expands_at_most_three_records_per_bone |
| 04 | test_338_the_ledger_carries_the_overlay_cells | 2 | test_a_camera_move_rebuilds_within_the_per_bone_budget<br>test_the_three_cells_are_there_and_the_capacity_is_a_real_buffer |
| 04 | test_344_an_edit_that_misses_physics | 2 | test_the_injected_arm_moves_no_byte<br>test_the_injected_arm_turns_the_first_item_red |
| 04 | test_34_session_camera | 1 | test_the_camera_does_not_come_from_the_cache |
| 04 | test_352_the_same_frame_rerun_everywhere_is_red | 3 | test_the_control_arm_passes_the_criterion<br>test_the_injected_arm_is_red_and_names_what_it_reads<br>test_the_injection_moves_only_the_realtime_reason_and_rewinds |
| 04 | test_357_the_frame_cache_forgets_one_model | 2 | test_the_injected_arm_turns_the_first_item_red<br>test_the_two_arms_hand_out_the_same_bytes |
| 04 | test_362_the_frozen_skin_serial_is_red | 3 | test_the_control_arm_passes_the_criterion<br>test_the_model_that_did_not_move_is_red<br>test_the_second_reader_of_the_same_frame_is_red |
| 04 | test_36_session_honesty | 2 | test_play_refused_only_outside_the_live_end<br>test_probe_play_stops_at_the_live_end |
| 04 | test_40_ik_grab_gui | 1 | test_J1_failure_path_flip_axis_makes_the_gesture_fail |
| 04+08 | test_297_the_frame_cache_keeps_the_frame | 1 | test_the_control_arm_is_green |
| 04+08 | test_320_the_per_model_fk_column | 1 | test_the_product_says_the_injection_is_on |
| 04+08 | test_331_the_writes_are_in_the_key | 1 | test_the_product_says_the_injection_is_on |
| 04+08 | test_336_the_all_model_republish_is_red | 1 | test_the_product_says_the_injection_is_on |
| 04+08 | test_350_the_product_evidence_memory_holds_the_bytes | 1 | test_the_two_arms_hand_over_the_same_bytes |
| 04+08 | test_352_the_same_frame_rerun_everywhere_is_red | 1 | test_the_product_says_the_injection_is_on |
| 04+08 | test_357_the_frame_cache_forgets_one_model | 1 | test_the_control_arm_is_green |
| 04+08 | test_362_the_frozen_skin_serial_is_red | 2 | test_the_product_says_the_injection_is_on<br>test_the_two_arms_hand_over_the_same_bytes |
| 08 | test_129_one_name_two_paths | 2 | test_the_rest_of_the_run_is_unaffected_by_that_drop<br>test_with_the_cell_dropped_the_wrong_model_is_silently_adopted |
| 08 | test_270_the_fixed_axis_bone_draws_a_cross | 1 | test_counter_evidence_a_fixed_axis_that_draws_no_cross_is_caught |
| 08 | test_287_the_per_model_rebuild_counts | 1 | test_the_injection_that_reports_the_batch_count_is_red |
| 08 | test_297_the_frame_cache_keeps_the_frame | 3 | test_the_counter_proof_answers_with_the_pose_from_before_the_edit<br>test_the_injected_hit_answers_another_frames_picture<br>test_the_injection_is_loud |
| 08 | test_302_the_asset_key_is_the_file | 3 | test_a_rewritten_file_keeps_the_key_under_the_injection<br>test_the_injected_key_is_the_path_alone<br>test_the_same_file_still_reads_one_key_under_the_injection |
| 08 | test_305_the_edit_invalidates_one_model | 2 | test_a_doctored_reading_of_model_0_is_red<br>test_the_injection_that_drops_the_whole_batch_is_red |
| 08 | test_306_the_pose_number_belongs_to_its_model | 2 | test_a_doctored_pose_number_of_model_0_is_red<br>test_the_injection_that_reports_one_pose_number_is_red |
| 08 | test_312_the_warnings_keep_one_order | 1 | test_the_finish_order_injection_is_red |
| 08 | test_313_one_round_per_beat | 2 | test_the_injection_that_skins_alone_is_red<br>test_the_pool_that_starts_a_thread_per_round_is_named |
| 08 | test_320_the_per_model_fk_column | 2 | test_the_frozen_column_no_longer_sums_to_the_batch_cell<br>test_the_injection_changes_nothing_but_that_column |
| 08 | test_322_the_write_back_trip_hands_over_the_same_bytes | 2 | test_a_moved_component_is_named<br>test_the_dirty_subtrees_hand_over_the_bytes_the_whole_tree_hands_over |
| 08 | test_323_the_whole_tree_trip_is_red | 3 | test_the_first_acceptance_is_red_under_the_injection<br>test_the_frame_bytes_do_not_move_under_the_injection<br>test_the_product_says_the_whole_tree_trip_is_an_injection |
| 08 | test_343_the_edit_digest_memory_holds_the_value | 5 | test_the_control_arm_holds_one_computation_per_version<br>test_the_dump_hands_over_the_value_the_session_remembered<br>test_the_injection_line_is_the_product_s_own<br>test_the_injection_takes_the_memory_away_and_that_criterion_goes_red<br>test_the_two_arms_hand_over_the_same_digests |
| 08 | test_347_the_ik_half_counts_first | 4 | test_a_reading_that_samples_twice_a_frame_is_red<br>test_the_injection_changes_nothing_but_the_copy<br>test_the_solving_half_is_untouched_by_the_injection<br>test_the_zero_arm_is_red_under_the_injection |
| 08 | test_350_the_product_evidence_memory_holds_the_bytes | 4 | test_the_control_arm_holds_one_encode_per_version<br>test_the_dump_writes_the_same_product_in_both_arms<br>test_the_injection_line_is_the_product_s_own<br>test_the_injection_takes_the_memory_away_and_that_criterion_goes_red |
| 08 | test_354_the_frozen_hierarchy_goes_red | 2 | test_the_bone_table_change_is_red_under_the_freeze<br>test_the_freeze_changes_nothing_but_the_build_count |
| 别批-outline | test_254_the_row_identity_knows_its_model | 7 | test_switching_the_current_model_moves_every_row_of_the_structure_view<br>test_the_judgements_turn_red_on_bad_view_readings<br>test_the_product_pinned_to_the_first_model_turns_these_judgements_red<br>test_the_structure_view_shows_the_current_models_rows_and_nothing_else<br>test_the_three_row_filters_only_take_rows_away<br>test_the_time_view_aggregates_one_parent_chain_of_the_current_model<br>test_the_time_view_shows_only_the_current_models_rows |
| 别批-outline | test_255_the_row_model_says_whether_a_morph_changes_the_picture | 1 | test_the_product_pinned_to_the_global_answer_turns_the_first_judgement_red |
| 别批-outline | test_277_an_empty_scene_is_a_project | 1 | test_6_the_timeline_ends_at_zero_and_the_structure_view_holds_the_project_row |
| 别批-outline | test_285_a_session_with_no_model_is_a_session | 1 | test_5_putting_the_project_only_table_back_makes_it_red |
| 别批-outline | test_355_one_row_model_per_version | 3 | test_a_hit_hands_over_the_bytes_of_the_assembly_and_the_edit_really_moved_one<br>test_each_model_s_own_version_is_what_the_key_reads<br>test_the_premise_is_a_session_that_holds_two_models |
| 别批-outline | test_356_the_two_views_share_one_row_model | 5 | test_an_edit_that_names_model_one_leaves_model_zero_s_assembly_alone<br>test_every_ask_builds_makes_the_drag_bracket_red<br>test_the_merged_key_makes_the_model_bracket_red<br>test_the_product_says_both_injections_are_on<br>test_the_two_arms_hand_over_the_same_documents |

表 B（90 条，只有新文件里有的）：

| 票 | 模块 | 条数 | 用例 |
| --- | --- | --- | --- |
| 01 | test_172_the_bone_report_is_built_when_asked | 1 | test_a_count_that_moves_turns_the_first_item_red |
| 01 | test_314_the_physics_bones_are_counted | 3 | test_a_frame_that_pays_a_box_snapshot_turns_the_second_item_red<br>test_the_doctored_run_turns_the_first_item_red<br>test_the_doctoring_moves_no_other_cell_and_no_frame_byte |
| 01 | test_317_the_physics_touches_only_the_host_bones | 2 | test_the_doctored_run_turns_the_first_two_items_red<br>test_the_doctoring_moves_no_frame_byte |
| 01 | test_334_the_whole_bone_preroll_is_red | 3 | test_the_doctored_run_turns_the_first_item_red<br>test_the_doctored_two_model_project_is_red<br>test_the_doctoring_moves_no_frame_byte |
| 01 | test_359_the_box_snapshot_is_built_when_asked | 1 | test_a_build_count_that_moves_turns_the_second_item_red |
| 01 | test_360_the_unconditional_box_snapshot_is_red | 3 | test_the_clean_preview_is_green_first<br>test_the_doctored_preview_turns_the_first_item_red<br>test_the_doctoring_moves_no_other_cell |
| 01 | test_364_the_eager_report_goes_red | 3 | test_a_count_path_that_builds_the_bone_family_is_red<br>test_a_preview_that_builds_the_two_families_is_red<br>test_the_clean_preview_is_green_first |
| 01 | test_77_implicit_ground | 1 | test_a_reading_without_the_ground_or_with_falling_bodies_is_red |
| 03 | test_185_the_window_readings_and_the_catch_up_seam | 1 | test_a_widget_side_left_on_the_step_before_goes_red_and_names_the_cells |
| 03 | test_286_a_session_with_no_model_reads_the_same | 1 | test_6_emptying_the_value_of_one_cell_makes_it_red |
| 03 | test_377_the_deleted_names_move_no_answer | 2 | test_an_answer_left_behind_goes_red_and_names_the_cell<br>test_every_matched_cell_and_every_properties_cell_says_the_session |
| 03 | test_378_the_registry_ignores_the_reading_arm | 2 | test_a_flipped_reading_cell_goes_red_and_names_the_operator<br>test_the_operator_face_does_not_move |
| 04 | test_14_viewport | 1 | test_bad_instance_spec_is_refused_by_name |
| 04 | test_337_the_overlay_is_a_template_and_an_instance | 1 | test_a_camera_move_rebuilds_the_stream |
| 04 | test_338_the_ledger_carries_the_overlay_cells | 2 | test_a_camera_move_rebuilds_the_stream<br>test_the_cells_are_there_and_the_capacity_is_a_real_buffer |
| 05 | test_379_the_artifact_claims_no_test_injection | 1 | test_the_same_offset_carrying_another_wording_stays_green |
| 07 | test_114_the_world_keeps_running | 2 | test_a_world_that_ran_out_of_sight_turns_that_criterion_red<br>test_the_world_holds_still_while_the_window_is_out_of_sight |
| 07 | test_379_the_artifact_claims_no_test_injection | 2 | test_a_spliced_claim_turns_the_rule_red_and_names_file_and_offset<br>test_neither_delivered_artifact_carries_the_test_claim |
| 08 | test_270_the_fixed_axis_bone_draws_a_cross | 1 | test_counter_evidence_a_reading_that_counts_no_cross_is_caught |
| 08 | test_297_the_frame_cache_keeps_the_frame | 3 | test_a_hit_that_answers_another_frames_picture_is_red<br>test_a_reading_that_answers_from_before_the_edit_is_red<br>test_the_control_hit_answers_the_frame_itself |
| 08 | test_302_the_asset_key_is_the_file | 2 | test_a_key_that_only_knows_the_path_is_red<br>test_the_doctored_reading_moves_one_cell |
| 08 | test_305_the_edit_invalidates_one_model | 1 | test_a_doctored_reading_of_model_0_is_red |
| 08 | test_306_the_pose_number_belongs_to_its_model | 1 | test_a_doctored_pose_number_of_model_0_is_red |
| 08 | test_312_the_warnings_keep_one_order | 1 | test_a_reading_whose_surviving_line_is_model_1s_is_red |
| 08 | test_313_one_round_per_beat | 2 | test_a_reading_that_skins_in_its_own_round_is_red<br>test_a_reading_that_starts_a_thread_per_round_is_red |
| 08 | test_320_the_per_model_fk_column | 2 | test_the_doctored_copy_moves_no_other_cell<br>test_the_frozen_column_no_longer_sums_to_the_batch_cell |
| 08 | test_323_the_whole_tree_trip_is_red | 3 | test_a_reading_that_walks_the_whole_tree_is_red<br>test_the_clean_reading_is_green_on_the_same_criterion<br>test_the_doctored_reading_moves_one_cell |
| 08 | test_331_the_writes_are_in_the_key | 2 | test_a_save_that_left_the_state_dirty_is_red<br>test_an_account_line_that_did_not_move_is_red |
| 08 | test_343_the_edit_digest_memory_holds_the_value | 2 | test_a_dump_that_hands_over_another_value_is_red<br>test_the_dump_hands_over_the_value_the_session_remembered |
| 08 | test_347_the_ik_half_counts_first | 3 | test_a_reading_that_samples_twice_a_frame_is_red<br>test_the_doctored_reading_moves_one_cell<br>test_the_zero_arm_is_red_when_the_copy_is_reported |
| 08 | test_350_the_product_evidence_memory_holds_the_bytes | 2 | test_a_product_that_moved_one_character_is_red<br>test_two_runs_of_the_same_edit_hand_over_the_same_product |
| 08 | test_354_the_frozen_hierarchy_goes_red | 2 | test_a_reading_whose_hierarchy_never_expires_is_red<br>test_the_doctored_reading_moves_one_cell |
| 别批-110 | test_366_the_window_paints_nothing_until_the_appearance_is_named | 3 | test_the_named_batch_is_the_same_bytes_whether_the_window_sat_empty_or_not<br>test_the_naming_hands_the_sessions_own_batch_over_once<br>test_the_window_holds_nothing_until_a_request_names_the_appearance |
| 别批-110 | test_367_the_answer_that_says_it_painted | 2 | test_a_reading_that_painted_before_the_naming_turns_the_naming_criterion_red<br>test_the_two_arms_draw_the_same_bytes |
| 别批-outline | test_254_the_row_identity_knows_its_model | 7 | test_switching_the_current_model_moves_no_row_of_the_structure_view<br>test_the_four_top_level_rows_are_the_camera_and_the_two_models<br>test_the_judgements_turn_red_on_bad_view_readings<br>test_the_selected_level_shows_only_the_current_models_rows<br>test_the_structure_view_shows_every_models_rows_in_the_row_models_order<br>test_the_three_row_filters_only_take_rows_away<br>test_the_time_view_aggregates_one_parent_chain_of_the_current_model |
| 别批-outline | test_277_an_empty_scene_is_a_project | 1 | test_6_the_timeline_ends_at_zero_and_the_structure_view_holds_the_camera_row |
| 别批-outline | test_285_a_session_with_no_model_is_a_session | 1 | test_5_putting_the_project_row_back_makes_it_red |
| 别批-outline | test_355_one_row_model_per_version | 5 | test_a_hit_hands_over_the_bytes_of_the_assembly<br>test_an_edit_on_either_model_is_the_sessions_own_version<br>test_moving_the_current_model_assembles_nothing_and_moves_no_row<br>test_one_version_of_the_session_is_one_assembly<br>test_the_premise_is_a_session_that_holds_two_models |
| 别批-outline | test_356_the_two_views_share_one_row_model | 3 | test_a_drag_that_grew_a_build_reading_is_red<br>test_a_model_switch_assembles_nothing_and_moves_no_row<br>test_an_edit_on_either_model_moves_the_session_s_version |
| 别批-outline | test_368_the_outline_holds_every_model | 3 | test_1_the_empty_scene_is_the_camera_row_alone<br>test_2_the_three_models_are_three_trees_beside_the_camera<br>test_3_each_tree_is_the_rows_its_own_asset_describes |
| 别批-outline | test_369_the_forged_reading_goes_red | 6 | test_1_the_clean_reading_is_green_on_both_judgements<br>test_2_a_reading_that_claims_one_tree_is_red_and_names_it<br>test_3_a_reading_that_drops_the_last_tree_is_red<br>test_4_a_camera_row_moved_under_a_model_is_red<br>test_5_a_row_that_claims_another_tree_is_red<br>test_6_two_trees_swapped_are_red_and_name_the_order |

### 三、"删/留"总表

起点（票面记的 `cb4f6835` 之前的 main）：打印 `TEST INJECTION` 的源文件 27 个、注入名 60 多个。以本批基点 `cb4f6835` 量：**29 个文件、29 行**（一行一处）；`src` 里的 `MMDM_` 名字 147 个。

今天：`grep -rn 'TEST INJECTION' src` **零命中**（0 文件 / 0 行）；`src` 里的 `MMDM_` 名字 80 个。基点以来**从 `src` 消失的名字 69 个**：66 个删掉、2 个改名（`$MMDM_TIMELINE_INJECT_WORLD_INPUT[_FRAME]` → `$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV[_FRAME]`）、1 个是字符串被截断量出来的假名字（`MMDM_TIMELINE_SHRINK_LAST_`）；新出现的名字只有改名的那 2 个。另有 `$MMDM_EXPORT_PROGRESS=off` 这一档被删，名字本身留。

交付产物（我自己用 `bytes.count` 复核，不是 grep）：`build/mmdm.exe` 10821632 B、`build/mmdm_gui.exe` 13308928 B，两份的 `TEST INJECTION` 都是 **0 处**。

#### 3.1 删掉的错误逻辑（66 个名字 + 1 档）

| 名字 | 票 | 一句理由 |
| --- | --- | --- |
| `$MMDM_PHYSICS_ALL_BONES` | 01 | 把"这个世界只驱动挂着刚体的那几根骨"写成"每个模型的每根骨" |
| `$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT` | 01 | 把"点名才建"改成"每到一个点就建"（省下的那一份改成每次都付） |
| `$MMDM_PHYSICS_EAGER_REPORT` | 01 | 同上：刚体与关节两族行随世界一起建 |
| `$MMDM_PHYSICS_EAGER_BONE_REPORT` | 01 | 同上：骨那一族每拍重建 |
| `$MMDM_PHYSICS_STUCK_BONE_ACCESS` | 01 | 把数出来的骨访问写死成 0 |
| `$MMDM_PHYSICS_NO_GROUND` | 01 | （判后删）关掉产品自己按 profile 建的地面：同一份资产从落到 y=0 变成掉穿 |
| `$MMDM_PHYSICS_NO_POSE_SEED` | 01 | （判后删）姿态种子的两个来源互换：通道换成"静置姿态 + 上一帧写回" |
| `$MMDM_SESSION_DIRTY` | 02 | 把保存点那一格钉成给定值 |
| `$MMDM_SESSION_MODEL_NAIL` | 02 | off 让 --model 那道钉子失效 |
| `$MMDM_STATE_VERSION_STUCK_ON_WRITES` | 02 | 写点不再推进版本号 |
| `$MMDM_OPERATOR_NO_ACCOUNTING` | 02 | 让一条算子这一次不落账 |
| `$MMDM_WINDOW_NO_FRAME_CACHE` | 02 | 关掉窗口的帧缓存 |
| `$MMDM_ROW_MODEL_EVERY_ASK_BUILDS` | 02 | 每次问都重建 |
| `$MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION` | 02 | 模型自己的版本换成整批合并的版本 |
| `$MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE` | 02 | 逐形态一律写成不改变画面 |
| `$MMDM_ROW_MODEL_STAY_ON_MODEL_0` | 02 | 永远渲染第 0 号模型 |
| `$MMDM_ROW_MODEL_ZERO_MODEL_IS_A_PROJECT_ONLY` | 02 | 0 份模型时丢掉镜头那一行 |
| `$MMDM_OVERLAY_EXPAND_EVERY_DRAW` | 02 | 每 draw 在 CPU 上现展开 |
| `$MMDM_OVERLAY_SKIP_CROSSES` | 02 | 带固定轴的骨画成一块实心 |
| `$MMDM_OVERLAY_SKIP_CONTROLLERS` | 02 | 画出来的丢掉控制器那一档（画与点两个来源互换） |
| `$MMDM_PICK_IGNORE_MARKER` | 02 | 拾取只看圆心（把标记形状从判法里拿掉） |
| `$MMDM_PICK_NEAREST_BONE` | 02 | 拾取恒返回最近的一根骨（把没命中写成命中） |
| `$MMDM_EDIT_BYPASS` | 02 | 绕过唯一写回缝直接改动作 |
| `$MMDM_RESTORE_BYPASS` | 02 | 撤销那一路绕过写回缝 |
| `$MMDM_PRODUCT_EVIDENCE_FORGOTTEN` | 02 | 每次点名都说忘了 |
| `$MMDM_MODEL_COUNTS_FROM_THE_BATCH` | 02 | 逐模型那一列报整批的数 |
| `$MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH` | 02 | 同上：姿态号报整批的 |
| `$MMDM_GESTURE_IGNORE_MODEL` | 02 | 候选姿态落到每一个模型上 |
| `$MMDM_IK_HALF_ALWAYS_COPIES` | 02 | 先复制整份姿态再数约束（早退改成不早退） |
| `$MMDM_INTERNAL_IK_HIERARCHY_FROZEN` | 02 | 骨表变了也不重建层级 |
| `$MMDM_MODEL_FK_FROZEN` | 02 | 逐模型 FK 列恒 0 |
| `$MMDM_SKIN_SERIAL_FROZEN` | 02 | 每一读者都自己付一次蒙皮 |
| `$MMDM_AFTER_PHYSICS_WHOLE_TREE` | 02 | 物理写回之后整棵树重写 |
| `$MMDM_MODEL_SLOTS_FROM_THE_BATCH` | 02 | 一份模型的身份动了就丢掉每一份的状态 |
| `$MMDM_REPUBLISH_EVERY_MODEL` | 02 | 写回之后每一份都再跑一遍 FK |
| `$MMDM_MODEL_THREADS_SHIFT` | 02 | 逐模型 worker 采样上一帧 |
| `$MMDM_MODEL_THREADS_SKIN_ROUND` | 02 | 蒙皮自己单独一轮 |
| `$MMDM_MODEL_THREADS_WARNINGS_BY_FINISH` | 02 | 警告按谁先跑完合并（按模型次序换成按竞赛） |
| `$MMDM_MODEL_THREADS_SPAWN_PER_ROUND` | 02 | 每轮都新建线程 |
| `$MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME` | 02 | 每张图都重新建设备 |
| `$MMDM_WINDOW_SYNC_HALF` | 03 | 把"让控件跟上"这半条缝摘掉：控件停在旧批次上 |
| `$MMDM_WINDOW_ZERO_VIEWPORT` | 03 | 交给会话的像素对改成 0x0 |
| `$MMDM_VIEWPORT_IGNORE_GEOMETRY` | 03 | 控件尺寸变了也不重交手里那一批 |
| `$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME` | 03 | 0 份模型时把"没有模型"写成一份叫 '' 的模型 |
| `$MMDM_OPERATOR_READING_ARM` | 03 | 把算子的"读 / 做"那一格翻个面 |
| `$MMDM_QUIT_PROMPT` | 03 | 有未保存的改动时不问，照原样关窗 |
| `$MMDM_EXPORT_PROGRESS=off（只是这一档）` | 03 | 把导出进度的接线摘掉：进度格永远空着，一个"这件事没有在发生"的假读数（名字本身留） |
| `$MMDM_GIZMO_HIT_NEAREST` | 04 | 判词忽略容差、恒返回最近的手柄 |
| `$MMDM_GIZMO_DRAW_ALL_HANDLES` | 04 | 一根骨都做不到也把两族都画 |
| `$MMDM_GIZMO_FLIP_AXIS` | 04 | 把手柄轴取反 |
| `$MMDM_GIZMO_IGNORE_CONSTRAINT` | 04 | 约束恒当 Axis（把两条路换成一条） |
| `$MMDM_TIMELINE_CACHE_CORRUPT` | 04 | 缓存交出别的水：挪查表键 / 交别人的姿态 / 动过的条目照样作答 |
| `$MMDM_TIMELINE_WRITE_EDIT` | 04 | scrub 往动作里写一个键 |
| `$MMDM_TIMELINE_SHRINK_LAST_FRAME` | 04 | 装载时删掉末帧的键：只把"停在哪一帧"那一格改坏 |
| `$MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD` | 04 | 每一次编辑都判成碰到世界（把闭包退成不判） |
| `$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE` | 04 | 同帧重跑搬到实时预览 |
| `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT` | 04 | 重建判决被削弱：该重建的不重建 |
| `$MMDM_MODEL_IDENTITY_FROM_POSITION` | 04 | 身份按位置算 |
| `$MMDM_PROJECT_PAD_AN_EMPTY_SCENE` | 04 | 存盘为 0 份模型凭空补一份 |
| `$MMDM_CACHE_COUNTS_FROM_THE_BATCH` | 04 | 两格改报整批一个数 |
| `$MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY` | 04 | 一条编辑作废整条条目 |
| `$MMDM_ASSET_KEY_FROM_PATH_ONLY` | 04 | 资产按路径认（把文件的身份换成它的名字） |
| `$MMDM_EDIT_DIGEST_FORGOTTEN` | 04 | 每次点名都重算 |
| `$MMDM_VIEWPORT_CORRUPT_VERTEX` | 04 | 在产品里把一个顶点改坏 |
| `$MMDM_VIEWPORT_POSE_IDENTITY` | 04 | 冻住这一拍的姿态身份 |
| `$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH` | 04 | 逐实例身份退回整批那一个号 |
| `$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH` | 04 | 逐实例版本退回整批摘要 |

#### 3.2 留下的合法三类（13 个名字）

| 名字 | 类别 | 一句理由 | 票 |
| --- | --- | --- | --- |
| `$MMDM_TIMELINE_TIME_BASE` | 产品旋钮 | 与 --time-base 收同一组值；两条入口都走它 | 02 / 04 / 05 |
| `$MMDM_MODEL_THREADS` | 产品旋钮 | 逐模型并行开几条线程 | 02 |
| `$MMDM_FILE_DIALOG_ANSWERS` | 外部模拟 | 给对话框一个答案，让 GUI 走完一条路；25 个判据文件靠它 | 02 |
| `$MMDM_EXPORT_HOLD` | 外部模拟 | 把导出停在第一条帧进度边界等一个 go 文件；不改答案、不改字节、不改退出码 | 02 / 04 / 05 |
| `$MMDM_EXPORT_PROGRESS` | 外部模拟 | stdout 是产品自报读数的那道门；throw 让会话那一侧的回调在第五条进度上抛一次 | 03 / 05 |
| `$MMDM_EXPORT_CANCEL_AFTER` | 外部模拟 | 模拟人在第 n 条进度之后按了取消 | 03 / 07 |
| `$MMDM_WINDOW_HIDDEN_MS` | 外部模拟 | 模拟窗口被藏起来多久；读数仍是产品自己数的拍 | 03 / 07 |
| `$MMDM_CONTROL_PORT_MODAL` | 外部模拟 | 桌面上真有一个模态框挂着（端口要答此刻有模态） | 03 |
| `$MMDM_CONTROL_PORT_SEND_FAULT` | 外部模拟 | 让 send() 按顺序各失败一次：坏的是线路，不是产品 | 03 |
| `$MMDM_CONTROL_PORT_QUIT_FAULT` | 外部模拟 | answer-only：对端答了 quit 却不下线 | 03 |
| `$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV` | 外部模拟 | 换掉本会话的一份世界输入，让导出策略看见不同的水印（原 INJECT，05 改名） | 04 / 05 |
| `$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME` | 外部模拟 | 同上，指定在哪一帧换 | 04 / 05 |
| `$MMDM_SKIN_ARMS_CORRUPT` | 器械自检 | 把对照臂上一个顶点挪一格，用来证明两臂比对真的会叫 | 07 |

#### 3.3 没人判过、今天仍在产品里的 12 个名字

| 名字 | 在哪 | 今天它做什么 | 有没有票点名 |
| --- | --- | --- | --- |
| `$MMDM_PHYSICS_NO_WRITEBACK_GATE` | `src/physics/bullet_physics_stepper_internal.h` | 摘掉写回的那道门 | 01 的表外名单，没人接 |
| `$MMDM_PHYSICS_CONTINUE_RESETS` | `bullet_physics_stepper.cpp` | continue 时把世界重置 | 同上 |
| `$MMDM_PHYSICS_SNAPSHOT_NUDGE` | `bullet_physics_stepper_snapshot.cpp` | 把最快刚体的线速度 x 挪 1e-3 | 同上 |
| `$MMDM_PHYSICS_NO_INERTIA_UPDATE` | 同上 | 不重建逆惯性张量 | 同上 |
| `$MMDM_PHYSICS_SNAPSHOT_INTERVAL` | 同上 | 改快照环的间隔 | 同上 |
| `$MMDM_PHYSICS_SNAPSHOT_CAPACITY` | 同上 | 改快照环的容量 | 一张票都没点过 |
| `$MMDM_PHYSICS_SNAPSHOT_SKIP` | `bullet_physics_stepper_contacts.cpp` | 放回快照时漏掉接触状态的一部分 | 一张票都没点过 |
| `$MMDM_PHYSICS_SNAPSHOT_LIFECYCLE` | 同上 | 关掉接触生命周期 | 一张票都没点过 |
| `$MMDM_BAKE_NO_NONFINITE_GATE` | `src/bake/bake_operator.cpp` | 读它的函数就叫 `no_nonfinite_gate_red_arm()`：关掉产品自己的非有限数那道门 | 一张票都没点过 |
| `$MMDM_SESSION_HOST_CLAIM_HOLD` | `src/cli/session_host.cpp` | 抢端口文件之前先睡一段 | 一张票都没点过 |
| `$MMDM_SESSION_HOST_PUBLISH` | 同上 | `silent`：宿主不报自己那行端口 | 一张票都没点过 |
| `$MMDM_UI_LANG_CLICKS` | `src/gui/entry_commands.cpp`、`src/gui/window_probe.cpp` | 模拟"人在语言按钮上点了几下" | 一张票都没点过 |

前 9 个是"错误逻辑分支"那一类（读它、跳一步、把结果写错），后 3 个更像外部模拟，但一个也没有票判过。它们今天**都不再打 `TEST INJECTION`**（措辞早就写着 "This switch exists only to give … a red arm; no production entry point sets it"），所以 `test_379` 与任何按字面量扫的验收都看不见它们；它们的名字仍在两份产物字节里（第五节第 3 条给了逐名计数）。顺带核准：`$MMDM_GIZMO_WIDGET_CORRUPT` 与 `$MMDM_SKIN_ARMS_CORRUPT` 有票判过（08 判前者为外部模拟、07 判后者为器械自检），不在这 12 个里。

### 四、剩下没被证明的

#### 4.1 这一批删掉的臂：原来拦什么、现在谁保证、谁没人拦

| 来源 | 没人拦的东西（今天的保证） |
| --- | --- |
| 01 | "按需建的骨报告 / 骨行与逐拍重建逐字相同"、"两臂的物理推进相同"、"按需建的盒快照与'每到一个点就建'逐字相同"、"两个世界共用一次关节几何"、"刚体与关节两族随世界一起建时字节不变"、"预滚只走宿主骨而字节与走全部骨逐位相同"、"真的没有地面时球会掉穿"、"注入自报身份"——8 条全没人拦；产品里只剩一条路，那是结构保证，不是判据 |
| 02 | "将来有人重新引入一条绕过算子的写回路径"、"`GestureOverride::belongs_to` 的比较被改回恒真"、"缓存命中时交出的字节与重算的字节不一致"（`test_62` 那条连正控一起删） |
| 03 | "像素对缺席时装配那一步悄悄往下跑、不按名拒绝"（`test_66`/`test_64` 连正控一起删；产品里只有一处 `sync_viewport_size()`，判据造不出 0x0 的前提）；`the_viewport_pixels_moved()` 今天没有判据读者 |
| 04 | "将来有人再加一条现展开的路"（`test_337`/`test_338`）、"按请求改顶点的路"（`test_14`）、"轴取反"（`test_16`/`test_200`/`test_40`）、"容差比较被拿掉"（`test_18`）、"`the_families_to_draw` 写成恒真"（`test_274`）、"加一条削弱"（`test_111`/`test_292`）、"存盘补一份"（`test_277`）、"按位置算身份"（`test_280`）、"缓存交出别的帧"（`test_15`/`test_34`/`test_239`）、"逐实例身份 / 版本退回整批"（`test_307`–`310`、`test_326`–`328`）、`warn_codes` 那一格（连生产者一起删） |
| 08 | "写回之后那一趟交出的世界矩阵 / 顶点 / 姿态水印与走整棵树逐位相同"（`test_322` 整模块删）、"那条注入只改那一格、不改字节"那一半（`test_297`/`test_343`/`test_350`/`test_347`/`test_354`/`test_323`）、"注入自报身份"全部、`test_270` 的"产品真的不画十字"（只剩同一张图四档互咬）、`test_350` 的"记忆化命中时交出的字节与重新编码相同"、`test_343` 的"命中时算出的值与重算相同"、`test_312`/`test_313` 的"并行调度真的按模型下标合并、真的不每轮新建线程" |
| **09** | **实时预览从无到有的第一笔画**：今天它仍要一份点名过的命令（或拖游标、或点名外观）来装上，常驻拍只交"手里那一批"的下一拍；把那条缝整条删掉，`test_122`（一次交接都不读）与 `test_110`（它的窗口在导出预览、又先点了名）都仍然绿。另外"**世界在推、画面不在动**"是一个合法中间态（脚本打开夹具、没人点名时正是这样），判据里没有一条读它，既没被判绿也没被判红 |
| **10** | "**窗口回来之后世界迟迟不走**"与"世界在窗口还没回来之前就走了半步"里**开始时刻**那一半（原 `hidden_start_problems`，它数的是端口轮询格数＝负载）；"窗口一直没回来"也一起没人拦（原来由 `polls_at_start < 0` 说）；"藏起来的时长够不够长"没有判据读者（`HIDDEN_MS` 仍是喂给端口的那一格）；留下的那条判 0 判不了"读数倒退"（`held` 为负同样会红） |

跨票的一条：01、02、04、08 换的 doctored 臂都只证明"判词对那一格敏感"，**不证明产品不会走错路**——那一条今天由"产品里只剩一条路"这个结构事实保证，不是判据。

#### 4.2 `test_324` 与 `test_62`/`test_36` 各丢的一半

- `test_324`：丢了"一次编辑让哪一份模型的条目失效"那一半（A 的编辑半、C 整条）与两条注入反证、一条改坏读数的反证。构造它需要"scrub 往动作里写一个键"那条注入（`$MMDM_TIMELINE_WRITE_EDIT`）；产品面里 `--edit-key` 是另一条门，判同一件事的是 `test_357` 与 `test_305`，今天 `test_324` 只剩"静的那一趟"里逐模型那两格。
- `test_62` / `test_36`：丢了"live 末尾跟着删末帧键的编辑走、而装载记录不动"。构造这两格不同需要"装载时删掉末帧的键"那条路（`$MMDM_TIMELINE_SHRINK_LAST_FRAME`），今天产品面里没有等价的门，判不了。

#### 4.3 留下的旋钮里，该变成产品面但没做的

02 与 04 的票面都写着"要么变成真正的产品面（进 `--help`、有文档），要么用别的门替掉，要么那条判据删掉"。三件都没做，今天仍是只有判据看得见的环境变量：

- `$MMDM_EXPORT_HOLD`（把导出停在进度边界等一个 `go` 文件）
- `$MMDM_FILE_DIALOG_ANSWERS`（给对话框一个答案，25 个判据文件靠它）
- `$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV` / `_FRAME`（换掉本会话的一份世界输入）

05 与 07 只改了这几条（与 `EXPORT_PROGRESS` / `EXPORT_CANCEL_AFTER` / `WINDOW_HIDDEN_MS` / `SKIN_ARMS_CORRUPT`）的措辞，让它们不再自称 test injection——措辞对了，产品面这件事仍然欠着。另外"产物里也不许出现任何一个注入名"这半句今天**没有任何守门人**：`test_379` 只搜那 14 个字节。

#### 4.4 `src/eval/motion_edit.cpp` 仍是 1505 行

`wc -l` = 1505，越过 `AGENTS.md` 的 1500 行硬线 5 行；本批没动它（拆它要动 `src/eval` 的概念边界，不在任何一张票的射程里）。

#### 4.5 `test_379` 的边界

`test_379` 判的是**两份产物的字节里没有 `TEST INJECTION` 这句话**（A 臂）；B 臂从外面伪造一段字节证明尺子会叫；C 臂证明换一种同样合法的措辞仍然绿。它**不证明**产品里没有"只为判据存在的分支"：3.3 那 12 个名字就是今天仍在产品里、仍在产物字节里、而 `test_379` 一个都判不到的东西。这一条只能由各票的"删/留"表守，本节就是那张表的落点。

#### 4.6 `tests/` 里还留着历史清单

66 个已删名字里有 **32 个**仍在 `tests/` 的 **45 个文件**里出现（docstring 与"跑之前先把这些名字清掉"的元组）。08 已经机械扫掉 627 处，剩下的都是散文；清不存在的环境变量是无操作，不影响任何读数。`test_377`/`test_378` 里那几个已删名字是**故意**留的（它们判的正是"已删的名字不改答案"）。

### 五、这一趟里发现的真问题

1. **`test_367` 的"两臂画出同一批字节"会以 1 个像素的幅度抖。** 快档第一趟红在 `test_the_two_arms_draw_the_same_bytes`：split 臂 `315de9a1…`、one-step 臂 `30f04a99…`；全量档第二趟反过来（split `30f04a99…`、one-step `315de9a1…`）。把两次的 PNG 解出来逐像素比：`702×529`、**只有 1 个像素不同**（`(336,473)`：`(212,212,212)` vs 背景 `(63,63,63)`），两张都是 1114756 B。同一个会话里连画 6 张，sha 逐次相同；两扇空闲窗口各画 6 张，互相同。两臂的 `identity` 与 `batch_sha256` 一直相同（断言在前面，过了）。探针对照：这类窗口的 `render_device` 是 **gpu**（D3D11），`device=cpu` 那一张是另一个 sha（`bfc8961f…`）。结论：不是世界动了、也不是姿态不同，而是**两个独立进程的 GPU 光栅化在一个三角形边缘像素上覆盖判定不同**；这条判据断言的"两次独立渲染逐字节相同"产品并不保证。411 份历史读数里此前一次没红过（主检出最近三趟都是 `30f04a99`）；今天 7 趟带窗口的跑里红了 2 次（快档第一趟、全量档第二趟），另 5 趟绿。**我没有改它**（本票不许改判据）：可选的三条路是比到 1 像素容差、那一跑固定 `device=cpu`、或只判 `identity`/`batch_sha256` 而删掉图片字节那一条。
2. **`test_155` 的 `--session start` 偶发 rc=1 且一个字都不留。** 全量档第一趟：`test_155::TheCommandLineHostStillDrawsWithTheCpuTest` 的 `setUpClass` 抛 `--session start did not print a start line: rc=1 stdout='' stderr=''`；模块单跑 10/10 绿，同模块其余 9 条在那一趟全绿。空输出说明子进程在打印任何一行之前就退了（不是端口/数据目录被拒——那种情况产品会打一行拒绝）。与第 1 条同一天、同一台机器、同一种 14 并发下各出现一次。
3. **产品里仍有 9 个"只为给判据一条红色手臂"的开关，名字就在交付产物字节里，没有任何票判过。** 3.3 那几处代码自己就叫 `no_nonfinite_gate_red_arm()` / `no_inertia_recompute_red_arm()`；01 的票面把它们列成"属于同批别的票"，而 02/03/04/05/07/08 都只动了自己那一片，于是没人接。`spec.md` 里"交付的 exe 里不许出现任何一个注入名"这一半今天没有守门判据，`test_379` 也判不到。逐名计数（`bytes.count`）：`build/mmdm.exe` 里 `CONTINUE_RESETS` 1、`NO_WRITEBACK_GATE` 1、`SNAPSHOT_NUDGE` 2、`NO_INERTIA_UPDATE` 2、`SNAPSHOT_INTERVAL` 2、`SNAPSHOT_CAPACITY` 2、`SNAPSHOT_SKIP` 2、`SNAPSHOT_LIFECYCLE` 1、`BAKE_NO_NONFINITE_GATE` 1、`SESSION_HOST_CLAIM_HOLD` 1、`SESSION_HOST_PUBLISH` 1；`build/mmdm_gui.exe` 里同样这 11 个，再加 `GIZMO_WIDGET_CORRUPT` 1、`UI_LANG_CLICKS` 2、`SKIN_ARMS_CORRUPT` 1。
4. **01 的 Report 有一条事实错误，值得记下来**：它说快照那一族"仍读环境变量、仍打印 `TEST INJECTION`"。实测 `cb4f6835` 上 `src/physics` 只有 `bullet_physics_stepper_assembly.cpp` 的 3 行（全文 `src` 29 行），快照那一族的警告当时写的就已经是 "This switch exists only to give … a red arm; no production entry point sets it"。也就是说：**这一族从来不在"按字面量扫"的验收里出现过**，这是它活到今天没被任何人判过的机制。
5. **票面点名的起点读数不在主检出里**（在 `bp-close` 那棵树）。下一批若还要按"起点 ↔ 今天"对照，起点文件得从工作树里取；主检出的 `build/test-results/` 会被别的工作树写自己的结果。

### 六、边界与自检

- 只在末尾追加了本页 Report。产品（`src/`）与既有判据（`tests/`）**一个字节没动**；`git status --porcelain` 里只有本页。
- 没有 `worktree` / `push` / `rebase` / `amend`，也没有 `stash`；没有 merge。主检出只读（读了它的 `build/test-results/` 与 `bp-close` 的读数，没有写它）。
- 为了定位第五节第 1 条，我在 `.dsh/logs/`（被 gitignore 的临时区）写了两支探针与几份跑测试的日志；它们不属于仓库，也不在提交里。

### 七、`mise run lint`

`mise run lint`（`python scripts/lint/source_hygiene.py --all`）退出码 0，无输出。

## 主控补记：09/11/12 之后的最终形状

这一节由收尾票 13 追加在末尾：上面 383 行连同 `Status:` 一个字没改（本页 Status 仍是 claimed）。基点 `718254f5`（`main` 与 `hook-close2` 同一提交，`b8ceca94` 是它的祖先），开工后没有 merge。三趟整跑由主控在这台机器上独占跑（`-j 14`）；票 13 的边界是"不改产品、不改判据"，所以这一节只有读数与归属。

### 一、三趟整跑（`-j 14`，独占机器）

| 趟 | counts（原样） | 结果文件 |
| --- | --- | --- |
| 快档 | `counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T232342Z-fast-j14.txt` |
| 自检档 | `counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T232552Z-self-test-j14.txt` |
| 全量档 | `counts: cases=2633 passed=2633 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T233826Z-full-j14.txt` |

- 三趟 `unknown` 全是 0，三份日志里都没有 "the sources changed while the run was going"；没有一趟重跑。
- 每趟 header 都是 `@718254f5 … dirty=no … exe-sha256=2e07835b6198926c377ba1cfe8fb33286e177504a2f68f23ad489ee583af7c9e`（`stale_binary=no`）。
- 与上面那三趟（2460 / 401 / 2635）相比：快档 -2、自检档持平、全量档 -2。两个 -2 是同一件事：11 删 6 条臂、补 4 条（第三节逐条给了名字）。
- 09 的 Report 里那条"整档快档 2462"与本表不能相减：它那一趟的基点是 `cb160ace`，与 06 那趟的 `b8ceca94` 不成祖先关系（两条线各带各的改动）。可比的是 `b8ceca94`（2460）与 `718254f5`（2458）。
- 12 第五节记的那条 `test_155` 的 `--session start` 偶发 rc=1，这一趟全量档没有再出现（`errored=0`）。

### 二、两份交付产物里还留着几个开关名（`bytes.count`，主控自己复核）

| 产物 | 字节 | 06 §3.3 那 12 个名字里还剩几个 | 处数 | 另外两个是 07/08 判过的 | `TEST INJECTION` |
| --- | --- | --- | --- | --- | --- |
| `build/mmdm.exe` | 10809856 | **4**：`SNAPSHOT_INTERVAL` ×2、`SNAPSHOT_CAPACITY` ×2、`SESSION_HOST_CLAIM_HOLD` ×1、`SESSION_HOST_PUBLISH` ×1 | **6** | 0 | 0 |
| `build/mmdm_gui.exe` | 13295616 | 3：`SNAPSHOT_INTERVAL` ×2、`SNAPSHOT_CAPACITY` ×2、`UI_LANG_CLICKS` ×2 | **6** | 2：`GIZMO_WIDGET_CORRUPT` ×1、`SKIN_ARMS_CORRUPT` ×1 | 0 |

- 11 记的 `mmdm_gui.exe` "5 个名字 / 8 处"就是上表那一行的 3 + 2，**那 5 个里有两个不在 12 个里**（它们是 07/08 已经判过的器械自检 / 外部模拟）。按 12 个那把尺子数，gui 是 3 个 / 6 处。两个数都对，只是分子不同。
- 11 判成"删"的那 7 个名字（`NO_WRITEBACK_GATE`、`CONTINUE_RESETS`、`SNAPSHOT_NUDGE`、`NO_INERTIA_UPDATE`、`SNAPSHOT_SKIP`、`SNAPSHOT_LIFECYCLE`、`BAKE_NO_NONFINITE_GATE`）在两份产物里都是 **0 处**——那正是 `test_379` 的 A2 臂判的东西。
- 留在字节里的每一个名字都落在 06 §3.2 那"合法三类"里：2 条是快照环的配置面（`SNAPSHOT_INTERVAL` / `SNAPSHOT_CAPACITY`），3 条是外部模拟（`SESSION_HOST_CLAIM_HOLD` / `SESSION_HOST_PUBLISH` / `UI_LANG_CLICKS`），2 条是器械自检（`GIZMO_WIDGET_CORRUPT` / `SKIN_ARMS_CORRUPT`）。两份合起来是 **7 个不同的名字 / 14 处**（4 + 5 = 9 会把同一批名字数两遍）。
- 把 §3.2 那 13 条也算进来，两份产物的全貌是：`mmdm.exe` **13 个名字 / 26 处**、`mmdm_gui.exe` **17 个 / 43 处**（`FILE_DIALOG_ANSWERS` 9 处、`TIMELINE_WORLD_INPUT_FROM_ENV` 7 处……），没有一条是判成"删"的。
- 两份产物的字节数（10809856 / 13295616）与 11 量到的"改之后"逐字节相同：12 只动判据，产品面一个字节没动，这一条从字节数上对得上。
- 全量档还会建第三份产物 `build/portable-build/mmdm.exe`（10810368 B）：它是 `mise run pack` 的输入，不在 `test_379` 眼里的"那一对"里；我顺手数了它，同样是 4 个名字 / 6 处、`TEST INJECTION` 0。

### 三、06 那两张清单：只有这十条归属变了

复算（同一条命令、同一份起点读数）：

```
$ mise run readings -- compare <bp-close>…20261030T145918Z-fast-j14.txt build/test-results/20261030T232342Z-fast-j14.txt
counts: a[passed=2533 failed=0 errored=0 skipped=0 unknown=0] -> b[passed=2458 failed=0 errored=0 skipped=0 unknown=0]
value: different (2364 case(s) identical and folded; 169 case(s) only in a; 94 only in b)
```

- 原表的 163 / 90 与今天的 169 / 94 做集合差：**163 里没有一条离开，90 里也没有一条离开**；两张表各只是多了几条。所以原表的每一行归属都还成立，替它说话的是下面这十条。
- 表 A（163 → 169）多出来的 6 条，全部是 11 判成"删"的臂，归属从此是"11 删掉"：`test_290` 的 `test_a_restore_that_skips_the_inertia_recompute_is_caught_and_named` 与 `test_a_snapshot_whose_fastest_body_was_moved_by_1e_3_is_caught_and_named`、`test_303` 的 `test_leaving_one_part_of_the_contact_state_out_is_caught_and_named` 与 `test_the_switch_off_is_the_world_of_before_this_state_set`、`test_304` 的 `test_the_switch_off_reads_like_the_world_of_before_this_state_set`、`test_77_non_finite_readings` 的 `test_without_the_gate_the_non_finite_lands_in_the_channel`。06 那两趟里它们"两边都在"，所以两张表都不列它们。
- 表 B（90 → 94）多出来的 4 条，全部是 11 补的臂与尺子：`test_379` 的 `test_neither_delivered_artifact_carries_a_judged_switch_name`（A2）、`test_every_judged_switch_name_spliced_in_turns_the_rule_red_and_names_it`（B2）、`test_the_same_offset_carrying_a_kept_switch_name_stays_green`（C2），以及 `test_77_non_finite_readings` 的 `test_the_gate_names_the_refusal`（从外面伪造带 NaN 的资产，产品必须拒绝写回并点名）。
- 12 一个用例名都没动：它重写的是表 B 里"别批-110 | `test_367_the_answer_that_says_it_painted`"那两行之一的 `test_the_two_arms_draw_the_same_bytes`。名字与归属不变，内容钉到 `--device cpu` 并加了一条"这一臂真的跑在 cpu 上"的前提；模块的转录变了、行数仍是 13。06 §五第 1 条那个"1 个像素的抖"因此关掉——那条断言不再要求跨进程 GPU 像素逐字节相同。
- 09 与 10 也没有改用例名：06 那趟到今天这趟的差异就是"6 去 4 来"，没有改名。

### 四、09/11/12 各自新增的「没人拦」与「从今天起不担保」

11 的三条（都随开关一起消失）：

- **一份放回去的快照坏了一格时，产品自己的兜底会不会叫**：原来由 `test_290` 两条 + `test_303` 一条拦（`SNAPSHOT_NUDGE` 把最快刚体的速度挪 1e-3、`NO_INERTIA_UPDATE` 不重算逆惯量张量、`SNAPSHOT_SKIP` 少放回接触状态的一部分），随三个开关整条删。今天产品里只剩"永远放回完整接触状态、永远重算逆惯量张量、不挪任何速度"这一条路——那是结构保证，不是判据；要重新立它，得有一条能让世界从外面坏掉的门，今天没有。
- **关掉整套接触状态之后的世界**（环 64、间隔 10、没有字节格）：那个世界在产品里已经不可达（`SNAPSHOT_LIFECYCLE` 删了），原来由 `test_303` / `test_304` 各一条判它的读数。判不了，也不需要判。
- **拿掉写回闸门之后 NaN 会落进姿态通道**：不可达（`NO_WRITEBACK_GATE` 删了）；今天判的是反面——带 NaN 的资产会被拒绝写回并且点名（`test_77_non_finite_readings` 的 `test_the_gate_names_the_refusal`）。
- 顺带一条：烘焙那条非有限门**从来没有判据拦过**（`BAKE_NO_NONFINITE_GATE` 那条红臂是空跑的，没人读它的读数），随开关一起删没丢覆盖；今天由"拒绝烘焙并点名"与"被拒的那一趟不落产物"两条正控判。

12 的一条：

- **两次独立进程的 GPU 像素逐字节相同**从今天起没有人担保，而且不是"暂时没人判"：产品交给驱动的只有几何、相机与三个显示开关，覆盖判定的浮点结果属于驱动的多边形规则（06 §五第 1 条量到的就是同一张卡同一个驱动、`702×529` 里 `(336,473)` 一个像素之差）。cpu 光栅化担保得了（`test_152` 判同一份命令两趟），所以那一臂钉在 `--device cpu` 上；钉不到的地方，那条断言就删掉，而不是放松成容差。`test_155` 仍判"一扇 GPU 窗口上的 `render_frame` 图"（renderer / backend / adapter、四角是背景、画面里不止背景、cpu 与 gpu 落在同一处），但跨进程逐字节相同今天没有、也不该有。

09 的两条：

- **实时预览从无到有的第一笔画**：今天仍要一份点名过的命令（或拖游标、或点名外观）把它装上；常驻拍只交"手里那一批"的下一拍。将来有人把那条缝整条删掉，`test_122` 依旧绿（它一次交接都不读），`test_110` 也依旧绿（它的窗口在导出预览、实时那一半也先点名了）。
- **"世界在推、画面不在动"是一个合法中间态**：脚本打开夹具、没人点名时正是这样——世界每拍推进、一次也不交。判据里没有一条读它，所以这个状态既没被判绿也没被判红。

### 五、这一趟里量到的别的事

1. 06 §4.4 仍成立：`src/eval/motion_edit.cpp` 仍是 1505 行（越过 1500 的硬线 5 行）。
2. `src` 里 `TEST INJECTION` 仍是 0 行；`MMDM_` 名字从 80 减到 **73**——少的 7 个就是 11 删的那 7 个。
3. 11 §七第 6 条仍成立：`src/core/physics_snapshot.h:189` 那三行注释还写着"只在 contact-lifecycle 那套状态开着时才量"，而那套状态今天永远开着，这句话是空话（`src/core` 不在任何一张票的可动边界里）。
4. 11 删掉的 7 个名字仍出现在 `tests/` 的 9 个 `.py` 里（`preroll_host_bones_support.py`、`test_111`、`test_290`、`test_291`、`test_292`、`test_303`、`test_304`、`test_379`、`test_77_non_finite_readings`；这些 `.py` 里共 27 处）。清一个不存在的环境变量是无操作。
5. 09 的 2462、11 的 2458、12 的 2458 不是同一条线上的快档：三趟的基点分别是 `cb160ace` / `3d4fd02b` / `74b9c4b2`。今天这趟（`718254f5`，2458）与 06 那趟（`b8ceca94`，2460）才是一对可减的读数。

## 主控补记二：14/15 之后

这一节由收尾票 15 追加在末尾：上面 457 行连同 `Status:` 一个字没改。基点 `880ed58e`（票 14 的提交是 `bc45f7cf` / `996a001b`，票 15 的删除在其上）。三趟由这一棵树独占跑（`-j 14`、`--no-build`），构建先做过：`mise run build` 出 `build/mmdm.exe` 与 `build/mmdm_gui.exe`，`mise run portable-build` 出 `build/portable-build/mmdm.exe`。

### 一、三趟整跑（`-j 14`，独占机器）

| 趟 | counts（原样） | 结果文件 |
| --- | --- | --- |
| 快档 | `counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261031T003305Z-fast-j14.txt` |
| 自检档 | `counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261031T003514Z-self-test-j14.txt` |
| 全量档 | `counts: cases=2633 passed=2633 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261031T004433Z-full-j14.txt` |

- 三趟 `unknown` 全是 0；三份 header 都是 `@880ed58e … dirty=yes … exe-sha256=ce29d7229296c38853989e2e5caf90c9b67f7ce32aae531330f2c56ccfd47eea`（`stale=no`），dirty 就是这页与 `tests/test_141*`、`tests/test_111*` 上还没提交的删除。
- 三个数与 13 那趟（2458 / 401 / 2633）逐格持平：15 只删了一条判不到东西的探针，没有动任何读数。
- 这一棵树新开时 `build/` 不存在：便携产物建起来之前先跑过一趟快档，读数 `counts: cases=2458 passed=2452 failed=0 errored=0 skipped=6 unknown=0 => green`（`build/test-results/20261031T002338Z-fast-j14.txt`），6 条 skip 全是 `test_379` 整个模块（下一节那条路）；上表取的是便携产物在场的那一趟。

### 二、第三份产物那一臂（票 14）

- `test_379_the_artifact_claims_no_test_injection.py` 的 A/A2/B/B2/C/C2 现在都遍历三份：`build/mmdm.exe`、`build/mmdm_gui.exe`、`build/portable-build/mmdm.exe`（取 `$MMDM_PACK_EXE_DIR`；`$MMDM_EXE` 已经指着便携那份时不重复判）。
- 这一趟盘上的三份是 10809856 B / 13295616 B / 10810368 B；`[T379] the artifact under judgement:` 与三条 A2 都点名三份路径，第三份与另两份一样：判成"删"的那 7 个名字 0 处（A2）、`TEST INJECTION` 0 处，B/B2 在偏移 5405184 塞进去后必红、C/C2 在同一偏移仍绿。
- 不存在时的口径：`artifact_bytes()` 在 `setUpClass` 里抛 `SkipTest`，整个模块 6 条一起 skip（不是只把第三臂标灰），理由行带三样东西——缺的是 `build/portable-build/mmdm.exe`；三份候选按顺序标 present/present/missing；取回命令 `mise run portable-build`（另附 `$MMDM_EXE` 与 `$MMDM_PACK_EXE_DIR` 的实际取值）。上面那趟便携缺席的快档就是它：skip 计数与理由行都在，不是静默绿，但 `build/` 那一对也不以绿记账。

### 三、最后一条空探针的删除（票 15）

- `tests/test_141_a_run_keeps_no_window.py` 的 `TheContinueOnTheSameFrameEntryTest.setUpClass` 原来在正常 `continue_probe()` 之后又跑一趟 `continue_probe({CONTINUE_RESET_ENV: "1"})`，只断言 rc=0 与 JSON 非空，再打一行 `[T111] the reset counter-proof: …`。`$MMDM_PHYSICS_CONTINUE_RESETS` 在票 11 已随开关删掉，设一个不存在的变量是无操作：那一趟与第一趟走同一条路，rc 与非空在第一趟里已经断言过 —— 它什么都没判。
- 删掉的是那条 `continue_probe(...)` 与它的两行断言、那行 print、import 里的 `CONTINUE_RESET_ENV`；`test_111` 里 `CONTINUE_RESET_ENV = "MMDM_PHYSICS_CONTINUE_RESETS"` 最后一个用它的人就在上面，常量一并删。没有改读数、没有改别的断言、没有加任何 `$MMDM_*` 开关。
- 删完之后同一件事由谁保证：continue 那一半仍由 `test_141` 的 `test_the_same_frame_continues_without_moving_the_world_frame` / `test_the_world_takes_exactly_k_more_substeps_and_reports_no_rewind` 判（`world_frame`、`steps`、`continue_steps_delta`、`stepper_steps`）；"这个开关名不在交付产物里"由 `test_379` 的 A2 臂判（那 7 个名字里有 `CONTINUE_RESETS`，三份产物都是 0 处）。没有别的空白：那个开关今天没有产品面可判。

