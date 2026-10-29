# 11: 逐模型并行 FK 与蒙皮

**What to build:** 每个模型的 FK 与蒙皮并行，物理步进仍串行。几条由原型逼出来的形状：

- 工人常驻，不每帧建线程。每帧建线程在负载窗口里实测能吃掉全部收益（同一基准从 0.35 ms/帧升到 21.1 ms/帧，那一挡当场慢 7.5 倍）。
- 每帧的 fan-out 合成一轮。物理写回那半与蒙皮那半在求值里是分开的入口，各唤醒一轮就是两次白花。
- 警告按模型下标缓冲、各按自己的顺序去重，再按下标合并；合并时仍按 code 去重，下标小的先赢。
- 默认仍是串行，开关不给时逐位结果与今天一字不差。

**参考实现:** 分支 `proto-j2`（`829503ad`）里有一份真跑过的原型：三挡线程、按模型下标合并警告的写法、四条臂交替计时的探针都在里面。它是参考，不是依赖——`.dsh` 下的工作树会被清掉，分支本身留在 git 里。

**Blocked by:** 01

**Status:** resolved

- [x] 两模型、三十帧：并行臂与串行臂的骨世界矩阵、蒙皮后的位置与法线逐字节相同；警告序列逐字相同
- [x] 两个模型发出同一个 code 时，只有下标小的那条留下（去重顺序的判据）
- [x] 反证：把并行臂的结果挪一帧，逐位判据立刻红，并点名第一处差异在哪根骨的哪个分量
- [x] 线程常驻：跑一次高负载窗口对照，并行臂的每帧开销不出现"每帧建线程"那种量级的塌陷
- [x] 每帧只唤醒一轮：物理写回那半与蒙皮那半不再各自 fan-out
- [x] 两模型、三种顶点规模下逐位一致（小、中、大各一组）
- [x] 不给开关时走串行，原来那八条判据仍全绿
- [x] 两模型 bench 里 FK 与蒙皮的墙钟接近单模型（只记不判，落在两臂）

## 判不了什么

不判物理步进的并行；不判模型数超过核数时的收益；不判墙钟的绝对值（本机是混合架构，不绑核时比值会散）；不判 GUI 那条路径。

## Report

### 一、做了什么（逐条对验收点）

1. **常驻工人池**。新文件 `src/eval/model_workers.{h,cpp}`：线程在池子构造时起来、在求值器离世时 join，每轮只把
   `job(模型下标)` 交给它们；调用线程也干活，于是"一个模型"的场景不付交接。档位只有一个入口
   `$MMDM_MODEL_THREADS=<n>`：不给、空、`off`、`0`、`1` 都是"调用线程一个人"（一个线程都不起，默认一个
   字节也不变）；`n` 是"这一份求值器的逐模型活最多跑在几条线程上（调用线程算一条）"，上限 32，读不懂的数字退回 1。
2. **逐模型 FK**。`evaluate` 的 FK 那一半（采样这一帧 + 姿态 + 收写回前那一份）一份模型一个 job，合成一轮。
3. **物理步进仍在中间串行**。`begin_frame/substep×N/end_frame` 一字未动，夹在 FK 那一轮与写回那一轮之间。
4. **写回那半与蒙皮那半合成一轮**。新入口 `evaluate(scene, frame, SkinTheModels, 模型号)`：同一个 job 里做
   "物理写回 → 过一遍物理之后的骨 → 收这一份的姿态 → 蒙皮"。原来分开的入口（先 `evaluate` 再逐实例
   `skin(m)`）在三条产品路上换成它：`dump_bones --vertices`、`export_abc`、`eval_probe` 的 dump 那一支
   （没要蒙皮的那一趟不多花一轮）。
5. **警告按模型下标缓冲**。`Runtime` 有自己的警告缓冲（自己按 code 去重、按它说的次序）；求值器在每一轮之后
   按下标合并：按 code 去重、下标小的先赢。第一层（每个模型的缓冲）与第二层（合并）是同一句规则；会话那第三层
   （`TimelineSession::note_warning` 的 `warned_`）本来就是同一句"一个 code 只留第一条"，这一票没有动它。
6. **读数**：求值器自报 `model_threads()` / `resident_model_threads()` / `model_thread_starts()` /
   `model_rounds()` / `model_jobs()`。器械 `build/model_arms_test.exe`（源 `tests/test_311_the_model_arms_hand_over_the_same_bytes.cpp`，
   目标在 `src/session/CMakeLists.txt`）把它们、把逐模型的 `skins` / `pose_serial` / `runtime_builds`、把警告
   序列、把这一趟交出去的字节一起交出来（`ARM` / `SHAPE` / `WARN` / `BYTES` 机读行 + `<臂>.bones.bin` /
   `<臂>.skinned.bin`）。
7. **四条反证臂**（各一处读环境变量，默认全关，每条自己 `add_warning` 一行说这是注入）：
   - `$MMDM_MODEL_THREADS_SHIFT=1`：worker 那一支采样的帧比这一拍早一帧（"把并行臂的结果挪一帧"）；
   - `$MMDM_MODEL_THREADS_WARNINGS_BY_FINISH=1`：两条模型的警告按"谁先跑完"合并；
   - `$MMDM_MODEL_THREADS_SKIN_ROUND=1`：蒙皮自己单独一轮（这一票拿掉的形状）；
   - `$MMDM_MODEL_THREADS_SPAWN_PER_ROUND=1`：每一轮新建线程（"每帧建线程"那一挡）。

验收点逐条：

- 两模型、三十帧：骨世界矩阵与蒙皮后的位置与法线**逐字节相同**，警告序列**逐字相同** —— `test_311` 第一、二条与
  `test_312` 第一条；三种顶点规模各一组（第三节）。
- 两个模型发出同一个 code 时只有下标小的那条留下 —— `test_312` 第二条，反证第三条。
- 反证"把并行臂的结果挪一帧" —— `test_311` 第三条，红里点名第 1 帧、第 0 份模型、第 1 根骨 `左腕`、分量 m[3]
  （第四节原文）。
- 线程常驻 —— 同一次跑里 `starts=3` 对 `rounds=61`；反证那一挡是 `starts=183 over 61 round(s)`；高负载窗口那一次
  对照的原始读数在第五节。
- 每帧只唤醒一轮 —— 要蒙皮那一趟与不要蒙皮那一趟的轮次相同（61 / 61）；注入"蒙皮单独一轮"之后是 91
  （`test_313` 第一、六条）。
- 两模型、三种顶点规模下逐位一致 —— `test_311` 第一条（4 / 256 / 16384 个顶点）。
- 不给开关时走串行，原来那八条判据仍全绿 —— 第八节整档快档的读数（默认串行，`dirty=no`）。
- 两模型 bench 里 FK 与蒙皮的墙钟接近单模型（只记不判）—— 两臂各多记一组 `single_model.*`（第六节），没有新增
  阈值，也没有新判据。

### 二、两条臂的读数（两模型、三十帧，小规模）

```
[T311] small: threads 1 -> 4, resident 0 -> 3, starts 0 -> 3, rounds 61, jobs 122, skins 30,30
[T311] small (4 vertices per model, 30 frames): bone matrix bytes 11520 / 11520, skinned bytes 5760 / 5760,
              rounds 61 / 61, skins 30,30 / 30,30
[T312] A: serial 2 line(s) ['eval.physics_not_advanced', 'eval.append_external_parent_skipped'],
             parallel 2 line(s) ['eval.physics_not_advanced', 'eval.append_external_parent_skipped']
```

（`rounds=61` = 每帧两轮 × 30 帧 + 建槽那一轮；`jobs=122` = 每轮一份模型一个 job。两条臂只差 `threads` /
`resident` / `starts` 三格，而 `rounds`、`jobs`、`skins`、`pose_serials` 一字不差 —— 换线程数不换这一拍干的活。）

### 三、三种顶点规模的逐位结果

```
[T311] small  (4     vertices per model): bone matrix bytes 11520 / 11520, skinned bytes    5760 /    5760
[T311] medium (256   vertices per model): bone matrix bytes 11520 / 11520, skinned bytes  368640 /  368640
[T311] large  (16384 vertices per model): bone matrix bytes 11520 / 11520, skinned bytes 23592960 / 23592960
```

三种规模都逐字节相同（`first_difference` 返回 None）：骨矩阵那一半与顶点规模无关（两份模型各三根骨 × 三十帧），
蒙皮那一半按顶点数长。

### 四、反证原始红

把并行臂的结果挪一帧（`$MMDM_MODEL_THREADS_SHIFT=1`，只在多线程那一支上生效）：

```
[T311] the counter-proof (one frame behind): frame 1, model 0, bone #1 ('左腕'), component m[3]:
       2.0689830780029297 vs 2.0
```

判词那半句：第一处差异落在**第 1 帧、第 0 份模型、第 1 根骨（`左腕`，名字来自产品自己对那份 .pmx 的 `inspect`）、
分量 m[3]（平移 x）**。同一跑里不注入的两条臂逐位相同（正控）。

改答案里的值（并行臂那一份字节里模型 0 第 1 根骨的 m[3] 挪半格）：

```
[T311] the doctored reading: frame 0, model 0, bone #1 ('左腕'), component m[3]: 2.0 vs 2.5
```

警告的合并顺序（`$MMDM_MODEL_THREADS_WARNINGS_BY_FINISH=1`）：

```
[T312] B: the shared code 'eval.append_external_parent_skipped', the two bones '頭' / '首',
             the surviving line about model 0: [('eval.append_external_parent_skipped', "bone '頭' appends an
             external parent (the PMX external-parent field); ...")]
[T312] C: injected [('eval.append_external_parent_skipped', "bone '首' appends an external parent ...")]
             -> the injected run: the warnings carry 0 line(s) about model 0's own bone '頭', expected exactly one
```

（两份模型的样机各把 `external_parent` 挂在一根不同的骨上：模型 0 是 `頭`、模型 1 是 `首`。默认那一跑留下的是
模型 0 那条；注入"按跑完的顺序"之后留下的是模型 1 那条 —— "同一个 code 只剩一条"不变，变的是谁赢。）

每轮建线程（`$MMDM_MODEL_THREADS_SPAWN_PER_ROUND=1`）：

```
[T313] D: a thread per round -> starts 183 over 61 round(s), resident 0; the same bytes as the resident pool
         the red: "the spawned-rounds run: the pool started 183 thread(s) in all and keeps 3 of its own:
         a pool that starts a thread per round says so here"
```

蒙皮自己单独一轮（`$MMDM_MODEL_THREADS_SKIN_ROUND=1`）：

```
[T313] E: the injected run: asking for the skin moved the per-model rounds from 61 to 91: the skin pass is woken
         in a round of its own instead of sharing the round of the trip after the physics write-back
```

### 五、高负载窗口那一次对照（一条读数，不是判据）

前提：本票那一枚 `build/mmdm.exe`，本机 Intel Core Ultra 5 225H（14 个逻辑核、混合架构、没有绑核），两模型、
每份 16384 个顶点、60 帧；`--time` 报的是 `evaluate()` 自己那一格的每帧微秒（不含写盘）。负载窗口 = 另起 12 个
python 忙循环（90 秒）之后再跑。每挡跑三到五趟，取"每趟中位数的中位数"：

```
空载  一模型 / 串行            每帧中位数  368 us   (每趟 [960(首跑), 384, 366, 364, 368])
空载  两模型 / 串行                       719 us   ([721, 719, 720, 717, 719])
空载  两模型 / 常驻池 4 线程             1174 us   ([1174, 1173, 1159, 1259, 1227])
空载  两模型 / 每轮建线程 4 线程         1602 us   ([1841, 1085, 1528, 1602, 1637])

负载  两模型 / 串行                       721 us   (60 帧合计 45.2 ms)
负载  两模型 / 常驻池 4 线程             1109 us   (60 帧合计 68.2 ms)
负载  两模型 / 每轮建线程 4 线程         1536 us   (60 帧合计 99.4 ms)
负载  一模型 / 串行                       367 us
负载  一模型 / 常驻池 4 线程              367 us   (一个 job 跑在调用线程上，池子不插手)

只跑交接（两模型、--no-skin、16384 顶点）：串行 14 us/帧，常驻池 76 us/帧 —— 一轮交接约 31 us。
```

读到的两件事：一、"每帧建线程"那一挡在本机上比常驻池慢 1.4 倍（负载窗口 1536 对 1109），**不是**原型那 7.5 倍的
量级 —— 票面要的是"没有那种量级的塌陷"，原始读数就是这个；二、在本机这个规模上常驻池**没有**比串行快
（空载 1174 对 719，负载 1109 对 721），原型那句"两个模型 ≈ 一个模型"在这一台混合架构机器上量不出来 ——
两个线程里的活会落到不同的核上（本机有 P/E/LP-E 三种核），不绑核时比值就散。这一条只是读数：不进测试、没有阈值。

### 六、bench 那一半（只记不判）

`benchmarks/two_models_one_move.py` 的两臂各多记一组：同一台宿主换开那份**一模型**工程，把同一条拍的第一次
编辑再走一遍（`single_model.beat_duration_ms` / `single_model.assembly_duration_ms` / `single_model.assembly.skin_count`
/ `single_model.assembly.skin_count_by_model` / 装配那一格相位）。这一趟的原文：

```
[BENCH] one_model:  one model, the same beat: beat  72 ms, appearance 1 ms; two models: beat  84 ms
[BENCH] two_models: one model, the same beat: beat  53 ms, appearance 0 ms; two models: beat  65 ms
```

`python benchmarks/run_bench.py --mmdm build/mmdm.exe --_item two_models_one_move:two_models_one_move` 跑通，
`tests/test_296`（这一条待测项的判据）仍绿。没有新阈值、没有新判据。

### 七、改形的既有判据（清单与理由）

- **一条也没有改形**。唯一被改的既有文件是 `tests/test_85_link_determinism_flag.py` 的 `EXTRA_LINKED_EXES`：新器械
  `model_arms_test.exe` 不进包，而那条判据要求每条链接边都在清单上并说清为什么 —— 加一行是那条判据本来的形状。
- 撞到的邻居一字未改仍绿：`test_265*`（一拍的自报计数）、`test_266*`（计数取代秒表）、`test_297`（帧缓存逐位）、
  `test_299` / `test_300`（骨矩阵流与两臂像素）。
- 整档快档里 `test_294` 的 "the resize rebuilds the target and the pipelines" 在 `-j 6` 下红过一次
  （`the pipelines cell reads 1, expected 2`）：它读的是离屏设备/目标/管线，本票一处没碰那条路；同一棵树上
  单独跑一趟（`test_294*` 与邻居一起 240 条）全绿，票 10 的记录里同一条也在整档里红过一次、单独跑绿。

### 八、跑过的

- `mise run build` → `[OK] build/mmdm.exe`。
- `mise run test --tier fast --pattern 'test_311*|test_312*|test_313*' --no-build -j 3` → 13/13 绿。
- `mise run test --tier fast --pattern 'test_296*|test_311*|test_312*|test_313*' --no-build -j 3` → 19/19 绿。
- `mise run test --tier fast --pattern 'test_311*|test_312*|test_313*|test_265*|test_266*|test_297*|test_299*|test_300*|test_04_eval*|test_05_eval*|test_07*|test_14*|test_164*|test_176*|test_177*|test_178*|test_287*|test_294*' --no-build -j 6`
  → 240/240 绿。
- 整档快档（默认串行，`mise run test --tier fast -j 6`，提交之后的那一棵树）：
  `cases=2305 passed=2305 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261029T214015Z-fast-j6.txt`，`dirty=no`，分支 `pi-11-parallel-per-model` @ `5a843b86`，
  exe-sha256=`e9528dfbc4ded6f9cd44610a4eccf10709fa496c769e98b97ee50acb7e49228c`，elapsed=436.8s）。
- 没有跑全量档，也没有跑自检档：这一票没有动 `tests/` 的机器面（没有新 NamedReading、没有新时机名字、没有新窗口），
  新器械只在快档里被两个模块起。

### 九、判不了什么

- 不判物理步进的并行：它按票面仍是串行的（`begin_frame/substep/end_frame` 夹在两轮之间），这一票一个字节没动它，
  也没有读数能说"它没有并行"。
- 不判模型数超过核数时的收益：`n` 之外的模型数只是排在同一个原子下标上，本票没有量它。
- 不判墙钟的绝对值，也不判两条臂谁快：本机是混合架构、不绑核，第五节就是它散成的样子。要判"快"，得先绑核并把
  基线钉在机器状态上，那不在这一票里。
- 不判 GUI 那条路径：票 10 之后会话的视口装配不蒙皮（蒙皮在渲染器里各做各的），所以"窗口那一拍的蒙皮也走一轮"
  今天没有现场；本票的合成入口只被三条控制台产品路用到。`TimelineSession::skin_for_render` 仍是逐实例的一轮
  （今天没有调用者），这一票没有改它。
- 不判会话那第三层去重（`TimelineSession::note_warning`）与这里合并的先后：它读会话自己的日志与 `warn_codes`
  （**按 code 排序**），不是求值器这一串；两处规则是同一句（一个 code 只留第一条），但顺序不是同一个现场。
- 不判"并行臂在真资产（两万五千个顶点、206 根骨）上更快"：第五节量的是自造的 16384 / 32768 顶点样机，真资产的
  读数只有 bench 在记。

### 十、这一票改的文件

- 产品：`src/eval/model_workers.h`、`src/eval/model_workers.cpp`、`src/eval/skeleton_evaluator.h`、
  `src/eval/skeleton_evaluator.cpp`（1065 行，新逻辑落在新文件）、`src/eval/dump_bones_operator.cpp`、
  `src/eval/eval_probe_operator.cpp`、`src/export/export_abc_operator.cpp`。
- 器械与判据：`tests/test_311_the_model_arms_hand_over_the_same_bytes.cpp`（器械）、
  `src/session/CMakeLists.txt`（器械目标一行）、`tests/test_311_the_parallel_arms_hand_over_the_same_bytes.py`、
  `tests/test_312_the_warnings_keep_one_order.py`、`tests/test_313_one_round_per_beat.py`、
  `tests/test_85_link_determinism_flag.py`（例外清单一行）。
- 读数：`benchmarks/two_models_one_move.py`（两臂各多一组 `single_model.*`）。
- 提交：`e6bc5195`（产品）、`5a843b86`（器械、判据与 bench）、本文件那一笔在分支顶端。

