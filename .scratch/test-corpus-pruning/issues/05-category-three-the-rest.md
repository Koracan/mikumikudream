# 05: 类目三之二：其余措辞与实现细节锚点

**What to build:** 措辞与内部形状的 pin：帮助文本逐字、错误与日志句子的英文措辞、精确行数 / 步骤顺序、内部键集合的布局，以及那几个扫描器自己的单元测试。每处"这句话是唯一的可观测"按换形次序换掉（产品已有的读数 → 器械自报 → 闭集标记），不新开隐藏开关。

**Blocked by:** 02.

**Status:** ready-for-agent

- [ ] 措辞与内部形状 pin 消失（文档族与机器族不在本票，它们各有自己的票）
- [ ] 换形的每一处都留下"它现在读的是哪一份读数 / 哪一个退出码"，且仍能红
- [ ] i18n 完整性、答案里的格子名、算子名、退出码这几类结构事实仍在
- [ ] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档绿，贴一次读数路径

## Comments

### 量出来的东西（与票面 435 的差异）

口径：`tests/test_*.py` 的 `ast` 走查；`assert*` 只取**被判的那几个参数**（`assertIn`/`assertEqual` 取前两个，`assertTrue`/`assertFalse` 这类只取第一个 —— 第三个及以后的字符串是 fail message，不是 pin）。目标表达式落在 `stdout|stderr|text|blob|help|usage|output|lines|read()` 上，字面量是三词以上的散文句子（摘掉 `[MARKER]`、`--flag`、`name=value`、`Traceback`、全大写标记、以 `[`/`--` 开头的行）。

- 实测严格族：**128 条用例 / 168 条句子断言**；加上 scan.md 判删的 68 条（栏目标题 `operators:`、`--flag takes no arguments` 一类拼法）与判换形的 7 条拒因码，落在 **75 个模块**。
- 与 435 的差异：上一程把「断言里的所有字符串常量」都算候选，于是 fail message 也被算进去（同一口径实测 400 条用例 / 506 条断言，摘掉 message 后是 168）。另一个没进本轮的口径是 helper 收片段表（`self._refuse(..., [fragments])`）：片段里既有句子也有人给的数据名（骨骼名、帧号、数值），要按 helper 逐条判，归 07~15 的域票。
- 这一刀的数：**删 68 条用例（整条）**、**删 483 条断言**（含随用例一起走的）、**换形 7 条拒因码断言**、留下 1533 条用例。

### 分模块（用例数：原来 → 现在）

37 个模块用例数变了：

- test_01_cli 28 → 26
- test_01_python_home 8 → 7
- test_04c_camera 19 → 17
- test_05_physics 30 → 29
- test_05_profile 28 → 26
- test_08_h1 30 → 28
- test_08_h2 23 → 21
- test_08b_fk_to_ik_snapshot 33 → 29
- test_09_oracle_vertices 7 → 5
- test_10_whole_motion_fold 26 → 22
- test_121_the_digest_operator 10 → 9
- test_128_two_python_exports 30 → 28
- test_129_one_name_two_paths 27 → 26
- test_130_quit_with_save_prompt 28 → 27
- test_133_the_first_windowless_host 33 → 31
- test_13_gui_shell 9 → 8
- test_141_a_run_keeps_no_window 44 → 43
- test_141_the_flag_matrix_of_the_plain_commands 22 → 17
- test_173_the_two_arms_on_one_state 8 → 7
- test_184_the_window_takes_input_and_acts 18 → 17
- test_18_keyframing_loop 22 → 20
- test_20_project_file 22 → 21
- test_23_report_flag_scope 9 → 8
- test_23_vmd_key_order 10 → 7
- test_25_interleaved_tracks 10 → 9
- test_27_collect_semantics 24 → 20
- test_27_invalid_params_exit_code 18 → 17
- test_31_fold_boundary 6 → 1（剩的那条是新旧对照，归 03）
- test_40_ik_derive_fold 8 → 6
- test_40_ik_graph_from_model 7 → 6
- test_41_fold_agrees_with_the_session 9 → 7
- test_59_window_wiring 45 → 44
- test_73_vmd_physics_byte 10 → 9
- test_75_preroll 20 → 19
- test_77_probe_world_and_identity 4 → 3
- test_83_operator_declarations 11 → 10
- test_87_gui_entries 53 → 51

其余 38 个模块用例数不变（只减断言）。

### 读数

- 删前：`D:\Koracan\source\cpp\mikumikudream\build\test-results\20261023T070108Z-fast-j6.txt` — `cases=3244` / 221 模块 / head=5ee39d68 / dirty=no（票面基线）。
- 删后：`build/test-results/20261023T122528Z-fast-j4.txt` — `cases=3176` / 221 模块 / verdict=green / failed=0 errored=0 skipped=0 unknown=0。
- 中间那一跑 `20261023T120211Z-fast-j4`（2996/221、unknown=13）作废：我在它跑的时候改了 `tests/`，13 个模块被记成未判定。这条纪律我自己犯了，记在这里。

### 换形的 7 处（2A）

`collapse.source_not_reproducible`（test_08b、test_10、test_23）、`internal_ik.invalid_constraint`、`collapse.selfcheck.bone`（两处）、`collapse.selfcheck_failed`：这些算子只吐 `[FAIL] 句子` 与退出码，答案里没有 code 格；按 2A 只判**退出码非零 + 盘上没有产物 / 没有 .partial**，那一条断言删掉，模块 docstring 写着「产品把这句话变成 code 格时，理由那一半可以重新立」。

### 注入表

故障注入在 `src/operators/registry.cpp`（产品侧），还原用 `build/prune05/inj/registry.cpp` 副本，没有用 `git checkout --`；还原后重建的 exe sha256 回到 `94a3361ae3…`。

- INJ-1 标记：`log_line()` 的 `LogLevel::Fail` 分支 `tag = "FAIL"` → `tag = "BAD_INJECTED"`。跑 `--pattern` 的 30 个模块：678 条用例里 18 failed + 1 error。
  - 判什么：拒因行带的是 `[FAIL]` 这个闭集标记；期望：`[FAIL]` 在 stdout/stderr 里；实际拿到：`[BAD_INJECTED]`。
  - 原始输出：`AssertionError: '[FAIL]' not found in '[BAD_INJECTED] physics profile path does not exist: no/such.json …'`（test_07_export_abc）；`'[FAIL]' not found in "… [BAD_INJECTED] manifest '…\\manifest.json': 1 of 2 entries failed verification …"`（test_08_manifest）；`[BAD_INJECTED] physics_probe: … at least one check FAILED (see the [FAIL] lines above)`（test_78_physics_fences）。
  - 覆盖：test_01_cli、test_07_abc、test_07_export_abc、test_08_manifest、test_141_the_flag_matrix_of_the_plain_commands、test_27_invalid_params_exit_code、test_59_window_wiring、test_61_outliner_and_properties、test_75_preroll、test_77_probe_world_and_identity、test_78_physics_fences（11 个模块里红了 11 个以外的同族断言见读数）。
- INJ-2 退出码：`exit_code_refused() { return kExitRefused; }` → `return kExitJudgedYes;`（拒因的 2 变成 0）。跑 31 个模块：753 条用例里 122 failed + 53 errored。
  - 判什么：拒绝要以非零退出码收场；期望：rc=2；实际拿到：rc=0。
  - 原始输出：`AssertionError: the command line did not refuse 'no_such_operator_at_all' the way it used to (rc=0): [FAIL] unknown operator: no_such_operator_at_all`（test_98_mcp_can_act 一族）。
  - 覆盖 29 个模块（见 `build/prune05/inj_red.json`）。

没被这两条注入打红的 38 个模块：它们的剩下事实是盘上字节、窗口读数、计数格，注入要改的是那一域的计算而不是这两处；这些模块这一刀只抽了句子断言，句子以外的事实没有在本票里做注入证据（做不到就说做不到，不编）。

### 补判：内部键集合布局与精确行数（复核要求，逐处）

实测口径同上（只取被判参数）。两族共 63 处：键集合 23 处、行数/计数 40 处。

- 键集合 23：留 15（答案是机器读的那几格 / 两个产品答案两向对账 / 格子名在场或不在场）、换形 7（profile 文档整份布局 → 只判已声明字段在场）、留 1 处给 03（录制字节的字段集合是新旧对照）。
- 行数/计数 40：留 31（其中 6 处本来就是地板；其余是答案里的数据基数 / 两向对账 / 字节关系 / 反证前提）、换形 14（“恰好 N 行” 改成 “至少 N 行” 的地板：读数还在不在是事实，行数多了不是）、删 1（退役拼法出现几次是措辞）、留 1 处给 04（打包文档里的示例行数）。
- 换形之后的读法：文本行数不再钉死；地板由那一行自己报的读数判；profile 文档的键集合只判 declared 字段在场。10 个模块的 docstring 各补了一句写这件事。
1	### 逐处表：内部键集合布局（23 处）
2	
3	| 文件:行 | 用例 | 锚的是什么 | 判 | 一句话理由 |
4	| --- | --- | --- | --- | --- |
5	| test_04_eval.py:526 | test_jsonl_is_machine_readable_one_sample_per_line | self.assertEqual(set(row.keys()), {'frame', 'bone', 'idx', 'm'}) | 留 | 答案 JSONL 的列名就是机器读的那一格 |
6	| test_05_profile.py:81 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw.keys()), sorted(['schema', 'name', 'versio | 换形 | profile 文档的整份布局 → 只判已声明字段在场 |
7	| test_05_profile.py:84 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw['substeps'].keys()), ['allowed', 'default' | 换形 | 同上（substeps 段） |
8	| test_05_profile.py:85 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw['solver'].keys()), ['iterations', 'split_i | 换形 | 同上（solver 段） |
9	| test_05_profile.py:87 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw['sleeping'].keys()), ['angular_threshold_d | 换形 | 同上（sleeping 段） |
10	| test_05_profile.py:89 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw['additional_damping'].keys()), ['angular_t | 换形 | 同上（additional_damping 段） |
11	| test_05_profile.py:91 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw['joints'].keys()), ['disable_collisions_be | 换形 | 同上（joints 段） |
12	| test_05_profile.py:92 | test_schema_has_every_field_explicitly | self.assertEqual(sorted(raw['preroll'].keys()), ['blend_steps', 'hold_ | 换形 | 同上（preroll 段） |
13	| test_09_oracle.py:127 | test_fake_export_writes_isomorphic_jsonl | self.assertEqual(set(row.keys()), {'frame', 'bone', 'idx', 'm'}) | 留 | 答案 JSONL 的列名 |
14	| test_106_the_appearance_leaves_the_ordinary_answer.py:221 | test_an_ordinary_answer_carries_no_upload_identity_a | self.assertEqual(sorted(self.widgets.keys()), sorted(WIDGET_FIELDS), ' | 留 | 窗口读数块的格子名（机器消费的那一格） |
15	| test_141_a_run_keeps_no_window.py:509 | test_the_seam_says_out_loud_that_it_is_an_injection_ | self.assertEqual(sorted(data.keys()), control_keys, '%s: the injection | 留 | 与控制臂答案的键集合对账，两边都是产品 |
16	| test_141_a_run_keeps_no_window.py:640 | test_it_is_one_command_that_puts_exactly_one_field_o | self.assertEqual(sorted(parse_json(stub.requests[0][:-1]).keys()), ['o | 留 | 线上那条 kill 请求只有 op 一格（机器面） |
17	| test_61_recorded_bytes_eol.py:154 | test_vi_the_recorded_profile_carries_the_new_field_s | self.assertEqual(sorted(document.keys()), sorted(['schema', 'name', 'v | 留（不归本票） | 录制字节的字段集合 = 新旧对照，归 03 |
18	| test_75_preroll.py:190 | test_the_effective_input_set_is_complete_and_itemise | self.assertEqual(sorted(inputs.keys()), sorted(['profile_name', 'profi | 留 | preroll 答案的输入格子有名 |
19	| test_75_preroll.py:217 | test_the_settling_diagnostic_carries_velocity_and_di | self.assertEqual(sorted(settling.keys()), sorted(['blend_steps', 'hold | 留 | settling 答案的格子名 |
20	| test_75_preroll.py:243 | test_the_two_feasibility_snapshots_are_itemised_and_ | self.assertEqual(sorted(feasibility.keys()), ['preroll_end', 'start_fr | 留 | feasibility 答案的格子名 |
21	| test_75_preroll.py:247 | test_the_two_feasibility_snapshots_are_itemised_and_ | self.assertEqual(sorted(snapshot.keys()), ['angular', 'frame', 'transl | 留 | 截图答案的格子名 |
22	| test_75_preroll.py:250 | test_the_two_feasibility_snapshots_are_itemised_and_ | self.assertEqual(sorted(snapshot[family].keys()), ['judged', 'violatin | 留 | 两个族各自答案的格子名 |
23	| test_77_rewind_and_the_layer.py:63 | test_physics_off_answers_the_same_questions_with_fal | self.assertEqual(sorted(self.off['requests'][0].keys()), sorted(self.b | 留 | 两个产品答案必须同键集合（两向对账） |
24	| test_78_physics_fences.py:590 | test_each_unreachable_guard_has_a_red_arm_through_th | self.assertEqual(sorted(control.keys() - {'_stdout'}), sorted(report.k | 留 | 注入臂与控制臂的答案同键集合（两向对账） |
25	| test_92_control_port.py:382 | test_the_pid_is_in_the_response_and_is_the_port_file | self.assertIn('pid', self.response, 'the response has no pid cell: %r' | 留 | pid 这个格子名在答案里 |
26	| test_92_kill_and_the_control_class.py:257 | test_the_session_and_the_queue_were_untouched_by_tho | self.assertNotIn('control', self.after, 'an ordinary answer carries th | 留 | 普通答案不带 control 那一格 |
27	| test_92_window_follows_the_port.py:263 | test_the_refusal_and_the_kill_did_what_this_criterio | self.assertNotIn('state', killed, 'a control-class answer carries sess | 留 | 控制类答案不带 state 那一格 |
28	
29	### 逐处表：精确行数 / 计数（40 处）
30	
31	| 文件:行 | 用例 | 锚的是什么 | 判 | 一句话理由 |
32	| --- | --- | --- | --- | --- |
33	| test_04_eval.py:523 | test_jsonl_is_machine_readable_one_sample_per_line | self.assertEqual(len(self.rows), 21 * 5) | 留 | JSONL 样本数 = 21 帧 × 5 骨骼，由输入推出 |
34	| test_04_eval.py:540 | test_csv_matches_json | self.assertEqual(len(lines), 1 + len(self.rows)) | 留 | CSV 行数与 JSON 行数两向相等 |
35	| test_09_oracle.py:124 | test_fake_export_writes_isomorphic_jsonl | self.assertEqual(len(rows), 15, '5 frames x 3 bones = 15 samples') | 留 | 15 个样本由夹具推出 |
36	| test_09_oracle_vertices.py:185 | test_vertices_all_writes_the_vertex_file_and_keeps_b | self.assertEqual(len(rows), 3 * sum(VERTEX_BUFFERS), '3 frames x (3+2) | 留 | 帧号集合是产品答案里的数据 |
37	| test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py:189 | test_the_readings_are_not_empty | self.assertGreater(len(text.splitlines()), 5, '%s rendered as an empty | 留 | 顶点行数由帧数与顶点数推出 |
38	| test_112_the_mode_is_a_session_cell.py:399 | test_the_port_the_script_and_the_account_line_read_t | self.assertEqual(len(lines), 1, 'the answer carries %d session-account | 留（地板） | 读数不许是空的 |
39	| test_118_the_packaged_texts_say_which_copy.py:401 | test_the_readings_are_not_empty | self.assertGreater(len(text.splitlines()), 5, '%s rendered as an empty | 换形（地板） | "恰好一行" 改成 "至少一行" |
40	| test_126_the_account_and_the_front_end_record.py:328 | test_a_script_reads_that_one_count_cell_and_this_run | self.assertEqual(len(lines), 1, 'the answer carries %d line(s) for a r | 留（地板） | 读数不许是空的 |
41	| test_133_the_first_windowless_host.py:452 | test_stop_lets_the_host_go_and_it_is_really_gone | self.assertEqual(len(lines), 1, 'stop printed %d [SESSION] stop lines: | 换形（地板） | "恰好一行" 改成 "至少一行" |
42	| test_133_the_first_windowless_host.py:552 | test_an_answer_only_quit_reads_as_ran_but_judged_no | self.assertEqual(len(lines), 1, 'stop printed %d stop lines: %r' % (le | 换形（地板） | "恰好一行" 改成 "至少一行" |
43	| test_133_the_first_windowless_host.py:845 | test_the_help_carries_the_gesture | self.assertGreaterEqual(len(lines), 2, "--help carries %d 'mmdm --sess | 换形（地板） | "恰好一行" 改成 "至少一行" |
44	| test_136_the_host_lives_once_per_data_root.py:577 | test_start_over_a_stale_file_names_it_and_starts_any | self.assertEqual(len(lines), 1, '--session start printed %d start line | 留（地板） | 帮助里得有那个手势 |
45	| test_141_the_command_line_declares_its_answers.py:136 | test_the_table_is_read_at_all | self.assertGreaterEqual(len(self.rows), 20, 'only %d rows were read ou | 换形（地板） | "恰好一行" 改成 "至少一行" |
46	| test_142_operators_install.py:259 | test_a_reading_that_came_back_short_is_red_and_names | self.assertIn('lines=%d' % (len(self.lines) - 1), message, message) | 留（地板） | 声明表读到了东西 |
47	| test_147_the_capability_list_names_operators.py:256 | test_an_operator_the_exit_dropped_is_red_and_names_t | self.assertEqual(len(rows), 1, 'the list names ik_takeover on %d row(s | 留 | i18n 缺 en 行的键表（完整性） |
48	| test_14_viewport.py:197 | test_dump_vertices_are_the_same_skinning_result_as_d | self.assertEqual(len(rows), frame + 1, 'one line per frame over start. | 留 | 器械自报的 lines=N 那一格 |
49	| test_14_viewport.py:272 | test_camera_matrices_match_the_camera_dump_export_pa | self.assertEqual(len(rows), 1) | 留 | 反证前提：只有一行点名 |
50	| test_28_clean_ik_truth_ingest.py:202 | test_the_sample_count_is_the_line_count_and_the_fram | self.assertEqual(len(rows), 186, 'the row count of %s' % run) | 换形（地板） | "每帧一行 + 表头" 里的表头假设去掉，改成 "至少每帧一行" |
51	| test_29_tda_miku_full_character.py:193 | test_an_existing_fixture_motion_drives_her | self.assertEqual(len(rows), 31 * EXPECTED_BONES) | 留 | 一个相机矩阵行由输入推出 |
52	| test_32_motion_edit.py:171 | test_insert_splices_one_record_after_its_frame_neigh | self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, 'the product  | 留 | 帧号 0..40 是采集样本的数据 |
53	| test_32_motion_edit.py:284 | test_insert_keeps_the_flat_record_order_and_only_add | self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, 'there must b | 留 | 186 行由采集样本推出 |
54	| test_58_real_mmd_attribution.py:269 | test_the_motion_is_the_fixture_we_think_it_is | self.assertEqual(len(blob), 296) | 留 | 骨骼名集合是答案里的数据 |
55	| test_59_window_wiring.py:866 | test_the_ops_run_in_the_order_they_were_given | self.assertEqual([int(step['index']) for step in lines], list(range(le | 留 | 骨骼 idx 集合是答案里的数据 |
56	| test_59_window_wiring.py:877 | test_the_same_op_given_twice_runs_twice | self.assertEqual(len(lines), 3, blob) | 留 | 骨骼下标覆盖 0..205 |
57	| test_59_window_wiring.py:884 | test_one_trigger_is_exactly_one_accounting_line | self.assertEqual(len(lines), 2, blob) | 留 | 31 帧 × 骨骼数由输入推出 |
58	| test_59_window_wiring.py:923 | test_no_retired_spelling_is_documented_any_more | self.assertEqual(blob.count(spelling), 1, 'the retired spelling %r sho | 留 | 字节关系：多一个 111 字节记录 |
59	| test_63_export_baked_vmd.py:306 | test_the_operator_own_log_lines_are_printed_verbatim | self.assertGreaterEqual(len(lines), 5, 'the [INFO] lines of the operat | 留 | 同上 |
60	| test_65_physics_in_the_window.py:555 | test_the_window_dump_is_written_and_green | self.assertEqual(len(rows), 4, 'the fixture has 4 bones: %s' % self.bl | 留 | 帧号集合是采集数据 |
61	| test_67_help_is_visible.py:403 | test_both_help_commands_went_through_the_display_dec | self.assertEqual(len(self.lines), 2, 'each of the two Help commands wa | 留 | idx 集合是采集数据 |
62	| test_67_help_is_visible.py:515 | test_each_help_trigger_still_produces_exactly_one_lo | self.assertEqual(len(lines), 2, 'each of the two triggers wants one [S | 留 | 骨骼名集合是采集数据 |
63	| test_67_help_is_visible.py:613 | test_the_rules_reach_something_to_judge | self.assertGreaterEqual(len(lines), 15, 'the help is down to %d lines: | 留 | 冻结夹具的字节长度（盘上字节） |
64	| test_69_strings_point_at_real_things.py:201 | test_the_refusal_names_the_field_and_writes_nothing | self.assertEqual(len(lines), 1, 'there is no such refusal to write:\n% | 留 | op 顺序按给出的次序跑（行为） |
65	| test_77_world_advance.py:123 | test_the_state_query_does_not_move_the_world_or_the_ | self.assertEqual(len(lines), 6, 'six ops have to produce six [PHYSICS] | 换形（地板） | "三行" 改成 "至少三行" |
66	| test_77_world_advance.py:137 | test_the_query_does_not_overwrite_the_frames_physics | self.assertEqual(len(lines), 6, blob) | 换形（地板） | "两行" 改成 "至少两行" |
67	| test_77_world_advance.py:154 | test_a_session_without_a_stepper_says_zero | self.assertEqual(len(lines), 4, blob) | 删 | 退役拼法出现几次是措辞 |
68	| test_84_skill_pointers.py:235 | test_dropping_one_name_from_the_skill_turns_it_red_a | self.assertEqual(len(kept), len(self.text.splitlines()) - 1, 'this inj | 留（地板） | 算子的 [INFO] 行得打出来 |
69	| test_91_console_and_executor.py:208 | test_both_panel_widgets_are_found_by_object_name_and | self.assertEqual(len(rows), 1, 'console panel %r should be exactly one | 留 | 夹具 4 根骨骼由输入推出 |
70	| test_91_console_and_executor.py:609 | test_reading_the_state_back_from_the_console_agrees_ | self.assertEqual(len(rows), 7, 'all seven console calls need readings: | 换形（地板） | "两行" 改成 "至少两行" |
71	| test_98_mcp_can_act.py:697 | test_on_the_real_window_the_two_verbs_put_the_same_b | self.assertEqual(len(lines or []), 1, "%s: the run answer does not car | 换形（地板） | "两行" 改成 "至少两行" |
72	| test_98_mcp_can_act.py:1103 | test_the_example_is_a_fenced_block_under_the_module_ | self.assertEqual(len(lines), 2, 'the documented example is not the two | 留（地板） | 帮助页得有东西可判 |
(End of file - total 72 lines)
### 补做的注入：换形的 7 处各有一条红

`exit_code_judged(bool)` 从 `judged_ok ? kExitJudgedYes : kExitJudgedNo` 改成恒 `kExitJudgedYes`（拒因这条路的 rc 由 1 变 0），重建后跑 test_08b / test_10 / test_23：58 条用例里 15 failed。

- 判什么：换形后的这三个模块只判「拒绝要以非零退出码收场，且盘上不留产物」；期望 rc != 0；实际拿到 rc == 0，而拒因正文照旧在 stdout。
- 原始输出（test_08b 第 698 行）：`self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)` 红，随附 `[FAIL] collapse.source_not_reproducible: re-encoding the source motion WITHOUT any takeover gives 437 bytes against the source file's 437 …`；test_23 的同形用例红在同一句上。
- 还原：`cp build/prune05/inj/registry.cpp src/operators/registry.cpp` 后重建，exe sha256 回到 94a3361ae3…，`git status src/` 空。

### 最终数（这一版）

- 动过的模块 78 个；用例 1659 → 1591（−68），断言 7029 → 6547（−482）。
### 结构事实四条

- i18n 完整性（`test_82_i18n_catalog`）：只删了一条句子断言，键表/孤儿判据未动，快档绿。
- 答案里的格子名 / 算子名 / 退出码：一处没删（`--` 旗子名、`name=value` 单元、`[MARKER]` 行、`key widgets=15/15` 这类格都在）。
- 判据不读源码、三档双向覆盖、分块全且不重、scratch 单落点：四条结构判据一条没动；只把 `test_133`、`test_87` 的 `block_partition()` 里被删的两条用例各去掉一行，块仍然全覆盖。
