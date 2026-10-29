# 01: 身份表与逐模型的账

**What to build:** 会话报得出"哪一份模型的运行态被重建了几次、采样器重建了几次、这一拍蒙了几次"，连同资产解析命中与离屏设备创建一起进读数；同时把会拿身份做决定的每一处登记成"这个身份回答哪一件事、谁推进它、谁读它、什么让它失效"。

表以代码里的类型与字段固定，不另立一份文档副本；`spec` 与票只写每个身份回答哪一件事，不重抄键名。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

## 验收点（据今日现状改形；四条改形的理由在下面一节）

- [x] 两模型工程：dump 报出两份模型各自的运行态重建次数，逐模型各一行、合计等于今天的整批数；一拍换帧不重建
      任何一份，所以模型 0 那一格不涨（今天没有这一格，改前必红）
- [x] 同一操作下采样器重建次数同样按模型各一格（同一趟读数、同一行）
- [x] 一拍里视口账的"蒙了几次"按模型各一格，合计等于今天那个整批数（`skin_count` 不变，
      `skin_count_by_model` 是它的几行，和等于它）
- [x] 关掉帧缓存与物理时，这些计数与今天的整批路径逐位相同：每份模型各 1 次运行态、各 1 次采样器重建、
      姿态不动时蒙 0 次，且逐模型的合计等于今天那个整批数
- [x] 资产解析次数与命中各报一格：`asset_parses` 挂在解析门（`load_model_file`），命中取装配侧已有的
      `asset_geometry_reused`（`asset_geometry_hits`），两条出口都只在既有列后面加列
- [x] 每个身份都答得出"它回答哪一件事、谁推进它、谁读它、什么让它失效"，表以代码里的枚举与声明表固定
      （`src/session/identity_table.h`），读数只有一份（dump 的 `identities` 段 + 摘要行的 `identities=` 格）
- [x] 反证：把每一行改报整批的数（`$MMDM_MODEL_COUNTS_FROM_THE_BATCH=1`），前两条必红并点名模型 0

## 票面这四条改形的理由（主控定，照改）

1. 原第 4 条"关掉帧缓存与物理时这些计数全为 0"做不到也不该判：一次开会话就有每份模型各一次运行态与
   采样器重建（`tests/test_265_the_beat_stops_rebuilding_what_it_could_keep.py:130-136` 正是按 1 判）。
   改成"每份模型各 1，姿态不动时蒙 0 次，逐模型的合计等于今天那个整批数"。
2. 原第 5 条"没有一个身份有两个推进点"按下面"收成了一个推进点"那一节处理：收不动的（逐模型约束图槽：
   `grow_the_graph_slots` 长出那一格、`move_the_model_slot` 跟着实例挪位置）不假装，表里自己列两个，
   本文件 `## 判不了什么` 点名，`test_289` 把那一行按名钉住。
3. 原票面的"离屏设备创建"这一格：身份行登记，读数判不了（08 才给出口）。表里那一行
   `has_a_reading=false`、`advanced_by` 空，`test_289` 判"它是唯一这样的行"。
4. 原第 4 条同时要保住"关掉之后逐位结果与今天相同"：这一条用既有的逐位判据证明，不新造
   （`tests/test_265_the_beat_keeps_its_state.cpp` 的 PICTURE 摘要与 `tests/test_178` / `test_192` 的同一批字节）。
   本票没有改动求值、装配或提交字节的任何一条路径。
5. 原第 1 条"只改模型 1 的一个键：模型 0 那一格不涨"改形为"一拍换帧（重算）不重建任何一份，两份都停在
   1"，理由：这一票不改任何缓存或失效行为，而今天的运行态是整批重建的（任一份模型的采样器换了就丢掉
   全部运行态，`skeleton_evaluator.cpp` 的 `sampler_for` → `resident_->clear()`）。所以"改一份不连坐
   另一份"今天做不到，也不能由这一票假装做到：这一票交付的是"读得出来"。一行一份、每份读 1、合计读 2
   已经把"逐模型"与"整批一个数"分开了（整批一个数会读成 2,2）；等到 03/04 把失效逐模型化，同一份判据
   就会红在"模型 0 那一格也涨了"，那正是它该红的时候。

## Report

### 做了什么（逐条对验收点）

1. 逐模型的账：`SkeletonEvaluator` 长出 `ModelUsage`（`runtime_builds` / `sampler_builds` / `skins` /
   `skinned_vertices` / `skin_containers`），一行一份模型；整批那四个访问器
   （`runtime_builds()` / `sampler_builds()` / `skinned_vertices()` / `skin_containers()`）改成那几行的和，
   另加 `skins()`。行为一格不变：同一个 `keep_the_state` 里建、同一个 `sampler_for` 里绑、
   同一个 `skin()` 里蒙。
2. 出口一（脚本面）：`timeline_dump` 的报告多了 `model_usage`（逐模型行）、`model_usage_totals`（三个合计）、
   `asset_parses`、`identities`（身份表）；摘要行在既有的十二列之后追加
   `models= runtime_builds= sampler_builds= skins= runtime_builds_per_model= sampler_builds_per_model=
   skins_per_model= asset_parses= identities=`。既有列一字不动、次序不变；`frame_identity` 仍是那七格。
3. 出口二（视口面）：`ViewportScene` / `ViewportAssembly` 多 `skin_by_model` 与 `asset_geometry_hits`；
   `skin_count` 仍是今天那一格（这一拍蒙了几次），逐模型那几行由 `viewport_skin_cells` 一处印出来。
   上传账（`viewport_ledger`）的 JSON 与那句人读的话都多 `skin_count_by_model`、`asset_parses`、
   `asset_geometry_hits`；外观读数（`appearance`）的那句话读同一处。`viewport_dump` 的报告与摘要行
   多 `asset_parses` / `asset_geometry_hits`。
4. 资产解析次数：`io/pmx_reader` 的解析门 `load_model_file` 自己数（进程级、成功一次加一），
   读数叫 `model_parses()`。命中取装配侧已有的 `asset_geometry_reused`，数成 `asset_geometry_hits`。
5. 身份表：`src/session/identity_table.h/.cpp`。枚举 + 声明表（一处声明、编译器看得见），一行答四件事：
   `answers` / `advanced_by`（符号名列表，长度就是推进点的个数）/ `read_by` / `invalidated_by`，
   外加 `has_a_reading`。十行：`edit_version`、`gesture_version`、`pose_serial`、`asset_identity`、
   `batch_identity`、`offscreen_device`、`model_identity`、`ik_graph_slot`、`frame_cache_entry`、
   `session_sequence`。不另立文档副本：读数由 `identity_table_json()` 从这张表生成。
6. 收成了一个推进点的四个身份（行为不变，只是把"谁推进它"收成一处）：
   - 逐模型号：`identity_cursor_` 的三个写点 `timeline_edit.cpp:375 / 390 / 538` 收成
     `raise_the_identity_cursor()`（`allocate_model_identity()` 就是它再走一步）。
   - 候选姿态版本：`timeline.cpp:166`、`timeline_gesture.cpp:42 / 62` 收成 `put_the_gesture()`。
   - 驻留状态的那一对版本：`timeline_gesture.cpp:75`、`timeline_world.cpp:291 / 344 / 396` 收成
     `the_resident_state_holds_this_edit_version()`。
   - 会话序号：`timeline.cpp:162 / 933` 收成 `begin_a_new_session_generation()`。

### 改判据的清单与理由

- `tests/test_272_the_ledger_keeps_the_skin_count.py`（唯一改形的既有判据，`test-disciplines.md` §0.4）：
  原来判"答案的 JSON 里名字带 skin 的格恰好一个 `skin_count`、那句人读的话里 `skin_count=` 恰好一处"；
  改成判"合计仍只有一个名字 `skin_count` 与一处 `skin_count=`；逐模型那一格叫 `skin_count_by_model`，
  行数等于场景的实例数、每行 0 或 1、和等于合计"。为什么不是弱化：合计那两臂一字未动地保住
  （格名唯一 + 印一次），新增的是它旁边一族不同的数必须与它对得上；读数的名字从 `["skin_count"]` 变成
  `["skin_count", "skin_count_by_model"]` 只是跟着产品面走。反证臂保住并加了一条：`skins`（同一个合计的
  第二个名字）仍然红，新加的"逐模型和小于合计"也红。这一改动来自票面第 3 条（视口账改成"逐模型各一格 +
  合计"），不是为了让一条红变绿。
- 没有别的既有判据被改：`test_178` / `test_192` / `test_261` / `test_265` / `test_266` / `test_279` 都仍然在
  原来的格子上判（`skin_count` 还是那个合计、`runtime_builds` 还是那个整批数）。

### 注入/反证那一枪的原始红输出

改前那一版产品写下的读数（没有逐模型那一段，本票开工时必红）：

```
RED-A (the reading this product wrote before the ticket: no per-model section):
  - the reading before the ticket: the report carries no model_usage rows (it reads None): the per-model counts this ticket is about cannot be read at all
```

产品级反证 `$MMDM_MODEL_COUNTS_FROM_THE_BATCH=1`（每一行改报整批的数，形如既有
`$MMDM_MODEL_IDENTITY_FROM_POSITION`；开的时候产品自己打一行 `[WARN] ... TEST INJECTION ...`）：

```
RED-B (product injection MMDM_MODEL_COUNTS_FROM_THE_BATCH=1):
  - the injected run: model 0 reports runtime_builds=2, expected 1: one session opened once builds each model's state once, and a re-evaluation that keeps it builds none
  - the injected run: model 0 reports sampler_builds=2, expected 1: the sampler of each model is bound once per session, not once per frame
  - the injected run: model 1 reports runtime_builds=2, expected 1: ...
  - the injected run: model 1 reports sampler_builds=2, expected 1: ...
  - the injected run: the batch runtime_builds=2 and the per-model rows sum to 4: the batch number is the sum of the rows, not a second count that can disagree with them
  - the injected run: the batch sampler_builds=2 and the per-model rows sum to 4: ...
```

同一份判据在不注入时是绿的（`[T287] A: 2 model(s) -> [(0, 1, 1, 0), (1, 1, 1, 0)]`、
`[T287] B: totals={'runtime_builds': 2, 'sampler_builds': 2, 'skins': 0} for 2 model(s)`），所以红的不是判据本身。

另外两枪（改答案里的值 / 改前没有那一格）：

```
RED-C (a doctored reading: model 0 says 2):
  - a doctored reading: model 0 reports runtime_builds=2, expected 1: ...
288 RED-A (parses): the reading before the ticket: the report carries no whole number in 'asset_parses' (it reads None): the parse count and the hit count have to be cells of their own
288 RED-A (hits):   the reading before the ticket: the report carries no whole number in 'asset_geometry_hits' ...
289 RED-A: the reading before the ticket: the report carries no identities section (it reads None): every identity this session decides with has to be registered in one place
```

### 关键读数长什么样（这一跑）

```
timeline dump: ... models=2 runtime_builds=2 sampler_builds=2 skins=0 runtime_builds_per_model=1,1
sampler_builds_per_model=1,1 skins_per_model=0,0 asset_parses=2 identities=10

{"model_usage": [{"index": 0, "runtime_builds": 1, "sampler_builds": 1, "skins": 0},
                 {"index": 1, "runtime_builds": 1, "sampler_builds": 1, "skins": 0}],
 "model_usage_totals": {"runtime_builds": 2, "sampler_builds": 2, "skins": 0},
 "asset_parses": 2}

viewport dump: ... identity=frame:0/start:0/preview:data-path/pose:0/edit:0/instances:2/vertices:48/indices:144
asset_parses=1 asset_geometry_hits=1

上传账（两模型的一拍）：skin_count=2 skin_count_by_model=1,1 ...
```

### 验收读数（这一趟真跑的）

- mise run build -> [OK] build/mmdm.exe（快档与整档用的都是这一枚 exe，exe-sha256=a63df066...）。
- mise run test --tier fast --pattern 'test_2*' --no-build -j 7 -> cases=782 passed=782 failed=0
  errored=0 skipped=0 unknown=0 => green（build/test-results/20261029T143437Z-pattern-j7.txt）。
- mise run test --tier fast -j 7（整档快档）-> cases=2180 passed=2180 failed=0 errored=0 skipped=0
  unknown=0 => green（build/test-results/20261029T144018Z-fast-j7.txt）。
- 上面那一枚 exe 是提交之后重建的：pre-commit 的 clang-format 动过四个文件的空白，所以受理用的
  build 与两条跑都在那一次重排之后（判定与字节都没变，重排只在空白上）。
- 同一棵树的上一趟整档（22:18）红过两条窗口臂，各自单独跑都是绿的：test_110 那条判的是"任何请求点名外观之前
  视口不持有任何一批"（读的是窗口自己那一格的上交时机），test_92 那条判的是"跑飞的脚本已经跑到第一行"（读的
  是一个刚写下的 marker）。两条都不读本票的任何一格；它们是不是负载型判据不在本票射程，记在这里免得下一趟
  把这两条红当成这一票的回退。

### 留了什么旧账

- 运行态的重建仍是整批的：任一份模型的采样器换了就丢掉全部运行态（`sampler_for` → `resident_->clear()`）。
- 装配侧也仍是整批的姿态身份（`viewport_pose_identity` 读的是求值器那一个 `pose_serial`），所以"只蒙
  变了的那一份"还没有发生；本票只是让它读得出来。
- 设备侧的逐实例顶点流身份、离屏设备的创建次数都不在这一票（08 / 更后面的票）。
- `scene_for_write_back()` / `ik_graph_for_write_back()` 拿到写回引用就涨编辑版本：这一票没有动它
  （动它就是改失效行为）。见 `## 判不了什么`。

### 给后面票（03/04/11）的契约

- 逐模型计数怎么读：`SkeletonEvaluator::model_usage()` 是唯一的行源，`usage(model_index)` 的五行各是那一份
  模型的；整批访问器是它们的和，**不许**再存一份整批字段。脚本面读 `timeline_dump` 的 `model_usage` /
  `model_usage_totals`，摘要行读 `runtime_builds_per_model=` 这种"每模型一格"的列；视口面读上传账的
  `skin_count`（合计）与 `skin_count_by_model`（逐模型），两者必须相等。
- 身份表怎么加一行：在 `identity_table.h` 的 `IdentityRow` 里加一个枚举值，在 `identity_table.cpp` 的
  `table()` 里加一行（`answers` / `advanced_by`（符号名列表）/ `read_by` / `invalidated_by` /
  `has_a_reading`），编译器的`switch`与 `test_289` 会盯着名字集合；有读数的行要真的把它报出来，
  没有的就把 `has_a_reading` 写成 false 并在票里写清判不了什么。
- 反证缝的名字：`$MMDM_MODEL_COUNTS_FROM_THE_BATCH=1`（每一行改报整批的数）。它在
  `src/session/model_usage_cells.cpp` 一处读环境变量，开的时候产品自己打一行 `[WARN]`。

## 判不了什么

- 不判墙钟：这一票一格时长也没有。
- 不判这些重建是不是必须的：缓存与失效一个字节都没改（见"留了什么旧账"）。
- 不判"改一份模型不会连坐另一份"：今天的运行态是整批重建的，判它必红而这一票不许改行为（票面第 1 条
  改形的理由）。
- 不判离屏设备的创建次数：08 才给它出口；这一票只把那一行登记下来，并让读数说它是唯一没有读数的那一行。
- 判不了"一个身份真的只有一个推进点"：表是声明，只有编译器/链接期说得出口"这条路只有一处写"。
  能收的收成了四处函数（见上），收不成的两处点名如下：
  - 逐模型约束图槽：`TimelineSession::grow_the_graph_slots()` 与 `TimelineSession::move_the_model_slot()`
    都动那一格（长出 vs 跟着实例挪位置，不是同一件事）。
  - 驻留状态的候选姿态版本另有一个写点 `timeline_gesture.cpp` 的 `beat_the_gesture()`（`ensure_evaluation_at`
    之后就记下候选版本）：它不能并进 `the_resident_state_holds_this_edit_version()`，因为那条路不该碰编辑
    版本那一格。
- 判不了 `edit_version` 的严格性：`scene_for_write_back()` / `ik_graph_for_write_back()` 只要拿到写回引用
  就涨一格（没改也涨），所以"版本动了 = 编辑数据真的变了"不成立。这一条只有改失效行为才能修，不在本票。
- 判不了"表里那些符号名与代码里仍然同名"：不读 `src/` 的文本，没有读数能回答。
- 不判画面：这一票一个像素也没动。
