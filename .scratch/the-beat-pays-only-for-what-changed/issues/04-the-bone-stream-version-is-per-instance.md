# 04: 骨矩阵流的版本按实例算

**What to build:** 骨矩阵流的版本从"整批一个内容摘要"改成逐实例。今天装配用一次摘要盖住所有模型的骨矩阵与形态权重：
每一拍都把所有模型的骨矩阵现算一遍喂给它，任一模型动一下那一串就换。逐实例之后，这一拍要算版本的只有"姿态号动过"
的那几份，其余实例的版本就是它写下去时的那一个。传的量不变（只动一份时本来就只传那一份，03 已量到"一份命中 +
一份重传"），这一票换的是**凭什么**判命中，以及算版本要读多少行。每拍上传的顶点字节在票 10 之后本来就已经是 0，
这一票不动那一半。

**Blocked by:** 03

**Status:** resolved

- [ ] 上传账多一格"这一拍算版本读了多少行骨矩阵"：两模型工程、只动模型 1 的骨，这一格 = 模型 1 的骨数 + 1（今天 = 两份模型的骨数 + 2）；把与这次编辑无关的那份模型的骨数翻倍，这一格不涨。
- [ ] 传的量不涨：同一工程只动模型 1 时 `uploaded_bone_matrix_rows` 只增"模型 1 的骨数 + 1"那么多行、模型 0 的行数不涨，`uploaded_morph_weight_bytes` 同理；两个模型同时动时两行都涨；都没动时两行都是 0。这三条今天已经是这样，改完之后必须还是这样。
- [ ] 逐实例说明里，命中的那一份写明"版本没变"，重传的那一份写明"版本变了"——说明读的是逐实例版本，不是整批摘要。
- [ ] 单模型工程的每拍上传字节与改前逐位相同——逐实例切分不能换来多传。
- [ ] 反证：把逐实例版本退回成整批摘要（`$MMDM_*` 注入），第一条必红（那一格跳回全部模型的骨数）。

## 判不了什么

换资产几何那一路不在这一票（材质与几何身份是 A5，射程外）。全部实例都在动的情况逐实例切分没有收益，本票也不打算有。
CPU 侧只判"读了多少行"，不判算摘要用了多久。

## 主控改的票面（随 03 落地）

原票面写"今天任一模型动一下所有实例一起重传"，03 量到的是相反：今天已经是一份命中加一份重传（命中凭逐实例姿态号）。
真实剩下的是版本串的范围与代价——每拍把所有模型的骨矩阵现算一遍去算一个摘要。上面第 1、3 条就是照这个现场写的，
第 2 条把"今天已经对了的传量"改成不许退回去的约束，不是给一条红让路。


## Report

### 做了什么（逐条对验收点）

先说现场，照票面末尾那一节：两模型只动一份时今天已经是一份命中加一份重传（命中凭逐实例姿态号），
真正剩下的是版本串的范围与代价 —— 每一拍把所有模型的骨矩阵现算一遍去算一个整批摘要。这一票换的就是它。

1. 逐实例版本。`src/session/viewport_scene.cpp`：
   - `the_bone_stream_version_of_one(model, result, rows_read)` 是这一份实例自己的那一串：同一个前缀
     （`mmdm.bone-matrix-stream/1`）、同一个摘要算法，只读这一份模型的骨矩阵与形态权重。场景里只有一份模型时
     它与整批那一串逐字相同（下面第四条就是拿这一点当判据）。
   - 装配每一拍：姿态号没动的那一份沿用它上一批那个串（不重算、一行骨矩阵都不读）；姿态号动过的才现算它
     自己那一串。`ViewportInstanceData::beat.version` 写的就是这一串，设备的命中键与批次摘要读的都是它。
   - `the_bone_stream_version(models, results, rows_read)`（整批那个摘要）留着，只由反证注入走；旧出口
     `viewport_bone_stream_version()` 删掉（`src/` 里没有别的读者），新出口是
     `viewport_version_cells()`。
   - 数据路径（`build_viewport_scene`，`viewport_dump` 那一支）仍是一次整批摘要：它一拍只装配一次、
     没有"上一批"可比，逐实例切过去只会多算一遍。
2. 上传账多一格。`version_read_bone_matrix_rows=<n>` 印在两个面上、同一个来源
   （`ViewportAssembly::version_bone_matrix_rows` 与 `ViewportScene::version_bone_matrix_rows`）：外观
   读数那句话（`appearance`）与上传账那句话（`viewport_ledger`）。读者是 `test_327`。
3. 逐实例说明读的是逐实例版本：`the_stream_standing_why()` 里那一对词从 `bytes_held` /
   `bytes_moved` 换成 `version_held` / `version_moved`（命中那一行说"这一份带着的还是上一批
   那一个串"，重传那一行说"算出来的是另一个串"）。读者是 `test_328`。票 03 的 `test_326` 明写它不判
   这两个词的取值，所以这里换词没有别的既有判据跟着动。
4. 反证注入 `$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH=1`：逐实例版本退回整批一个摘要（每一拍把每一份模型的
   骨矩阵都读一遍），产品自己在 stderr 打一行 `[WARN] ... TEST INJECTION ...`
   （`src/session/viewport_scene.cpp` 的 `warn_about_the_injection()`）。
5. 三支新判据（编号 327–329，只用了这三个号）：
   - `tests/test_327_the_version_reads_only_the_moved_instance.py`（5 条）：这一格 = 模型 1 的骨数 + 1；
     无关那份模型的骨数翻倍（四 -> 八）它不涨；什么都不动读 0；单模型工程每一拍与"整批一个摘要"那一臂逐字相同；
     注入那一臂红；改答案里的值那一臂红。
   - `tests/test_328_the_standing_says_the_version_held.py`（4 条）：一句一条实例、词都在那一族里；刚开
     工程 `nothing_held`；什么都不动两行都是 `pose_held_and_version_held`；只动模型 1 那一拍命中行
     `pose_held_and_version_held`、重传行 `pose_moved_and_version_moved`；注入那一臂的命中行掉成
     `pose_held`（红）；对调两行那一臂红。
   - `tests/test_329_the_transfer_grows_only_for_the_moved_one.py`（4 条，真窗口）：两份一起动 -> 两格都涨
     （10 行 / 32 字节）；什么都不动（转视角，画面确实重画了）-> 两格都是 0；只动模型 1 -> 5 行 / 16 字节；
     改答案里的值那一臂红。它在 `tests/window_ledger.py` 里登记了一笔窗口冷启预算（1）与那一行的理由。
6. 票面第 1 条那两句话的现场：
   - 两模型 4+4 根骨、只给模型 1（身份 #2）写一个键：`version_read_bone_matrix_rows=5`（整批那个摘要会是 10）。
   - 把无关那一份换成八根骨（产品自己的 add_model + save_project 拼出来的两模型工程）：仍是 5（整批会是 8+1 与
     4+1 = 14）。
   - 注入那一臂：14（红）。

### 改判据的清单与理由

- 既有测试文件一条没改。唯一动到的既有测试机器那一半是 `tests/window_ledger.py` 的登记表：新增
  `test_329_...` 的一笔预算（1）与那一行的理由，形状照表里其余每一行的样子。它不判任何产品行为。
- 改了一处产品级注入（票 03 的那一个，仍是测试专用开关）：
  `$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1`。
  - 原来它做什么：只把逐实例姿态身份换成整批那个合并号。那时判定命中还有整批版本那一条，整批版本也会一起变，
    所以那一臂把每一份实例都写成"重传" —— `test_307` / `test_309` / `test_326` 的反证臂就红在
    "一份命中 + 一份重传"变成"两份重传"。
  - 现在改成做什么：这一臂里逐实例版本不再为命中作答（整批那个身份号独自决定），并且产品为它自己打一行
    `[WARN] ... TEST INJECTION ...`。原因：这一票之后逐实例版本是第二条同样成立的判据，只换身份的话，命中的
    那一份会被版本那一条正当地留下，03 那三条反证就再也不会红 —— 那不是产品变坏了，是那一条注入不再能把
    "凭什么判命中"退回这一个身份号。
  - 为什么不是弱化：03 那一条判的事实（"一份模型的姿态动了，另一份就不该再被重写"）一字未动，改完后
    `test_307` / `test_309` / `test_326` 在那一条臂上仍然红（读数在第四节），而且它们没被改
    一个字节。另一个方向（版本）的反证由这一票自己的 `$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH` 提供，
    两支各管一条判据，没有合成一个开关。
  - 不这么写的另一个选项是去改 03 那三份模块的反证臂（把两个注入一起开）。我没有动它们：票面边界说别动别的票
    的文件，而且那样会让三份模块各写一遍"要开两个开关"，把一处事实散成三处。
- 新测试的判词与"判不了什么"写在各模块的文件头里。

### 反证那一枪的原始红输出

产品级注入 `$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH=1`（两模型 8+4 根骨、只动模型 1 的那一份；同一枚
exe，注入与否只差一个环境变量）：

```
[T327] D: injected rows first=14 quiet=14 edit=14 -> the injected run: the beat after the edit reads
  version_read_bone_matrix_rows=14, expected 5 (the bone matrix rows of the one model whose pose moved, plus the
  identity row); [the answer's tail is echoed in the red]
RED-T327: the injected run: the beat with nothing moved reads version_read_bone_matrix_rows=14, expected 0
  (this beat carries the versions the batch already holds, so it reads no bone matrix row at all)
RED-T327: the injected run: the beat after the edit's beat reads version_read_bone_matrix_rows=14, expected 0
  (the control arm on the same project reads 5 / 0 / 0)
```

同一支注入在逐实例说明那一面（票面第 3 条）：

```
GOOD-EDIT-WHYS     ['pose_held_and_version_held', 'pose_moved_and_version_moved']
INJECTED-EDIT-WHYS ['pose_held', 'pose_moved_and_version_moved']
RED-T328: the injected run: the hit row says 'pose_held' and not that this instance's version did not change
  (version_held): the row has to answer why THIS instance's bytes are still the device's, not whether the whole
  batch moved
```

产品自己那两行警告（真窗口、`QT_QPA_PLATFORM=windows`、只开一个注入；stderr 原样）：

```
[WARN] viewport: $MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH=1 is injected: one summary covers every model, so the
version is computed from every model's bone matrices on every beat (counter-proof: the per-instance version must go
red and that count must jump back to every model's rows). This is a TEST INJECTION, not a normal path.
[WARN] viewport: $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1 is injected: every instance's pose identity is the
batch's, and that one number alone decides the hit - this instance's own version does not answer for it
(counter-proof: back to one identity per batch, one model moving must write every instance). This is a TEST
INJECTION, not a normal path.
```

两臂的值：单模型工程上整批摘要与逐实例摘要本来就是同一个数，所以那一臂的每一拍批次 sha256 与两格读数逐字相同
（`[T327] C` 那一行）。两模型工程上两臂交出去的字节相同、版本号不同，批次摘要（它把版本号也摘要进去）
因此会换；判据当场比的是那一批的批身份那一串（帧 / 逐实例姿态 / 实例数 / 顶点 / 索引）与每拍写了几份实例，
两臂逐字相同。03 那一支注入的反证（`test_307` / `test_309` / `test_326`）改前红、改后红，
判词一字未动。

### 关键读数（这一跑）

```
[T327] A: rows first=10 quiet=0 edit=5 quiet=0 (the whole batch would be 10)
[T327] B: unrelated model 8 bones, edited model 4 bones -> the edit's beat reads 5 row(s) (the whole batch would be 14)
[T327] C: one model, batch 6076e0a0516e79bf at all four beats; rows [5, 0, 5, 0] (one summary: [5, 5, 5, 5])
[T327] D: injected rows first=14 quiet=14 edit=14 (red, see above)
[T327] E: a doctored reading: the beat after the edit reads version_read_bone_matrix_rows=14, expected 5
[T328-A] whys ['nothing_held', 'nothing_held'] -> ['pose_held_and_version_held', 'pose_held_and_version_held']
[T328] A: ['hit', 'written'] -> ['pose_held_and_version_held', 'pose_moved_and_version_moved']
[T328] B: injected whys ['pose_held', 'pose_moved_and_version_moved'] (red, see above)
[T328] C: a doctored reading: the hit row says 'pose_moved_and_version_moved' and not ... (version_held)
[T329] A: both moved -> rows 10 morph 32
[T329] B: nothing moved -> rows 0 morph 0
[T329] C: only model 1 moved -> rows 5 morph 16 (one instance is 5 row(s) / 16 byte(s))
[T329] D: the one-moved beat transferred 10 bone matrix row(s), expected 5
```

### 验收读数（这一趟真跑的，命令与原样的行）

- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build` -> `[OK] ...build\mmdm.exe`（这一枚 exe 的 sha256 =
  f7aed96462e5aacf0b952e8c2344a611d0d3b77fd8eb983617ac2013fecc6075，就是下面每一跑读数里那一格）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_327*|test_328*|test_329*'` ->
  `counts: cases=13 passed=13 failed=0 errored=0 skipped=0 unknown=0 => green`
  （20261030T055300Z-pattern-j3.txt）。
- 我的读数面的既有消费者（`--pattern 'test_177*|test_178*|test_62*|test_266*|test_272*|test_175*|test_185*|test_299*|test_289*|test_307*|test_309*|test_324*|test_325*|test_326*|test_15_timeline*'`）->
  `counts: cases=102 passed=102 failed=0 errored=0 skipped=0 unknown=0 => green`
  （20261030T055029Z-pattern-j3.txt）。其中上传账那几格（`uploaded_bone_matrix_rows` /
  `uploaded_morph_weight_bytes` / `uploaded_*_bytes` / `created_*_buffers`）仍由 `test_177` /
  `test_178` / `test_266` / `test_272` 判，全绿。
- `mise run test --tier self-test --no-build -j 3 --pattern 'test_run_all_cold_start_budget*'` ->
  `counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green`（20261030T054913Z-pattern-j3.txt，
  新模块的窗口预算与主机分发表在这一跑里被重判）。
- `mise run lint` -> `[lint] python scripts/lint/source_hygiene.py --all`，一条命中也没有。

### 留了什么旧账与判不了什么

- 整批那个摘要今天仍存在于数据路径的一拍装配里（`build_viewport_scene` 的 `bone_stream_version` 那一
  格）：它一拍只有一次装配、没有上一批可比，逐实例切过去只是多算一遍，所以没切。看它的是 `test_299`，那一
  格的定义没动。
- `version_read_bone_matrix_rows` 只在会话装配那一侧有意义：数据路径把它留 0，也不把它写进
  `viewport_dump` 的 JSON（没有读者的格不进）。
- 换资产几何那一路不在这一票（A5，射程外）。由此留一处没被证明的边角：姿态号没动、资产却换了的同一拍，这一份
  实例沿用上一批那个版本串（评测没变，骨矩阵与形态权重因此也没变）；"资产换了骨数也跟着换"那种资产不在本仓的
  现场里，这一票不为它作证。
- 全部实例都在动的情况逐实例切分没有收益（票面自己说了），本票也不打算有；`test_327` 只判"只动一份"与
  "都不动"。
- 判不了算一个内容摘要用了多久：这一格只数"读了多少行"，不判时长。
- 判不了 GPU 真的收了多少字节之外的"凭什么"：`test_329` 判的是上传账那两格（真窗口），"凭什么判命中"是
  `test_327` / `test_328` 的事，两者不同源、互相不为对方作证。
- 原票面写"每个模型的骨矩阵现算一遍喂一个摘要"的那一支仍有一个读者：反证注入（每拍读遍全部模型），那一臂的值
  就是票面第 1 条的"今天 = 两份模型的骨数 + 2"。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票、没有搬
  `.scratch/performance/` 的两份依据。
- 我这一棵树基于 `a8350536`，主检出的 04 票面比它新（主控在 `c69842dd` 那一支上改过票面）。这次提交
  只把那一份票面取过来（`Status: claimed` 一字未改）并在末尾追加这一节 Report，没有替主控改票面上的任何
  验收点。
