# 05: 段比与量级一致搬进 bench

**What to build:** `test_107` 的段比（首次访问 vs 第二次访问）与 `test_102` 的量级一致（命令耗时与七相之和同量级）搬进 bench 成为待测项；它们**调用计数**那一半（"没点名就不重放"那些）留在 `test`。

**Blocked by:** 01

**Status:** done（2026-10-11，分支 bench/05-test-107-and-102-move-out：`4dfc3a1` 搬家 + 切分，`499599a` 把相位计数措辞与常量对齐；已合进 main（merge `222639e` / `764be82`））

- [x] 两条判据照搬，含控制臂与反证臂；常量原样。
- [x] 留在 `test` 的计数判据仍然绿。
- [x] bench 的读数里看得出这两条各自量的是产品的哪一格（哪一份读数、哪一个相位）。

## 落地形状

* 新建 `benchmarks/session_command_cost.py`：`segment_ratio_of_the_catch_up`（`test_107` 的段比：同一个目标帧 900 两笔账 —— 从起始帧起那一次 vs 只补 800→900 那一段那一次；闸 `SEGMENT_RATIO = 3.0`）与
  `command_phase_magnitude`（`test_102` 的量级一致：一条命令自己的 `duration_ms` 对 `op=phases` 七个相位在这段区间里的和；`MAGNITUDE_FACTOR = 5.0`、`MAGNITUDE_SLACK_MS = 50.0`、`SHORTEST_USEFUL_DURATION_MS = 5`，七个名字逐条进读数行）。
* 改 `tests/test_107_nothing_replays_unless_someone_names_it.py` 与 `tests/test_102_command_phases.py`：各切掉**计时那一半**（段比 / 量级一致及其反证臂），留下行为与计数那一半（挪游标不动世界、点名才追赶、越界具名拒绝、什么都不改那条命令不重放、点名读数逐位相同、窗口探针逐格相同、bake 那条红线；七格按名字读得到、只有问它的答案带那块、累计只增不减、每个括号至少动一条）。
* `tests/run_all_collect.py` 只改 `test_102` 预算**理由**半句（搬走的判据不再是它的职分）；两个预算数 `2 / 1` 一字未动。
* `command` 那一格 = 这次读数所量的产品请求逐字一行（`{"op": "run_script", "script": "import mmdm\nmmdm.session.appearance()"}` 与 `…set_frame(500)\n…appearance()`）。
* 读数里点名"量的哪一格"：两笔的起点帧（`first_visit_from_frame=5` / `second_visit_from_frame=800` / `target_frame=900`）与七个相位各自的 `ms` / `calls`。

## 复核（tech lead 独立做，main = `222639e` 合入时）

| 检查 | 结果 |
|---|---|
| 分支状态 | `bench/05-test-107-and-102-move-out` = `4dfc3a1` + `499599a`，工作树干净；只动上面三个文件 + `tests/run_all_collect.py` 那一行；fenced 文件一个字节没碰 |
| 我的独立复跑 | `MMDM_TEST_LOAD="tech-lead independent re-run…" mise run bench --no-build` ⇒ RC=0，`4 item(s), 4 measured, 0 void, 0 invalid`（`build/bench-results/20261011T065457Z-lead-recheck.txt`）；两条 `[ITEM]` 行各占一个物理行、`command` 就是产品请求 |
| 反证 | 喂"弄坏的读数"（`MMDM_BENCH_READING_FAULT=<条目名>`，只改这一次量出来的数、不改产品；结构上只能把绿变红）⇒ RC=11 两次，各点名判的是哪两个数（`ratio 1.0 > 3.0`；`0.000` 相位和 对 `812` ms）；绿跑里每条待测项的反证臂每跑一次都真喂一份坏读数并判"必须红"（`counter_proof_arm=red as it must be`） |
| 常量 | `SEGMENT_RATIO` / `MAGNITUDE_FACTOR` / `MAGNITUDE_SLACK_MS` / `SHORTEST_USEFUL_DURATION_MS` / `CURSOR_WALK` / `READ_COMMAND` / 七个相位名 / `CALLS_KEY` / `MS_KEY` / `PHASES_OP` 逐条与原模块取值相同（实现子代理逐条核对） |
| `test` 侧 | `--pattern "test_107…|test_102…"` 13/13 绿（`window_cold_starts` 2/2 与 1/1，与预算表一致） |
| 整跑 | 快档（安静重跑）`2362 pass / 0 fail`（`build/test-results/20261011T065940Z-fast-j8.txt`）；自检档 `231/0`（`20261011T064704Z-self-test-j8.txt`） |

## 补充（`499599a`，票面之外的既有漂，判给本票）

* `tests/test_102_command_phases.py` 里四处写"六个名字 / six phases"，而 `PHASE_NAMES` 是**七**个名字：docstring 两处 + `delta_of` docstring + 用例名 `…_reads_the_six_phases_by_name` ⇒ 改成"七个"（用例名 `six` → `seven`；我复核过全仓只有定义这一处、块成员按模块收，不牵动任何名单）。
* 类 docstring 里那句"它与 duration_ms 同量级"是**本票搬走的判据**留下的漂 ⇒ 改掉。
* `benchmarks/session_command_cost.py` 里那份逐字抄过来的 `delta_of` docstring 同改，两份仍然逐字相同（只改 test 侧会让它们从"逐字相同"变漂）。
* 认下的一处偏差：`test_102` 里 `bracket()` 的 `sum_ms` 与只服务搬走判据的两行打印按"切干净"删掉了（两个数现在打在 bench 的转录里）。
* 登记（未改，另有主人或属历史）：同句 `不假设只有六个名字` 还在 `tests/test_104…:91` / `test_105…:109` / `test_106…:136` / `test_107…:126` / `test_109…:124`；`tools/per_command_baseline.py:20`（spec 写死取证工具不动）；`.scratch/` 里的历史 census。前四份已交回本票收尾（中性写法），`test_109` 那一份交给票 06。
