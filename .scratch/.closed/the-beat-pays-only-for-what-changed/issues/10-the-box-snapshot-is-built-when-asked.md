# 10: 盒快照被点名才建

**What to build:** 盒快照只在命名物理读数与烘焙时构建；关节的静态轴与限位盒按模型缓存。

**Blocked by:** 01

**Status:** resolved

- [ ] 预览重建世界时盒快照构建次数为 0（今天每次都建）。
- [ ] 命名读数逐字相同：探针的"预滚结束帧可行性"行与 bake manifest 的起始姿态可行性段，懒构建前后逐字相等。
- [ ] 同一个世界重建两次，关节静态几何只算一次（缓存命中格可见）。
- [ ] 反证：把快照退回"无条件构建"（注入），第一条必红。

## 判不了什么

不为关节几何缓存证明省了多少时间。值不变只在 miku 与既有小样机上证明。

## Report

分支 bp-physics2（基线 10df3412），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 盒快照被点名才建。两个"点"（预滚结束、可见起始帧）到达时只抄姿态——每份刚体的世界变换
   （present / position / rotation），代价 O(刚体数)，不评估任何关节几何；真正建快照（JointBoxSnapshot）推迟到
   有人点名。
   - 入口只有一个：`PhysicsStepper::feasibility(PhysicsBoxPoint)`，回答
     `PhysicsFeasibilitySnapshot{recorded, frame, boxes}`。第一次被问才把那个点的姿态过一遍关节几何并
     `++box_snapshots`，同一个点问第二次直接取缓存（不再加计数）。
   - `PhysicsRunReport` 不再持有 `has_preroll_end / preroll_end / has_start_frame / start_frame`：命名读数的
     唯一来源是 `feasibility()`。理由：报告里再放一份就是第二个真相源，而它现在已经没有写点。
   - 读者：`physics_probe` 打印的那两行"start pose feasibility"（行文一字未改，只是数据从 `feasibility()` 来），
     以及 `bake` 写 manifest 的 `start_pose_feasibility` 段（在 `evaluate_range` 收尾时点一次名）。
   - 预览（`timeline dump` 的 `--play` 与 `--scrub 30,0`，后者把世界重建一次）没有读者 → 三格全 0。
2. 关节静态几何按资产缓存。`physics_feasibility` 拆成三段：`joint_box_assets_digest(scene)`（关节与刚体的
   rest 数据、限位、名字、家族判定的输入）、`joint_box_static_geometry(scene)`（每关节算一次 frame_a / frame_b，
   即"以两颗刚体的 rest 姿态各自看关节的 rest 姿态"）、`joint_box_snapshot(geometry, poses)`（只剩当前姿态那
   一半：两次 compose、一次转置、一次欧拉分解）。求值顺序、跳过条件与累加次序与改前逐行一致。
   - 缓存在 `Impl` 里，**`reset_world()` 不清它**：世界重建时资产没变，所以几何不重算。有效性由资产
     digest 判：digest 变了（换工程、改资产）就重算。
   - 两格：第一次算 `++joint_geometry_builds`，之后每次命中 `++joint_geometry_reuses`。
3. 读数三格，各有读者：
   - `PhysicsWorldReadings::box_snapshots`（票 01 那一格，语义收窄为"真正建出来的快照份数"）；
   - `joint_geometry_builds` / `joint_geometry_reuses`（新）。
   出口两处：`physics_probe` 的 frames[] 每帧 `box_snapshots`（旧）+ 新的 `box_builds{snapshots, joint_geometry,
   joint_geometry_reuses}` 段与收尾一行 `box snapshots: built=… | joint geometry: built=… reused=…`；
   `timeline dump` 的 JSON 与那一行三格（`box_snapshots= joint_geometry_builds= joint_geometry_reuses=`）。
   读数面只加格，没有新缝：物理那几格挂在探针与 dump 上，正是"判据决定"里那两个缝。
4. 反证：`$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT=1` → 两个点一到达就建（改前的行为），产品自己打一行
   `[WARN] … TEST INJECTION …`。干净臂与注入臂走同一段建快照代码，只有"什么时候建"不同。
5. 判据：`test_359`（A 预览 0 / B 被点名才建 / C 一份几何跨世界 / D 两臂命名读数逐字相同）、`test_360`
   （反证四句）。改形 `test_314` 一条（见第二节）。

写下的注释（五处，逐条理由）：

- `src/core/physics_report.h`：`recorded` 一句——它说的是"这个点走到了没有"，不是"盒子里有没有数"（读代码只看得见
  一个 bool）。
- `src/core/physics_stepper.h`：两个点各是什么（一个枚举名 `PrerollEnd` / `StartFrame` 说不出它们对应哪一次
  报告）；三格那一句——最后两格"没人点名时是 0"是定义；`feasibility()` 那句"问才建、问两次建一次"是契约。
- `src/physics/bullet_physics_stepper_internal.h`：那一段——为什么姿态必须当场抄（世界会往前走，晚了抄不到）
  而几何可以缓存（只依赖资产），以及它凭什么跨 `reset_world` 活下来。读代码只看得见拆成两半，看不出为什么。
- `src/physics/physics_feasibility.h`：`JointBoxFrame` 一句——那 12 个 double 没有名字，说不出它们是
  "同一条关节 rest 在它两颗刚体各自的 rest 系里"。
- `src/session/timeline.h`：三格一句——这一格读 0 的意思（预览不点名）。

### 二、改判据的清单与理由

- `tests/test_314_the_physics_bones_are_counted.py`（本票唯一改形的既有判据，只动第二项的后半）：
  - 原来判什么：`frames[].box_snapshots` 在每一帧上**大于 0**（"世界自己那份报告要用，所以每建一次世界就建一次
    快照，读 0 就说明这格是个不动的计数器"），并且 3 帧与 6 帧两趟的末帧读数相同（不是每帧付）。
  - 改成判什么：帧里每一帧读 **0**（帧内没人点名），收尾打印命名读数之后由新的 `box_builds.snapshots` 读，
    要求它大于 0，并且 3 帧与 6 帧两趟相同（不是每帧付）。
  - 为什么不是弱化：原来那条"每帧都大于 0"的期望值**就是**本票要改掉的旧行为——世界一建就建快照，而探针在帧内
    并没有点名（它在收尾打印命名读数时才点），所以改后帧里为 0 是正确值，不是漏读。旧判据拦的两件事都还在：这一格
    不是空的（收尾那次点名读 2 > 0，且 359 的 B 把 2 写死成"预滚结束 + 可见起始帧"两份）；这一格不是每帧一次的
    账（两趟帧数不同、读数相同）。改后多一句旧判据没有的：帧里是 0、点名之后不是 0，这一对正是"被点名才建"。
    反证臂（`$MMDM_PHYSICS_STUCK_BONE_ACCESS`）读的那三格不含 box_snapshots，两臂仍然逐位相同，一字未改。
- 新增 `tests/test_359_the_box_snapshot_is_built_when_asked.py`：A 预览两趟（play 与"退到起始帧"）三格全 0 且世界确实
  建起来了（`physics_bodies`、`evaluations`、`rewinds`）；B 被点名那一趟帧里全 0、收尾 `box_builds=[2,1,1]`，
  产品的行与 JSON 一致，bake 的段有判过的关节；C 一份几何跨世界（干净臂 2 份快照 1 次几何 1 次命中，注入臂 4 份快照
  1 次几何 3 次命中，且 `reuses = snapshots - 1`）；D 两臂的命名读数与帧字节相同。
- 新增 `tests/test_360_the_unconditional_box_snapshot_is_red.py`：注入臂上**用 359 的同一个判词函数**判，必红并点名
  判什么 / 期望什么 / 实际拿到什么；两臂命名行、`run` 段、帧字节、`box_builds` 相同；产品自己说出这是注入。
- 没有删任何判据。

### 三、反证那一枪的原始红输出

(a) 新判据打在**改前那一版产品**上（`build/base-10.exe`：本票开工前 HEAD 10df3412 在同一棵树里 `git stash` 后
重建出来的那一份；它的 sha256 我没有记下来——文件在取完读数后被删了，这一节贴的是它的原样输出）：

    [FAIL] test_359…test_the_asked_reading_is_built_and_the_frames_pay_nothing:
      + [0, 0, 0] : the asked probe reads box_snapshots=[2, 2, 2] on its frames, expected 0 on every one of them:
        the probe names the reading once, when it writes its report, so no frame end has asked for it
    [FAIL] test_359…test_the_preview_builds_no_snapshot_at_all:
      AssertionError: the preview of a play: the product reports no whole number in 'box_snapshots' (it reads None);
        that cell is what this criterion is about        （改前那一版 dump 根本没有这一格）
    [FAIL] test_359…test_the_two_arms_read_the_same_named_reading:
      AssertionError: {} != None : the two arms read different box_builds ({} vs None)
    counts: 4 tests, 4 failed
    test_314 改形后的那一条（同一份改前产品）：
    FAIL: test_the_preroll_and_the_box_snapshots_are_not_paid_per_frame
      AssertionError: the short run: the probe's reading carries no box_builds section (it reads None): the count
        after the report asked for the named reading is what this item is about
    （同一趟里 test_314 其余四条仍绿：骨访问三格与反证都不受本票影响。）

(b) 产品级注入 `$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT=1`（同一份新构建；这是反证的主臂）：

    [WARN] $MMDM_PHYSICS_EAGER_BOX_SNAPSHOT=1: the joint box snapshot is built at every point this world reaches --
      the end of the pre-roll and the end of the first visible frame -- instead of only when the named reading or a
      bake asks for it. This is a TEST INJECTION that gives 'the box snapshot is built when somebody asks' a red arm
      whose two arms read the same bytes; no production entry point sets it.

    [T360] A: the injected preview of a play is red on the cell it froze: the injected preview of a play: reads
              box_snapshots=2, expected 0: a preview names no feasibility reading, so its world builds no joint box
              snapshot and computes no joint geometry for one
    [T360] A: the injected preview of a rewind is red on the cell it froze: … reads box_snapshots=4, expected 0 …
    [T360] B: 2 named line(s), the run block and the frame bytes are the same in the two arms;
              box_builds={'snapshots': 2, 'joint_geometry': 1, 'joint_geometry_reuses': 1} in both
    [T360] C: the injected arm names MMDM_PHYSICS_EAGER_BOX_SNAPSHOT and says TEST INJECTION; the clean arm says neither

`test_360` 要求这四句同时成立：注入时第一条必红并点名"判什么（box_snapshots）/ 期望什么（0）/ 实际拿到什么（2 或 4）"、
两臂的命名行与帧字节逐位相同、产品自己说出这是注入。同一份判词在没有注入的那一臂是绿的（`[T359] A`），
所以红的不是判据本身。

(c) 另一条产品级证据（不进仓，一次性脚本 `build/test-tmp/*`，`build/` 不入库）：同一个 argv 分别喂改前那一版与新构建，
比字节：

    探针 --model chain-hang.pmx --frames 3 --substeps 2 --preroll 2,3：
      改前 frames[].box_snapshots = [2, 2, 2]；改后 [0, 0, 0]，box_builds={'snapshots': 2, 'joint_geometry': 1,
      'joint_geometry_reuses': 1}
      两行 "start pose feasibility" 逐字相同（diff 无输出）
      两份 --output JSON 除 frames[].box_snapshots 与新增的 box_builds 段外逐键相同
    bake --model chain-hang.pmx --start 0 --end 4 --physics on --profile profiles/stable.json --substeps 2
      --preroll 2,3：
      两份 manifest.json 字节相同，sha256=c28cf8316769c0af673077b8e249ef1efc355ad629116fbeb8160fb5a980b8bc

这就是"只许晚建、不许变值"的实测依据：命名读数在改前改后、干净臂注入臂四种组合下都是同一份字节。

### 四、关键读数长什么样（这一趟真跑的）

    [T359] A: preview box cells [0, 0, 0] (play) and [0, 0, 0] (a rebuild, rewinds=1) with physics_bodies=2
    [T359] B: frames read box_snapshots=[0, 0, 0], then the report asks: box_builds={'snapshots': 2,
              'joint_geometry': 1, 'joint_geometry_reuses': 1} | [INFO] box snapshots: built=2 | joint geometry:
              built=1 reused=1 (a snapshot is built when the named reading or a bake asks for it, and the joint
              geometry it is made of belongs to the scene's assets, so every later snapshot of the same assets
              reuses it)
    [T359] C: box_builds clean={'snapshots': 2, 'joint_geometry': 1, 'joint_geometry_reuses': 1}
              eager(one rebuild)={'snapshots': 4, 'joint_geometry': 1, 'joint_geometry_reuses': 3}
    [T359] D: the two arms' named lines are the same 2 line(s), the baked manifests are the same 2204 byte(s) and
              the frame bytes are the same
    [T360] A/B/C: 见第三节

dump 那一行（`timeline dump --play 0-6` 与 `--scrub 30,0`）：

    … report_builds_bodies=2 report_builds_joints=1 report_builds_bones=0 box_snapshots=0 joint_geometry_builds=0
      joint_geometry_reuses=0 …
    （重建那一趟：report_builds_bodies=4 rewinds=1 evaluations=32 box_snapshots=0 joint_geometry_builds=0
      joint_geometry_reuses=0）

探针的两行命名读数（改后，与改前逐字相同）：

    [INFO] start pose feasibility (zero tolerance, the boxes come from the asset), pre-roll end frame 0:
           translation 4/5 out of range (worst スプリング2 0.047961 units) | angular 0/0 out of range (worst  0.000 deg)
    [INFO] start pose feasibility (zero tolerance), visible start frame 0: translation 4/5 out of range
           (worst スプリング2 0.050520 units) | angular 0/0 out of range (worst  0.000 deg)

bake 的 manifest 段（两臂字节相同）：`"start_pose_feasibility": {"tolerance": 0, "preroll_end": {"frame": 0,
"translation": {"judged": 5, "violating": 4, "worst_excess": 0.047960531, "worst_joint": "スプリング2",
"worst_axis": 1}, …}, "start_frame": {… "worst_excess": 0.0505195968 …}}`——两条出口报的是同一组数（探针那一行
的 4/5、0.047961 / 0.050520 与它逐位对上，只是行文不同）。

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `mise run build` -> `[OK] …build/mmdm.exe`（exe-sha256=a8c15506c8ff55b283a62c021050038e0d4f03206656b9e21974b68aca5ad8a3）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_314*|test_359*|test_360*'`
  -> `counts: cases=12 passed=12 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T132141Z-pattern-j3.txt）。
- `mise run test --tier fast --no-build -j 3 --pattern`（我这两处读数面的全部既有消费者：探针的 25 个模块 +
  dump 与快照重放那一族 + 烘焙带物理的那几个 + 01/06/07 那几张票的判据）
  -> `counts: cases=393 passed=393 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T132438Z-pattern-j3.txt）。pattern 是
  `test_03_start_frame_semantics|test_05_instance_transform|test_05_physics|test_05_profile|test_06_bake|test_08_e2e|test_103_world_start_points|test_107_nothing_replays_unless_someone_names_it|test_11_rest_vs_pose|test_111_one_world_machinery_two_policies|test_141_a_run_keeps_no_window|test_141_the_command_line_declares_its_answers|test_141_the_flag_matrix_of_the_plain_commands|test_143_the_operator_api_is_a_leaf|test_15_timeline|test_172_the_bone_report_is_built_when_asked|test_248_a_multi_model_project_survives_the_round_trip|test_27_invalid_params_exit_code|test_279_a_model_can_be_taken_out|test_280_the_models_can_be_reordered|test_29_silent_flags|test_290_a_rewind_replays_the_tail|test_291_the_four_contact_scenarios_rewind|test_292_the_world_is_rebuilt_only_when_it_must_be|test_303_the_snapshot_holds_the_real_world|test_304_a_snapshot_set_that_covers_the_film|test_314*|test_315*|test_316*|test_317*|test_318*|test_333*|test_334*|test_344*|test_345*|test_346*|test_359*|test_360*|test_63_export_baked_vmd|test_65_physics_in_the_window|test_70_atomic_bake_products|test_72_joint_limit_guard|test_73_*|test_74_mmd_tools_replay|test_75_preroll|test_76_physics_hang|test_77_*|test_78_physics_fences|test_79_physics_long_range|test_80_asset_policy|test_flag_scope_sinks_into_operators`。
  整档留在主检出跑。
- 一趟作废的整跑（有理由，不是"碰巧红"）：build/test-results/20261030T131857Z-pattern-j3.txt 读
  `counts: cases=120 passed=71 failed=0 errored=0 skipped=0 unknown=49 => not green`，49 例的理由全是
  "worker died with rc=2 … the sources changed while the run was going"——我在那一趟进行中删掉了 test_360 里一个
  没用到的 import，违反了"一趟整跑在跑的时候不许改 tests/ 里的文件"。那一趟一条判定都不作数，上面那两行是改完之后
  重跑的。
- `mise run lint` -> 一句也不说（`src/` 与 `fixtures/specs/` 零命中）。
- 判据自己的读数：[T359] A/B/C/D 与 [T360] A/B/C 见上两节。

### 六、留了什么旧账与判不了什么

- 不为关节几何缓存证明省了多少时间：本票一格墙钟也没有，票面的"判不了什么"照旧。
- "同一个世界重建两次，几何只算一次"这一条在**注入臂**上读：干净臂在重建之前没有人点名（这正是本票要的），所以
  它只有重建之后那个世界的两份快照（`snapshots=2, geometry=1, reuses=1`）——重建没有让计数变多，但"重建前后都没有
  重算"这件事只有在两个世界都被点名的注入臂上看得见（`snapshots=4, geometry=1, reuses=3`）。两臂都满足
  `geometry_builds=1`。
- 预览那一趟"今天每次都建"的旧值在产品面上读不到（改前那一版 `timeline dump` 没有这三格）：改前每个世界建两份
  快照是探针帧里那一格读出来的（`[2, 2, 2]`），预览付的就是这两份；今天由注入臂在预览上读出 2（play）与 4（一次重建）。
- 姿态那一半仍然要抄：每个点 O(刚体数) 的一小段拷贝留在预览的账上（它当场不抄，之后世界就走过去了，抄不回来）。
  这一票省掉的是关节几何那一半（三角与矩阵、每次一份名字副本）；"零代价"只对那一半成立。
- 读数的口径收窄了一处：`box_snapshots` 从"每到一个点建一次"变成"真正建出来的份数"，因此探针帧里读 0。票 01 那格
  的语义写在 `physics_stepper.h` 的注释里（旧定义留着就是第二个真相源）。
- 不判 `bake` 那条路的时序（它在 `evaluate_range` 收尾点名一次，读数不丢）；不判换工程/改资产时那一次重算真会
  发生（digest 变了才重算，这一条今天没有判据——要判它得先有一个"改资产"的产品面）。
- 资产 digest 用的是仓里既有的 FNV 混合（`physics_inputs.h` 那一套），碰撞概率与"世界输入变了没有"那条既有判断
  同源；没有第二套哈希。
