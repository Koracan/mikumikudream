# 删之前的那张表：模糊带逐条判词（票 02 交付物）

这份文件只做一件事：把模糊带（看起来像措辞、其实可能是产品面的那一族）逐条摊开，
一条用例一行，写明它钉的是哪个原文片段、判删还是判留、理由落在误咬轴的哪一侧。
它不改任何测试文件。

## 1. 摘要

扫描口径 A（本表的模糊带，560 条 / 143 个模块）：用例的断言里至少有一条
`assertIn` / `assertNotIn` / `assertEqual` 作用在一份人能读的文本上（进程 stdout/stderr、
读回来的文件、答案里的 text 格），而被钉的那个字面量是名字形状而不是句子：

- `--[a-z0-9-]+`（旗子/参数名）；`[A-Z][A-Z0-9_-]*` 方括号标记（`[FAIL]` / `[STEP]` / `[RESULT]` 等）；
- `snake_case` 或 `dotted.name` 名字（warning 码、字段路径、算子名、控件 id）；
- `name=value` 单元（`state=off` / `jobs=2` / `key widgets=15/15`）；
- 光秃秃的一个 token（`offscreen` / `d3d99` / `mmdm.report/1`）。

实现：`assert*` 的判定参数取字面量（`assertIn`/`assertEqual` 取前两个，其余取第一个），
目标表达式匹配 `stdout|stderr|blob|text|help|usage|doc|txt|payload|raw|log|output|lines|read()|read_text`；
字面量按上面四条分流。量出来 741 条 / 153 模块；其中 181 条只钉一句英文散文（`assertIn('single frame', proc.stdout)`），
那是纯措辞、不留歧义，归票 05 的严格族，不进本表。剩下的 560 条就是本表。

本表实测计数：560 条用例 / 143 个模块；判删 76，判留 431，换形 53。
判删按性质分：措辞 45、内部形状与诊断串 23、计数与顺序 6、旧物已删 2。
判留按类分：自报读数 192、格子名·算子名·退出码 162、产品行为 46、结构事实 13、盘上字节 12、i18n 3、随包 sha256 3。
换形按次序分：读产品已有读数 45、读器械自报 8。

与票面旧数字的差异：票面记模糊带 534 条；本表 560 条，多 26 条。原因有二。
一是旧口径把「单 token 的读数格」与「散文句子」算在同一族：本表把散文句子（181 条）摘出去归 05，
把 `name=value` 单元行与 `[MARKER]` 行补进来；二是旧数字按 ~115 个文件估，本表逐条落在 143 个模块上。
三类的严格数本票只做粗测作对照：类目一（新旧对照）按 64-hex 字面量与名字口径 59 条 / 38 文件，
类目二（旧物已删）按名字口径 67 条 / 35 文件，与票面的 122 / 49 同量级但口径不同；
真正的类目一、二计数归 03。本表判删的 76 条里只有 2 条是旧物已删形状（本表 153、358），其余都是措辞与内部形状。

复核按 3A 把「精确计数格」那一族 21 条从判留改判换形（读 found / expected 两格判相等，不钉字面量），
所以本版的判留 / 换形计数与本表首版不同（判留 452 -> 431，换形 32 -> 53，判删不动）。

最值得复核的 10 条（用户已逐条放行，见第 6 节；其中第 4、5、6 条按 3A 改判换形）：

1. `test_180_the_batch_is_reconciled.TheBatchIsReconciledTest.test_a_protocol_number_that_is_not_this_batch_delivery_is_red_and_names_it`（tests/test_180_the_batch_is_reconciled.py:113）判留：mmdm.control/6 是控制端口的协议号（三处同一个号，身份不是措辞）
2. `test_08b_fk_to_ik_snapshot.CollapseGuardsTest.test_a_source_motion_that_cannot_be_reproduced_byte_for_byte_is_refused`（tests/test_08b_fk_to_ik_snapshot.py:745）判换形：现在读拒因前缀串 collapse.source_not_reproducible，应读答案里那一条的 code/refusal 格（不存在则按 H4 删并留说明）
3. `test_04_eval.DumpBonesContractTest.test_physics_warning_states_the_consequence`（tests/test_04_eval.py:558）判留：[WARN] eval.physics_not_advanced：警告码是自报读数的一格，不是句子
4. `test_16_selection.GizmoCliContractTest.test_smoke_test_contract_is_untouched`（tests/test_16_selection.py:978）判换形：15/15 是字面计数：该读 found / expected 两格判相等；同一格在 14 个模块各判一遍，收拢归第四刀
5. `test_11_rest_vs_pose.EvalProbeChainHangTest.test_all_checks_pass`（tests/test_11_rest_vs_pose.py:176）判换形：8 checks passed 是字面计数；该读 checks found / checks expected 两格判相等（逐检查的自报行照旧）
6. `test_40_ik_graph_from_model.DeriveOperatorTest.test_full_character_model_derives_all_ten_chains`（tests/test_40_ik_graph_from_model.py:176）判换形：constraints=10 links=47 是字面计数；该读推导出的条数与该模型的声明数两格判相等
7. `test_08b_fk_to_ik_snapshot.ModelOwnIkTest.test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone`（tests/test_08b_fk_to_ik_snapshot.py:724）判留：模型自己的 IK 段被保留/改写是盘上字节的事实（本用例另有字节判据；这条只补一行诊断，见附录收拢）
8. `test_186_the_probe_takes_a_script.TheScriptConclusionIsNotHiddenTest.test_the_probe_still_prints_its_closing_lines`（tests/test_186_the_probe_takes_a_script.py:209）判留：探针自报行（[STATE] / [MENU] 行里的格）
9. `test_140_the_criteria_take_no_time.DoctoredCopyTest.test_the_two_known_traps_stay_green`（tests/test_140_the_criteria_take_no_time.py:862）判留：器械元测试：把一份带 time.sleep( 的副本给扫描器，它必须点名——判的是扫描器会不会咬
10. `test_08_e2e.DriverScriptTest.test_driver_reports_a_green_end_to_end_run`（tests/test_08_e2e.py:199）判留：驱动脚本答案里的格子名 report_artifacts

## 2. 模糊带逐条（560 条 / 143 模块）

每一组是一个模块，组头给出该组判删 / 判留 / 换形的条数与该模块的用例总数。
行的格式：用例名 (文件:行) — 锚：它钉的那句原文 — 判词 — 理由。

### test_01_cli — 判删 2 / 判留 11 / 换形 0（共 13 条，模块共 28 条用例）

- test_01_cli.ArgumentErrorTest.test_unknown_operator_exits_nonzero (tests/test_01_cli.py:71) — 锚：`assertNotIn('Traceback', p.stderr)` — 留（产品行为）— 不认识的算子最终必须干净退出：栈一出现就是真坏法，任何合法写法都不会把 Traceback 写到 stderr
- test_01_cli.BatchPythonTest.test_batch_requires_python_option (tests/test_01_cli.py:245) — 锚：`assertIn('--python', p.stderr + p.stdout)` — 留（答案里的格子名·算子名·退出码）— 缺 --python 时把那面旗子点名是接口，不是句子
- test_01_cli.BatchPythonTest.test_failed_operator_raises_runtime_error_with_result (tests/test_01_cli.py:211) — 锚：`assertIn('CAUGHT_OK', p.stdout)` — 留（产品行为）— 子脚本的 stdout 真的被透传出来（CAUGHT_OK 是夹具自己打的字，合法改动碰不到它）
- test_01_cli.BatchPythonTest.test_failing_assertion_exits_nonzero_with_traceback_on_stderr (tests/test_01_cli.py:184) — 锚：`assertIn('Traceback', p.stderr)` — 留（产品行为）— 失败脚本的栈必须真的落到 stderr，而不是被吞掉
- test_01_cli.BatchPythonTest.test_missing_script_exits_nonzero (tests/test_01_cli.py:239) — 锚：`assertIn('[FAIL]', p.stderr + p.stdout)` — 留（产品自报读数）— [FAIL] 是产品拒绝时的自报标记，缺脚本这条路必须红且带标记
- test_01_cli.BatchPythonTest.test_script_can_drive_an_operator_with_params (tests/test_01_cli.py:170) — 锚：`assertIn('PARAMS_OK', p.stdout)` — 留（产品行为）— 参数真的进了算子（PARAMS_OK 由夹具脚本打出，判的是透传与执行）
- test_01_cli.BatchPythonTest.test_successful_script_exits_zero (tests/test_01_cli.py:148) — 锚：`assertIn('SCRIPT_OK', p.stdout)` — 留（产品行为）— 批处理跑通了夹具脚本并把它的话带出来
- test_01_cli.PhysicsSelftestTest.test_bad_substeps_exits_nonzero (tests/test_01_cli.py:113) — 锚：`assertIn('[FAIL]', p.stdout + p.stderr)` — 留（产品自报读数）— [FAIL] 标记 + 退出码：非法 substeps 的自报
- test_01_cli.TheAnswerSaysWhyAndArrivesTest.test_a_judged_no_arrives_with_its_own_reason (tests/test_01_cli.py:267) — 锚：`assertIn('[FAIL]', proc.stdout)` — 留（产品自报读数）— 判否的答案必须带着 [FAIL] 标记到达
- test_01_cli.TheAnswerSaysWhyAndArrivesTest.test_a_judged_no_that_says_nothing_is_named_by_the_registry (tests/test_01_cli.py:277) — 锚：`assertIn('gizmo_dump', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— 被沉默的算子必须被点名（gizmo_dump 是算子名，答案里那一格）
- test_01_cli.TheAnswerSaysWhyAndArrivesTest.test_the_healthy_answer_still_arrives_in_full (tests/test_01_cli.py:311) — 锚：`assertIn('[OK]', proc.stdout)` — 留（产品自报读数）— [OK] 标记：健康答案的自报
- test_01_cli.TheHelpAnswerGoesOutTest.test_the_listing_arrives_in_full (tests/test_01_cli.py:338) — 锚：`assertIn('operators:', proc.stdout)` — 删（措辞）— 帮助列表的栏目标题 operators: —— 换一个同义的栏目名是合法改动，这一条只会因为它红
- test_01_cli.TheHelpAnswerGoesOutTest.test_the_page_of_an_operator_arrives_in_full (tests/test_01_cli.py:326) — 锚：`assertIn('params:', proc.stdout)` — 删（措辞）— 算子页的栏目标题 params: —— 同上，同一件事的容器名

### test_01_python_home — 判删 1 / 判留 5 / 换形 0（共 6 条，模块共 8 条用例）

- test_01_python_home.PythonHomeIsRelativeToTheExeTest.test_a_broken_runtime_next_to_the_exe_is_red_by_name (tests/test_01_python_home.py:263) — 锚：`assertIn('[FAIL]', blob)`; `assertIn('[candidate]', blob)` — 留（产品自报读数）— [FAIL] 与 [candidate] 都是探针自报行的标记，坏解释器必须被这一格点名
- test_01_python_home.PythonHomeIsRelativeToTheExeTest.test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib (tests/test_01_python_home.py:183) — 锚：`assertIn('JSON_OK', blob)` — 留（产品行为）— 最小运行时里 stdlib 真的可用（JSON_OK 由夹具脚本打出）
- test_01_python_home.PythonHomeIsRelativeToTheExeTest.test_a_runtime_that_is_not_there_falls_back_visibly (tests/test_01_python_home.py:304) — 锚：`assertIn('[WARN]', blob)` — 留（产品自报读数）— [WARN] 标记：没有运行时时的自我降级必须被报出来
- test_01_python_home.PythonHomeIsRelativeToTheExeTest.test_an_abi_mismatch_next_to_the_exe_is_red (tests/test_01_python_home.py:287) — 锚：`assertIn('[FAIL]', blob)`; `assertIn('3.13', blob)` 等 — 留（产品自报读数）— ABI 不匹配要被点名，并把两个 series 数字（3.13 / 3.14）都带出来
- test_01_python_home.PythonHomeIsRelativeToTheExeTest.test_python_info_says_which_runtime_and_where_it_looked (tests/test_01_python_home.py:208) — 锚：`assertIn('[candidate]', blob)`; `assertNotIn('[TRACE]', blob)` — 留（产品自报读数）— [candidate] 那几行是"找过哪里"的自报；不许有 [TRACE] 噪声
- test_01_python_home.PythonHomeIsRelativeToTheExeTest.test_the_flag_rejects_an_extra_argument (tests/test_01_python_home.py:220) — 锚：`assertIn('--python-info takes no arguments', proc.stderr)` — 删（措辞）— 整句 --python-info takes no arguments —— 退出码与旗子名另有判据，句子本身是措辞

### test_02_fixtures — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 19 条用例）

- test_02_fixtures.FixtureGenerationTest.test_independent_byte_verifier_accepts_every_fixture (tests/test_02_fixtures.py:283) — 锚：`assertIn('[OK] fixtures/collision-pair.b.pmx', self.log_a)` — 留（产品自报读数）— 逐文件的 [OK] 行 + 文件名：独立字节校验器的自报
- test_02_fixtures.FixtureGenerationTest.test_operator_exits_zero_and_verifier_is_green (tests/test_02_fixtures.py:248) — 锚：`assertNotIn('[FAIL]', self.log_a)` — 留（产品自报读数）— 不许出现 [FAIL]：校验器没报坏的正面控制

### test_02_python_embed — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 5 条用例）

- test_02_python_embed.TheLayoutRuleTest.test_the_extracted_runtime_is_judged_by_series_against_the_pin (tests/test_02_python_embed.py:102) — 锚：`assertIn('[FAIL]', blob)` — 留（产品自报读数）— [FAIL]：从运行时里抽出的解释器必须按 series 判

### test_02_python_pin — 判删 0 / 判留 7 / 换形 0（共 7 条，模块共 16 条用例）

- test_02_python_pin.BakedPythonHomeTest.test_the_embedded_interpreter_is_of_the_pinned_series (tests/test_02_python_pin.py:327) — 锚：`assertIn('EMBEDDED_PREFIX', blob)` — 留（产品行为）— 夹具脚本打出的标签必须到达 stdout（脚本真的跑了并带出了版本）
- test_02_python_pin.ConfigureStageGuardTest.test_the_guard_refuses_to_run_without_a_prefix (tests/test_02_python_pin.py:230) — 锚：`assertIn('MMDM_PYTHON_ROOT', blob)` — 留（答案里的格子名·算子名·退出码）— MMDM_PYTHON_ROOT 是产品的环境变量名，缺它必须点名
- test_02_python_pin.ConfigureStageGuardTest.test_the_same_guard_is_green_when_the_pin_is_right (tests/test_02_python_pin.py:222) — 锚：`assertIn('[OK] embedded CPython pin OK', blob)` — 留（产品自报读数）— 校验工具自己的 [OK] 行（带 CPython pin 的结论）
- test_02_python_pin.EntriesAndCmakeShareOneDisciplineTest.test_every_entry_point_calls_the_one_checker (tests/test_02_python_pin.py:246) — 锚：`assertIn('verify_python_pin.py', cmake_text)`; `assertIn('FATAL_ERROR', cmake_text)` 等 — 留（结构事实）— 结构事实：每个入口都调那一份 verify_python_pin.py，且缺 pin 时 FATAL_ERROR
- test_02_python_pin.FailingPathsTest.test_a_prefix_without_a_python_is_red_and_names_the_path (tests/test_02_python_pin.py:156) — 锚：`assertIn('[FAIL]', blob)` — 留（产品自报读数）— [FAIL]：给了一个没有 python 的前缀要红并点名路径
- test_02_python_pin.FailingPathsTest.test_a_wrong_series_is_red_and_names_found_expected_and_path (tests/test_02_python_pin.py:146) — 锚：`assertIn('[FAIL]', blob)` — 留（产品自报读数）— [FAIL]：series 不对要红
- test_02_python_pin.FailingPathsTest.test_no_prefix_at_all_is_red_not_silently_skipped (tests/test_02_python_pin.py:166) — 锚：`assertIn('MMDM_PYTHON_ROOT', blob)` — 留（答案里的格子名·算子名·退出码）— MMDM_PYTHON_ROOT：整份缺失要红，不许静默跳过

### test_02_vendor_verify — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 12 条用例）

- test_02_vendor_verify.VendorScriptsAreInvokedTest.test_every_script_can_regenerate_its_own_input (tests/test_02_vendor_verify.py:107) — 锚：`assertIn('--fetch', text)`; `assertIn('vendor_refs.', text)` — 留（结构事实）— 结构事实：每份 vendor 脚本都挂到同一个 fetch 命令与 vendor_refs 入口

### test_03_inspect — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 15 条用例）

- test_03_inspect.FixtureManifestTest.test_fixtures_manifest_matches_inspect_counts (tests/test_03_inspect.py:180) — 锚：`assertIn('[FAIL]', process.stderr)` — 留（产品自报读数）— [FAIL]：fixture manifest 与 inspect 计数不符时红
- test_03_inspect.ModelInspectTest.test_missing_file_exits_nonzero_with_fail (tests/test_03_inspect.py:119) — 锚：`assertIn('[FAIL]', process.stderr)`; `assertNotIn('Traceback', process.stderr)` — 留（产品自报读数）— [FAIL] + 不许有 Traceback：缺模型这条路必须走拒绝而不是崩溃
- test_03_inspect.ModelInspectTest.test_unknown_format_is_rejected (tests/test_03_inspect.py:126) — 锚：`assertIn('[FAIL]', process.stderr + process.stdout)` — 留（产品自报读数）— [FAIL]：不认识的格式被拒

### test_03_qt_whitelist — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 8 条用例）

- test_03_qt_whitelist.ThePackageHasExactlyTheWhitelistTest.test_dropping_a_required_plugin_turns_the_judge_red (tests/test_03_qt_whitelist.py:107) — 锚：`assertIn('platforms/qwindows.dll', blob)` — 留（盘上字节）— 包里那一份 platforms/qwindows.dll 被删就要红（盘上文件）
- test_03_qt_whitelist.TheWhitelistIsCrossCheckedTest.test_a_really_used_dll_dropped_from_the_whitelist_is_red (tests/test_03_qt_whitelist.py:49) — 锚：`assertIn('Qt6Network.dll', blob)` — 留（盘上字节）— Qt6Network.dll：真的被用到的库不许从白名单掉出去
- test_03_qt_whitelist.TheWhitelistIsCrossCheckedTest.test_an_extra_whitelist_entry_without_a_reason_is_red (tests/test_03_qt_whitelist.py:35) — 锚：`assertIn('Qt6Bogus.dll', blob)` — 留（产品自报读数）— 报告必须点名多出来的那一条白名单项（Qt6Bogus.dll 是输入的名字）

### test_04_crt_app_local — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 6 条用例）

- test_04_crt_app_local.ThePackageCarriesExactlyOneCrtTest.test_duplicating_one_copy_turns_the_judge_red (tests/test_04_crt_app_local.py:65) — 锚：`assertIn('vcruntime140.dll', blob)`; `assertIn('python/vcruntime140.dll', blob.replace('\\', '/'))` — 留（盘上字节）— CRT 只许带一份：重复一份要红，且两份路径都点名

### test_04_eval — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 47 条用例）

- test_04_eval.DumpBonesContractTest.test_bad_inputs_fail_with_a_message (tests/test_04_eval.py:575) — 锚：`assertIn('[FAIL]', proc.stderr)` — 留（产品自报读数）— [FAIL]：坏输入必须走拒绝这条路
- test_04_eval.DumpBonesContractTest.test_physics_warning_states_the_consequence (tests/test_04_eval.py:558) — 锚：`assertIn('[WARN] eval.physics_not_advanced', self.proc.stdout)`; `assertIn('step_seconds=0.0333333333', self.proc.stdout)` — 留（产品自报读数）— [WARN] eval.physics_not_advanced：警告码是自报读数的一格，不是句子
- test_04_eval.DumpBonesContractTest.test_substeps_change_step_seconds_but_not_the_matrices (tests/test_04_eval.py:563) — 锚：`assertIn('step_seconds=0.00833333333', proc.stdout)` — 留（产品自报读数）— step_seconds=… 是读数里的格子：substeps 改的是这一格而不是矩阵

### test_04c_camera — 判删 2 / 判留 1 / 换形 1（共 4 条，模块共 19 条用例）

- test_04c_camera.CameraDumpFailurePathsTest.test_bad_format_and_bad_frame_range_are_refused (tests/test_04c_camera.py:498) — 锚：`assertIn('--aspect must be a positive number', bad_aspect.stdout + bad_aspect.stderr)` — 删（措辞）— 整句 --aspect must be a positive number —— 退出码与旗子名另有判据
- test_04c_camera.CameraDumpFailurePathsTest.test_missing_required_params_are_refused (tests/test_04c_camera.py:490) — 锚：`assertIn('motion', no_motion.stderr)`; `assertIn('output', no_output.stderr)` — 留（答案里的格子名·算子名·退出码）— 缺参时点名 motion / output 这两个参数名（接口）
- test_04c_camera.CameraDumpRoundTripTest.test_our_camera_only_fixture_round_trips_the_whole_file_byte_for_byte (tests/test_04c_camera.py:158) — 锚：`assertNotIn('rewrite_camera_section_not_identity', proc.stdout + proc.stderr)` — 换形（次序 H1：产品已有的读数）— 现在读"警告串不许出现"，应读答案里 warnings 那一格为空（collapse 的字节判据本身已在同模块）
- test_04c_camera.CameraDumpRoundTripTest.test_the_rewrite_refuses_a_camera_byte_the_internal_motion_cannot_carry (tests/test_04c_camera.py:243) — 锚：`assertIn('camera_dump.rewrite_camera_section_not_identity', blob)` — 删（内部形状/诊断串）— camera_dump.rewrite_camera_section_not_identity 是内部诊断串，答案里的 warnings 格才是产品面

### test_05_instance_transform — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 18 条用例）

- test_05_instance_transform.RestDataIsReadOnlyTest.test_corrupt_rest_counter_proof_turns_the_check_red (tests/test_05_instance_transform.py:287) — 锚：`assertIn('[FAIL] rest data unchanged', self.red_proc.stdout)` — 留（产品自报读数）— [FAIL] + 结论词：rest 数据被写坏的反证必须点名这一条读数
- test_05_instance_transform.RestDataIsReadOnlyTest.test_physics_probe_passes_and_reads_the_file_values (tests/test_05_instance_transform.py:257) — 锚：`assertIn('[OK] rest data unchanged', self.proc.stdout)` — 留（产品自报读数）— [OK] + 结论词：rest 数据未被写的正面控制
- test_05_instance_transform.ScaleIsRefusedTest.test_non_uniform_scale_is_refused_with_the_values_named (tests/test_05_instance_transform.py:110) — 锚：`assertIn('[FAIL]', proc.stdout)` — 留（产品自报读数）— [FAIL]：非均匀缩放的拒绝

### test_05_physics — 判删 1 / 判留 0 / 换形 0（共 1 条，模块共 30 条用例）

- test_05_physics.ClampWarningTest.test_warnings_state_the_consequence (tests/test_05_physics.py:472) — 锚：`assertIn('btRigidBody.cpp:149-153', text)`; `assertIn('Consequence:', text)` — 删（措辞）— 警告正文里的出处与标题词（btRigidBody.cpp:149-153 / Consequence:）是散文，改写这段警告是合法改动

### test_05_portable_data — 判删 1 / 判留 1 / 换形 0（共 2 条，模块共 5 条用例）

- test_05_portable_data.TheTwoAutomaticPathsTest.test_a_typo_in_the_mode_is_red_and_names_the_value (tests/test_05_portable_data.py:76) — 锚：`assertIn('porable', blob)` — 留（产品行为）— 被拒时把用户写错的那个值（porable）带出来
- test_05_portable_data.TheTwoAutomaticPathsTest.test_the_outlet_refuses_extra_arguments (tests/test_05_portable_data.py:83) — 锚：`assertIn('--data-dir takes no arguments', blob)` — 删（措辞）— 整句 --data-dir takes no arguments —— 同一形状

### test_05_profile — 判删 2 / 判留 5 / 换形 0（共 7 条，模块共 28 条用例）

- test_05_profile.PrerollOverrideTest.test_bad_override_is_refused_by_name (tests/test_05_profile.py:288) — 锚：`assertIn('--preroll', text)`; `assertIn('--preroll expects <blend_steps>,<hold_steps>', text)` — 删（措辞）— 整句 --preroll expects <blend_steps>,<hold_steps>；旗子名那一半由 test_75_preroll.PrerollOverrideTest 判
- test_05_profile.PrerollOverrideTest.test_the_override_reaches_the_probe_and_is_recorded_as_an_override (tests/test_05_profile.py:261) — 锚：`assertIn('preroll: blend_steps=7 hold_steps=3', data['_stdout'])`; `assertIn('source=override', data['_stdout'])` — 留（产品自报读数）— 探针自报行里的格子（preroll 两段步数、source=override）
- test_05_profile.ProfileResolutionTest.test_env_profiles_dir_without_the_file_is_refused_by_name (tests/test_05_profile.py:149) — 锚：`assertIn('[FAIL]', text)`; `assertIn('testenv', text)` — 留（产品自报读数）— [FAIL] + 那个 profile 名：环境给了一个没有该文件的目录要红并点名
- test_05_profile.ProfileResolutionTest.test_missing_path_is_an_error_and_never_a_silent_fallback (tests/test_05_profile.py:173) — 锚：`assertIn('[FAIL]', text)` — 留（产品自报读数）— [FAIL]：profile 路径不存在是错误，不是静默回退
- test_05_profile.ProfileResolutionTest.test_unknown_name_is_refused_by_name_not_replaced_by_the_builtin_default (tests/test_05_profile.py:158) — 锚：`assertIn('[FAIL]', text)`; `assertIn('does-not-exist-yet', text)` 等 — 留（产品自报读数）— [FAIL] + 名字 + 找过的目录：不认识的 profile 名不许被内置值顶替
- test_05_profile.ProfileVersionTest.test_the_probe_reads_the_preroll_out_with_the_other_parameters (tests/test_05_profile.py:245) — 锚：`assertIn('preroll: blend_steps=20 hold_steps=200', data['_stdout'])`; `assertIn('preroll: blend_steps=0 hold_steps=0', other['_stdout'])` — 留（产品自报读数）— 两个不同的 preroll 读数行：20/200 与 0/0 必须能区分
- test_05_profile.SubstepsTest.test_not_allowed_count_is_refused_with_a_reason (tests/test_05_profile.py:316) — 锚：`assertIn('[FAIL]', text)`; `assertIn("--substeps 3 is not allowed by the profile 'stable' (allowed [1, 2, 4])", text)` — 删（措辞）— 整句 "--substeps 3 is not allowed by the profile 'stable' (allowed [1, 2, 4])" —— 数字与旗子名都在别处判

### test_06_bake — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 14 条用例）

- test_06_bake.HandedOverProfileDigestTest.test_a_digest_that_does_not_match_is_refused_by_name (tests/test_06_bake.py:561) — 锚：`assertIn('[FAIL]', text)` — 留（产品自报读数）— [FAIL]：传进来的 profile 摘要不匹配时点名拒绝
- test_06_bake.TestBakeOutputs.test_default_profile_warns_it_is_the_builtin_default (tests/test_06_bake.py:422) — 锚：`assertIn('bake.physics_profile_builtin_default', text)` — 留（产品自报读数）— bake.physics_profile_builtin_default：警告码是读数的一格
- test_06_bake.TestBakeOutputs.test_writes_vmd_and_manifest_is_verifiable (tests/test_06_bake.py:202) — 锚：`assertIn('[OK] bake', text)` — 留（产品自报读数）— [OK] bake：bake 成功的自报行（带算子名）

### test_06_portable_package — 判删 0 / 判留 9 / 换形 1（共 10 条，模块共 37 条用例）

- test_06_portable_package.TheCleanExtractAcceptanceTest.test_a_full_bake_runs_on_inputs_brought_from_outside (tests/test_06_portable_package.py:317) — 锚：`assertIn('[OK] bake', blob)` — 留（产品自报读数）— [OK] bake：干净解包环境里这条自报行同样要出现
- test_06_portable_package.TheCleanExtractAcceptanceTest.test_the_gui_really_renders_a_picture (tests/test_06_portable_package.py:401) — 锚：`assertIn('nonblank=true', blob)` — 留（产品自报读数）— nonblank=true：截图探针自报里那一格（画出来的不是空白）
- test_06_portable_package.TheCleanExtractAcceptanceTest.test_the_gui_smoke_test_builds_the_whole_widget_tree (tests/test_06_portable_package.py:345) — 锚：`assertIn('key widgets=15/15', blob)`; `assertIn('platform=offscreen', blob)` — 换形（次序 H1：产品已有的读数）— key widgets=15/15 是产品打印的字面计数；该读 found / expected 两格判相等（platform=offscreen 那一格照旧）
- test_06_portable_package.TheCleanExtractAcceptanceTest.test_the_window_path_walks_the_menu_in_the_purified_environment (tests/test_06_portable_package.py:354) — 锚：`assertIn('platform=offscreen', blob)` — 留（产品自报读数）— platform=offscreen：这条真的在无窗口环境里走了菜单那条路
- test_06_portable_package.TheCounterProofSetTest.test_proof_6_the_acceptance_is_not_blind_to_a_missing_plugin (tests/test_06_portable_package.py:517) — 锚：`assertIn('offscreen', blob)` — 留（产品自报读数）— offscreen 那一格：反证臂要证明这条验收不是瞎的
- test_06_portable_package.TheCounterProofSetTest.test_proof_8_the_window_path_criterion_really_runs_the_binary (tests/test_06_portable_package.py:597) — 锚：`assertIn('offscreen', blob)` — 留（产品自报读数）— offscreen 那一格：判据真的跑到了那个二进制
- test_06_portable_package.TheLicensesTravelWithThePackageTest.test_dropping_a_component_from_the_notices_turns_the_judge_red (tests/test_06_portable_package.py:176) — 锚：`assertIn('THIRD_PARTY_NOTICES', blob)`; `assertIn('Qt', blob)` — 留（盘上字节）— 包里那两份许可证文本（THIRD_PARTY_NOTICES / Qt）真的在
- test_06_portable_package.TheManifestAndLayoutTest.test_the_artifacts_are_gitignored (tests/test_06_portable_package.py:94) — 锚：`assertIn('build', (proc.stdout or '').replace('\\', '/'))`; `assertNotIn('build/dist', (status.stdout or '').replace('\\', '/'))` — 留（结构事实）— 结构事实：产物被 gitignore（git check-ignore 的读数），不是源码文本
- test_06_portable_package.ThePackerRefusesToShipABrokenTreeTest.test_a_missing_required_file_stops_the_zip_from_existing (tests/test_06_portable_package.py:130) — 锚：`assertIn('platforms/qwindows.dll', blob)` — 留（产品自报读数）— 打包器点名缺的那一份文件（platforms/qwindows.dll）
- test_06_portable_package.TheZipIsByteReproducibleTest.test_one_flipped_byte_changes_the_bytes_and_the_judgement (tests/test_06_portable_package.py:226) — 锚：`assertIn('sha256', blob)` — 留（随包文档带 sha256）— zip 可复现判据读的是清单里的 sha256 记账

### test_07_abc — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 7 条用例）

- test_07_abc.AbcSelftestTest.test_missing_required_parameter_fails (tests/test_07_abc.py:155) — 锚：`assertIn('--expected-file', p.stdout + p.stderr)` — 留（答案里的格子名·算子名·退出码）— --expected-file 是参数名

### test_07_export_abc — 判删 0 / 判留 2 / 换形 1（共 3 条，模块共 12 条用例）

- test_07_export_abc.ExportAbcFixtureTest.test_end_before_start_fails (tests/test_07_export_abc.py:255) — 锚：`assertIn('[FAIL]', process.stdout + process.stderr)` — 留（产品自报读数）— [FAIL]：end 早于 start 的拒绝
- test_07_export_abc.ExportAbcFixtureTest.test_missing_required_parameters (tests/test_07_export_abc.py:261) — 锚：`assertIn('--model', process.stdout + process.stderr)`; `assertIn('--output', process.stdout + process.stderr)` — 留（答案里的格子名·算子名·退出码）— 缺参时点名 --model / --output
- test_07_export_abc.ExportAbcFixtureTest.test_two_runs_are_bit_identical (tests/test_07_export_abc.py:277) — 锚：`assertIn('[OK] deterministic', process.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 现在读工具 stdout 里的 [OK] deterministic，应读它的退出码（已在同一用例里判）

### test_08_e2e — 判删 0 / 判留 5 / 换形 0（共 5 条，模块共 14 条用例）

- test_08_e2e.ComposeFailureTest.test_compose_without_sources_is_rejected (tests/test_08_e2e.py:191) — 锚：`assertIn('--from', proc.stderr or proc.stdout)` — 留（答案里的格子名·算子名·退出码）— --from：compose 缺来源时点名它要的那面旗子
- test_08_e2e.ComposeFailureTest.test_stale_sha_in_an_upstream_is_rejected (tests/test_08_e2e.py:175) — 锚：`assertIn('aaaa', proc.stderr or proc.stdout)` — 留（产品行为）— 拒绝里带出那个伪造的上游 sha 前缀（aaaa）
- test_08_e2e.DriverScriptTest.test_driver_reports_a_green_end_to_end_run (tests/test_08_e2e.py:199) — 锚：`assertEqual('report_artifacts', 'report_artifacts')` — 留（答案里的格子名·算子名·退出码）— 驱动脚本答案里的格子名 report_artifacts
- test_08_e2e.EndToEndManifestTest.test_verify_passes_from_an_empty_cwd_even_with_a_decoy_next_to_it (tests/test_08_e2e.py:127) — 锚：`assertIn('[OK] report --verify', proc.stdout)` — 留（产品自报读数）— [OK] report --verify：校验通过的自报行
- test_08_e2e.EndToEndManifestTest.test_verify_passes_from_another_cwd (tests/test_08_e2e.py:120) — 锚：`assertIn('[OK] report --verify', proc.stdout)` — 留（产品自报读数）— [OK] report --verify：同一事实在"空 cwd + 诱饵文件"下的那一臂（与上一条同一句，收拢候选）

### test_08_h1 — 判删 2 / 判留 2 / 换形 0（共 4 条，模块共 30 条用例）

- test_08_h1.H1FromProductsTest.test_text_mode_explains_the_frame_of_reference (tests/test_08_h1.py:128) — 锚：`assertIn('ADR-0001', proc.stdout)`; `assertIn('--absolute-speed 1', proc.stdout)` 等 — 删（措辞）— 文本模式里那句解释性散文（ADR 指针 + --absolute-speed 1 is on, ...），换一种说法就是合法改动
- test_08_h1.H1FromProductsTest.test_text_mode_says_not_executed_for_h2 (tests/test_08_h1.py:159) — 锚：`assertIn('NOT_EXECUTED', proc.stdout)` — 留（产品自报读数）— NOT_EXECUTED 是 h2 结论那一格的闭集值，文本模式必须把它印出来
- test_08_h1.H1ModeTest.test_a_bad_mode_is_rejected (tests/test_08_h1.py:357) — 锚：`assertIn('--h1-mode expects', proc.stderr or proc.stdout)` — 删（措辞）— 半句 --h1-mode expects —— 退出码与旗子名另有判据
- test_08_h1.H1ModeTest.test_replay_does_not_let_the_other_five_through (tests/test_08_h1.py:334) — 锚：`assertIn('velocity_bounded', [c['id'] for c in document['h1']['criteria'] if c['verdict'])`; `assertIn('id', [c['id'] for c in document['h1']['criteria'] if c['verdict'])` 等 — 留（答案里的格子名·算子名·退出码）— criteria 里那条 id（velocity_bounded）是答案的格子名，重放不许放过其余五条

### test_08_h2 — 判删 2 / 判留 7 / 换形 0（共 9 条，模块共 23 条用例）

- test_08_h2.H2ExecutedTest.test_a_real_comparator_run_with_data_becomes_executed (tests/test_08_h2.py:185) — 锚：`assertIn('synthetic', text)`; `assertNotIn('NOT_EXECUTED', text)` — 留（产品自报读数）— 判成的读数是 EXECUTED 而不是 NOT_EXECUTED（同一份答案的两格）
- test_08_h2.H2ExecutedTest.test_a_real_comparator_run_without_oracle_is_not_executed (tests/test_08_h2.py:175) — 锚：`assertIn('oracle', document['h2']['reason'])` — 留（产品自报读数）— 答案的 reason 格必须说出缺的是 oracle
- test_08_h2.H2ExitCodePolicyTest.test_a_bad_switch_value_is_rejected (tests/test_08_h2.py:303) — 锚：`assertIn('--require-h2 must be a switch', proc.stderr or proc.stdout)` — 删（措辞）— 整句 --require-h2 must be a switch
- test_08_h2.H2ExitCodePolicyTest.test_h2_fail_with_the_switch_is_rc1 (tests/test_08_h2.py:261) — 锚：`assertIn('--require-h2', document['exit_code_policy'])`; `assertIn('--require-h2 is on and H2 is EXECUTED/FAIL', proc.stderr)` — 删（措辞）— 整句 --require-h2 is on and H2 is EXECUTED/FAIL；旗子名那一半读的是答案里 exit_code_policy 那一格
- test_08_h2.H2NotExecutedTest.test_empty_object (tests/test_08_h2.py:111) — 锚：`assertIn('mmdm.h2/1', document['h2']['detail'])` — 留（答案里的格子名·算子名·退出码）— mmdm.h2/1 是答案的 schema 号，是身份而不是措辞
- test_08_h2.H2NotExecutedTest.test_executed_false_with_a_pass_verdict_is_still_not_executed (tests/test_08_h2.py:118) — 锚：`assertIn('h2_executed=false', document['h2']['detail'])` — 留（产品自报读数）— h2_executed=false 是答案的格子
- test_08_h2.H2NotExecutedTest.test_executed_true_without_a_verdict (tests/test_08_h2.py:134) — 锚：`assertIn('summary.verdict', document['h2']['detail'])` — 留（答案里的格子名·算子名·退出码）— detail 里点名 summary.verdict 这个字段（格子名）
- test_08_h2.H2NotExecutedTest.test_text_mode_says_not_executed (tests/test_08_h2.py:103) — 锚：`assertIn('NOT_EXECUTED', proc.stdout)` — 留（产品自报读数）— NOT_EXECUTED：文本模式那一格
- test_08_h2.H2NotExecutedTest.test_wrong_schema (tests/test_08_h2.py:154) — 锚：`assertIn('mmdm.other/9', document['h2']['detail'])` — 留（产品自报读数）— 拒绝里必须带出那颗 schema 号（mmdm.other/9 是输入）

### test_08_manifest — 判删 0 / 判留 11 / 换形 0（共 11 条，模块共 29 条用例）

- test_08_manifest.AbcSelftestEndToEndTest.test_abc_artifact_round_trip (tests/test_08_manifest.py:549) — 锚：`assertIn('[OK]', ok.stdout)` — 留（产品自报读数）— [OK] 标记：abc 产物往返后的自报
- test_08_manifest.ManifestDeterminismTest.test_write_mode_rejects_inconsistent_timeline (tests/test_08_manifest.py:395) — 锚：`assertIn('--end', process.stdout + process.stderr)` — 留（答案里的格子名·算子名·退出码）— --end：时间线与参数冲突时点名那面旗子
- test_08_manifest.ManifestDeterminismTest.test_write_mode_requires_a_profile (tests/test_08_manifest.py:401) — 锚：`assertIn('--profile', process.stdout + process.stderr)` — 留（答案里的格子名·算子名·退出码）— --profile：写清单必须给 profile，缺了就点名
- test_08_manifest.ManifestSchemaTest.test_summary_json_is_one_document_on_stdout (tests/test_08_manifest.py:141) — 锚：`assertEqual('mmdm.report/1', 'mmdm.report/1')` — 留（答案里的格子名·算子名·退出码）— mmdm.report/1 是答案的 schema 号
- test_08_manifest.ManifestVerifyFailureTest.test_json_format_failure_still_prints_one_json_document (tests/test_08_manifest.py:322) — 锚：`assertEqual('outputs[0]', 'outputs[0]')` — 留（答案里的格子名·算子名·退出码）— outputs[0] 是答案里的路径格名
- test_08_manifest.ManifestVerifyFailureTest.test_missing_file_of_a_python_written_manifest_also_fails (tests/test_08_manifest.py:243) — 锚：`assertIn('[WARN]', summary.stdout)` — 留（产品自报读数）— [WARN] 标记：缺文件时的自报
- test_08_manifest.ManifestVerifyFailureTest.test_missing_profile_section_fails (tests/test_08_manifest.py:278) — 锚：`assertIn('physics', process.stdout + process.stderr)` — 留（答案里的格子名·算子名·退出码）— 缺的那一段的名字（physics）是清单结构的格子名
- test_08_manifest.ManifestVerifyFailureTest.test_missing_required_field_fails_with_the_field_name (tests/test_08_manifest.py:268) — 锚：`assertIn('timeline.fps', process.stdout + process.stderr)` — 留（答案里的格子名·算子名·退出码）— timeline.fps 是被点名缺掉的字段路径
- test_08_manifest.ManifestVerifyFailureTest.test_verify_passes_for_a_fresh_manifest (tests/test_08_manifest.py:197) — 锚：`assertIn('[OK]', process.stdout)` — 留（产品自报读数）— [OK] 标记：新清单校验通过
- test_08_manifest.ManifestVerifyFailureTest.test_wrong_type_fails_with_the_field_name (tests/test_08_manifest.py:288) — 锚：`assertIn('timeline.frames', process.stdout + process.stderr)` — 留（答案里的格子名·算子名·退出码）— timeline.frames 是字段路径
- test_08_manifest.RelativePathResolutionTest.test_verify_prefers_the_file_next_to_the_manifest (tests/test_08_manifest.py:409) — 锚：`assertIn('[OK]', verify.stdout)` — 留（产品自报读数）— [OK]：相对路径解析走了"清单旁边那一份"

### test_08b_fk_to_ik_snapshot — 判删 4 / 判留 2 / 换形 5（共 11 条，模块共 33 条用例）

- test_08b_fk_to_ik_snapshot.ClearedInitialIsChainScopedTest.test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose (tests/test_08b_fk_to_ik_snapshot.py:846) — 锚：`assertNotIn('collapse.selfcheck.bone', cleared.stdout)` — 换形（次序 H1：产品已有的读数）— 现在读"没有 collapse.selfcheck.bone 这一行"，应读该跑自检结论那一格（清空只作用于链，坏法会让那一格变）
- test_08b_fk_to_ik_snapshot.CollapseGuardsTest.test_a_source_motion_that_cannot_be_reproduced_byte_for_byte_is_refused (tests/test_08b_fk_to_ik_snapshot.py:745) — 锚：`assertIn('collapse.source_not_reproducible', proc.stdout)` — 换形（次序 H1：产品已有的读数）— 现在读拒因前缀串 collapse.source_not_reproducible，应读答案里那一条的 code/refusal 格（不存在则按 H4 删并留说明）
- test_08b_fk_to_ik_snapshot.CollapseGuardsTest.test_initial_must_be_source_or_cleared (tests/test_08b_fk_to_ik_snapshot.py:760) — 锚：`assertIn('--initial must be', proc.stdout)` — 删（措辞）— 半句 --initial must be —— 退出码与旗子名另有判据
- test_08b_fk_to_ik_snapshot.ConversionIsConstraintOnlyTest.test_conversion_refuses_an_illegal_chain_and_writes_no_graph (tests/test_08b_fk_to_ik_snapshot.py:401) — 锚：`assertIn('internal_ik.invalid_constraint', proc.stdout)` — 换形（次序 H1：产品已有的读数）— internal_ik.invalid_constraint 是拒因前缀串，应读答案里的 code 格或退出码
- test_08b_fk_to_ik_snapshot.ConversionIsConstraintOnlyTest.test_conversion_requires_a_bindings_path (tests/test_08b_fk_to_ik_snapshot.py:416) — 锚：`assertIn('--bindings', proc.stdout + proc.stderr)` — 留（答案里的格子名·算子名·退出码）— --bindings：转换必须给绑定图，缺了就点名
- test_08b_fk_to_ik_snapshot.ConversionIsConstraintOnlyTest.test_conversion_writes_only_the_constraint_graph_and_leaves_the_motion_bytes_alone (tests/test_08b_fk_to_ik_snapshot.py:359) — 锚：`assertIn('fk_to_ik.takeover: frames=0', proc.stdout)`; `assertIn('takeover.count=0\n', text)` 等 — 换形（次序 H1：产品已有的读数）— fk_to_ik.takeover: frames=0 是审计行的形状；真正要判的是转移帧数那一格读数（takeover.count）
- test_08b_fk_to_ik_snapshot.DeterminismTest.test_the_solver_is_not_reached_when_nothing_is_taken_over (tests/test_08b_fk_to_ik_snapshot.py:835) — 锚：`assertNotIn('collapse.solve:', proc.stdout)` — 删（内部形状/诊断串）— collapse.solve: 是逐帧审计诊断串，只有这一条读它；换一种打印格式是合法改动
- test_08b_fk_to_ik_snapshot.DirtyMarkIsLoadBearingTest.test_taking_over_a_single_frame_is_the_green_control (tests/test_08b_fk_to_ik_snapshot.py:645) — 锚：`assertIn('solves=0', takeover_lines[0])` — 删（内部形状/诊断串）— collapse.takeover: 的逐帧诊断行同理（帧数那一格读数才是产品面）
- test_08b_fk_to_ik_snapshot.ModelOwnIkTest.test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone (tests/test_08b_fk_to_ik_snapshot.py:724) — 锚：`assertIn('state=off_in_the_source', legacy_proc.stdout)` — 留（盘上字节）— 模型自己的 IK 段被保留/改写是盘上字节的事实（本用例另有字节判据；这条只补一行诊断，见附录收拢）
- test_08b_fk_to_ik_snapshot.ModelOwnIkTest.test_a_taken_over_frame_that_the_models_own_ik_drives_gets_an_ik_off_key (tests/test_08b_fk_to_ik_snapshot.py:672) — 锚：`assertIn('collapse.pmx_ik.whole_motion:', proc.stdout)` — 删（内部形状/诊断串）— collapse.pmx_ik.whole_motion: 是审计诊断串
- test_08b_fk_to_ik_snapshot.RefusalLeavesNoProductTest.test_a_refused_selfcheck_leaves_no_product_and_no_partial_file (tests/test_08b_fk_to_ik_snapshot.py:899) — 锚：`assertIn('collapse.selfcheck_failed', proc.stdout)`; `assertIn('collapse.selfcheck.bone', proc.stdout)` — 换形（次序 H1：产品已有的读数）— collapse.selfcheck_failed 与 collapse.selfcheck.bone 都是诊断串；自检失败要读答案的结论格 + 没有产物这一事实

### test_09_oracle — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 14 条用例）

- test_09_oracle.H2CompareTest.test_amplitude_failure_is_rc1 (tests/test_09_oracle.py:263) — 锚：`assertIn('[FAIL]', proc.stdout)` — 留（产品自报读数）— [FAIL]：幅度不达标时的自报标记
- test_09_oracle.H2CompareTest.test_missing_oracle_is_rc3_and_never_pass (tests/test_09_oracle.py:214) — 锚：`assertIn('未采集', proc.stdout + proc.stderr)`; `assertNotIn('[OK] H2', proc.stdout)` — 留（产品自报读数）— 不许出现 [OK] H2 …… 这一句话另一个是采集侧的中文提示(未采集)；两半都判"没有 oracle 不许 PASS"
- test_09_oracle.OracleCollectorTest.test_wrong_export_fps_refuses_to_write (tests/test_09_oracle.py:178) — 锚：`assertIn('ExportFPS=60.0 != 30', proc.stdout + proc.stderr)` — 留（产品行为）— 错误的导出 fps 拒绝写盘（盘上字节 + 退出码；此处只补一条读数）

### test_09_oracle_vertices — 判删 2 / 判留 0 / 换形 1（共 3 条，模块共 7 条用例）

- test_09_oracle_vertices.DefaultBehaviourUnchangedTest.test_default_config_writes_exactly_the_two_old_files (tests/test_09_oracle_vertices.py:158) — 锚：`assertNotIn('顶点采样', stdout_text)` — 换形（次序 H1：产品已有的读数）— "顶点采样" 是采集脚本 stdout 的中文句子；该读它写下的那份读数里的格子
- test_09_oracle_vertices.DefaultBehaviourUnchangedTest.test_unknown_vertices_value_warns_and_behaves_like_none (tests/test_09_oracle_vertices.py:183) — 锚：`assertIn("vertices='banana' 不认识", stderr_text)` — 删（措辞）— "顶点" 是采集脚本提示语里的词，语法上属于措辞
- test_09_oracle_vertices.DefaultBehaviourUnchangedTest.test_vertices_none_is_the_same_as_absent (tests/test_09_oracle_vertices.py:173) — 锚：`assertNotIn('顶点', stderr_text)` — 删（措辞）— 同上：不许出现"顶点"这个中文词

### test_103_world_start_points — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 12 条用例）

- test_103_world_start_points.TheTwoStartingPointsTest.test_a_name_that_is_not_one_of_the_two_is_refused_and_nothing_is_done (tests/test_103_world_start_points.py:220) — 锚：`assertIn('--preview', blob)`; `assertIn('realtime', blob)` — 留（答案里的格子名·算子名·退出码）— --preview 与 realtime 是入口/模式名（产品面）

### test_10_whole_motion_fold — 判删 4 / 判留 3 / 换形 4（共 11 条，模块共 26 条用例）

- test_10_whole_motion_fold.BaselineNotRelaxedTest.test_a_takeover_does_not_let_a_non_reproducible_source_through (tests/test_10_whole_motion_fold.py:588) — 锚：`assertIn('collapse.source_not_reproducible', proc.stdout)` — 换形（次序 H1：产品已有的读数）— 拒因前缀串 collapse.source_not_reproducible，读答案的 code 格
- test_10_whole_motion_fold.BaselineNotRelaxedTest.test_zero_takeover_is_still_byte_identical_with_the_fold_default_on (tests/test_10_whole_motion_fold.py:569) — 锚：`assertIn('collapse.baseline:', run.stdout)`; `assertIn('identical=true', run.stdout)` 等 — 删（内部形状/诊断串）— collapse.baseline: 是审计诊断串
- test_10_whole_motion_fold.CounterProofIsSparseOnlyTest.test_the_same_knob_breaks_a_sparse_graph_and_this_is_the_regression_recipe (tests/test_10_whole_motion_fold.py:516) — 锚：`assertIn('pmx_ik_fold=off', proc.stdout)` — 换形（次序 H1：产品已有的读数）— 反证旋钮的坏法要读产物字节/退出码，不读它的诊断句子
- test_10_whole_motion_fold.CounterProofIsSparseOnlyTest.test_with_the_whole_motion_taken_over_the_knob_is_inert_and_the_product_stays_correct (tests/test_10_whole_motion_fold.py:497) — 锚：`assertIn('pmx_ik_fold=off', proc.stdout)` — 换形（次序 H1：产品已有的读数）— 同上：整段动作被接管后旋钮无效那一格要读答案读数
- test_10_whole_motion_fold.CounterProofTest.test_the_counter_proof_knob_rejects_a_bad_value (tests/test_10_whole_motion_fold.py:488) — 锚：`assertIn('--pmx_ik_fold must be a switch', bad.stdout + bad.stderr)` — 删（措辞）— 整句 --pmx_ik_fold must be a switch
- test_10_whole_motion_fold.CounterProofTest.test_without_the_fold_the_untouched_frames_drift (tests/test_10_whole_motion_fold.py:465) — 锚：`assertIn('pmx_ik_fold=off', proc.stdout)` — 换形（次序 H1：产品已有的读数）— 漂移那一臂判的应是两个产物字节/读数之差，不是诊断句子
- test_10_whole_motion_fold.WholeMotionConversionTest.test_frame_all_is_refused_by_the_single_frame_form (tests/test_10_whole_motion_fold.py:324) — 锚：`assertIn('--frame', mark.stdout + mark.stderr)` — 留（答案里的格子名·算子名·退出码）— --frame：单帧形式与整段形式冲突时点名那面旗子
- test_10_whole_motion_fold.WholeMotionConversionTest.test_frames_all_marks_every_frame_of_the_motion (tests/test_10_whole_motion_fold.py:300) — 锚：`assertIn('ik_takeover.all:', mark.stdout)` — 删（内部形状/诊断串）— ik_takeover.all: 是审计诊断串
- test_10_whole_motion_fold.WholeMotionConversionTest.test_frames_all_needs_a_motion (tests/test_10_whole_motion_fold.py:310) — 锚：`assertIn('--motion', mark.stdout)` — 留（答案里的格子名·算子名·退出码）— --motion：整段形式必须给动作，缺了就点名
- test_10_whole_motion_fold.WholeMotionConversionTest.test_frames_all_refuses_a_single_goal (tests/test_10_whole_motion_fold.py:318) — 锚：`assertIn('--goal', mark.stdout)` — 留（答案里的格子名·算子名·退出码）— --goal：整段形式不许吃单帧的 goal，点名它
- test_10_whole_motion_fold.WholeMotionFoldTest.test_a_single_frame_takeover_keeps_every_other_frame_at_the_source_pose (tests/test_10_whole_motion_fold.py:339) — 锚：`assertIn('collapse.pmx_ik.whole_motion:', proc.stdout)` — 删（内部形状/诊断串）— collapse.pmx_ik.whole_motion: 是审计诊断串

### test_112_the_mode_is_a_session_cell — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 23 条用例）

- test_112_the_mode_is_a_session_cell.TheEntryParameterStillOpensWithTheSameNameTest.test_an_unknown_name_keeps_the_same_refusal (tests/test_112_the_mode_is_a_session_cell.py:575) — 锚：`assertIn('--preview', blob)`; `assertIn('realtime', blob)` 等 — 留（答案里的格子名·算子名·退出码）— --preview / realtime 是入口与模式名；notIn 'CELL ' 是行标记

### test_11_cli_closure — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 17 条用例）

- test_11_cli_closure.ExampleScriptTest.test_script_runs_end_to_end_and_names_every_step (tests/test_11_cli_closure.py:313) — 锚：`assertIn('[OK] export: PMX sha256', text)` — 留（产品自报读数）— [OK] export: PMX sha256：自报行带的是算子名与它记下的那一格
- test_11_cli_closure.OperatorDualPathTest.test_collapse_writes_the_same_vmd_on_both_fronts (tests/test_11_cli_closure.py:171) — 锚：`assertIn('[driver] operator=collapse ok=True', py.stdout)` — 留（盘上字节）— 两条前端的产物互相比对（同一版产品的两条路），判的是盘上字节
- test_11_cli_closure.OperatorDualPathTest.test_fk_to_ik_builds_the_same_constraint_graph_on_both_fronts (tests/test_11_cli_closure.py:118) — 锚：`assertIn('[driver] operator=fk_to_ik ok=True', py.stdout)` — 留（盘上字节）— 同上：约束图两条前端产出一致
- test_11_cli_closure.OperatorDualPathTest.test_ik_takeover_writes_the_same_graph_and_the_same_goal_on_both_fronts (tests/test_11_cli_closure.py:135) — 锚：`assertIn('[driver] operator=ik_takeover ok=True', py_all.stdout)` — 留（盘上字节）— 同上：ik_takeover 的图与 goal 两条前端一致

### test_11_rest_vs_pose — 判删 0 / 判留 3 / 换形 1（共 4 条，模块共 16 条用例）

- test_11_rest_vs_pose.EvalProbeChainHangTest.test_all_checks_pass (tests/test_11_rest_vs_pose.py:176) — 锚：`assertIn('[OK] eval_probe: 8 checks passed', self.proc.stdout)`; `assertIn('[OK] skin() bind snapshot equals the live rest data', self.proc.stdout)` — 换形（次序 H1：产品已有的读数）— 8 checks passed 是字面计数；该读 checks found / checks expected 两格判相等（逐检查的自报行照旧）
- test_11_rest_vs_pose.EvalProbeChainHangTest.test_rest_data_is_not_written_by_evaluation_or_physics (tests/test_11_rest_vs_pose.py:198) — 锚：`assertIn('[OK] rest data unchanged', self.proc.stdout)` — 留（产品自报读数）— [OK] rest data unchanged：探针自报
- test_11_rest_vs_pose.NegativeControlTest.test_corrupted_rest_control_fails (tests/test_11_rest_vs_pose.py:303) — 锚：`assertIn('[FAIL] rest data unchanged', proc.stdout)`; `assertIn('[FAIL] skin() bind snapshot equals the live rest data', proc.stdout)` — 留（产品自报读数）— [FAIL] 那两行：坏掉 rest 数据时必须由自报行点名
- test_11_rest_vs_pose.NegativeControlTest.test_shifted_comparison_control_fails (tests/test_11_rest_vs_pose.py:296) — 锚：`assertIn('[FAIL] repeat(fresh stepper, bit-identical)', proc.stdout)` — 留（产品自报读数）— [FAIL] repeat(fresh stepper, bit-identical)：自报行点名的是哪一条检查

### test_121_the_digest_operator — 判删 1 / 判留 0 / 换形 0（共 1 条，模块共 10 条用例）

- test_121_the_digest_operator.TheDigestOperatorTest.test_a_pin_the_session_does_not_say_is_refused_by_name (tests/test_121_the_digest_operator.py:316) — 锚：`assertNotIn('ACCEPTED', answer.get('text') or '')` — 删（内部形状/诊断串）— 不许出现 ACCEPTED：读的是答案 text 里的一个词，换个说法就红；该读答案里那一格布尔

### test_124_session_actions_are_operators — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 13 条用例）

- test_124_session_actions_are_operators.TheControlPortAnswersWithBothHalvesTest.test_the_answer_carries_the_conclusion_and_the_data (tests/test_124_session_actions_are_operators.py:156) — 锚：`assertIn('set_frame', answer.get('text', ''))` — 留（答案里的格子名·算子名·退出码）— set_frame 是算子名，答案 text 里必须点到它

### test_128_two_python_exports — 判删 2 / 判留 2 / 换形 0（共 4 条，模块共 30 条用例）

- test_128_two_python_exports.TheCommandLineFrontEndHasNoUiExitTest.test_the_window_program_imports_both_modules (tests/test_128_two_python_exports.py:486) — 锚：`assertIn('END', self.data['asked'].stdout or '')` — 留（产品行为）— 窗口程序 import 两个模块后打出 END（真跑过）
- test_128_two_python_exports.TheCounterProofTest.test_a_document_that_shows_no_example_for_an_entry_yields_none (tests/test_128_two_python_exports.py:685) — 锚：`assertNotIn('invoke_operator', [name for name, _lines in documented_examples(stripped)])` — 删（计数与顺序）— documented_examples 里不许有 invoke_operator：判的是文档条目的集合（枚举 + 计数），文档条目可以合法增减
- test_128_two_python_exports.TheDocumentedExamplesRunOnTheWindowTest.test_the_document_shows_one_example_per_entry_and_they_all_ran (tests/test_128_two_python_exports.py:566) — 锚：`assertIn('DOC_EXAMPLES_END', self.stdout)` — 留（产品行为）— 文档示例真的跑完了（DOC_EXAMPLES_END 是夹具脚本自己打的）
- test_128_two_python_exports.TheExitIsPureReadTest.test_it_never_builds_a_window (tests/test_128_two_python_exports.py:414) — 锚：`assertNotIn('[OK] gui smoke', window.stdout or '')` — 删（内部形状/诊断串）— notIn '[OK] gui smoke'：判"没有建窗口"用一行自报句是代理；该读它自己的退出码与产物（见附录收拢）

### test_129_one_name_two_paths — 判删 1 / 判留 0 / 换形 0（共 1 条，模块共 27 条用例）

- test_129_one_name_two_paths.TheDeclarationTableSaysWhichPathTakesWhatTest.test_the_exit_reports_this_row_in_exactly_one_block (tests/test_129_one_name_two_paths.py:755) — 锚：`assertNotIn('session', self.payload)` — 删（措辞）— 不许出现 session 这个词：入场表现在是答案的格子，单词级措辞断言多余

### test_130_quit_with_save_prompt — 判删 1 / 判留 3 / 换形 0（共 4 条，模块共 28 条用例）

- test_130_quit_with_save_prompt.TheCleanCloseIsNeverAskedAboutTest.test_the_run_is_green_with_an_unarmed_answer_queue (tests/test_130_quit_with_save_prompt.py:497) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— notIn [FAIL]：干净退出这一臂不许有失败标记
- test_130_quit_with_save_prompt.TheClosePathTest.test_the_run_is_green (tests/test_130_quit_with_save_prompt.py:456) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— 同上：关窗那条路绿
- test_130_quit_with_save_prompt.TheHeadlessQuestionIsANamedRefusalTest.test_the_queue_was_never_touched (tests/test_130_quit_with_save_prompt.py:714) — 锚：`assertNotIn('[DIALOG]', self.blob)`; `assertNotIn('[INFO] answer injection', self.blob)` — 删（内部形状/诊断串）— notIn '[DIALOG]' / '[INFO] answer injection'：读的是探针诊断行；"队列没被碰过"该读答案里那几格
- test_130_quit_with_save_prompt.TheMenuPathTest.test_the_run_is_green (tests/test_130_quit_with_save_prompt.py:354) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— notIn [FAIL]：菜单那条关窗路绿

### test_131_the_old_face_is_deleted — 判删 2 / 判留 2 / 换形 0（共 4 条，模块共 8 条用例）

- test_131_the_old_face_is_deleted.TheOldFaceIsGoneTest.test_the_console_and_the_control_port_agree (tests/test_131_the_old_face_is_deleted.py:284) — 锚：`assertIn('DONE', text)` — 留（产品行为）— 控制台与端口给出 DONE（两端等价的行为）
- test_131_the_old_face_is_deleted.TheOldFaceIsGoneTest.test_the_help_does_not_offer_the_old_namespace (tests/test_131_the_old_face_is_deleted.py:273) — 锚：`assertNotIn('mmdm.session', page + self.help.stderr)` — 删（旧物已删）— 不许出现旧命名空间 mmdm.session：这是"旧物已删"的一次性形状，旧名字没了它就永远绿
- test_131_the_old_face_is_deleted.TheOldFaceIsGoneTest.test_the_machine_readable_exit_has_no_session_block (tests/test_131_the_old_face_is_deleted.py:266) — 锚：`assertIn('operators', self.payload)`; `assertIn('python_module', self.payload)` — 删（措辞）— 不许有 session 块 + 点 operators/python_module：前者是旧物已删形状，后者是答案格子名（另判）
- test_131_the_old_face_is_deleted.TheOldFaceIsGoneTest.test_the_mcp_front_end_has_only_the_two_verbs_left (tests/test_131_the_old_face_is_deleted.py:308) — 锚：`assertIn('op', usage.stdout)`; `assertIn('py', usage.stdout)` — 留（答案里的格子名·算子名·退出码）— mcp 前端只剩 op / py 两个动词（入口名是产品面）

### test_133_the_first_windowless_host — 判删 2 / 判留 3 / 换形 0（共 5 条，模块共 33 条用例）

- test_133_the_first_windowless_host.TheNamedRefusalsTest.test_a_value_that_is_not_a_gesture_is_refused (tests/test_133_the_first_windowless_host.py:893) — 锚：`assertIn('wat', stderr)` — 留（产品行为）— 不认识的取值被点名（wat）
- test_133_the_first_windowless_host.TheNamedRefusalsTest.test_an_option_this_gesture_does_not_take_is_refused (tests/test_133_the_first_windowless_host.py:936) — 锚：`assertIn('--wat', stderr)` — 留（答案里的格子名·算子名·退出码）— --wat：这个入口不收的选项要按名字拒
- test_133_the_first_windowless_host.TheNamedRefusalsTest.test_stop_takes_no_port_number_and_says_what_it_looked_for (tests/test_133_the_first_windowless_host.py:897) — 锚：`assertIn('--port', stderr)` — 留（答案里的格子名·算子名·退出码）— --port：stop 不收端口号，点名它
- test_133_the_first_windowless_host.TheNamedRefusalsTest.test_the_same_option_twice_is_refused (tests/test_133_the_first_windowless_host.py:931) — 锚：`assertIn('--port twice', stderr)` — 删（措辞）— 半句 --port twice —— 退出码与"同一个选项给两次"的事实另有判据
- test_133_the_first_windowless_host.TheWholePathTest.test_a_request_that_is_in_the_table_really_runs_here (tests/test_133_the_first_windowless_host.py:432) — 锚：`assertIn('1', self.script.get('text') or '')` — 删（计数与顺序）— 只断言答案 text 里有 '1'：一个字符在任何一份答案里都能命中，判不了"这张表里的请求真的跑了"

### test_134_the_port_declares_what_this_host_serves — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 18 条用例）

- test_134_the_port_declares_what_this_host_serves.TheExitReportsTwoTablesTest.test_the_shared_half_is_the_same_one_in_both_exits (tests/test_134_the_port_declares_what_this_host_serves.py:208) — 锚：`assertEqual('op', [row.get('op') for row in op_rows(self.gui_payload, OPERATOR)` — 留（答案里的格子名·算子名·退出码）— 共享的那一半在两条出口里都是同一份（读的是行里的 op 格）

### test_136_the_host_lives_once_per_data_root — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 17 条用例）

- test_136_the_host_lives_once_per_data_root.TheStaleFileTest.test_start_over_a_stale_file_names_it_and_starts_anyway (tests/test_136_the_host_lives_once_per_data_root.py:563) — 锚：`assertIn('424242', proc.stderr)` — 留（产品自报读数）— 启动时撞到陈旧文件要把它点名（424242 就是那个 pid）

### test_13_gui_shell — 判删 1 / 判留 3 / 换形 0（共 4 条，模块共 9 条用例）

- test_13_gui_shell.GuiShellCounterProofsTest.test_out_of_range_flag_is_refused_with_the_cli_exit_code_and_named (tests/test_13_gui_shell.py:305) — 锚：`assertIn('--substeps', blob)`; `assertIn('--profile', blob)` — 留（答案里的格子名·算子名·退出码）— 越界的旗子被拒时点名 --substeps / --profile
- test_13_gui_shell.GuiShellCounterProofsTest.test_unknown_operator_is_red_and_named (tests/test_13_gui_shell.py:294) — 锚：`assertIn('no_such_operator_at_all', blob)` — 留（产品行为）— 不认识的算子被点名（用户给的那个名字原样带出来）
- test_13_gui_shell.GuiShellSmokeTest.test_smoke_is_green_and_names_every_key_widget (tests/test_13_gui_shell.py:190) — 锚：`assertNotIn('[FAIL]', blob)`; `assertIn('platform=offscreen', blob)` — 留（产品自报读数）— smoke 绿：不许有 [FAIL]
- test_13_gui_shell.GuiShellSmokeTest.test_ticket_12_self_test_numbers_are_unchanged_by_this_ticket (tests/test_13_gui_shell.py:229) — 锚：`assertIn('window=320x200', blob)`; `assertIn('label(visible=1)=302x182', blob)` 等 — 删（计数与顺序）— 钉住 'label(visible=1)=302x182' 这一行的精确像素：布局一改就红，而布局是合法的

### test_140_the_criteria_take_no_time — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 16 条用例）

- test_140_the_criteria_take_no_time.DoctoredCopyTest.test_the_two_known_traps_stay_green (tests/test_140_the_criteria_take_no_time.py:862) — 锚：`assertIn('timeout=self.timeout', text)`; `assertIn('time.sleep(', text)` — 留（结构事实）— 器械元测试：把一份带 time.sleep( 的副本给扫描器，它必须点名——判的是扫描器会不会咬

### test_141_a_run_keeps_no_window — 判删 1 / 判留 5 / 换形 1（共 7 条，模块共 44 条用例）

- test_141_a_run_keeps_no_window.GuiScreenshotTaskTest.test_bat_names_a_missing_exe (tests/test_141_a_run_keeps_no_window.py:429) — 锚：`assertIn('no-such-mmdm_gui.exe', blob)` — 留（产品行为）— 截图任务点名缺的那个可执行文件
- test_141_a_run_keeps_no_window.GuiScreenshotTaskTest.test_bat_passes_the_exe_exit_code_through (tests/test_141_a_run_keeps_no_window.py:411) — 锚：`assertIn('rc=2', blob)` — 留（答案里的格子名·算子名·退出码）— rc=2：bat 必须把 exe 的退出码透传出来（退出码就是产品面）
- test_141_a_run_keeps_no_window.GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path (tests/test_141_a_run_keeps_no_window.py:390) — 锚：`assertIn('platform=offscreen', blob)` — 留（产品自报读数）— platform=offscreen：bat 在没有任何 Qt 的 PATH 下也写出了产物
- test_141_a_run_keeps_no_window.TheKillVerbIsOneCommandOnTheWireTest.test_a_kill_with_an_argument_is_refused_here_and_sends_nothing (tests/test_141_a_run_keeps_no_window.py:693) — 锚：`assertIn('[FAIL] mmdm-mcp: refusing:', as_text(proc.stderr))` — 留（产品自报读数）— [FAIL] mmdm-mcp: refusing: 是 mcp 外壳的拒绝标记
- test_141_a_run_keeps_no_window.TheWholeChainTest.test_the_assembly_runs_on_the_canvas_this_host_handed_over (tests/test_141_a_run_keeps_no_window.py:318) — 锚：`assertIn('vertices', self.appearance.get('text') or '')` — 留（答案里的格子名·算子名·退出码）— 控制端口声明里的格名（vertices）
- test_141_a_run_keeps_no_window.TheWindowlessHostServesTheSharedHalfOnlyTest.test_a_request_that_is_in_the_table_really_runs_here (tests/test_141_a_run_keeps_no_window.py:212) — 锚：`assertIn('1', self.script.get('text') or '')` — 删（计数与顺序）— 又是只断言 text 里有 '1'：同一形状，判不了任何一件事
- test_141_a_run_keeps_no_window.TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_a_misspelled_mode_or_an_unreachable_frame_is_refused_by_name (tests/test_141_a_run_keeps_no_window.py:527) — 锚：`assertIn("--inject_input_change 'bogus' is not one of: none | gravity | substeps | profile-identity", text_of(bogus_proc))`; `assertIn('--inject_input_frame needs --inject_input_change', text_of(alone))` — 换形（次序 H1：产品已有的读数）— 现在读整句 "--inject_input_change 'bogus' is not one of: none / gravity / ..."；该读声明表里 values 那一列（闭集是对产品面，句子不是）

### test_141_the_command_line_declares_its_answers — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 32 条用例）

- test_141_the_command_line_declares_its_answers.TheDeclarationIsTheOnlyPlaceTest.test_an_exit_that_under_reports_one_cell_is_named_cell_by_cell (tests/test_141_the_command_line_declares_its_answers.py:164) — 锚：`assertIn('session', entry['context_requirements'])` — 留（答案里的格子名·算子名·退出码）— 入场表里 context_requirements 那格必须写 session

### test_141_the_flag_matrix_of_the_plain_commands — 判删 5 / 判留 8 / 换形 1（共 14 条，模块共 22 条用例）

- test_141_the_flag_matrix_of_the_plain_commands.BakeDestinationConflictTest.test_both_destinations_are_refused_and_both_flags_are_named (tests/test_141_the_flag_matrix_of_the_plain_commands.py:32) — 锚：`assertIn('--output and --output-dir', text)`; `assertNotIn('[OK]', proc.stdout)` — 删（措辞）— 半句 --output and --output-dir（两个旗子并列的那一句）；"两个都给要拒"由退出码 + 另两条旗子判据兜住
- test_141_the_flag_matrix_of_the_plain_commands.BakeDestinationConflictTest.test_each_destination_alone_still_works (tests/test_141_the_flag_matrix_of_the_plain_commands.py:47) — 锚：`assertIn('[OK] bake', proc.stdout)` — 留（产品自报读数）— [OK] bake：任一目的地单独给都能烤
- test_141_the_flag_matrix_of_the_plain_commands.BakeGravityWithPhysicsOffTest.test_a_non_finite_gravity_is_refused_before_any_physics (tests/test_141_the_flag_matrix_of_the_plain_commands.py:72) — 锚：`assertIn('--gravity', text)`; `assertIn('finite', text)` — 删（措辞）— 拒绝句里的 finite 是词；--gravity 那一半由下一条判
- test_141_the_flag_matrix_of_the_plain_commands.BakeGravityWithPhysicsOffTest.test_gravity_with_physics_off_is_refused (tests/test_141_the_flag_matrix_of_the_plain_commands.py:60) — 锚：`assertIn('--gravity', text)`; `assertIn('--physics', text)` — 留（答案里的格子名·算子名·退出码）— --gravity 与 --physics 一起给要拒，缺旗子时点名
- test_141_the_flag_matrix_of_the_plain_commands.BakeSubstepsWithPhysicsOffTest.test_substeps_with_physics_off_is_refused (tests/test_141_the_flag_matrix_of_the_plain_commands.py:98) — 锚：`assertIn('--substeps', text)`; `assertIn('--physics', text)` — 留（答案里的格子名·算子名·退出码）— --substeps 与 --physics：同上
- test_141_the_flag_matrix_of_the_plain_commands.DumpBonesSubstepsWithoutProfileTest.test_substeps_without_profile_is_refused (tests/test_141_the_flag_matrix_of_the_plain_commands.py:140) — 锚：`assertIn('--substeps', text)`; `assertIn('--profile', text)` — 留（答案里的格子名·算子名·退出码）— --substeps 与 --profile：同上
- test_141_the_flag_matrix_of_the_plain_commands.ExportAbcSubstepsKeptTest.test_no_profile_substeps_is_a_named_warning_recording_the_value (tests/test_141_the_flag_matrix_of_the_plain_commands.py:168) — 锚：`assertIn('[WARN]', proc.stdout)`; `assertIn('--substeps 2 is recorded but has NO effect', proc.stdout)` 等 — 换形（次序 H1：产品已有的读数）— 现在读 [WARN] + 整句 "--substeps 2 is recorded but has NO effect"；该读警告的 code 格与声明表里 substeps 那一行
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsProbeFlagScopeTest.test_instances_without_synthetic_is_refused (tests/test_141_the_flag_matrix_of_the_plain_commands.py:219) — 锚：`assertIn('--instances', text)`; `assertIn('--synthetic', text)` — 留（答案里的格子名·算子名·退出码）— --instances 与 --synthetic 互斥，缺了点名
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsProbeFlagScopeTest.test_synthetic_with_model_is_refused (tests/test_141_the_flag_matrix_of_the_plain_commands.py:202) — 锚：`assertIn('--model', text)`; `assertIn('--synthetic', text)` — 留（答案里的格子名·算子名·退出码）— --model 与 --synthetic 互斥
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsProbeFlagScopeTest.test_synthetic_with_the_second_model_and_offset_is_refused (tests/test_141_the_flag_matrix_of_the_plain_commands.py:210) — 锚：`assertIn('--synthetic', text)` — 留（答案里的格子名·算子名·退出码）— --synthetic 与第二模型 + offset 互斥
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsSelftestProfileTest.test_builtin_alias_still_exits_zero (tests/test_141_the_flag_matrix_of_the_plain_commands.py:273) — 锚：`assertIn("--profile 'builtin'", proc.stdout)` — 删（措辞）— 半句 "--profile 'builtin'"：拒句里引号的排法是措辞
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsSelftestProfileTest.test_known_profile_value_now_warns_and_names_the_flag (tests/test_141_the_flag_matrix_of_the_plain_commands.py:257) — 锚：`assertIn('[WARN]', text)`; `assertIn("--profile 'stable'", text)` — 删（措辞）— 半句 "--profile 'stable'"：同上（[WARN] 那一半由警告码判）
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsSelftestProfileTest.test_unknown_profile_keeps_the_old_wording_and_still_exits_zero (tests/test_141_the_flag_matrix_of_the_plain_commands.py:265) — 锚：`assertIn("--profile 'does-not-exist-yet'", text)` — 删（措辞）— 半句 "--profile 'does-not-exist-yet'"：同上
- test_141_the_flag_matrix_of_the_plain_commands.PhysicsSelftestProfileTest.test_without_profile_the_selftest_is_unchanged_and_has_no_warning (tests/test_141_the_flag_matrix_of_the_plain_commands.py:278) — 锚：`assertNotIn('[WARN]', text)`; `assertNotIn('[FAIL]', text)` 等 — 留（产品自报读数）— 既无 [WARN] 也无 [FAIL]：没有 profile 时自检不带警告

### test_141_the_sources_say_it — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 6 条用例）

- test_141_the_sources_say_it.CatalogFileTest.test_the_catalog_path_carries_its_own_line_ending_rule (tests/test_141_the_sources_say_it.py:159) — 锚：`assertEqual('set', here.get('text'))` — 留（i18n 完整性）— i18n 目录那一份的行尾规则（槽位读出来是 set 那一格）

### test_142_operators_install — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 35 条用例）

- test_142_operators_install.TheInstallReadingTest.test_the_instrument_reports_nothing_but_its_readings (tests/test_142_operators_install.py:209) — 锚：`assertNotIn('[FAIL]', self.reading.all_text)` — 留（产品自报读数）— 安装读数里不许有 [FAIL]：器械只报它的读数

### test_14_viewport — 判删 0 / 判留 16 / 换形 0（共 16 条，模块共 25 条用例）

- test_14_viewport.ViewportDataPathTest.test_dump_has_the_whole_schema_and_two_instances (tests/test_14_viewport.py:159) — 锚：`assertIn('identity=', proc.stdout)` — 留（产品自报读数）— identity= 是 dump 自报里的格名
- test_14_viewport.ViewportInjectionTest.test_bad_instance_spec_is_refused_by_name (tests/test_14_viewport.py:372) — 锚：`assertIn('--instances', blob)`; `assertIn('1:t=1,2', blob)` — 留（答案里的格子名·算子名·退出码）— --instances 的坏规格被拒，并把那句话里那份规格带出来
- test_14_viewport.ViewportInjectionTest.test_injection_moves_exactly_one_vertex_and_changes_the_digest (tests/test_14_viewport.py:315) — 锚：`assertIn('MMDM_VIEWPORT_CORRUPT_VERTEX', proc_b.stdout)` — 留（答案里的格子名·算子名·退出码）— MMDM_VIEWPORT_CORRUPT_VERTEX 是产品的注入缝（环境变量名）
- test_14_viewport.ViewportInjectionTest.test_injection_syntax_error_is_refused_by_name (tests/test_14_viewport.py:348) — 锚：`assertIn('MMDM_VIEWPORT_CORRUPT_VERTEX', blob)` — 留（答案里的格子名·算子名·退出码）— 同上：注入的语法错误也要按这个名字拒
- test_14_viewport.ViewportInjectionTest.test_out_of_range_injection_is_refused_by_name (tests/test_14_viewport.py:363) — 锚：`assertIn('999999', blob)` — 留（产品行为）— 越界的注入下标被点名（999999）
- test_14_viewport.ViewportRenderModeTest.test_dump_without_a_model_is_refused (tests/test_14_viewport.py:470) — 锚：`assertIn('--model', blob)` — 留（答案里的格子名·算子名·退出码）— dump 缺 --model 要点名
- test_14_viewport.ViewportRenderModeTest.test_screenshot_interface_still_works (tests/test_14_viewport.py:510) — 锚：`assertIn('[OK] gui screenshot:', proc.stdout)` — 留（产品自报读数）— [OK] gui screenshot: 是截图路径的自报行
- test_14_viewport.ViewportRenderModeTest.test_shell_contract_is_unchanged_the_smoke_test_is_still_green (tests/test_14_viewport.py:503) — 锚：`assertNotIn('[FAIL]', blob)`; `assertIn('mmdm_viewport', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— notIn [FAIL] + 入口名 mmdm_viewport（入口名是产品面）
- test_14_viewport.ViewportRenderModeTest.test_the_two_shapes_are_two_entries_and_each_takes_only_its_own (tests/test_14_viewport.py:453) — 锚：`assertIn('--shot', blob)` — 留（答案里的格子名·算子名·退出码）— --shot 只属于窗口那一面
- test_14_viewport.ViewportRenderModeTest.test_unknown_viewport_argument_is_a_usage_error (tests/test_14_viewport.py:463) — 锚：`assertIn('--viewport-bogus-flag', blob)` — 留（产品行为）— 不认识的旗子被原样点名
- test_14_viewport.ViewportRhiPolicyTest.test_backend_env_coercion_is_refused_by_name (tests/test_14_viewport.py:413) — 锚：`assertIn('QT_WIDGETS_RHI_BACKEND', blob)`; `assertIn('vulkan', blob)` — 留（答案里的格子名·算子名·退出码）— QT_WIDGETS_RHI_BACKEND 与 vulkan：环境变量与后端名
- test_14_viewport.ViewportRhiPolicyTest.test_cli_and_env_backend_disagreement_is_refused (tests/test_14_viewport.py:427) — 锚：`assertIn('--backend', blob)`; `assertIn('MMDM_RHI_BACKEND', blob)` — 留（答案里的格子名·算子名·退出码）— --backend 与 MMDM_RHI_BACKEND 打起来要点名两边
- test_14_viewport.ViewportRhiPolicyTest.test_probe_uses_d3d11_and_names_the_adapter (tests/test_14_viewport.py:382) — 锚：`assertIn('backend=D3D11', proc.stdout)`; `assertIn('adapter="', proc.stdout)` — 留（产品自报读数）— backend=D3D11 与 adapter="…"：探针自报的两格
- test_14_viewport.ViewportRhiPolicyTest.test_software_rasterizer_is_refused_with_the_device_named (tests/test_14_viewport.py:400) — 锚：`assertIn('QSG_RHI_PREFER_SOFTWARE_RENDERER', blob)`; `assertIn('QSG_RHI_PREFER_SOFTWARE_RENDERER=1', proc.stdout)` 等 — 留（答案里的格子名·算子名·退出码）— QSG_RHI_PREFER_SOFTWARE_RENDERER 是 Qt 的环境变量名，缺了要点名
- test_14_viewport.ViewportRhiPolicyTest.test_unavailable_backend_fails_and_names_it (tests/test_14_viewport.py:391) — 锚：`assertIn('metal', blob)`; `assertNotIn('[OK]', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— metal：不可用的后端名要点名
- test_14_viewport.ViewportRhiPolicyTest.test_unknown_backend_name_is_a_usage_error (tests/test_14_viewport.py:420) — 锚：`assertIn('d3d99', blob)`; `assertIn('d3d11', blob)` — 留（产品行为）— 拼错的后端名被点名，合法名 d3d11 仍在集合里

### test_152_one_command_one_png — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 13 条用例）

- test_152_one_command_one_png.WithoutAnOutputNothingIsWrittenTest.test_a_command_without_an_output_path_is_refused_and_leaves_no_file (tests/test_152_one_command_one_png.py:399) — 锚：`assertIn('--output', text)` — 留（答案里的格子名·算子名·退出码）— 没有输出路径时点名 --output

### test_153_the_session_frame_and_its_device — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 24 条用例）

- test_153_the_session_frame_and_its_device.TheHeadlessWayOnTheCommandLineTest.test_gpu_is_a_named_refusal_and_leaves_no_file (tests/test_153_the_session_frame_and_its_device.py:607) — 锚：`assertIn('gpu', text)`; `assertIn('renderer', text)` — 留（答案里的格子名·算子名·退出码）— gpu / renderer：render_device 那一格的闭集值与渲染器名
- test_153_the_session_frame_and_its_device.TheProjectFileDoesNotCarryTheCellTest.test_the_saved_project_carries_no_render_device_cell (tests/test_153_the_session_frame_and_its_device.py:484) — 锚：`assertNotIn('render_device', json.dumps(document))` — 留（答案里的格子名·算子名·退出码）— 项目文件里不许出现 render_device 这一格（结构事实：那一格不进工程文件）
- test_153_the_session_frame_and_its_device.TheRenderDeviceCellTest.test_a_name_nobody_knows_is_refused_too (tests/test_153_the_session_frame_and_its_device.py:444) — 锚：`assertIn('metal', answer_text(answer))` — 留（答案里的格子名·算子名·退出码）— 不认识的名字（metal）也要按名字拒
- test_153_the_session_frame_and_its_device.TheRenderDeviceCellTest.test_choosing_gpu_is_refused_and_the_cell_stays_where_it_was (tests/test_153_the_session_frame_and_its_device.py:432) — 锚：`assertIn('gpu', answer_text(answer))`; `assertIn('renderer', answer_text(answer))` — 留（答案里的格子名·算子名·退出码）— 选 gpu 被拒，而那一格留在原处（renderer）

### test_159_the_source_tree_is_formatted — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 6 条用例）

- test_159_the_source_tree_is_formatted.AFormatToolOfAnotherVersionTest.test_another_version_is_red_and_names_both_the_found_one_and_the_pin (tests/test_159_the_source_tree_is_formatted.py:427) — 锚：`assertIn('99.0.0', report.text())` — 留（产品自报读数）— 格式化工具版本不匹配要点名两个版本（99.0.0 是输入）
- test_159_the_source_tree_is_formatted.TheCommitThatBypassedTheHookTest.test_a_no_verify_commit_of_an_unformatted_file_is_red_and_names_it (tests/test_159_the_source_tree_is_formatted.py:385) — 锚：`assertIn('src/plain.cpp', report.text())`; `assertNotIn('src/second.h:', report.text())` — 留（产品自报读数）— 扫描器点名那个被绕过的文件，且只点它（src/plain.cpp / 不点 src/second.h）

### test_15_packaged_acceptance_extended — 判删 2 / 判留 2 / 换形 0（共 4 条，模块共 37 条用例）

- test_15_packaged_acceptance_extended.TheAgentFrontEndIsNotOptionalTest.test_a_shim_that_needs_an_interpreter_from_the_path_is_red (tests/test_15_packaged_acceptance_extended.py:952) — 锚：`assertIn('python3', blob)`; `assertIn('[FAIL] mmdm-mcp: refusing:', blob)` — 留（答案里的格子名·算子名·退出码）— 从 PATH 取解释器的 shim 要红，并点名 python3
- test_15_packaged_acceptance_extended.TheControlPortIsUsableInTheCleanRoomTest.test_with_the_preference_off_nothing_listens_and_that_is_visible (tests/test_15_packaged_acceptance_extended.py:226) — 锚：`assertIn('visible', blob)` — 删（措辞）— 只判答案里出现 visible 这个词：换一种说法说同一件事就是合法改动
- test_15_packaged_acceptance_extended.TheCounterProofSetTest.test_proof_4_swapping_the_gui_for_the_cli_breaks_both_new_entry_arms (tests/test_15_packaged_acceptance_extended.py:302) — 锚：`assertIn('python', blob)` — 删（措辞）— 只判 blob 里有 python 这个词：判不了"换掉 GUI 那一条臂真的坏了"
- test_15_packaged_acceptance_extended.TheCounterProofSetTest.test_proof_8_the_windeployqt_arm_does_not_eat_the_machine_path (tests/test_15_packaged_acceptance_extended.py:361) — 锚：`assertIn('Qt6Network.dll', blob)` — 留（盘上字节）— Qt6Network.dll：windeployqt 那一条臂不许吃掉机器路径

### test_15_timeline — 判删 0 / 判留 7 / 换形 1（共 8 条，模块共 34 条用例）

- test_15_timeline.CliDisciplineTest.test_dump_without_model_is_refused (tests/test_15_timeline.py:652) — 锚：`assertIn('--model', text_of(proc))`; `assertIn('--project-load', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— --model 与 --project-load：dump 缺参时点名
- test_15_timeline.CliDisciplineTest.test_one_entry_takes_one_shape_and_nothing_else (tests/test_15_timeline.py:666) — 锚：`assertIn('timeline_probe', text_of(proc))`; `assertIn('--viewport-dump', text_of(proc))` 等 — 留（答案里的格子名·算子名·退出码）— timeline_probe 入口名与它自己那几张表对应的旗子
- test_15_timeline.CliDisciplineTest.test_scrub_out_of_range_is_refused (tests/test_15_timeline.py:627) — 锚：`assertIn('41', text_of(proc))` — 留（产品行为）— 越界的 scrub 被点名（41 是那一帧的号）
- test_15_timeline.CliDisciplineTest.test_substeps_without_a_real_profile_is_refused (tests/test_15_timeline.py:660) — 锚：`assertIn('--substeps', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— --substeps 没有真 profile 时被拒并点名
- test_15_timeline.CliDisciplineTest.test_unknown_argument_is_rc2_and_the_old_flags_are_gone (tests/test_15_timeline.py:697) — 锚：`assertIn('--timeline-fps', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— --timeline-fps 是退场的旗子，被点名拒绝
- test_15_timeline.Ticket13ContractTest.test_smoke_test_is_still_green (tests/test_15_timeline.py:795) — 锚：`assertIn('key widgets=15/15', text)`; `assertIn('mmdm_timeline', text)` — 换形（次序 H1：产品已有的读数）— smoke 的 key widgets=15/15 同族：该读 found / expected 两格判相等；入口名 mmdm_timeline 那一半照旧
- test_15_timeline.Ticket13ContractTest.test_window_mode_can_write_a_png_for_the_eyes (tests/test_15_timeline.py:804) — 锚：`assertIn('[OK] gui screenshot', text_of(proc))` — 留（产品自报读数）— [OK] gui screenshot：窗口模式也能出一张 png
- test_15_timeline.TimelineWidgetProbeTest.test_probe_without_session_still_has_the_widget (tests/test_15_timeline.py:761) — 锚：`assertIn('[OK]   mmdm_timeline [', text_of(proc))` — 留（产品自报读数）— [OK]   mmdm_timeline [：smoke 报告里逐控件的一行（行里带控件名）

### test_16_selection — 判删 0 / 判留 6 / 换形 1（共 7 条，模块共 32 条用例）

- test_16_selection.GizmoCliContractTest.test_smoke_test_contract_is_untouched (tests/test_16_selection.py:978) — 锚：`assertIn('key widgets=15/15', text)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等；同一格在 14 个模块各判一遍，收拢归第四刀
- test_16_selection.GizmoEntryHelpTest.test_each_entry_renders_its_own_parameter_table_and_the_op_grammar (tests/test_16_selection.py:811) — 锚：`assertIn('--op', text)` — 留（答案里的格子名·算子名·退出码）— --op 是那个条目的参数名
- test_16_selection.GizmoEntryHelpTest.test_op_is_the_repeatable_one_and_the_others_are_not (tests/test_16_selection.py:825) — 锚：`assertIn('--radius', blob)` — 留（答案里的格子名·算子名·退出码）— --radius 是可重复/不可重复的那一格
- test_16_selection.GizmoEntryRefusalTest.test_renaming_the_recommended_entry_makes_that_judgement_red (tests/test_16_selection.py:952) — 锚：`assertIn('gizmo_dump', blob)` — 留（答案里的格子名·算子名·退出码）— gizmo_dump 是算子名：改掉推荐条目名要红
- test_16_selection.GizmoEntryRefusalTest.test_the_mouse_entries_refuse_a_data_path_operator_by_name_and_name_the_entry (tests/test_16_selection.py:932) — 锚：`assertIn('gizmo_dump', blob)` — 留（答案里的格子名·算子名·退出码）— 同上：鼠标类条目拒绝数据通路算子时点名它
- test_16_selection.HeadlessEqualsGuiTest.test_probe_reports_both_paths_and_they_are_bit_identical (tests/test_16_selection.py:660) — 锚：`assertIn('same=true', self.text)` — 留（产品自报读数）— same=true：两条路走出来逐位相同的自报格子
- test_16_selection.HeadlessEqualsGuiTest.test_widget_pixel_injection_is_caught_and_named (tests/test_16_selection.py:696) — 锚：`assertIn('transform_sha256', text)` — 留（答案里的格子名·算子名·退出码）— transform_sha256 是答案里的格名

### test_173_the_two_arms_on_one_state — 判删 1 / 判留 1 / 换形 0（共 2 条，模块共 8 条用例）

- test_173_the_two_arms_on_one_state.TheTwoArmsOfOneStateAgreeTest.test_the_witness_ran_and_answered (tests/test_173_the_two_arms_on_one_state.py:95) — 锚：`assertNotIn('[FAIL]', text)` — 留（产品自报读数）— notIn [FAIL]：见证那一跑真是绿的
- test_173_the_two_arms_on_one_state.TheWitnessIsInternalButInTheHelpTextTest.test_the_help_text_of_the_entry_names_it (tests/test_173_the_two_arms_on_one_state.py:154) — 锚：`assertIn('usage:', self.entry_help.stdout)` — 删（措辞）— usage: 是帮助文本的栏目标题（与 operators: / params: 同一形状）

### test_180_the_batch_is_reconciled — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 6 条用例）

- test_180_the_batch_is_reconciled.TheBatchIsReconciledTest.test_a_protocol_number_that_is_not_this_batch_delivery_is_red_and_names_it (tests/test_180_the_batch_is_reconciled.py:113) — 锚：`assertIn('mmdm.control/6', text)` — 留（答案里的格子名·算子名·退出码）— mmdm.control/6 是控制端口的协议号（三处同一个号，身份不是措辞）
- test_180_the_batch_is_reconciled.TheBatchIsReconciledTest.test_an_api_schema_that_moved_is_red_and_names_it (tests/test_180_the_batch_is_reconciled.py:130) — 锚：`assertIn('mmdm.api/10', text)` — 留（答案里的格子名·算子名·退出码）— mmdm.api/10 是对外机读出口的 schema 号

### test_182_the_internal_operator_list_ships — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 18 条用例）

- test_182_the_internal_operator_list_ships.TheCommandWithoutAPackageTest.test_the_default_program_is_the_window_program_at_the_build_directory (tests/test_182_the_internal_operator_list_ships.py:423) — 锚：`assertIn('python_module_gui', payload)` — 留（答案里的格子名·算子名·退出码）— python_module_gui 是答案里的模块格名

### test_184_the_window_takes_input_and_acts — 判删 1 / 判留 2 / 换形 0（共 3 条，模块共 18 条用例）

- test_184_the_window_takes_input_and_acts.PlayMovesTheSessionNotOnlyTheCursorTest.test_a_cursor_that_moved_alone_is_red_and_names_both_numbers (tests/test_184_the_window_takes_input_and_acts.py:546) — 锚：`assertIn('5', text)`; `assertIn('2', text)` — 留（产品自报读数）— 一次播放里那两个数（光标 5 / 帧 2）都必须出现在读数里
- test_184_the_window_takes_input_and_acts.PlayMovesTheSessionNotOnlyTheCursorTest.test_zero_and_negative_ticks_are_refused_by_name (tests/test_184_the_window_takes_input_and_acts.py:555) — 锚：`assertIn('ticks', text)`; `assertIn('POSITIVE', text)` — 删（措辞）— 拒绝句里的大写词 POSITIVE 是措辞；越界的 tick 要由退出码 + 参数名判
- test_184_the_window_takes_input_and_acts.TheWholeStringOfOpsOnThisTreeTest.test_closing_the_window_goes_through_the_exit_flow (tests/test_184_the_window_takes_input_and_acts.py:522) — 锚：`assertIn('outcome_closes=1', lines[0])`; `assertIn('window_visible=0', lines[0])` — 留（产品自报读数）— 退出流程的两格读数：outcome_closes=1 与 window_visible=0

### test_186_the_probe_takes_a_script — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 10 条用例）

- test_186_the_probe_takes_a_script.ARefusedCallIsNamedTest.test_the_probe_names_the_operator_that_was_refused (tests/test_186_the_probe_takes_a_script.py:239) — 锚：`assertIn('select_bone', blob)` — 留（答案里的格子名·算子名·退出码）— 被拒的算子名（select_bone）要出现在拒绝里
- test_186_the_probe_takes_a_script.TheEntryHelpFollowsTheInputTest.test_the_one_input_is_refused_by_name (tests/test_186_the_probe_takes_a_script.py:266) — 锚：`assertIn('--script', blob)`; `assertNotIn('--op', blob)` 等 — 留（答案里的格子名·算子名·退出码）— --script 是这个入口唯一那条输入，且退场的 --op 不许再出现在同一面
- test_186_the_probe_takes_a_script.TheEntryHelpFollowsTheInputTest.test_the_retired_input_is_refused_by_name (tests/test_186_the_probe_takes_a_script.py:276) — 锚：`assertIn('--op', blob)`; `assertIn('--script', blob)` 等 — 留（答案里的格子名·算子名·退出码）— 同一条事实的另一半：退场的 --op 被点名拒绝，唯一那条输入 --script 仍在
- test_186_the_probe_takes_a_script.TheScriptConclusionIsNotHiddenTest.test_the_probe_still_prints_its_closing_lines (tests/test_186_the_probe_takes_a_script.py:209) — 锚：`assertIn('[STATE] window app-session ', stdout)`; `assertIn('[MENU] window menu after-ops rows=', stdout)` 等 — 留（产品自报读数）— 探针自报行（[STATE] / [MENU] 行里的格）

### test_187_the_window_dialect_is_gone — 判删 0 / 判留 6 / 换形 0（共 6 条，模块共 9 条用例）

- test_187_the_window_dialect_is_gone.TheDialectFilesAreGoneTest.test_the_scan_says_what_it_saw (tests/test_187_the_window_dialect_is_gone.py:94) — 锚：`assertIn('exemptions:', blob)` — 留（产品自报读数）— 扫描器要说清它看到了什么（exemptions: 那一行）
- test_187_the_window_dialect_is_gone.TheDialectFilesAreGoneTest.test_this_tree_is_clean (tests/test_187_the_window_dialect_is_gone.py:106) — 锚：`assertIn('[SCAN]', blob)`; `assertNotIn('[FAIL]', blob)` — 留（产品自报读数）— [SCAN] 行 + 不许有 [FAIL]：那个扫描器在这一棵树上必须干净
- test_187_the_window_dialect_is_gone.TheScanHasTeethTest.test_a_call_that_hands_op_to_the_probe_is_named_with_its_file_and_line (tests/test_187_the_window_dialect_is_gone.py:118) — 锚：`assertIn('tools/example_probe.py:3', blob)`; `assertIn('--op', blob)` 等 — 留（产品自报读数）— 扫描器点名 file:line（结构事实：那一个调用在第三行）
- test_187_the_window_dialect_is_gone.TheScanHasTeethTest.test_a_call_that_hands_the_removed_entry_name_in_is_named_with_its_file_and_line (tests/test_187_the_window_dialect_is_gone.py:131) — 锚：`assertIn('tools/example_probe.py:2', blob)`; `assertIn('window_probe', blob)` 等 — 留（产品自报读数）— 同上：退场的入口名被点名，行号也对上
- test_187_the_window_dialect_is_gone.TheScanHasTeethTest.test_a_dialect_symbol_left_in_the_source_is_named_with_its_file_and_line (tests/test_187_the_window_dialect_is_gone.py:149) — 锚：`assertIn('src/gui/anything.h:3', blob)`; `assertIn('WindowOpKind', blob)` 等 — 留（产品自报读数）— 同上：残留的方言符号被点名，带文件名与行号
- test_187_the_window_dialect_is_gone.TheScanHasTeethTest.test_an_exemption_that_covers_nothing_is_red (tests/test_187_the_window_dialect_is_gone.py:160) — 锚：`assertIn('tests/no_such_test.py', blob)` — 留（产品自报读数）— 盖不住任何东西的豁免要红并点名它

### test_188_the_probe_is_the_python_entry — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 11 条用例）

- test_188_the_probe_is_the_python_entry.TheRemovedEntryNameIsNotAnEntryTest.test_the_removed_entry_name_is_no_entry_any_more (tests/test_188_the_probe_is_the_python_entry.py:112) — 锚：`assertNotIn('[STEP]', blob)` — 留（产品自报读数）— 退场的入口名不再是入口（打不出 [STEP] 行 = 什么都没跑）
- test_188_the_probe_is_the_python_entry.TheScreenshotAndProfileArmsAreStillRedTest.test_a_profile_name_that_does_not_exist_is_refused_by_name (tests/test_188_the_probe_is_the_python_entry.py:149) — 锚：`assertIn('--profile', blob)`; `assertNotIn('[STEP]', proc.stdout or '')` — 留（答案里的格子名·算子名·退出码）— --profile 不存在时按名字拒，且不跑窗口
- test_188_the_probe_is_the_python_entry.TheScreenshotAndProfileArmsAreStillRedTest.test_a_shot_path_that_is_empty_is_refused_by_name (tests/test_188_the_probe_is_the_python_entry.py:137) — 锚：`assertIn('--shot', blob)`; `assertNotIn('[STEP]', proc.stdout or '')` — 留（答案里的格子名·算子名·退出码）— --shot 空路径按名字拒

### test_18_keyframing_loop — 判删 2 / 判留 4 / 换形 1（共 7 条，模块共 22 条用例）

- test_18_keyframing_loop.HandleHitTest.test_headless_only_contracts (tests/test_18_keyframing_loop.py:359) — 锚：`assertIn('spin', dump_text(proc))` — 删（措辞）— 只判 dump 文本里出现 spin 这个词
- test_18_keyframing_loop.HandleHitTest.test_injection_that_always_returns_the_nearest_is_caught_and_named (tests/test_18_keyframing_loop.py:348) — 锚：`assertIn('MMDM_GIZMO_HIT_NEAREST', text)` — 留（答案里的格子名·算子名·退出码）— MMDM_GIZMO_HIT_NEAREST 是注入缝的环境变量名
- test_18_keyframing_loop.WindowModeTest.test_offscreen_window_mode_fails_by_name_and_leaves_no_png (tests/test_18_keyframing_loop.py:453) — 锚：`assertIn('RHI', text)` — 删（措辞）— 只判文本里有 RHI 三个字母
- test_18_keyframing_loop.WindowModeTest.test_smoke_contract_is_untouched (tests/test_18_keyframing_loop.py:514) — 锚：`assertIn('key widgets=15/15', text)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_18_keyframing_loop.WindowModeTest.test_the_form_is_given_by_the_entry_name (tests/test_18_keyframing_loop.py:487) — 锚：`assertIn('gizmo_probe', text)`; `assertIn('--viewport-dump', text)` — 留（答案里的格子名·算子名·退出码）— gizmo_probe 入口名 + --viewport-dump 参数名
- test_18_keyframing_loop.WindowModeTest.test_the_shot_parameter_belongs_to_the_window_entry_only (tests/test_18_keyframing_loop.py:468) — 锚：`assertIn('--shot', text)` — 留（答案里的格子名·算子名·退出码）— --shot 只属于窗口那一个条目
- test_18_keyframing_loop.WindowModeTest.test_window_mode_refuses_data_path_ops_by_name (tests/test_18_keyframing_loop.py:497) — 锚：`assertIn('keypose', text)`; `assertIn('gizmo_dump', text)` — 留（答案里的格子名·算子名·退出码）— keypose 与 gizmo_dump：方言词与算子名的分界

### test_20_project_file — 判删 1 / 判留 6 / 换形 0（共 7 条，模块共 22 条用例）

- test_20_project_file.ProjectFormatTest.test_a_newer_format_is_refused_with_the_version_named (tests/test_20_project_file.py:584) — 锚：`assertIn('mmdm.project/7', text)`; `assertIn('mmdm.project/1', text)` — 留（答案里的格子名·算子名·退出码）— mmdm.project/7 与 /1：读到的版本号要出现在拒绝里（schema 号是身份）
- test_20_project_file.ProjectFormatTest.test_missing_required_fields_are_refused_by_name (tests/test_20_project_file.py:601) — 锚：`assertIn('frame', text_of(proc))`; `assertIn('project', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— 缺字段时点名 frame / project
- test_20_project_file.ProjectGraphTest.test_a_graph_that_does_not_match_the_model_is_refused_by_name (tests/test_20_project_file.py:735) — 锚：`assertIn('6', text)`; `assertNotIn('text_hex', doc['ik_graph'])` — 留（结构事实）— 结构事实：图里不许有 text_hex 这条文本通路；'6' 那一半是链数
- test_20_project_file.ProjectRecordHonestyTest.test_a_record_larger_than_the_truth_does_not_win (tests/test_20_project_file.py:529) — 锚：`assertIn('900', text_of(proc2))`; `assertIn('620', text_of(proc2))` — 留（产品自报读数）— 记录的数不许比真值大：900 与 620 两个数都要出现在读数里
- test_20_project_file.ProjectRoundTripTest.test_a_missing_motion_source_is_named_not_silent (tests/test_20_project_file.py:444) — 锚：`assertIn('t20-does-not-exist.vmd', log_text)` — 留（产品行为）— 缺的动作源要点名那个文件名
- test_20_project_file.ProjectRoundTripTest.test_save_is_not_an_undoable_action (tests/test_20_project_file.py:399) — 锚：`assertNotIn('shrink-last-frame-keys', text)`; `assertNotIn('"undo"', text)` — 留（结构事实）— 结构事实：保存不是可撤销动作（会话日志里没有那条动作也没有 undo 项）
- test_20_project_file.ProjectStartOptionTest.test_the_start_option_comes_from_the_file_and_the_end_is_still_recomputed (tests/test_20_project_file.py:564) — 锚：`assertIn('5', text_of(proc2))` — 删（计数与顺序）— 只断言读数里有 5 这一个数字

### test_21_eval_probe_selfchecks — 判删 0 / 判留 0 / 换形 1（共 1 条，模块共 4 条用例）

- test_21_eval_probe_selfchecks.EvalProbeRunsEverywhereTest.test_single_leg_ik_bind_snapshot_is_bit_identical (tests/test_21_eval_probe_selfchecks.py:119) — 锚：`assertIn('[OK] skin() bind snapshot equals the live rest data: checked=yes vertices=24 max|delta|=0 worst_vertex=-1', proc.stdout)` — 换形（次序 H1：产品已有的读数）— 现在钉住整行 [OK] skin() bind snapshot …：该读那一行里的格（checked / vertices / max/delta/）

### test_23_report_flag_scope — 判删 1 / 判留 7 / 换形 0（共 8 条，模块共 9 条用例）

- test_23_report_flag_scope.ExitCodeIsTheVerdictTest.test_the_h1_section_is_really_there_in_text_mode (tests/test_23_report_flag_scope.py:131) — 锚：`assertIn('[INFO] H1 PASS', proc.stdout)` — 留（产品自报读数）— [INFO] H1 PASS 是报告文本模式的结论行
- test_23_report_flag_scope.HelpStatesTheConstraintTest.test_extra_arguments_after_help_are_rejected_not_dropped (tests/test_23_report_flag_scope.py:156) — 锚：`assertIn('junk', text)` — 留（产品行为）— 多余的参数被原样点名（junk）
- test_23_report_flag_scope.OutOfScopeFlagGuardTest.test_an_empty_value_is_not_silently_dropped (tests/test_23_report_flag_scope.py:106) — 锚：`assertIn('--h1-mode', text)` — 留（答案里的格子名·算子名·退出码）— --h1-mode 空值不许被静默丢掉
- test_23_report_flag_scope.OutOfScopeFlagGuardTest.test_every_h1_only_flag_is_rejected_with_verify (tests/test_23_report_flag_scope.py:83) — 锚：`assertIn('--artifacts', text)` — 留（答案里的格子名·算子名·退出码）— --artifacts 与 verify 互斥时点名
- test_23_report_flag_scope.OutOfScopeFlagGuardTest.test_flags_of_other_modes_are_rejected_too (tests/test_23_report_flag_scope.py:94) — 锚：`assertIn('--output', text)`; `assertIn('--artifacts', text)` 等 — 留（答案里的格子名·算子名·退出码）— --output / --artifacts / --from / --compose 四个旗子各自被点名
- test_23_report_flag_scope.OutOfScopeFlagGuardTest.test_h1_mode_with_verify_is_rejected_and_names_flag_and_requirement (tests/test_23_report_flag_scope.py:74) — 锚：`assertIn('--h1-mode', text)`; `assertIn('--artifacts', text)` 等 — 留（答案里的格子名·算子名·退出码）— --h1-mode 与 --artifacts 同时给的拒绝（且不许有 [OK]）
- test_23_report_flag_scope.OutOfScopeFlagGuardTest.test_plain_artifacts_is_unchanged (tests/test_23_report_flag_scope.py:118) — 锚：`assertIn('h1', document)` — 删（措辞）— 只判文档/答案里有 h1 这个词
- test_23_report_flag_scope.OutOfScopeFlagGuardTest.test_plain_verify_is_unchanged (tests/test_23_report_flag_scope.py:113) — 锚：`assertIn('[OK] report --verify', proc.stdout)` — 留（产品自报读数）— [OK] report --verify：plain verify 未被改动

### test_23_vmd_key_order — 判删 3 / 判留 2 / 换形 1（共 6 条，模块共 10 条用例）

- test_23_vmd_key_order.CollapseReproducesTheTwelveSamplesTest.test_every_sample_collapses_to_its_own_bytes (tests/test_23_vmd_key_order.py:178) — 锚：`assertIn('collapse.baseline:', proc.stdout)`; `assertIn('identical=true', proc.stdout)` 等 — 删（内部形状/诊断串）— collapse.baseline: 是审计诊断串
- test_23_vmd_key_order.FileLevelRoundTripTest.test_selftest_is_green_on_the_real_products_and_the_twelve_samples (tests/test_23_vmd_key_order.py:213) — 锚：`assertNotIn('[FAIL]', self.proc.stdout)` — 留（产品自报读数）— 不许有 [FAIL]：真实产物上的自检绿
- test_23_vmd_key_order.HandmadeWorstCaseTest.test_read_then_write_is_byte_for_byte (tests/test_23_vmd_key_order.py:263) — 锚：`assertNotIn('[FAIL]', self.proc.stdout)`; `assertIn('collapse.baseline:', proc.stdout)` 等 — 删（内部形状/诊断串）— 审计串 collapse.baseline:（notIn [FAIL] 那一半由 279 判）
- test_23_vmd_key_order.TheJudgementWasNotRelaxedTest.test_collapse_now_accepts_interleaved_tracks (tests/test_23_vmd_key_order.py:296) — 锚：`assertIn('collapse.baseline:', proc.stdout)`; `assertIn('identical=true', proc.stdout)` — 删（内部形状/诊断串）— 审计串 collapse.baseline:
- test_23_vmd_key_order.TheJudgementWasNotRelaxedTest.test_collapse_still_refuses_a_source_it_cannot_reproduce (tests/test_23_vmd_key_order.py:310) — 锚：`assertIn('collapse.source_not_reproducible', text)` — 换形（次序 H1：产品已有的读数）— 拒因前缀串 collapse.source_not_reproducible，读答案的 code 格或退出码
- test_23_vmd_key_order.TheJudgementWasNotRelaxedTest.test_the_self_check_still_reports_what_it_cannot_reproduce (tests/test_23_vmd_key_order.py:333) — 锚：`assertIn('[FAIL]', text)` — 留（产品自报读数）— [FAIL]：自检报出它没法复现的那一条

### test_24_camera_interp_byte_order — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 8 条用例）

- test_24_camera_interp_byte_order.CameraInterpByteOrderTest.test_io_selftest_camera_write_read_round_trip_is_green (tests/test_24_camera_interp_byte_order.py:221) — 锚：`assertNotIn('[FAIL]', blob)` — 留（产品自报读数）— 不许有 [FAIL]：相机 interp 往返的读写自检

### test_25_interleaved_tracks — 判删 1 / 判留 2 / 换形 0（共 3 条，模块共 10 条用例）

- test_25_interleaved_tracks.HandmadeInterleavedTest.test_collapse_reproduces_it_byte_for_byte (tests/test_25_interleaved_tracks.py:178) — 锚：`assertIn('collapse.baseline:', proc.stdout)`; `assertIn('identical=true', proc.stdout)` — 删（内部形状/诊断串）— 审计串 collapse.baseline:
- test_25_interleaved_tracks.HandmadeInterleavedTest.test_file_level_and_internal_order_round_trip (tests/test_25_interleaved_tracks.py:162) — 锚：`assertNotIn('[FAIL]', self.proc.stdout)` — 留（产品自报读数）— 不许有 [FAIL]：文件级往返的顺序判据
- test_25_interleaved_tracks.StillRefusedTest.test_the_file_level_self_check_still_reports_what_it_cannot_reproduce (tests/test_25_interleaved_tracks.py:276) — 锚：`assertIn('[FAIL]', text)` — 留（产品自报读数）— [FAIL]：文件级自检真的报了它没法复现的东西

### test_26_saba_harness_recipe — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 8 条用例）

- test_26_saba_harness_recipe.SabaFetchChainTest.test_the_pin_lives_in_the_verifier_and_is_a_full_sha (tests/test_26_saba_harness_recipe.py:61) — 锚：`assertIn('SABA_URL', text)` — 留（结构事实）— 结构事实：pin 住在校验器里且是全 sha（SABA_URL 是那份工具的常量名）
- test_26_saba_harness_recipe.SabaFetchChainTest.test_the_task_calls_the_verifier_in_fetch_mode (tests/test_26_saba_harness_recipe.py:54) — 锚：`assertIn('verify_saba_harness', text)`; `assertIn('.fetch()', text)` 等 — 留（结构事实）— 结构事实：任务真的调到那一份校验器（verify_saba_harness / .fetch() / pinned_python）
- test_26_saba_harness_recipe.SabaFetchChainTest.test_vendor_refs_registers_the_harness_and_its_own_fetch_command (tests/test_26_saba_harness_recipe.py:68) — 锚：`assertIn('"saba-harness"', text)`; `assertIn('FETCH_COMMANDS', text)` — 留（结构事实）— 结构事实：vendor_refs 登记了 harness 与它自己的 fetch 命令

### test_27_collect_semantics — 判删 4 / 判留 3 / 换形 0（共 7 条，模块共 24 条用例）

- test_27_collect_semantics.InputAccountingTest.test_a_missing_hashing_py_is_an_error_and_writes_nothing (tests/test_27_collect_semantics.py:401) — 锚：`assertIn('hashing.py', text_out)`; `assertIn('与配置同目录', text_out)` — 删（措辞）— 中文提示句"与配置同目录"是散文；hashing.py 那半是文件名
- test_27_collect_semantics.InputAccountingTest.test_a_missing_input_file_is_an_error_and_writes_nothing (tests/test_27_collect_semantics.py:393) — 锚：`assertIn('sha256', proc.stdout + proc.stderr)` — 留（随包文档带 sha256）— 采集账目里那份 sha256 记账
- test_27_collect_semantics.InputAccountingTest.test_physics_reset_is_a_boolean_never_null (tests/test_27_collect_semantics.py:441) — 锚：`assertIn('physics_reset', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— physics_reset 是读数里的格名（布尔，不是 null）
- test_27_collect_semantics.InputGateReadSideTest.test_the_gate_lists_the_fields_and_files_it_looked_at (tests/test_27_collect_semantics.py:461) — 锚：`assertIn('physics_reset', lines)`; `assertIn('path=', lines)` — 留（产品自报读数）— 入口要说清它看过哪些字段与文件（physics_reset / path=）
- test_27_collect_semantics.SwitchCopyTest.test_absent_switches_are_null_and_do_not_crash (tests/test_27_collect_semantics.py:277) — 锚：`assertIn('switches', proc.stderr)` — 删（措辞）— 只判 stderr 里有 switches 这个词
- test_27_collect_semantics.SwitchCopyTest.test_non_object_switches_is_null_and_warns (tests/test_27_collect_semantics.py:293) — 锚：`assertIn('switches', proc.stderr)` — 删（措辞）— 同上：switches 这个词
- test_27_collect_semantics.VertexStreamFactsTest.test_vertex_stream_facts_are_recorded_for_this_window (tests/test_27_collect_semantics.py:307) — 锚：`assertIn('顶点采样', stdout_text)` — 删（措辞）— 中文片段"顶点采样"是采集脚本的提示语

### test_27_invalid_params_exit_code — 判删 1 / 判留 4 / 换形 0（共 5 条，模块共 18 条用例）

- test_27_invalid_params_exit_code.HelpSurfaceTest.test_help_never_executes_an_operator_and_leaves_no_file (tests/test_27_invalid_params_exit_code.py:316) — 锚：`assertNotIn('[OK]', proc.stdout)` — 留（产品自报读数）— help 不许执行算子：不许有 [OK]
- test_27_invalid_params_exit_code.HelpSurfaceTest.test_the_global_help_lists_every_visible_operator_and_no_internal_one (tests/test_27_invalid_params_exit_code.py:330) — 锚：`assertNotIn('params:', proc.stdout)` — 删（措辞）— notIn params:：帮助栏目标题（与 11/12/235 同一形状）
- test_27_invalid_params_exit_code.UncaughtRefusalExitCodeTest.test_a_caught_refusal_leaves_the_exit_code_to_the_script (tests/test_27_invalid_params_exit_code.py:511) — 锚：`assertIn('[probe] caught exit_code=2', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— [probe] caught exit_code=2：脚本 catch 之后退出码留给它（退出码是产品面）
- test_27_invalid_params_exit_code.UncaughtRefusalExitCodeTest.test_an_unrelated_uncaught_exception_still_exits_one (tests/test_27_invalid_params_exit_code.py:495) — 锚：`assertIn('ValueError', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— ValueError 是脚本能 catch 的异常类名（接口，不是句子）
- test_27_invalid_params_exit_code.UncaughtRefusalExitCodeTest.test_catching_the_refusal_then_crashing_still_exits_one (tests/test_27_invalid_params_exit_code.py:500) — 锚：`assertIn('ValueError', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— 同上

### test_28_gui_screenshot — 判删 0 / 判留 5 / 换形 0（共 5 条，模块共 26 条用例）

- test_28_gui_screenshot.ScreenshotFailurePathsTest.test_a_size_without_a_path_is_named (tests/test_28_gui_screenshot.py:776) — 锚：`assertIn('--output', blob)` — 留（答案里的格子名·算子名·退出码）— 没有输出时点名 --output
- test_28_gui_screenshot.ScreenshotFailurePathsTest.test_an_unwritable_output_path_is_red_and_named (tests/test_28_gui_screenshot.py:743) — 锚：`assertIn('must-not-exist.png', blob)` — 留（产品行为）— 写不出的输出路径要原样点名
- test_28_gui_screenshot.ScreenshotFailurePathsTest.test_illegal_sizes_are_red_and_named (tests/test_28_gui_screenshot.py:763) — 锚：`assertIn('--size', blob)` — 留（答案里的格子名·算子名·退出码）— 非法尺寸点名 --size
- test_28_gui_screenshot.ScreenshotFailurePathsTest.test_mixing_screenshot_with_another_mode_is_named (tests/test_28_gui_screenshot.py:785) — 锚：`assertIn('--smoke-test', blob)` — 留（答案里的格子名·算子名·退出码）— 截图与另一模式混用要点名 --smoke-test
- test_28_gui_screenshot.ScreenshotInterfaceTest.test_png_is_written_with_the_requested_size_in_its_ihdr (tests/test_28_gui_screenshot.py:598) — 锚：`assertNotIn('[FAIL]', blob)` — 留（产品自报读数）— 不许有 [FAIL]：png 落在盘上且 IHDR 尺寸对

### test_29_silent_flags — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 5 条用例）

- test_29_silent_flags.IllegalSubstepsIsRefusedAtEveryEntryTest.test_a_value_that_is_not_a_count_is_refused_everywhere (tests/test_29_silent_flags.py:186) — 锚：`assertIn('--substeps', text)` — 留（答案里的格子名·算子名·退出码）— --substeps 在每个入口都点名
- test_29_silent_flags.IllegalSubstepsIsRefusedAtEveryEntryTest.test_an_illegal_substeps_is_refused_at_every_entry (tests/test_29_silent_flags.py:166) — 锚：`assertIn('--substeps', text)`; `assertIn("'stable'", text)` — 留（答案里的格子名·算子名·退出码）— --substeps 与那个 profile 名（'stable'）

### test_29_tda_miku_full_character — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 12 条用例）

- test_29_tda_miku_full_character.TheFullCharacterModelLoadsTest.test_her_rigid_bodies_are_not_silently_pretended_away (tests/test_29_tda_miku_full_character.py:216) — 锚：`assertIn('physics_not_advanced', done.stdout)` — 留（产品自报读数）— physics_not_advanced：警告码是答案里的一格

### test_30_internal_ik — 判删 0 / 判留 7 / 换形 0（共 7 条，模块共 19 条用例）

- test_30_internal_ik.LimitBoxTest.test_fk_pose_outside_the_box_is_recorded_and_the_injected_pose_is_not_rewritten (tests/test_30_internal_ik.py:335) — 锚：`assertIn('internal_ik.initial_outside_limit', proc.stdout)` — 留（产品自报读数）— internal_ik.initial_outside_limit：警告码
- test_30_internal_ik.ResidualTest.test_collinear_goal_gives_zero_displacement_and_residual_0_07 (tests/test_30_internal_ik.py:179) — 锚：`assertIn('internal_ik.singular_collinear', proc.stdout)`; `assertNotIn('internal_ik.unreachable', proc.stdout)` — 留（产品自报读数）— singular_collinear 的警告码，且不许混进 unreachable
- test_30_internal_ik.ResidualTest.test_goal_bone_uses_that_bones_world_position_as_the_goal (tests/test_30_internal_ik.py:239) — 锚：`assertIn('source=goal_bone', proc.stdout)` — 留（产品自报读数）— source=goal_bone：自报里的来源格
- test_30_internal_ik.ResidualTest.test_illegal_constraint_is_rc_nonzero_and_not_reported_as_unreachable (tests/test_30_internal_ik.py:264) — 锚：`assertIn('internal_ik.invalid_constraint', proc.stdout)`; `assertNotIn('internal_ik.residual', proc.stdout)` 等 — 留（产品自报读数）— invalid_constraint 的警告码，且不许把非法约束报成不可达
- test_30_internal_ik.ResidualTest.test_unreachable_goal_gives_zero_displacement_and_residual_0_23 (tests/test_30_internal_ik.py:159) — 锚：`assertIn('internal_ik.unreachable', proc.stdout)`; `assertNotIn('singular_collinear', proc.stdout)` — 留（产品自报读数）— unreachable 的警告码，且不许混进 singular_collinear
- test_30_internal_ik.SeparationFromPmxIkTest.test_a_spelling_other_than_on_off_is_taken_and_the_canonical_text_is_what_is_reported (tests/test_30_internal_ik.py:471) — 锚：`assertIn('pmx_ik=off', proc.stdout)` — 留（产品自报读数）— pmx_ik=off：规范化之后的报告格子
- test_30_internal_ik.SeparationFromPmxIkTest.test_a_value_that_is_not_a_spelling_of_that_type_is_refused_by_the_declaration (tests/test_30_internal_ik.py:479) — 锚：`assertIn('--pmx_ik', proc.stdout + proc.stderr)` — 留（答案里的格子名·算子名·退出码）— --pmx_ik 取值非法时点名

### test_31_fold_boundary — 判删 5 / 判留 0 / 换形 0（共 5 条，模块共 6 条用例）

- test_31_fold_boundary.FixtureBoundaryTest.test_a_live_model_ik_whose_joint_is_outside_the_chain_is_refused_by_name (tests/test_31_fold_boundary.py:138) — 锚：`assertIn('collapse.fold_boundary:', text)`; `assertIn('WHY:', text)` — 删（内部形状/诊断串）— collapse.fold_boundary: 与 WHY: 都是审计诊断串
- test_31_fold_boundary.FixtureBoundaryTest.test_an_ik_that_the_source_never_switches_on_does_not_trigger_the_condition (tests/test_31_fold_boundary.py:166) — 锚：`assertIn('collapse.fold_boundary.skip:', text)` — 删（内部形状/诊断串）— collapse.fold_boundary.skip: 是审计诊断串
- test_31_fold_boundary.FixtureBoundaryTest.test_the_condition_does_not_fire_when_nothing_is_taken_over (tests/test_31_fold_boundary.py:180) — 锚：`assertNotIn('collapse.fold_boundary', text)`; `assertIn('collapse.takeover: frames=0', text)` — 删（内部形状/诊断串）— notIn collapse.fold_boundary：同一族的审计串
- test_31_fold_boundary.FixtureBoundaryTest.test_the_condition_passes_when_every_driven_joint_is_a_chain_link (tests/test_31_fold_boundary.py:190) — 锚：`assertNotIn('collapse.fold_boundary', text)` — 删（内部形状/诊断串）— 同上
- test_31_fold_boundary.FixtureBoundaryTest.test_the_refusal_is_not_the_self_check_numbers (tests/test_31_fold_boundary.py:154) — 锚：`assertNotIn('collapse.selfcheck_failed', text)`; `assertNotIn('collapse.selfcheck:', text)` 等 — 删（内部形状/诊断串）— notIn collapse.selfcheck_failed / selfcheck: + 正向的 fold_boundary：三条都是诊断串

### test_32_motion_edit — 判删 0 / 判留 3 / 换形 1（共 4 条，模块共 24 条用例）

- test_32_motion_edit.EvaluationVisibilityTest.test_the_edited_bone_pose_changes_and_its_ancestor_does_not (tests/test_32_motion_edit.py:469) — 锚：`assertIn('pose_changed=true', output_text(proc))` — 留（产品自报读数）— pose_changed=true：编辑可见性那一格
- test_32_motion_edit.IdempotenceTest.test_second_identical_edit_is_a_noop_with_the_same_bytes (tests/test_32_motion_edit.py:354) — 锚：`assertIn('motion_set_key.unchanged', output_text(second))` — 留（产品自报读数）— motion_set_key.unchanged：编辑结论码（答案里的一格）
- test_32_motion_edit.RefusalTest.test_a_source_the_internal_representation_cannot_carry_is_refused (tests/test_32_motion_edit.py:452) — 锚：`assertIn('motion_edit.source_not_reproducible', text)` — 换形（次序 H1：产品已有的读数）— 拒因前缀串 motion_edit.source_not_reproducible，读答案的 code 格
- test_32_motion_edit.RefusalTest.test_missing_required_param_is_rc_2 (tests/test_32_motion_edit.py:418) — 锚：`assertIn('--bone', output_text(proc))` — 留（答案里的格子名·算子名·退出码）— 缺参时点名 --bone

### test_33_write_back — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 22 条用例）

- test_33_write_back.ByteExactReconciliationTest.test_inserting_a_new_key_matches_the_cli_product_byte_for_byte (tests/test_33_write_back.py:232) — 锚：`assertIn('kind=added', edit['log'])` — 留（产品自报读数）— kind=added：编辑日志那一格
- test_33_write_back.ByteExactReconciliationTest.test_the_bypass_injection_is_still_caught (tests/test_33_write_back.py:310) — 锚：`assertIn('MMDM_EDIT_BYPASS', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— MMDM_EDIT_BYPASS 是注入缝的环境变量名
- test_33_write_back.SeamContractTest.test_a_drag_still_lands_through_the_same_seam (tests/test_33_write_back.py:481) — 锚：`assertIn('motion_set_key', edit['log'])` — 留（答案里的格子名·算子名·退出码）— motion_set_key 出现在编辑日志里（算子名是日志的格子）
- test_33_write_back.SeamContractTest.test_the_probe_refuses_data_path_ops (tests/test_33_write_back.py:461) — 锚：`assertIn('scrub', text)`; `assertIn('gizmo_dump', text)` — 留（答案里的格子名·算子名·退出码）— scrub 是方言词、gizmo_dump 是算子名：探针不许收数据通路算子

### test_34_session_camera — 判删 0 / 判留 2 / 换形 1（共 3 条，模块共 22 条用例）

- test_34_session_camera.CameraAspectTest.test_a_bad_aspect_is_refused_by_name (tests/test_34_session_camera.py:310) — 锚：`assertIn('--camera-aspect', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— --camera-aspect 取值非法时点名
- test_34_session_camera.NoSecondCameraCopyTest.test_the_camera_does_not_come_from_the_cache (tests/test_34_session_camera.py:509) — 锚：`assertIn('$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one', text_of(proc))` — 留（答案里的格子名·算子名·退出码）— $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one：注入缝的名字与取值（产品面）
- test_34_session_camera.ShellContractTest.test_smoke_test_still_reports_the_13_key_widgets (tests/test_34_session_camera.py:531) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等

### test_36_session_honesty — 判删 0 / 判留 3 / 换形 1（共 4 条，模块共 8 条用例）

- test_36_session_honesty.CarrierSelfCheckTest.test_not_reproducible_source_is_named_with_offset_and_both_lengths (tests/test_36_session_honesty.py:175) — 锚：`assertIn('motion_edit.source_not_reproducible', text)` — 换形（次序 H1：产品已有的读数）— 拒因前缀串 motion_edit.source_not_reproducible，读答案的 code 格
- test_36_session_honesty.CarrierSelfCheckTest.test_reproducible_source_says_identical (tests/test_36_session_honesty.py:158) — 锚：`assertIn('motion_edit.carrier', text_of(proc))`; `assertNotIn('source_not_reproducible', text_of(proc))` — 留（产品自报读数）— motion_edit.carrier 那一格（可复现时不许出现 source_not_reproducible）
- test_36_session_honesty.CarrierSelfCheckTest.test_write_back_names_it_loudly_and_still_saves (tests/test_36_session_honesty.py:202) — 锚：`assertIn('motion_edit.source_not_reproducible', text_of(proc))` — 留（产品自报读数）— 写回那条路要响亮地说出同一格，并且照样落盘
- test_36_session_honesty.LiveEndBoundaryTest.test_play_refused_only_outside_the_live_end (tests/test_36_session_honesty.py:243) — 锚：`assertIn('end=615', text)` — 留（产品自报读数）— end=615：live 末尾那一格读数

### test_37_refuse_ik_solved_keys — 判删 0 / 判留 3 / 换形 1（共 4 条，模块共 15 条用例）

- test_37_refuse_ik_solved_keys.IndependentParserTest.test_the_fixture_ik_track_is_independently_0_off_15_on_30_off (tests/test_37_refuse_ik_solved_keys.py:269) — 锚：`assertIn("ik_track '左足ＩＫ' keyframes=3", output_text(proc))`; `assertIn('links=2', output_text(proc))` — 换形（次序 H1：产品已有的读数）— keyframes=3 与 links=2 是字面计数；该读解析出的键数、链数与该夹具声明的应有数两两判相等
- test_37_refuse_ik_solved_keys.MainSamplerTest.test_the_same_append_child_accepts_a_translation_only_key (tests/test_37_refuse_ik_solved_keys.py:404) — 锚：`assertIn('ik_link_translation_only', text)` — 留（产品自报读数）— ik_link_translation_only：编辑结论码（答案里的一格）
- test_37_refuse_ik_solved_keys.RefusalTest.test_a_bone_that_is_not_a_link_is_allowed (tests/test_37_refuse_ik_solved_keys.py:369) — 锚：`assertNotIn('ik_link_translation_only', output_text(proc))` — 留（产品自报读数）— 不是 link 的骨不许出现那个结论码（反证）
- test_37_refuse_ik_solved_keys.RefusalTest.test_a_translation_only_on_a_link_at_an_on_frame_is_allowed_and_says_why (tests/test_37_refuse_ik_solved_keys.py:323) — 锚：`assertIn('ik_link_translation_only', text)`; `assertIn("'左足ＩＫ'", text)` — 留（产品自报读数）— 结论码 + 被点名的骨名（'左足ＩＫ'）

### test_40_ik_derive_fold — 判删 2 / 判留 1 / 换形 0（共 3 条，模块共 8 条用例）

- test_40_ik_derive_fold.DerivedFoldMatchesEvaluatorTest.test_the_graph_alone_does_not_change_the_deliverable (tests/test_40_ik_derive_fold.py:165) — 锚：`assertIn('collapse.takeover: frames=0', self.control_log.stdout)` — 删（内部形状/诊断串）— collapse.takeover: 是审计诊断串
- test_40_ik_derive_fold.MikuIntersectingConstraintsTest.test_a_graph_missing_an_intersecting_ik_is_refused_by_name (tests/test_40_ik_derive_fold.py:295) — 锚：`assertIn('collapse.fold_boundary', text)`; `assertIn('左つま先ＩＫ', text)` 等 — 留（产品行为）— 拒绝要点名那条交叉 IK 的骨名（左つま先ＩＫ / 左足首 是输入里的名字）
- test_40_ik_derive_fold.MikuIntersectingConstraintsTest.test_the_derived_graph_carries_every_intersecting_constraint (tests/test_40_ik_derive_fold.py:304) — 锚：`assertNotIn('collapse.fold_boundary', text)` — 删（内部形状/诊断串）— notIn collapse.fold_boundary：审计串

### test_40_ik_grab_gui — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 12 条用例）

- test_40_ik_grab_gui.IkGrabChannelGuiTest.test_J1_failure_path_flip_axis_makes_the_gesture_fail (tests/test_40_ik_grab_gui.py:217) — 锚：`assertIn('MMDM_GIZMO_FLIP_AXIS', text)` — 留（答案里的格子名·算子名·退出码）— MMDM_GIZMO_FLIP_AXIS 是注入缝的环境变量名
- test_40_ik_grab_gui.IkGrabChannelGuiTest.test_J5_mark_direction_bypassing_the_operator_is_caught (tests/test_40_ik_grab_gui.py:310) — 锚：`assertIn('MMDM_TAKEOVER_BYPASS', text)` — 留（答案里的格子名·算子名·退出码）— MMDM_TAKEOVER_BYPASS 是注入缝的环境变量名
- test_40_ik_grab_gui.IkGrabChannelGuiTest.test_J5_restore_direction_bypassing_the_operator_is_caught (tests/test_40_ik_grab_gui.py:327) — 锚：`assertIn('MMDM_TAKEOVER_BYPASS', text)` — 留（答案里的格子名·算子名·退出码）— 同上：回程方向那一臂
- test_40_ik_grab_gui.IkGrabChannelGuiTest.test_J7_J8_one_gesture_is_one_transaction_and_undo_reverts_both_halves (tests/test_40_ik_grab_gui.py:364) — 锚：`assertIn('motion_restore_record', text)`; `assertIn('restored through the operator=true', text)` — 留（答案里的格子名·算子名·退出码）— motion_restore_record 是日志里的算子名

### test_40_ik_graph_from_model — 判删 1 / 判留 0 / 换形 1（共 2 条，模块共 7 条用例）

- test_40_ik_graph_from_model.DeriveOperatorTest.test_a_graph_from_another_model_is_refused_by_name (tests/test_40_ik_graph_from_model.py:220) — 锚：`assertIn('6', text)` — 删（计数与顺序）— 只断言文本里有 6 这一个数字
- test_40_ik_graph_from_model.DeriveOperatorTest.test_full_character_model_derives_all_ten_chains (tests/test_40_ik_graph_from_model.py:176) — 锚：`assertIn('constraints=10 links=47', proc.stdout)` — 换形（次序 H1：产品已有的读数）— constraints=10 links=47 是字面计数；该读推导出的条数与该模型的声明数两格判相等

### test_41_fold_agrees_with_the_session — 判删 2 / 判留 0 / 换形 1（共 3 条，模块共 9 条用例）

- test_41_fold_agrees_with_the_session.AppendLinkWriteBackTest.test_a_link_that_appends_its_parent_carries_its_append_in_the_written_key (tests/test_41_fold_agrees_with_the_session.py:644) — 锚：`assertIn('moved=false', text)`; `assertNotIn('collapse.selfcheck.bone:', text)` — 删（内部形状/诊断串）— notIn collapse.selfcheck.bone:：审计串
- test_41_fold_agrees_with_the_session.FoldDoesNotSolveTest.test_a_snapshot_takeover_never_reaches_a_solver (tests/test_41_fold_agrees_with_the_session.py:532) — 锚：`assertIn('solves=0', takeover_lines[0])` — 换形（次序 H1：产品已有的读数）— solves=0 是字面计数；该读转移帧数格与求解次数格（没有转移就没有求解）判相等
- test_41_fold_agrees_with_the_session.FoldHandsOutAProductTest.test_both_the_control_and_the_edit_hand_out_a_product (tests/test_41_fold_agrees_with_the_session.py:466) — 锚：`assertNotIn('collapse.selfcheck_failed', proc.stdout)` — 删（内部形状/诊断串）— notIn collapse.selfcheck_failed：诊断串

### test_50_lamb_witness — 判删 0 / 判留 1 / 换形 1（共 2 条，模块共 13 条用例）

- test_50_lamb_witness.TheLambMotionIsReadTest.test_the_file_level_round_trip_refuses_and_names_the_missing_four_bytes (tests/test_50_lamb_witness.py:413) — 锚：`assertIn('source_not_reproducible', text)` — 换形（次序 H1：产品已有的读数）— 拒因前缀串 source_not_reproducible，读答案的 code 格
- test_50_lamb_witness.TheMissingWitnessSimulationIsRedTest.test_a_copied_tree_outside_the_repo_with_a_bogus_override_is_red (tests/test_50_lamb_witness.py:310) — 锚：`assertNotIn('SkipTest', output)`; `assertIn('RequiredAssetMissing', output)` — 留（产品行为）— 拷出去的树缺真资产必须红（RequiredAssetMissing），不许 SkipTest

### test_59_window_wiring — 判删 1 / 判留 11 / 换形 1（共 13 条，模块共 45 条用例）

- test_59_window_wiring.ActionListContractTest.test_probe_is_green_on_a_single_trigger (tests/test_59_window_wiring.py:310) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— notIn [FAIL]：单次触发那一跑是绿的
- test_59_window_wiring.ActionListContractTest.test_the_menu_titles_and_the_key_widget_contract_are_untouched (tests/test_59_window_wiring.py:347) — 锚：`assertIn('key widgets=15/15', self.proc.stdout)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_59_window_wiring.ActionListContractTest.test_the_properties_panel_no_longer_says_it_is_a_placeholder (tests/test_59_window_wiring.py:339) — 锚：`assertNotIn('属性占位', panel['text'])`; `assertNotIn('（票', panel['text'])` — 删（旧物已删）— 面板"不再说自己是占位"、"不许出现（票"：旧物已删的一次性形状
- test_59_window_wiring.FailurePathsTest.test_a_frame_without_a_model_is_refused_by_name (tests/test_59_window_wiring.py:732) — 锚：`assertIn('frame=10', blob)` — 留（产品行为）— 没有模型时按名字拒，并把帧号（frame=10）带出来
- test_59_window_wiring.FailurePathsTest.test_an_unknown_action_name_is_refused_by_name (tests/test_59_window_wiring.py:785) — 锚：`assertIn('mmdm_action_no_such_action', blob)`; `assertIn('mmdm_action_new_project', blob)` — 留（答案里的格子名·算子名·退出码）— 不认识的动作名被点名，合法的那个（mmdm_action_new_project）仍在
- test_59_window_wiring.FailurePathsTest.test_another_family_s_parameter_is_refused_by_name_and_nothing_happens (tests/test_59_window_wiring.py:795) — 锚：`assertIn('python', blob)`; `assertIn('--smoke-test', blob)` 等 — 留（答案里的格子名·算子名·退出码）— 别的族的参数被点名拒（--smoke-test / python），且什么也没跑
- test_59_window_wiring.FailurePathsTest.test_the_python_entry_names_the_one_input_it_needs (tests/test_59_window_wiring.py:804) — 锚：`assertIn('python', blob)`; `assertIn('--script', blob)` 等 — 留（答案里的格子名·算子名·退出码）— python 入口只剩 --script 那条输入
- test_59_window_wiring.FailurePathsTest.test_the_retired_dialect_is_refused_by_name (tests/test_59_window_wiring.py:773) — 锚：`assertIn('--op', blob)`; `assertIn('--script', blob)` 等 — 留（答案里的格子名·算子名·退出码）— 退场的方言被点名拒，且不许打出 [STEP]
- test_59_window_wiring.FileDialogInjectionTest.test_an_injected_answer_drives_the_file_action_and_prints_one_info_line (tests/test_59_window_wiring.py:824) — 锚：`assertIn('[INFO] file dialog injection:', blob)` — 留（产品自报读数）— [INFO] file dialog injection: 是注入走的自报行
- test_59_window_wiring.FileDialogInjectionTest.test_without_an_injection_the_dialog_is_a_named_refusal (tests/test_59_window_wiring.py:849) — 锚：`assertIn('$MMDM_FILE_DIALOG_ANSWERS', blob)` — 留（答案里的格子名·算子名·退出码）— $MMDM_FILE_DIALOG_ANSWERS 是注入缝的名字
- test_59_window_wiring.SessionStateAndUploadBytesTest.test_the_probe_is_green (tests/test_59_window_wiring.py:624) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— notIn [FAIL]：探针那一跑是绿的
- test_59_window_wiring.TheScriptIsOneRepeatableParameterTest.test_a_parameter_that_is_not_declared_repeatable_is_refused_when_given_twice (tests/test_59_window_wiring.py:906) — 锚：`assertIn('--profile', blob)` — 留（答案里的格子名·算子名·退出码）— --profile 不许给两次（不可重复的参数）
- test_59_window_wiring.TheScriptIsOneRepeatableParameterTest.test_the_ops_run_in_the_order_they_were_given (tests/test_59_window_wiring.py:868) — 锚：`assertNotIn('[FAIL]', blob)` — 留（产品自报读数）— notIn [FAIL]：这些算子按给定的顺序跑完

### test_60_file_actions — 判删 0 / 判留 2 / 换形 1（共 3 条，模块共 29 条用例）

- test_60_file_actions.ContractTest.test_the_smoke_test_contract_is_untouched (tests/test_60_file_actions.py:656) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_60_file_actions.DialogPathTest.test_a_headless_menu_click_without_an_injection_refuses_all_three_by_name (tests/test_60_file_actions.py:467) — 锚：`assertIn('offscreen', ('offscreen', 'dialog'))`; `assertIn('dialog', ('offscreen', 'dialog'))` — 留（产品行为）— 无窗口时三件事都被点名拒（offscreen / dialog 是拒因里的名字）
- test_60_file_actions.ImportTest.test_each_entry_asks_for_one_file_and_the_entry_decides_what_runs (tests/test_60_file_actions.py:269) — 锚：`assertIn('*.pmx', dialogs[0]['filter'])`; `assertNotIn('*.vmd', dialogs[0]['filter'])` — 留（答案里的格子名·算子名·退出码）— *.pmx 是入口的文件过滤串，且不许把 *.vmd 混进来

### test_61_outliner_and_properties — 判删 0 / 判留 2 / 换形 1（共 3 条，模块共 41 条用例）

- test_61_outliner_and_properties.ContractTest.test_the_key_widget_contract_is_untouched (tests/test_61_outliner_and_properties.py:922) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_61_outliner_and_properties.ContractTest.test_the_panel_widgets_live_inside_the_existing_ones (tests/test_61_outliner_and_properties.py:930) — 锚：`assertIn('mmdm_outliner_tree', blob)`; `assertIn('mmdm_properties_body', blob)` — 留（答案里的格子名·算子名·退出码）— mmdm_outliner_tree / mmdm_properties_body 是控件 id
- test_61_outliner_and_properties.OneSceneTest.test_the_probe_is_green (tests/test_61_outliner_and_properties.py:495) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— notIn [FAIL]：一个场景的探针绿

### test_62_viewport_timeline_binding — 判删 0 / 判留 0 / 换形 2（共 2 条，模块共 25 条用例）

- test_62_viewport_timeline_binding.ContractTest.test_the_key_widget_contract_is_untouched (tests/test_62_viewport_timeline_binding.py:828) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_62_viewport_timeline_binding.RealWindowUploadTest.test_the_uploads_follow_the_scrub_and_clear_on_new_project (tests/test_62_viewport_timeline_binding.py:777) — 锚：`assertIn('[OK] gui viewport: requested=d3d11 backend=D3D11', blob)` — 换形（次序 H1：产品已有的读数）— 钉住整行 [OK] gui viewport: requested=d3d11 backend=D3D11；该读那一行的 requested / backend 格

### test_63_export_baked_vmd — 判删 0 / 判留 4 / 换形 1（共 5 条，模块共 34 条用例）

- test_63_export_baked_vmd.ContractTest.test_a_parameter_the_entry_does_not_declare_is_refused_by_name_and_nothing_runs (tests/test_63_export_baked_vmd.py:651) — 锚：`assertIn('--no-such-parameter', blob)`; `assertNotIn('[STEP]', proc.stdout or '')` — 留（产品行为）— 没声明的参数被原样点名，且什么也没跑（notIn [STEP]）
- test_63_export_baked_vmd.ContractTest.test_the_smoke_test_contract_is_untouched (tests/test_63_export_baked_vmd.py:610) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_63_export_baked_vmd.FailurePathsTest.test_a_target_directory_that_does_not_exist_is_refused_by_the_dialog_wrapper_too (tests/test_63_export_baked_vmd.py:459) — 锚：`assertIn('kind=export-baked-vmd', dialogs[0])`; `assertIn('source=queue-rejected', dialogs[0])` — 留（产品自报读数）— 对话框wrapper 那一格：kind=export-baked-vmd / source=queue-rejected
- test_63_export_baked_vmd.ProductMatchesTheCliByteForByteTest.test_the_menu_item_goes_through_the_same_command_with_an_injected_answer (tests/test_63_export_baked_vmd.py:327) — 锚：`assertIn('kind=export-baked-vmd', dialogs[0])`; `assertIn('*.vmd', dialogs[0])` — 留（答案里的格子名·算子名·退出码）— *.vmd 是导出入口的文件过滤串
- test_63_export_baked_vmd.ProductMatchesTheCliByteForByteTest.test_the_probe_is_green (tests/test_63_export_baked_vmd.py:256) — 锚：`assertNotIn('[FAIL]', self.blob)` — 留（产品自报读数）— notIn [FAIL]：探针绿

### test_64_window_input_parity — 判删 0 / 判留 7 / 换形 3（共 10 条，模块共 23 条用例）

- test_64_window_input_parity.ContractTest.test_the_action_list_is_untouched (tests/test_64_window_input_parity.py:647) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_64_window_input_parity.ContractTest.test_the_key_widget_contract_is_untouched (tests/test_64_window_input_parity.py:639) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_64_window_input_parity.FailurePathTest.test_a_shot_without_a_path_is_refused (tests/test_64_window_input_parity.py:630) — 锚：`assertIn('--shot', blob)` — 留（答案里的格子名·算子名·退出码）— --shot 缺路径要点名
- test_64_window_input_parity.FailurePathTest.test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened (tests/test_64_window_input_parity.py:607) — 锚：`assertIn('[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected', blob)` — 留（产品自报读数）— [WARN] 行里带的是注入缝的名字与取值（$MMDM_WINDOW_ZERO_VIEWPORT=1）
- test_64_window_input_parity.FailurePathTest.test_the_shot_without_a_script_is_refused_by_name (tests/test_64_window_input_parity.py:619) — 锚：`assertIn('python', blob)`; `assertIn('--script', blob)` 等 — 留（答案里的格子名·算子名·退出码）— 窗口那条路只剩 --script，--op 不许再出现
- test_64_window_input_parity.RealWindowPickTest.test_the_probe_is_green_and_it_is_a_real_window (tests/test_64_window_input_parity.py:505) — 锚：`assertIn('[OK] gui viewport: requested=d3d11 backend=D3D11', self.blob)` — 换形（次序 H1：产品已有的读数）— 钉住整行 [OK] gui viewport: …；该读 requested / backend 两格
- test_64_window_input_parity.WindowShotTest.test_the_real_window_shot_is_written_and_the_report_matches_the_file (tests/test_64_window_input_parity.py:538) — 锚：`assertIn('[SHOT] --shot', self.blob)` — 留（产品自报读数）— [SHOT] --shot：截图路径的自报行标记
- test_64_window_input_parity.WindowShotTest.test_the_shot_offscreen_is_refused_by_name (tests/test_64_window_input_parity.py:571) — 锚：`assertIn('offscreen', blob)` — 留（产品行为）— 无窗口截图要按 offscreen 这个名字拒
- test_64_window_input_parity.WindowShotTest.test_the_shot_with_a_zero_viewport_is_refused_by_name (tests/test_64_window_input_parity.py:581) — 锚：`assertIn('--shot', blob)` — 留（答案里的格子名·算子名·退出码）— 零视口下 --shot 被点名
- test_64_window_input_parity.WindowShotTest.test_the_shot_without_a_session_is_refused_by_name (tests/test_64_window_input_parity.py:561) — 锚：`assertIn('--shot', blob)` — 留（答案里的格子名·算子名·退出码）— 没有会话时 --shot 被点名

### test_65_physics_in_the_window — 判删 0 / 判留 2 / 换形 1（共 3 条，模块共 34 条用例）

- test_65_physics_in_the_window.FailurePathsTest.test_a_profile_path_that_does_not_exist_is_refused_at_parse_time (tests/test_65_physics_in_the_window.py:829) — 锚：`assertNotIn('[STEP]', blob)` — 留（产品自报读数）— notIn [STEP]：解析期就拒，窗口一步也没走
- test_65_physics_in_the_window.FailurePathsTest.test_an_unknown_profile_name_is_refused_by_name (tests/test_65_physics_in_the_window.py:819) — 锚：`assertIn('does-not-exist-yet', blob)`; `assertIn('profiles', blob)` 等 — 留（产品行为）— 不认识的 profile 被点名，并把找过的目录（profiles）说出来
- test_65_physics_in_the_window.TheSwitchIsVisibleTest.test_the_view_item_is_named_and_checkable (tests/test_65_physics_in_the_window.py:511) — 锚：`assertIn('key widgets=15/15', text_of(smoke))` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等

### test_66_viewport_navigation — 判删 0 / 判留 4 / 换形 2（共 6 条，模块共 35 条用例）

- test_66_viewport_navigation.ContractTest.test_the_key_widget_contract_is_untouched (tests/test_66_viewport_navigation.py:812) — 锚：`assertIn('key widgets=15/15', blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_66_viewport_navigation.FailurePathTest.test_a_drag_without_a_press_is_refused_by_name (tests/test_66_viewport_navigation.py:799) — 锚：`assertIn('drag:middle', blob)` — 留（产品行为）— 没有按下就拖：那种手势规格（drag:middle）被点名
- test_66_viewport_navigation.FailurePathTest.test_a_zero_viewport_is_refused_by_name (tests/test_66_viewport_navigation.py:772) — 锚：`assertIn('[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected', blob)` — 留（产品自报读数）— [WARN] 行里的注入缝名字与取值
- test_66_viewport_navigation.RealWindowTest.test_the_real_mouse_events_really_reach_the_widget (tests/test_66_viewport_navigation.py:873) — 锚：`assertIn('ledger=real', self.blob)` — 留（产品自报读数）— ledger=real：那一跑真的走了真窗口（读数里的一格）
- test_66_viewport_navigation.RealWindowTest.test_the_real_window_python_entry_is_green_and_it_is_a_real_window (tests/test_66_viewport_navigation.py:866) — 锚：`assertIn('[OK] gui viewport: requested=d3d11 backend=D3D11', self.blob)` — 换形（次序 H1：产品已有的读数）— 钉住整行 [OK] gui viewport: …；读 requested / backend 两格
- test_66_viewport_navigation.RealWindowTest.test_the_shot_is_written_and_the_report_matches_the_file (tests/test_66_viewport_navigation.py:893) — 锚：`assertIn('[SHOT] --shot', self.blob)` — 留（产品自报读数）— [SHOT] --shot：截图那条路的自报

### test_67_help_is_visible — 判删 0 / 判留 14 / 换形 1（共 15 条，模块共 44 条用例）

- test_67_help_is_visible.ContractTest.test_the_key_widget_contract_is_untouched (tests/test_67_help_is_visible.py:510) — 锚：`assertIn('key widgets=15/15', self.blob)` — 换形（次序 H1：产品已有的读数）— 15/15 是字面计数：该读 found / expected 两格判相等
- test_67_help_is_visible.ContractTest.test_the_two_help_actions_are_still_there_with_their_commands (tests/test_67_help_is_visible.py:501) — 锚：`assertEqual('mmdm_menu_help', 'mmdm_menu_help')` — 留（答案里的格子名·算子名·退出码）— mmdm_menu_help 是菜单 id，两条 help 动作挂在它下面
- test_67_help_is_visible.FailurePathsTest.test_a_run_without_help_ops_prints_no_help_evidence (tests/test_67_help_is_visible.py:480) — 锚：`assertNotIn('[HELP]', text_of(proc))`; `assertNotIn('[HELP-PAYLOAD]', text_of(proc))` — 留（产品自报读数）— notIn [HELP] / [HELP-PAYLOAD]：没有 help 动作时不许有这些自报行
- test_67_help_is_visible.FailurePathsTest.test_an_unknown_action_name_is_refused_by_name (tests/test_67_help_is_visible.py:466) — 锚：`assertIn('mmdm_action_no_such_help', blob)`; `assertIn('mmdm_action_help_usage', blob)` — 留（答案里的格子名·算子名·退出码）— 不认识的动作名被点名，合法的那条（mmdm_action_help_usage）仍在
- test_67_help_is_visible.FailurePathsTest.test_the_headless_branch_names_the_platform_as_the_reason (tests/test_67_help_is_visible.py:486) — 锚：`assertEqual('log-only', 'log-only')` — 留（答案里的格子名·算子名·退出码）— log-only 是无窗口那一格的闭集值
- test_67_help_is_visible.HelpRefusesAnUnrecognisedExtraArgumentTest.test_a_flag_shaped_surplus_gets_the_same_verdict (tests/test_67_help_is_visible.py:712) — 锚：`assertIn('--no-such-flag', blob)` — 留（产品行为）— 旗子形状的多余参数被原样点名
- test_67_help_is_visible.HelpRefusesAnUnrecognisedExtraArgumentTest.test_help_with_junk_is_rc2_and_names_the_junk (tests/test_67_help_is_visible.py:704) — 锚：`assertIn('junk', blob)` — 留（产品行为）— 多余参数被点名（junk）
- test_67_help_is_visible.HelpRefusesAnUnrecognisedExtraArgumentTest.test_the_refusal_is_about_the_surplus_not_about_help (tests/test_67_help_is_visible.py:735) — 锚：`assertIn('junk', text_of(refused))` — 留（产品行为）— 拒绝说的是多余参数而不是 help（junk 仍在）
- test_67_help_is_visible.HelpRefusesAnUnrecognisedExtraArgumentTest.test_the_short_spelling_is_judged_the_same_way (tests/test_67_help_is_visible.py:719) — 锚：`assertIn('junk', blob)` — 留（产品行为）— 短拼法走同一条判决（junk）
- test_67_help_is_visible.NoModalWhenHeadlessTest.test_both_help_commands_went_through_the_display_decision (tests/test_67_help_is_visible.py:400) — 锚：`assertEqual('kind', ['usage', 'about'])`; `assertEqual('usage', ['usage', 'about'])` 等 — 留（答案里的格子名·算子名·退出码）— 答案里的 kind 格与它的闭集顺序（usage / about）
- test_67_help_is_visible.NoModalWhenHeadlessTest.test_headless_decides_log_only_and_says_why (tests/test_67_help_is_visible.py:406) — 锚：`assertEqual('log-only', 'log-only')` — 留（答案里的格子名·算子名·退出码）— log-only：同一格的闭集值
- test_67_help_is_visible.NoModalWhenHeadlessTest.test_the_probe_judgement_is_not_vacuous (tests/test_67_help_is_visible.py:431) — 锚：`assertNotIn('[FAIL]', text_of(self.proc))` — 留（产品自报读数）— notIn [FAIL]：探针的判决不是空的
- test_67_help_is_visible.TheAboutTextCarriesEveryRequiredItemTest.test_the_about_command_is_green (tests/test_67_help_is_visible.py:357) — 锚：`assertNotIn('[FAIL]', text_of(self.probe))` — 留（产品自报读数）— notIn [FAIL]：about 那一跑绿
- test_67_help_is_visible.TheUsageTextHasOneSourceTest.test_both_paths_are_green (tests/test_67_help_is_visible.py:294) — 锚：`assertNotIn('[FAIL]', text_of(self.probe))` — 留（产品自报读数）— notIn [FAIL]：两条路都绿
- test_67_help_is_visible.TheUsageTextHasOneSourceTest.test_the_panel_and_the_status_bar_hold_that_very_payload (tests/test_67_help_is_visible.py:335) — 锚：`assertEqual('usage', 'usage')` — 留（答案里的格子名·算子名·退出码）— usage 那一格与面板/状态栏是同一份载荷

### test_68_export_progress — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 33 条用例）

- test_68_export_progress.FailurePathsKeepTheProgressClosedTest.test_a_throwing_progress_callback_does_not_freeze_the_window (tests/test_68_export_progress.py:615) — 锚：`assertNotIn('[FAIL]', blob)` — 留（产品自报读数）— notIn [FAIL]：进度回调抛异常也不许把窗口冻住
- test_68_export_progress.ProgressIsRealTest.test_the_probe_is_green (tests/test_68_export_progress.py:468) — 锚：`assertNotIn('[FAIL]', text_of(self.proc))` — 留（产品自报读数）— notIn [FAIL]：进度那一跑绿

### test_69_strings_point_at_real_things — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 17 条用例）

- test_69_strings_point_at_real_things.TheAboutBoxOnlyNamesWhatThePackageHasTest.test_the_about_command_is_green (tests/test_69_strings_point_at_real_things.py:235) — 锚：`assertNotIn('[FAIL]', text_of(self.proc))` — 留（产品自报读数）— notIn [FAIL]：About 只点名包里有的东西
- test_69_strings_point_at_real_things.TheNonFiniteRefusalNamesItsOwnApplicabilityDomainTest.test_the_refusal_names_the_field_and_writes_nothing (tests/test_69_strings_point_at_real_things.py:199) — 锚：`assertIn('viewport.camera_aspect', lines[0])` — 留（答案里的格子名·算子名·退出码）— viewport.camera_aspect 是被点名的那一格字段

### test_71_environment_boundary — 判删 0 / 判留 0 / 换形 2（共 2 条，模块共 4 条用例）

- test_71_environment_boundary.ModuleBoundaryIsJudgedTest.test_a_module_that_leaves_a_key_behind_is_red_and_named_by_key_and_module (tests/test_71_environment_boundary.py:140) — 锚：`assertIn('[RESULT] passed 1, failed 1', proc.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 现在读 stdout 的 [RESULT] passed 1, failed 1；该读那一跑自己的读数文件里的计数
- test_71_environment_boundary.ModuleBoundaryIsJudgedTest.test_a_module_that_puts_every_key_back_is_green (tests/test_71_environment_boundary.py:176) — 锚：`assertIn('[RESULT] passed 2, failed 0, errored 0', proc.stdout)`; `assertNotIn('[FAIL] ', blob)` — 换形（次序 H2：器械自报（读数文件里的格））— 同上：读读数文件里的 passed/failed，不读这句话

### test_73_vmd_physics_byte — 判删 1 / 判留 0 / 换形 0（共 1 条，模块共 10 条用例）

- test_73_vmd_physics_byte.ProbeRefusesANegativeStartFrameTest.test_a_negative_start_frame_is_refused_with_a_named_message (tests/test_73_vmd_physics_byte.py:264) — 锚：`assertEqual('[FAIL] --start must not be negative', fail_lines)` — 删（措辞）— 整句 [FAIL] --start must not be negative 是措辞；退出码 + 参数名另有判据

### test_75_preroll — 判删 1 / 判留 6 / 换形 0（共 7 条，模块共 20 条用例）

- test_75_preroll.ConsistencyTest.test_a_different_start_frame_is_compared_too (tests/test_75_preroll.py:330) — 锚：`assertIn('physics.start_frame', text)` — 留（答案里的格子名·算子名·退出码）— physics.start_frame 是不一致报告里的字段路径
- test_75_preroll.ConsistencyTest.test_two_products_differing_only_in_the_preroll_length_are_inconsistent (tests/test_75_preroll.py:309) — 锚：`assertIn('physics_inputs.preroll_', text)` — 留（答案里的格子名·算子名·退出码）— physics_inputs.preroll_ 是字段前缀（哪一处输入不同）
- test_75_preroll.DeterminismTest.test_the_rewind_comparison_is_not_vacuous (tests/test_75_preroll.py:432) — 锚：`assertIn('differing=', text)` — 留（产品自报读数）— differing= 那一格：回绕比较不是空的
- test_75_preroll.ManifestAccountingTest.test_an_infeasible_start_pose_is_a_warning_never_a_failure (tests/test_75_preroll.py:286) — 锚：`assertIn('[WARN] bake.start_pose_infeasible', text)`; `assertNotIn('[FAIL]', text)` — 留（产品自报读数）— [WARN] bake.start_pose_infeasible + 不许有 [FAIL]：警告码是格子
- test_75_preroll.PrerollOverrideTest.test_it_needs_physics_on (tests/test_75_preroll.py:471) — 锚：`assertIn('--preroll', text)` — 留（答案里的格子名·算子名·退出码）— --preroll 要物理打开才允许
- test_75_preroll.PrerollOverrideTest.test_values_of_the_wrong_shape_are_refused_by_the_declaration (tests/test_75_preroll.py:454) — 锚：`assertIn('--preroll', text)` — 留（答案里的格子名·算子名·退出码）— --preroll 形状不对由声明拒
- test_75_preroll.PrerollOverrideTest.test_values_whose_shape_is_right_are_still_refused_by_name (tests/test_75_preroll.py:463) — 锚：`assertIn('--preroll expects <blend_steps>,<hold_steps>', text)` — 删（措辞）— 整句 --preroll expects <blend_steps>,<hold_steps>（与 50 同一形状）

### test_77_implicit_ground — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 4 条用例）

- test_77_implicit_ground.TheImplicitGroundIsNamedAndCatchesTest.test_the_world_s_ground_is_named_on_both_sides (tests/test_77_implicit_ground.py:87) — 锚：`assertIn('y=0 plane', blob)` — 留（产品自报读数）— y=0 plane：隐式地面在两边都被点名的那一格

### test_77_non_finite_adjacent_holes — 判删 0 / 判留 0 / 换形 1（共 1 条，模块共 9 条用例）

- test_77_non_finite_adjacent_holes.TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest.test_the_seam_really_put_a_non_finite_body_in_the_world (tests/test_77_non_finite_adjacent_holes.py:90) — 锚：`assertIn('dynamic bodies=2', text)` — 换形（次序 H1：产品已有的读数）— dynamic bodies=2 是字面计数；该读世界里的刚体数与该模型声明的刚体数两格判相等

### test_77_non_finite_readings — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 12 条用例）

- test_77_non_finite_readings.ANonFiniteMeasurementIsVisibleTest.test_a_nan_measurement_is_counted_as_out_of_range (tests/test_77_non_finite_readings.py:68) — 锚：`assertIn('--corrupt_nan 1', text_of(self.nan_proc))` — 留（答案里的格子名·算子名·退出码）— --corrupt_nan 1 是注入缝的名字与取值

### test_77_probe_world_and_identity — 判删 1 / 判留 3 / 换形 0（共 4 条，模块共 4 条用例）

- test_77_probe_world_and_identity.TheThirdWorldIsNamedAndRefusesTest.test_a_profile_that_agrees_is_a_named_warning_not_a_refusal (tests/test_77_probe_world_and_identity.py:64) — 锚：`assertIn("--profile 'stable'", text)` — 删（措辞）— 半句 "--profile 'stable'"：与 186/187/188 同一形状
- test_77_probe_world_and_identity.TheThirdWorldIsNamedAndRefusesTest.test_a_profile_that_would_change_the_world_is_refused_by_name (tests/test_77_probe_world_and_identity.py:70) — 锚：`assertIn('[FAIL]', text)`; `assertNotIn('[OK] bullet 2.76 linked', text)` — 留（产品自报读数）— [FAIL]：会改世界的 profile 必须被拒（notIn 那一半是同一句的另一半）
- test_77_probe_world_and_identity.TheThirdWorldIsNamedAndRefusesTest.test_an_explicit_n_only_removes_the_n_conflict (tests/test_77_probe_world_and_identity.py:84) — 锚：`assertIn('frame_rate=60', text)`; `assertIn('gravity=(0, -50, 0)', text)` 等 — 留（产品自报读数）— frame_rate=60 与 gravity=(0, -50, 0) 两格，且不许再出现 default N=4 那一格
- test_77_probe_world_and_identity.TheThirdWorldIsNamedAndRefusesTest.test_the_operator_names_its_own_world (tests/test_77_probe_world_and_identity.py:52) — 锚：`assertIn('N=2', text)`; `assertIn('steps=180', text)` 等 — 留（产品自报读数）— notIn [WARN]：算子报清了自己的世界，没有旁注

### test_78_physics_fences — 判删 0 / 判留 5 / 换形 1（共 6 条，模块共 38 条用例）

- test_78_physics_fences.GuardTest.test_a_misspelled_injection_mode_is_refused_by_name (tests/test_78_physics_fences.py:599) — 锚：`assertIn("--inject_substep 'bogus' is not one of: none | no-begin-frame | bad-range | bad-step-seconds", text)` — 换形（次序 H1：产品已有的读数）— 整句 "--inject_substep 'bogus' is not one of: none / no-begin-frame / …"；该读声明表里 values 那一列
- test_78_physics_fences.GuardTest.test_a_profile_frame_rate_is_the_single_source_of_the_step_seconds (tests/test_78_physics_fences.py:518) — 锚：`assertEqual('1/(60*2)', report['run']['dt_text'])` — 留（产品自报读数）— dt_text 那一格的取值（1/(60*2)）是产品算出来的读数
- test_78_physics_fences.GuardTest.test_the_three_unreachable_guards_are_silent_on_every_production_path (tests/test_78_physics_fences.py:572) — 锚：`assertEqual('warnings', [line for line in report['warnings'] if 'substep' in line or)`; `assertEqual('substep', [line for line in report['warnings'] if 'substep' in line or)` 等 — 留（产品自报读数）— warnings 那几格里不许出现 substep / step_seconds / begin_frame
- test_78_physics_fences.JointFallbackTest.test_a_joint_whose_rigid_body_was_skipped_is_skipped_too (tests/test_78_physics_fences.py:330) — 锚：`assertEqual('棒', body_names(report))` — 留（产品自报读数）— 答案里点名的 body（棒）：被跳过的刚体一无所有
- test_78_physics_fences.JsonValueTest.test_a_duplicate_key_keeps_the_first_occurrence (tests/test_78_physics_fences.py:792) — 锚：`assertEqual('1/(60*2)', report['run']['dt_text'])`; `assertEqual('1/(30*2)', report2['run']['dt_text'])` — 留（产品自报读数）— dt_text 两格（1/(60*2) 与 1/(30*2) 由帧率与 substeps 决定）
- test_78_physics_fences.RigidBodyFenceTest.test_the_reverse_proof_of_a_skipped_body_puts_the_value_back (tests/test_78_physics_fences.py:456) — 锚：`assertEqual('warnings', [line for line in report['warnings'] if 'capsule radius' in )` — 留（产品自报读数）— warnings 格把值放回去了（反证那一臂）

### test_80_asset_policy — 判删 0 / 判留 1 / 换形 1（共 2 条，模块共 6 条用例）

- test_80_asset_policy.AssetPolicyTest.test_a_missing_miku_makes_every_arm_red_with_the_retrieval_path (tests/test_80_asset_policy.py:135) — 锚：`assertNotIn('skipped', text.lower())` — 换形（次序 H1：产品已有的读数）— 现在读 text.lower() 里没有 skipped 这个词；该读那一跑的读数里 skipped 那一格
- test_80_asset_policy.AssetPolicyTest.test_the_control_arm_really_runs_green_without_any_override (tests/test_80_asset_policy.py:129) — 锚：`assertNotIn('RequiredAssetMissing', text)` — 留（产品行为）— 没有覆盖时不出现 RequiredAssetMissing（异常类名是接口）

### test_82_i18n_catalog — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 14 条用例）

- test_82_i18n_catalog.LanguageSelectionTest.test_a_key_missing_from_the_catalog_renders_the_key_itself (tests/test_82_i18n_catalog.py:568) — 锚：`assertEqual('en', docks[:2])`; `assertEqual('dock.', docks[:2])` 等 — 留（i18n 完整性）— 缺键时渲染键本身：语言标签与键名前缀（i18n 完整性）
- test_82_i18n_catalog.LanguageSelectionTest.test_a_missing_catalog_is_visible_and_still_renders (tests/test_82_i18n_catalog.py:528) — 锚：`assertEqual('missing', head['catalog'])` — 留（i18n 完整性）— catalog 那一格是 missing：缺目录时可见而不是崩

### test_83_operator_declarations — 判删 1 / 判留 1 / 换形 1（共 3 条，模块共 11 条用例）

- test_83_operator_declarations.TheScriptFrontEndAsksTheOperator.test_a_refused_invoke_exits_two_and_produces_no_artefact_at_all (tests/test_83_operator_declarations.py:103) — 锚：`assertIn('refusing', text_of(proc))` — 换形（次序 H1：产品已有的读数）— 现在读文本里有 refusing 这个词；该读退出码 2 + 一个产物也没有
- test_83_operator_declarations.TheScriptFrontEndAsksTheOperator.test_an_operator_without_an_interactive_entry_is_not_a_refusal (tests/test_83_operator_declarations.py:174) — 锚：`assertNotIn('ContextRefusedError', text_of(proc))` — 留（产品行为）— 没有交互入口的算子不许被当成 ContextRefusedError
- test_83_operator_declarations.TheScriptFrontEndAsksTheOperator.test_the_missing_window_is_still_answered_when_no_way_rule_speaks_first (tests/test_83_operator_declarations.py:158) — 锚：`assertIn('window', proc.stdout)` — 删（措辞）— 只判文本里有 window 这个词

### test_84_api_json_documents — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 51 条用例）

- test_84_api_json_documents.TheControlPortDocumentTest.test_the_line_endings_are_lf_only (tests/test_84_api_json_documents.py:269) — 锚：`assertNotIn('\r', self.text)` — 留（盘上字节）— 盘上字节：文档只许 LF（不许出现 \r）
- test_84_api_json_documents.TheRenderedDocumentTest.test_the_line_endings_are_lf_only (tests/test_84_api_json_documents.py:151) — 锚：`assertNotIn('\r', self.text)` — 留（盘上字节）— 同上：控制端口那一份文档
- test_84_api_json_documents.TheRenderedDocumentTest.test_the_parameter_table_carries_the_values_column_beside_the_type_one (tests/test_84_api_json_documents.py:154) — 锚：`assertEqual('parameter', ['parameter', 'required', 'type', 'values', 'help', 'ways'])`; `assertEqual('required', ['parameter', 'required', 'type', 'values', 'help', 'ways'])` 等 — 留（答案里的格子名·算子名·退出码）— 参数表的列名（parameter/required/type/values/help/ways）是文档的格子名

### test_84_api_json_exit — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 40 条用例）

- test_84_api_json_exit.TheSessionFamilyIsNotExportedTest.test_the_export_has_no_session_block (tests/test_84_api_json_exit.py:533) — 锚：`assertIn('operators', self.payload)`; `assertIn('python_module', self.payload)` — 留（答案里的格子名·算子名·退出码）— 出口里只有 operators 与 python_module 这两格
- test_84_api_json_exit.TheVisibilityFilterCounterProofTest.test_marking_one_entry_internal_takes_it_out_of_the_listing_and_turns_it_red (tests/test_84_api_json_exit.py:507) — 锚：`assertIn('bake', global_help_operators(self.help.stdout))` — 留（答案里的格子名·算子名·退出码）— bake 是算子名，可见性过滤之后仍在那张表里
- test_84_api_json_exit.TheWayCellsAndTheNewNumberArriveTogetherTest.test_the_old_number_does_not_show_up_anywhere_in_the_bytes (tests/test_84_api_json_exit.py:224) — 锚：`assertNotIn('mmdm.api/10', self.proc.stdout)` — 留（答案里的格子名·算子名·退出码）— 旧协议号 mmdm.api/10 不许出现在字节里（版本号是一格）

### test_84_skill_pointers — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 20 条用例）

- test_84_skill_pointers.TheSkillDocumentTest.test_the_line_endings_are_lf_only (tests/test_84_skill_pointers.py:148) — 锚：`assertNotIn('\r', self.text)` — 留（盘上字节）— skill 文档只许 LF

### test_84b_packaged_api_doc — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 56 条用例）

- test_84b_packaged_api_doc.TheControlPortDocumentIsInThePackageTest.test_the_document_is_listed_with_its_component_and_its_reason (tests/test_84b_packaged_api_doc.py:528) — 锚：`assertEqual('docs', 'docs')` — 留（随包文档带 sha256）— 那份文档进了便携包清单，带它的分量与理由

### test_87_gui_entries — 判删 2 / 判留 4 / 换形 0（共 6 条，模块共 53 条用例）

- test_87_gui_entries.TheEntryParameterTableIsTwoWayTest.test_the_declared_parameters_really_run_the_entry (tests/test_87_gui_entries.py:645) — 锚：`assertNotIn('[FAIL]', proc.stdout)` — 留（产品自报读数）— notIn [FAIL]：声明了的参数真的能跑
- test_87_gui_entries.TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_entries_that_own_an_op_parameter_keep_it (tests/test_87_gui_entries.py:890) — 锚：`assertIn('--op <value>', stage_text(name))` — 删（措辞）— 帮助里那行拼法 "--op <value>" 是措辞；参数名那一半由声明表判
- test_87_gui_entries.TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_owning_internal_entry_documents_its_one_input (tests/test_87_gui_entries.py:871) — 锚：`assertIn('--script <value>', helped)`; `assertNotIn('--op', helped)` — 删（措辞）— 同上："--script <value>" 那一行拼法
- test_87_gui_entries.TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_retired_input_is_refused_by_name_and_points_at_the_one_input (tests/test_87_gui_entries.py:880) — 锚：`assertIn('--op', blob)`; `assertIn('--script', blob)` 等 — 留（答案里的格子名·算子名·退出码）— 退场的 --op 按名字拒，并把唯一那条输入（--script）指出来
- test_87_gui_entries.TheOldFormsKeepWorkingTest.test_a_name_that_is_no_entry_is_refused_by_name (tests/test_87_gui_entries.py:828) — 锚：`assertIn('no_such_entry', blob)` — 留（产品行为）— 不是入口的名字被原样点名（no_such_entry）
- test_87_gui_entries.TheOldFormsKeepWorkingTest.test_help_still_refuses_a_surplus_argument_with_exit_two (tests/test_87_gui_entries.py:821) — 锚：`assertIn('junk', blob)` — 留（产品行为）— 多余参数以退出码 2 拒并点名（junk）

### test_88_viewport_entries — 判删 0 / 判留 6 / 换形 0（共 6 条，模块共 25 条用例）

- test_88_viewport_entries.TheBackendNameSetIsTheOneTheProductNamesTest.test_every_accepted_name_is_accepted_and_a_misspelling_is_refused (tests/test_88_viewport_entries.py:258) — 锚：`assertIn('d3d99', blob)` — 留（产品行为）— 拼错的后端名（d3d99）被点名
- test_88_viewport_entries.TheBackendProbeRefusesRenderOnlyParametersTest.test_the_probe_alone_still_runs (tests/test_88_viewport_entries.py:289) — 锚：`assertNotIn('[FAIL]', proc.stdout)` — 留（产品自报读数）— notIn [FAIL]：单独跑那个探针是绿的
- test_88_viewport_entries.TheBackendProbeRefusesRenderOnlyParametersTest.test_the_refusal_says_which_entry_refused_and_that_nothing_was_done (tests/test_88_viewport_entries.py:315) — 锚：`assertIn('--shot', blob)` — 留（答案里的格子名·算子名·退出码）— --shot 是它拒的那个参数
- test_88_viewport_entries.TheReadingsRefusalsAreItsOwnTest.test_the_reading_refuses_a_missing_model_by_name (tests/test_88_viewport_entries.py:339) — 锚：`assertIn('--model', blob)` — 留（答案里的格子名·算子名·退出码）— 读数入口缺 --model 按名字拒
- test_88_viewport_entries.TheReadingsRefusalsAreItsOwnTest.test_the_render_entry_refuses_a_missing_model_by_name_too (tests/test_88_viewport_entries.py:349) — 锚：`assertIn('--model', blob)` — 留（答案里的格子名·算子名·退出码）— 渲染入口同样按 --model 拒
- test_88_viewport_entries.TheReadingsRefusalsAreItsOwnTest.test_the_text_is_the_operator_shaped_one (tests/test_88_viewport_entries.py:358) — 锚：`assertIn('--model', blob)` — 留（答案里的格子名·算子名·退出码）— 拒绝的文本是算子形状的那一份（仍点名 --model）

### test_89_session_source_group — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 25 条用例）

- test_89_session_source_group.TheEntriesRefuseWhatTheyDoNotDeclareTest.test_a_parameter_of_another_entry_is_refused_with_its_name (tests/test_89_session_source_group.py:552) — 锚：`assertIn('--shot', blob)`; `assertIn('timeline_dump', blob)` — 留（答案里的格子名·算子名·退出码）— 别的入口的参数（--shot）被点名，入口名 timeline_dump 也在
- test_89_session_source_group.TheEntriesRefuseWhatTheyDoNotDeclareTest.test_the_timeline_entries_are_registered_and_the_reading_is_only_an_operator (tests/test_89_session_source_group.py:608) — 锚：`assertIn('--output', operator_page_text(named, 'timeline_dump'))` — 留（答案里的格子名·算子名·退出码）— --output 是那个读数的参数名
- test_89_session_source_group.TheReadingsDeclareTheSameTiersTest.test_a_reading_without_a_model_gives_its_own_verdict (tests/test_89_session_source_group.py:729) — 锚：`assertIn('--model', blob)` — 留（答案里的格子名·算子名·退出码）— 读数缺模型时给的是它自己的判决（点名 --model）
- test_89_session_source_group.TheRequirednessIsAPerEntryFactTest.test_a_missing_model_is_judged_by_the_entry_that_declares_it (tests/test_89_session_source_group.py:503) — 锚：`assertIn('--model', blob)` — 留（答案里的格子名·算子名·退出码）— requiredness 是逐入口的事实，缺 --model 由那个入口判

### test_91_console_and_executor — 判删 0 / 判留 5 / 换形 0（共 5 条，模块共 46 条用例）

- test_91_console_and_executor.TheDeclaredParameterTableIsTheOnlyOneTest.test_a_parameter_the_operator_does_not_declare_is_refused_by_name (tests/test_91_console_and_executor.py:830) — 锚：`assertIn('bone', proc.stdout)` — 留（产品行为）— 算子没声明的参数（bone）被点名
- test_91_console_and_executor.TheInterpreterCapturesWhatTheScriptPrintsTest.test_only_standard_output_was_taken_and_the_standard_error_is_untouched (tests/test_91_console_and_executor.py:481) — 锚：`assertIn('NameError', self.proc.stderr)` — 留（答案里的格子名·算子名·退出码）— stderr 上是 NameError（异常类名），stdout 只被收走
- test_91_console_and_executor.TheNamespacePersistsTest.test_the_panel_itself_shows_that_value (tests/test_91_console_and_executor.py:316) — 锚：`assertIn('42', last['text'])`; `assertIn('>>>', last['text'])` — 留（产品行为）— 面板上真的显示了那个值（42）与提示符（>>>）
- test_91_console_and_executor.TheScriptEntryGetsItsOwnSessionTest.test_the_script_and_the_console_read_the_same_session (tests/test_91_console_and_executor.py:767) — 锚：`assertIn('undo=1/0 frame=3', self.proc.stdout)` — 留（产品自报读数）— 同一会话那两格读数（undo=1/0 frame=3）
- test_91_console_and_executor.TheScriptEntryPrintsIntoItsOwnTextTest.test_a_crash_sends_its_traceback_to_the_standard_error_not_into_the_text (tests/test_91_console_and_executor.py:368) — 锚：`assertIn('NameError', self.crash_run.stderr)` — 留（答案里的格子名·算子名·退出码）— 崩栈进 stderr，不许混进 text 那一格（NameError）

### test_92_control_port — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 27 条用例）

- test_92_control_port.TheWindowsEnvironmentIsWrittenDownTest.test_a_window_that_inherits_its_callers_shell_is_red_and_names_the_cells (tests/test_92_control_port.py:272) — 锚：`assertIn('en_US.UTF-8', text)`; `assertIn('zh_CN.UTF-8', text)` — 留（产品自报读数）— 两个 locale 取值都在拒绝里（en_US.UTF-8 / zh_CN.UTF-8）

### test_92_kill_and_the_control_class — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 47 条用例）

- test_92_kill_and_the_control_class.TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_kill_names_the_request_it_killed (tests/test_92_kill_and_the_control_class.py:615) — 锚：`assertIn('run_script', self.kill['text'])` — 留（答案里的格子名·算子名·退出码）— 被杀的那条请求名（run_script）出现在答案里

### test_92_what_the_port_runs — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 19 条用例）

- test_92_what_the_port_runs.ThePortsInvokeEditLandsOnTheOneUndoStackTest.test_the_two_operators_are_declared_the_way_this_criterion_needs (tests/test_92_what_the_port_runs.py:288) — 锚：`assertIn('session', writing['context_requirements'])` — 留（答案里的格子名·算子名·退出码）— 两个算子的声明里都有 session 那一条
- test_92_what_the_port_runs.TheScriptRunsInlineAndByPathTest.test_the_port_still_separates_a_crash_and_now_the_text_is_what_was_printed (tests/test_92_what_the_port_runs.py:176) — 锚：`assertNotIn('ValueError', response['text'])` — 留（答案里的格子名·算子名·退出码）— text 格里不许混进 ValueError（异常走另一格）

### test_92_window_follows_the_port — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 43 条用例）

- test_92_window_follows_the_port.TheWindowFollowsThePortTest.test_the_edit_operator_is_declared_as_writing_edit_data (tests/test_92_window_follows_the_port.py:239) — 锚：`assertIn('session', writing['context_requirements'])` — 留（答案里的格子名·算子名·退出码）— 写编辑数据那个算子的上下文要求里有 session

### test_94_cjk_literals — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 23 条用例）

- test_94_cjk_literals.TheScanBoundariesTest.test_a_chinese_comment_is_not_a_literal (tests/test_94_cjk_literals.py:265) — 锚：`assertEqual('x.cpp', [body for _path, _line, body in scanner.scan_text('x.cpp', w)` — 留（结构事实）— 扫描器边界：中文注释不算字面量，点是它看见的那份文件

### test_97_mcp_skeleton — 判删 0 / 判留 6 / 换形 0（共 6 条，模块共 29 条用例）

- test_97_mcp_skeleton.BothShimsWorkOnPathAloneTest.test_an_unknown_subcommand_is_not_a_refusal (tests/test_97_mcp_skeleton.py:428) — 锚：`assertIn('nope', as_text(proc.stderr))` — 留（产品行为）— 不认识的子命令不是拒绝（名字 nope 出现在 stderr）
- test_97_mcp_skeleton.NoLiveWindowTest.test_a_port_file_that_points_at_nobody_refuses_by_name (tests/test_97_mcp_skeleton.py:460) — 锚：`assertIn('424242', text)` — 留（产品行为）— 端口文件指向没人时点名那个 pid（424242）
- test_97_mcp_skeleton.NoLiveWindowTest.test_help_names_what_it_looked_the_name_up_in (tests/test_97_mcp_skeleton.py:566) — 锚：`assertIn('no-such-name-here', as_text(proc.stderr))`; `assertIn('--api-json', as_text(proc.stderr))` — 留（答案里的格子名·算子名·退出码）— --api-json 与它查过的那个名字都在提示里
- test_97_mcp_skeleton.TheHostItDrivesTest.test_a_refusal_from_the_real_port_keeps_its_own_exit_code_and_bytes (tests/test_97_mcp_skeleton.py:708) — 锚：`assertIn('no_such_operator_at_all', document.get('refusal', ''))` — 留（答案里的格子名·算子名·退出码）— 答案的 refusal 格带着那个算子名
- test_97_mcp_skeleton.TheWrapperFindsItsOwnWayTest.test_a_missing_piece_is_a_named_refusal_listing_every_location_it_tried (tests/test_97_mcp_skeleton.py:344) — 锚：`assertIn('[FAIL] mmdm-mcp: refusing:', text)`; `assertIn('mmdm.exe', text)` — 留（产品自报读数）— [FAIL] mmdm-mcp: refusing: 标记 + 它找过的 mmdm.exe
- test_97_mcp_skeleton.TheWrapperFindsItsOwnWayTest.test_a_missing_runtime_is_a_named_refusal_from_the_shim_itself (tests/test_97_mcp_skeleton.py:361) — 锚：`assertIn('[FAIL] mmdm-mcp: refusing:', text)` — 留（产品自报读数）— 同上：缺运行时由 shim 自己拒

### test_98_mcp_can_act — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 42 条用例）

- test_98_mcp_can_act.TheTextCellCarriesWhatTheScriptPrintsTest.test_a_crash_comes_back_in_the_traceback_cell_and_the_text_stays_what_was_printed (tests/test_98_mcp_can_act.py:993) — 锚：`assertNotIn('ValueError', response['text'])` — 留（答案里的格子名·算子名·退出码）— 崩栈进 traceback 格，text 格里不许有 ValueError
- test_98_mcp_can_act.TheVerbsSpeakTheCommandLinesArgumentsTest.test_an_unknown_verb_is_still_no_such_entry (tests/test_98_mcp_can_act.py:390) — 锚：`assertIn('definitely-not-a-verb', as_text(proc.stderr))` — 留（产品行为）— 不认识的动词被原样点名（definitely-not-a-verb）
- test_98_mcp_can_act.TheVerbsSpeakTheCommandLinesArgumentsTest.test_every_verb_that_needs_an_argument_refuses_a_call_with_no_arguments (tests/test_98_mcp_can_act.py:378) — 锚：`assertIn('[FAIL] mmdm-mcp: refusing:', as_text(proc.stderr))` — 留（产品自报读数）— [FAIL] mmdm-mcp: refusing: 标记

### test_99_mcp_kill — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 16 条用例）

- test_99_mcp_kill.TheKillEndsTheWedgedWindowTest.test_the_answer_names_the_request_it_killed_and_how_long_it_ran (tests/test_99_mcp_kill.py:548) — 锚：`assertIn('run_script', self.kill['text'])` — 留（答案里的格子名·算子名·退出码）— 被杀请求的名字（run_script）与时长都在答案里

### test_fixture_channel_discipline — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 14 条用例）

- test_fixture_channel_discipline.FixtureChannelDisciplineTest.test_generator_is_green_and_logs_the_registered_violations (tests/test_fixture_channel_discipline.py:219) — 锚：`assertNotIn('[FAIL]', self.log)` — 留（产品自报读数）— notIn [FAIL]：生成器那一跑绿

### test_flag_scope_sinks_into_operators — 判删 0 / 判留 4 / 换形 0（共 4 条，模块共 22 条用例）

- test_flag_scope_sinks_into_operators.UncaughtRefusalExitCodeTest.test_an_unrelated_uncaught_exception_still_exits_one (tests/test_flag_scope_sinks_into_operators.py:280) — 锚：`assertIn('ValueError', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— 无关的未捕获异常仍是退出码 1（ValueError 出现在 stderr）
- test_flag_scope_sinks_into_operators.UncaughtRefusalExitCodeTest.test_catching_the_refusal_then_crashing_still_exits_one (tests/test_flag_scope_sinks_into_operators.py:286) — 锚：`assertIn('ValueError', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— 同上：catch 之后再炸
- test_flag_scope_sinks_into_operators.UncaughtRefusalExitCodeTest.test_caught_refusal_leaves_the_exit_code_to_the_script (tests/test_flag_scope_sinks_into_operators.py:270) — 锚：`assertIn('CAUGHT exit_code=2', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— CAUGHT exit_code=2：catch 之后退出码由脚本定
- test_flag_scope_sinks_into_operators.UncaughtRefusalExitCodeTest.test_uncaught_refusal_makes_the_batch_process_exit_two (tests/test_flag_scope_sinks_into_operators.py:256) — 锚：`assertIn('FlagScopeError', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— FlagScopeError 是脚本能 catch 的类名

### test_readings_report — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 38 条用例）

- test_readings_report.TheDeadBlockIsAShapeFactTest.test_an_unknown_block_field_is_still_reported_and_kept (tests/test_readings_report.py:439) — 锚：`assertIn('mystery_scene', reported)` — 留（产品自报读数）— 不认识的块字段照样报出来（mystery_scene 是夹具的名字）
- test_readings_report.TheHeaderIsAFreeBagTest.test_a_txt_only_reading_is_an_old_reading_not_a_missing_one (tests/test_readings_report.py:166) — 锚：`assertEqual('txt', 'txt')` — 留（产品自报读数）— 只有 txt 的读数算旧读数（那一格读出来是 txt）
- test_readings_report.TheToolIsAShapeOfToolsTest.test_the_reader_is_not_in_the_writers_path (tests/test_readings_report.py:969) — 锚：`assertNotIn('test_readings', text)` — 留（结构事实）— 结构事实：读者不在写者的路径上（test_readings 不出现在那一段）

### test_readings_report_writers — 判删 1 / 判留 1 / 换形 1（共 3 条，模块共 17 条用例）

- test_readings_report_writers.TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_it_names_how_many_it_saw_and_prints_no_verdict_when_it_cannot (tests/test_readings_report_writers.py:491) — 锚：`assertIn('[INFO] no verdict printed: 2 reading(s)', proc.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 现在读 [INFO] no verdict printed: 2 reading(s) 这句 stdout；该读入口自己的计数格/退出码
- test_readings_report_writers.TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_the_lines_it_prints_are_the_readers_own_answer (tests/test_readings_report_writers.py:419) — 锚：`assertNotIn('note:', proc.stdout)` — 删（措辞）— 只判 stdout 里没有 note: 这个词
- test_readings_report_writers.TheReadingAnswersForItselfTest.test_a_stale_flag_from_the_file_is_shown_and_a_missing_one_is_not_guessed (tests/test_readings_report_writers.py:109) — 锚：`assertIn('stale=yes', out.splitlines()[0])`; `assertNotIn('stale=', out.splitlines()[0])` — 留（产品自报读数）— 身份行里不许出现 stale= 那一格（缺就是缺，不猜）

### test_run_all_bench_machine_face — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 25 条用例）

- test_run_all_bench_machine_face.TheEntryPointArgumentRoutingTest.test_the_bench_exit_segment_is_declared_in_both_places (tests/test_run_all_bench_machine_face.py:334) — 锚：`assertIn('10..14', entry_text)` — 留（结构事实）— 结构事实：bench 的退出码段在两处声明是同一段（10..14）

### test_run_all_blocks — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 35 条用例）

- test_run_all_blocks.BudgetIsSummedAcrossBlocksTest.test_two_blocks_whose_windows_sum_over_the_budget_void_the_whole_module (tests/test_run_all_blocks.py:729) — 锚：`assertIn('test_zzz_window', proc.stdout)` — 留（产品自报读数）— 被点名的是那个夹具模块（test_zzz_window）
- test_run_all_blocks.DeclarationShapeTest.test_an_undeclared_module_is_still_exactly_one_process (tests/test_run_all_blocks.py:172) — 锚：`assertNotIn('BLOCK-MODULE', harness.module_text(body, 'test_aaa_one'))` — 留（结构事实）— 结构事实：未声明的模块就是一个进程（不许出现 BLOCK-MODULE）
- test_run_all_blocks.ParentAndWorkerMustAgreeTest.test_a_worker_that_reports_another_block_is_named_as_a_mismatch (tests/test_run_all_blocks.py:818) — 锚：`assertIn('not-the-block-i-was-given', proc.stdout + proc.stderr)` — 留（产品自报读数）— worker 报了另一个块时点名那句（not-the-block-i-was-given）

### test_run_all_cold_start_budget — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 16 条用例）

- test_run_all_cold_start_budget.ColdStartIsCountedNotEstimatedTest.test_per_assertion_window_starts_go_over_budget_and_the_run_names_the_module (tests/test_run_all_cold_start_budget.py:234) — 锚：`assertIn('test_zzz_window', proc.stdout)` — 留（产品自报读数）— 超预算时点名那个夹具模块

### test_run_all_foreign_binary — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 3 条用例）

- test_run_all_foreign_binary.ForeignBinaryTest.test_a_module_that_runs_a_foreign_artifact_is_not_judged (tests/test_run_all_foreign_binary.py:39) — 锚：`assertNotIn('[FAIL] ', proc.stdout)`; `assertIn('[NOT-RUN] not run: it executed', harness.module_text(body, 'test_aaa_window'))` 等 — 留（产品自报读数）— 读数文件里那几行（[NOT-RUN] 带原因、mmdm_gui.exe 被点名）

### test_run_all_lock — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 4 条用例）

- test_run_all_lock.StaleLockTest.test_a_lock_held_by_a_live_pid_is_refused_by_name (tests/test_run_all_lock.py:244) — 锚：`assertNotIn('[RESULT]', proc.stdout)` — 留（产品自报读数）— 没有 [RESULT] 行 = 启动即被拒

### test_run_all_not_judged — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 7 条用例）

- test_run_all_not_judged.AFakeRepoRunSaysNoVerdictTest.test_the_one_case_is_unknown_with_its_reason_and_the_run_says_no_verdict (tests/test_run_all_not_judged.py:104) — 锚：`assertEqual('test_aaa_not_judged.ProbeTest.test_a_says_it_cannot_judge', 'test_aaa_not_judged.ProbeTest.test_a_says_it_cannot_judge')` — 留（产品自报读数）— 读数里那条 case 的完整名字

### test_run_all_parallel — 判删 0 / 判留 4 / 换形 1（共 5 条，模块共 11 条用例）

- test_run_all_parallel.CrashAndTimeoutTest.test_a_stalled_run_kills_the_hung_block_unknown_and_names_the_stall (tests/test_run_all_parallel.py:122) — 锚：`assertIn('[UNKNOWN] ', proc.stdout)`; `assertIn('test_hangs', blob)` — 留（产品自报读数）— [UNKNOWN] 行 + 卡住的那个测试名
- test_run_all_parallel.HelpSurfaceTest.test_the_shard_arguments_stay_out_of_help (tests/test_run_all_parallel.py:210) — 锚：`assertIn('--tier', proc.stdout)`; `assertIn('--jobs', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— --tier 与 --jobs 是入口的参数名
- test_run_all_parallel.JobsArgumentTest.test_a_non_numeric_jobs_value_is_refused (tests/test_run_all_parallel.py:162) — 锚：`assertIn('--jobs', proc.stderr)` — 留（答案里的格子名·算子名·退出码）— 非数字的 --jobs 被拒
- test_run_all_parallel.JobsArgumentTest.test_more_jobs_than_work_items_is_clamped_and_still_green (tests/test_run_all_parallel.py:167) — 锚：`assertIn('jobs=2', proc.stdout)` — 换形（次序 H1：产品已有的读数）— jobs=2 是字面计数；该读请求的 -j 与读数里实际生效的 jobs 两格判相等
- test_run_all_parallel.JobsArgumentTest.test_zero_and_negative_jobs_are_refused_by_name (tests/test_run_all_parallel.py:154) — 锚：`assertIn('--jobs', proc.stderr)`; `assertNotIn('[RESULT]', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— 零与负的 --jobs 按名字拒，且没有 [RESULT] 行

### test_run_all_perf — 判删 0 / 判留 2 / 换形 0（共 2 条，模块共 10 条用例）

- test_run_all_perf.OverTargetBlockIsNamedTest.test_the_block_gets_one_row_and_stdout_only_reports_the_count (tests/test_run_all_perf.py:149) — 锚：`assertNotIn('[PERF]', harness.module_text(body, 'test_aaa_slow'))` — 留（产品自报读数）— 结果文件里那一行（不许有 [PERF]）
- test_run_all_perf.TheRunWorkRowTest.test_the_work_row_is_there_even_when_no_block_is_over_the_target (tests/test_run_all_perf.py:257) — 锚：`assertNotIn('[PERF]', proc.stdout)` — 留（产品自报读数）— work 行在没有超目标块时也在

### test_run_all_prestage — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 4 条用例）

- test_run_all_prestage.PackagingHappensOnceTest.test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself (tests/test_run_all_prestage.py:97) — 锚：`assertIn('rc=7', proc.stdout + proc.stderr)`; `assertIn('[FAKE-PACK] boom', proc.stderr)` — 留（产品自报读数）— [FAKE-PACK] boom：预打包失败要点名自己

### test_run_all_result_file — 判删 0 / 判留 6 / 换形 0（共 6 条，模块共 35 条用例）

- test_run_all_result_file.ADeadBlockLeavesAReadableSceneTest.test_a_block_that_never_hands_back_its_case_list_is_named (tests/test_run_all_result_file.py:567) — 锚：`assertNotIn('status=pass', harness.module_text(body, 'test_aaa_gonepy'))` — 留（产品自报读数）— 那块没有 case 清单时，结果文件里不许有 status=pass
- test_run_all_result_file.ADeadBlockLeavesAReadableSceneTest.test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears (tests/test_run_all_result_file.py:741) — 锚：`assertIn('[WARN]', row['output'])` — 留（产品自报读数）— [WARN] 行：场景写不出来时在判决消失之前点名
- test_run_all_result_file.ResultFileContractTest.test_stdout_is_three_summary_lines_and_the_file_carries_the_rest (tests/test_run_all_result_file.py:78) — 锚：`assertIn('[SKIP-CENSUS] skipped 1', harness.module_text(body, 'test_bbb_skip'))` — 留（产品自报读数）— [SKIP-CENSUS] skipped 1：跳过的条数落在那份读数里
- test_run_all_result_file.ResultFileContractTest.test_the_failing_case_is_named_on_stdout_with_its_first_reason_line (tests/test_run_all_result_file.py:136) — 锚：`assertIn('test_case_0', fail_lines[0])` — 留（产品自报读数）— 失败用例按名字出现在 stdout 第一行理由里
- test_run_all_result_file.ResultFileContractTest.test_verbose_keeps_the_transcript_on_stdout (tests/test_run_all_result_file.py:166) — 锚：`assertIn('[FILE] ', proc.stdout)` — 留（产品自报读数）— [FILE] 行：verbose 时读数路径也印出来
- test_run_all_result_file.TheCaseAccountIsTheRunCountsTest.test_a_verdict_that_belongs_to_no_case_is_named_and_voids_that_block (tests/test_run_all_result_file.py:425) — 锚：`assertIn('test_aaa_subtests.SubTestProbeTest.test_nobody', blob)` — 留（产品自报读数）— 读数里那条 case 的完整名字（子测试那一条）

### test_run_all_result_file_header — 判删 0 / 判留 3 / 换形 0（共 3 条，模块共 21 条用例）

- test_run_all_result_file_header.RunLabelAndScopePerModeTest.test_a_pattern_that_collects_nothing_still_says_which_pattern_it_used (tests/test_run_all_result_file_header.py:76) — 锚：`assertIn('pattern=test_zzz_nothing.py', proc.stdout)` — 留（产品自报读数）— pattern= 那一格：什么也没收到时也要说清用的是哪个模式
- test_run_all_result_file_header.RunLabelAndScopePerModeTest.test_the_reported_pattern_is_the_one_that_was_really_used (tests/test_run_all_result_file_header.py:63) — 锚：`assertIn('pattern=test_aaa_green.py', proc.stdout)` — 留（产品自报读数）— pattern= 那一格：报出来的就是真用的那一个
- test_run_all_result_file_header.WhatThisRunProducedIsItsOwnShapeTest.test_a_run_that_only_produced_unknowns_has_its_own_code (tests/test_run_all_result_file_header.py:140) — 锚：`assertIn('[UNKNOWN] ', proc.stdout)` — 留（产品自报读数）— [UNKNOWN] 行：只出未判定的一跑有它自己的码

### test_run_all_stale_guard — 判删 0 / 判留 15 / 换形 1（共 16 条，模块共 29 条用例）

- test_run_all_stale_guard.AGraphThatCannotBeAskedIsNotProvenTest.test_a_timeout_is_named_and_gets_the_no_verdict_code (tests/test_run_all_stale_guard.py:526) — 锚：`assertIn('TimeoutExpired', blob)`; `assertIn('fake-ninja', blob)` 等 — 留（产品自报读数）— TimeoutExpired 点名 + 试过的那个工具名（fake-ninja），且没有 [RESULT] 行
- test_run_all_stale_guard.AGraphThatCannotBeAskedIsNotProvenTest.test_allow_stale_binary_lets_a_not_proven_run_through_with_a_warning (tests/test_run_all_stale_guard.py:550) — 锚：`assertIn('[WARN]', blob)` — 留（产品自报读数）— [WARN] 行：放行陈旧二进制时要说出来
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_a_binary_from_another_configuration_is_not_guarded_but_warns (tests/test_run_all_stale_guard.py:392) — 锚：`assertIn('[WARN]', blob)`; `assertIn('mmdm_gui.exe', blob)` — 留（产品自报读数）— [WARN] + mmdm_gui.exe：另一套配置编译出来的二进制不被守护但要说
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_a_foreign_binary_does_not_shadow_a_real_staleness (tests/test_run_all_stale_guard.py:408) — 锚：`assertIn('main.cpp', blob)`; `assertIn('[WARN]', blob)` 等 — 留（产品自报读数）— 外来二进制不许盖住真正的陈旧（main.cpp 被点名）
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_a_graph_that_knows_nothing_is_conservative_not_foreign (tests/test_run_all_stale_guard.py:420) — 锚：`assertIn('conservative', blob)` — 留（答案里的格子名·算子名·退出码）— conservative 是那一格的档名（闭集值：保守 / 外来）
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_a_ninja_that_is_not_a_program_is_refused_by_name_and_never_started (tests/test_run_all_stale_guard.py:430) — 锚：`assertNotIn('WinError', blob)` — 留（产品行为）— 不是程序的 ninja 被按名字拒，且不许漏出 WinError（干净拒绝）
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_a_silent_empty_depfile_is_not_taken_for_ok (tests/test_run_all_stale_guard.py:369) — 锚：`assertIn('conservative', blob)` — 留（答案里的格子名·算子名·退出码）— 空的 depfile 不许当成 OK：档名读出来是 conservative
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_an_unavailable_build_graph_falls_back_conservatively_and_says_so (tests/test_run_all_stale_guard.py:346) — 锚：`assertIn('conservative', blob)`; `assertIn('tried', blob)` 等 — 留（产品自报读数）— 拿不到构建图时读出 conservative，并把试过的名字与 tried 说出来
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_headers_count_as_inputs_via_the_depfile (tests/test_run_all_stale_guard.py:323) — 锚：`assertIn('scene.h', blob)` — 留（产品自报读数）— 依赖图里点名那个头文件（scene.h 是输入）
- test_run_all_stale_guard.PerBinaryStaleGuardTest.test_the_same_source_is_stale_once_a_gui_binary_exists (tests/test_run_all_stale_guard.py:303) — 锚：`assertIn('mmdm_gui.exe', blob)`; `assertIn('main.cpp', blob)` — 留（产品自报读数）— 有了 GUI 二进制之后同一份源码算陈旧（点名 main.cpp / mmdm_gui.exe）
- test_run_all_stale_guard.StaleBinaryGuardTest.test_allow_stale_binary_flag_lets_it_through_with_a_warning (tests/test_run_all_stale_guard.py:182) — 锚：`assertIn('[WARN] stale binary', proc.stderr)`; `assertIn('[RESULT] passed 1, failed 0', proc.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 现在读 [RESULT] passed 1, failed 0 这句 stdout；该读那一跑读数文件里的计数（[WARN] 那一半留着）
- test_run_all_stale_guard.StaleBinaryGuardTest.test_build_description_newer_than_exe_without_a_configure_stamp_is_stale (tests/test_run_all_stale_guard.py:223) — 锚：`assertIn('CMakeLists.txt', proc.stdout + proc.stderr)` — 留（产品自报读数）— 点名那份更新过的构建描述（CMakeLists.txt）
- test_run_all_stale_guard.StaleBinaryGuardTest.test_markdown_skip_does_not_hide_a_newer_cpp (tests/test_run_all_stale_guard.py:214) — 锚：`assertIn('impl.cpp', proc.stdout + proc.stderr)` — 留（产品自报读数）— 跳过 markdown 不许盖住更新的 cpp（impl.cpp）
- test_run_all_stale_guard.StaleBinaryGuardTest.test_newer_source_next_to_a_consumed_description_is_still_stale (tests/test_run_all_stale_guard.py:240) — 锚：`assertIn('impl.cpp', proc.stdout + proc.stderr)` — 留（产品自报读数）— 同一份描述旁边更新的源码仍算陈旧（impl.cpp）
- test_run_all_stale_guard.StaleBinaryGuardTest.test_stale_binary_is_refused_by_default (tests/test_run_all_stale_guard.py:160) — 锚：`assertIn('--allow-stale-binary', blob)`; `assertIn('main.cpp', blob)` 等 — 留（答案里的格子名·算子名·退出码）— --allow-stale-binary 是那面旗子，main.cpp 是点名里的事实，且默认没有 [RESULT] 行
- test_run_all_stale_guard.StaleBinaryGuardTest.test_stale_check_walks_src_recursively (tests/test_run_all_stale_guard.py:172) — 锚：`assertIn('late.cpp', blob)` — 留（产品自报读数）— 递归走进 src/ 深处（late.cpp 被点名）

### test_run_all_stall — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 3 条用例）

- test_run_all_stall.TheBoundIsOneTimerTest.test_the_bound_is_a_flat_constant_with_an_override_knob (tests/test_run_all_stall.py:67) — 锚：`assertIn('2.5s', run_all.stall_timeout_text())` — 留（产品自报读数）— 2.5s 是 stall_timeout_text() 自报的那个界

### test_run_all_subtree — 判删 0 / 判留 1 / 换形 0（共 1 条，模块共 8 条用例）

- test_run_all_subtree.ABlockThatEndsTest.test_with_the_hold_removed_the_tree_is_collected_by_identity (tests/test_run_all_subtree.py:509) — 锚：`assertIn('[SUBTREE] by hand (pid ', blob)` — 留（产品自报读数）— [SUBTREE] by hand (pid …：子树按身份收走那一行

### test_run_all_tiers — 判删 2 / 判留 6 / 换形 3（共 11 条，模块共 31 条用例）

- test_run_all_tiers.DefaultPatternRefusalTest.test_a_suffixless_spelling_of_the_default_pattern_is_refused_too (tests/test_run_all_tiers.py:412) — 锚：`assertIn('--pattern test_*', fail_lines[0])`; `assertNotIn('[RESULT]', proc.stdout)` — 删（措辞）— 半句 "--pattern test_*"：拒绝的措辞；"什么都不许开始跑"由 notIn [RESULT] 判
- test_run_all_tiers.DefaultPatternRefusalTest.test_the_default_pattern_is_refused_before_anything_runs (tests/test_run_all_tiers.py:401) — 锚：`assertIn('test_*.py', fail_lines[0])`; `assertNotIn('[RESULT]', proc.stdout)` — 留（答案里的格子名·算子名·退出码）— test_*.py 是默认模式串（产品面），且拒绝发生在任何东西跑起来之前
- test_run_all_tiers.ListMatchesTheCollectedSetTest.test_list_reflects_the_tier_and_the_counts_agree (tests/test_run_all_tiers.py:150) — 锚：`assertIn('--tier full', fast.stdout)` — 删（措辞）— 半句 --tier full：那一格的计数由 list 的读数判
- test_run_all_tiers.NotRunBucketsComeFromOneListTest.test_an_injected_tier_shows_up_in_all_three_places_after_the_full_tier (tests/test_run_all_tiers.py:67) — 锚：`assertIn('[INFO] 1 more modules belong to the full tier (not collected this time): test_zzz_heavy; run them with: mise run test --tier full', listing.stdout)`; `assertIn('[INFO] 1 more modules belong to the fake tier (not collected this time): test_zzz_fake; run them with: mise run test --tier fake', listing.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 两句完整的 [INFO] 句子（未收集模块清单）；该读 header 的 not-run 格
- test_run_all_tiers.PatternWithoutThePySuffixRunsTheSameCasesTest.test_a_union_pattern_lists_every_named_module (tests/test_run_all_tiers.py:391) — 锚：`assertIn('[INFO] 5 cases (tier=pattern; 2 modules)', proc.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 整句 [INFO] 5 cases (tier=pattern; 2 modules)；该读 header 的 collected 格
- test_run_all_tiers.PatternWithoutThePySuffixRunsTheSameCasesTest.test_the_suffixless_pattern_lists_exactly_the_same_thing (tests/test_run_all_tiers.py:382) — 锚：`assertIn('[INFO] 2 cases (tier=pattern; 1 modules)', without.stdout)` — 换形（次序 H2：器械自报（读数文件里的格））— 同上：collected 那一格
- test_run_all_tiers.RegistryMustBeRealTest.test_a_registry_entry_naming_a_module_that_does_not_exist_is_red (tests/test_run_all_tiers.py:129) — 锚：`assertIn('test_zzz_not_a_module', proc.stderr)`; `assertNotIn('[RESULT]', proc.stdout)` — 留（产品自报读数）— 登记表点到不存在的模块要被点名（test_zzz_not_a_module），且不许有 [RESULT]
- test_run_all_tiers.RegistryMustBeRealTest.test_a_registry_entry_with_an_empty_reason_is_red (tests/test_run_all_tiers.py:139) — 锚：`assertIn('test_aaa', proc.stderr)` — 留（产品自报读数）— 理由为空的登记条目要被点名（test_aaa）
- test_run_all_tiers.SelfTestMarkerAndRegistryTest.test_a_marked_module_that_is_not_in_the_registry_is_red (tests/test_run_all_tiers.py:307) — 锚：`assertIn('test_aaa_marked', proc.stderr)`; `assertIn('SELF-TEST-MODULE', proc.stderr)` 等 — 留（产品自报读数）— 打了标记却不在登记表里：点名那个模块与那个标记（SELF-TEST-MODULE）
- test_run_all_tiers.SelfTestMarkerAndRegistryTest.test_a_marker_with_an_empty_entry_is_red (tests/test_run_all_tiers.py:326) — 锚：`assertIn('test_aaa_empty', proc.stderr)` — 留（产品自报读数）— 标记条目为空要被点名（test_aaa_empty）
- test_run_all_tiers.SelfTestMarkerAndRegistryTest.test_a_registered_module_without_its_marker_is_red (tests/test_run_all_tiers.py:317) — 锚：`assertIn('test_aaa_plain', proc.stderr)`; `assertIn('SELF-TEST-MODULE', proc.stderr)` — 留（产品自报读数）— 登记了却没有标记要被点名（test_aaa_plain / SELF-TEST-MODULE）

## 3. 整份删的模块

### test_31_fold_boundary

- 用例数 6，进本表的 5 条，其中判删 5 条（83%）。
- 剩余未命中的 1 条：`FixtureBoundaryTest.test_the_self_check_tolerance_is_unchanged`
- 那一条判的是 `TOLERANCE_TEXT = "tolerance 9.99999975e-05 / 9.99999975e-05"`，
  失败信息自己写着 this ticket does not allow that —— 同一份新旧对照的一次性形状，随模块一起去。
- 去向：整份删，不并进邻模块、不写 docstring（按 spec：整份删的模块不写，由本清单兜底）。
  它那 5 条诊断串的换形落点见第 4 节：读 `collapse.fold_boundary` 那一族该读的读数格，
  或按 H4 删掉并在 08/07 的模块 docstring 里留一行说明。

注：另有两只模块按 03 的口径整份删（`test_131_the_old_face_is_deleted` 与
`test_187_the_window_dialect_is_gone`）。本表在这两只模块里判留了 8 条（152、155 与 246~251），
理由是它们判的是产品行为与扫描器的自报读数，不是「旧物已删」。若 03 仍要整份删，这 8 条按 H4 处理：
删掉，并在相邻模块的 docstring 里留一行写清它原来判什么——不许悄悄消失。

## 4. 换形清单（不直接删的那些）

按 spec 的换形次序（产品已有读数 -> 器械自报 -> 产品新开关 -> 删掉并留说明）逐条给出它现在该读哪一份读数。

复核 3A 之后新增的 21 条（原判留，现改判换形；锚都是产品打印出来的字面计数）：

- `test_06_portable_package.TheCleanExtractAcceptanceTest.test_the_gui_smoke_test_builds_the_whole_widget_tree`（tests/test_06_portable_package.py:345）
- `test_11_rest_vs_pose.EvalProbeChainHangTest.test_all_checks_pass`（tests/test_11_rest_vs_pose.py:176）
- `test_15_timeline.Ticket13ContractTest.test_smoke_test_is_still_green`（tests/test_15_timeline.py:795）
- `test_16_selection.GizmoCliContractTest.test_smoke_test_contract_is_untouched`（tests/test_16_selection.py:978）
- `test_18_keyframing_loop.WindowModeTest.test_smoke_contract_is_untouched`（tests/test_18_keyframing_loop.py:514）
- `test_34_session_camera.ShellContractTest.test_smoke_test_still_reports_the_13_key_widgets`（tests/test_34_session_camera.py:531）
- `test_37_refuse_ik_solved_keys.IndependentParserTest.test_the_fixture_ik_track_is_independently_0_off_15_on_30_off`（tests/test_37_refuse_ik_solved_keys.py:269）
- `test_40_ik_graph_from_model.DeriveOperatorTest.test_full_character_model_derives_all_ten_chains`（tests/test_40_ik_graph_from_model.py:176）
- `test_41_fold_agrees_with_the_session.FoldDoesNotSolveTest.test_a_snapshot_takeover_never_reaches_a_solver`（tests/test_41_fold_agrees_with_the_session.py:532）
- `test_59_window_wiring.ActionListContractTest.test_the_menu_titles_and_the_key_widget_contract_are_untouched`（tests/test_59_window_wiring.py:347）
- `test_60_file_actions.ContractTest.test_the_smoke_test_contract_is_untouched`（tests/test_60_file_actions.py:656）
- `test_61_outliner_and_properties.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_61_outliner_and_properties.py:922）
- `test_62_viewport_timeline_binding.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_62_viewport_timeline_binding.py:828）
- `test_63_export_baked_vmd.ContractTest.test_the_smoke_test_contract_is_untouched`（tests/test_63_export_baked_vmd.py:610）
- `test_64_window_input_parity.ContractTest.test_the_action_list_is_untouched`（tests/test_64_window_input_parity.py:647）
- `test_64_window_input_parity.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_64_window_input_parity.py:639）
- `test_65_physics_in_the_window.TheSwitchIsVisibleTest.test_the_view_item_is_named_and_checkable`（tests/test_65_physics_in_the_window.py:511）
- `test_66_viewport_navigation.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_66_viewport_navigation.py:812）
- `test_67_help_is_visible.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_67_help_is_visible.py:510）
- `test_77_non_finite_adjacent_holes.TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest.test_the_seam_really_put_a_non_finite_body_in_the_world`（tests/test_77_non_finite_adjacent_holes.py:90）
- `test_run_all_parallel.JobsArgumentTest.test_more_jobs_than_work_items_is_clamped_and_still_green`（tests/test_run_all_parallel.py:167）

下面是全部换形条目（含上面这 21 条）。

- `test_04c_camera.CameraDumpRoundTripTest.test_our_camera_only_fixture_round_trips_the_whole_file_byte_for_byte`（tests/test_04c_camera.py:158）次序 H1（产品已有的读数）— 现在钉：`assertNotIn('rewrite_camera_section_not_identity', proc.stdout + proc.stderr)` — 理由与落点：现在读"警告串不许出现"，应读答案里 warnings 那一格为空（collapse 的字节判据本身已在同模块）
- `test_06_portable_package.TheCleanExtractAcceptanceTest.test_the_gui_smoke_test_builds_the_whole_widget_tree`（tests/test_06_portable_package.py:345）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)`; `assertIn('platform=offscreen', blob)` — 理由与落点：key widgets=15/15 是产品打印的字面计数；该读 found / expected 两格判相等（platform=offscreen 那一格照旧）
- `test_07_export_abc.ExportAbcFixtureTest.test_two_runs_are_bit_identical`（tests/test_07_export_abc.py:277）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[OK] deterministic', process.stdout)` — 理由与落点：现在读工具 stdout 里的 [OK] deterministic，应读它的退出码（已在同一用例里判）
- `test_08b_fk_to_ik_snapshot.ClearedInitialIsChainScopedTest.test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose`（tests/test_08b_fk_to_ik_snapshot.py:846）次序 H1（产品已有的读数）— 现在钉：`assertNotIn('collapse.selfcheck.bone', cleared.stdout)` — 理由与落点：现在读"没有 collapse.selfcheck.bone 这一行"，应读该跑自检结论那一格（清空只作用于链，坏法会让那一格变）
- `test_08b_fk_to_ik_snapshot.CollapseGuardsTest.test_a_source_motion_that_cannot_be_reproduced_byte_for_byte_is_refused`（tests/test_08b_fk_to_ik_snapshot.py:745）次序 H1（产品已有的读数）— 现在钉：`assertIn('collapse.source_not_reproducible', proc.stdout)` — 理由与落点：现在读拒因前缀串 collapse.source_not_reproducible，应读答案里那一条的 code/refusal 格（不存在则按 H4 删并留说明）
- `test_08b_fk_to_ik_snapshot.ConversionIsConstraintOnlyTest.test_conversion_refuses_an_illegal_chain_and_writes_no_graph`（tests/test_08b_fk_to_ik_snapshot.py:401）次序 H1（产品已有的读数）— 现在钉：`assertIn('internal_ik.invalid_constraint', proc.stdout)` — 理由与落点：internal_ik.invalid_constraint 是拒因前缀串，应读答案里的 code 格或退出码
- `test_08b_fk_to_ik_snapshot.ConversionIsConstraintOnlyTest.test_conversion_writes_only_the_constraint_graph_and_leaves_the_motion_bytes_alone`（tests/test_08b_fk_to_ik_snapshot.py:359）次序 H1（产品已有的读数）— 现在钉：`assertIn('fk_to_ik.takeover: frames=0', proc.stdout)`; `assertIn('takeover.count=0\n', text)` — 理由与落点：fk_to_ik.takeover: frames=0 是审计行的形状；真正要判的是转移帧数那一格读数（takeover.count）
- `test_08b_fk_to_ik_snapshot.RefusalLeavesNoProductTest.test_a_refused_selfcheck_leaves_no_product_and_no_partial_file`（tests/test_08b_fk_to_ik_snapshot.py:899）次序 H1（产品已有的读数）— 现在钉：`assertIn('collapse.selfcheck_failed', proc.stdout)`; `assertIn('collapse.selfcheck.bone', proc.stdout)` — 理由与落点：collapse.selfcheck_failed 与 collapse.selfcheck.bone 都是诊断串；自检失败要读答案的结论格 + 没有产物这一事实
- `test_09_oracle_vertices.DefaultBehaviourUnchangedTest.test_default_config_writes_exactly_the_two_old_files`（tests/test_09_oracle_vertices.py:158）次序 H1（产品已有的读数）— 现在钉：`assertNotIn('顶点采样', stdout_text)` — 理由与落点："顶点采样" 是采集脚本 stdout 的中文句子；该读它写下的那份读数里的格子
- `test_10_whole_motion_fold.BaselineNotRelaxedTest.test_a_takeover_does_not_let_a_non_reproducible_source_through`（tests/test_10_whole_motion_fold.py:588）次序 H1（产品已有的读数）— 现在钉：`assertIn('collapse.source_not_reproducible', proc.stdout)` — 理由与落点：拒因前缀串 collapse.source_not_reproducible，读答案的 code 格
- `test_10_whole_motion_fold.CounterProofIsSparseOnlyTest.test_the_same_knob_breaks_a_sparse_graph_and_this_is_the_regression_recipe`（tests/test_10_whole_motion_fold.py:516）次序 H1（产品已有的读数）— 现在钉：`assertIn('pmx_ik_fold=off', proc.stdout)` — 理由与落点：反证旋钮的坏法要读产物字节/退出码，不读它的诊断句子
- `test_10_whole_motion_fold.CounterProofIsSparseOnlyTest.test_with_the_whole_motion_taken_over_the_knob_is_inert_and_the_product_stays_correct`（tests/test_10_whole_motion_fold.py:497）次序 H1（产品已有的读数）— 现在钉：`assertIn('pmx_ik_fold=off', proc.stdout)` — 理由与落点：同上：整段动作被接管后旋钮无效那一格要读答案读数
- `test_10_whole_motion_fold.CounterProofTest.test_without_the_fold_the_untouched_frames_drift`（tests/test_10_whole_motion_fold.py:465）次序 H1（产品已有的读数）— 现在钉：`assertIn('pmx_ik_fold=off', proc.stdout)` — 理由与落点：漂移那一臂判的应是两个产物字节/读数之差，不是诊断句子
- `test_11_rest_vs_pose.EvalProbeChainHangTest.test_all_checks_pass`（tests/test_11_rest_vs_pose.py:176）次序 H1（产品已有的读数）— 现在钉：`assertIn('[OK] eval_probe: 8 checks passed', self.proc.stdout)`; `assertIn('[OK] skin() bind snapshot equals the live rest data', self.proc.stdout)` — 理由与落点：8 checks passed 是字面计数；该读 checks found / checks expected 两格判相等（逐检查的自报行照旧）
- `test_141_a_run_keeps_no_window.TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_a_misspelled_mode_or_an_unreachable_frame_is_refused_by_name`（tests/test_141_a_run_keeps_no_window.py:527）次序 H1（产品已有的读数）— 现在钉：`assertIn("--inject_input_change 'bogus' is not one of: none | gravity | substeps | profile-identity", text_of(bogus_proc))`; `assertIn('--inject_input_frame needs --inject_input_change', text_of(alone))` — 理由与落点：现在读整句 "--inject_input_change 'bogus' is not one of: none / gravity / ..."；该读声明表里 values 那一列（闭集是对产品面，句子不是）
- `test_141_the_flag_matrix_of_the_plain_commands.ExportAbcSubstepsKeptTest.test_no_profile_substeps_is_a_named_warning_recording_the_value`（tests/test_141_the_flag_matrix_of_the_plain_commands.py:168）次序 H1（产品已有的读数）— 现在钉：`assertIn('[WARN]', proc.stdout)`; `assertIn('--substeps 2 is recorded but has NO effect', proc.stdout)` — 理由与落点：现在读 [WARN] + 整句 "--substeps 2 is recorded but has NO effect"；该读警告的 code 格与声明表里 substeps 那一行
- `test_15_timeline.Ticket13ContractTest.test_smoke_test_is_still_green`（tests/test_15_timeline.py:795）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', text)`; `assertIn('mmdm_timeline', text)` — 理由与落点：smoke 的 key widgets=15/15 同族：该读 found / expected 两格判相等；入口名 mmdm_timeline 那一半照旧
- `test_16_selection.GizmoCliContractTest.test_smoke_test_contract_is_untouched`（tests/test_16_selection.py:978）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', text)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等；同一格在 14 个模块各判一遍，收拢归第四刀
- `test_18_keyframing_loop.WindowModeTest.test_smoke_contract_is_untouched`（tests/test_18_keyframing_loop.py:514）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', text)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_21_eval_probe_selfchecks.EvalProbeRunsEverywhereTest.test_single_leg_ik_bind_snapshot_is_bit_identical`（tests/test_21_eval_probe_selfchecks.py:119）次序 H1（产品已有的读数）— 现在钉：`assertIn('[OK] skin() bind snapshot equals the live rest data: checked=yes vertices=24 max|delta|=0 worst_vertex=-1', proc.stdout)` — 理由与落点：现在钉住整行 [OK] skin() bind snapshot …：该读那一行里的格（checked / vertices / max/delta/）
- `test_23_vmd_key_order.TheJudgementWasNotRelaxedTest.test_collapse_still_refuses_a_source_it_cannot_reproduce`（tests/test_23_vmd_key_order.py:310）次序 H1（产品已有的读数）— 现在钉：`assertIn('collapse.source_not_reproducible', text)` — 理由与落点：拒因前缀串 collapse.source_not_reproducible，读答案的 code 格或退出码
- `test_32_motion_edit.RefusalTest.test_a_source_the_internal_representation_cannot_carry_is_refused`（tests/test_32_motion_edit.py:452）次序 H1（产品已有的读数）— 现在钉：`assertIn('motion_edit.source_not_reproducible', text)` — 理由与落点：拒因前缀串 motion_edit.source_not_reproducible，读答案的 code 格
- `test_34_session_camera.ShellContractTest.test_smoke_test_still_reports_the_13_key_widgets`（tests/test_34_session_camera.py:531）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_36_session_honesty.CarrierSelfCheckTest.test_not_reproducible_source_is_named_with_offset_and_both_lengths`（tests/test_36_session_honesty.py:175）次序 H1（产品已有的读数）— 现在钉：`assertIn('motion_edit.source_not_reproducible', text)` — 理由与落点：拒因前缀串 motion_edit.source_not_reproducible，读答案的 code 格
- `test_37_refuse_ik_solved_keys.IndependentParserTest.test_the_fixture_ik_track_is_independently_0_off_15_on_30_off`（tests/test_37_refuse_ik_solved_keys.py:269）次序 H1（产品已有的读数）— 现在钉：`assertIn("ik_track '左足ＩＫ' keyframes=3", output_text(proc))`; `assertIn('links=2', output_text(proc))` — 理由与落点：keyframes=3 与 links=2 是字面计数；该读解析出的键数、链数与该夹具声明的应有数两两判相等
- `test_40_ik_graph_from_model.DeriveOperatorTest.test_full_character_model_derives_all_ten_chains`（tests/test_40_ik_graph_from_model.py:176）次序 H1（产品已有的读数）— 现在钉：`assertIn('constraints=10 links=47', proc.stdout)` — 理由与落点：constraints=10 links=47 是字面计数；该读推导出的条数与该模型的声明数两格判相等
- `test_41_fold_agrees_with_the_session.FoldDoesNotSolveTest.test_a_snapshot_takeover_never_reaches_a_solver`（tests/test_41_fold_agrees_with_the_session.py:532）次序 H1（产品已有的读数）— 现在钉：`assertIn('solves=0', takeover_lines[0])` — 理由与落点：solves=0 是字面计数；该读转移帧数格与求解次数格（没有转移就没有求解）判相等
- `test_50_lamb_witness.TheLambMotionIsReadTest.test_the_file_level_round_trip_refuses_and_names_the_missing_four_bytes`（tests/test_50_lamb_witness.py:413）次序 H1（产品已有的读数）— 现在钉：`assertIn('source_not_reproducible', text)` — 理由与落点：拒因前缀串 source_not_reproducible，读答案的 code 格
- `test_59_window_wiring.ActionListContractTest.test_the_menu_titles_and_the_key_widget_contract_are_untouched`（tests/test_59_window_wiring.py:347）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', self.proc.stdout)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_60_file_actions.ContractTest.test_the_smoke_test_contract_is_untouched`（tests/test_60_file_actions.py:656）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_61_outliner_and_properties.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_61_outliner_and_properties.py:922）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_62_viewport_timeline_binding.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_62_viewport_timeline_binding.py:828）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_62_viewport_timeline_binding.RealWindowUploadTest.test_the_uploads_follow_the_scrub_and_clear_on_new_project`（tests/test_62_viewport_timeline_binding.py:777）次序 H1（产品已有的读数）— 现在钉：`assertIn('[OK] gui viewport: requested=d3d11 backend=D3D11', blob)` — 理由与落点：钉住整行 [OK] gui viewport: requested=d3d11 backend=D3D11；该读那一行的 requested / backend 格
- `test_63_export_baked_vmd.ContractTest.test_the_smoke_test_contract_is_untouched`（tests/test_63_export_baked_vmd.py:610）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_64_window_input_parity.ContractTest.test_the_action_list_is_untouched`（tests/test_64_window_input_parity.py:647）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_64_window_input_parity.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_64_window_input_parity.py:639）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_64_window_input_parity.RealWindowPickTest.test_the_probe_is_green_and_it_is_a_real_window`（tests/test_64_window_input_parity.py:505）次序 H1（产品已有的读数）— 现在钉：`assertIn('[OK] gui viewport: requested=d3d11 backend=D3D11', self.blob)` — 理由与落点：钉住整行 [OK] gui viewport: …；该读 requested / backend 两格
- `test_65_physics_in_the_window.TheSwitchIsVisibleTest.test_the_view_item_is_named_and_checkable`（tests/test_65_physics_in_the_window.py:511）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', text_of(smoke))` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_66_viewport_navigation.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_66_viewport_navigation.py:812）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_66_viewport_navigation.RealWindowTest.test_the_real_window_python_entry_is_green_and_it_is_a_real_window`（tests/test_66_viewport_navigation.py:866）次序 H1（产品已有的读数）— 现在钉：`assertIn('[OK] gui viewport: requested=d3d11 backend=D3D11', self.blob)` — 理由与落点：钉住整行 [OK] gui viewport: …；读 requested / backend 两格
- `test_67_help_is_visible.ContractTest.test_the_key_widget_contract_is_untouched`（tests/test_67_help_is_visible.py:510）次序 H1（产品已有的读数）— 现在钉：`assertIn('key widgets=15/15', self.blob)` — 理由与落点：15/15 是字面计数：该读 found / expected 两格判相等
- `test_71_environment_boundary.ModuleBoundaryIsJudgedTest.test_a_module_that_leaves_a_key_behind_is_red_and_named_by_key_and_module`（tests/test_71_environment_boundary.py:140）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[RESULT] passed 1, failed 1', proc.stdout)` — 理由与落点：现在读 stdout 的 [RESULT] passed 1, failed 1；该读那一跑自己的读数文件里的计数
- `test_71_environment_boundary.ModuleBoundaryIsJudgedTest.test_a_module_that_puts_every_key_back_is_green`（tests/test_71_environment_boundary.py:176）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[RESULT] passed 2, failed 0, errored 0', proc.stdout)`; `assertNotIn('[FAIL] ', blob)` — 理由与落点：同上：读读数文件里的 passed/failed，不读这句话
- `test_77_non_finite_adjacent_holes.TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest.test_the_seam_really_put_a_non_finite_body_in_the_world`（tests/test_77_non_finite_adjacent_holes.py:90）次序 H1（产品已有的读数）— 现在钉：`assertIn('dynamic bodies=2', text)` — 理由与落点：dynamic bodies=2 是字面计数；该读世界里的刚体数与该模型声明的刚体数两格判相等
- `test_78_physics_fences.GuardTest.test_a_misspelled_injection_mode_is_refused_by_name`（tests/test_78_physics_fences.py:599）次序 H1（产品已有的读数）— 现在钉：`assertIn("--inject_substep 'bogus' is not one of: none | no-begin-frame | bad-range | bad-step-seconds", text)` — 理由与落点：整句 "--inject_substep 'bogus' is not one of: none / no-begin-frame / …"；该读声明表里 values 那一列
- `test_80_asset_policy.AssetPolicyTest.test_a_missing_miku_makes_every_arm_red_with_the_retrieval_path`（tests/test_80_asset_policy.py:135）次序 H1（产品已有的读数）— 现在钉：`assertNotIn('skipped', text.lower())` — 理由与落点：现在读 text.lower() 里没有 skipped 这个词；该读那一跑的读数里 skipped 那一格
- `test_83_operator_declarations.TheScriptFrontEndAsksTheOperator.test_a_refused_invoke_exits_two_and_produces_no_artefact_at_all`（tests/test_83_operator_declarations.py:103）次序 H1（产品已有的读数）— 现在钉：`assertIn('refusing', text_of(proc))` — 理由与落点：现在读文本里有 refusing 这个词；该读退出码 2 + 一个产物也没有
- `test_readings_report_writers.TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_it_names_how_many_it_saw_and_prints_no_verdict_when_it_cannot`（tests/test_readings_report_writers.py:491）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[INFO] no verdict printed: 2 reading(s)', proc.stdout)` — 理由与落点：现在读 [INFO] no verdict printed: 2 reading(s) 这句 stdout；该读入口自己的计数格/退出码
- `test_run_all_parallel.JobsArgumentTest.test_more_jobs_than_work_items_is_clamped_and_still_green`（tests/test_run_all_parallel.py:167）次序 H1（产品已有的读数）— 现在钉：`assertIn('jobs=2', proc.stdout)` — 理由与落点：jobs=2 是字面计数；该读请求的 -j 与读数里实际生效的 jobs 两格判相等
- `test_run_all_stale_guard.StaleBinaryGuardTest.test_allow_stale_binary_flag_lets_it_through_with_a_warning`（tests/test_run_all_stale_guard.py:182）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[WARN] stale binary', proc.stderr)`; `assertIn('[RESULT] passed 1, failed 0', proc.stdout)` — 理由与落点：现在读 [RESULT] passed 1, failed 0 这句 stdout；该读那一跑读数文件里的计数（[WARN] 那一半留着）
- `test_run_all_tiers.NotRunBucketsComeFromOneListTest.test_an_injected_tier_shows_up_in_all_three_places_after_the_full_tier`（tests/test_run_all_tiers.py:67）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[INFO] 1 more modules belong to the full tier (not collected this time): test_zzz_heavy; run them with: mise run test --tier full', listing.stdout)`; `assertIn('[INFO] 1 more modules belong to the fake tier (not collected this time): test_zzz_fake; run them with: mise run test --tier fake', listing.stdout)` — 理由与落点：两句完整的 [INFO] 句子（未收集模块清单）；该读 header 的 not-run 格
- `test_run_all_tiers.PatternWithoutThePySuffixRunsTheSameCasesTest.test_a_union_pattern_lists_every_named_module`（tests/test_run_all_tiers.py:391）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[INFO] 5 cases (tier=pattern; 2 modules)', proc.stdout)` — 理由与落点：整句 [INFO] 5 cases (tier=pattern; 2 modules)；该读 header 的 collected 格
- `test_run_all_tiers.PatternWithoutThePySuffixRunsTheSameCasesTest.test_the_suffixless_pattern_lists_exactly_the_same_thing`（tests/test_run_all_tiers.py:382）次序 H2（器械自报（读数文件里的格））— 现在钉：`assertIn('[INFO] 2 cases (tier=pattern; 1 modules)', without.stdout)` — 理由与落点：同上：collected 那一格

## 5. 附录：同一件坏事的多处来源

按锚的字面量聚合（同一句话 / 同一个格被几个模块各判一遍），供 07~15 收拢时照单子砍。

- `[FAIL]` — 34 个模块 / 54 条：test_01_cli、test_01_python_home、test_02_fixtures、test_02_python_embed、test_02_python_pin、test_03_inspect、test_04_eval、test_05_instance_transform…（共 34 个）
- `key widgets=15/15` — 14 个模块 / 15 条：test_06_portable_package、test_15_timeline、test_16_selection、test_18_keyframing_loop、test_34_session_camera、test_59_window_wiring、test_60_file_actions、test_61_outliner_and_properties…（共 14 个）
- `--model` — 6 个模块 / 9 条：test_07_export_abc、test_141_the_flag_matrix_of_the_plain_commands、test_14_viewport、test_15_timeline、test_88_viewport_entries、test_89_session_source_group
- `--op` — 6 个模块 / 9 条：test_16_selection、test_186_the_probe_takes_a_script、test_187_the_window_dialect_is_gone、test_59_window_wiring、test_64_window_input_parity、test_87_gui_entries
- `--shot` — 6 个模块 / 8 条：test_14_viewport、test_188_the_probe_is_the_python_entry、test_18_keyframing_loop、test_64_window_input_parity、test_88_viewport_entries、test_89_session_source_group
- `[OK]` — 6 个模块 / 9 条：test_01_cli、test_08_manifest、test_141_the_flag_matrix_of_the_plain_commands、test_14_viewport、test_23_report_flag_scope、test_27_invalid_params_exit_code
- `[STEP]` — 6 个模块 / 11 条：test_186_the_probe_takes_a_script、test_188_the_probe_is_the_python_entry、test_59_window_wiring、test_63_export_baked_vmd、test_65_physics_in_the_window、test_87_gui_entries
- `[WARN]` — 6 个模块 / 10 条：test_01_python_home、test_08_manifest、test_141_the_flag_matrix_of_the_plain_commands、test_77_probe_world_and_identity、test_run_all_result_file、test_run_all_stale_guard
- `--output` — 5 个模块 / 5 条：test_07_export_abc、test_152_one_command_one_png、test_23_report_flag_scope、test_28_gui_screenshot、test_89_session_source_group
- `--profile` — 5 个模块 / 6 条：test_08_manifest、test_13_gui_shell、test_141_the_flag_matrix_of_the_plain_commands、test_188_the_probe_is_the_python_entry、test_59_window_wiring
- `--script` — 4 个模块 / 6 条：test_186_the_probe_takes_a_script、test_59_window_wiring、test_64_window_input_parity、test_87_gui_entries
- `--substeps` — 4 个模块 / 6 条：test_13_gui_shell、test_141_the_flag_matrix_of_the_plain_commands、test_15_timeline、test_29_silent_flags
- `ValueError` — 4 个模块 / 6 条：test_27_invalid_params_exit_code、test_92_what_the_port_runs、test_98_mcp_can_act、test_flag_scope_sinks_into_operators
- `[FAIL] mmdm-mcp: refusing:` — 4 个模块 / 5 条：test_141_a_run_keeps_no_window、test_15_packaged_acceptance_extended、test_97_mcp_skeleton、test_98_mcp_can_act
- `[RESULT]` — 4 个模块 / 8 条：test_run_all_lock、test_run_all_parallel、test_run_all_stale_guard、test_run_all_tiers
- `gizmo_dump` — 4 个模块 / 5 条：test_01_cli、test_16_selection、test_18_keyframing_loop、test_33_write_back
- `session` — 4 个模块 / 4 条：test_129_one_name_two_paths、test_141_the_command_line_declares_its_answers、test_92_what_the_port_runs、test_92_window_follows_the_port
- `[OK] bake` — 3 个模块 / 3 条：test_06_bake、test_06_portable_package、test_141_the_flag_matrix_of_the_plain_commands

另外几组是同一句判法在两个模块里各写一遍，收拢时按后者走：

- `[OK] report --verify`：test_08_e2e 的空 cwd 臂与诱饵臂各一条（本表 77、78）。
- `--preroll expects <blend_steps>,<hold_steps>`：test_05_profile 与 test_75_preroll 各一条（本表 50、429）。
- `collapse.baseline:` / `collapse.takeover: frames=` / `collapse.selfcheck*`：test_08b、test_10、test_23、
  test_25、test_31、test_41、test_40 各自读同一批审计串（本表 109~113、278/280/281/285、318~322、342/344/351/353）。
- `collapse.source_not_reproducible` / `motion_edit.source_not_reproducible`：test_08b、test_10、test_23、
  test_32、test_36、test_50 六个模块各判一遍同一个拒因（本表 104/121/282/325/334/336/354）。
- `[RESULT] passed N, failed M`：test_71、test_run_all_parallel、test_run_all_stale_guard、test_run_all_tiers（本表 420/421/541）。

## 6. 复核结论

放行（用户原话：放行 + 1A 2A 3A）。三条各走 A：

- 2A：拒因前缀码那一族（`collapse.source_not_reproducible` / `motion_edit.source_not_reproducible` /
  `internal_ik.invalid_constraint` 这类）按本表判的换形执行；答案里没有 code / refusal 格时，
  只判退出码 + 拒绝存在。
- 3A：精确计数格那一族改判换形——解析 found / expected 两格判相等，不钉字面量；重复由第四刀收成一处。
  本版据此把 21 条从判留改判换形，名单在第 4 节开头。
- 1A：`test_131_the_old_face_is_deleted` 与 `test_187_the_window_dialect_is_gone` 整份删；
  本表在这两只模块里判留的 8 条（152、155、246~251）由票 03 逐条交代「现在由谁守」，
  或按换形第 4 步删掉并留一行说明。

本版最终计数：判删 76、判留 431、换形 53。判留的锚都落在产品面，判删的 45 条措辞都是整句英文或整行拼法。

## 7. 这份表是怎么量出来的（可重放）

四步，任意一台机器上可重算：

1. 用例全集：三份绿读数（`20261023T070108Z-fast-j6` / `20261023T071943Z-full-j6` /
   `20261023T070521Z-self-test-j6`）里每条 `kind=case` 记录的 `case` 字段取并集 -> 4135 条 / 268 模块。
2. file:line：对 `tests/test_*.py` 做 `ast` 走查，`Class.method` 与模块级 `test_*` 都收，记 `lineno`。
3. 断言抽字面量：`ast` 走查 `assert*`，`assertIn`/`assertEqual`/`assertNotEqual`/`assertNotIn`/
   `assertRegex`/`assertAlmostEqual`/`assertIs` 取前两个参数，其余取第一个；只留 `ast.Constant` 的字符串。
4. 分流：目标表达式匹配 `stdout|stderr|blob|text|help|usage|doc|txt|payload|raw|log|output|lines|read()|read_text`
   的进候选（741 条 / 153 模块）；字面量按 `--flag` / `[MARKER]` / snake_or_dotted / `name=value` /
   单 token 分流进本表（560 条），只剩散文的 181 条归 05。

中间件（ast 索引、断言表、判词表）不进提交，只在 `.dsh/` 下临时存在；上面四步足以重算第 1 节的所有计数。
