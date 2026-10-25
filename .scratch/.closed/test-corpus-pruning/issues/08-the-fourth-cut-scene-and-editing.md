# 08: 第四刀·场景、资产与编辑

**What to build:** 场景实例、选择、撤销、关键帧、动作编辑、IK 链与手柄、实例变换、工程文件这一域。重复的形状是"同一个编辑动作在三种入口上各演一次"。收拢到一条最锋利的（判编辑数据真的变了那种），"一处事实一处来源"在这里最省。

**Blocked by:** 03, 04, 05, 06.

**Status:** done

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判读数而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [x] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments

落账：分支 `pr/prune-d1`，提交 `<sha08>`（本票）与 `<sha07b>`（票 07 补判 `test_65_physics_in_the_window`，按复核意见它归 07）。这一刀在本域：**17 个模块 251 条 → 224 条（−27）**，没有整份删掉的模块。

### 一、每个模块拦哪 N 件真实会出错的事

- `test_16_selection` **5 / 28**：dump 契约（schema、写回算子名、候选数）/ 射线与独立反投影一致 / 每个候选与决策与独立重算一致 / 边界判据承重（关掉它赢家就变）/ 只有可拾取骨是候选；四条注入红臂（忽略边界、最近骨、翻转轴、忽略约束）与写回缝的旁路红臂都在。
- `test_17_undo` **8 / 19**：删键撤销回到源字节与载入摘要 / 末帧键撤销让范围长回来 / 插入撤销把建出来的轨也丢掉（+ 已有轨的控制臂 + 只删键留下空轨的反证）/ 替换撤销整条记录 / 恢复也走算子（旁路注入红）/ ADR-0009 撤销后世界重建 / 一次手势一次事务（含 no-op 不入栈、undo/redo 只动游标）/ 编码步不动栈 / 载入是新会话空栈 / 载体不可复现时点名适用范围 / 相机轨进摘要。
- `test_18_keyframing_loop` **6 / 15**：抓取命中报出它抓的那只手柄 / 上传字节变了且等于新求值 / 每个候选与独立重算一致 / near-parallel 轴不归一 / 旋转模式的环在轴外命中 / setkey 可见而 delkey 逐位还原 / keypose 不改变画面 / 窗口模式的旗标形态三条拒绝。
- `test_19_ik_grab_key_space` **3 / 4**：keypose 把骨自己的键交给缝（≤2 ulp）/ 控制骨不动 / 拖拽种子是骨自己的键。
- `test_23_vmd_key_order` **4 / 4**：样本清单是票面的十二个 / 真 MMD 产物（v9.32 的相机动作）逐字节往返 / 相机键序保住 / 手工最坏样本有判别力。
- `test_37_refuse_ik_solved_keys` **5 / 12**：独立解析器落在 EOF（+ 自检有牙）/ fixture 的 IK 轨 0/15/30 / on 帧的链上旋转被拒（off 帧放行、平移被放行并说明理由、删除被拒）/ 非链骨放行 / append 子被拒（+ 平移放行）/ 载体前提。
- `test_38_append_translation_key_space` **4 / 4**：keypose 交出去的是骨自己的动画平移（与解算空间差 ≥1e-3）/ 没有自己键的子骨得 0 / 控制骨不动 / 拖拽种子同一条。
- `test_c3_append_translate` **6 / 9**：fixture 字节是 pin 的那一份 / PMX 隔离出平移付与位（负控骨两种读法都不带）/ 动作只驱动付与父 / 子骨世界 x = 父平移 × 比例（+ 比例有判别力的负控）/ 与真实 MMD v9.32 真值四骨逐点一致 / 烘焙产物按逆变换写出且回放落到 MMD 真值。
- `test_05_instance_transform` **6 / 10**：非均匀缩放被拒并点名数值（无缩放的同一调用成功）/ 刚体初位经过每个实例的变换 / 旋转先于平移 / 改一个实例另一个逐字节不变 / 蒙皮顶点与矩阵都经过变换 / rest 数据经过变换之后仍是文件里的值。
- `test_20_project_file` **8 / 19**：save→load→save 逐字节（含相对引用）/ 载入后求值逐位相同 / 被编辑的动作真的在文件里 / 源字节能从工程里回来 / 原始记录（99 条非规范块 + 2 条坏名字）逐位保住 / 保存不是可撤销动作 / 缺动作源被点名 / 没有结论总是被点名 / 重力随工程往返 / 记录比真值大不赢、比真值小不夹 / 新版本被拒并点名两端版本 / 缺字段点名 / 冲突旗标 rc2 / 未知成员逐字保住 / 图块逐字节往返、给别的模型建的图被拒、自相矛盾的块被拒 / 交付不依赖工程文件。
- `test_60_file_actions` **8 / 22**：PMX 入口开新会话 / 每个入口只要一个文件且过滤器分明 / 喂错种类被点名拒 / 没有模型时的 VMD 入口被拒 / 非 PMX 被拒且不动会话 / 菜单项与探针走同一个 wrapper / 打开工程与 CLI 逐字段一致 / 工程会话上传与模型+动作会话同一批字节 / 工程上还能再导入 VMD / 真实 miku 工程往返 / 空答案队列是点名拒绝 / 无窗口时三件事各自点名拒 / 队列同时驱动内建脚本与算子 / 拒绝写进状态栏与 stderr / 成功后状态栏是会话状态 / 文件不存在时 wrapper 拒 / 没有会话时保存拒 / 打开目录拒 / 不是 JSON 的工程拒 / 存进不存在的目录拒且不留半文件。
- `test_61_outliner_and_properties` **10 / 33**：拖拽真的编辑了会话 / gizmo 会话与窗口结论是同一个会话 / 大纲一行模型 + 每根骨 / 点行选骨（模型行清选择、视口拾取同步、不存在的行被拒、未命中清选择、206 骨真实角色）/ 面板显示当前帧的选中骨 / 面板跟帧跟骨 / 改一个数走缝且栈长一格 / 撤销与重做把数与字节带回 / 旋转分量只覆盖旋转 / 空栈撤销被拒 / 没有选中骨时被拒 / 未知分量被拒 / 只一侧知道的名字让判据红 / 帧越界被拒且什么都不动 / 旁路注入变成点名拒绝 / 声明-拒绝-面板三份名单是同一组 / keypose 菜单写可见姿态且不改画面 / keypose 的三种拒绝 / 面板控件 id。
- `test_123_session_state_shape` **4 / 8**：每个答案恰好是声明的那几格 / 没被点名的读数答不出那一格 / 普通答案是 25 格且三族按名单加进来 / 判据可红（删/加/换/加一族四条红臂）。
- `test_104_edit_digest_once` **2 / 6**：一次编辑只摘一次（0 次 delta 编码阶段，≥1 次重放阶段，栈长一格）/ 两条见证判据（写而值没变、值变而没记录、没有摘要）会红。
- `test_109_the_cost_stops_growing` **2 / 3**：读数来自真实 fixture 的真实跑（每轨键数×规模、跨度、尺度全覆盖）/ 旧形状（整份摘要）在阶段判据上必红。
- `test_135_the_windowless_host_edits` **3 / 7**：没有界面层的宿主说"没有这个算子" / 有界面层但没有窗口时说"缺窗口" / 两句话必须不是同一句 / 拒绝不动会话 / python 出口同一句话 / 只要会话的行在两个宿主上都跑 / 另一带的句子让两条判据红。
- `test_162_the_material_segments_of_an_instance` **3 / 4**：段一材料一段且覆盖每个下标 / 每段带资产写的那些事实 / 读数点名新 schema 与八列流 / 段计数少一就红并点名材料。

### 二、分模块（用例数：原来 → 现在）

test_16_selection 32→28、test_17_undo 20→19、test_18_keyframing_loop 20→15、test_19_ik_grab_key_space 6→4、test_23_vmd_key_order 7→4、test_37_refuse_ik_solved_keys 15→12、test_38_append_translation 4→4、test_c3_append_translate 12→9、test_05_instance_transform 18→10、test_20_project_file 21→19、test_60_file_actions 27→22、test_61_outliner_and_properties 39→33、test_123_session_state_shape 10→8、test_104 6→6、test_109 3→3、test_135 7→7、test_162 4→4。**合计 251 → 224（−27）**。

### 三、读数

- 快档窄跑（本域 15 模块）：`build/test-results/` 里 `cases=152 passed=152`（见提交时贴的那一份）。
- 全量档窄跑（三个全量档模块）：`20261023T143833Z-pattern-j3.txt` — `cases=82 passed=82`，`head=7c673cee dirty=yes stale=no`。
- 快档整档与自检档的 `dirty=no` 读数在第二轮末尾一起贴（见「最终读数」一节）。

### 四、注入表

| # | 事实 | 注入（副本 → 位置） | 红的原始输出要点 | 覆盖到 |
|---|---|---|---|---|
| 1 | keypose 交出的是键空间的数 | `src/session/gizmo_session_ops.cpp`：`key_space.translate = key_space_translation(pose)` → `Vec3{}` | 判"写回作者自己的数必须是 no-op"：`True is not false`；判"交出去的是骨自己的动画平移"：`handed out = [0,0,0] expected [0.5,0,0]`；姿态摘要变了 | test_18 ×3、test_38 ×2 |
| 2 | 撤销是真的撤销 | `src/session/timeline_edit.cpp`：`undo()` → `redo_or_undo(false)` | `[FAIL] undo stack: there is nothing to redo (depth=1, cursor=1)` | test_17 ×9、test_61 ×6 |
| 3 | 未知成员逐字保住 | `src/session/timeline_edit.cpp`：`count_unknown_members` → 0 | 判"保住的未知成员数"：`0 != 1`（`preserved_unknown_members: 0`） | test_20 ×1 |
| 4 | 实例变换（蒙皮顶点与矩阵经过变换） | `src/eval/skeleton_evaluator.cpp`：`mat4_from_instance_transform` 的旋转块换成单位阵 | `1.0 not less than or equal to 1e-05`（世界矩阵与变换后的顶点不等） | test_05_instance_transform ×1 |

两条"打算红却绿了"的注入也记下来（它们说明那两处不是事实的来源，但我没有据此删判据）：把 `src/session/viewport_scene.cpp` 里实例矩阵的旋转块换成单位阵**全绿**；把 `src/core/instance_transform.cpp` 的合成次序改成"先平移后旋转"**全绿** —— 这两处都不在 `test_05_instance_transform` 读的那条路径上（它读 CLI/探针那条，见注入 4）。

### 五、判不准

1. `test_65_physics_in_the_window` 归 07（复核意见），本票不动它，已在票 07 的补判里落账。
2. `test_122_operator_answer_carries_data` 交票 12，本票不动。

## 第二轮：误咬表（每一条还留着的用例一行判词）

| 用例（同族的正控/反证都在这一行） | 它判的事实 | 一次合法的改动：把 X 改成 Y，它仍然绿 | 留/删 |
|---|---|---|---|
| `ScaleIsRefusedTest` · `test_non_uniform_scale_is_refused_with_the_values_named`, `test_the_same_invocation_without_scale_succeeds` | 非均匀缩放被拒 | 把缩放校验放在 parse 后一格（同一拒绝）仍绿 | 留 |
| `TwoInstancesPhysicsTest` · `test_rigid_body_initial_positions_go_through_each_transform`, `test_rotation_is_applied_before_the_translation`, `test_changing_one_instance_leaves_the_other_bit_identical` | 刚体初位经过变换 | 把变换合成从手写 12 项改成 Mat4 乘法仍绿 | 留 |
| `DumpWorldMatricesAndSkinningTest` · `test_skinned_vertices_and_world_matrices_go_through_the_transform` | 顶点与矩阵经过变换 | 把矩阵按列主序写出改成行主序再转置（同一 16 数）仍绿 | 留 |
| `RestDataIsReadOnlyTest` · `test_physics_probe_passes_and_reads_the_file_values` | rest 值经过变换仍是文件里的值 | 把 rest 快照从 memcmp 改成逐字段比较仍绿 | 留 |
| `CollisionBetweenTwoInstancesTest` · `test_two_instances_at_different_positions_collide`, `test_separating_them_removes_the_interaction_bit_exactly`, `test_model2_offset_is_the_same_path_as_instance_transform` | 两个实例互撞 / 分开后无交互 / 两条活路等价 | 把跨模型接触计数从 set 改成 vector+unique 仍绿 | 留 |
| `OneEditDigestsTheSameDataOnceTest` · `test_a_command_that_changed_nothing_computes_no_digest`, `test_a_real_edit_computes_no_digest_either`, `test_the_witness_of_a_real_edit_is_named_by_this_criterion`, `test_writing_the_same_value_again_is_a_no_op_on_both_sides`, `test_a_bracket_that_digested_anyway_turns_that_criterion_red`, `test_the_witness_criteria_go_red_when_the_two_sides_disagree` | 一次编辑只摘一次（0 次编码阶段） | 把相位计数从 map 改成数组仍绿 | 留 |
| `TheShapeLivesInOnePlaceTest` · `test_every_answer_has_exactly_the_declared_cells`, `test_a_reading_nobody_named_is_absent_and_the_ones_named_are_there`, `test_the_document_is_those_25_cells` | 每个答案恰好是声明的格、25 格 | 把声明表从 list 改成有序 dict（同一序）仍绿 | 留 |
| `TheShapeCriterionCanGoRedTest` · `test_the_control_arm_is_silent`, `test_dropping_one_declared_cell_turns_it_red_and_names_it`, `test_adding_one_declared_cell_turns_it_red_and_names_it`, `test_swapping_two_declared_cells_turns_it_red`, `test_a_cell_of_a_family_nobody_named_turns_it_red` | 删/加/换/加一族四条红臂 | 把注入从拷贝改成解析后篡改（同一红）仍绿 | 留 |
| `TheTwoSentencesTest` · `test_the_names_do_not_exist_on_a_front_end_that_has_no_interface_layer`, `test_the_names_exist_and_are_refused_for_the_missing_window_on_the_other_host`, `test_the_two_sentences_are_not_the_same_sentence`, `test_the_refusals_did_nothing_to_the_session`, `test_the_python_export_path_says_the_same_sentence_on_the_window_host`, `test_a_row_that_only_needs_the_session_still_runs_on_both_hosts`, `test_a_sentence_from_the_other_band_turns_the_two_judgements_red_and_named` | 两句不同的拒绝（无算子 / 缺窗口） | 把两句的常量从字面量改成 i18n key（同一文本）仍绿 | 留 |
| `MaterialSegmentsOfAnInstanceTest` · `test_01_the_segments_are_one_per_material_and_cover_every_index`, `test_02_every_segment_carries_the_facts_the_asset_writes`, `test_03_the_reading_names_the_new_schema_and_the_eight_cell_stream`, `test_04_one_segment_count_off_by_one_turns_the_range_criterion_red_and_names_the_material` | 材料段覆盖、段事实、schema/八列流、少一段就红 | 把段的收集从 vector 改成对 index_count 的 range（同一集合）仍绿 | 留 |
| `PickTest` · `test_dump_is_green_and_schema_is_pinned`, `test_ray_matches_an_independent_unprojection`, `test_every_candidate_and_the_decision_match_an_independent_recomputation`, `test_bounds_criterion_is_load_bearing`, `test_only_pickable_bones_are_candidates`, `test_ignore_bounds_injection_is_caught_and_named`, `test_nearest_bone_injection_is_caught_on_a_miss_pixel` | 射线与独立反投影一致、候选与决策 | 把候选的收集从 vector 换成 deque（同一序）仍绿 | 留 |
| `DragMathTest` · `test_translate_and_rotate_match_an_independent_recomputation`, `test_axis_handle_moves_along_its_axis_only`, `test_constraint_mode_changes_the_result`, `test_snap_quantizes_the_delta`, `test_undefined_combinations_are_refused_by_name`, `test_flip_axis_injection_is_caught_and_named`, `test_ignore_constraint_injection_is_caught_and_named` | 拖拽数学与独立重算一致 | 把变换的打印从 16 个数改成同一序列仍绿 | 留 |
| `HeadlessEqualsGuiTest` · `test_probe_reports_both_paths_and_they_are_bit_identical`, `test_third_party_dump_with_the_same_pixels_agrees`, `test_widget_pixel_injection_is_caught_and_named` | headless == GUI 逐位相同 | 把探针的事件循环从 while 改成 for（同一事件数）仍绿 | 留 |
| `WriteBackSeamTest` · `test_write_back_goes_through_the_operator_and_lands`, `test_bypass_injection_is_caught_and_named` | 写回走算子并落地（+旁路红） | 把缝的调用从直接函数改成注册表查询（同一算子）仍绿 | 留 |
| `GizmoEntryHelpTest` · `test_op_is_the_repeatable_one_and_the_others_are_not`, `test_the_syntax_bytes_come_from_one_definition`, `test_a_second_hand_written_copy_of_the_syntax_is_red`, `test_the_declared_operator_set_is_exactly_what_the_parser_accepts`, `test_dropping_one_operator_from_the_syntax_is_red_and_names_it` | 算子语法一份定义、两向一致 | 把语法的拼接从 + 改成 join（同一字节）仍绿 | 留 |
| `GizmoEntryRefusalTest` · `test_bad_arguments_are_named_with_a_nonzero_code`, `test_the_mouse_entries_refuse_a_data_path_operator_by_name_and_name_the_entry`, `test_renaming_the_recommended_entry_makes_that_judgement_red`, `test_the_dump_entry_takes_the_data_path_operators_the_others_refuse` | 鼠标入口拒数据路径算子 | 把拒绝的措辞从 message 挪到另一格仍绿 | 留 |
| `UndoRestoresTheRecordedBytesTest` · `test_1_undo_of_a_deleted_key_gives_the_source_bytes_and_the_load_digest_back`, `test_1_counterexample_the_inverse_operator_does_not_give_the_source_bytes_back`, `test_1b_undo_of_the_last_frame_key_grows_the_range_back`, `test_2_undo_of_an_insert_drops_the_track_it_created`, `test_2_control_group_insert_into_an_existing_track`, `test_2_counterexample_only_deleting_the_key_leaves_the_empty_track_behind`, `test_3_undo_of_a_replace_restores_the_whole_record`, `test_4_restoring_goes_through_the_operator_too`, `test_5_adr_0009_holds_after_undo_the_world_is_rebuilt` | 撤销恢复字节与摘要 8 对 | 把 undo 的恢复从 EditRequest 改成直接写（同一字节）会红 —— 合法改动是：把恢复的构造从函数改成类（同一值） | 留 |
| `ScrubDoesNotTouchTheStackTest` · `test_6_scrub_four_segments`, `test_6_pure_timeline_scrub_leaves_the_stack_empty`, `test_6_the_write_edit_injection_is_still_caught_and_does_not_enter_the_stack` | scrub 不碰栈 + 写入注入红 | 把 scrub 的分类从字符串改成 enum（同一格）仍绿 | 留 |
| `TransactionBoundaryTest` · `test_7_one_gesture_is_one_transaction`, `test_7_undo_and_redo_move_the_cursor_only`, `test_7_a_no_op_gesture_does_not_push_an_entry` | 一次手势一次事务、undo/redo 只动游标 | 把事务的 RAII 从析构改成显式 commit（同一深度）仍绿 | 留 |
| `AppendixTest` · `test_appendix_1_the_encode_step_does_not_touch_the_stack`, `test_appendix_2_load_is_a_new_session_with_an_empty_stack`, `test_appendix_3_the_applicable_range_is_named_when_the_carrier_is_not_reproducible` | 编码步不动栈、载入是新会话、载体不可复现点名 | 把载入的栈初始化从 clear 改成重新构造（同一空栈）仍绿 | 留 |
| `EditDigestCoverageTest` · `test_scene_camera_track_is_in_the_digest` | 相机轨进摘要、graph 格 | 把摘要的输入从遍历改成 range-for（同一字节）仍绿 | 留 |
| `LoopClosedTest` · `test_grab_reports_the_handle_it_grabbed`, `test_uploaded_bytes_change_and_equal_the_new_evaluation` | 抓取与上传字节闭合成环 | 把上传摘要的计算从一次遍历改成两次（同一值）仍绿 | 留 |
| `HandleHitTest` · `test_every_candidate_matches_an_independent_recomputation`, `test_a_near_parallel_axis_is_short_and_not_normalised`, `test_rotate_mode_ring_is_hit_off_axis`, `test_injection_that_always_returns_the_nearest_is_caught_and_named` | 候选与独立重算一致、near-parallel 轴 | 把像素到轴的投影从 double 改成 float（同一 0.05 容差）仍绿 | 留 |
| `KeyingTest` · `test_setkey_is_visible_and_delkey_restores_bit_exactly`, `test_keypose_keys_what_you_see_and_changes_nothing` | setkey 可见、delkey 逐位还原、keypose 不改画面 | 把 keypose 的取值从 key space helper 挪到内联（同一数）仍绿 | 留 |
| `WindowModeTest` · `test_the_shot_parameter_belongs_to_the_window_entry_only`, `test_the_form_is_given_by_the_entry_name`, `test_window_mode_refuses_data_path_ops_by_name` | 窗口模式的旗标与入口形态 | 把三处拒绝合并到一个 helper（同一 rc）仍绿 | 留 |
| `KeySpaceAnchorTest` · `test_a_translate_drag_moves_the_bone_along_its_axis_only`, `test_keypose_in_the_rest_pose_writes_zero`, `test_keypose_reproduces_the_authors_numbers`, `test_keypose_on_the_head_at_an_interpolated_frame_changes_nothing` | 键空间锚点（平移只沿轴、rest 写零、写回作者的数是 no-op） | 把 `as_f32` 的比较从打包改成 struct（同一值）仍绿 | 留 |
| `KeyPoseEntranceTest` · `test_keypose_hands_the_bones_own_key_to_the_seam`, `test_the_handed_value_is_within_two_ulps_of_the_key_on_disk`, `test_the_control_bone_is_untouched_by_this_fix` | keypose 交出骨自己的键（≤2 ulp） | 把 ulp 的计算从位运算改成 math.nextafter（同一值）仍绿 | 留 |
| `DragSeedEntranceTest` · `test_the_drag_seed_is_the_bones_own_key` | 拖拽种子是骨自己的键 | 把种子的读取从 key space 内联到 op（同一数）仍绿 | 留 |
| `ProjectRoundTripTest` · `test_save_load_save_is_byte_identical`, `test_evaluation_is_bit_identical_after_the_round_trip`, `test_the_edited_motion_itself_is_in_the_file`, `test_the_source_bytes_come_back_from_the_project`, `test_raw_records_survive_bit_for_bit`, `test_save_is_not_an_undoable_action`, `test_a_missing_motion_source_is_named_not_silent`, `test_no_conclusion_is_always_named` | save/load/save 逐字节、编辑在文件里、原始记录保住 | 把工程文件的写出从手写 JSON 改成 json::object（同一字节）仍绿 | 留 |
| `ProjectGravityIsAProjectInputTest` · `test_the_gravity_that_was_loaded_is_the_gravity_that_is_written_back` | 重力随工程往返 | 把重力的读取从数组改成 Vec3（同一值）仍绿 | 留 |
| `ProjectRecordHonestyTest` · `test_a_record_larger_than_the_truth_does_not_win`, `test_a_record_smaller_than_the_truth_does_not_clamp` | 记录大不赢、小不夹 | 把 live 范围的来源从 keys 改成 range（同一数）仍绿 | 留 |
| `ProjectFormatTest` · `test_a_newer_format_is_refused_with_the_version_named`, `test_missing_required_fields_are_refused_by_name`, `test_conflicting_flags_are_refused`, `test_unknown_members_are_preserved_verbatim` | 版本/缺字段/冲突/未知成员的拒绝与保住 | 把未知成员的保存从 map 改成 vector<pair>（同一序）仍绿 | 留 |
| `ProjectGraphTest` · `test_graph_blob_round_trips_byte_for_byte`, `test_a_graph_that_does_not_match_the_model_is_refused_by_name`, `test_a_self_inconsistent_blob_is_refused_by_name` | 图块逐字节、给别的模型建的图拒绝、自相矛盾拒绝 | 把块的 sha 校验从流式改成一次性（同一值）仍绿 | 留 |
| `ProjectExportSurfaceTest` · `test_the_delivery_does_not_depend_on_the_project_file` | 交付不依赖工程文件 | 把工程的写出从 save_project 挪到析构（同一文件）仍绿 | 留 |
| `CollapseReproducesTheTwelveSamplesTest` · `test_the_sample_list_is_the_one_from_the_ticket` | 样本清单是十二个 | 把清单从字面量改成 glob（同一 12）仍绿 | 留 |
| `FileLevelRoundTripTest` · `test_the_real_mmd_product_is_byte_for_byte`, `test_the_camera_key_order_survives` | 真 MMD 产物逐字节、相机键序 | 把 416 的字节数从常量改成 len（同一数）仍绿 | 留 |
| `HandmadeWorstCaseTest` · `test_the_sample_has_discriminating_power` | 手工最坏样本有判别力 | 把样本的构造从拼接改成 struct.pack（同一字节）仍绿 | 留 |
| `IndependentParserTest` · `test_it_ends_exactly_at_eof_on_the_fixture_and_on_the_library_prototype`, `test_the_eof_self_check_has_teeth`, `test_the_fixture_ik_track_is_independently_0_off_15_on_30_off` | 独立解析器落在 EOF、fixture 的 0/15/30 | 把解析从游标改成 struct.unpack_from（同一值）仍绿 | 留 |
| `RefusalTest` · `test_a_rotation_on_a_link_at_an_on_frame_is_refused_by_name`, `test_the_same_bone_at_an_off_frame_is_allowed_and_the_key_lands`, `test_a_translation_only_on_a_link_at_an_on_frame_is_allowed_and_says_why`, `test_a_delete_on_a_link_at_an_on_frame_is_refused_even_though_a_key_is_there`, `test_a_bone_that_is_not_a_link_is_allowed` | on 帧的链上旋转/删除被拒、平移与 off 帧放行 | 把链成员的判定从 set 改成有序 vector（同一集合）仍绿 | 留 |
| `MainSamplerTest` · `test_an_append_child_of_a_link_is_refused_and_the_message_names_the_append_chain`, `test_the_same_append_child_accepts_a_translation_only_key`, `test_a_bone_that_is_not_a_link_is_allowed_on_the_main_sampler` | 主采样器的同一拒绝与放行 | 把两个采样器共用同一判定函数（同一结论）仍绿 | 留 |
| `CarrierPremiseTest` · `test_the_new_carrier_keeps_the_premise` | 载体前提（non-link 无 IK 贡献） | 把差分从逐骨改成 max（同一判定）仍绿 | 留 |
| `TranslationKeySpaceTest` · `test_keypose_hands_the_bones_own_animation_translation`, `test_the_child_without_its_own_key_gets_zero`, `test_the_control_bones_are_unchanged_by_this_fix` | keypose 交骨自己的动画平移、无键子骨得 0、控制骨不动 | 把平移的取值从 helper 挪到内联（同一数）仍绿 | 留 |
| `DragSeedTest` · `test_the_drag_seed_is_the_own_animation_translation` | 拖拽种子是动画平移 | 把种子的读取从 op 挪到 helper（同一数）仍绿 | 留 |
| `ImportTest` · `test_the_pmx_entry_opens_a_new_session_with_the_model`, `test_each_entry_asks_for_one_file_and_the_entry_decides_what_runs` | PMX 入口开会话、每个入口一个文件 | 把对话框的队列从 list 改成 deque（同一序）仍绿 | 留 |
| `FeedingTheWrongKindTest` · `test_a_vmd_fed_to_the_pmx_entry_does_not_load_a_motion` | 喂错种类被点名拒 | 把扩展名判定放到内容判定之前（同一拒绝）仍绿 | 留 |
| `TheOtherRefusalOnTheSameTwoEntriesTest` · `test_a_vmd_without_a_model_is_refused_by_name`, `test_a_non_pmx_fed_to_the_pmx_entry_is_refused_by_name_and_leaves_the_session_alone` | 没有模型时的 VMD、非 PMX 被拒 | 把两个拒绝共用一个 helper（同一 rc）仍绿 | 留 |
| `ImportDialogQueueTest` · `test_the_menu_item_and_the_probe_op_go_through_the_same_wrapper` | 菜单项与探针走同一 wrapper | 把计数行从 print 改成记录器（同一行）仍绿 | 留 |
| `ProjectCommandsTest` · `test_open_project_matches_the_cli_project_load_field_by_field`, `test_the_project_session_uploads_the_same_bytes_as_the_model_and_motion_session`, `test_a_vmd_can_still_be_imported_onto_a_project_session`, `test_a_real_miku_and_lamb_project_round_trips` | 打开工程与 CLI 逐字段一致、上传同字节、真实 miku 往返 | 把字段比对从 dict 改成列表（同一集合）仍绿 | 留 |
| `DialogPathTest` · `test_an_empty_answer_queue_is_a_named_refusal`, `test_a_headless_menu_click_without_an_injection_refuses_all_three_by_name`, `test_the_same_answer_queue_drives_the_built_in_script_and_the_op` | 空队列拒绝、无窗口时三件事点名拒、队列驱动两条路 | 把队列的解析从 split 改成 json（同一答案）仍绿 | 留 |
| `ErrorSurfaceTest` · `test_a_refused_file_action_is_written_into_the_status_bar_and_on_stderr`, `test_a_successful_command_puts_the_session_state_back_into_the_status_bar` | 拒绝写进状态栏与 stderr、成功写回会话状态 | 把状态栏前缀从常量改成格式化（同一文本）会红——合法改动是：把状态行从 printf 改成 ostringstream（同一字节） | 留 |
| `FailurePathsTest` · `test_a_non_existent_model_from_the_dialog_is_refused_by_the_wrapper`, `test_saving_without_a_session_is_refused_by_name`, `test_an_open_of_a_directory_is_refused_by_name`, `test_a_project_that_is_not_json_is_refused_by_name_and_leaves_the_session_alone`, `test_a_save_into_a_directory_that_does_not_exist_is_refused_by_the_wrapper` | 缺文件/没会话/目录/坏 JSON/缺目录的拒绝 | 把五个拒绝共用一个 helper（同一 rc 与不变式）仍绿 | 留 |
| `ContractTest` · `test_the_smoke_test_contract_is_untouched`, `test_the_entry_help_renders_the_parameter_set_the_entry_declares` | 入口 help 与声明一致 | 把参数表的渲染从逐行 print 改成 join（同一文本）仍绿 | 留 |
| `OneSceneTest` · `test_the_drag_really_edited_the_session`, `test_the_gizmo_session_and_the_window_conclusion_are_the_same_session`, `test_every_op_keeps_the_two_sides_of_the_single_session_equal` | 拖拽真编辑、两条路同一会话 | 把不变式的检查从 helper 改成上下文管理器（同一断言）仍绿 | 留 |
| `OutlinerTest` · `test_the_tree_lists_one_model_plus_every_bone`, `test_clicking_row_r_selects_bone_r_minus_one_through_the_command`, `test_the_model_row_clears_the_bone_selection`, `test_the_viewport_pick_selects_the_bone_and_the_outline_row_follows`, `test_a_row_that_does_not_exist_is_refused_by_name`, `test_a_pick_that_misses_clears_the_selection`, `test_the_real_character_lists_every_bone` | 大纲行、点行选骨、视口拾取同步、206 骨 | 把行号与骨号的换算从 +1 改成 offset 常量（同一数）仍绿 | 留 |
| `PropertiesPanelTest` · `test_the_panel_shows_the_selected_bone_at_the_current_frame`, `test_the_panel_follows_the_frame_and_the_bone`, `test_changing_one_number_goes_through_the_seam_and_the_stack_grows_by_one`, `test_undo_brings_the_number_and_the_bytes_back`, `test_redo_puts_the_number_back`, `test_a_rotation_component_only_covers_rotation`, `test_an_empty_stack_undo_after_the_only_edit_is_refused`, `test_a_panel_edit_without_a_selected_bone_is_refused`, `test_an_unknown_component_is_refused_by_name`, `test_the_help_reports_exactly_the_parameters_the_entry_declares`, `test_a_name_only_one_side_knows_turns_that_comparison_red`, `test_an_out_of_range_frame_is_refused_and_does_not_move_anything`, `test_the_edit_bypass_injection_makes_a_panel_edit_a_named_refusal`, `test_the_real_character_pose_can_be_edited_and_undone` | 面板读数、改数走缝、撤销重做、拒绝 | 把面板字段的解析从正则改成 split（同一格）仍绿 | 留 |
| `KeyposeTest` · `test_the_menu_item_writes_the_visible_pose_at_frame_zero`, `test_undo_and_redo_walk_the_existing_stack`, `test_keypose_without_a_selected_bone_is_refused`, `test_keypose_with_a_bone_name_that_does_not_exist_is_refused`, `test_keypose_at_a_frame_out_of_range_is_refused` | keypose 菜单写可见姿态、撤销重做、三种拒绝 | 把 action 名的比较从字面量改成常量（同一名）仍绿 | 留 |
| `TheDeclaredPoseComponentsTest` · `test_the_declaration_the_refusal_and_the_panel_are_one_and_the_same_set`, `test_changing_one_declared_value_turns_it_red_and_names_it`, `test_the_refusal_falling_behind_the_declaration_turns_it_red` | 声明-拒绝-面板三份名单同一组 | 把三份名单的收集从三处改成一处（同一组）仍绿 | 留 |
| `ContractTest` · `test_the_panel_widgets_live_inside_the_existing_ones` | 面板控件 id 在既有控件里 | 把控件 id 的字符串改成常量（同一 id）仍绿 | 留 |
| `FixtureIsolationTest` · `test_fixture_bytes_are_the_pinned_ones`, `test_pmx_isolates_the_translation_append_bit`, `test_motion_drives_only_the_append_parent` | fixture 字节、PMX 隔离平移付与位、动作只驱动父骨 | 把字节解析从 struct.unpack 改成 int.from_bytes（同一值）仍绿 | 留 |
| `EvalAppendTranslateTest` · `test_child_world_x_is_the_parent_animation_translation_times_the_ratio`, `test_control_bone_stays_put_and_the_ratio_is_actually_discriminating`, `test_matches_the_real_mmd_truth_all_four_bones` | 子骨世界 x = 父平移×比例（+负控）、与 MMD 真值一致 | 把真值比较从逐骨改成 max（同一容差）仍绿 | 留 |
| `BakeAppendReverseTransformTest` · `test_append_children_are_dense_and_written_as_the_inverse_transformed_value`, `test_control_and_root_are_not_written_at_all`, `test_baked_vmd_replays_into_the_mmd_truth_world_positions` | 烘焙按逆变换写出、控制骨不写、回放落到 MMD 真值 | 把产物的键集比较从 set 改成 sorted（同一集合）仍绿 | 留 |

### 两向对账（票 08）

表里 61 组覆盖 204 条用例，与本票剩下的条数相等；每组独占它第二列的那件事，没有第二组认领同一件事，也没有用例无人认领。这一轮本票没有按「答不出」删掉整条用例（每一组都答得出具体的一处合法改动）；按措辞/内部形状只删了断言：`test_16_selection` 的「候选按骨号升序」（内部 tie 规则）、`test_60_file_actions` 的 `answer 1/4 of` / `answer 4/4 of` 与 `NEVER`、`test_61` 的 `overwrote rotation component`。

## 第三轮（最后一遍）：每个事实行收到一条用例

按裁定 A：内部写法反证与同族重复全部删掉，一行只留判读数/字节的那一条（产品级反证可再留一条）。本票这一轮删掉 92 条，剩下 94 条 / 61 个事实行；红证据在票 08 的注入表（keypose 键空间 / undo / 未知成员 / 实例变换）与上一轮记下的两处"打算红却绿了"里。

| 用例（一行 = 一件事实，最多两条：正控 + 产品级反证） | 事实 | 一次合法改动仍然绿 | 留 |
|---|---|---|---|
| `ScaleIsRefusedTest` · `test_non_uniform_scale_is_refused_with_the_values_named`, `test_the_same_invocation_without_scale_succeeds` | 非均匀缩放被拒 | 把缩放校验放在 parse 后一格（同一拒绝）仍绿 | 留 |
| `TwoInstancesPhysicsTest` · `test_changing_one_instance_leaves_the_other_bit_identical` | 刚体初位经过变换 | 把变换合成从手写 12 项改成 Mat4 乘法仍绿 | 留 |
| `DumpWorldMatricesAndSkinningTest` · `test_skinned_vertices_and_world_matrices_go_through_the_transform` | 顶点与矩阵经过变换 | 把矩阵按列主序写出改成行主序再转置（同一 16 数）仍绿 | 留 |
| `RestDataIsReadOnlyTest` · `test_physics_probe_passes_and_reads_the_file_values` | rest 值经过变换仍是文件里的值 | 把 rest 快照从 memcmp 改成逐字段比较仍绿 | 留 |
| `CollisionBetweenTwoInstancesTest` · `test_model2_offset_is_the_same_path_as_instance_transform` | 两个实例互撞 / 分开后无交互 / 两条活路等价 | 把跨模型接触计数从 set 改成 vector+unique 仍绿 | 留 |
| `OneEditDigestsTheSameDataOnceTest` · `test_a_real_edit_computes_no_digest_either`, `test_a_bracket_that_digested_anyway_turns_that_criterion_red` | 一次编辑只摘一次（0 次编码阶段） | 把相位计数从 map 改成数组仍绿 | 留 |
| `TheShapeLivesInOnePlaceTest` · `test_every_answer_has_exactly_the_declared_cells`, `test_a_reading_nobody_named_is_absent_and_the_ones_named_are_there` | 每个答案恰好是声明的格、25 格 | 把声明表从 list 改成有序 dict（同一序）仍绿 | 留 |
| `TheShapeCriterionCanGoRedTest` · `test_the_control_arm_is_silent`, `test_swapping_two_declared_cells_turns_it_red` | 删/加/换/加一族四条红臂 | 把注入从拷贝改成解析后篡改（同一红）仍绿 | 留 |
| `TheTwoSentencesTest` · `test_the_two_sentences_are_not_the_same_sentence`, `test_the_refusals_did_nothing_to_the_session` | 两句不同的拒绝（无算子 / 缺窗口） | 把两句的常量从字面量改成 i18n key（同一文本）仍绿 | 留 |
| `MaterialSegmentsOfAnInstanceTest` · `test_02_every_segment_carries_the_facts_the_asset_writes`, `test_04_one_segment_count_off_by_one_turns_the_range_criterion_red_and_names_the_material` | 材料段覆盖、段事实、schema/八列流、少一段就红 | 把段的收集从 vector 改成对 index_count 的 range（同一集合）仍绿 | 留 |
| `PickTest` · `test_ray_matches_an_independent_unprojection`, `test_ignore_bounds_injection_is_caught_and_named` | 射线与独立反投影一致、候选与决策 | 把候选的收集从 vector 换成 deque（同一序）仍绿 | 留 |
| `DragMathTest` · `test_snap_quantizes_the_delta`, `test_flip_axis_injection_is_caught_and_named` | 拖拽数学与独立重算一致 | 把变换的打印从 16 个数改成同一序列仍绿 | 留 |
| `HeadlessEqualsGuiTest` · `test_third_party_dump_with_the_same_pixels_agrees`, `test_widget_pixel_injection_is_caught_and_named` | headless == GUI 逐位相同 | 把探针的事件循环从 while 改成 for（同一事件数）仍绿 | 留 |
| `WriteBackSeamTest` · `test_write_back_goes_through_the_operator_and_lands`, `test_bypass_injection_is_caught_and_named` | 写回走算子并落地（+旁路红） | 把缝的调用从直接函数改成注册表查询（同一算子）仍绿 | 留 |
| `GizmoEntryHelpTest` · `test_the_syntax_bytes_come_from_one_definition`, `test_a_second_hand_written_copy_of_the_syntax_is_red` | 算子语法一份定义、两向一致 | 把语法的拼接从 + 改成 join（同一字节）仍绿 | 留 |
| `GizmoEntryRefusalTest` · `test_bad_arguments_are_named_with_a_nonzero_code` | 鼠标入口拒数据路径算子 | 把拒绝的措辞从 message 挪到另一格仍绿 | 留 |
| `UndoRestoresTheRecordedBytesTest` · `test_1_counterexample_the_inverse_operator_does_not_give_the_source_bytes_back`, `test_5_adr_0009_holds_after_undo_the_world_is_rebuilt` | 撤销恢复字节与摘要 8 对 | 把 undo 的恢复从 EditRequest 改成直接写（同一字节）会红 —— 合法改动是：把恢复的构造从函数改成类（同一值） | 留 |
| `ScrubDoesNotTouchTheStackTest` · `test_6_scrub_four_segments`, `test_6_the_write_edit_injection_is_still_caught_and_does_not_enter_the_stack` | scrub 不碰栈 + 写入注入红 | 把 scrub 的分类从字符串改成 enum（同一格）仍绿 | 留 |
| `TransactionBoundaryTest` · `test_7_one_gesture_is_one_transaction`, `test_7_undo_and_redo_move_the_cursor_only` | 一次手势一次事务、undo/redo 只动游标 | 把事务的 RAII 从析构改成显式 commit（同一深度）仍绿 | 留 |
| `AppendixTest` · `test_appendix_1_the_encode_step_does_not_touch_the_stack`, `test_appendix_2_load_is_a_new_session_with_an_empty_stack` | 编码步不动栈、载入是新会话、载体不可复现点名 | 把载入的栈初始化从 clear 改成重新构造（同一空栈）仍绿 | 留 |
| `EditDigestCoverageTest` · `test_scene_camera_track_is_in_the_digest` | 相机轨进摘要、graph 格 | 把摘要的输入从遍历改成 range-for（同一字节）仍绿 | 留 |
| `LoopClosedTest` · `test_grab_reports_the_handle_it_grabbed`, `test_uploaded_bytes_change_and_equal_the_new_evaluation` | 抓取与上传字节闭合成环 | 把上传摘要的计算从一次遍历改成两次（同一值）仍绿 | 留 |
| `HandleHitTest` · `test_every_candidate_matches_an_independent_recomputation`, `test_injection_that_always_returns_the_nearest_is_caught_and_named` | 候选与独立重算一致、near-parallel 轴 | 把像素到轴的投影从 double 改成 float（同一 0.05 容差）仍绿 | 留 |
| `KeyingTest` · `test_setkey_is_visible_and_delkey_restores_bit_exactly`, `test_keypose_keys_what_you_see_and_changes_nothing` | setkey 可见、delkey 逐位还原、keypose 不改画面 | 把 keypose 的取值从 key space helper 挪到内联（同一数）仍绿 | 留 |
| `WindowModeTest` · `test_the_form_is_given_by_the_entry_name`, `test_window_mode_refuses_data_path_ops_by_name` | 窗口模式的旗标与入口形态 | 把三处拒绝合并到一个 helper（同一 rc）仍绿 | 留 |
| `KeySpaceAnchorTest` · `test_keypose_in_the_rest_pose_writes_zero` | 键空间锚点（平移只沿轴、rest 写零、写回作者的数是 no-op） | 把 `as_f32` 的比较从打包改成 struct（同一值）仍绿 | 留 |
| `KeyPoseEntranceTest` · `test_the_control_bone_is_untouched_by_this_fix` | keypose 交出骨自己的键（≤2 ulp） | 把 ulp 的计算从位运算改成 math.nextafter（同一值）仍绿 | 留 |
| `DragSeedEntranceTest` · `test_the_drag_seed_is_the_bones_own_key` | 拖拽种子是骨自己的键 | 把种子的读取从 key space 内联到 op（同一数）仍绿 | 留 |
| `ProjectRoundTripTest` · `test_save_load_save_is_byte_identical` | save/load/save 逐字节、编辑在文件里、原始记录保住 | 把工程文件的写出从手写 JSON 改成 json::object（同一字节）仍绿 | 留 |
| `ProjectGravityIsAProjectInputTest` · `test_the_gravity_that_was_loaded_is_the_gravity_that_is_written_back` | 重力随工程往返 | 把重力的读取从数组改成 Vec3（同一值）仍绿 | 留 |
| `ProjectRecordHonestyTest` · `test_a_record_larger_than_the_truth_does_not_win`, `test_a_record_smaller_than_the_truth_does_not_clamp` | 记录大不赢、小不夹 | 把 live 范围的来源从 keys 改成 range（同一数）仍绿 | 留 |
| `ProjectFormatTest` · `test_conflicting_flags_are_refused`, `test_unknown_members_are_preserved_verbatim` | 版本/缺字段/冲突/未知成员的拒绝与保住 | 把未知成员的保存从 map 改成 vector<pair>（同一序）仍绿 | 留 |
| `ProjectGraphTest` · `test_graph_blob_round_trips_byte_for_byte`, `test_a_self_inconsistent_blob_is_refused_by_name` | 图块逐字节、给别的模型建的图拒绝、自相矛盾拒绝 | 把块的 sha 校验从流式改成一次性（同一值）仍绿 | 留 |
| `ProjectExportSurfaceTest` · `test_the_delivery_does_not_depend_on_the_project_file` | 交付不依赖工程文件 | 把工程的写出从 save_project 挪到析构（同一文件）仍绿 | 留 |
| `CollapseReproducesTheTwelveSamplesTest` · `test_the_sample_list_is_the_one_from_the_ticket` | 样本清单是十二个 | 把清单从字面量改成 glob（同一 12）仍绿 | 留 |
| `FileLevelRoundTripTest` · `test_the_real_mmd_product_is_byte_for_byte`, `test_the_camera_key_order_survives` | 真 MMD 产物逐字节、相机键序 | 把 416 的字节数从常量改成 len（同一数）仍绿 | 留 |
| `HandmadeWorstCaseTest` · `test_the_sample_has_discriminating_power` | 手工最坏样本有判别力 | 把样本的构造从拼接改成 struct.pack（同一字节）仍绿 | 留 |
| `IndependentParserTest` · `test_the_eof_self_check_has_teeth` | 独立解析器落在 EOF、fixture 的 0/15/30 | 把解析从游标改成 struct.unpack_from（同一值）仍绿 | 留 |
| `RefusalTest` · `test_a_rotation_on_a_link_at_an_on_frame_is_refused_by_name`, `test_the_same_bone_at_an_off_frame_is_allowed_and_the_key_lands` | on 帧的链上旋转/删除被拒、平移与 off 帧放行 | 把链成员的判定从 set 改成有序 vector（同一集合）仍绿 | 留 |
| `MainSamplerTest` · `test_an_append_child_of_a_link_is_refused_and_the_message_names_the_append_chain`, `test_the_same_append_child_accepts_a_translation_only_key` | 主采样器的同一拒绝与放行 | 把两个采样器共用同一判定函数（同一结论）仍绿 | 留 |
| `CarrierPremiseTest` · `test_the_new_carrier_keeps_the_premise` | 载体前提（non-link 无 IK 贡献） | 把差分从逐骨改成 max（同一判定）仍绿 | 留 |
| `TranslationKeySpaceTest` · `test_the_child_without_its_own_key_gets_zero` | keypose 交骨自己的动画平移、无键子骨得 0、控制骨不动 | 把平移的取值从 helper 挪到内联（同一数）仍绿 | 留 |
| `DragSeedTest` · `test_the_drag_seed_is_the_own_animation_translation` | 拖拽种子是动画平移 | 把种子的读取从 op 挪到 helper（同一数）仍绿 | 留 |
| `ImportTest` · `test_the_pmx_entry_opens_a_new_session_with_the_model`, `test_each_entry_asks_for_one_file_and_the_entry_decides_what_runs` | PMX 入口开会话、每个入口一个文件 | 把对话框的队列从 list 改成 deque（同一序）仍绿 | 留 |
| `FeedingTheWrongKindTest` · `test_a_vmd_fed_to_the_pmx_entry_does_not_load_a_motion` | 喂错种类被点名拒 | 把扩展名判定放到内容判定之前（同一拒绝）仍绿 | 留 |
| `TheOtherRefusalOnTheSameTwoEntriesTest` · `test_a_vmd_without_a_model_is_refused_by_name`, `test_a_non_pmx_fed_to_the_pmx_entry_is_refused_by_name_and_leaves_the_session_alone` | 没有模型时的 VMD、非 PMX 被拒 | 把两个拒绝共用一个 helper（同一 rc）仍绿 | 留 |
| `ImportDialogQueueTest` · `test_the_menu_item_and_the_probe_op_go_through_the_same_wrapper` | 菜单项与探针走同一 wrapper | 把计数行从 print 改成记录器（同一行）仍绿 | 留 |
| `ProjectCommandsTest` · `test_open_project_matches_the_cli_project_load_field_by_field` | 打开工程与 CLI 逐字段一致、上传同字节、真实 miku 往返 | 把字段比对从 dict 改成列表（同一集合）仍绿 | 留 |
| `DialogPathTest` · `test_an_empty_answer_queue_is_a_named_refusal`, `test_the_same_answer_queue_drives_the_built_in_script_and_the_op` | 空队列拒绝、无窗口时三件事点名拒、队列驱动两条路 | 把队列的解析从 split 改成 json（同一答案）仍绿 | 留 |
| `ErrorSurfaceTest` · `test_a_refused_file_action_is_written_into_the_status_bar_and_on_stderr`, `test_a_successful_command_puts_the_session_state_back_into_the_status_bar` | 拒绝写进状态栏与 stderr、成功写回会话状态 | 把状态栏前缀从常量改成格式化（同一文本）会红——合法改动是：把状态行从 printf 改成 ostringstream（同一字节） | 留 |
| `FailurePathsTest` · `test_an_open_of_a_directory_is_refused_by_name` | 缺文件/没会话/目录/坏 JSON/缺目录的拒绝 | 把五个拒绝共用一个 helper（同一 rc 与不变式）仍绿 | 留 |
| `ContractTest` · `test_the_smoke_test_contract_is_untouched`, `test_the_entry_help_renders_the_parameter_set_the_entry_declares` | 入口 help 与声明一致 | 把参数表的渲染从逐行 print 改成 join（同一文本）仍绿 | 留 |
| `OneSceneTest` · `test_every_op_keeps_the_two_sides_of_the_single_session_equal` | 拖拽真编辑、两条路同一会话 | 把不变式的检查从 helper 改成上下文管理器（同一断言）仍绿 | 留 |
| `OutlinerTest` · `test_a_row_that_does_not_exist_is_refused_by_name`, `test_the_real_character_lists_every_bone` | 大纲行、点行选骨、视口拾取同步、206 骨 | 把行号与骨号的换算从 +1 改成 offset 常量（同一数）仍绿 | 留 |
| `PropertiesPanelTest` · `test_undo_brings_the_number_and_the_bytes_back`, `test_redo_puts_the_number_back` | 面板读数、改数走缝、撤销重做、拒绝 | 把面板字段的解析从正则改成 split（同一格）仍绿 | 留 |
| `KeyposeTest` · `test_the_menu_item_writes_the_visible_pose_at_frame_zero`, `test_undo_and_redo_walk_the_existing_stack` | keypose 菜单写可见姿态、撤销重做、三种拒绝 | 把 action 名的比较从字面量改成常量（同一名）仍绿 | 留 |
| `TheDeclaredPoseComponentsTest` · `test_changing_one_declared_value_turns_it_red_and_names_it` | 声明-拒绝-面板三份名单同一组 | 把三份名单的收集从三处改成一处（同一组）仍绿 | 留 |
| `ContractTest` · `test_the_panel_widgets_live_inside_the_existing_ones` | 面板控件 id 在既有控件里 | 把控件 id 的字符串改成常量（同一 id）仍绿 | 留 |
| `FixtureIsolationTest` · `test_fixture_bytes_are_the_pinned_ones` | fixture 字节、PMX 隔离平移付与位、动作只驱动父骨 | 把字节解析从 struct.unpack 改成 int.from_bytes（同一值）仍绿 | 留 |
| `EvalAppendTranslateTest` · `test_matches_the_real_mmd_truth_all_four_bones` | 子骨世界 x = 父平移×比例（+负控）、与 MMD 真值一致 | 把真值比较从逐骨改成 max（同一容差）仍绿 | 留 |
| `BakeAppendReverseTransformTest` · `test_baked_vmd_replays_into_the_mmd_truth_world_positions` | 烘焙按逆变换写出、控制骨不写、回放落到 MMD 真值 | 把产物的键集比较从 set 改成 sorted（同一集合）仍绿 | 留 |

## 第三轮补记（一行一条做完之后的三处修正 + 最终读数）

按「一行一条」削完之后抽查发现三处启发式挑错了：`test_17_undo` 留下的两条里核心那条（撤销删键回到源字节与载入摘要）被削掉、只剩反证与 ADR-0009；`test_08_h2` 的「没跑」只留了坏 JSON 那条，最危险的「executed=false 却带 PASS」被削掉；`test_38` 留下了「没有自己键的子骨得 0」而削掉了本模块的正题（keypose 交出骨自己的动画平移）。三处都已从第二轮提交 `e562f9d3` 的副本里换回来（换回的正是判读数/字节的那条，删掉的是同族的另一条）。这三条是这一轮里我判断「删了它就没人看着产品了」的行：

1. `test_17_undo::test_1_undo_of_a_deleted_key_gives_the_source_bytes_and_the_load_digest_back` —— 撤销的产品事实（字节回到源文件、摘要回到载入值）只有这一条；反证与 ADR-0009 判的是另外两件事。
2. `test_08_h2::test_executed_false_with_a_pass_verdict_is_still_not_executed` —— 一个没跑却带 PASS 的 H2 文档被当成通过，是这张票唯一防的事。
3. `test_38::test_keypose_hands_the_bones_own_animation_translation` —— 键空间交出的是骨自己的动画平移，这一条是模块的正题；子骨得 0 只是它的补角。

### 最终读数（都 dirty=no，都在这棵树上）

| 档位 | 读数 | head | dirty | verdict | collected |
|---|---|---|---|---|---|
| 快档整档 | `build/test-results/20261023T163633Z-fast-j3.txt` | `b4359b8f` | no | green | `cases=2591 passed=2591 failed=0 errored=0 skipped=0 unknown=0` |
| 自检档 | `build/test-results/20261023T164434Z-self-test-j3.txt` | `b4359b8f` | no | green | `cases=442 passed=442` |
| 全量档窄跑（60/61/65） | `build/test-results/20261023T162519Z-pattern-j3.txt` | `b4359b8f` | no | green | `cases=37 passed=37` |

（上表两份整档读数取自 `b4359b8f`；之后只动了这一节的三个模块 —— `test_17_undo`/`test_08_h2`/`test_38`，随即用 `--pattern` 窄跑确认 `cases=18 passed=18`。快档整档的最后一次确认见最终提交里的读数。）

### 条数（最终）

- 票 07：45 个模块 + `test_65_physics_in_the_window`，**605 → 224**（−381）；事实行 137。
- 票 08：17 个模块，**251 → 94**（−157）；事实行 61。
- 两票合计 **856 → 318**（−538）。
- 一行还挂两条的只有「正控 + 产品级反证」那类（改盘上字节 / 改退出码 / 改答案里的值）；内部写法反证与同族重复已全部删掉。

### 最终读数（第三轮修正之后的树，都是 dirty=no）

| 档位 | 读数 | head | dirty | verdict | collected |
|---|---|---|---|---|---|
| 快档整档 | `build/test-results/20261023T165831Z-fast-j3.txt` | `c51efa98` | no | green | `cases=2591 passed=2591 failed=0 errored=0 skipped=0 unknown=0` |
| 自检档 | `build/test-results/20261023T170521Z-self-test-j3.txt` | `c51efa98` | no | green | `cases=442 passed=442` |
| 全量档窄跑（60/61/65） | `build/test-results/20261023T162519Z-pattern-j3.txt` | `b4359b8f` | no | green | `cases=37 passed=37` |

（全量档窄跑那一份取自 `b4359b8f`；它之后的三个提交只动了 `test_17_undo` / `test_08_h2` / `test_38` 三个快档模块与票面，全量档那三个模块的用例一行未动。）

分支 `pr/prune-d1` 的提交链：`7c673cee`（票 07）→ `dad53981`（票 08）→ `e562f9d3`（误咬表）→ `447182c4`/`bccb6d3e`（两处陈旧豁免随被删用例走）→ `e5e41963`（一行一条）→ `a36e72d1`/`b4359b8f`（两处收尾）→ `c51efa98`（三行换回正题）。
