# 01: 一次整跑只有一份结果：stdout 收成三行，完整结果写文件

**What to build:** runner 自己把完整结果写进 build/test-results 下按 UTC 命名的文件（按模块名排序），stdout 只留结论与失败点名；`--verbose` 保留今天的输出。串行就有用，且是后面所有并行聚合的地基。

**Blocked by:** None（可立即开始）

**Status:** done（已合入 master；我亲手跑过它那 7 个判据模块：58 条通过 / 0 失败 / 0 跳过 / 0 未判定，stdout 三行 + `[FILE]` 结果文件路径都到位）

- [x] runner 自己写结果文件（UTC 时间戳命名），不再依赖人手 shell 重定向
- [x] 文件头含：tier、jobs、pattern、被测可执行文件路径与 mtime、陈旧检查结论、UTC 时间、本次负载前提
- [x] 文件体按**模块名排序**，每模块一节：逐用例一行 PASS / FAIL / SKIP + 失败与出错的完整 traceback + skip 逐条（用例名 + 理由），内容与今天 verbosity=2 的 stdout 等价
- [x] stdout 只剩：一行 INFO（tier / jobs / 耗时）+ 一行通过-失败-跳过计数 + 一行结果文件路径 + 每条失败与出错的点名行（用例名 + 第一行理由）+ skip 计数与"逐条在文件里"的归属声明
- [x] `--verbose` 恢复今天的 verbosity=2 stdout（纪律要求的取证通道）
- [x] 退出码语义不变：0 = 全通过；1 = 有失败或出错；2 = 陈旧二进制、参数错误、找不到被测 exe
- [x] 测试纪律里 skip 那一节改成新契约（逐条理由的去处 + stdout 的归属声明）
- [x] 反证：结果文件不写、或模块顺序乱、或丢掉一条 skip 记录 ⇒ runner 的新测试必须红，且红里点名是哪个文件、哪条记录
- [x] 既有的两套 runner 测试（陈旧守卫那套、test.bat 桩那套）跟到新 stdout 形状后仍然全绿

## 为什么

结果现在只活在 stdout：整跑日志是人手重定向出来的（末尾那行 SUITE_RC 不是 runner 打的），于是"一次跑过"这件事没有可复核的产物，也没法比较两次。格式统一是"让结论可查"的最小一步，而并行聚合必须先有一个稳定的落盘形状——所以它排第一。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-runner`，分支 `impl/runner-fast-tier`。实现提交：`58d7603`（票 21 的 skip 路）、`45c5993`（本票与 02 / 03 / 04 的 runner 波次 + 票 23②）、`aa11e20`（docs 新 ADR + 两处入口说明）、票面提交（**本提交**，只动 `.scratch/**`）。
* **master 已并入（本轮由收尾 agent 做）**：`git merge master` 落在合并提交 **`dc2e922`**，被并的是 `52da6d4`（票 22 / 24 / 05 与 `cli-help-surface`）。**无冲突**：`git diff --stat d8f7b9b 52da6d4 -- tests/run_all.py tests/run_all_harness.py` 是**空的** —— master 那一段只动了别的测试文件（删了 `tests/test_cli_operator_help.py`，改了几个 cli-help 形状的判据）。`git merge-base aa11e20 52da6d4` = `d8f7b9b`，`git merge-base --is-ancestor 52da6d4 HEAD` = 真。
* **上一轮那个 WIP 提交已经被整理掉了**：它（`4020504`，消息是 `wip: ticket faces …`）只动 `.scratch/**` 里那 7 个票面文件。本轮把票面**整份重写**成最终版本，并把那个 WIP 从历史里**去掉**：写掉它的办法是重写那条合并提交 —— 同样的两个父（`aa11e20` + `52da6d4`）、同样那句合并消息，只把被 WIP 碰过的那 7 个文件的树回到 `aa11e20` 的版本。核对：`git diff --stat dc2e922 fc1dd7f`（新合并 vs 老合并）只列那 7 个文件（`fc1dd7f` 是重写前那条合并提交，现在只是悬挂对象）；重写**没有丢任何内容** —— 重写后工作树与 `64254bc`（重写前的分支尖）**逐文件相同**（`git diff 64254bc` 为空），最终内容由本票面提交落地。
* 一次性现场：`.dsh/evidence/`（**都被 .gitignore 忽略，不进任何提交**）；上一轮实施 agent 留下的 `.dsh-log/`（未跟踪，留在盘上考古用）。`build/test-results/` 放结果文件。

### 6 个新判据模块 + 3 个既有消费者：逐模块跑绿（本轮在合并后的树上重跑）

命令一律 `tests/run_all.py --pattern <模块> -j 2`（**没有整跑**）：

```text
$ "…python.exe" tests/run_all.py --pattern "test_run_all_*.py" -j 2      # .dsh/evidence/criteria-run-all.txt
[INFO] tier=fast jobs=2 pattern=test_run_all_*.py 耗时=34.8s
[RESULT] 通过 58，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 0 条（怎么跑到：… --tier full）；异配置 0 条；前置阶段未跑（本次没有需要打包产物的模块）
[FILE] …\build\test-results\20261001T210505Z-fast-j2.txt（…）
RC=0
$ "…python.exe" tests/run_all.py --pattern "test_tools_test_bat.py" -j 2     # .dsh/evidence/criteria-consumers.txt
[RESULT] 通过 7，失败 0，出错 0，跳过 0，未判定 0…
RC=0
$ "…python.exe" tests/run_all.py --pattern "test_71_environment_boundary.py" -j 2
[RESULT] 通过 4，失败 0，出错 0，跳过 0，未判定 0…
RC=0
```

⇒ 6 个新模块（35 条）与陈旧守卫那套（含在 58 条里）全绿；两个既有消费者 `test_tools_test_bat`(7) / `test_71_environment_boundary`(4) 也绿。**消费者是三个不是两个**：spec 那句「runner 只被两个测试引用」不成立（票 20 加的 `test_71` 也按旧 stdout 形状断言）。

### 四条反证：红 → 还原 → 绿（本轮在合并后的树上重跑，原始输出 `.dsh/evidence/counter-proof-merged.log`、`counter-proof-extra.log`、`cp-*-red.log` / `cp-*-green.log`）

| 反证 | 改坏什么（mangle） | 红（rc=1 + 判据名 + 第一行理由） | 还原后 |
| --- | --- | --- | --- |
| ①a 结果文件不写 | `write_result()` 开头插 `return` | `FAIL: …test_stdout_is_three_summary_lines_and_the_file_carries_the_rest`；`AssertionError: '' is not true : 没有结果文件…` | `OK` |
| ①b 文件体顺序乱 | `order = sorted(plan)` → `list(reversed(plan))` | `FAIL: …test_sections_stay_sorted_when_modules_finish_out_of_order`；`AssertionError: Lists differ: ['test_zzz_fast', 'test_mmm_mid', 'test_aaa_slow'] != ['test_aaa_slow', 'test_mmm_mid', 'test_zzz_fast']` | `OK` |
| ①c 丢 skip 记录 | worker payload 的 `"skipped"` 改成 `[]` | `FAIL: …test_stdout_is_three_summary_lines_…`；`AssertionError: '通过 4' not found in '[RESULT] 通过 5，失败 1，出错 0，跳过 0，未判定 0…'` | `OK` |
| ② 名单（见 02 页） | `registry_problems()` 摘成 `return []` | `FAILED (failures=2)`：不存在的模块名 / 空理由两条判据各红，`AssertionError: 0 != 2` | `OK` |
| ③ 假仓库里一个故意崩掉的模块 | `classify()` 的 `elif report.get("status") != "done" or result["rc"] != 0:` → `elif False:` | `FAILED (failures=3)`（崩 / 超时 / 不许静默少跑），`AssertionError: 0 != 1` | `OK` |
| ④ 打包前置失败（见 04 页） | `if prestage.get("fatal"):` → `if False:` | `FAIL: …test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself`；`AssertionError: 0 != 1` | `OK` |
| 票 23② 异配置产物 | `elif entry["hits"]:` → `elif False:` | `FAIL: …test_a_module_that_runs_a_foreign_artifact_is_not_judged`；`AssertionError: 'mmdm_gui.exe 不是本次配置的 target' not found in '[RESULT] 通过 2…'` | `OK` |
| 票 21 skip 路（普查） | `raise unittest.SkipTest(` → `_case.skipTest(`（`test_25`） | `FAIL: …test_no_skip_call_site_targets_a_class_or_a_foreign_receiver`；`Lists differ: ['…skipTest('] != []` | `OK` |
| 票 21 skip 路（缺件场景） | `_skip(portable_build_reason(missing))` → `_testcase.skipTest(…)` | `ERROR: …test_the_helper_style_skip_calls_accept_a_class`（缺件场景变成 error，正是要修的那条） | `OK` |

★ **如实记两条**：上一轮那份 `counter-proof.sh` 里的 ①b 与 ①c 在本树上**不是有效反证**——①b 改成了"提交次序"而 `schedule()` 本来就按提交次序收 future（所以 rc=0 绿），①c 的旧串在重构后**逐字匹配 0 次**（`AssertionError: tests/run_all.py 匹配 0 次`，等于什么都没改）。本轮用 `.dsh/evidence/counter-proof-extra.py` 按**当前实现**重写了这两条：①b 改成 `list(reversed(plan))`（红，见上表），①c 直接按现在的 payload 文本改成 `[]`（红，见上表）。九条反证的**红 → 还原 → 绿**都在合并后的树上重跑过。

### `--list` 的浅数疣：处置

* 旧实现（master `52da6d4` 的 `run_all.py`，`if args.list:` 那一段）只走**两层**：`for group in suite: for case in group` —— 于是它把"每个测试**类**"当成一条用例，并且照样打 `[INFO] N 个用例`。在**这棵树**上量：它打印 **424** 行（.dsh/evidence/list-shallow-vs-deep.txt），而深数 `suite.countTestCases()` = **1644**。
* 新实现：逐用例列 `iter_cases()` 的 id，并把列出的条数与每模块 `countTestCases()` 的和**对账**，不一致就 `[FAIL] --list 的条数与 countTestCases() 不一致：列出 N 行，countTestCases()=M` + **rc=2**；同时反映当前档（快档会打"另有 3 个模块属于全量档（本次不收集）：…；跑到它们：… --tier full"）。
* 判据 `test_run_all_tiers.ListMatchesTheCollectedSetTest.test_the_real_list_count_is_count_test_cases` 在**真树**上判「`--list` 的条数 == `countTestCases()`」；语义上现在是"逐**用例**一行"，不是"逐类一行"。

```text
$ "…python.exe" .dsh/evidence/list-counts.py       # .dsh/evidence/list-counts.txt
countTestCases() 合计 = 1644 ；模块数 = 115
每模块之和 = 1644
--tier fast --list: rc=0 列出 1585 行；[INFO] 1585 个用例（tier=fast；112 个模块）
--tier full --list: rc=0 列出 1644 行；[INFO] 1644 个用例（tier=full；115 个模块）
差 = 0
$ "…python.exe" .dsh/evidence/list-shallow-vs-deep.py
旧 --list（for group in suite: for case in group）会打印 = 424
深数 suite.countTestCases() = 1644
```

### 计数账（深数 = `countTestCases()`，`.dsh/evidence/list-counts.txt`）

* master `52da6d4`（合并进来的那一段）＝ **1608 条 / 109 个模块**（tech lead 与本轮各自量到同一个数）；本分支合并后 ＝ **1644 条 / 115 个模块**。
* 差额＝**+36 条 / +6 个模块**：6 个新判据模块（`test_run_all_result_file`(6) / `_tiers`(8) / `_parallel`(9) / `_prestage`(4) / `_skip_path`(5) / `_foreign_binary`(3) ＝ 35 条）+ `test_tools_test_bat` 新增 1 条（`--tier full` 透传）。
* **没有删除任何用例**：`.dsh/evidence/case_set_diff.py`（AST 比 `Class.test_*` 名字集合，不 import）在合并后的树上说 `模块相同: 108`，唯一变动的既有模块是 `test_tools_test_bat.py +1 / -0`。
* 基线位移说明：上一轮基线 `d8f7b9b` 是 **1613 条 / 110 个模块**，master `52da6d4` 少了 **5 条 / 1 个模块**（`cli-help-surface` 删掉 `tests/test_cli_operator_help.py`）——所以本分支从 1649（草稿里那个数）变成 1644，快档从 1590 变成 1585。

### 没做成的 / 边界

* 没有判「结果文件里逐用例行的文本与旧 verbosity=2 stdout 逐字节等价」：做的是「每条用例的 verdict 与转录都在文件里」+「`-j 1` 与 `-j 2` 归一化后逐行相同」（等价性证据在 03 页）。
* `--verbose` 用的是同一份子进程 verbosity=2 转录（没有单独的"取证格式"）。
* 快档 / 全量档的**本次**数字（行数、耗时、负载前提）在 02 与 06 页。
