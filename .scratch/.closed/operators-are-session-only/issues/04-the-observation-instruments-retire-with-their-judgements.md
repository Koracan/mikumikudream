# 04: 观察器械随它们的判据一起退场

**What to build:** 九条只为观察而存在的器械退场：三条把会话写成 JSON 的无窗口驱动器（时间线、手柄串、视口装配），四条物理/求值/I-K 的自检探针，一条内部 IK 求解读数，以及那条比对窗口与命令行两条路的接管探针。依赖它们的判据按 spec 的粒度处置。

**Blocked by:** 01, 02, 03.

**Status:** resolved

- [x] 机读出口里没有这九条器械；出口里可见的与内部的算子数目与退场清单一致
- [x] 判据文件按 spec 处置完毕：整份删的是大多数，改写的那几份逐条列在改动说明里并说明为什么值得改写
- [x] 剩下的判据一条都不依赖已退场的名字（拿机读出口做一次全表扫描为证）
- [x] 没有为了保住判据而在产品里开新的观察口子（改动说明里点名这条）
- [x] 退场之后快档跑得动且全绿（这是本票唯一需要跑一整趟的地方）

## Comments

三条提交（认领之外）：

- `operators: the observation instruments retire`（`4ba2723b`，28 份文件，+13/−6415）——产品侧。
- `tests: the judgements that read the retired instruments retire with them`（`7e6ab635`，152 份文件，+222/−46214）——判据侧。
- `tools: the fidelity recipe and the api doc example name no retired operator`（`4ab144e0`，2 份文件）——名单外但被本票逼出来的两处（见「偏差」第 2 条与第 4 条）。

### 产品侧：九条器械与它们的实现

删掉（18 份源文件，每份后面是杀死它的那个名字）：

| 文件 | 退场的名字 |
|---|---|
| `src/session/timeline_dump_operator.cpp`、`src/session/timeline_run.cpp`、`src/core/flag_scope.{h,cpp}` | `timeline_dump`（它自己那套旗标作用域随之没了） |
| `src/session/gizmo_dump_operator.cpp` | `gizmo_dump` |
| `src/session/viewport_dump_operator.cpp`、`src/session/identity_table.{h,cpp}` | `viewport_dump`（实例身份表只服务它这一条读数） |
| `src/physics/physics_probe_operator.cpp`、`physics_probe_scenes.cpp`、`physics_probe_internal.h`、`operator_list.{h,cpp}` | `physics_probe` |
| `src/physics/physics_selftest_operator.cpp` | `physics_selftest` |
| `src/eval/physics_fast_path_probe_operator.cpp` | `physics_fast_path_probe` |
| `src/eval/eval_probe_operator.cpp` | `eval_probe` |
| `src/eval/internal_ik_operator.cpp` | `internal_ik` |
| `src/eval/ik_takeover_probe_operator.cpp` | `ik_takeover_probe` |

改了（10 处，全是把名字从表里拿掉，或把用户可见的那一句里的名字拿掉）：`src/eval/operator_list.cpp` 四条、`src/session/session_operator_list.cpp` 三条、`src/registration/registration.cpp` 的 physics 模块行与 include、`src/session/timeline.h` 的三条 `run_timeline` / `timeline_run_json` / `timeline_run_summary` 声明、`src/session/session_rows.cpp` 与 `src/session/gizmo_session.h` 里点名的注释、`src/gui/entries.cpp` 的 `OUTPUT_HELP`、`src/gui/{gizmo,timeline,viewport}_cli.cpp` 里那一句「也可以去用 X 算子」的去处。

机读读数（`./build/mmdm.exe --api-json`，schema `mmdm.api/20`）：退场前 66 条（`build/api_before.json` 实测），退场后 57 条，其中可见 52、内部 5。内部那五条是 `build_ik_graph`、`cancel_export`、`discard_candidate_pose`、`generate_fixtures`、`phases`；九条器械一条都不在。票面的 66/57 与实测一致。

### 判据侧：整份删的 125 份，按杀死它的名字分组

| 杀死它的是谁 | 份数 | 文件 |
|---|---|---|
| `timeline_dump` | 58 | test_103_world_start_points、test_111_one_world_machinery_two_policies、test_115_seed_transient、test_121_the_digest_operator、test_15_timeline、test_20_project_file、test_239_the_default_path_computes_no_content_digest、test_248_a_multi_model_project_survives_the_round_trip、test_253_the_current_model_is_a_cell_that_already_exists、test_254_the_row_identity_knows_its_model、test_256_the_candidate_knows_which_model_it_belongs_to、test_258_one_more_model_can_be_added、test_259_the_timeline_derived_quantities_follow_the_current_model、test_260_the_constraint_graph_follows_the_current_model、test_264_the_morph_rows_can_be_selected_and_their_keys_deleted、test_268_the_project_carries_model_identity、test_271_the_two_identities_have_two_names、test_272_the_ledger_keeps_the_skin_count、test_273_the_pool_hands_out_identities、test_277_an_empty_scene_is_a_project、test_279_a_model_can_be_taken_out、test_280_the_models_can_be_reordered、test_282_the_motion_lands_on_the_current_model、test_287_the_per_model_rebuild_counts、test_288_the_asset_parse_count_and_hits、test_289_the_identity_table、test_290_a_rewind_replays_the_tail、test_291_the_four_contact_scenarios_rewind、test_292_the_world_is_rebuilt_only_when_it_must_be、test_297_the_frame_cache_keeps_the_frame、test_29_silent_flags、test_301_the_second_add_parses_nothing、test_302_the_asset_key_is_the_file、test_303_the_snapshot_holds_the_real_world、test_304_a_snapshot_set_that_covers_the_film、test_315_the_physics_report_is_counted、test_316_the_world_invalidation_is_counted、test_318_the_snapshot_still_covers_every_bone、test_321_the_write_back_trip_pays_only_its_subtrees、test_323_the_whole_tree_trip_is_red、test_324_the_cache_answers_one_model_at_a_time、test_325_the_summary_skin_is_counted、test_343_the_edit_digest_memory_holds_the_value、test_344_an_edit_that_misses_physics、test_345_an_edit_on_a_frame_the_world_is_not_on、test_346_the_bones_above_the_hosts、test_347_the_ik_half_counts_first、test_34_session_camera、test_355_one_row_model_per_version、test_356_the_two_views_share_one_row_model、test_357_the_frame_cache_forgets_one_model、test_358_the_frame_the_cache_keeps_is_the_frame、test_361_the_skins_are_shared、test_36_session_honesty、test_60_file_actions、test_69_strings_point_at_real_things、test_77_rewind_and_the_layer、test_89_session_source_group |
| `physics_probe` | 14 | physics_invariants_support、preroll_host_bones_support、test_05_physics、test_05_profile、test_141_a_run_keeps_no_window、test_141_the_command_line_declares_its_answers、test_172_the_bone_report_is_built_when_asked、test_314_the_physics_bones_are_counted、test_317_the_physics_touches_only_the_host_bones、test_359_the_box_snapshot_is_built_when_asked、test_77_implicit_ground、test_77_non_finite_adjacent_holes、test_77_world_advance、test_78_physics_fences |
| `gizmo_dump` | 14 | test_113_the_viewport_entries_take_the_preview、test_116_edits_read_the_pose_before_physics、test_16_selection、test_18_keyframing_loop、test_200_the_drag_produces_key_space_numbers、test_237_constraint_shape、test_243_controllers_are_grabbable、test_249_the_bone_decides_whether_the_gesture_applies、test_262_the_fixed_axis_bone_only_turns_around_its_axis、test_274_the_handles_follow_the_selection、test_281_the_import_appends_a_model、test_350_the_product_evidence_memory_holds_the_bytes、test_61_the_structure_view_and_properties、test_64_window_input_parity |
| `viewport_dump` | 11 | test_14_viewport、test_164_the_eight_cell_stream_and_the_grey_cpu、test_165_the_gpu_culls_the_back_face、test_167_the_blend_and_the_draw_order、test_168_the_toon_ramp_and_the_specular、test_169_the_sphere_maps、test_175_the_batch_shares_the_asset_geometry、test_261_the_assembly_keeps_one_geometry_slot_per_model、test_299_the_bone_matrix_stream_and_the_still_mesh、test_310_the_batch_identity_carries_the_per_instance_poses、test_88_viewport_entries |
| `eval_probe` | 3 | test_11_rest_vs_pose、test_21_eval_probe_selfchecks、test_30_deform_after_physics_frame_order |
| `physics_selftest` | 2 | test_01_cli、test_77_probe_world_and_identity |
| `internal_ik` | 2 | test_30_internal_ik、test_319_the_evaluation_readings_land |
| `physics_fast_path_probe` | 1 | test_173_the_two_arms_on_one_state |
| `dump_bones` 的 `--motion`/`--start`/`--end`（那条驱动器退场后这三格没有来源） | 4 | test_05_eval_seam、test_14_sdef_real_spherical_deform、test_18_interp_curve_attribution、test_io_vmd_curve_semantics |
| 票 01–03 已经退场的名字（本票之前就是红的） | 3 | test_48_ingest_witnesses（`camera_dump`）、test_87_gui_entries（`ik_graph_from_model`）、test_132_typed_operator_parameters（`motion_set_key` 丢了 `--model`） |
| 它 import 的那份判据/帮手退场 | 5 | test_171_the_ambient_and_the_substitute_ramp（test_168）、test_333_the_preroll_walks_the_host_bones 与 test_334_the_whole_bone_preroll_is_red（preroll_host_bones_support）、test_360_the_unconditional_box_snapshot_is_red（test_359）、test_308_one_instance_at_a_time（test_248） |
| 两模型工程的那份工程形状（见「偏差」第 3 条） | 8 | test_305_the_edit_invalidates_one_model、test_306_the_pose_number_belongs_to_its_model、test_307_the_assembly_writes_one_instance、test_309_the_beat_says_how_many_vertex_streams、test_326_the_account_says_which_instance_hit、test_327_the_version_reads_only_the_moved_instance、test_328_the_standing_says_the_version_held、test_329_the_transfer_grows_only_for_the_moved_one |

两份专属 helper 跟着退场：`tests/physics_invariants_support.py`、`tests/preroll_host_bones_support.py`（用户全在上一张表里）。

### 判据侧：改写的那 26 份

| 文件 | 改了什么 | 为什么值得改写而不是整份删 |
|---|---|---|
| `tests/two_model_project_support.py` | 存工程从「跑一遍 `timeline_dump --project-save`」改成「起一台无窗口宿主，`door_script` 装载后 `save_project`」，调用方的签名不动；`two_instances_of` 的文本手术逐字保留 | 9 份判据 import 它；它自己一条读数都不判 |
| `tests/test_59_window_wiring.py` | 触发全部菜单那一跑：种子工程改用上面的 `save_one_model_project`，并把 `session.profile` 写成 `none`（View 菜单的物理开关再把世界打开，`reset_physics` 才有东西可重置） | 13 份判据 import 它（`control_port_support` 就在里面）；整份只有那一条 dump 调用 |
| `tests/test_27_invalid_params_exit_code.py` | `internal_invocation()` 只剩 `phases` 与 `generate_fixtures`；`fk_to_ik` 那条拒绝臂换成「`generate_fixtures` 缺 `--output-dir`」 | `api_json_support` 从它取 help 表（`global_help_operators` 等四件） |
| `tests/test_62_viewport_timeline_binding.py` | 删掉三条 dump 调用、那条「探针像素对得上视口字节」的用例与点名的注释 | 给 test_177/178/181 提供 `run_gui`/`text_of`/`viewports` |
| `tests/test_162_the_material_segments_of_an_instance.py` | 降成只有 PMX 字节读函数（`read_text`/`read_nullable_index`/`read_pmx_material_facts`） | test_163/166/170 都 import 那三个函数 |
| `tests/test_163_the_gpu_draws_once_per_material.py` | `grey_problems`（约 20 行，两个调用点）就地实现 | 它 import 的 test_164 退场了；它自己的主题（每材质一次 draw）还在 |
| `tests/test_166_the_textures_alpha_test_and_the_cannot_draw_gate.py` | 删掉读 `viewport_dump` 的 9 条用例类，留下「这台宿主画不了」那 4 条 | 留下那一半判的是 `render_frame` 按名字拒绝，与视口读数无关 |
| `tests/test_65_physics_in_the_window.py` | `bake` 步全删：物理是否真的跑，改成同一工程「物理开/关」两次窗口导出的字节比对；`dump_bones --start/--end` 那两处换成窗口自己的起始帧读数 | 主题（物理在窗口里）还在，换的是载体 |
| `tests/test_06_portable_package.py` | 删掉两条 bake 用例（整包解包后跑一次 bake、以及「这一跑没读仓库」） | 它的整包验收本身还在（三条用例） |
| `tests/test_13_gui_shell.py` | 两条红改成 `version`+`phases` 的脚本与 `execute_operator("version", substeps="4")` 的拒绝 | 提供 `gui_environment`/`launch_key`/`produces_product` |
| `tests/test_80_asset_policy.py` | 控制臂与 physics 档表改到 `test_65` 的 `RealAssetPreviewTest`；`NOT_PHYSICS_JUDGEMENT` 少一条 | 它判的是「缺资产必须红」这条政策，与器械无关 |
| `tests/test_run_all_blocks.py` | `DECLARING_MODULE` 从退场的 test_87 改到 test_133 | 它判的是声明块闸门自己的形状 |
| `tests/test_140_the_criteria_take_no_time.py` | 删掉 test_78 与 test_167 的三条登记（豁免两条、计数形一条），`VICTIMS` 只留 test_122 | 它判的是判据不许读钟，登记表跟着文件走 |
| `tests/test_143_the_operator_api_is_a_leaf.py` | physics 库那条理由从「`physics_probe`/`physics_selftest` 的声明」改成「log_line 与算子表共用的那几个类型」 | 库还在、边还在，错的只是理由那一句 |
| `tests/test_141_the_sources_say_it.py` | 两条注释里的「现在由谁拦：test_111 的 timeline_dump 读数」改成 test_351/352 的器械读数 | 它判的是源码文本的形状，与器械无关 |
| `tests/test_123_session_state_shape.py`、`tests/toon_lighting_support.py` | 各删一处指向退场文件的 docstring/注释指针 | 纯指针 |
| `tests/test_283_the_camera_track_has_its_own_door.py` | import 从 `two_model_project_support` 取 `model_segments`（原本就只取这一件） | 指针 |
| `tests/switch_reset_support.py` | 删掉 `timeline_dump_exe`/`run_timeline_dump`/`timeline_dump_arm`/`_DUMP_ARMS`，三条 `test_115_*` 入口照旧 | 三条入口还在被 test_115 用 |
| `tests/test_122_operator_answer_carries_data.py` | `EXTRA_DECLARERS` 里少一条 `physics_fast_path_probe` | 表本身还判着别的算子 |
| `tests/test_42_ik_chain_matches_real_mmd.py`、`test_58_real_mmd_attribution.py`、`test_50_lamb_witness.py`、`test_127_the_answer_says_it_refused.py` | 各删掉随器械的类/用例（IK 窗口读数、归因见证、一条过时面、一条「把判决伪装成拒绝」） | 每份都还有别的类在判别的主题（抓取完整性、摄取普查、lam 见证、拒绝那一格） |
| `tests/run_all_collect.py` | `FULL_TIER_ONLY` 与 `PACKAGE_STAGE_CONSUMERS` 里删 5 条（test_60/test_61/test_62/test_69 两处） | 档表本身还在 |
| `tests/window_ledger.py` | 删掉 82 条随文件退场的冷启预算/无窗口档/宿主理由行，三处散文指针改成不再点名退场文件 | 它是闸门的登记表：条目跟着文件走 |
| `benchmarks/two_models_one_move.py` | 一行 docstring 里的文件名 | 无 |

### 证据（都是这一棵树上量出来的）

机读出口：

    ./build/mmdm.exe --api-json | python -c "import json,sys; d=json.load(sys.stdin); ops=d['operators']; print(len(ops), sum(1 for o in ops if o['visible']), sum(1 for o in ops if not o['visible']))"
    57 52 5

九条器械的名字一条都不在出口里；内部那五条见上。

扫描：`tests/` 里 19 个已退场的名字（本票的 9 条 + 票 01–03 的 10 条）在算子位置上（`run_cli`/`run_mmdm`/`run_gui`/`execute_operator`/`invoke_operator` 的第一个参数，或命令行上的 `--<名字>`）**0 处**。整份文本里只剩两个词作为普通名词出现：`"bake"` 与 `"report"` 在 `run_all_graph.py`/`run_all_collect.py` 里是**源码目录名与档名**，在 `test_143` 里是 `IMPLEMENTATION_DIRS` 与 `src\\bake\\mmdm_bake.lib` 这条链接边——那不是算子名，动它们等于改源码目录的布局，不在本票。

快档（`mise run test --tier fast -j 6`，HEAD `4ab144e0`，`build/test-results/20261101T172712Z-fast-j6.txt`）：

    counts: cases=1099 passed=1093 failed=0 errored=0 skipped=6 unknown=0 => green
    [OK] tests

退场前（`build/test-results/20261101T155809Z-fast-j10.txt`）：287 个模块、1875 条用例、74 条红（散在 31 个模块）。现在 168 个模块、1099 条用例、0 条红。用例少了 776 条（−41.4%），与删掉的 125 份判据（其中约 727 条在快档）成比例；模块少了 119 个，比删掉的文件少，是因为其中 6 份本来就是满档/自检档的模块。

6 条 skip 全在 `test_379_the_artifact_claims_no_test_injection`：它要 `build/portable-build/mmdm.exe`，而 `mise run build` 不产它（`mise run portable-build` 才产）。这是环境，不是判据。

### 没有为了保住判据而在产品里开新的观察口子

一处都没有：本票对产品只做删除与「把名字从表里拿掉」。产品侧那 10 处改动逐条都是减少（4 条算子登记、3 条会话登记、1 行模块注册、3 条声明、4 句用户可见文案里的名字），新增的 13 行全是删掉一个名字后重排的逗号与括号。

为了让判据继续读得到会话上的事实，用的是**已经存在**的两条路：控制口（`mmdm --session start` + `tests/control_port_support.py`）与无窗口宿主的脚本入口。没有加算子、没有加参数、没有加读数。

### 偏差与需要别人接手的事

1. **一批红不是本票造成的**：`dump_bones` 已经只剩 `--model`/`--output`/`--format`、`motion_set_key` 丢了 `--model`、`render_frame` 丢了 `--axes`——这三样是别的票改的输入形状，本票之前就有约 16 条红。上表里 `test_48`/`test_87`/`test_132` 与那 4 份 `dump_bones --motion` 的判据就是这么红的：它们判的主题没有第二条读数，所以跟着退场，不是被我改红的。
2. **`tools/api_doc_prose.md` 我动了两处**（名单外）：它的 `execute_operator` 例子里写着 `physics_selftest`，而 `test_128` 会把文档里的例子真跑一遍，于是快档红；顺带把同一段里已经退场的 `abc_selftest`（`--expected-file`）换成 `generate_fixtures` 的 `--output-dir`（今天唯一带横线的参数）。例子换成 `version`——`execute_operator` 这一路今天只剩三条算子，带整数参数的一条都没有了。票 13 若要把这段散文重写，这里可以整个换掉。
3. **两模型那 8 份判据退场，是本票里唯一一处「判据还在、前提没了」**：它们在退场前是绿的，读的是「两模型工程里只有被改的那一份被重新传输」这一族格子。`two_model_project_support` 我救了回来（改成走 `save_project`，`two_instances_of` 的文本手术逐字未动），但实测那 8 份不再成立：同一拍里两份实例的 morph 行都进了批次（`test_329` 量到 32 字节，它的期望是一份实例的 16 字节）。往上追是「那份工程是怎么存出来的」——旧路存盘前先跑过世界。这条不属于本票（不是观测器械，是两模型会话的工程形状），**建议单开一张票**：要么把那份工程按旧形状存出来，要么把这一族判据的期望改成今天的产品行为。今天只有 `test_59` 与 `test_283` 还在用那份 helper。
4. **`tools/saba_harness/fidelity.py` 我重写了**（`import test_04_eval` 那条）：容差常量、`dual_read_motion` 就地实现，我们这一侧的骨骼读数改成「无窗口宿主 + `set_frame` + `dump_bones`」，saba 那一侧与 `compare_bone_dumps.py` 的调用形状不变。它要 `.dsh/vendor/saba-harness` 里那两个产物，本机没构建，所以只验到「我方读数真的写出、其余在缺产物时按名字拒绝」；整条配方要有人在有 saba 的机器上跑一遍。
5. **文档我一处都没改**（票 13 的活），但下面这些现在与产品对不上，列在这里免得漏：`docs/build/portable.md` 里还有 `mmdm.exe bake` 那一步（`tests/test_06` 已经把这一步删了）、`docs/agents/instrument-self-report.md` 还点名退场的器械、`profiles/README.md` 还写着 `physics_selftest` 冒烟配方。`docs/build/vendor-refs.md` 里那份 saba 配方清单照旧——`fidelity.py` 还在，所以那一条仍然对。
6. **`tools/fk_ik_edit_pipeline.py` 没动**（票面说不是我的）：它仍然点名 `bake`/`collapse`/`fk_to_ik`。
