# 03: test_109 切成两半：性能那半搬进 bench，行为那半留在 test

**What to build:** `test_109` 里"结论依赖墙钟"的两条（只读命令的斜率、编辑命令的费差对摘要涨幅的比例）搬进 bench 成为待测项，**常量一条不动**；同一模块里行为那一半（四相调用差必须为 0、编辑真的各摘要一遍、每次编辑真的改了值、篡改探测）留在 `test`，照旧在快档绿。档位语义一个字不改，**不新造孪生**。

**Blocked by:** 01

**Status:** done（2026-10-11，分支 bench/03-test-109-splits：`926fb70` 搬家 + 切分，`d708283` 把 `command` 那一格改成产品命令；已合进 main（merge `461956c`））

- [x] bench 里那两条判据照搬，**含既有的控制臂与反证臂**（喂"改动前那个形状"必须红，并点名判的是哪两档、期望多少、实际拿到多少）。
- [x] `test` 侧**同一次提交**里切掉性能那半、留下行为那半，不留覆盖窗口期。
- [x] 行为那半在快档里仍然绿，且它的输入里**没有**墙钟（读的是相位调用数与撤销深度）。
- [x] 常量（编辑余量比例、只读斜率上限、重复次数）逐个核对**原样**；要动任何一个，另立一票并带自己的反证。
- [x] 两个待测项的读数里带"被量的是哪一份二进制"与逐字命令行。
- [x] 回报里贴：搬走前后各一次快档的块数与块耗时、一次 bench 跑的结果文件路径。

## 备注

- 这一票决定了"**不**需要新造一条判"读数还在不在、口径是不是那个"的孪生"——那件事的主人在 `test` 的地板型判据里（控制端口那族里"回答里的时长至少覆盖我们要求的等待"那一条）。

## 落地形状

* 新建 `benchmarks/cost_vs_project_size.py`：**一条判据一条待测项** —— `read_only_command_slope`（三档 1×/2×/4× 的 µs/键斜率，闸 `MAX_READ_SLOPE_US_PER_KEY = 0.5`）与
  `edit_excess_over_digest_growth`（`excess_ms = duration_ms - edit_digest.ms` 的涨幅 ≤ `EDIT_EXCESS_FRACTION = 0.25` × 摘要自身涨幅）。判据只用**同一次跑内三档的两臂之差 + min-of-N**（每档取重复里最小那一次），绝对读数只记不判。
* 改 `tests/test_109_the_cost_stops_growing_with_the_project_size.py`：切掉 4 条墙钟用例（斜率 / 费差 + 它们的反证臂），留下行为那半 —— 四相 `calls` 差必须为 0、每条编辑 `edit_digest.calls == 2`、`undo_depth` 真的涨、样本形状，以及四相那条反证臂。判据输入里**没有墙钟**（`duration_ms` 与分相 `ms` 只打不判）。
* `tests/run_all_collect.py` **一行未动**：搬走之后本模块照旧只起一台窗口（`window_cold_starts=1 window_cold_start_budget=1`），预算与理由文本仍然一字不假。
* `command` 那一格 = **这次读数所量的产品命令**（`d708283` 改）：`mmdm.session.select_bone(0) | mmdm.session.set_frame(0)`、以及编辑那条真跑的两笔 `mmdm.session.edit_pose('py', …)`；本条目自己的 runner 调用挪进读数格 `item_argv`，min-of-N 的胜者由 `reported_edit_call / reported_edit_repeat / reported_edit_scale` 逐字点名；条目自己用 `identity_problems()` 把"真跑的命令"与声明当场对账，漂了就本条先红。

## 复核（tech lead 独立做，main = `461956c` 合入时）

| 检查 | 结果 |
|---|---|
| 分支状态 | `bench/03-test-109-splits` = `d708283`，工作树干净，只动上面两个文件，fenced 文件（runner 家族 / `mise-tasks/bench.py` / 自检模块）一个字节没碰 |
| 常量 | `MAX_READ_SLOPE_US_PER_KEY = 0.5`、`EDIT_EXCESS_FRACTION = 0.25`、`READ_REPEATS = 3`、`EDIT_REPEATS = 2`、反证臂常量 `BEFORE_READ_POINTS` / `BEFORE_EDIT_POINTS` 逐字原样（实现子代理逐条核对 + 我读源码复核） |
| `test` 侧 | 单模块 `--pattern "test_109*.py"` 3/3 绿（`window_cold_starts=1`） |
| `bench` 侧 | 实现子代理：`4 item(s), 4 measured, 0 void, 0 invalid`（`build/bench-results/20261011T065830Z-bench.txt`）；斜率 `0.266 / -0.166` µs/键、`excess_growth_ms=21.156 ≤ allowed=25.961` |
| 反证 | 喂"改动前那个形状" ⇒ RC=11，两条都点名（`2.740 / 1.915 µs per key over the 0.500` 与 `320.0 ms … over the 0.25 × (180.0 ms)`）；另加一条"判据空转"守卫（把反证臂喂成本次真跑的平读数 ⇒ 红） |
| 我的独立复跑（**带载**，02 在并行构建） | **红**：`2x -> 4x costs 1.230 us per key (30076 keys: 44 ms -> 60152 keys: 81 ms), over the 0.500 us/key ceiling`（`build/bench-results/20261011T070051Z-lead-recheck.txt`）—— 同一个 sha 上实现子代理安静时候那次是绿的（`0.266 / -0.166`），所以这是**负载**的形状，不是"契约退了"。**最终判据是合并后安静时的那一次整跑**（见 §收尾）。 |

## 记下的偏差与登记（收下）

* 两条待测项各自重跑一遍三档测量（一条一个子进程的隔离形状所致）；要省成一遍得让 runner 有跨条目机制 —— 超出一票。
* `duration_ms` 取**最大那一档**那条命令的读数；三档各自一条另有其格。
* 模块名 / 类名不改（索引它的人多）。
* 反证臂喂的是**登记的**读数（`BEFORE_*_POINTS`，生产者写在常量旁）：票面明文要求"含既有的反证臂"，且模块 docstring 写明它**不是产品读数**、职分只有一个 —— 证明判据还能红。产品那一侧用的是同一次跑内三档互比，**不与存盘基线比**。
* 实现子代理点名的三处坑：runner 红的时候 `invalid=` 会带多行 traceback（`[ITEM]` 行被撑成多行）→ 已转票 02 收（折成一行，完整 traceback 留在转录）；文件头 `exe-sha256` 只点到 CLI 那一份 → 已判给票 02 加 `window-exe` 前提；**bench 没有窗口冷启预算这一格**（一次跑起 4 台窗口进程）→ 登记为已知缺口（争用那一侧按 ADR-0037 推迟）。
