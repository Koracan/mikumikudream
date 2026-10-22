# 09: bench 记一条"一拍占用"

**What to build:** 一条 bench 待测项：在真窗口上把一拍各相位的毫秒数与上传账那几个数一起记下来，只记不判，对照"一拍 ≤ 25 ms"这个目标；前提（二进制身份、CPU、电源、机器醒着、这一跑自己的标定）进读数头。

**为什么它是真事：** 没有这一条，"25 ms 到了没有"在这批里没有答案；而按纪律墙钟不进 test，所以它只能住在 bench 里。

**Blocked by:** 02（要上传账的格）、08（要新相位名）

**Status:** resolved

- [x] 一条待测项，跑在真窗口上，交回一拍各相位的毫秒数与上传账那几个数。
- [x] 只记不判：不设门槛、不与存盘基线比。
- [x] 前提逐格进读数头；缺一格就拒绝开始（不进读数、不写结果文件）。
- [x] 不挂进任何测试档；结果落在 bench 的结果目录。
- [x] 声明齐两半（标记与声明一一对上），否则收集阶段就红。

## Report

分支 `feat/09-bench-occupancy-recovery`，一个提交。

### 建了什么

- `benchmarks/one_beat_occupancy.py`（新）：那一条待测项。声明照抄 `tests/` 那边同族的形状：模块末尾一句 `# BENCH-ITEM: one_beat_occupancy -- ...` 与 `BENCH_ITEMS = (bench_item("one_beat_occupancy", "为什么它是一条读数", "逐字命令行", one_beat_occupancy),)`，第 4 个位置参数是**函数对象**（改名会当场炸，不是字符串名册）。
- 读数两处来，**两台真窗口，同一份二进制**：
  - 相位账走**控制端口**（`op=phases`）：装载夹具、切到实时预览之后读一次相位账，等产品自报的拍数走过 30 拍再读一次，两次之差按**名字**减 ⇒ 每一相自己那一拍花了多少毫秒（`phase.<name>.ms` = 这一段的总毫秒，`phase.<name>.calls` = 这一段跑了几次，`phase.<name>.ms_per_beat` = 一次多少毫秒）。`duration_ms` = 那四格（世界推进 / 装配 / 交接 / 上传+画）每拍毫秒之和。**等的是产品自报的拍数，不是钟**：这一族不取钟、不 sleep、不设时长上界。
  - 上传账走**窗口算子那一条路**（`upload_ledger` 那一格）：产品只在这条路上答它（那条路要一台真窗口：没有 RHI 就没有上传，上传账必然是空的），所以这一条待测项起第二台真窗口，跑 `open-model` / `open-motion` / `frame:5` / `ledger` 那串 op，把账那句话里它自己报的几格原样交回：`created_vertex_buffers` / `created_index_buffers` / `created_material_buffers` / `created_world_line_buffers` / `uploaded_vertex_bytes` / `uploaded_index_bytes` / `skipped` / `skin_count`，连同这一批的身份（`this batch identity=`）。
  - 夹具、窗口二进制、账那句话怎么读、蒙皮次数那一格：**都复用既有那几份**（`tests/test_59_window_wiring.py` 的夹具与那条窗口算子的路、`tests/test_13_gui_shell.py` 的 `gui_environment`、`tests/test_92_control_port.py` 的 `Port`、`tests/test_62_viewport_timeline_binding.py` 的 `ledger_cells_of`、`tests/test_178_the_camera_move_does_not_skin.py` 的 `skin_count_of`）。没有另写一份"窗口在哪"或"夹具在哪"。
- 预览那一格：会话状态里的 `preview` 读出来记下来（读数里的 `upload_ledger.preview` 与身份那一格），这一读数取在**实时预览**（那常驻的一拍）上；会话不在实时预览时这一条直接不交读数（判的是这一读数自己的前提，不是产品的快慢）。
- **只记不判看得见在哪**（`benchmarks/one_beat_occupancy.py`）：文件里**没有门槛常量**，也**没有与存盘基线的比较** —— 那一拍的目标（≤ 25 ms）只写在声明的**理由**那一格（它进结果文件的 `[ITEM]` 行与机读孪生），读的人自己拿 `duration_ms` 去比。代码里那几处 `if` 判的都是这一读数自己的前提（窗口开了没有端口 / 会话装上没有 / 预览是不是实时 / 相位账有没有那一格 / 账那句话有没有那几格），没有一处判产品的快慢。

### 判据

新模块 `tests/test_179_the_one_beat_occupancy_bench_item.py`（自检档那条线：它判的是仓库里非产品的那一半 —— bench 的登记表与它的 runner，加上测试机器自己的档位名单）。四条，各带一条会失败的路径：

1. **声明齐两半 + 收集阶段是绿的**：`registry.collected_items` 收得到这一条、理由与逐字命令行都在、标记点着同一个名字。反证：把声明里的名字改掉（两半漂开）或者把标记那一行删掉 ⇒ 收集阶段红并点名。
2. **这一条不进任何一档**：快档表、全量档表、自检档表、窗口冷启预算表、打包档表都不点它的名；测试机器自己的扫描（`module_names`）也收不到它（它的模块住在 `benchmarks/`，不在 `tests/` 里）。反证：把它的名字写进档位表 ⇒ 红并点名是哪一本表。
3. **机器前提是硬的**：缺一格前提，runner **拒绝开始**（退出码 10、不写结果文件、点名缺的是哪一格、什么都不量）。正控跑的是**真的这一棵树**（`--mmdm` 指一个不在盘上的文件）。反证：把那棵假树上的 runner 的拒绝分支拆掉 ⇒ 同一条命令就量起来了、还写了结果文件 ⇒ 红。
4. **结果落在 bench 的结果目录**：一次 bench 跑在人读那一份与机读那一份都落在 `build/bench-results/`。正控跑的是那棵假树上的真 runner（默认目录）。反证：把默认目录改到别处 ⇒ 红并点名那个目录。

`tests/run_all_collect.py` 动了**一行**：自检档表里登记这一条模块（档位名单是**双向**判的 —— 带标记而不在表里的模块会红，所以新加一条自检档模块就得登记它）。这是这份票面清单之外的一个文件，理由在此。

自检档里那条"判据不取时间"（`tests/test_140_the_criteria_take_no_time.py`）把这一条新模块**当场叫住**了：它给子进程的一个 `timeout=` 传了时长（那条规则：时长不许交给任何超时参数）。改的是**这一票的代码**（那个超时去掉，兜底是 runner 自己的停滞检测），不是那条判据 —— 判据是对的，代码改对了它就绿：

```
[FAIL] test_140_the_criteria_take_no_time.TheCriteriaHalfTest.test_the_criteria_half_of_this_tree_takes_no_time: [TIMEOUT] tests/test_179_the_one_beat_occupancy_bench_item.py:205: hands a duration to timeout=
```

去掉那一个超时之后重跑：`Ran 16 tests in 15.946s / OK`（读数文件见下面验收那一节）。

### 反证：红 → 修好 → 转绿

**一，声明的两半**（把 `benchmarks/one_beat_occupancy.py` 头上那一句标记删掉 —— 故意拆掉一半）：

```
FAIL: test_the_collection_is_green_and_both_halves_name_the_item
AssertionError: Lists differ: ['one_beat_occupancy: its source declares [121 chars]ok)'] != []
First extra element 0:
'one_beat_occupancy: its source declares BENCH_ITEMS but it carries no BENCH-ITEM: marker, so nothing would ever ask it (the marker is what tells the runner to look)'
FAIL: test_a_declaration_without_its_marker_is_red_and_names_the_module
AssertionError: [] is not true : the item no longer carries the marker where this criterion looks
FAIL: test_a_missing_premise_refuses_the_run_before_any_item_starts
AssertionError: Lists differ: ['the run exited 13, expected the premise [635 chars])
'] != []
Ran 9 tests in 8.898s
FAILED (failures=3)
```

（第三条红是连带的：登记坏了 ⇒ 收集阶段先红，runner 退出 13，根本走不到前提那一步 —— 这正是"声明坏了整个 bench 停摆"的形状。）

修好（把标记那一行放回去），再跑：

```
Ran 9 tests in 10.193s
OK
```

**二，档位**（把 `one_beat_occupancy` 写进自检档表 —— 故意让一档收它）：

```
FAIL: test_no_test_tier_names_this_bench_item
AssertionError: Lists differ: ['the self-test tier table names one_beat_[73 chars] it'] != []
'the self-test tier table names one_beat_occupancy: a bench item is not a test module, so no test tier may collect it'
Ran 9 tests in 10.182s
FAILED (failures=1)
```

修好（把那一条从档位表里拿掉），再跑：

```
Ran 9 tests in 10.309s
OK
```

**三与四**（那两条的反证走的是**假树上的真 runner**：把 runner 的拒绝分支 / 默认结果目录改坏，副本上改，真树没动）：

```
[T179] counter-proof arm: red as it must be -- the run exited 0, expected the premise one (10): a run whose machine premise is missing has to refuse to start instead of measuring
the refusal does not name the premise that cannot be measured: ...
the refusal does not say that it left no reading behind: ...
the refused run wrote result files anyway: ['20261021T213420Z-bench.jsonl', '20261021T213420Z-bench.txt']
the refused run started measuring anyway: ...
[T179] counter-proof arm: red as it must be -- a bench run left 0 file(s) in build\bench-results, expected 2 (the text one and its machine readable twin): []
```

修好（真树上的 runner 一行没动），再跑：

```
Ran 9 tests in 10.193s
OK
```

### 验收

- `mise run build` → OK。
- `mise run test -j 3 --pattern "test_179_*|test_run_all_tiers.py|test_run_all_bench_machine_face.py|test_scratch_files_have_one_root.py"` → 73 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T213717Z-pattern-j3.txt`（那一档里含档位名单的双向对账与 bench 机器自己那一族）。
- `mise run test -j 3`（快档）→ 3133 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T214512Z-fast-j3.txt`（这一条待测项在自检档，不在快档里；快档那一跑是绿的）。
- `mise run test -j 3 --tier self-test`（这一条模块所在的那一档）→ 451 cases 全绿；读数文件 `build/test-results/20261021T220040Z-self-test-j3.txt`。
- **bench 只跑了自己那一条**（隔离）：`python benchmarks/run_bench.py --_item one_beat_occupancy:one_beat_occupancy`。整趟 bench 没有跑 —— bench 要一台安静的机器，时间由人挑。跑这一条的时候机器上只有它自己那两台窗口（快档刚跑完，没有别的跑档在飞）：

```
[BENCH] phase real_time_world_advance      calls=30   ms=1.7629 ms_per_beat=0.058763
[BENCH] phase viewport_assembly            calls=30   ms=2.0162 ms_per_beat=0.067207
[BENCH] phase viewport_beat_hand_over      calls=30   ms=0.8405 ms_per_beat=0.028017
[BENCH] phase viewport_beat_upload_and_draw calls=30   ms=7.0875 ms_per_beat=0.23625
[BENCH] one beat of the resident clock cost 0.390237 ms over 30 beat(s) (the real_time_world_advance, viewport_assembly, viewport_beat_hand_over, viewport_beat_upload_and_draw cells)
[BENCH] the upload ledger says: upload ledger (Viewport::uploads(), platform=windows): really uploaded 4 times; ... skin_count=1 ...; this batch identity=frame:5/start:0/preview:current-state/sequence:4/edit:1/instances:1/vertices:24/indices:72 created_vertex_buffers=0 created_index_buffers=0 created_material_buffers=0 created_world_line_buffers=0 uploaded_vertex_bytes=768 uploaded_index_bytes=0 skipped=instance 0: the vertex buffer was reused (the capacity did not change), the whole stream was still uploaded; ...
```

  这一读数是**记**，不是判：夹具是仓里那对单关节摆（4 根骨），所以 0.39 ms 那一拍不是重资产的数；重资产那一拍是多少，要人拿同一件资产在安静的机器上再跑一趟。目标（≤ 25 ms）没有进代码，只在声明的理由里。
- 没有取钟、没有 sleep、没有时长上界：这一族等的是产品自报的拍数（拍数够了就走），毫秒只进读数不进断言。

### 给收尾的话

- 这一条待测项在 bench 的登记表里（`benchmarks/one_beat_occupancy.py`，名字 `one_beat_occupancy`），整趟 bench 会把它连同其余那几条一起跑；它的读数落在 `build/bench-results/`（人读一份 + 机读一份）。
- **它起两台真窗口**：相位账来自控制端口那台，上传账来自窗口算子那一条路那台（产品只在那条路上答上传账）。两份读数都写明了自己来自哪一台（`phases.source` / `upload_ledger.source` 在读数里）。
- 前提那一族是 bench 机器自己的：`benchmarks/premises.py` 一次收齐（平台、CPU 型号/核数/频率、电源策略、机器醒着、这一跑自己的标定、命令行那一份与窗口那一份二进制各自的 sha256），缺一格 runner 拒绝开始（退出码 10，不写结果文件）。这一条待测项**没有另收一遍**前提。
- 协议号没有动（控制端口这一批交付后是 `mmdm.control/7`），对外 Python API 的 schema 也没动。
