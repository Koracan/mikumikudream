# 11: 物理报告被点名才建

**What to build:** 物理报告的刚体、关节、骨三族全部懒构建；给一个不构造报告就能答出的刚体条数；运行读数只读那个条数；把"只给计数"与"要报告内容"拆成两个入口。

**Blocked by:** 01

**Status:** resolved

- [ ] 预览重建世界时不构造刚体与关节两族（两格构建次数为 0；今天至少跑两圈）。
- [ ] 只读条数的那条路不触发骨报告（三格构建次数全为 0）——既有"零构建"那条臂口径不变。
- [ ] 报告被点名时内容与今天逐字相同（探针 JSON、dump 的物理条数、bake manifest）。
- [ ] 反证：把运行读数退回"读刚体条数顺带建报告"（注入），第二条必红。

## 判不了什么

报告一旦被点名仍是全量构建，这一票只挪"什么时候建"。条数不提供逐类型细分。

## Report

分支 bp-physics（基线 923cd76b，即本票开工后把 main 合进来的那一次：票 10 的盒快照与 `feasibility()` 已在其中），
本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 刚体与关节两族不再随世界一起建。
   - `build_body` 只建 Bullet 的那颗刚体、`build_joint` 只建那条约束；两族的行改在 `report()` 第一次被问时由
     `Impl::build_body_rows` / `Impl::build_joint_rows` 组装（新文件 `src/physics/bullet_physics_stepper_report.cpp`）。
   - 行的每一格里只有一半是"建世界时才知道"的：质量、初始位姿、初始速度挂在 `BodyBinding::row`（`BodyRowSeed`）；
     其余是资产（名字、模式、形状、宿主骨、碰撞组/掩码、四份文件值）加上 Bullet 造出来的有效值（有效阻尼/摩擦/弹性）。
     关节行整行都是资产加上"世界当时有没有把那两颗刚体建成"（`find_body`），两样在被点名时都还在。
   - 关节那张映射表从 `build_joint` 的 if 链挪进 `the_row_of_a_joint(joint)`（纯函数，回答 kind / mapping /
     approximate / note）；`build_joint` 按同一个 kind 建约束，所以"建出来的约束"与"行里说的映射"仍然是一处事实。
   - 三格构建次数口径不变（票 01 的"每落一行加一"），写点跟着行走：从建世界挪到建行。
   - `report_.warnings` 一点没动：夹取与非有限的警告仍在建世界时按原次序发出（它们说的是 Bullet 造出来的事实）。
2. "只给计数"与"要报告内容"两个入口分开，写进头文件：`physics_body_count(scene)` 是前者（一份报告也不建），
   `PhysicsStepper::report()` 是后者。dump 与探针的条数读的是前者（票 01 已接好），这一票把后者的三族都挪到"被问才建"。
3. 预览（dump 的 `--play` 与"退回去"）不付这四格：世界建一次或两次，三族都是 0（T363 的 A/B）。
4. 新增一格读数 `PhysicsWorldReadings::world_builds`（"这个世界建起来几次"：首发算一次，之后每次重建再算一次），
   出口是 timeline dump 的 JSON `world_builds` 与那一行 `world_builds=`。加它的理由：改前有两条既有判据
   （`test_344`/`345`/`346`）拿 `report_builds.bodies / physics_bodies` 当"世界建了几次"的代理，这一票把代理拿掉了；
   与其把那三条改成 `rewinds + 1`（那会让"没有重建"与"只建过一次"变成同一条读数的同义反复），不如让产品直接说出
   它建了几次世界。读者：`test_344`/`345`/`346`（断言一字未动）、`test_363`、`test_364`、`test_315`。
5. 反证：`$MMDM_PHYSICS_EAGER_REPORT=1` 让世界建起来时把刚体与关节两族一起建好（正是改前的形状），产品自己在
   `Impl::build` 里 warn_once 一行 `[WARN] … TEST INJECTION …`。
6. 判据：`test_363`（A 预览两趟都不建 / B 只读条数那条路三格全 0 / C 被点名时行等于资产声明的行）、
   `test_364`（注入四句 + 改答案那一句，判词函数就是 363 的同一份）。改形 4 条既有判据（见第二节）。

写下的注释（六处，逐条理由）：

- `src/physics/bullet_physics_stepper_internal.h`：`BodyRowSeed` 一句"哪一半只有建世界时答得出"——读代码只看得见
  几个字段被赋值，看不出为什么这几格不能晚点再算；`body_rows_dirty/joint_rows_dirty` 一句"世界重建就重新欠这两族"
  ——这两个标志与本票的中心（什么时候建）是同一件事；`JointMapping/JointRowShape/the_row_of_a_joint` 一句"映射在
  这里选，所以建出来的约束与行里说的映射是一处事实"——否则后来的人会在两处各写一张表。
- `src/physics/bullet_physics_stepper_report.cpp`：一段说这两族在这里组装、种子在建世界时留下——不写的话读者会以为
  行是世界建的时候建的，而这一票正好反过来。
- `src/core/physics_stepper.h`：`world_builds` 一句（这一格数什么、读它不建东西）；`PhysicsReportBuilds` 一句（三族
  都是被点名才建）；`physics_body_count` 一句（它是只给计数的那个入口）。
- `src/core/physics_report.h`：三族那一句（它们在被点名之前是空的）——这是 `report()` 返回值的契约，不在代码里说。
- `src/session/timeline.h`：`world_builds` 那一格一句（首发与重建都算，与 `rewinds` 不是一回事）。
- `src/physics/bullet_physics_stepper.cpp`：`report()` 里一句"这是建报告的入口，只读条数的路不走这里"——这个函数
  里只看得到两行 `if`，看不出它就是那一刀。

### 二、改判据的清单与理由

- `tests/test_315_the_physics_report_is_counted.py`（C 那一项的后半 + 文件头第二三段）：
  - 原来判什么：dump 有世界那一趟 `report_builds.bodies/joints` **大于 0**（"世界建起来了，那一族就跟着建"），
    `bones` 是 0。
  - 改成判什么：有世界那一趟三格**全 0**，并且同一份读数里的 `world_builds >= 1`（世界真的建起来了）；`bones` 仍是 0；
    没有世界那一趟三格全 0、两趟的 `physics_bodies` 相同（这两句一字未动）。
  - 为什么不是弱化：旧的那句期望值**就是**本票要拿掉的行为；旧判据拦的两件事都还在（三格在 dump 里读得到、
    `physics_bodies` 不需要报告就答得出），而"三格会动"由同一个模块的第一项继续守着（探针要报告那一趟三格都 > 0，
    同一趟读数里读到）。新加的那句是旧判据说不出来的：世界建了 N 次、报告一格都没建。
- `tests/test_344_an_edit_that_misses_physics.py`、`test_345_an_edit_on_a_frame_the_world_is_not_on.py`、
  `test_346_the_bones_above_the_hosts.py`（三条各一处 `world_builds(data)` 助手，断言一字未动）：
  - 原来判什么：`report_builds.bodies // physics_bodies` 当"世界建了几次"。
  - 改成判什么：读 dump 新那一格 `world_builds`。
  - 为什么不是弱化：这三条要的是"世界建了几次"，不是"报告的行建了几行"；旧写法是拿报告行数当代理，代理被本票
    拿掉后换成说同一件事的读数。没有退成 `rewinds + 1`：那会把"没有重建"与"只建过一次"压成一条读数，正是旧写法
    用两份读数对账时避免的事。
- `tests/test_172_the_bone_report_is_built_when_asked.py`：**没有改**。`--bones off` 那一臂仍然读 `bones=1`
  （探针收尾仍然要报告），eager 臂仍然 > 1；跑下来绿。
- 没有删任何判据。

### 三、反证那一枪的原始红输出

(a) 新判据打在**改前那一版产品**上（同一棵树、合并 main 之后、本票动手前重建的那一份 `build/base-11.exe`，
sha256=`f8a7f28ea39b9ff4f8fe2be4e1e7a4648f447e35bd03e841d26d9bbd54a2664f`；原样输出）：

    FAIL: test_the_count_only_path_builds_no_bone_report
    AssertionError: Lists differ: ['the preview of a play: report_builds.bod[585 chars]ded'] != []
    First extra element 0: 'the preview of a play: report_builds.bodies reads 2, expected 0: a reading that only
      wants the count asks for no report family, the per-bone one included'
    the preview of a play: report_builds.joints reads 1, expected 0: a reading that only wants the count asks for no
      report family, the per-bone one included
    the preview of a rewind: report_builds.bodies reads 4, expected 0: a reading that only wants the count asks for
      no report family, the per-bone one included
    the preview of a rewind: report_builds.joints reads 2, expected 0: …

    FAIL: test_the_preview_builds_no_rigid_body_or_joint_row
    AssertionError: the preview of a play: the reading carries no whole number in 'world_builds' (it reads None):
      this arm needs to know the world was really built before it can say the report was not

    同一份判据的第三项（被点名时行等于资产）在改前那一版上仍然绿
      （[T363] C: 2 rigid body row(s) and 1 joint row(s) equal the assets' own rows; report_builds={'bodies': 2,
      'joints': 1, 'bones': 3}），所以红的不是判据本身。

(b) 产品级注入 `$MMDM_PHYSICS_EAGER_REPORT=1`（同一份新构建；这是反证的主臂，判词函数是 363 的同一份）：

    [T364] A: the injected preview: report_builds.bodies reads 4, expected 0: a preview asks for no report, so the
              world builds no bodies row even though it was built 2 time(s) (2 rigid bod(y/ies) in the scene)
    [T364] B: the injected count path: report_builds.bodies reads 4, expected 0: a reading that only wants the count
              asks for no report family, the per-bone one included | the injected count path, bone family:
              report_builds.bones reads 3, expected 0: a reading that only wants the count asks for no report family,
              the per-bone one included
    [T364] C: 98 dump cell(s) and 17 probe key(s) identical; bake wrote ['chain-hang_baked.vmd', 'manifest.json']
              byte for byte in both arms
    [T364] D: [WARN] $MMDM_PHYSICS_EAGER_REPORT=1: the rigid body and joint rows of the run report are built with
              the world instead of when somebody asks for the report, … This is a TEST INJECTION …
    [T364] E: a doctored reading: report_builds.bodies reads 2, expected 0: a preview asks for no report, so the
              world builds no bodies row even though it was built 2 time(s) (2 rigid bod(y/ies) in the scene)

`test_364` 要求这五句同时成立：注入时第一条与第二条必红并点名"判什么（report_builds.bodies / .joints /
.bones）/ 期望什么（0）/ 实际拿到什么（4 / 2 / 3）"；骨那一格的红由票 01 的那支注入
（`$MMDM_PHYSICS_EAGER_BONE_REPORT=1`，它让骨那一族在每帧收尾重建）读出来，于是三格各有一次红；两臂的 dump 读数除
`report_builds` 与日志里那几行墙钟（"parsed in … ms"）以外逐位相同，探针的报告内容除它自己那一行注入警告以外逐位
相同，bake 的 manifest 与烘焙出来的 VMD 逐字节相同；产品自己说出这是注入。同一份判词在干净那一臂上是绿的
（`[T363] A/B`），所以红的不是判据本身。

(c) 另一条产品级证据（不进仓，`build/t11/*`，`build/` 不入库）：同一个 argv 分别喂改前那一版与新构建，比字节：

    探针 --model single-joint-pendulum.pmx --model2 append-keys.pmx --frames 3 --substeps 2 --preroll 2,3：
      两份 --output JSON 的差异清单为空（逐键逐值相同），report_builds={'bodies': 2, 'joints': 1, 'bones': 3}
    bake --model chain-hang.pmx --start 0 --end 4 --physics on --profile profiles/stable.json --substeps 2 --preroll 2,3：
      manifest.json 2092 字节逐字节相同 sha256=ec70da0c5b2e28ebafc83be5e1b3b3b445d53e30a1700f5688d643c958aeffc8
      chain-hang_baked.vmd 2849 字节逐字节相同 sha256=efc246ec9237b8a41214c2fd0a827899eec60fa97277fb1281c6942e30993eec
    dump --scrub 0,1,0 --no-frame-cache --world-snapshots=off：
      两份 JSON 只差两处——新增的 world_builds（改前那一版没有这一格）与 report_builds
      （{'bodies': 4, 'joints': 2, 'bones': 0} → {'bodies': 0, 'joints': 0, 'bones': 0}）；
      physics_bodies 两版都是 2。

这就是"只许晚建、不许变值"的实测依据：报告被点名时读到的内容在改前改后、干净臂注入臂四种组合下都是同一份字节。

### 四、关键读数长什么样（这一趟真跑的）

预览两趟（single-joint-pendulum.pmx + .vmd）：

    --play 0-2                           world_builds=1 report_builds_bodies=0 report_builds_joints=0 report_builds_bones=0 physics_bodies=2
    --scrub 0,1,0 --no-frame-cache --world-snapshots=off
                                         world_builds=2 report_builds_bodies=0 report_builds_joints=0 report_builds_bones=0 physics_bodies=2
    --profile none --scrub 0             world_builds=0 report_builds={0,0,0} physics_bodies=2

探针（两模型、3 帧、预滚 2,3 —— 报告被点名的那一趟）：

    report builds: bodies=2 joints=1 bones=3 | rigid bodies (counted from the assets, no report built for it)=2 |
      every one of the three families is built when somebody asks for the report, never with the world, so this
      line says which of them this run asked for
    box snapshots: built=2 | joint geometry: built=1 reused=1 …

bake（chain-hang + stable + 预滚 2,3）的 manifest 与 VMD 见第三节 (c)：与改前逐字节相同。

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `mise run build` → `[OK] …build/mmdm.exe`（sha256=`d87de3c007489ae562dd027f7bca4eb61f9b0cde8b8058b449e518932759b4a7`）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_363*|test_364*|test_315*|test_172*'`
  → `counts: cases=14 passed=14 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T135617Z-pattern-j4.txt）。
- `mise run test --tier fast --no-build -j 4 --pattern`（我这四处读数面的全部既有消费者：探针与 dump 那一族 +
  快照重放 + 烘焙带物理的那几个 + 01/06/07/08/09/10 那几张票的判据 + 本票两条）
  → `counts: cases=412 passed=412 failed=0 errored=0 skipped=0 unknown=0 => green`
  （build/test-results/20261030T135439Z-pattern-j4.txt）。pattern 是
  `test_03_start_frame_semantics|test_05_instance_transform|test_05_physics|test_05_profile|test_06_bake|test_08_e2e|test_08_manifest|test_103_world_start_points|test_107_nothing_replays_unless_someone_names_it|test_11_rest_vs_pose|test_111_one_world_machinery_two_policies|test_141_a_run_keeps_no_window|test_141_the_command_line_declares_its_answers|test_141_the_flag_matrix_of_the_plain_commands|test_143_the_operator_api_is_a_leaf|test_15_timeline|test_172_the_bone_report_is_built_when_asked|test_248_a_multi_model_project_survives_the_round_trip|test_27_invalid_params_exit_code|test_279_a_model_can_be_taken_out|test_280_the_models_can_be_reordered|test_29_silent_flags|test_290_a_rewind_replays_the_tail|test_291_the_four_contact_scenarios_rewind|test_292_the_world_is_rebuilt_only_when_it_must_be|test_303_the_snapshot_holds_the_real_world|test_304_a_snapshot_set_that_covers_the_film|test_314*|test_315*|test_316*|test_317*|test_318*|test_333*|test_334*|test_344*|test_345*|test_346*|test_359*|test_360*|test_363*|test_364*|test_63_export_baked_vmd|test_65_physics_in_the_window|test_70_atomic_bake_products|test_72_joint_limit_guard|test_73_*|test_74_mmd_tools_replay|test_75_preroll|test_76_physics_hang|test_77_*|test_78_physics_fences|test_79_physics_long_range|test_80_asset_policy|test_flag_scope_sinks_into_operators`。
  整档留在主检出跑。
- 一趟作废的整跑（有理由，不是"碰巧红"）：build/test-results/20261030T135118Z-pattern-j4.txt 读
  `counts: cases=272 pass=237 fail=0 error=0 skip=0 unknown=35`，35 例的理由全是 "worker … died with rc=2 … the
  sources changed while the run was going"——我在那一趟进行中改了 test_363，违反了"一趟整跑在跑的时候不许改 tests/
  里的文件"。那一趟一条判定都不作数，上面那两行是改完之后重跑的。
- `mise run lint` → 一句也不说，rc=0（`src/` 与 `fixtures/specs/` 零命中）。
- 判据自己的读数：[T363] A/B/C、[T364] A/B/C/D/E、[T315] A/B/C 见上两节。

### 六、留了什么旧账与判不了什么

- 报告一旦被点名仍是全量构建（票面照旧）：探针收尾问一次报告就把三族都建起来，所以"三族懒"省下的是"没人问的
  那几条路"，不是"问起来更便宜"。条数不提供逐类型细分。
- 判不了"与改前那一版逐字相同"的全部：仓里的判据比的是同一个二进制内部两种构建时机（`test_364` 的 C）与"行等于
  资产"（`test_363` 的 C）；与改前那一版逐字节相同的证据只有第三节 (c) 那一次一次性脚本，不进仓。
- 判不了被点名之后的成本（这一票一格墙钟也没有）。
- 已知差异（今天没有产品路径会碰到）：行是在被点名时按 `built_on` 那份场景重算的，资产名字若在建世界与被点名之间
  被改过，行会跟着新名字走；改前是建世界时抄下的旧名字。探针、dump、bake 三条路都是先建世界后读，两者之间没有
  改资产的入口。
- 不判 `report_builds.bones` 在 dump 里恒为 0 背后的骨行内容：那由 `test_172` 与 `test_75`/`test_77` 那一族守着。

