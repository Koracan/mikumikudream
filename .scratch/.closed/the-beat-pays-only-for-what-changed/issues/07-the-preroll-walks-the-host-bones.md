# 07: 预滚只走宿主骨

**What to build:** 预滚只处理宿主骨；没有刚体的模型整段跳过。

**Blocked by:** 06

**Status:** resolved

- [ ] 预滚插值的骨访问次数（01 那一格）与宿主骨数成正比，不再与总骨数乘步数成正比：同一工程把骨数翻倍而刚体不变时，这一格不变。
- [ ] 没有刚体的模型在预滚里一次都不被访问（跳过计数各加一）。
- [ ] 预滚结束的姿态与世界与今天逐位相同（既有的预滚与烘焙判据不改）。
- [ ] 反证：把预滚退回"全部骨"（注入），第一条必红。

## 判不了什么

rest_pose 与 blend_target 仍是全骨数组（C3 在射程外），所以内存不降，只省遍历。预滚的步数本身不在这一票。

## Report

分支 bp-physics（基线 9803e845：01/02/03/06/12 都已合入 main），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 预滚只插值宿主骨（`src/physics/bullet_physics_stepper_preroll.cpp`）：`Impl::apply_blend_pose` 从"每个模型的每根骨"
   换成"06 那张索引 `host_bones[model]` 里的那几根骨"；一份刚体都没有的模型 `host_bones` 是空的，于是一根骨都不读。
   插值那一段抽成 `blend_one(model, bone)`，干净臂与注入臂走同一段代码，只有循环边界不同。
   `rest_pose` 与 `blend_target` 一个字节没动：`capture_blend_target` 仍把全骨抄一份（见第六节第一条）。
2. 验收点一（与宿主骨数成正比，总骨数翻倍它不动）：`test_333` 的 A。两份样机由本模块写 spec、由产品自己的
   `generate_fixtures` 写出来（落 `build/test-tmp/t333-preroll-host-bones-333/`）：`base` 4 根骨、`wide` 8 根骨
   （多出来的四根一根刚体都不挂）、两份刚体挂在同样那两根骨上（`bone.arm` 的 follow-bone 球、`bone.neck` 的
   physics 胶囊）。读数 12 与 12——骨数翻倍它不动；"每根骨都插值"在这一趟预滚上分别是 24 与 48。
   同一条里也钉了上界（宿主骨数 × 这一趟最多摆几次）与"每一帧都是同一个数"。
3. 验收点二（零刚体的模型一次都不被访问）：`test_333` 的 B。两模型工程（`base` + `free`：5 根骨、零刚体）上这一格
   仍是 12，与 `base` 单独跑一遍相同；`models_skipped` 是 1；`free` 的 5 根骨仍在报告里各占一行（报告没有跟着
   遍历一起收窄）。
4. 验收点三（姿态与世界与今天逐位相同）：既有预滚与烘焙判据一字未改（第五节那条 pattern 里有
   `test_75_preroll`、`test_06_bake`、`test_72`/`test_73_*`、`test_77_*`、`test_78`、`test_79`、
   `test_303`/`test_304` 等，全绿）。另加一条两二进制对拍（`build/cmp07.py`，一次性脚本，`build/` 不入库）：
   改前那一版（`build/base-07.exe`，就是 HEAD 的构建）与这一版跑同样 16 条命令，除探针文件里
   `preroll_bone_reads` 那一格与两处墙钟（解析 ms、`capture_ms`）以外，产物逐字节相同——12 条探针（含
   `--ground-truth` 的骨世界矩阵流、`--model2`、`--start 2`、`--sample_every 2`、`--bones off`、
   `--continue_substeps`、`$MMDM_PHYSICS_NO_POSE_SEED`、带旋转的实例变换）、2 次 bake（manifest 与烘焙产物）、
   2 次 `timeline_dump`（帧缓存开与关）。
5. 验收点四（反证）：`test_334`。`$MMDM_PHYSICS_ALL_BONES=1` 让索引退回"每个模型的每根骨"，于是预滚也退回全部骨：
   注入臂读 24/48，333 的两条判词在注入臂上必红并点名判什么/期望什么/实际拿到什么；两臂的帧（刚体行、骨行）与
   `--ground-truth` 逐位相同；产品自己那行 `[WARN] ... TEST INJECTION ...` 也扩到点名"预滚"这一臂
   （`src/physics/bullet_physics_stepper_assembly.cpp`）。注入本身的记账没变，06 的 `test_317` 仍绿。
6. 判不了什么那两条仍然成立：`rest_pose`/`blend_target` 仍是全骨数组（`capture_blend_target` 一个字节没动），
   预滚的步数本身没动（`settling.steps` 仍是 blend + hold，`test_75` 的步数判据照旧）。

写下的注释（三处，逐条理由）：

- `src/physics/bullet_physics_stepper_preroll.cpp`：一句"世界不驱动的那几根骨为什么不在这里插值"。读代码只看得见
  循环边界窄了，看不出"它们留在建世界那份种子上的值仍然是对的"——报告问 refresh 要那一份，摆放与写回只碰宿主骨。
- `src/core/physics_stepper.h`：`preroll_bone_reads` 那句定义从"骨行"换成"宿主骨行"。旧定义在这一票之后是错的，
  留着就是第二个真相源（06 换 `bones_touched` 时同一条理由）。
- `src/physics/bullet_physics_stepper_assembly.cpp`：注入那行告警多一句"刷新写的与预滚插值的都是全部骨"，否则它
  只说对了一半的事。

### 二、改判据的清单与理由

本票没有改形任何一条既有判据。

- `tests/test_314_the_physics_bones_are_counted.py` 读的正是这一格，它钉的两条口径是"预滚关掉时读 0"与"有预滚时
  读 > 0、且与帧数无关"。这一票把同一趟读数的 54 变成 12（`[T314] B: preroll_bone_reads 0 without a pre-roll,
  54 with 2,3` -> `12 with 2,3`），两条口径都仍然成立，所以不需要改。它从来没有钉过"每根骨各算一次"那个数。
- 票 06 的 `test_317` / `test_318`、票 01 的 `test_315` / `test_316`：一字未动，全绿。

### 三、反证那一枪的原始红输出

(a) 新判据打在**改前那一版产品**上（`build/base-07.exe`，exe-sha256=7b2326e3fc7f83c97d906a097a7db13f8d94020d82eff008f9cdd1ab44f80845）：

    [FAIL] test_333...ThePrerollWalksTheHostBones.test_the_doubled_bone_count_costs_nothing
    'the four-bone model: preroll_bone_reads=[24, 24, 24], expected at most 12 (the 2 host bone(s) of the model that
    holds the rigid bodies, times the 6 time(s) this pre-roll of 2,3 can put a pose in place: 2 blend step(s) + 3 hold
    step(s) + the one that puts the target pose in place): got 24'
    'the eight-bone model: preroll_bone_reads=[48, 48, 48], expected at most 12 (...): got 48'
    'the eight-bone model: preroll_bone_reads=48 on frame 0, expected 24 (the reading of the arm this one adds bones or
    a model to): got 48'        （frame 1、frame 2 同）
    [FAIL] test_333...TheModelWithoutBodiesIsNotVisited.test_the_free_model_adds_no_bone_access
    'the two-model project: preroll_bone_reads=[54, 54, 54], expected at most 12 (...): got 54'
    'the two-model project: preroll_bone_reads=54 on frame 0, expected 24 (...): got 54'

    同一趟里没有别的东西变红：`test_333` 的两条就是本票新要的那两件事。

(b) 产品级注入 `$MMDM_PHYSICS_ALL_BONES=1`（同一份新构建；这是反证的主臂）：

    [WARN] $MMDM_PHYSICS_ALL_BONES=1: the index this world drives is deliberately every bone of every model instead of
    the bones that carry a rigid body, so the bones its refresh writes and the bones its pre-roll interpolates are
    every bone, ... This is a TEST INJECTION that gives 'physics touches only its host bones' and 'the pre-roll walks
    the host bones' their red arms; no production entry point sets it.

    [T334] A: injected base reads=24 and wide=48 (clean: 12 and 12); the red names: the injected base model:
              preroll_bone_reads=[24, 24, 24], expected at most 12 (...): got 24
    [T334] B: injected two-model reads=54 and models_skipped=0 (clean: 12 and 1)
    [T334] C: 3 frame(s) of 2 rigid body row(s), 9 bone row(s) and 1014 ground-truth byte(s): byte for byte the same
              in the two arms
    [T334] D: the injected arm names MMDM_PHYSICS_ALL_BONES and says TEST INJECTION; the clean arm says neither

同一份判据在没有注入的那一臂是绿的（`[T333] A/B`），所以红的不是判据本身。`test_334` 的四条要求这四句同时成立：
注入时第一条必红并点名字段/期望/实际、这一格正是"全部骨"的价（`注入 × 宿主骨数 = 干净 × 总骨数`，与预滚摆几次
无关）、两臂帧与骨世界矩阵流逐位相同、产品自己说出这是注入。

(c) 同一批新判据打在改前那一版上还有一条红的形态（那条等式两臂都是"全部骨"，所以它读成 24 = 24）：

    'the injected base model reads preroll_bone_reads=24 and the clean arm 24, over 4 bone(s) of which 2 carry a rigid
    body: expected the injected arm to pay every bone, i.e. 48 (clean x 4 / 2): got 24'
    'the injected wide model ... over 8 bone(s) ... i.e. 192 (clean x 8 / 2): got 48'

### 四、关键读数长什么样（这一趟真跑的）

    [T333] A: preroll_bone_reads=12 on 4 bone(s) and 12 on 8 bone(s) (host bones [1, 2], ceiling 12, the whole model
              would cost 24)
    [T333] B: preroll_bone_reads=12 with the model without bodies and 12 without it (that model keeps 5 bone row(s)
              of its own in the report; host bones [1, 2])
    [T334] A/B/C/D: 见第三节
    [T314] B: preroll_bone_reads 0 without a pre-roll, 12 with 2,3; box_snapshots 2 over 3 frame(s) and 2 over 6

改前那一版在同一批样机上的读数（`build/base-07.exe`）：4 骨 24、8 骨 48、两模型 54、`[T314] B` 54；注入臂与
干净臂同值。

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `mise run build` -> `[OK] build/mmdm.exe`（exe-sha256=d325459fa9e45b76abdf78766cb3c8bc60bd9554702b8efcb959068c97f371e9）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_333*|test_334*'`
  -> `counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T102725Z-pattern-j4.txt）。
- `mise run test --tier fast --no-build -j 4 --pattern`（这一格读数面的既有消费者：探针的 25 个模块 + dump 与快照
  重放那一族 + 烘焙带物理的那几个）
  -> `counts: cases=371 passed=371 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T102708Z-pattern-j4.txt）。pattern 是
  `test_03_start_frame_semantics|test_05_instance_transform|test_05_physics|test_05_profile|test_06_bake|test_08_e2e|test_103_world_start_points|test_107_nothing_replays_unless_someone_names_it|test_11_rest_vs_pose|test_111_one_world_machinery_two_policies|test_141_a_run_keeps_no_window|test_141_the_command_line_declares_its_answers|test_141_the_flag_matrix_of_the_plain_commands|test_143_the_operator_api_is_a_leaf|test_15_timeline|test_172_the_bone_report_is_built_when_asked|test_248_a_multi_model_project_survives_the_round_trip|test_27_invalid_params_exit_code|test_279_a_model_can_be_taken_out|test_280_the_models_can_be_reordered|test_29_silent_flags|test_290_a_rewind_replays_the_tail|test_291_the_four_contact_scenarios_rewind|test_292_the_world_is_rebuilt_only_when_it_must_be|test_303_the_snapshot_holds_the_real_world|test_304_a_snapshot_set_that_covers_the_film|test_314*|test_315*|test_316*|test_317*|test_318*|test_333*|test_334*|test_63_export_baked_vmd|test_65_physics_in_the_window|test_70_atomic_bake_products|test_72_joint_limit_guard|test_73_*|test_74_mmd_tools_replay|test_75_preroll|test_76_physics_hang|test_77_*|test_78_physics_fences|test_79_physics_long_range|test_80_asset_policy|test_flag_scope_sinks_into_operators`。
  整档留在主检出跑。
- `mise run lint` -> 一句也不说（`src/` 与 `fixtures/specs/` 零命中）。
- 两二进制对拍（`py build/cmp07.py`）-> `commands compared: 16` / `problems: 0`。

### 六、留了什么旧账与判不了什么

- 只省遍历不省存储：`rest_pose`、`blend_target` 仍是全骨数组，`capture_blend_target` 仍把全骨抄一份，快照仍按
  全骨存/取（`test_318` 仍绿）。这一票不降内存，C3 在射程外。
- 预滚的步数本身没动：`--preroll 2,3` 仍是 6 次摆姿态（`settling.steps` 的既有判据照旧）。
- "预滚少读几根骨"在产品面上只有这一格可读：一个"照旧读全骨、只把这一格写成宿主骨数"的产品会绿。这一票不用
  数循环的判据补它；能夹住它的是 `test_334` 那条比值等式（注入臂 = 干净 × 总骨数 / 宿主骨数）与 333 的骨数翻倍
  臂——它们判的是这一格与骨数的关系，不是循环圈数。
- 不判"宿主骨以外的骨在预滚里没有被写"：06 的 `test_317` 判写回格，本票 `test_334` 的 C 臂判两臂帧字节逐位相同；
  没有一格直接数 `bone_pose` 被写了几行。
- 索引本身的构建成本（一次装配里的线性扫）没有判据，与 06 同一条。
