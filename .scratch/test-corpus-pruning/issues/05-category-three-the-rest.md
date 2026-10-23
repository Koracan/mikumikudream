# 05: 类目三之二：其余措辞与实现细节锚点

**What to build:** 措辞与内部形状的 pin：帮助文本逐字、错误与日志句子的英文措辞、精确行数 / 步骤顺序、内部键集合的布局，以及那几个扫描器自己的单元测试。每处"这句话是唯一的可观测"按换形次序换掉（产品已有的读数 → 器械自报 → 闭集标记），不新开隐藏开关。

**Blocked by:** 02.

**Status:** done

- [x] 措辞与内部形状 pin 消失（文档族与机器族不在本票，它们各有自己的票）
- [x] 换形的每一处都留下"它现在读的是哪一份读数 / 哪一个退出码"，且仍能红
- [x] i18n 完整性、答案里的格子名、算子名、退出码这几类结构事实仍在
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档绿，贴一次读数路径

## Comments

落账：分支 `pr/prune-05` 三版合计 `273246d7` + `a7caf836`/`657ff072`/`215424b6` + `14b4358d`/`00f321b9`/`34148634`，已合入 main（合并提交 `567f0313`、`6cf6d5f7`）。最终：删 68 条整条用例、删 482 条断言、换形 7 条拒因码；「内部键集合布局 / 精确行数」两族 63 处逐处判词在下面；12 处「恰好 N 行 → 至少 N 行」按复核意见撤回（放宽不是换形）。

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

### 补判：内部键集合布局与精确行数（逐处，这一版）

实测口径：assert* 只取被判参数（assertIn/assertEqual 取前两个；assertTrue 这类只取第一个 —— 第三个及以后的字符串是 fail message）。合并 main（6b06e202）之后重扫：键集合 23 处、行数/计数 37 处。

- 键集合 23：未动 16（答案是机器读的那几格：JSONL 列名、窗口读数格子、preroll 的格子名、pid/control/state 这几个格子的在场或不在场；以及两个产品答案之间的键集合两向对账），换形 7（test_05_profile 的整份 profile 布局变成只判 declared 字段在场），归 03 的 1 处（test_61_recorded_bytes_eol 的录制字段集合是新旧对照）。

- 行数/计数 37：未动 36（其中 6 处本来就是地板；其余是「读数少了一条」这类：六个 op 六条 [PHYSICS]、两条 Help 两行 [HELP]、一次 stop 一条 [SESSION]、一帧一行 —— N 都从这条用例自己的输入表推出），删 1（test_59:923 退役拼法的出现次数；用例本体也随 03 在 main 上整条删了）。

- 上一版把 14 处「恰好 N 行」改成了地板，那是放宽（test-disciplines §7），已全部退回原样的 exact。逐处问过坏法：这些 N 的坏法都是「读数少了一条」，没有一处是「多印一行」；也没有一处混着表头/空行假设（test_14:199 的 len(rows) == frame + 1 里 rows 是 JSONL 解析出的 dict，没有表头）。

- 换形后的读法：profile 文档的键集合只判 declared 字段在场（产品加一个字段不红，删一个字段红）。10 个模块的 docstring 写了这一族现在读什么。

| 文件:行 | 用例 | 改前（锚的是什么） | 改后 | 这一处的坏法 / 理由 |
| --- | --- | --- | --- | --- |
| test_04_eval.py:526 | test_jsonl_is_machine_readable_one_sample_per_ | self.assertEqual(set(row.keys()), {'frame', 'bone', 'idx', 'm'}) | 未动 | 答案 JSONL 的四个列名（机器读的那几格） |
| test_09_oracle.py:133 | test_fake_export_writes_isomorphic_jsonl | self.assertEqual(set(row.keys()), {'frame', 'bone', 'idx', 'm'}) | 未动 | 同上（另一条 export 路径） |
| test_106_the_appearance_leaves_the_ordinary_answer.py:221 | test_an_ordinary_answer_carries_no_upload_iden | self.assertEqual(sorted(self.widgets.keys()), sorted(WIDGET_FIELDS), 'the live widget re | 未动 | 窗口读数块的格子名 |
| test_141_a_run_keeps_no_window.py:509 | test_the_seam_says_out_loud_that_it_is_an_inje | self.assertEqual(sorted(data.keys()), control_keys, '%s: the injection changed the key s | 未动 | 注入臂与控制臂的答案键集合两向对账 |
| test_141_a_run_keeps_no_window.py:640 | test_it_is_one_command_that_puts_exactly_one_f | self.assertEqual(sorted(parse_json(stub.requests[0][:-1]).keys()), ['op'], 'the kill req | 未动 | kill 请求只带 op 一格（线上协议的格子名） |
| test_61_recorded_bytes_eol.py:154 | test_vi_the_recorded_profile_carries_the_new_f | self.assertEqual(sorted(document.keys()), sorted(['schema', 'name', 'version', 'notes',  | 未动 | 录制字节里的字段集合：新旧对照，归 03（未动） |
| test_75_preroll.py:190 | test_the_effective_input_set_is_complete_and_i | self.assertEqual(sorted(inputs.keys()), sorted(['profile_name', 'profile_version', 'prof | 未动 | preroll 答案 inputs 的格子名 |
| test_75_preroll.py:217 | test_the_settling_diagnostic_carries_velocity_ | self.assertEqual(sorted(settling.keys()), sorted(['blend_steps', 'hold_steps', 'steps',  | 未动 | settling 的格子名 |
| test_75_preroll.py:243 | test_the_two_feasibility_snapshots_are_itemise | self.assertEqual(sorted(feasibility.keys()), ['preroll_end', 'start_frame', 'tolerance'] | 未动 | feasibility 的格子名 |
| test_75_preroll.py:247 | test_the_two_feasibility_snapshots_are_itemise | self.assertEqual(sorted(snapshot.keys()), ['angular', 'frame', 'translation']) | 未动 | snapshot 的格子名 |
| test_75_preroll.py:250 | test_the_two_feasibility_snapshots_are_itemise | self.assertEqual(sorted(snapshot[family].keys()), ['judged', 'violating', 'worst_axis',  | 未动 | 每个族快照的格子名 |
| test_77_rewind_and_the_layer.py:63 | test_physics_off_answers_the_same_questions_wi | self.assertEqual(sorted(self.off['requests'][0].keys()), sorted(self.back['requests'][0] | 未动 | 两个产品答案必须同键集合（两向对账） |
| test_78_physics_fences.py:590 | test_each_unreachable_guard_has_a_red_arm_thro | self.assertEqual(sorted(control.keys() - {'_stdout'}), sorted(report.keys() - {'_stdout' | 未动 | 注入臂与控制臂同键集合（两向对账） |
| test_92_control_port.py:382 | test_the_pid_is_in_the_response_and_is_the_por | self.assertIn('pid', self.response, 'the response has no pid cell: %r' % sorted(self.res | 未动 | 答案里有 pid 这一格 |
| test_92_kill_and_the_control_class.py:257 | test_the_session_and_the_queue_were_untouched_ | self.assertNotIn('control', self.after, 'an ordinary answer carries the control block (t | 未动 | 普通答案不带 control 这一格 |
| test_92_window_follows_the_port.py:269 | test_the_refusal_and_the_kill_did_what_this_cr | self.assertNotIn('state', killed, 'a control-class answer carries session readings: %r'  | 未动 | 控制类答案不带 state 这一格 |
| test_05_profile.py:81..92 | test_schema_has_every_field_explicitly | raw 的 14 个顶层字段 + 六段各自字段（整份布局） | 换形：七个 assertEqual(sorted(...keys()), [...]) 变成七个 for field in [...]: self.assertIn(field, raw, ...)（第 83..101 行） | 只判 declared 字段在场：产品加一个字段不再红，删一个字段仍然红 |
| test_04_eval.py:523 | test_jsonl_is_machine_readable_one_sample_per_ | self.assertEqual(len(self.rows), 21 * 5) | 未动 | 答案 JSONL 的样本数 = 21 帧 × 5 骨骼（从用例自己的输入表推出）；少一条样本就是产品少吐数据，多一条只可能来自输入表变了 |
| test_04_eval.py:540 | test_csv_matches_json | self.assertEqual(len(lines), 1 + len(self.rows)) | 未动 | CSV 行数 = 1 + JSON 行数：两条产品读数互相对账，不是字面量 |
| test_09_oracle.py:130 | test_fake_export_writes_isomorphic_jsonl | self.assertEqual(len(rows), 15, '5 frames x 3 bones = 15 samples') | 未动 | 15 个样本 = 5 帧 × 3 骨骼，由夹具推出 |
| test_09_oracle_vertices.py:185 | test_vertices_all_writes_the_vertex_file_and_k | self.assertEqual(len(rows), 3 * sum(VERTEX_BUFFERS), '3 frames x (3+2) vertices') | 未动 | 3 帧 × (3+2) 顶点，由夹具推出 |
| test_112_the_mode_is_a_session_cell.py:400 | test_the_port_the_script_and_the_account_line_ | self.assertEqual(len(lines), 1, 'the answer carries %d session-account line(s) for a run | 未动 | 一次会话动作一条 [SESSION] 账行；少一行就是这个读数丢了 |
| test_126_the_account_and_the_front_end_record.py:329 | test_a_script_reads_that_one_count_cell_and_th | self.assertEqual(len(lines), 1, 'the answer carries %d line(s) for a run that ran exactl | 未动 | 同上：一次会话动作一条账行 |
| test_133_the_first_windowless_host.py:454 | test_stop_lets_the_host_go_and_it_is_really_go | self.assertEqual(len(lines), 1, 'stop printed %d [SESSION] stop lines: %r' % (len(lines) | 未动 | 一次 stop 一条 [SESSION] stop 行（那台宿主自己的账） |
| test_133_the_first_windowless_host.py:554 | test_an_answer_only_quit_reads_as_ran_but_judg | self.assertEqual(len(lines), 1, 'stop printed %d stop lines: %r' % (len(lines), fold(pro | 未动 | 同一条 stop 的第二次读法（另一支）：少一行就是它没答 |
| test_133_the_first_windowless_host.py:847 | test_the_help_carries_the_gesture | self.assertGreaterEqual(len(lines), 2, "--help carries %d 'mmdm --session' lines: the ne | 未动 | 地板（>=2）：帮助里得看得见 --session 这个手势 |
| test_136_the_host_lives_once_per_data_root.py:579 | test_start_over_a_stale_file_names_it_and_star | self.assertEqual(len(lines), 1, '--session start printed %d start lines: %r' % (len(line | 未动 | 一次 start 一条 [SESSION] start 行 |
| test_141_the_command_line_declares_its_answers.py:136 | test_the_table_is_read_at_all | self.assertGreaterEqual(len(self.rows), 20, 'only %d rows were read out of the declarati | 未动 | 地板（>=20）：声明表读到了东西，下面的判据才有对象 |
| test_142_operators_install.py:259 | test_a_reading_that_came_back_short_is_red_and | self.assertIn('lines=%d' % (len(self.lines) - 1), message, message) | 未动 | 器械自报的 lines=N 那一格与实测行数对账 |
| test_147_the_capability_list_names_operators.py:256 | test_an_operator_the_exit_dropped_is_red_and_n | self.assertEqual(len(rows), 1, 'the list names ik_takeover on %d row(s): the counter-pro | 未动 | 反证前提：名单里恰好一行点名 ik_takeover |
| test_14_viewport.py:199 | test_dump_vertices_are_the_same_skinning_resul | self.assertEqual(len(rows), frame + 1, 'one line per frame over start..end') | 未动 | 一帧一行（0..frame）；这里的 rows 是 JSONL 解析出的 dict，没有表头行，N 不是布局假设 |
| test_14_viewport.py:274 | test_camera_matrices_match_the_camera_dump_exp | self.assertEqual(len(rows), 1) | 未动 | 一帧一条相机矩阵行 |
| test_28_clean_ik_truth_ingest.py:202 | test_the_sample_count_is_the_line_count_and_th | self.assertEqual(len(rows), 186, 'the row count of %s' % run) | 未动 | 186 行由采集样本推出 |
| test_29_tda_miku_full_character.py:193 | test_an_existing_fixture_motion_drives_her | self.assertEqual(len(rows), 31 * EXPECTED_BONES) | 未动 | 31 帧 × 骨骼数，由输入推出 |
| test_32_motion_edit.py:171 | test_insert_splices_one_record_after_its_frame | self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, 'the product must grow by exact | 未动 | 字节长度关系：产物只多一条 111 字节记录 |
| test_32_motion_edit.py:284 | test_insert_keeps_the_flat_record_order_and_on | self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, 'there must be exactly one more | 未动 | 同上（另一支）：多一条记录，不多不少 |
| test_58_real_mmd_attribution.py:269 | test_the_motion_is_the_fixture_we_think_it_is | self.assertEqual(len(blob), 296) | 未动 | 冻结夹具 296 字节（盘上字节） |
| test_59_window_wiring.py:868 | test_the_ops_run_in_the_order_they_were_given | self.assertEqual([int(step['index']) for step in lines], list(range(len(ops))), 'the op  | 未动 | op 序号连续 0..n-1：顺序本身是行为 |
| test_59_window_wiring.py:879 | test_the_same_op_given_twice_runs_twice | self.assertEqual(len(lines), 3, blob) | 未动 | 同一条 op 给两次 → 三条 [STEP] 行 |
| test_59_window_wiring.py:886 | test_one_trigger_is_exactly_one_accounting_lin | self.assertEqual(len(lines), 2, blob) | 未动 | 一次触发两条账行 |
| test_63_export_baked_vmd.py:312 | test_the_operator_own_log_lines_are_printed_ve | self.assertGreaterEqual(len(lines), 5, 'the [INFO] lines of the operator were not printe | 未动 | 地板（>=5）：算子的 [INFO] 行得打出来 |
| test_65_physics_in_the_window.py:560 | test_the_window_dump_is_written_and_green | self.assertEqual(len(rows), 4, 'the fixture has 4 bones: %s' % self.blob) | 未动 | 4 根骨骼的夹具 → 4 行读数 |
| test_67_help_is_visible.py:405 | test_both_help_commands_went_through_the_displ | self.assertEqual(len(self.lines), 2, 'each of the two Help commands wants one [HELP] lin | 未动 | 两条 Help 命令各一行 [HELP] |
| test_67_help_is_visible.py:517 | test_each_help_trigger_still_produces_exactly_ | self.assertEqual(len(lines), 2, 'each of the two triggers wants one [STEP] line:\n%s' %  | 未动 | 两个触发各一行 [STEP] |
| test_67_help_is_visible.py:615 | test_the_rules_reach_something_to_judge | self.assertGreaterEqual(len(lines), 15, 'the help is down to %d lines: the shape criteri | 未动 | 地板（>=15）：帮助页得有东西可判 |
| test_69_strings_point_at_real_things.py:201 | test_the_refusal_names_the_field_and_writes_no | self.assertEqual(len(lines), 1, 'there is no such refusal to write:\n%s' % text_of(self. | 未动 | 反证前提：只有一条拒因行可读 |
| test_77_world_advance.py:124 | test_the_state_query_does_not_move_the_world_o | self.assertEqual(len(lines), 6, 'six ops have to produce six [PHYSICS] lines:\n%s' % blo | 未动 | 六个 op 六条 [PHYSICS] 行 |
| test_77_world_advance.py:138 | test_the_query_does_not_overwrite_the_frames_p | self.assertEqual(len(lines), 6, blob) | 未动 | 同上（另一处）：六条 |
| test_77_world_advance.py:155 | test_a_session_without_a_stepper_says_zero | self.assertEqual(len(lines), 4, blob) | 未动 | 没有 stepper 的会话四条 |
| test_91_console_and_executor.py:208 | test_both_panel_widgets_are_found_by_object_na | self.assertEqual(len(rows), 1, 'console panel %r should be exactly one row in the key wi | 未动 | 一个面板在 key widget 表里恰好一行（读数） |
| test_91_console_and_executor.py:609 | test_reading_the_state_back_from_the_console_a | self.assertEqual(len(rows), 7, 'all seven console calls need readings: %d' % len(rows)) | 未动 | 七次调用七条读数 |
| test_98_mcp_can_act.py:702 | test_on_the_real_window_the_two_verbs_put_the_ | self.assertEqual(len(lines or []), 1, "%s: the run answer does not carry exactly this ru | 未动 | 一次会话动作一条账行 |
| test_98_mcp_can_act.py:1108 | test_the_example_is_a_fenced_block_under_the_m | self.assertEqual(len(lines), 2, 'the documented example is not the two-line script it sa | 未动 | 打包文档里的示例是两行脚本（文档面，不归本票，归 04） |
| test_59_window_wiring.py:923 | test_no_retired_spelling_is_documented_any_more | assertEqual(blob.count(spelling), 1, ...) | 删掉（用例本体已由 03 在 main 上整条删除） | 退役拼法在输出里出现几次是措辞，不是读数 |
### 补做的注入：换形的 7 处各有一条红

`exit_code_judged(bool)` 从 `judged_ok ? kExitJudgedYes : kExitJudgedNo` 改成恒 `kExitJudgedYes`（拒因这条路的 rc 由 1 变 0），重建后跑 test_08b / test_10 / test_23：58 条用例里 15 failed。

- 判什么：换形后的这三个模块只判「拒绝要以非零退出码收场，且盘上不留产物」；期望 rc != 0；实际拿到 rc == 0，而拒因正文照旧在 stdout。
- 原始输出（test_08b 第 698 行）：`self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)` 红，随附 `[FAIL] collapse.source_not_reproducible: re-encoding the source motion WITHOUT any takeover gives 437 bytes against the source file's 437 …`；test_23 的同形用例红在同一句上。
- 还原：`cp build/prune05/inj/registry.cpp src/operators/registry.cpp` 后重建，exe sha256 回到 94a3361ae3…，`git status src/` 空。

### 最终数（这一版）

- 本票动过的模块 78 个；用例 1659 → 1591（−68），断言 7029 → 6547（−482）。这是本票自己的删除量，与合并 main（03/04/06 也在删）之后整棵树的数不是一回事。
### 结构事实四条

- i18n 完整性（`test_82_i18n_catalog`）：只删了一条句子断言，键表/孤儿判据未动，快档绿。
- 答案里的格子名 / 算子名 / 退出码：一处没删（`--` 旗子名、`name=value` 单元、`[MARKER]` 行、`key widgets=15/15` 这类格都在）。
- 判据不读源码、三档双向覆盖、分块全且不重、scratch 单落点：四条结构判据一条没动；只把 `test_133`、`test_87` 的 `block_partition()` 里被删的两条用例各去掉一行，块仍然全覆盖。

### 合并 main 之后的 dirty=no 读数

`build/test-results/20261023T133424Z-fast-j4.txt`：head = 34148634 / dirty = no / verdict = green / collected = 3048 cases (tier=fast; 217 modules)，failed=0 errored=0 skipped=0 unknown=0。合并把 03/04/06 的删除一起带进来（3176 → 3048），本票自己的删除量不变。
