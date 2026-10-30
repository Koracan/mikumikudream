# 14: 蒙皮结果留下一份，两个人共用

**What to build:** 同一次求值里装配与摘要共用一份蒙皮结果，按逐模型蒙皮号命中；帧缓存条目里仍然不放蒙皮。

**Blocked by:** 02, 03

**Status:** resolved

- [ ] 同一帧连续要装配与摘要：逐模型蒙皮次数为 1（今天 2），装配侧与摘要侧读到的次数一致。
- [ ] 帧缓存条目形状与命中逐位不变（票 06 的决定不动，既有那条"缓存等于重算"的判据一字不改地绿）。
- [ ] 换一份实例的变换或形态权重：只有那一份重蒙——蒙皮号随姿态与形态权重变。
- [ ] 反证：把蒙皮号冻住（注入），第一条必红。

## 判不了什么

跨帧不共享（那是帧缓存条目的事，本批不做）。内存只增一份蒙皮结果，本票不判内存峰值。

## Report

分支 `bp-eval`（基线 `6632b6a2`），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

先说现场：本仓今天的装配**不在 cpu 上蒙皮**。自 `2a3196b1` 起两个渲染各自按骨矩阵流蒙（cpu_render 逐顶点、
render core 在顶点着色器里），`TimelineSession::skin_for_render` 一个调用者也没有；会话里唯一还在蒙皮的地方就是
摘要那一路（`timeline_digest.cpp`）。所以票面那句"同一帧先要装配、再要摘要，逐模型 skins 是 2"在本仓造不出来 ——
今天读得出来的"同一份蒙皮付两次"是**同一帧被点名两次摘要**（或两个不同的帧各点名一次）。这一条请主控定票面，
实现与判据按现场写（见第四节与第六节）。

1. **一份蒙皮，两个读者（验收 1）**。`src/eval/skeleton_evaluator.{h,cpp}`：蒙皮的唯一入口改成
   `SkeletonEvaluator::the_skin_of(index, row, model)`，它把这一次蒙皮**留下**：留下的那一份记着"它是从什么算出来的"
   —— 骨矩阵（每骨一行、外加越界下标读的那一行单位矩阵）、形态权重、实例变换、资产身份（指针 + 顶点数 + 形态数）、
   顶点数。下一次有人要同一份（同样这几样、而且那一行里的顶点还在）就直接交回那一份，不蒙、也不涨计数。
   `skin(scene, i)` 现在是 `the_skin_of(results_[i], scene.models[i])` 的一层门；摘要那一半（`digest_of_the_results`）
   也走同一道门，**不再自己蒙**：本地那两份顶点缓冲、`count_the_summary_skins`、
   `note_the_summary_skinned_the_model()`、注入 `$MMDM_SUMMARY_SKINS_STAY_UNCOUNTED` 全部删掉。
   于是"逐模型蒙皮号"就是 `ModelUsage::skins` 那一格，推进点只有一个（`SkeletonEvaluator::skin()`）—— 票 03 里
   `skin_serial` 的第二处推进点随摘要自己那一遍一起消失。
2. **不变的那几件事（验收 2）**。`collect_one` 只在"这一份的姿态动了"时清掉那一行的蒙皮字节（同一份姿态再交一次
   就留着）；`hold_the_frame` 把同一份姿态从帧缓存放回来时也留着那一份（条目里仍然**不放**蒙皮，正是这个取舍让它
   需要这一句：条目那一行没有顶点字节）。帧缓存条目的形状、命中判定一个字节没动。
3. **蒙皮号随输入变（验收 3）**：号只在真的蒙了一次之后前进，而"真的蒙一次"的条件是上面那几样里至少一样不同。
   `$MMDM_SKIN_SERIAL_FROZEN=1` 是反证缝（见下）：它让那一份永远不被认出来，于是每个读者各蒙一遍（同样的字节，
   第二次付钱）。
4. **一条真实的竞态（我自己第一版写出来的，`test_311` 当场抓住）**：`kept_skin_` 一开始没在开拍前定长，两条线程
   同时 `resize` 会搬走另一个线程正拿着的那个元素，于是并行臂交出一份坏字节。修法就是把这一族行也放进
   `reserve_the_per_model_rows()`（那里已经写着这条规矩：开拍前定长，谁的活都不许长别人正在读的 vector）。原始红在
   第三节 RED-C。

写下的注释（成组列出，理由）：

- `src/eval/skeleton_evaluator.h`：`ModelUsage::skins` 那两行（它是这一个模型的蒙皮号，而且是"一份蒙皮只有一个号"
  的那一格 —— 读签名看不出来）；`SkinnedModel` / `the_skin_of` 那一段（读的是哪一张、凭什么命中）；`KeptSkin` 那一段
  （留下来的到底是哪几样，以及注入缝在它上面）；`reserve_the_per_model_rows` 那一句补上"留下的那一族也在其中"。
- `src/eval/skeleton_evaluator.cpp`：`the_skin_serial_is_frozen()` 的警告文案是产品面（每一处注入都自带一行）；
  `collect_one` 里那一句（为什么"姿态没动就不清"）；`hold_the_frame` 里那一句（条目里不放蒙皮，于是放回同一份姿态
  时得把这一份留住）；`the_skin_of` 里"最后一行是单位矩阵"那一句（公式对越界骨下标读的是骨数之后那一行）。
- `src/session/timeline_digest.cpp`：那一句从"顶点与法线这两份不进条目"改成"蒙皮不在这里算"。

改动的文件：`src/eval/skeleton_evaluator.{h,cpp}`、`src/session/timeline_digest.cpp`、`src/session/timeline.h`、
`src/session/identity_table.cpp`、`tests/test_289_the_identity_table.py`、`tests/test_325_the_summary_skin_is_counted.py`，
新增 `tests/test_361_the_skins_are_shared.py`（5 条 + 2 条改答案里的值）、
`tests/test_362_the_frozen_skin_serial_is_red.py`（5 条）。

### 二、改判据的清单与理由

| 判据/读者 | 原来判什么 | 改成判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `tests/test_325_the_summary_skin_is_counted.py`（票面点名的那一条） | 点名一帧的摘要，每一份模型的 `skins` 各涨 1（摘要自己蒙的那一遍进计数）；反证是 `$MMDM_SUMMARY_SKINS_STAY_UNCOUNTED=1` 让那一格不涨 | 第一个读者仍然各涨 1（一字未动）+ **同一帧的第二个读者涨 0**，且那一帧的摘要逐字相同；反证换成 `$MMDM_SKIN_SERIAL_FROZEN=1`（在 `test_362`），它把这两条一起判红 | 第一条的读数与断言都在；第二条是旧口径没有的臂 —— 旧口径判"摘要自己那一遍被记下来了"，它**数不出两遍**（那正是票面记的现场 2），新口径判"同一份蒙皮只付一次钱"，而且是"读者更多、数不涨"这个方向。旧注入随"摘要自己那一遍"一起消失（没有那一遍可藏了），换来的那一支同时判红两条 |
| `tests/test_289_the_identity_table.py` | `skin_serial` 在"这一批收不成一个推进点"那张点名表里，两个名字（`SkeletonEvaluator::skin()` 与 `note_the_summary_skinned_the_model()`）逐字钉住 | `skin_serial` 落到"恰好一个推进点"那一档（多一个就红），那一行的 `reader_test` 指到 `test_361` 的活方法 | 点名表是"收不成的那些"的清单，把一张收成了的票从里面拿出来，判的是更强的那一条（一票一个推进点）；钉住两个名字的那条断言换成钉住那一个名字。第一至第四条断言一字未动 |
| `src/session/identity_table.cpp` 的 `skin_serial` 行 | `advanced_by` 两处；`answers` 说"被蒙了几次" | `advanced_by` 一处（`SkeletonEvaluator::skin()`）；`answers` / `invalidated_by` / 读者改成"哪一份蒙皮被点名、凭什么命中" | 不是判据，是被 `test_289` 读的产品面：它现在说的是真话（一处推进点），而且"读者"从一句散文换成一个能指到活方法的指针 |

- **没有删任何别的判据，也没有别的既有判据被改形。** 相邻的那些一字未改并跑过（见第五节）：`test_287`（逐模型重建那几格）、
  `test_320`（器械那一列）、`test_324` / `test_326`（帧缓存两格、逐实例说明）、`test_265` / `test_266`（逐拍器械与计数）、
  `test_176`、`test_319`、`test_297`（缓存等于重算）、`test_15_timeline`、`test_311` / `test_313`、`test_322` 与求值入口那一族。
- 新判据只用 361、362 两个号。两条各配正控 + 产品级注入反证 + 改答案里的值那一臂（361 的 F/G、325 的 C）。

### 三、反证那一枪的原始红输出

**RED-A（改前的产品）**：把这一票的五个 `src/` 文件退回 `HEAD`、重建（Windows 上 `cp` 保留 mtime，所以回放之后
`touch` 过再建），同一批判据在它上面的原话：

```
FAIL: test_361_the_skins_are_shared...test_the_second_reader_of_the_same_frame_pays_nothing
AssertionError: First extra element 0: "this run: model 0's skin serial went 1 -> 2 when the SAME frame's digest
 was named a second time: the second reader of a skin the model already has pays no skin of its own"
FAIL: test_361_the_skins_are_shared...test_only_the_model_whose_skin_moved_pays_again
AssertionError: First extra element 0: "this run: the model with no motion (scene index 1) reads skins=2 after two
 frames whose pose, morph weights and instance are the same bytes, expected 1: only the model whose skin input
 moved pays another skin"
[T361] A: skins [0, 0] -> [1, 1] when frame 5's digest was named once    <- 这一条改前也是绿的（第一个读者照旧付一次）
[T361] E: with the cache [2, 2] / without it [2, 2], frames 5 and 9 named   <- 改后是 [2, 1] / [2, 1]
Ran 7 tests -> FAILED (failures=2)

FAIL: test_362_the_frozen_skin_serial_is_red...test_the_product_says_the_injection_is_on
AssertionError: "the injected run: the injected run names no [WARN] line about the injection it ran under (its
 stderr is '')"    <- 改前没有这一支注入，产品一个字也不说
FAIL: test_362...test_the_control_arm_passes_the_criterion
AssertionError: First extra element 0: "the control arm: model 0's skin serial went 1 -> 2 ..."
FAIL: test_362...test_the_model_that_did_not_move_is_red
AssertionError: Lists differ: [2, 2] != [2, 1]
Ran 5 tests -> FAILED (failures=3)

FAIL: test_325_the_summary_skin_is_counted...test_the_second_reader_of_the_same_frame_pays_nothing
FAIL: test_325...test_a_doctored_skin_count_of_model_0_is_red    (它的正控在这一臂上不绿了)
[T325] A: skins [0, 0] -> [1, 1] when frame 5's digest was named; digest 147926ae...   <- 改前改后同一个数
Ran 3 tests -> FAILED (failures=2)
```

**RED-B（产品级注入 `$MMDM_SKIN_SERIAL_FROZEN=1`）**：产品自己那一行（stderr，第一次用到那一份蒙皮时一次）：

```
[WARN] $MMDM_SKIN_SERIAL_FROZEN=1 is injected: no skin result can be named by the pose, the morph weights and the
instance it was made from, so every reader of a model's vertices pays a skin of its own. This is a TEST INJECTION
(counter-proof: the second reader of the same skin must pay nothing), not a normal path.
```

同一条判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么）：

```
[T362] C: injected one reader [1, 1] -> two readers [2, 2] -> the injected run: model 0's skin serial went 1 -> 2
  when the SAME frame's digest was named a second time: the second reader of a skin the model already has pays no
  skin of its own
[T362] D: control [2, 1] -> injected [2, 2] -> the injected run: the model with no motion (scene index 1) reads
  skins=2 after two frames whose pose, morph weights and instance are the same bytes, expected 1: only the model
  whose skin input moved pays another skin
```

同一份判据在不注入那一臂上是绿的（`[T362] B: the control arm: one reader [1, 1] -> two readers [1, 1]`），所以红的不是
判据本身。两臂的字节与摘要逐位相同：

```
[T362] E: both arms name frame 5 c4cd38b2620e2ae6a2963933843bb2185cb78e3f6e728f4c4156bea611a99345 and frame 9
  9ce284765a9955d61376cd9640c451febadd29f23b91f2c8197bd6c802414264
```

（`test_362` 的第四条当场比的是每一帧的摘要与逐模型那几行**除 skins 以外**的每一格：只允许蒙皮次数动。）

**RED-C（我自己第一版的竞态，`test_311` 当场抓住）**：

```
[FAIL] test_311_the_parallel_arms_hand_over_the_same_bytes...test_the_bytes_are_the_same_at_every_vertex_scale:
  medium (256 vertices per model, 30 frames): the two arms' the skinned positions and normals are not the same
  bytes: the first difference is at frame 0, model 0, bone #0 ('センター'), component m[0]: 1.5 vs 0.5
```

原因与修法见第一节第 4 条；修完 `test_311` 那一支 `counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green`。

**RED-D（我自己那两支模块抢同一个 scratch，`--pattern` 把它们放进同一跑时红）**：`test_362` 复用 `test_361` 的
那一套读数助手，于是两支模块在同一个 `build/test-tmp/t361-skins-shared/` 里写同名报告；两支各是一个进程，
一个进程删掉另一个刚要读的那份，原话是：

```
ERROR: setUpClass (test_361_the_skins_are_shared.TheSkinsAreSharedTest)
AssertionError: the dump once wrote no report at all (rc=0): [INFO] timeline: preview ... (stdout 有，报告文件没了)
```

修法：那套助手多一个 `where` 参数，`test_362` 用自己的落点 `build/test-tmp/t362-frozen-skin-serial/`（产品那一侧
一个字没改；这一跑之后同一 pattern 是 `counts: cases=40 passed=40 failed=0 errored=0 skipped=0 unknown=0 => green`）。

### 四、关键读数（这一趟真跑的，原样行）

两模型工程：一份带动作（`single-joint-pendulum.pmx`）、一份静置（`append-keys.pmx`，没有动作也没有刚体），产品
自己存的两份工程按 `test_248` 那一处切法拼起来：

```
[T361] A: skins [0, 0] -> [1, 1] when frame 5's digest was named once
[T361] B: one reader [1, 1] -> two readers [1, 1], digest c4cd38b2620e2ae6a2963933843bb2185cb78e3f6e728f4c4156bea611a99345
[T361] D: frames 5 and 9 -> skins [2, 1] (model 0 = single-joint-pendulum.pmx, model 1 = append-keys.pmx)
[T361] E: with the cache [2, 1] / without it [2, 1], frames 5 and 9 named
[T361] F: a doctored reading: model 0's skin serial went 1 -> 2 when the SAME frame's digest was named a second time: ...
[T361] G: a doctored reading: the model with no motion (scene index 1) reads skins=2 ... expected 1: ...
[T362] A: [WARN] $MMDM_SKIN_SERIAL_FROZEN=1 is injected: no skin result can be named by the pose, ...
[T362] B: the control arm: one reader [1, 1] -> two readers [1, 1]
[T362] C: injected one reader [1, 1] -> two readers [2, 2] -> the injected run: model 0's skin serial went 1 -> 2 ...
[T362] D: control [2, 1] -> injected [2, 2] -> ...
[T362] E: both arms name frame 5 c4cd38b2... and frame 9 9ce28476...
[T325] A: skins [0, 0] -> [1, 1] when frame 5's digest was named; digest 147926aede9de483b6dca85a19a06b12eb466e19f9722c8b5533e58b0bf23a83
[T325] B: one reader [1, 1] -> two readers [1, 1], digest 147926aede9de483b6dca85a19a06b12eb466e19f9722c8b5533e58b0bf23a83
[T325] C: a doctored reading: model 0's skin count went 1 -> 2 when the SAME frame's digest was named a second time: ...
[T289] E: advancing points [... ('ik_graph_slot', 2) ... ('skin_serial', 1)]
```

摘要行（同一跑，帧缓存开着、第 5 帧站两次、两次都点名它的摘要）：

```
... models=2 runtime_builds=2 sampler_builds=2 skins=2 runtime_builds_per_model=1,1 sampler_builds_per_model=1,1
    skins_per_model=1,1 world_matrix_updates=66 after_physics_world_matrix_updates=0 ... cache_hits=3
    cache_misses=1 ... identities=14 ...
```

报告 JSON 的同一段：`"model_usage": [{"index": 0, ..., "skins": 1}, {"index": 1, ..., "skins": 1}]`、
`"model_usage_totals": {"skins": 2, ...}`、`"named_digests": {"5": "c4cd38b2...", "9": "9ce28476..."}`。

`test_325` 那一条用的是 `two_model_project_support` 的两份同资产实例（轨迹里第 5 帧的摘要是 `147926ae...`），它与票 03
记下的那一枚摘要**逐字相同** —— 共用一份蒙皮不改任何一个字节。

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] ...\build\mmdm.exe`（下面每一跑都是这一枚：
  `exe-sha256=b2220d06245c0f64e18cf882523790adfee75b68dcf7317ebfcbe227147ddaff`）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_361*|test_362*|test_325*|test_289*'` ->
  `counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green`（20261030T133930Z-pattern-j4.txt）。
- 读数面与摘要面的既有消费者（`--pattern 'test_15_timeline*|test_297*|test_239*|test_311*|test_313*|test_322*|test_290*|
  test_291*|test_103*|test_107*|test_111*|test_102*|test_109*|test_126*|test_173*|test_172*|test_75*|test_77*'`）->
  `counts: cases=127 passed=127 failed=0 errored=0 skipped=0 unknown=0 => green`（20261030T132953Z-pattern-j4.txt）。
  这一片就是"缓存等于重算"（`test_297` 第三、第四条）、逐帧 sha256（`test_322`）、同帧那一族与两条并行臂的字节。
- 装配面与逐模型那一族（`--pattern 'test_287*|test_320*|test_324*|test_326*|test_265*|test_266*|test_176*|test_319*|
  test_325*|test_361*|test_362*|test_289*|test_177*|test_178*|test_62*|test_307*|test_309*|test_261*|test_272*'`）->
  `counts: cases=117 passed=117 failed=0 errored=0 skipped=0 unknown=0 => green`（20261030T133102Z-pattern-j4.txt）。
  其中 `test_287` 那一臂（什么都不装）仍然读到逐模型 `skins=0`，`test_265` 仍然读到 `skinned_vertices=0`。
- 求值入口那一族（`--pattern 'test_04_eval*|test_05_instance_transform*|test_11_rest_vs_pose*|test_07_export_abc*|
  test_10_whole_motion_fold*|test_06_bake*|test_08b_fk_to_ik_snapshot*|test_05_eval_seam*|test_08_e2e*'`）->
  `counts: cases=74 passed=74 failed=0 errored=0 skipped=0 unknown=0 => green`（20261030T133128Z-pattern-j4.txt）。
  这一片是"蒙皮结果被别的入口读"的那几条（`eval_probe` 的顶点、`dump_bones --vertices`、`export_abc`）。
- `mise run lint` -> `[lint] python scripts/lint/source_hygiene.py --all`，一条命中也没有；五个 `src/` 文件跑过
  `clang-format`（`--dry-run --Werror` 干净）。
- 先红后绿走了一遍（RED-A 那一枪）：`src/` 退回 `HEAD`、重建、跑同一批判据，红如上；放回、`touch`、重建，转绿。

### 六、留了什么旧账、判不了什么、需要主控定的

- **票面与现场不符（请主控定）**：票面写"同一帧先要装配、再要摘要，逐模型 skins 是 2"。现场是装配根本不在 cpu 上
  蒙皮（两个渲染各自按骨矩阵流蒙，`TimelineSession::skin_for_render` 没有调用者），所以今天那一格读得到的是
  "同一帧点名两次摘要 -> 2"。第一条的两半因此这样落地：前半（1 次）由 `test_361` A/B 与 `test_325` 判；后半
  （"装配侧与摘要侧读到的次数一致"）判的是**两处读者同数** —— 摘要行上的 `skins=` / `skins_per_model=` 与报告里
  `model_usage` / `model_usage_totals`（`test_361` C）。`appearance` 的 `skin_count` 是另一个读者（票 03 已经把
  这一句写进它的"判不了什么"），它数的是这一拍写了几个实例的顶点流，这一族一个字都没动。
- **实例变换不是 `skin_vertices` 的输入**（蒙皮在模型空间里做），所以票面第 3 条里"换实例的变换"那一半：算进蒙皮号
  会让那一份重蒙一次、而字节逐位相同。我按票面把它算进键里（留着的这一份记着它是给哪一份实例算的），代价是一次
  与变换无关的重算；请主控定要不要把它从键里去掉。形态权重那一半是真的输入，两边都判得到。
- **判不了跨帧共享**：一帧一份蒙皮是帧缓存条目的事（spec 实施决定五），本批不做。今天一条曲线上的表现是
  5 -> 9 -> 5 会让会动的那一份蒙三次（同一份输入只认最近这一次）。要判它得先让条目带上蒙皮，那是另一票。
- **判不了内存峰值**：只多留一份每模型的骨矩阵 + 形态权重副本（骨数级），本票不为它立读数。
- **判不了"装配那一半"本身**：会话里没有那一条路可判（见上）。要让第一半真的可判，得先有一条产品级的
  "图与摘要同一帧"的入口，那是新面，不在这一票。
- **注入那一支的语义**：`$MMDM_SKIN_SERIAL_FROZEN=1` 是"这一份蒙皮永远不被认出来"，不是"号不涨"；两者在读数上
  等价（每个读者各蒙一遍），但前者不改号本身的语义。
- **别的票的文件里还有死名字**：`tests/test_324` / `test_326` / `test_341` / `test_342` / `test_349` 的注入清理表
  仍然列着 `$MMDM_SUMMARY_SKINS_STAY_UNCOUNTED`（这一票把它连同摘要自己那一遍一起删了）。那几个文件不属于这一票，
  没有动；它们只是 `pop` 一个已经没人读的变量，不影响任何读数。要收的话是一次五行的清理。
- **逐模型那几行的 `skins` 含义变了**（判据没变）：它从"蒙皮这条路跑了几次"变成"这一个模型有几份蒙皮"（同一份
  输入只算一份）。今天读它的只有 `test_287`（什么都装的跑，0）、`test_320` 那一行（同数）、`test_319` 那一族与
  这一票的三支，全部跑过。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票、没有搬 `.scratch/performance/` 的两份依据。


## 主控定的两处（随 14 落地）

1. **现场**：票面写“同一帧先要装配、再要摘要 → 2”。本仓自从两个渲染各自按骨矩阵流蒙皮之后，
   装配已经不在 CPU 上蒙（`skin_for_render` 没有调用者），所以那个现场造不出来。今天读得到的“同一份蒙皮付两次”是**同一帧点名两次摘要**（或两帧各点名一次）。
   判据按现场写：第一个读者照旧各涨 1、同一帧第二个读者涨 0，且两次摘要逐字相同；“两边同数”那一半由
   摘要行的 `skins=`/`skins_per_model=` 与报告的 `model_usage`/`totals` 同数来判。
2. **实例变换不是蒙皮输入**（模型空间蒙皮）：把它算进键会“重蒙一次而字节逐位相同”。我定的是**保留在键里**：
   保守一侧——宁可多蒙一次，不让以后某条路把变换弄成输入时交出陈旧蒙皮；代价与边界写在票面 Report，并进 22 号的“剩下没被证明的”。
