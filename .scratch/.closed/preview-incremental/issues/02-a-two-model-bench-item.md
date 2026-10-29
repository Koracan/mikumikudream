# 02: 一条"两个模型只动一个"的待测项

**What to build:** bench 里有一条待测项，两臂的差别只有一个：这一拍是动了一个模型还是两个。臂内键密度、顶点数、骨数相同，读数里带上逐模型计数（来自上一张票）与视口装配那两格相位。

场景用产品自己的存盘造出来，复用仓库里已经存在的那对两模型工程；不新增样机字节，不动样机清单。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

票面第 5 条反证在票 03 落地之后**两条都成立**（下面"03 之后的重跑"一节是这一枪的读数原文）：A 臂
`runtime_builds_per_model=1,2` / `sampler_builds_per_model=1,2`，B 臂两格都是 `2,2` —— 只动一份模型
时模型 0 那一行一格都不涨。票 03 之前这里只成立一半（运行态那一格是整批重建的，两臂都涨），那一半的原文
也留在下面当证据。还没分开的只剩装配侧那一格（`skin_count_by_model` 两臂同数），它等票 04。

- [x] `mise run bench` 里出现这一条，读数带着它自己的前提（被量的是哪一份二进制、机器当时什么状态）
- [x] 读数里能读出"两臂只差动了几个模型"：逐模型计数与装配相位都在
- [x] 这一条只记不判，没有阈值、没有红绿
- [x] 仓库里没有新增样机字节，样机清单逐字不变
- [x] 反证：把两臂改成"两个模型都动"，逐模型计数那一格必须变化（`sampler_builds_per_model` 票 03 之前就变，
      `runtime_builds_per_model` 03 之后也变 —— 见"03 之后的重跑"）

## 这一票交了什么

### 一、活会话上的一格读数：`model_usage`

逐模型的重建 / 绑定那几格在票 01 之后只有一个出口：`timeline_dump`。而 dump 自己开一个会话、唯一的编辑缝
写死在 `scene_.models[0]`，所以"只改模型 1"这件事根本没有读者。这一票补的就是那一格：

- `src/session/session_decls.cpp`：一行 `model_usage`（`NamedReading`、`Context::Session`、可见），
  与 `appearance` / `digest` 同族；
- `src/session/session_rows.{h,cpp}`：`kModelUsageRow`，答案取 `session/model_usage_cells.h` 那唯一一份；
- 两格，都是申报过的会话格（`WhenModelUsageIsNamed`）：`model_usage_rows`（逐模型那几行，产品自己的
  JSON）与 `model_usage_columns`（它旁边那一句，两个合计与两个逐模型列都在里面）。为此
  `src/session/session_state.{h,cpp}` 与 `session_state_json.{h,cpp}` 各加一条：一格时机、两个格名、
  一个 `SessionModelUsage`（两串已渲染好的文本），不给行为加任何分支。

两件在做的过程中被仓库自己的判据逼出来的事（都不是判据的运动，是形状）：

1. `test_125`（读数成为自己的算子）要求**每一条 NamedReading 都拥有自己那一族申报过的格**：答案里
   自造一个 `{"model_usage": [...]}` 的键不算数。所以那两格进了会话状态那张表，而不是留在算子的答案里。
   `tests/test_123_session_state_shape.{cpp,py}` 与 `tests/instrument_self_report.py` 的时机闭集跟着多一个名字
   （那三处各自管一张形状表，不是第二份读数）。
2. 蒙皮那一格**不属于这条读数**：它是累计数，装配（`appearance`）每要一批字节就让它涨，而同一条读数两个
   面（算子面 / 脚本面）必须答同一份（`test_125` 判这一条）—— 于是 `model_usage` 只答逐模型的重建与绑定，
   蒙皮留给 `appearance`（它的 `skin_count_by_model`）。`session/model_usage_cells.{h,cpp}` 因此多一对
   `model_usage_rebuild_json` / `model_usage_rebuild_columns`：事实仍只有一处（`ModelUsageRow`），
   dump 那一份（含蒙皮）一个字节没动。

产品行为一格没动：求值、失效、装配一个字节没改，这一票只是把那几格账交出来。

### 二、bench 待测项 `two_models_one_move`

`benchmarks/two_models_one_move.py`：两臂各起一台**无窗口宿主**（`--session start`，不起真窗口），同一份
两模型工程：A 臂给模型 1（身份 `#2`）上那根**没有轨**的骨写一个键，B 臂两个模型各写一个。旋钮按票面定死成
"新建一个键"：只有它会让那一份模型的采样器重绑（改已有键的值两份都不重绑，见下面的手工反证）。

每臂的读数里带：`model_usage` 的逐模型那几行与动手前的同一份、产品自己印的那一句（合计）、
`viewport_assembly` 那一格相位的 `calls` / `ms`、那条 `appearance` 自己的 `duration_ms` 与它的两个
skin 格、这一臂自己那一条 `run_script` 的 `duration_ms` 与九格相位的差、以及这一臂的前提（实例数、动了几
次、写在哪根骨、哪一帧）。窗口侧那两格相位（`viewport_beat_hand_over` / `viewport_beat_upload_and_draw`）
要真窗口才有，这一条按票面收窄成"装配那一格 + appearance 的 skin 格"。**只记不判**：没有阈值、没有两臂之比、
没有断言。

### 三、两模型拼法的共享 helper

`tests/two_model_project_support.py`：`save_one_model_project` / `two_instances_of` /
`two_instance_project` 三个函数，模型那一段的读者仍是 test_248 的 `model_segments` / `with_another_identity`
（唯一实现）。bench 用它。**没有统一到哪一步**：test_261 / test_268 / test_272 / test_280 / test_287 /
test_288 各自那一份私有实现还在（各自的 flag、profile、目标名都不同，改它们属于另一张票）；这一票只是保证
**没有长出第八份**，并把新的那一份放在一处。

### 四、296 号模块

`tests/test_296_the_two_model_bench_item.py`：判"这一条被收集到（标记与声明两半对得上、没有 declaration
问题）""两臂的读数格都在（逐模型那几行、那两句、装配相位、两个 skin 格、各自的 duration_ms、九格相位、身份
四格）""逐模型行数 = 这一臂自己报的实例数、两个合计各自 = 那几行之和"。**不判数值、不判时间**，三条反证都是
在一份好读数上动一格（删一格 / 删一行 / 把合计改大）。

## 侦察留下的两臂原文

写这张票时量到的（那时逐模型的重建那几格在无窗口那一侧还没有出口），保留作证据：

    A（这一拍只动模型 1，新建一个键）:
      edit on position 1 (identity '#2'): ok=True ... frame 5 had_key=false has_key=true changed=true
      appearance: skin_count=2 skin_count_by_model=1,1
      phase delta: evaluation_replay calls=2 ms=0.085 | viewport_assembly calls=2 ms=0.444 | state_and_log calls=19
    B（这一拍两个模型各动一次）:
      edit on position 0 (identity '#1'): ok=True ... frame 5 had_key=false has_key=true changed=true
      edit on position 1 (identity '#2'): ok=True ... frame 5 had_key=false has_key=true changed=true
      appearance: skin_count=2 skin_count_by_model=1,1
      phase delta: evaluation_replay calls=4 ms=0.144 | viewport_assembly calls=2 ms=0.126 | state_and_log calls=25

## Report

### 已落地

1. `model_usage` 这条只读算子（上面第一节）。答案原文（两模型工程，只动模型 1 那一臂；`data` 里与这一条
   有关的那两格逐字）：

       before the beat:
         model_usage_rows    = [{"index": 0, "runtime_builds": 1, "sampler_builds": 1},
                                {"index": 1, "runtime_builds": 1, "sampler_builds": 1}]
         model_usage_columns = models=2 runtime_builds=2 sampler_builds=2
                               runtime_builds_per_model=1,1 sampler_builds_per_model=1,1
       after the beat (one key on the bone without a track of model 1, identity #2):
         model_usage_rows    = [{"index": 0, "runtime_builds": 2, "sampler_builds": 1},
                                {"index": 1, "runtime_builds": 2, "sampler_builds": 2}]
         model_usage_columns = models=2 runtime_builds=4 sampler_builds=3
                               runtime_builds_per_model=2,2 sampler_builds_per_model=1,2

   同一格也从脚本面读得到：`mmdm.invoke_operator('model_usage')['data']` 交回同一份（两个面答的格相同，
   `test_125` 判这一条）。

2. 待测项 `two_models_one_move`（`benchmarks/two_models_one_move.py`）。真跑一次的那几行：

       one_model: 1 edit(s) -> model_usage=[{"index": 0, "runtime_builds": 2, "sampler_builds": 1},
                                            {"index": 1, "runtime_builds": 2, "sampler_builds": 2}]
                  columns={'models': '2', 'runtime_builds': '4', 'sampler_builds': '3',
                           'runtime_builds_per_model': '2,2', 'sampler_builds_per_model': '1,2'}
                  beat 192 ms, appearance 1 ms, viewport_assembly calls=1 ms=0.0946, skins='2'/'1,1'
       two_models: 2 edit(s) -> model_usage=[{"index": 0, "runtime_builds": 3, "sampler_builds": 2},
                                             {"index": 1, "runtime_builds": 3, "sampler_builds": 2}]
                  columns={'models': '2', 'runtime_builds': '6', 'sampler_builds': '4',
                           'runtime_builds_per_model': '3,3', 'sampler_builds_per_model': '2,2'}
                  beat 67 ms, appearance 0 ms, viewport_assembly calls=1 ms=0.0772, skins='2'/'1,1'

3. 共享 helper `tests/two_model_project_support.py`（上面第三节）。
4. 296 号模块（上面第四节）：6 条判据，三条是反证（删一格 / 删一行 / 把合计改大）。

### 手工反证（三枪，都不是判据）

枪一，把 B 臂改成 A 臂的走法（只动一份模型）：上面那两行里 `sampler_builds_per_model` 从 `2,2` 变成
`1,2` —— 逐模型计数那一格确实跟着"这一拍动了几个模型"变。

枪二，旋钮必须真的是"新建一个键"：同一份工程、同样给模型 1 写一个键（`changed=true`），只换写的骨：

    the bone that has a track (`支点`):
      rows    = [{"index": 0, "runtime_builds": 1, "sampler_builds": 1},
                 {"index": 1, "runtime_builds": 1, "sampler_builds": 1}]
      columns = models=2 runtime_builds=2 sampler_builds=2 runtime_builds_per_model=1,1 sampler_builds_per_model=1,1
    the bone that has no track (`棒`):
      rows    = [{"index": 0, "runtime_builds": 2, "sampler_builds": 1},
                 {"index": 1, "runtime_builds": 2, "sampler_builds": 2}]
      columns = models=2 runtime_builds=4 sampler_builds=3 runtime_builds_per_model=2,2 sampler_builds_per_model=1,2

  写进已有轨的那一枪里，编辑真的发生了（`had_key=false has_key=true changed=true`）而两格一个都没动 ——
  所以票面那条"今天只成立一半"就是这么成立的，而这一条待测项的旋钮只能定死成第二种。

枪三，两臂都改成"两个模型都动"：这就是 B 臂自己（`2,2`）。

### 那时候等 03/04 才能判的那一条（03 已落地，只剩 04）

`runtime_builds_per_model` 那一格今天说不了"只动了变的那一份"：枪二的两个现场里，只动一份模型时模型 0 的
运行态也涨（想要的 `2,1` 今天读成 `2,2`）。03/04 把失效逐模型化之后，同一条待测项的读数应当变成：

- A 臂：`sampler_builds_per_model=1,2`（不变）、`runtime_builds_per_model=1,2`（模型 0 那一格回到 1）；
- B 臂：`sampler_builds_per_model=2,2`、`runtime_builds_per_model=2,2`；
- 读数行的形状一格不用改，反证那一枪（改 B 臂的走法）因此从"变一格"变成"变两格"。

到那时同一张票发回收尾：把反证那一枪跑一遍、把两臂读数分开，再把这一条标 resolved。

### 03 之后的重跑（反证那一枪）

`git merge main` 之后（main 上是 `e2832981`：票 03 把"一次编辑只重建它点名的那一份"落了地，那几行逐模型
的读数也多了 `edit_version` 与 `pose_serial` 两格）。同一枚 `build/mmdm.exe`、同一份两模型工程、每臂一台新的
无窗口宿主。

两臂（这一条待测项自己跑出来的）：

    one_model: 1 edit(s) -> rows=[{"edit_version": 0, "index": 0, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1},
                                  {"edit_version": 1, "index": 1, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2}]
               columns={'models': '2', 'runtime_builds': '3', 'sampler_builds': '3',
                        'runtime_builds_per_model': '1,2', 'sampler_builds_per_model': '1,2'}
               beat 74 ms, appearance 0 ms, viewport_assembly calls=1 ms=0.1149, skins='2'/'1,1'
    two_models: 2 edit(s) -> rows=[{"edit_version": 1, "index": 0, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2},
                                   {"edit_version": 1, "index": 1, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2}]
                columns={'models': '2', 'runtime_builds': '4', 'sampler_builds': '4',
                         'runtime_builds_per_model': '2,2', 'sampler_builds_per_model': '2,2'}
                beat 67 ms, appearance 0 ms, viewport_assembly calls=1 ms=0.2663, skins='2'/'1,1'

反证那一枪（把 A 臂那一条命令**改成两个模型都动**，别的都不动，再跑一次）：

    before (both shots): rows=[{"edit_version": 0, "index": 0, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1},
                               {"edit_version": 0, "index": 1, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1}]
    A  one key on model 1 (#2) only:
       rows    = [{"edit_version": 0, "index": 0, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1},
                  {"edit_version": 1, "index": 1, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2}]
       columns = models=2 runtime_builds=3 sampler_builds=3
                 runtime_builds_per_model=1,2 sampler_builds_per_model=1,2
    A turned into B (one key on each model):
       rows    = [{"edit_version": 1, "index": 0, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2},
                  {"edit_version": 1, "index": 1, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2}]
       columns = models=2 runtime_builds=4 sampler_builds=4
                 runtime_builds_per_model=2,2 sampler_builds_per_model=2,2

逐模型那一格确实变了（`1,2` -> `2,2`，两格都变），所以这一条量到的是"这一拍动了几个模型"，不是别的。

另外两枪（证明这一条说的是**动了哪一份模型**，不是动了几次）：

    two edits, both on model 1 (#2), frames 5 and 9:
       rows    = [{"edit_version": 0, "index": 0, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1},
                  {"edit_version": 2, "index": 1, "pose_serial": 2, "runtime_builds": 2, "sampler_builds": 2}]
       columns = models=2 runtime_builds=3 sampler_builds=3
                 runtime_builds_per_model=1,2 sampler_builds_per_model=1,2
    nobody edits anything:
       rows    = [{"edit_version": 0, "index": 0, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1},
                  {"edit_version": 0, "index": 1, "pose_serial": 1, "runtime_builds": 1, "sampler_builds": 1}]
       columns = models=2 runtime_builds=2 sampler_builds=2
                 runtime_builds_per_model=1,1 sampler_builds_per_model=1,1

两次编辑落在同一份模型上，重建与绑定那两格仍是 `1,2`（只有 `edit_version` 从 1 涨到 2）；谁都不动时两格都不涨。

现在这两臂读数分得开 / 分不开的格，照实写：

- 分开了：`runtime_builds_per_model`（`1,2` 对 `2,2`）、`sampler_builds_per_model`（`1,2` 对 `2,2`）、
  逐行的 `edit_version`（`0/1` 对 `1/1`）、逐行的 `pose_serial`（`1/2` 对 `2/2`）；
- 还没分开：`assembly.skin_count_by_model`（两臂都是 `1,1`）与装配那一格相位（两臂都是 `calls=1`）——
  **`skins` 那一格要等票 04 落地才会分开**（装配今天仍只有整批一个姿态身份，谁动都得把两份各蒙一次）。

这一趟重跑的验收（都跑在 `e2832981` + 本票这一笔之上，exe-sha256=5233fd90a2f13961b7b08ecb19d0f6d7ce2766639613d7ca8df4316422ce6f61）：

- `mise run bench --list`：`[ITEM] two_models_one_move (two_models_one_move) ... declared at two_models_one_move:308`，
  14 条待测项，无 declaration 问题；
- `python benchmarks/run_bench.py --mmdm build/mmdm.exe --_item two_models_one_move:two_models_one_move`：交回
  上面那两行；
- `mise run test --tier fast -j 5`：cases=2274 passed=2274 failed=0 errored=0 skipped=0 unknown=0 => green
  （build/test-results/20261029T192715Z-fast-j5.txt，@b72482ed dirty=no）。

### 改判据的清单与理由

- `tests/test_123_session_state_shape.{cpp,py}` 与 `tests/instrument_self_report.py`：各多一个时机名字
  `WhenModelUsageIsNamed`（一张形状表各自管自己那一面）。这三处是**闭集**，新读数带新时机就必须登记，
  否则它们把合法的产品面判红；它们判的仍是"器械自报的形状与产品的形状一致"，没有放宽。
- 没有别的既有判据被改：`test_125`（读数各自拥有自己那一族格）、`test_145`（一行一个实现）、
  `test_272` / `test_287` / `test_288` 都仍按原来的格子判，全绿。`test_125` 那两条红是真契约
  （自造答案键不算读数；累计的蒙皮格不能进这条读数），按它改形状，不是为了让红变绿。

### 验收读数（这一趟真跑的）

- `mise run build` -> `[OK] build/mmdm.exe`（exe-sha256=b007f611d1f1d8664164beb0d5cc535e19c26d2d93ce6f22775ba1a98d4b2e18，
  三趟读数都是这一枚）。
- `mise run test --tier fast -j 5` -> cases=2186 passed=2186 failed=0 errored=0 skipped=0 unknown=0 => green
  （build/test-results/20261029T160256Z-fast-j5.txt，@ec6bbab0 dirty=no）。
- `mise run test --tier self-test -j 5` -> cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
  （build/test-results/20261029T161517Z-self-test-j5.txt，@22d9e9ea dirty=no）。它先红过一条：
  `test_71_comments_carry_no_ticket_or_doc_pointer` 判 `tests/two_model_project_support.py` 的抬头写了
  `.scratch` 那条路径 —— 两个新模块的抬头因此不再写路径，只写"哪一张票"，红转绿是那两行文字的改动。
- `mise run bench --list` -> `[ITEM] two_models_one_move (two_models_one_move) ... declared at two_models_one_move:308`，
  14 条待测项，无 declaration 问题。
- `python benchmarks/run_bench.py --mmdm build/mmdm.exe --_item two_models_one_move:two_models_one_move` -> 一条
  `[BENCH-ITEM]` 读数。最后一趟的转录：

      the two-model project this item's arms open: ...two-instances.project.json
        (2 instance(s) of one asset, identities ['#1', '#2'])
      one_model:  1 edit(s) -> model_usage=[{"index": 0, "runtime_builds": 2, "sampler_builds": 1},
                                            {"index": 1, "runtime_builds": 2, "sampler_builds": 2}]
                  columns={'models': '2', 'runtime_builds': '4', 'sampler_builds': '3',
                           'runtime_builds_per_model': '2,2', 'sampler_builds_per_model': '1,2'}
                  beat 97 ms, appearance 0 ms, viewport_assembly calls=1 ms=0.1628, skins='2'/'1,1'
      two_models: 2 edit(s) -> model_usage=[{"index": 0, "runtime_builds": 3, "sampler_builds": 2},
                                            {"index": 1, "runtime_builds": 3, "sampler_builds": 2}]
                  columns={'models': '2', 'runtime_builds': '6', 'sampler_builds': '4',
                           'runtime_builds_per_model': '3,3', 'sampler_builds_per_model': '2,2'}
                  beat 85 ms, appearance 1 ms, viewport_assembly calls=1 ms=0.3008, skins='2'/'1,1'

- 分支 `pi-02-two-model-bench`；提交 `ec6bbab0`（读数 + 待测项 + helper + 296）与 `22d9e9ea`（两个新模块的抬头
  不再写路径），本节的提交是第三个。

### 判不了什么

- 不判绝对性能：这一条没有一个阈值、没有一个两臂之比、没有断言；它永远不会红。
- 不判真窗口那两格相位（`viewport_beat_hand_over` / `viewport_beat_upload_and_draw`）：那要一台真窗口，
  这一条按票面收窄成"装配那一格 + appearance 的 skin 格"。
- 不判超过两个模型的规模；不判这条读数与机器状态之间的因果关系（前提在 bench 文件头里）。
- 不判"一臂只动一份模型时另一份的运行态真的没重建"：那正是等 03/04 的那一格（见上一节）。
- 不判装配侧：`skin_count_by_model` 两臂同数，因为今天装配只有整批一个姿态身份。
- `docs/` 下没有一份 `--api-json` 的**已提交**副本可重钉：`docs/PYTHON-API.md` 是打包那一趟渲染进暂存
  目录的产物（`tools/api_doc.py` 的 `API_DOC_PATH`），散文源 `tools/api_doc_prose.md` 按形状规矩一个算子名
  都不写（名字由出口注入）。所以这一票在文档那一侧没有字节要改；跟着跑的是判"文档 == `--api-json`"那一族
  （`test_84*` / `test_108` / `test_128` / `test_182`），它们全绿。
- 自检档没有跑（这一票动的是仓库里非产品那一半：benchmarks/ 与 tests/ 的机器面）。快档覆盖了产品面与上述
  三张形状表；要收尾时按 test-running.md 再加一次 `mise run test --tier self-test`。
