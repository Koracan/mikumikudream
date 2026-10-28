# 01: 一份手臂没有 IK 的样机，以及 miku 的手臂读数

**What to build:** 造一份能被判据用的模型：链上有 腕 / ひじ / 手首，链中间夹一根「左腕捩」（由付与驱动），
肩在链之外，腿保留模型自带的 IK，手臂一根 IK 都没有。同一份模型也用来判「模型自带的链没被碰」。
另外把 miku 的手臂接到测试侧既有的资产定位器上（缺了就红，不 skip），并让读数在它上面报出同一对事实：
腿有 IK、手臂没有、捩り骨在链中间。样机要能自证——写出来的 PMX 读回骨名、IK 位与付与关系都还在。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 样机里 腕 / ひじ / 手首 按名可读，肩在链外，左腕捩 存在且由付与驱动
- [x] 读数在样机上点得出「手臂 0 条 IK、腿有 IK」这一对事实
- [x] 读数在 miku 上点得出同一对事实，并报出捩り骨在链中的位置
- [x] 同一份配方生成两次，字节相同
- [x] 样机的 PMX 写出去再读回来，骨名、IK 位、付与关系逐项相同

## Comments

做了什么：

- 配方 `fixtures/specs/arms-without-ik.spec`：22 根骨（MMD 标准骨名，左右成对）、一条手腕链
  腕 -> 腕捩 -> ひじ -> 手首（捩り骨是链中间那一条，由 付与 从腕驱动：append_ratio=1、旋转付与）、
  肩是腕的父骨因而在链外、两根腿 IK（左足ＩＫ / 右足ＩＫ，目标足首，两条 link 都带关节限位）、
  手臂一根 IK 都没有；一条 quad 网格、一个材质、两个形态（まばたき 顶点形变 / 眉上 骨形变）、
  体 与 表情 两个显示枠（表情 的元素数 == 形态数：真实 MMD 缺了这两件会卡在模型信息对话框上）；
  动作 `arms-without-ik.vmd` 是模型动作（measures=bone）：骨键 5 条（センター / 左腕 x2 / 左ひじ / 左手首）
  加一条 ik 键（两根腿 IK 打开）。
- 产物 `assets/fixtures/arms-without-ik.pmx`（2012 字节，sha256 f16e3fbd...）、`arms-without-ik.vmd`
  （680 字节，sha256 e1b1a076...），两条登记进 `assets/fixtures/manifest.json`（serves "c01"）。
- 读数用的是既有的两格，没有新增算子：`mmdm inspect --format json`（骨表 / IK / 付与 / 形态 / 显示枠）
  与 `mmdm ik_graph_from_model --bindings`（约束数与图文本）。捩り骨在链中的位置是 inspect 的 parent 链
  读出来的（从手首往上走到腕），不靠图：手臂没有 IK，图里本来就没有手臂链。
- 跨票改动（主控批准）：`src/mmd/names.h` 加 9 条 MMD 标准骨名常量 + 1 条样机模型名；
  `src/fixtures/dsl/spec_tables.cpp` 的 kSymbols 加 15 行符号名（都是纯增量数据，无逻辑）。
- 跨票改动（主控批准，边界外）：动了 `tests/test_235_*`：DECLARED 加一行 arms-without-ik
  （五个段数是该模块自己的 read_vmd_sections 从生成出来的 vmd 里读的：bone 5 / morph 0 / camera 0 /
  light 0 / ik 1）、用例名从 test_the_three_controls_... 改成 test_every_declared_control_...、
  docstring 与那行注释里的「三份」改成「那四份 / 每份」。理由：新样机让那张声明表少一份，
  `int(read_counts[-1]) == len(DECLARED)` 的形状一个字没动。

在哪被判（`tests/test_236_a_model_whose_arms_carry_no_ik.py`，快档，19 例）：

- `TheRecipeWritesTheSameBytesTwiceTest.test_the_two_runs_write_the_same_bytes_for_the_sample`（写两次字节相同）
  与 `...test_counter_evidence_a_changed_recipe_writes_other_bytes`（配方改一个坐标 -> 字节必须不同）。
- `TheSampleReadsAsTheModelTheRecipeDeclaresTest`：骨架 / 手腕链与捩り骨位置 / 付与 / 腿 IK 与限位 / 形态与 表情 枠；
  反证 `...test_counter_evidence_an_ik_on_the_arm_is_caught`（答案里给左腕加一根 IK）、
  `...test_counter_evidence_a_twist_bone_moved_out_of_the_chain_is_caught`（左ひじ 改挂到左腕）。
- `TheModelIsWrittenOutAndReadBackTest`：写出去再读回来（两个独立的声音：inspect 与
  tools/pmx_strict_parser.py 逐骨对账）；反证 `...test_counter_evidence_a_moved_parent_in_the_bytes_is_caught`
  （写出来的 pmx 里把左ひじ 的父骨下标改一个字节，偏移由字节读者自己报）与
  `...test_counter_evidence_a_reading_that_disagrees_with_the_bytes_is_caught`。
- `TheDerivedGraphTest`：图里只有两条腿链、每条 link 都带限位、一个手臂骨名都不出现；
  反证 `...test_counter_evidence_a_graph_that_names_the_arm_is_caught`（图文本里注入一条手臂链）。
- `TheArmsInMikuTest`：miku（require_miku()，缺了就红）上同一条手腕链判据、手臂 0 根 IK、腿有 IK；
  反证同上两条（答案里改一格）。

判不了什么：

- 真实 MikuMikuDance 能不能把这份样机载入。判的是「卡在模型信息对话框」那件事的形状（一个形态 + 一个
  表情 显示枠且元素数相等），现场没有重开。要钉死「真 MMD 载入得进」得再跑一次 mmd-harness。
- 「已提交的字节 == 此刻生成器的输出」：本模块只判「同一份配方写两次相同」（并有一条改配方的反证），
  不判已提交字节等于当前代码的输出（那条按老理由在 fixture-dsl 那批退过场，重立会把写侧的合理改动钉死）。
- pmx 里这份判据不点名的字段（顶点、材质、物理段、形变内容）：由 test_02 与 fixture-dsl 那批判。
- miku 的动作 / 渲染 / 物理：只读它的骨架。

留了什么旧账：

- 样机没有进 `tests/test_02_fixtures.py` 的 `MMD_LOADS_PMX`（那份名单是「真实 MMD 真的载入过的样机」）。
  本模块用形状判它；要把它并进那份名单得先在真 MMD 上载入一次。
- 腿 IK 的两条 link 顺序（足首在前、ひざ在后）与 miku 自己的（ひざ在前）不同：样机按 single-leg-ik 那批
  的形状写，不影响「腿有 IK 且带限位」这条判据；后续票若按 link 顺序推链，要以骨名为准。
- 后续票（05 生成、07 折叠）可以在这两条 manifest 条目的 serves 里加自己。
