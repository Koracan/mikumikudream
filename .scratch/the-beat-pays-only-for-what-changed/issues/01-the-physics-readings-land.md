# 01: 物理侧先长出自己的账

**What to build:** 这一批物理一侧的每条判据，先各有一格可读的账。今天探针与 dump 只报世界步数、子步与报告里骨那一族的构建次数，而这一批要判的五件事一格都没有：这一帧碰过几根骨、跳过几具没有刚体的模型、预滚插值过几根骨、盒快照建过几次、物理报告建过几次，以及这次编辑被判成"触到物理"还是"没触到"。这一票只加读数与一格廉价的条数答案，不改任何遍历与失效行为。

**Blocked by:** 无（可以立刻开工）

**Status:** ready-for-agent

- [ ] 探针的每帧读数多四格：碰到的骨数、跳过的无刚体模型数、预滚插值的骨访问次数、盒快照构建次数。用一个两模型、只有一个带刚体的工程读：跳过那一格是 1，碰到的骨数等于那个带刚体模型的骨数。
- [ ] 探针与 dump 都能读到报告构建次数（刚体、关节、骨各一格），以及一个不构造报告就能答出的刚体条数。只读条数的那条路上，三格构建次数都是 0。
- [ ] 世界失效那一侧多两格：这一帧的编辑被判"触到物理"与"没触到物理"各几次。今天全部落在"触到"那一格、另一格恒 0——这是本票的起点，08 才让它动。
- [ ] 每一格都有一条测试读它，读的是产品答案里的格，不读源码文本。
- [ ] 反证：把骨访问那一格冻成常量（`$MMDM_*` 注入），第一条必红。

## 判不了什么

这些格只说明遍历规模，不说明耗时；也不证明"被跳过的模型确实没有刚体"——那是 06 的判据。两格"触到/没触到"今天背后没有闭包，它们的和等于编辑次数，其它什么也不说明。

## Report

分支 bp-physics（基线 e534ab9c），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 探针每帧读数多四格：PhysicsWorldReadings 加 bones_touched / models_skipped / preroll_bone_reads /
   box_snapshots，出口是 physics_probe --output 里 frames[] 每一项的四个平铺格（与 bodies / bones 同一层）。
   - bones_touched：这个世界持有刚体的那几份模型的骨行数；models_skipped 是它一份刚体都没有的那几份模型的份数。
     两格在世界建起来时（Impl::build 的刚体建好之后）算一次，读的那一侧只做拷贝。
     "碰到"的定义就是这两格成对的意思：没有刚体的模型不归物理管，它的骨不进这一格（票面验收点写的正是
     "碰到的骨数等于那个带刚体模型的骨数"）。
   - preroll_bone_reads：apply_blend_pose 每读一行骨加一（预滚插值真正读过的骨行，累计）。
   - box_snapshots：current_box_snapshot 每建一次加一（累计）。
   - 两模型工程（single-joint-pendulum.pmx 4 骨 2 刚体 + append-keys.pmx 5 骨 0 刚体）上每帧读到
     bones_touched=4 models_skipped=1，而同帧骨行是 9 行（两份模型都在）——这一格不是"骨行数抄一遍"。
2. 报告构建次数三格 + 不构造报告的刚体条数：
   - PhysicsReportBuilds{bodies, joints, bones} 与 PhysicsStepper::report_builds()（virtual，默认全 0，
     读它不构造任何东西）。刚体那一族在 build_body 每落一行加一，关节那一族在 build_joint 每落一行加一
     （每个关节恰好一行），骨那一族用既有的 bone_report_builds_——步进器自己的活计数器，不是报告里那份在
     end_frame 之后落一拍的副本。
   - 刚体条数 physics_body_count(Scene)：把场景里资产声明的刚体数加起来，一份报告也不建。
   - 探针：--output 多 report_builds:{bodies,joints,bones} 与 rigid_body_count（名字与既有的 rigid_bodies
     行数组分开：那是报告的行，这是条数）；人读那一行由 "bone report: builds=" 换成
     "report builds: bodies= joints= bones= | rigid bodies (...)= "。
   - dump：JSON 与那一行多 report_builds 三格（report_builds_bodies= joints= bones=）；physics_bodies 改成
     读 physics_body_count（原来读 session.physics_report().bodies.size()，那一次调用会顺手把骨报告建起来）。
     这一格里判的东西没变（"这份世界有几条刚体"），只是不再为了它建报告。
   - 只读条数的那两条路：探针 --frames 0（世界根本建不起来、一帧不驱动）三格全 0 而 rigid_body_count=2；
     dump --profile none（没有步进器）三格全 0 而 physics_bodies=2。两条路读出的条数与"有世界"的那一趟相同。
3. 世界失效那一侧两格：TimelineSession::advance_world_policy() 是"这一帧的编辑要不要问世界"的唯一入口，
   每问一次 world_edits_touched_ 加一；world_edits_untouched_ 今天没有写点（没有闭包能说"这次编辑碰不到物理"）。
   出口是 timeline dump 的 JSON 两格与那一行两格。今天两格的和等于同一份读数里的 evaluations。
4. 每一格都有读者：test_314 读四格与骨访问那一格的反证，test_315 读三格构建次数与两处刚体条数，
   test_316 读世界失效两格，test_172（改形）读骨那一族的构建次数。没有一格是"加进来没人读"。
5. 反证：见第三节。

写下的注释（四处，理由）：

- src/core/physics_stepper.h：bones_touched / models_skipped 那句定义"什么叫碰到"（含"没有刚体的模型不进这两格"），
  以及 preroll_bone_reads / box_snapshots 的"算世界的整个生命"；PhysicsReportBuilds 与 physics_body_count
  各一句"读它不构造报告"。这些是定义：读代码只能看出计数在哪加，看不出这一格回答的是哪件事。
- src/physics/bullet_physics_stepper_internal.h：那六个计数器一句话归堆（哪三个是报告的行、哪三个是遍历与快照的账）。
- src/session/timeline.h：TimelineRun 那两个失效格一句"今天每一帧都落在第一格"，访问器一句同义。
- src/session/timeline_run.cpp：一句"条数来自资产、三格来自步进器，两者都不建报告"——把"这里为什么不问报告"钉在行上。
- src/session/timeline_world.cpp：一句为什么每一帧都加"触到"（今天没有闭包；另一格没有写点）。

### 二、改判据的清单与理由

- tests/test_172_the_bone_report_is_built_when_asked.py（唯一改形的既有判据）：
  - 原来判什么：--output 里 bone_report.builds 那一格——--bones off 那一臂读 0、
    $MMDM_PHYSICS_EAGER_BONE_REPORT=1 那一臂读 >0。
  - 改成判什么：report_builds.bones——--bones off 那一臂读恰好 1、eager 那一臂读 >1。
  - 为什么不是弱化：旧那一格是滞后一拍的副本（它只在 end_frame 被抄一次），而探针自己在收尾时问了一次报告
    （它要的是刚体与关节），那一次构建落在 end_frame 之后——旧读数读 0 是"没看见"，不是"没有发生"。改后读的是
    同一个事实的活计数，那一次被数进去（恰好 1），两臂的对比（每帧都建 vs 只建这一次）仍然判得动，并且多了一句
    "恰好 1"。"零构建"那条臂今天由 test_315 的 --frames 0（世界没建起来，三族全 0）承担；票 11 把三族都改成
    懒之后这一格回到 0，test_172 重新判零构建（那时这一句从 1 改 0 就是 11 该做的事）。
- physics_bodies 的来源改了（报告的行数 → 资产声明的条数），它判的东西没变；读它的三条既有判据
  （test_248 / test_279 / test_280，期望值都是资产自己声明的刚体数）一字未动且仍绿。
  可见的一处值变化：关掉物理的那一趟（--profile none）里 physics_bodies 从 0 变成资产声明的条数——
  那条路原来读的是一份空报告，今天读的是"这份场景有几条刚体"，正是本票要的那格；没有判据钉着旧的 0。
- 新增：test_314（四格 + 反证）、test_315（三格构建次数与两处条数）、test_316（世界失效两格）。

### 三、反证那一枪的原始红输出

改前那一版产品（同一基线、主检出的 build/mmdm.exe，本票开工前）写下的读数——新判据在它上面必红：

    test_314: AssertionError: the two-model run: frame 0 of the reading carries no 'bones_touched' cell
              (it reads {'frame': 0, 'bodies': [[0, 1, 0, ...]], 'bones': [[0, 0, 0, 0, 0, 0, 1, False], ...]}):
              this cell is what the criterion is about
    test_314: AssertionError: the run without a pre-roll: frame 0 of the reading carries no 'preroll_bone_reads' cell ...
    test_315: AssertionError: the probe with a world: the reading carries no report_builds section (it reads None):
              the three build counts are what this criterion is about
    test_315: AssertionError: the probe that reads only the count: the reading carries no report_builds section ...
    test_316: AssertionError: the scrub run: the reading carries no whole number in 'world_edits_touched' (it reads None) ...
    test_172: KeyError: 'report_builds'

产品级注入 $MMDM_PHYSICS_STUCK_BONE_ACCESS=1（把骨访问那一格冻成 0，其余一格不动；产品自己打一行 TEST INJECTION）：

    clean arm cells (bones_touched, models_skipped, preroll_bone_reads, box_snapshots):
        [(4, 1, 0, 2), (4, 1, 0, 2), (4, 1, 0, 2)]
    injected arm cells: [(0, 1, 0, 2), (0, 1, 0, 2), (0, 1, 0, 2)]
    frame bytes identical: True
    report_builds identical: True {'bodies': 2, 'joints': 1, 'bones': 3}
    rigid_body_count identical: 2 2
    [WARN] $MMDM_PHYSICS_STUCK_BONE_ACCESS=1: the bone rows this world touches are frozen at 0 and every other
      reading stays the one it would have been. This is a TEST INJECTION that gives 'the bones this frame
      touched are counted' a red arm; no production entry point sets it.
    RED-B (first acceptance item, injected arm):
     - the injected run: frame 0 reads bones_touched=0, expected 4 (the bone count of the one model that holds
       the rigid bodies): got 0

判据那一臂（test_314 的 TheFrozenBoneAccessCellIsRed）要求这四句同时成立：注入时第一条必红并点名
"判什么（bones_touched）/ 期望什么（4）/ 实际拿到什么（0）"；其余三格与两臂的帧字节（刚体行与骨行）逐位相同；
产品自己说出这是注入。同一份判据在没有注入的那一臂是绿的
（[T314] A: bones_touched=4 models_skipped=1 against 9 bone row(s) over both models），所以红的不是判据本身。

### 四、关键读数长什么样（这一趟真跑的）

探针（两模型、只有一份带刚体，3 帧、预滚 0,0）：

    report builds: bodies=2 joints=1 bones=3 | rigid bodies (counted from the assets, no report built for it)=2
    frame 0: bones_touched=4 models_skipped=1 preroll_bone_reads=0 box_snapshots=2 (2 bodies, 9 bone rows)
    frame 1: bones_touched=4 models_skipped=1 preroll_bone_reads=0 box_snapshots=2 (2 bodies, 9 bone rows)
    frame 2: bones_touched=4 models_skipped=1 preroll_bone_reads=0 box_snapshots=2 (2 bodies, 9 bone rows)
    JSON: {"report_builds": {"bodies": 2, "joints": 1, "bones": 3}, "rigid_body_count": 2, ...}

只读条数的那条路（探针 --frames 0 / dump --profile none）：

    PROBE no frame: report_builds={'bodies': 0, 'joints': 0, 'bones': 0} rigid_body_count=2 frames=[]
    dump-world:    physics_bodies=2 report_builds={'bodies': 2, 'joints': 1, 'bones': 0} world_edits=(1,0) evaluations=1
    dump-no-world: physics_bodies=2 report_builds={'bodies': 0, 'joints': 0, 'bones': 0} world_edits=(0,0) evaluations=1

dump 那一行（--scrub 0,1,2）：

    evaluations=3 rewinds=0 world_edits_touched=3 world_edits_untouched=0 report_builds_bodies=2
    report_builds_joints=1 report_builds_bones=0

### 五、验收读数（这一趟真跑的，命令与原样的行）

- mise run build -> [OK] build/mmdm.exe（exe-sha256=3af1d45c7599cd31e7524ed6e35b06e07a19682c93fb8f835c184686610bab5e）。
- mise run test --tier fast --no-build -j 4 --pattern 'test_314*|test_315*|test_316*|test_172*'
  -> counts: cases=13 passed=13 failed=0 errored=0 skipped=0 unknown=0 => green。
- mise run test --tier fast --no-build -j 4 --pattern
  'test_314*|test_315*|test_316*|test_172*|test_03*|test_05*|test_111*|test_141*|test_143*|test_27*|test_29*|test_72*|test_73*|test_77*|test_78*|test_80*|test_114*|test_248*|test_279*|test_280*|test_290*|test_292*|test_flag_scope*'
  （我改的两处读数面的全部既有消费者）-> counts: cases=432 passed=427 failed=0 errored=0 skipped=5 unknown=0 => green
  （build/test-results/20261030T043814Z-pattern-j4.txt）。5 条 skip 全是"便携包不在盘上"那两条
  （test_03_qt_whitelist）与它们的同族，与本票无关；整档留在主检出跑。
- mise run lint -> 一句也不说（src/ 与 fixtures/specs/ 零命中）。
- 判据自己的读数：[T314] A/B/C、[T315] A/B/C、[T316] A/B 见上两节。

### 六、留了什么旧账与判不了什么

- 刚体与关节两族仍然是随世界一起建的（这一票只把格加出来，不改懒构建）：所以有世界的那一趟里
  report_builds.bodies/joints > 0。票 11 把三族都改成懒之后，这两格在没有读者的一趟里会变成 0——
  test_315 的第三条（"有世界的那一趟里刚体与关节两族建过"）届时该由 11 改形，这正是它要发出的信号。
- 探针收尾时问了一次报告（要刚体与关节），今天这一次会顺手把骨报告也建起来：--bones off 那一臂因此读
  bones=1 而不是 0（test_172 判的就是这 1）。把这一族拆开的活属于票 11，本票不许动它。
- 不判"被跳过的模型确实没有刚体"：这一条只读产品自己报的 rigid_body_count（两模型工程里第二份是 0），
  真正的判据在票 06。
- 不判两格失效读数背后的判定对不对：今天没有闭包，它们的和等于求值次数，其它什么也不说明；
  --profile none 那一趟两格都是 0 而求值照常进行（没有世界可问），这一条不判那一趟。
- 不判时长：这一票一格墙钟也没有（preroll_bone_reads / box_snapshots 是次数，不是时间）。
- 不判这些格在 07/08/09 之后取什么值：那三张票会让它们动，动的时候该红的是它们自己的判据。
