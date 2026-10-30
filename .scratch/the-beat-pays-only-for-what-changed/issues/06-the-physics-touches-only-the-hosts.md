# 06: 物理只碰宿主骨

**What to build:** 物理拿到一张宿主骨与绑定索引：哪些骨是刚体宿主、哪些绑定是 kinematic、哪些是写回。每帧的刷新只写宿主骨，放置与收尾只走各自那张列表；没有刚体的模型整段跳过。这张索引是 07 与 08 的地基。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 两模型、其中一个没有刚体的工程：这一帧碰到的骨数等于带刚体那个模型的宿主骨数（01 那一格从"模型数乘骨数"降到这个数）。
- [ ] 跳过的模型数为 1。
- [ ] 宿主骨以外的骨不被写：探针每帧写回格里，非宿主骨位置一律 0（既有那条口径不变）。
- [ ] 世界快照仍覆盖全部骨：恢复之后逐位相同，既有的世界自证与重放判据一字不改地绿。
- [ ] 反证：把索引退回"全部骨"（`$MMDM_*` 注入），前两条必红。

## 判不了什么

只改遍历不改存储：快照仍按全骨存，所以这一票不省快照字节。"报告要全骨姿态"这件事由 11 解决，本票不碰。索引本身的构建成本（一次装配）没有判据。

## Report

分支 bp-physics（基线 04f3ad28），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 宿主骨与绑定索引：`Impl::build_the_host_index()`（`src/physics/bullet_physics_stepper_assembly.cpp`）在刚体与关节
   建完之后算一次，一条模型一行。
   - `host_bones[model]`：挂着这份模型刚体的那几根骨，排序去重；
   - `model_holds_bodies[model]`：这份模型至少有一份刚体。刚体自己没挂骨（bone 越界）时它仍然是"有刚体的模型"，
     所以不能拿"宿主骨为空"当"跳过"；
   - `kinematic_bindings`（放置，`kinematic_state != nullptr`）与 `writeback_bindings`（写回，mode 是 physics 或
     physics-and-bone）。每帧的刷新只走 `host_bones[model]`；世界建起来时那一次自举仍写全表
     （`seed_bone_poses`），因为那时刚体还没建、索引还不存在。
2. 验收点一：`bones_touched` 从"有刚体模型的骨行数"换成"有刚体模型的宿主骨数"。两模型工程
   （single-joint-pendulum 4 骨、两份刚体挂在骨 1 与骨 2；append-keys 5 骨、0 刚体）上每帧读 2（原来 4），
   同帧骨行仍 9 行——这一格现在不是那份模型的骨数，更不是骨行数。
3. 验收点二：`models_skipped` 仍是 1（append-keys 一份刚体都没有）。
4. 验收点三：写回那一格（探针骨行最后那一格，来自 `PhysicsRunReport::bones[].physics_driven`）只在宿主骨上为真：
   `end_frame` 只遍历 `writeback_bindings`（循环里原来那条 `mode != Physics && mode != PhysicsAndBone` 的逐条判断
   挪进了索引），`place_kinematic_bodies` 只遍历 `kinematic_bindings`。这一趟 4 帧里只有骨 2（刚体"棒"的宿主骨）
   为真，其余 8 行每一帧都是 0（骨 1 的"支点"是 follow-bone，不进写回列表）。
5. 验收点四（快照与既有判据）：`src/physics/bullet_physics_stepper_snapshot.cpp` 一个字节没动，快照仍按全骨存/取。
   `test_318` 读 dump 自报的 `world_snapshot_bytes_pose`：每根骨 82 字节（4 骨 328、5 骨 410、16 骨 1312），
   其中两份模型一根刚体都没有——快照没有跟着遍历收窄。既有的世界自证与重放判据一字未改，见第四节。
6. 验收点五（反证）：`$MMDM_PHYSICS_ALL_BONES=1` → `all_bones_red_arm()`：索引退回"每个模型的每根骨"、刷新退回
   写全表、两格随之退回（2/1 → 9/0），产品自己打一行 TEST INJECTION。见第三节。
7. 票面那处张力（"刷新只写宿主骨"与"报告仍要全骨姿态"）的解法：存储不变，报告内容也不变——世界不驱动的那几根骨
   的姿态由 `pose_a_refresh_would_write()` 现算，那正是旧刷新会写进 `bone_pose` 的那个值（有姿态通道 → 通道的
   世界姿态；没有通道或 `$MMDM_PHYSICS_NO_POSE_SEED` → rest 原点叠实例平移与实例旋转）。刷新与报告共用同一个
   函数，所以"这一根骨的姿态是什么"只有一份算法，只是刷新少写了一半存储。为什么既有判据仍逐位相同：见第三节的
   两二进制对拍。
8. 预滚不动：`apply_blend_pose` 仍对全骨插值（07 才收窄），`preroll_bone_reads` 的读数不变。
9. 上一手留在树里的现场：四处源文件的改动方向对（索引 + 三类列表 + 注入），我留下并补齐；两处改掉——
   (a) 它的报告取"通道"那一支只在 `posed` 时生效，没有通道的模型（`$MMDM_PHYSICS_NO_POSE_SEED`、探针不带
   `--motion`、带旋转的实例变换）会读到存储里那份过期的 rest 种子（旧刷新在那里写的是实例旋转，存储里是单位
   四元数），报告内容就会变；换成 `pose_a_refresh_would_write()` 把那一半也照原样算出来；
   (b) `refresh_bone_poses(scene, bool)` 的两个调用点写的是 `true`/`false` 字面量，拆成
   `seed_bone_poses` / `refresh_bone_poses` 两个名字；成员 `scene` 改名 `built_on`。
   它留下的两个测试文件都留下：`test_317` 补了 `[T317] B/C` 两行读数，`test_318` 原样。

写下的注释（产品四处，逐条理由）：

- `src/physics/bullet_physics_stepper_internal.h`：索引那四行一句——"有刚体但刚体没挂骨的模型不算跳过"是读代码
  看不出来的那种区分；`built_on` 一句——世界不驱动的那几根骨的姿态不在这个世界里，在它建起来的那个场景的通道里。
- `src/physics/bullet_physics_stepper_assembly.cpp`：建世界时那次自举为什么仍写全表（那时索引还不存在）。
- `src/physics/bullet_physics_stepper.cpp`：报告为什么对非宿主骨现算而不读那一行。
- `src/core/physics_stepper.h`：那一格的注释换成本票之后的定义——旧的"有刚体模型的骨行数"已经是错的定义，
  留着就是第二个真相源。

### 二、改判据的清单与理由

- `tests/test_314_the_physics_bones_are_counted.py`（唯一改形的既有判据，只动第一项）：
  - 原来判什么：探针每帧 `bones_touched` **等于**那份带刚体模型的骨数（4，来源是同一份模型单独跑一遍的骨行数），
    `models_skipped` 是 1，且两模型骨行数大于那份模型的骨数。
  - 改成判什么：`bones_touched` 是一个**在 1 到那份模型骨数减一之间**的整数，`models_skipped` 是 1，前提照旧。
  - 为什么不是弱化：那条等式的期望值（4）**就是**本票要改掉的旧定义（"那份模型的骨行数"），本票按票面把它换成
    宿主骨数（2）——一个钉死旧数目的判据，在正确的改动面前只能红。等式的精确那一半挪到本票的 `test_317`：
    期望值仍由产品自己的刚体行给出（每份刚体报它挂在哪根骨上，去重），并且多了"严格少于那份模型的骨数"这一条
    前提，所以它不是"随便一个数"。`test_314` 保留它当初要拦的那两件事（这一格是空的；这一格是骨行数的抄写），
    臂都还在：注入把这一格冻成 0 → 红（`[T314] C`），退回"全部骨" → 4 ≥ 4 → 红。它也是**换一种同样正确的
    定义仍然绿**的那个形状，这正是一条判据该答得出的第二问。
- 新增 `tests/test_317_the_physics_touches_only_the_host_bones.py`：A 精确判宿主骨数与跳过数（期望值来自产品的
  刚体行 + 同模型单跑一趟的骨行数）；B 写回那一格只在宿主骨上为真；C 反证三臂（注入时前两条必红并点名判什么/
  期望什么/实际拿到什么、注入臂与干净臂的帧字节逐位相同、产品自己说出这是注入）。
- 新增 `tests/test_318_the_snapshot_still_covers_every_bone.py`：三份资产（4/5/16 骨，其中两份零刚体）上，
  快照姿态字节与骨数的比是同一个数（每骨 82 字节）——遍历收窄了、存储没跟着收窄；反证是把其中一份读数改成
  "只有宿主骨那一份"，同一份判据必红并点名那份资产。

### 三、反证那一枪的原始红输出

(a) 新判据打在**改前那一版产品**上（HEAD 的构建，`build/base-06.exe`，exe-sha256=3af1d45c7599cd31e7524ed6e35b06e07a19682c93fb8f835c184686610bab5e，
与 01 的验收读数同一份二进制）：

    [FAIL] test_317...ThePhysicsTouchesOnlyItsHostBones.test_the_touched_bones_are_the_host_bones:
    AssertionError: Lists differ: ['the two-model run: frame 0 reads bones_touched=4, expected 2 (the bones of the
    model that holds the rigid bodies that carry one of those bodies: the host bones): got 4', '... frame 1 ...',
    '... frame 2 ...', '... frame 3 ...'] != []
    [FAIL] ...TheAllBonesIndexIsRed.test_the_injected_run_turns_the_first_two_items_red
    [FAIL] ...TheAllBonesIndexIsRed.test_the_injection_says_out_loud_that_it_is_one
    counts: cases=6 passed=0 failed=3 errored=0 skipped=0 unknown=0 => not green

    同一趟里 `test_318` 的两条是绿的（快照本来就没变，本票也不许它变）——红的三条全是本票新要的那两格与
    那个注入臂。

(b) 产品级注入 `$MMDM_PHYSICS_ALL_BONES=1`（把索引退回"每个模型的每根骨"，其余不动）：

    [WARN] $MMDM_PHYSICS_ALL_BONES=1: the index this world drives is deliberately every bone of every model instead
    of the bones that carry a rigid body, so the two cells this world reports (the bones it touched and the models
    it skipped) are the ones it reported before that index existed. This is a TEST INJECTION that gives 'physics
    touches only its host bones' its red arm; no production entry point sets it.

    [T317] B: injected -> bones_touched=9 models_skipped=0 (clean: 2 and 1); the red names: the injected run: frame 0
    reads bones_touched=9, expected 2 (the bones of the model that holds the rigid bodies that carry one of those
    bodies: the host bones): got 9
    [T317] C: 4 frame(s) of 2 rigid body row(s) and 9 bone row(s) each, byte for byte the same in the two arms

`test_317` 那一臂要求这四句同时成立：注入时第一条必红并点名"判什么（bones_touched）/ 期望什么（2）/ 实际拿到
什么（9）"、第二条（跳过数 1 → 0）也在红里、两臂的帧字节（刚体行与骨行）逐位相同、产品自己说出这是注入。同一份
判据在没有注入的那一臂是绿的（`[T317] A`），所以红的不是判据本身。

(c) 另一条产品级证据（不进仓，脚本是一次性的 `build/cmp06.py`，`build/` 不入库）：同一个 argv 分别喂
`build/base-06.exe`（改前）与新构建，比 `--output` 的字节。34 个用例：25 个探针用例**只差那两格**（帧里的刚体行、
骨行的位置/旋转/写回格逐位相同，含 `--motion`、预滚、`--start`、`--sample_every`、`--bones off`、
`--continue_substeps`、`--inject_input_change`、`$MMDM_PHYSICS_NO_POSE_SEED`、带旋转的实例变换、带预滚的
带旋转实例变换）；9 个 `timeline_dump` 用例（含 `--world-snapshots off`、`--play`、`--digest`、
`MMDM_PHYSICS_SNAPSHOT_INTERVAL=1` 的回退重放）文档逐位相同，stdout 只差时间与它自报的输出 sha256。这就是
"报告内容与重放一字不变"的实测依据，也是那处张力解对了的证据：一份照旧写全骨的存储与一份只写宿主骨的存储，
答案走的是同一个函数。

### 四、关键读数长什么样（这一趟真跑的）

    [T314] A: bones_touched=2 models_skipped=1 against 9 bone row(s) over both models and 4 bone(s) in the one
              model that holds the rigid bodies
    [T317] A: bones_touched=2 models_skipped=1 (host bones [1, 2] of 4 bone(s), 9 row(s) over both models)
    [T317] B/C: 见第三节
    [T318] A: single-joint-pendulum=(4, 2, 328), append-keys=(5, 0, 410), content-rich=(16, 0, 1312)
              (bones, bodies, pose bytes)
    [T318] B: the doctored reading: single-joint-pendulum (4 bone(s), 2 rigid bod(y/ies)) reads 164 pose byte(s) and
              append-keys (5 bone(s), 0 rigid bod(y/ies)) reads 410: one bone's worth of snapshot bytes is not the
              same number in the two, so the snapshot does not hold every bone of every model

另外两份资产上"收窄"也在动（同一次对拍里读到的）：chain-pinned 6 骨 → 5，deform-after-physics 5 骨 → 3。

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `mise run build` -> `[OK] build/mmdm.exe`（exe-sha256=a08d8b46203c8ed4223cbc6ce838f3a48a9ebf167f9dbf1601d0f192957b11d6）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_314*|test_317*|test_318*'`
  -> `counts: cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T054406Z-pattern-j4.txt）。
- `mise run test --tier fast --no-build -j 4 --pattern` （我这条读数面的全部既有消费者：探针的 25 个模块 +
  dump 与快照重放那一族 + 烘焙带物理的那几个，见下）
  -> `counts: cases=365 passed=365 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T054623Z-pattern-j4.txt）。pattern 是
  `test_03_start_frame_semantics|test_05_instance_transform|test_05_physics|test_05_profile|test_06_bake|test_08_e2e|test_103_world_start_points|test_107_nothing_replays_unless_someone_names_it|test_11_rest_vs_pose|test_111_one_world_machinery_two_policies|test_141_a_run_keeps_no_window|test_141_the_command_line_declares_its_answers|test_141_the_flag_matrix_of_the_plain_commands|test_143_the_operator_api_is_a_leaf|test_15_timeline|test_172_the_bone_report_is_built_when_asked|test_248_a_multi_model_project_survives_the_round_trip|test_27_invalid_params_exit_code|test_279_a_model_can_be_taken_out|test_280_the_models_can_be_reordered|test_29_silent_flags|test_290_a_rewind_replays_the_tail|test_291_the_four_contact_scenarios_rewind|test_292_the_world_is_rebuilt_only_when_it_must_be|test_303_the_snapshot_holds_the_real_world|test_304_a_snapshot_set_that_covers_the_film|test_314..318|test_63_export_baked_vmd|test_65_physics_in_the_window|test_70_atomic_bake_products|test_72_joint_limit_guard|test_73_mode2_angular_guard|test_73_vmd_physics_byte|test_74_mmd_tools_replay|test_75_preroll|test_76_physics_hang|test_77_*（七份）|test_78_physics_fences|test_79_physics_long_range|test_80_asset_policy|test_flag_scope_sinks_into_operators`。
  整档留在主检出跑。
- `mise run lint` -> 一句也不说（`src/` 与 `fixtures/specs/` 零命中）。

### 六、留了什么旧账与判不了什么

- 本票只改遍历：快照仍按全骨存，所以**不省快照字节**（`test_318` 钉的就是"它没有缩"）。盒快照与物理报告仍是
  随世界一起建的（票 10/11）。
- 预滚仍按全骨插值（票 07）：`preroll_bone_reads` 不受本票影响。
- "收窄真的发生了"在产品面上只有那两格与写回格可读：没有一格数"每帧写了几行 `bone_pose`"。所以一个"照旧写全骨、
  只把两格改成宿主骨数"的产品会绿——本票的判据钉的是"物理声称碰了哪些骨"与"没有碰宿主骨以外的骨"，不是
  "循环真的少转了几圈"。这一点不打算用别的判据补（会变成数循环）。
- 索引本身的构建成本（一次装配里的一次线性扫）没有判据，也不该有（那是一次性的）。
- 报告现算非宿主骨那条路依赖"世界建起来的那个场景还活着"（`Impl::built_on`）：今天会话与探针都让场景活得比
  步进器久；如果以后有谁让步进器活过它的场景，这里就是悬垂指针。
- `test_318` 判的是"每根骨那份字节在各资产上是同一个数"，不是绝对值：姿态那段结构改了字段，它仍然绿（这是有意的，
  它判的是"覆盖全部骨"，不是"那份结构的形状"）。
