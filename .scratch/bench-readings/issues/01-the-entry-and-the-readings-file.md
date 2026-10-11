# 01: bench 的入口与一次跑的读数文件

**What to build:** 一条与 `mise run test` 并列的命令（`mise run bench`）跑得起来，并**留下一次跑的读数**：人读一份、机读一份，落在自己的结果目录里。文件里有这一跑的前提（被量的是哪一份二进制、这台机器当时是什么状态、当时有没有别的活），以及至少一条按**待测项**分组的读数。待测项由 runner 结构化收集，彼此不并行。

**Blocked by:** None (can start immediately)

**Status:** done（2026-10-11，分支 bench/01-entry-and-readings；已合进 main —— `3253c84` 实现 + 复核后补的 `60adf7c`：收掉这个判据模块里三份重复的死文本与一个无引用的死函数 L，无行为改动）

- [x] `mise run bench` 跑绿、退出码 0；结果落在 `build/bench-results/<UTC>-<label>.txt` + 同名机读一份，回报里能贴出它的路径。
- [x] 入口与测试入口同形：默认构建开发版、`--no-build` 与 `--mmdm <exe>` 逃生口、构建参数一律点名拒绝，并有**自己的退出码段**（不与测试入口的 0..6 共用语义）。
- [x] 至少一条真读数（一条只读会话命令的墙钟读数），按待测项分组、逐项带自己的逐字命令行。
- [x] 文件头写着机器前提：平台、核数、CPU 频率与电源策略、`load=`（复用既有的那一个变量名）、被量二进制的 sha。
- [x] harness 只有一份：起窗口 / 发请求 / 真资产定位 / 临时根 / 倍数样本生成器全部从既有位置 import，不新造第二份。
- [x] 待测项的 scratch 仍然只落既有的那一个临时根；新的结果目录进清理命令的白名单。
- [x] 待测项之间**不并行**（bench 自己就是安静括号）；一个待测项一个子进程，崩了只作废它自己。
- [x] 自检档里有一条判据 + 反证：入口跑得起来、结果文件有那几行、收集真的收了两条待测项且它们没并行。

## 备注

- 入口形状的先例是测试入口那个 file task；自检形状的先例是 `tests/test_run_all_*.py` 那十一条（判测试机器本身）与判测试入口参数/退出码的那一条。
- 这一票**不**强制前提（下一票才强制），但前提要一次写全，免得形状改两遍。

## 落地形状

* 新增：`mise-tasks/bench.py`（入口）、`benchmarks/registry.py`（结构化收集，一次 import 都没有）、
  `benchmarks/premises.py`、`benchmarks/report.py`（人读/机读同源）、`benchmarks/run_bench.py`（runner）、
  `benchmarks/read_only_session_commands.py`（两条只读待测项）、`benchmarks/.gitattributes`（ADR-0016 行尾规则，
  因为自检判据读这一棵的**字节**）、`tests/test_run_all_bench_machine_face.py`（自检档 14 条）。
* 改动：`mise-tasks/clean.py`（`build/bench-results` 进白名单 + 理由一句 + USAGE 一行）、
  `tests/run_all_collect.py`（`SELF_TEST_ONLY` 一行）、`tests/test_scratch_files_have_one_root.py`（`SCAN_DIRS` 加 `benchmarks`）、
  `tests/test_tools_mise_clean.py`（一条 keep 行）。`mise.toml` 未动。
* harness 只有一份：`test_92_control_port.Port`（起窗口/发请求）、`test_59_window_wiring` 的夹具路径、
  `tmp_root`、`tools/hashing.sha256_file`、`run_all_report.load_premise`（`load=` 那一格与它的变量名）。
* 两条待测项 = 两条只读会话命令（`appearance()` / `evidence()`），一条一个子进程、严格串行。

## 复核（tech lead 独立做，main = `60adf7c`）

| 检查 | 结果 |
|---|---|
| `mise run bench` | RC=0；`build/bench-results/20261011T054916Z-bench.txt`（+ 同名机读 `.jsonl`）；`appearance = 25 ms`、`evidence = 24 ms`、两条 `bracket_ms` = 1025.702 / 967.789 |
| 文件头那几格 | platform / cpu-model / cpu-count / cpu-frequency / power-policy / machine-awake / load / exe / exe-sha256 都在（`load = not declared ...`，本票不卡门） |
| `mise run bench -- -DMMDM_PORTABLE_BUILD=ON` | RC=6，点名「是构建参数」并给出 `mise run build -- -DNAME=VALUE` |
| `mise run bench -- --mmdm build/mmdm.exe` | RC=0，且自报「给了自己的 exe ⇒ 这次不构建（隐含 --no-build）」 |
| `mise run bench -- --list` | RC=0，`2 benchmark item(s) collected`，逐条带逐字命令行与声明位置 |
| `mise run bench -- --mmdm build/no-such.exe` | RC=0 且 `premises = INCOMPLETE: ...`（本票既定语义：前提只写不卡门，票 02 才拒绝） |
| `mise run clean`（dry-run） | `[KEEP] build/bench-results -- one bench run's readings ...` |
| `mise run test --tier self-test` | RC=0，**231 passed / 0 failed / 0 skipped**，`build/test-results/20261011T060317Z-self-test-j8.txt` |
| `mise run test`（快档，合进 main 之后跑的） | RC=0，**2365 passed / 0 failed / 0 skipped**，`build/test-results/20261011T060752Z-fast-j8.txt` |

## 复核抓到并退回修掉的（`60adf7c`，一个文件、0 插入 / 195 删除）

* `tests/test_run_all_bench_machine_face.py` 的源码里**自己被复制了四份**（旧：653 行 / 37025 B）：前三份是死文本
  （每份的尾行被拼到下一份的开头，所以第 2/3/4 个 `#!/usr/bin/env python3` 都不在行首），活代码从**字节偏移 11322** 起（461 行）。
  修法：只留那一份（= 旧 blob 的 `data[11322:]`），并删掉全仓无引用的死函数 `def L(parts)` ⇒ 458 行；改后
  `git diff --numstat` = 0 插入 / 195 删除，模块自跑 `Ran 14 tests, OK`（23.7 s），自检档仍 231 passed。
* 这是交付文本里的缺陷（判据本来全绿），但它占掉 190 行噪声、并让下一个读模块的人以为有两份实现 —— 所以退回去收掉。

## 记下的两处偏差

* 结果文件名 `<UTC>-bench.txt`（label 缺省 `bench`）；待测项选的是两条**只读会话命令**，不是窗口类 op ——
  后者在本机 `duration_ms = 0`，是真实但退化的读数。
* `--mmdm` 点名的那一份二进制与窗口类待测项真正量的那一份（`build/mmdm_gui.exe`）今天不是同一个名字。
  本票只量「产品自己的那条命令」，暂时无碍；**从票 02 起要用窗口的产品命令做待测项时，这个前提名字必须先对上**。
