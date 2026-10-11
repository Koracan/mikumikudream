# 07: 纪律与入口文档

**What to build:** 下一个接手的人知道 bench 存在、什么时候**必须**跑它、它红了算什么；自检档那一档的措辞也跟着长——它现在要判的不只是测试机器，还有读数机器。

**Blocked by:** 01

**Status:** done（2026-10-11，分支 bench/07-discipline-and-entry-docs：`fdae91b` 四份措辞 + `3eba8ad` 复核后补的最后两份拷贝；已合进 main（merge `47ce543`））

- [x] `AGENTS.md` 的命令清单里出现 `mise run bench`（与 `mise run test` 并列），并写清它**不进任何一档**、什么时候必须跑。
- [x] 测试准则里补一条运行纪律：改动落在被 bench 守护的契约上时，必须跑一次 bench 并把结果文件路径贴进回报（照既有的"回报里必须贴结果文件路径"那条形状）。
- [x] 自检档那一档的措辞从"测试机器"扩到"仓库里非产品的那一半"（测试机器 + 读数机器），并说清 bench 自己的机器面判据住在那一档。
- [x] 措辞与 spec / ADR 的正文不重复（docs 保持极简、不记历史）。

## 落地形状（两份提交，都是纯措辞）

* `fdae91b`（4 文件，+17/−11）：`AGENTS.md` 命令清单加 `mise run bench` 一行 + 两条 bullet（不进任何一档 / 被守护的契约一改就必须跑 / 跑前先声明 `load=` / 读数落在哪 / bench 自己的机器面判据住自检档）；`docs/agents/test-disciplines.md` §4 加一条**运行纪律**（照既有"回报里必须贴结果文件路径"那条形状）；自检档射程措辞改成"**仓库里非产品的那一半**（测试机器 + 读数机器）"（`mise-tasks/test.py` 的 docstring / USAGE / 自报行 + `tests/run_all_collect.py` 的两处说明文字）。
* `3eba8ad`（2 文件，+3/−2，**复核后补的边界扩展**）：`mise.toml` 第 13 行注释与 `tests/run_all.py` 的 `--help` 里还各有一份**旧措辞的拷贝**（"判的是测试/构建入口机器本身"）⇒ 一并跟上（只动文字；`mise.toml` 字段一个没动）。
* 反证用的是**既有判据**（不新造判据）：把 `mise-tasks/test.py` 的 `--tier fast|full|self-test` 改成 `--tier fast` ⇒ `mise run test --no-build --pattern test_tools_mise_test` 红（`'--tier fast|full|self-test' not found in …`，入口 rc=3），还原后 32/0 绿。
* 我核过（实现子代理逐条查过，我复核）：那句英文只出现在 `tests/run_all.py` 自己那一段；相关既有判据读的都是结构（`test_02_python_pin` 解析 `mise.toml` 的 `[tools]`/`[env]`；三个 `test_tools_mise_*` 整份复制 `mise.toml`；`test_run_all_parallel` 只断言 `--_shard` 不出现在 help 里），没有一条钉住旧文案。

## 复核（tech lead 独立做，main = `47ce543`）

| 检查 | 结果 |
|---|---|
| 分支状态 | `bench/07-discipline-and-entry-docs` = `3eba8ad`（含 `fdae91b`），工作树干净；未碰 `benchmarks/*`、`mise-tasks/bench.py`、`tests/test_run_all_bench_machine_face.py`（票 02 的地盘）、任何判据与名单与退出码 |
| diff | 我逐行读过两份提交：全是字符串与文档文字，没有一行逻辑 |
| 验收 | `mise run test --tier self-test` RC=0（231/0，`build/test-results/20261011T070138Z-self-test-j8.txt`）；`mise run test --no-build` 快档 RC=0（2365/0，`…20261011T071654Z-fast-j8.txt`）——**这两次是在它的工作树里、扩边后跑的** |

## 登记（本票指出、我路由的两件事）

* **扩边后第 1 次快档的一条红**（`…20261011T070829Z-fast-j8.txt`）：`test_27_invalid_params_exit_code.HelpSurfaceTest.test_the_three_writings_of_one_operator_help_are_the_same_bytes (operator='bake')`。控制臂单跑该模块 19/19 绿；手工三种写法 stdout 各 3513 字节、`cmp` 逐字节相同；本票的改动不进 `mmdm.exe`；红那一跑期间另有三个工作树在跑整跑 ⇒ 按测试准则 §1.3「环境」记档（负载下的一次进程输出异常），**不是**文案引起。
* **结果文件形状的真实瑕疵（不属本票，登记待立票）**：同一份结果里 `[RUN] … fail=1`，而 2365 条 `[CASE]` 行里 **0 条** `status=fail` —— 那条 `subTest` 的失败只出现在转录段的 `[FAIL]`（`:5797`），它自己的 `[CASE]` 行（`:1228`）写着 `status=pass`。**按 `[CASE]` 行 grep 失败会漏**。位置在 `tests/run_all_report.py` / `tests/run_all.py` 的用例记账那一层（ADR-0020 的证据通道）。我复核过（`grep -c 'status=fail'` = 0 对 `fail=1`）。**本票不动它**（另有主人、要有自己的红—绿证据），登记为下一条票的输入。
