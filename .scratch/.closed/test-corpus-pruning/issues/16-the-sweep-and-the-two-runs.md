# 16: 收尾：辅助件清扫、引用清扫与三次整档

**What to build:** 删完之后的收账。只服务被删用例的冻结产物、字节常量、假的旧产品、只在某一条里出现的 helper 一起清掉；指向已删模块的散文（准则、ADR、票里的点名、窄跑例子，以及那处指着已不存在的基线臂的陈旧交叉引用）改掉；然后三档各绿一次，把删前删后量出来。

**Blocked by:** 07, 08, 09, 10, 11, 12, 13, 14, 15.

**Status:** done

- [x] 只服务被删用例的辅助件清掉，自检档的孤儿 helper 与 scratch 单落点仍绿
- [x] 指向已删模块的散文改掉，一处不留（含那处陈旧交叉引用）
- [x] 三档各绿一次：快档、全量档、自检档，贴三份读数路径
- [x] `mise run readings -- compare` 的删前与删后计数写进票面，并核"删掉 ≥2068、并集 ≤2067"
- [x] 每档的模块数与用例数，以及"整份删掉的模块"最终清单，记在 Comments
- [x] 若某条删除暴露出产品真缺陷，它另立一票，不在本票里顺手修（清单在下面「暴露出来的事」）

## 辅助件清扫（第一格）

扫描与复核：把 `tests/*.py`、`tools/*.py`、`mise-tasks/*.py`、`src/**/*.cpp` 的文本拼起来按
`[A-Za-z_][A-Za-z0-9_]*` 数词频，再看 `tests/*.py` 里每个 `^def ([a-z][A-Za-z0-9_]*)` 的计数是否 ≤ 1
⇒ 138 个。每个再 `git grep -n -w <名字>` 全仓（tests、tools、mise-tasks、src、docs、mise.toml、
`.scratch/`）核一遍：只剩 def 那一行的才删。

删掉 125 个函数 + 34 个只被它们用的模块级常量，分 71 个 tests 文件（另加 test_140 登记表里两行），
净 -1656 行（1657 删 / 1 改：那处散文收窄）。没有删任何 `def test_`
（`git diff -U0 -- tests | grep '^-def test_'` 为空），也没有新增。

- 票面扫描直接命中的函数：117 个。
- 级联函数 8 个：票面扫描时它们计数 = 2（def + 唯一调用者），而那个调用者本身就是被删的那一行，
  所以第一轮没进 138；删完之后再扫，只剩 def 一行，才删。
  `_expected_matrix`（test_09）、`transform_point`（test_14）、`ray_aabb`（test_16）、
  `distance_point_segment`（test_18）、`fixed_name_bytes`（test_32）、`angle_from_down`（test_76）、
  `unit_decl_set`（test_84）、`the_script_source`（test_186）。
- 常量 34 个：同法核过（全仓只剩赋值那一行，其余落点全在被删函数体内），连同只描述它的 `#:` 段落一起删。
  `TIMELINE_FPS`、`THE_SAME_STRING`、`UNIT_LINE_PREFIX` 是删完之后才孤立的（唯一读者是另一个被删的常量或函数）。

按文件（函数数 + 常量数）：

| 文件 | 函数 | 常量 | 名字 |
| --- | --- | --- | --- |
| oracle_common.py | 2 | 0 | provenance_physics_reset, provenance_collector |
| portable_support.py | 2 | 0 | build_portable, stale_package |
| test_02_dsh_root.py | 2 | 0 | ground_message, first_automatic |
| test_02_python_pin.py | 1 | 0 | squash |
| test_03_motion.py | 1 | 0 | interpolation_block_of |
| test_04_eval.py | 5 | 0 | samples_by_frame_idx, q_from_axis_angle, q_mul, q_rotate, env_temporarily |
| test_04c_camera.py | 1 | 0 | jvec |
| test_06_bake.py | 1 | 0 | per_frame_max_deviation |
| test_06_portable_package.py | 1 | 0 | manifest_paths |
| test_07_export_abc.py | 1 | 0 | require_real_motion |
| test_09_oracle_vertices.py | 2 | 0 | expected_bone_jsonl, _expected_matrix |
| test_104_edit_digest_once.py | 1 | 0 | witness_problems |
| test_105_evidence_leaves_the_ordinary_answer.py | 2 | 0 | carried_evidence_problems, carried_digest_problems |
| test_106_the_appearance_leaves_the_ordinary_answer.py | 2 | 0 | carried_appearance_problems, assembly_count_problems |
| test_107_nothing_replays_unless_someone_names_it.py | 1 | 0 | kept_problems |
| test_11_rest_vs_pose.py | 1 | 0 | pmx_bytes_minimal |
| test_114_the_world_keeps_running.py | 4 | 3 | resident_growth_problems, the_clocks_own_numbers_problems, replay_bracket_problems, play_carries_the_physics_problems, BEAT_MS, TIMELINE_FPS, ONE_GRID_MS |
| test_115_seed_transient.py | 1 | 0 | preroll_only_belongs_to_export_problems |
| test_116_edits_read_the_pose_before_physics.py | 4 | 0 | axes_of, gestures_of, assembly_digest_of, gesture_problems |
| test_118_the_packaged_texts_say_which_copy.py | 1 | 0 | another_preview_name |
| test_126_the_account_and_the_front_end_record.py | 4 | 1 | rows_with_the_reader, one_line_problems, view_state_problems, bookkeeping_problems, BOOKKEEPING_METHODS |
| test_128_two_python_exports.py | 1 | 0 | block_vs_module_problems |
| test_135_the_windowless_host_edits.py | 2 | 0 | absent_operator_problems, missing_window_problems |
| test_137_the_interface_layer_is_absent.py | 3 | 5 | fallback_link_problems, imports_problems, host_exit_problems, ABSENT_LAYER_MARK, SENTENCE_HEADER, SENTENCE_LIBRARY, BELOW_THE_LEAF, IMPORT_STOPPED_CODE |
| test_142_operators_install.py | 2 | 0 | module_table_problems, param_face_problems |
| test_14_sdef_real_spherical_deform.py | 2 | 0 | bdef_blend, transform_point |
| test_15_timeline.py | 1 | 0 | beat_period_problems |
| test_163_the_gpu_draws_once_per_material.py | 1 | 0 | stranger_pixels |
| test_169_the_sphere_maps.py | 1 | 0 | identity_matrix |
| test_16_selection.py | 3 | 0 | recon_candidates, op_token, ray_aabb |
| test_170_the_standard_asset_through_both_renderers.py | 1 | 3 | asset_channel_problems, CANDIDATES_NEEDLE, SKIP_NEEDLE, OVERRIDE_NEEDLE |
| test_174_the_beat_hands_over_and_draws_in_two_cells.py | 1 | 0 | the_phase_name_lists |
| test_179_the_one_beat_occupancy_bench_item.py | 1 | 0 | copy_benchmarks |
| test_17_undo.py | 2 | 0 | max_frame_of, first_source_keyframe |
| test_182_the_internal_operator_list_ships.py | 2 | 10 | section_kinds, expected_kinds, KIND_HEADING, KIND_SUMMARY, KIND_CONTEXT, KIND_WRITES, KIND_WAYS, KIND_PARAM_HEADER, KIND_PARAM_RULE, KIND_PARAM_ROW, KIND_NO_PARAMETERS, KIND_READING |
| test_184_the_window_takes_input_and_acts.py | 2 | 1 | step_row, console_answer_problems, CELL_TEXT |
| test_185_the_window_readings_and_the_catch_up_seam.py | 1 | 0 | missing_parts |
| test_186_the_probe_takes_a_script.py | 3 | 2 | run_the_script_arm, the_step_line, the_script_source, _SCRIPT_RUN, THE_SAME_STRING |
| test_188_the_probe_is_the_python_entry.py | 2 | 1 | missing_reading, the_reading_run, _READING_RUN |
| test_18_keyframing_loop.py | 3 | 0 | expected_decision, vmd_bone_key, distance_point_segment |
| test_20_project_file.py | 4 | 0 | cp932_decodes, project_bone_keys, project_morph_keys, relative_reference |
| test_24_camera_interp_byte_order.py | 2 | 0 | legacy_intuitive_pack, swap_in_group |
| test_30_deform_after_physics_frame_order.py | 1 | 1 | animated_position, STEP_X |
| test_32_motion_edit.py | 2 | 0 | record_bytes, fixed_name_bytes |
| test_37_refuse_ik_solved_keys.py | 1 | 0 | make_record |
| test_40_ik_derive_fold.py | 1 | 0 | selfcheck_lines |
| test_41_fold_agrees_with_the_session.py | 2 | 0 | qmul, qconj |
| test_43_near_reach_motion.py | 4 | 0 | offset_scaled, rotation_non_identity, add_ik_key, load_ground_truth |
| test_50_lamb_witness.py | 2 | 0 | run_io_selftest, first_bone_blocks |
| test_55_fixture_shape.py | 1 | 0 | mutated_content_vmd |
| test_65_physics_in_the_window.py | 1 | 0 | the_failed_load_string |
| test_68_export_progress.py | 3 | 0 | with_message, tail_cancel_verdict, progress_line |
| test_70_atomic_bake_products.py | 2 | 0 | strip_own_report, the_reading |
| test_76_physics_hang.py | 5 | 2 | measure_positions, describe_positions, measure_directions, describe_directions, angle_from_down, HANG_LIMIT_DEG, NAME_WIDTH |
| test_77_non_finite_readings.py | 1 | 0 | vmd_non_finite_keys |
| test_78_physics_fences.py | 1 | 0 | shape_warning |
| test_82_i18n_catalog.py | 1 | 0 | missing_keys |
| test_83_operator_declarations.py | 1 | 0 | reason_after |
| test_84_api_json_exit.py | 3 | 2 | unit_decl_sets, session_block_problems, unit_decl_set, EXIT_TOP_LEVEL_KEYS, UNIT_LINE_PREFIX |
| test_85_link_determinism_flag.py | 1 | 0 | inject_switch_on_an_archive_edge |
| test_87_gui_entries.py | 2 | 0 | sample_material_problems, flipped_declaration_reading |
| test_94_cjk_literals.py | 1 | 0 | covered_hits |
| test_98_mcp_can_act.py | 1 | 0 | usage_verbs |
| test_c3c5_collect_assets.py | 1 | 0 | vmd_ik_section |
| test_fixture_channel_discipline.py | 1 | 0 | read_file_text |
| test_flag_scope_sinks_into_operators.py | 2 | 0 | off_half_problems, on_half_problems |
| test_run_all_bench_machine_face.py | 1 | 2 | break_premise_cell, BROKEN_VALUE, BROKEN_NEED |
| test_run_all_not_judged.py | 1 | 1 | one_case_block, PROBE_CASE |
| test_run_all_perf.py | 1 | 0 | info_lines |
| test_run_all_tiers.py | 1 | 0 | listed_ids |

跳过 21 个（`git grep -n -w` 全仓还有 def 那一行之外的落点，按票面口径跳过）：

| 名字 | 落点 | 为什么跳 |
| --- | --- | --- |
| capped | tools/mmd_harness/install.py:336 `"capped": self._watch_capped` | 名字在字符串里当字典键用（同名不同物，但按口径不删） |
| dsh_dir | .scratch/.closed/gui-motion-editing/01、surface-cleanup/01 | 票面/文档点名 |
| diagnostics_for_other_provenances | .scratch/.closed/cli-bake-pipeline/19 | 票面点名 |
| fixture_census | .scratch/.closed/cli-bake-pipeline/19 | 票面点名 |
| census_message | .scratch/.closed/cli-bake-pipeline/19 | 票面点名 |
| make_grown_fixtures | .scratch/.closed/cli-bake-pipeline/19 | 票面点名 |
| copy_shared_modules | .scratch/.closed/gui-motion-editing/47 | 票面点名 |
| run_export | .scratch/.closed/gui-wiring/20 | 票面点名 |
| encode_count_problems | .scratch/.closed/bench-readings/census-facts.md | 文档点名 |
| rendered_texts | .scratch/.closed/package-docs/09 | 票面点名 |
| resident_phase_problems | .scratch/.closed/a-beat-only-pays-for-what-changed/08 | 票面点名 |
| no_catch_up_problems | .scratch/.closed/a-verdict-must-not-depend-on-load/census/call-site-sweep-06.md | 文档点名 |
| view_cell_problems | .scratch/.closed/session-operations/06 | 票面点名 |
| face_param_names | .scratch/.closed/session-operations/01 | 票面点名 |
| literal_text | .scratch/.closed/trial-feedback-2/02 | 票面点名 |
| phase_name_list_problems | .scratch/.closed/a-beat-only-pays-for-what-changed/08 | 票面点名 |
| console_ledger_problems | .scratch/test-corpus-pruning/11、12 | 本轮票面点名（12 说的「整条删」是它那条用例，不是这个 helper） |
| run_in_process | .scratch/.closed/gui-wiring/20 | 票面点名 |
| assert_progress_closed | .scratch/.closed/gui-wiring/12 | 票面点名 |
| source_pointer_problems | .scratch/.closed/gui-wiring/16 | 票面点名 |
| offer_problems | .scratch/.closed/gui-wiring/16 | 票面点名 |

其余：

- 没有文件被删空：最小的一篇 `test_115_seed_transient.py` 仍有 81 行、两条用例。
- 7 个文件里 9 个 import 随它们唯一的使用者一起闲置（`contextlib`、`number_of`、`struct`、
  `importlib`、`math`、`run_unit` / `DELETED_EXIT_KEY` / `UNIT_DECL_MARKERS`、以及
  `test_87_gui_entries.py` 里 `instrument_self_report` 与 `report_reading`）。按票面「某文件删完只剩
  import 与空壳也不必删文件」的口径，这一轮不动它们；`test_87_gui_entries.py` 那一段本来就是故意再导出
  给 test_88 / test_89 的，尤其不能动。
- 一处散文跟着改：`tests/test_137_the_interface_layer_is_absent.py` 里描述三个「家」的 `#:` 收窄成剩下的两个
  （另两个常量已删）。
- 自检档的登记表跟着改（`tests/test_140_the_criteria_take_no_time.py`）：删掉 `the_clocks_own_numbers_problems`
  与它那条 `elif lag > ONE_GRID_MS:` 之后，EXEMPT_SITES 里那一笔豁免、以及 COUNT_SHAPED 里
  `if abs(walked - phase_beats) > allowance:` 这一行都成了「指向已经不在的源码」，两处一起删。
  （删之前自检档红在 `test_140` 三条：两条判这笔陈旧豁免、一条判那行找不到。）
- `tests/test_114_the_world_keeps_running.py` 的 `ONE_GRID_MS` 随它唯一的读者（那条被删的判据）一起删：
  名字在 test_122 / test_140 里另有落点，所以第一轮按「全仓还有别的落点就跳过」没动它，第二轮按
  「这一篇里已经没人读」才删。
- 用例数不变：删的全是没人调用的代码，没有删/加/跳过任何 `def test_`。

读数：

- 快档（`mise run test --tier fast --no-build -j 4`）：`build/test-results/20261023T192836Z-fast-j4.txt`
  （机读孪生 `…-fast-j4.jsonl`）—— head=8d676c08 dirty=no verdict=green collected=1439
  （passed 1439 / failed 0 / errored 0 / skipped 0 / unknown 0，elapsed 416.6s）。
- 自检档（`mise run test --tier self-test --no-build -j 4`）：`build/test-results/20261023T193236Z-self-test-j4.txt`
  （机读孪生 `…-self-test-j4.jsonl`）—— head=8d676c08 dirty=no verdict=green collected=307
  （passed 307 / failed 0 / errored 0 / skipped 0 / unknown 0，elapsed 223.1s）。

用例数没有变：整份语料 1923 例（快 1439 + 全量 177 + 自检 307）。删前（befb01b9）与删后（8d676c08）用 AST
逐一比过 `def test_` 的名字集合，291 个模块一个不差（1923 → 1923）。

注：两份读数的 head 就是跑它们的那一个提交；本节的文字是跑完之后补的，补的时候只改了这一张票（代码没变）。
所以 `git show <最终提交> --stat` 里票面比读数多几十行，代码那半边与读数时逐字相同。

## 引用清扫（第二格）

- 六个整份删掉的模块名（`test_131_the_old_face_is_deleted`、`test_187_the_window_dialect_is_gone`、`test_31_fold_boundary`、`test_32_invoke_identity`、`test_84_prose_sources`、`test_84_skill_pointers`）在 `tests/`、`tools/`、`mise.toml`、`mise-tasks/`、`docs/`、`AGENTS.md` 里 grep 过：唯一落点是 `tests/test_59_window_wiring.py` 模块 docstring 里那句「原来 test_187…判六件事」。那是留痕（说明这块今天为什么不判），不是引用，保留。
- 孤儿辅助件：`tools/check_window_dialect.py`（316 行）的唯一读者是 `test_187`，随它一起删（提交 `26a7297b`）。
- 备查，不属于本轮的账：`tools/pmx_candidate_variants.py`、`tools/pmx_field_diff.py`、`tools/verify_manifest_e2e.py`、`tools/per_command_baseline.py` 在本轮之前就已经没有读者（在基线 `5ee39d68` 上 grep 只剩文件自己）。删或不删是另一票的事。

## 三档与 compare（第三、四格）

| 档 | 删前（`5ee39d68`） | 删后（`1d933493`） | 削掉 |
| --- | --- | --- | --- |
| 快档 | 3244 例 / 221 模块 | **1439** / 215 | −1805（−55.6%） |
| 全量档 | 3684 例 / 239 模块 | **1616** / 233 | −2068（−56.1%） |
| 自检档 | 451 例 / 29 模块 | **307** / 29 | −144（−31.9%） |
| 并集 | **4135** 例 / 268 模块 | **1923** 例 / 233 模块 | **−2212（−53.5%）** |

三份读数（都是 `dirty=no`、`stale=no`、verdict `green`，head `1d933493`）：

- 快档 `build/test-results/20261023T194726Z-fast-j4.txt` —— `counts: cases=1439 passed=1439 failed=0 errored=0 skipped=0 unknown=0`
- 全量档 `build/test-results/20261023T200448Z-full-j4.txt` —— `collected = 1616 cases (tier=full; 233 modules)`，`verdict = green`
- 自检档 `build/test-results/20261023T195058Z-self-test-j4.txt` —— `counts: cases=307 passed=307 failed=0`

`mise run readings -- compare` 对三档各跑一次（基线文件 `20261023T070108Z-fast-j6` / `20261023T071943Z-full-j6` / `20261023T070521Z-self-test-j6`）：快档 2353 处 module 计数变化、自检档 210 处、全量档同形；PERF 行（`floor` / `work` / elapsed）被工具判为「契约之外」，照旧只报、不折进判定。compare 在有差异时退出码非零，那是它的正常行为。

核账：删掉 **2212 ≥ 2068** ✓；并集 **1923 ≤ 2067** ✓（比下限还低 144 条）。

## 整份删掉的模块（第五格）

编号留空、不复用、不重排：

`test_31_fold_boundary`、`test_32_invoke_identity`、`test_84_prose_sources`、`test_84_skill_pointers`、`test_131_the_old_face_is_deleted`、`test_187_the_window_dialect_is_gone`。

模块数 239 → 233（全量档口径）。

## 暴露出来的事（第六格）

1. **一次环境红**：`test_92_kill_and_the_control_class` 在并发跑时出现过「run-away 脚本没跑到第一行」，单跑绿。按 `test-disciplines` §1.3/§6 这是测试系统的缺陷，不是产品的性质；不许登记成 flaky、不许重跑收。另立一票。
2. **一处既有不一致（已修）**：`test_67_help_is_visible` 丢了 `# WINDOW-MODULE:` 标记，而 `tests/window_ledger.py` 还给它记着预算（15）与宿主理由行，自检档因此一直是 1 红。按「它仍起窗口进程」把标记补回去（提交 `03f9eec8`）。
3. **注入覆盖不到的产品面**：四刀与五刀各票的「交票 16」段逐条点名（真 MMD 参照物、便携包、四分钟场景、GPU 绘制计数、只读源码/内部命令名的那一族）。要补成一张完整的表是下一票的事。
4. **删完没人看着产品的行**：票 13/14/15 的 6 条、17 的 6 条、18 的 4 条、19 的 3 条、20 的 9 条，都在各票「判不准 / 删了它没人看着」一节；重新立的条件也写在那里。
5. **一处记账陈旧（未改）**：`window_ledger` 给 `test_89` 的冷启预算理由行仍按删前的形状描述（预算是上界，实际冷启数已随用例减半下降），不在本轮射程。



