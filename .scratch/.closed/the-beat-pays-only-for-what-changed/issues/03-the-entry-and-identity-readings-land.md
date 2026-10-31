# 03: 条目与身份先长出账

**What to build:** 三处计数与三处身份。计数：帧缓存条目逐模型的命中与失效、逐实例骨矩阵流的命中、摘要那一路的蒙皮次数。身份：身份表里加三行——逐实例骨矩阵流、帧缓存条目的逐模型键、逐模型蒙皮号——形状判据从"恰好 N 行"改成包含式（声明过的每个身份都指得到一条读它的测试，形状含模型维度）。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [ ] 身份表出现三行，每行写得清"谁推进、谁读、什么让它失效"，并且每一行都能被指到一条读它的测试。
- [ ] `appearance` 的上传账里，逐实例命中说明（哪一份命中、为什么重传）在两模型、只动一个的工程上是"一份命中 + 一份重传"；今天两份都重传，这就是起点。
- [ ] 帧缓存那边多两格：逐模型命中、逐模型失效。今天的失效格等于这一帧有几个模型，命中格只在没有编辑时非 0。
- [ ] 摘要那一路的蒙皮进了蒙皮计数：同一帧连续要装配与摘要，摘要的蒙皮被计入（今天不计）。
- [ ] 反证：把身份表某一行的读者测试注掉，第一条必红并点名那一行没人读。

## 判不了什么

加行与加格本身不证明任何行为：这三格在 04、09、14 落地之前不会动。身份表的包含式判据放过"多一行"，但仍抓不住"这一行写了却永远不被推进"。

## Report

### 做了什么（逐条对验收点）

1. 身份表三行 + 包含式 + 读者指针。改动在 `src/session/identity_table.h/.cpp`：
   - 枚举与声明表各加三行：`bone_matrix_stream`（逐实例骨矩阵流与形态权重，一个推进点：装配写那一半）、
     `frame_cache_model_key`（条目里属于一份模型的那一半：它的号 + 它自己那份编辑数据的版本；一个推进点：
     `remember_the_frame_in_the_cache()`）、`skin_serial`（逐模型蒙皮号 = 这一份模型被蒙了几次；两个推进点：
     `SkeletonEvaluator::skin()` 与摘要那一路）。每行的 `answers` / `advanced_by` / `read_by` /
     `invalidated_by` 都是这一棵树里真有的符号或格名。
   - 声明表每行多两格：`per_model`（一条读数是不是一条模型一格）与 `reader_test`（读它的那条测试，
     写成 `tests/<file>.py::<Class>::<method>`）。`identity_table_json()` 把两格都报出来。
   - 形状判据从"恰好 N 行"改成包含式（`tests/test_289_the_identity_table.py`，见下一节）。
2. `appearance` 的逐实例说明。`ViewportScene` 多 `stream_standings`（一条实例一行：`model` /
   `written` / `why`），装配在判"这一拍这一条实例的顶点流写不写"那一步记下它 —— 与既有的
   `written_instances` 同一个判定、同一次写入。`why` 说清是哪一个条件定的：命中那一行说还成立的那几个
   （`pose_held` / `bytes_held`），重写那一行说已经动过的那些（`pose_moved` / `bytes_moved` /
   `asset_moved`），上一批什么都没拿着时是 `nothing_held`。`appearance` 那句话多两格
   `instance_streams=` 与 `instance_stream_whys=`（`viewport_stream_cells` 一处印，按场景次序）。
   两模型只动模型 1 的那一拍读 `instance_streams=hit,written`。`AppAppearance` 带着同一份行，上传账那
   一侧以后可以直接读同一处。
3. 帧缓存两格：`src/session/frame_cache.h/.cpp` 的 `FrameCache` 自己记两条逐模型的账。
   - `hits_by_model`：条目作答时，这一拍每份模型自己的键（号 + 它自己那份编辑版本）还是条目里那一个的，
     各算一次命中（`the_entry_answers_this_model()`）。
   - `invalidations_by_model`：条目里那几份模型的结果答不出来了就各算一次 —— 丢掉一整条（`clear()`）
     与"条目还站着但已经不答"是同一件事（`go_to` 的 miss 那一支调 `count_the_models_the_cache_invalidated()`）。
   - 出口：`timeline_dump` 的报告多 `cache_hits_by_model` / `cache_invalidations_by_model` 两段
     （场景次序，一格一模型），摘要行在**末尾**追加 `cache_hits_by_model=` / `cache_invalidations_by_model=`
     两列（既有列一字不动、次序不变）。整批那两格 `cache_hits` / `cache_misses` 一字不改。
4. 摘要那一路的蒙皮进蒙皮计数。`SkeletonEvaluator::note_the_summary_skinned_the_model()` 把摘要自己那一遍
   蒙皮记进同一份 `ModelUsage`（`skins` 与 `skinned_vertices`）；`digest_of_the_results()` 多交一份
   "它蒙了哪几份模型、各多少顶点"，`TimelineSession::digest_frame()` 把它交给求值器（缓存那一条路与驻留
   那一条路都交）。于是 `model_usage` 的 `skins` / 摘要行的 `skins=` / `skins_per_model=` 都跟着涨。
   容器数（`skin_containers`）不动：摘要用的是自己的局部缓冲，没有向求值器借容器。
5. 反证：把 `frame_cache_model_key` 的读者测试（`test_324` 那一条方法）整段注掉之后，`test_289` 的第 4 条
   （读者指针）必红并点名那一行没人读 —— 原始红输出在下面第三节。产品级注入两处：
   `$MMDM_CACHE_COUNTS_FROM_THE_BATCH=1`（帧缓存两格退回整批一个数）与
   `$MMDM_SUMMARY_SKINS_STAY_UNCOUNTED=1`（摘要的蒙皮不进计数），各带一行 `[WARN] ... TEST INJECTION ...`。

票面第 2 条的那句"今天两份都重传"与现场不符，我没有改票面，把它记在这里：两模型只动模型 1 的那一拍，
**今天就已经是"一份命中 + 一份重传"**（命中的那一份凭的是逐实例姿态身份 `InstancePoseIdentity`；比较字节
的那一支才用整批那一个版本）。`tests/test_309` 在别处也读到同一件事（那一拍写了 1 份实例）。逐实例说明因此
今天交付的就是票面点名的那一格，票 04 要换的是**凭什么**那一格（整批一个版本摘要 → 逐实例），不是"命中有没有
发生"。这一点写进 `test_326` 的正文与它的"判不了什么"。

### 改判据的清单与理由

- `tests/test_289_the_identity_table.py`（改形，票面点名的唯一一条既有判据）：
  - 原来判什么：名字集合**恰好**等于那十一个（一行不多、一行不少）；每行答四件事；除点过名的那一处外
    每个身份只有一个推进点；摘要行那一格与行数相同。
  - 改成判什么：这一批点名的十四个都在、没有重名（多出来的行不判）；每行答四件事 **并**有一个
    `per_model`；"一条模型一格"的那五行 `per_model=true`、整批那九行 `false`；每行的
    `reader_test` 指到的文件 / 类 / 方法都在（方法那一行是真代码，不是被注掉的）；推进点那一条与摘要行那一格
    原封不动（点过名的两处变成 `ik_graph_slot` 与 `skin_serial`，两处的名字都逐字钉住）。
  - 为什么不是弱化：原来能抓的两件真事（少一行、一行写两次）都还在；"多一行"不再是红，是因为产品合法地加了
    三行，而原来那一条会把它判红（测试准则里"判据不能泛化"说的正是这种）。新加的第 3、第 4 条比原来强：
    `read_by` 原来只是一串谁也证明不了的符号名，现在每一行都指得到一条活着的测试；"形状含模型维度"原来只是
    一句散文，现在是一格 bool。
- 没有别的既有判据被改形。相邻的 `test_15` / `test_103` / `test_123` / `test_125` / `test_185` /
  `test_272` / `test_287` / `test_297` / `test_301` / `test_305` / `test_306` / `test_309` /
  `test_310` 都在原来的格子上判，十三趟都绿（读数在第四节）。
- 新测试只用 324–326 三号：`test_324`（帧缓存两格）、`test_325`（摘要的蒙皮）、`test_326`（逐实例
  说明）。三号都有正控 + 产品级注入反证 + 改答案里的值那一臂。

### 反证那一枪的原始红输出

改前那一版产品（把这一票的 `src/` 改动整体退回、重建、再跑同一批判据；退回前后的判据与读数都由同一枚 exe
自报）：

```
RED-A test_289 (the table before this ticket: eleven rows, no per_model, no reader_test):
  [FAIL] test_289...test_every_identity_this_batch_names_is_registered_once:
    this run: the identity table names ['edit_version', ..., 'session_sequence']; the identities this batch has to
    register are [..., 'bone_matrix_stream', 'frame_cache_model_key', 'skin_serial']
    (missing ['bone_matrix_stream', 'frame_cache_model_key', 'skin_serial'])
  [FAIL] test_289...test_every_row_points_at_a_live_test_that_reads_it:
    this run: 'session_sequence' names no test that reads it (reader_test=None): an identity nobody reads is not one
  [FAIL] test_289...test_the_shape_of_the_model_dimensioned_rows_says_per_model:
    this run: 'session_sequence' answers for the whole batch, and its row says per_model=None
  counts: cases=10 passed=4 failed=6 errored=0 skipped=0 unknown=0 => not green

RED-A test_324 (the reading before this ticket has no such cells):
  [FAIL] test_324...test_every_model_answers_with_its_own_cell:
    the quiet run: the report carries no 'cache_hits_by_model' rows (it reads None): the per-model account this
    ticket is about cannot be read at all
  counts: cases=5 passed=0 failed=5 errored=0 skipped=0 unknown=0 => not green

RED-A test_325 (the summary's skin was counted nowhere):
  [FAIL] test_325...test_the_summary_skin_shows_up_in_the_per_model_rows:
    this run: the batch skin count went 0 -> 0 for 2 model(s): the summary's skins are the per-model rows' and the
    batch number is their sum
  counts: cases=3 passed=0 failed=3 errored=0 skipped=0 unknown=0 => not green

RED-A test_326 (the appearance answer carries no per-instance cell):
  [FAIL] test_326...test_the_batch_identity_injection_is_red:
    t326-plain (the first beat): the appearance answer carries no per-instance cell (it should read
    instance_streams=... instance_stream_whys=...): [OK] appearance: frame 0, 24 vertices + 72 indices, ...
  counts: cases=4 passed=0 failed=2 errored=2 skipped=0 unknown=0 => not green
```

反证第 5 条（把某一行的读者测试注掉）：`test_324` 的 `test_every_model_answers_with_its_own_cell` 整段
注掉之后，`test_289` 第 4 条当场红：

```
RED-B (one row's reader test commented out):
  [FAIL] test_289...test_every_row_points_at_a_live_test_that_reads_it:
    this run: 'frame_cache_model_key' is read by
    'tests/test_324_the_cache_answers_one_model_at_a_time.py::TheCacheAccountsOneModelAtATimeTest::test_every_model_answers_with_its_own_cell',
    and that test is not there (the file or the class or the method it names has no line of live code): the table
    says this identity has a reader and nothing reads it
  counts: cases=10 passed=9 failed=1 errored=0 skipped=0 unknown=0 => not green
```

两处产品级注入的两臂（同一枚 exe、同一份工程，注入与否只差一个环境变量；注入时产品自己打一行 `[WARN]`）：

```
RED-C $MMDM_CACHE_COUNTS_FROM_THE_BATCH=1 (the two cells fall back to one batch number):
  [T324] D: injected hits [1], invalidations [2] ->
    the injected run: cache_hits_by_model carries 1 cell(s) for 2 model(s): one reading of it is one cell per model
  两臂的姿态水印与 named_digests 逐字相同（判据里当场比）

RED-D $MMDM_SUMMARY_SKINS_STAY_UNCOUNTED=1 (the summary's skin is not counted again):
  [T325] B: injected skins [0, 0] vs [0, 0] ->
    the injected run: model 0's skin count went 0 -> 0 when one frame's content digest was named: the summary
    skins that model once, and that skin belongs in the same count
  两臂那一帧的摘要逐字相同（147926ae...，判据里当场比）

RED-E $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1 (the per-instance pose identity falls back to the batch one):
  [T326] C: injected ['written', 'written'] ->
    the injected run: the beat after an edit that named only model 1 reads ['written', 'written']
    (hits 0, written 2), expected one hit and one written: ...
```

注入前后的值：`MMDM_CACHE_COUNTS_FROM_THE_BATCH` 与 `MMDM_SUMMARY_SKINS_STAY_UNCOUNTED` 两臂的每一帧姿态
水印、摘要、批次字节逐位相同（判据里当场比，红了会点名）。`MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH` 这一臂
**不是**逐位相同，原因写清在这里：它换的正是"凭什么判"，被打回的那一臂会把一份本来可以沿用上一批的实例重写一遍，
那一份带的版本号因此是这一拍的 —— 生产出来的骨矩阵与形态权重数值不变，变的是那一份字节的版本标签（它是批次
摘要的一部分，所以批次 sha256 会动）。判据因此比的是第一拍（两臂都不可能沿用上一批）的批次 sha256 逐字相同，
外加"第三拍的行不同"。

### 关键读数长什么样（这一跑）

```
timeline dump 摘要行尾部（两模型、帧缓存开着、scrub 0,0）：
  ... skins=0 runtime_builds_per_model=1,1 sampler_builds_per_model=1,1 skins_per_model=0,0
  ... identities=14 ... world_replayed=0 cache_hits_by_model=1,1 cache_invalidations_by_model=0,0

报告 JSON（同一跑）：
  "cache_hits": 1, "cache_misses": 1,
  "cache_hits_by_model": [1, 1], "cache_invalidations_by_model": [0, 0]
  "model_usage": [{"index": 0, ..., "skins": 0}, {"index": 1, ..., "skins": 0}]

点了名要同一帧摘要之后（scrub 5 --digest 5）：
  model_usage[*].skins 0,0 -> 1,1；摘要 147926aede9de483b6dca85a19a06b12eb466e19f9722c8b5533e58b0bf23a83

编辑那一趟（scrub 0,0,5,0 且产品在第 5 帧写一个键）：
  "cache_hits": 1, "cache_misses": 3,
  "cache_hits_by_model": [1, 1], "cache_invalidations_by_model": [1, 1]
  error: [FAIL] timeline: the scrub WROTE EDIT DATA (...): the ticket forbids this in item 5

appearance 那一句（两模型，只动模型 1 之后的这一拍）：
  instance_streams=hit,written instance_stream_whys=pose_held,pose_moved_and_bytes_moved
  (one row per instance in scene order: ...)

身份表那三行：
  {"name": "bone_matrix_stream", "per_model": true, "advancing_points": 1,
   "reader_test": "tests/test_326_...::TheInstanceStreamStandingTest::test_the_cell_says_which_instance_hit_and_which_one_was_written"}
  {"name": "frame_cache_model_key", "per_model": true, "advancing_points": 1,
   "reader_test": "tests/test_324_...::TheCacheAccountsOneModelAtATimeTest::test_every_model_answers_with_its_own_cell"}
  {"name": "skin_serial", "per_model": true, "advancing_points": 2,
   "reader_test": "tests/test_325_...::TheSummarySkinIsCountedTest::test_the_summary_skin_shows_up_in_the_per_model_rows"}
```

### 验收读数（这一趟真跑的）

- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] build/mmdm.exe`（快档用的就是这一枚；最后一遍
  3 requests: 3 hit，因为只改了身份表里的一句注释）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_289*'` ->
  `cases=10 passed=10 failed=0 errored=0 skipped=0 unknown=0 => green`（20261030T050231Z-pattern-j4.txt）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_324*'` -> `cases=5 passed=5 ... => green`
  （20261030T050249Z-pattern-j4.txt）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_325*'` -> `cases=3 passed=3 ... => green`
  （20261030T050308Z-pattern-j4.txt）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_326*'` -> `cases=4 passed=4 ... => green`
  （20261030T050334Z-pattern-j4.txt）。
- 相邻那几趟（都在原来的格子上判）：`test_15_timeline*` 13、`test_103*` 4、`test_123*` 3、
  `test_125*` 10、`test_185*` 7、`test_272*` 4、`test_287*` 5、`test_297*` 11、`test_301*` 6、
  `test_305*` 6、`test_306*` 5、`test_309*` 4、`test_310*` 5，全部 `failed=0`。
- `mise run lint` -> `[lint] python scripts/lint/source_hygiene.py --all`，无一条命中。
- 改前那一枪（RED-A）用的也是同一批命令，只是 `src/` 退回基线并重建；跑完把这一票的改动原样放回、`touch`
  源文件、重建（Windows 上 `cp` 保留 mtime，不 touch 就只会在旧目标文件上"什么都没重建"）。

### 留了什么旧账与判不了什么

- 失效面仍是整条的：条目一编辑就整条作废（`the_entry_still_answers` 比的是整批身份）。逐模型那一半今天
  只活在"一格一模型"这个形状与"哪一份丢了答案"这个读数上，**判定仍然是整批的** —— 这是票 09 的事。所以
  `test_324` 今天判的是"两份都失效"，票 09 落地后它会红在 1,0 上，那正是它该红的时候。
- 逐实例骨矩阵流的版本仍是整批一个内容摘要（`viewport_bone_stream_version()`）。票 04 换的就是它；
  `instance_stream_whys` 里那个 `bytes_moved` 今天说的就是"整批那个摘要动了"。
- 摘要与装配仍然各蒙各的：这一票只让摘要那一路的蒙皮**被记下来**（所以同一帧"装配 + 摘要"今天读 2），
  共用一份蒙皮结果是票 14（那时这一格会停在 1）。
- 判不了"读它的那条测试真的读了那一格"：指针证明那条测试在、没被注掉；它读的到底是哪一格，只有那条测试自己
  说得清，去读它的正文并猜"读的是哪一格"就是判措辞。
- 判不了"一个身份真的只有一个推进点"（与票 01 同一条）：表是声明，只有编译器/链接期说得出口。这一票新加的三行里
  `skin_serial` 就是两处（求值那一路与摘要那一路），表里逐字列着，`test_289` 按名钉住。
- 判不了"这一行写了却永远不被推进"：`advanced_by` 是声明，不是计数。
- 编辑那一趟（`test_324` 的第二趟）场景用的是产品自己的 `$MMDM_TIMELINE_WRITE_EDIT`：那道门本身就是一条
  判据的反证门（`test_15` 判它必须让那一趟变红），所以那一趟 rc=1 是那道门的事；判据里钉住了"红的理由就是
  这一条"，于是这两格读到的确实是一次真的写下的编辑之后的样子。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票。

## 主控改的票面一处（随 03 落地）

原第 2 条写"今天两份都重传，这就是起点"。03 落地时量到的现场相反：两模型、只动一份的那一拍今天**已经**是一份命中
加一份重传——命中凭的是逐实例的姿态身份（那份模型的姿态号没动），不是整批版本串。所以 04 要换的不是"命中有没有
发生"，而是"凭什么"：版本串今天是**整批一个内容摘要**，每拍把全部模型的骨矩阵与形态权重都读一遍去算它。04 的票面
已按这个现场改写（判"版本读了哪些行"，不再判"有没有命中"）。
