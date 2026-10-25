# 06: 测试机器档：stdout 散文那一半

**What to build:** 机器族的一大半是 `assertIn(<英文句子>, stdout)`——判的是 runner 自己的话术，而同一件事现在还有一份机读孪生（那一跑写出的读数里的格子与逐条记录）。把这一形状换掉：改判读数里的 `verdict` / `collected` / 每条记录、以及退出码。判机器自身的结构判据一条不动。

它不依赖 02 那张模糊带表：机器族判的是 runner 的 stdout，与产品侧的模糊带无关，所以轴一立起来它就能开工，与那张表并行。

**Blocked by:** 01.

**Status:** done

- [x] 自检档的用例数下降，且降掉的全部是 stdout 句子断言
- [x] 读数格子与退出码的判据仍在，且仍能红（注入坏法一次）
- [x] 结构判据逐条点名确认一条没少：三档双向覆盖、分块全且不重、判据不读源码、scratch 单落点、注册表两向
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 自检档绿，贴一次读数路径

## Comments

落账：分支 `pr/prune-06` 提交 `dd8a9dbd`，已合入 main（合并提交 `703e4050`）。自检档 451 → 442，读数 `20261023T115406Z-self-test-j14`（green, 442/29）；快档未受影响。

### 收尾（2026-10-23）

实现顺序：先把 `tests/run_all_harness.py` 补上读数的读取器（`reading` / `header_cell` / `records` /
`run_record` / `case_records`，只解析 `[FILE]` 指针与 `.jsonl`），再把 17 个模块里的
`assertIn(<英文句子>, stdout)` 换成读数格子、`kind=case` 的 status/reason、`kind=run` 的计数、
`kind=module` / `kind=block` 的计数、或进程退出码。外部工具自己的 stdout（假 cmake 的
`[fake cmake] ...`、假 pack 的 `[FAKE-PACK] ...`、git hook 的拒绝行）按票面例外保留。

读数路径：

- 删前：`build/test-results/20261023T112218Z-self-test-j14.jsonl` —— `verdict=green`、`collected=451 cases (tier=self-test; 29 modules)`
- 删后：`build/test-results/20261023T114501Z-self-test-j14.jsonl` —— `verdict=green`、`collected=442 cases (tier=self-test; 29 modules)`

用例数 451 -> 442（-9）。降掉的九条全部是只剩 stdout 句子的用例（模块级 before/after 见下）：

| 模块 | 前 | 后 | 删掉的用例 |
| --- | ---: | ---: | --- |
| test_run_all_parallel | 11 | 10 | `HelpSurfaceTest.test_the_shard_arguments_stay_out_of_help`（--help 的用法文本） |
| test_run_all_tiers | 31 | 29 | `ThreeTiersCoverEverythingTest.test_the_fast_tier_reports_the_full_and_self_test_buckets_in_order`、`test_the_self_test_list_reports_no_buckets`（--list 的 bucket 话术与先后） |
| test_tools_mise_build | 25 | 22 | `BuildEntryPointExitCodeTest.test_the_script_checks_the_exe_after_a_successful_build`（与 no-exe 同条件、只多一句 [OK] 反证）、`BuildFailureNamesWhoHoldsTheProductsTest.test_it_says_so_when_nothing_is_holding_it`、`test_a_missing_holder_tool_is_named_instead_of_passing_silently`（两句 holder 提示） |
| test_tools_mise_clean | 26 | 25 | `CleanArgumentsTest.test_a_keep_that_matches_nothing_is_reported`（一句 matched nothing 提示） |
| test_tools_mise_test | 35 | 33 | `TestEntryPointFailureContractTest.test_build_rc_is_reported_in_the_message`（rc=3 那句话，同条件由 rc=2 + 没有 marker 判）、`TestEntryPointArgumentRoutingTest.test_help_prints_the_usage_without_building_or_running`（用法文本） |
| 其余 24 个模块 | 不变 | 不变 | 每条被换形的用例都还判着一条机读事实（rc / 读数格子 / 记录），不为了让计数好看而删 |

换形的例子（句子 -> 读数）：

- `assertIn("passed 2", harness.result_line(proc))` -> `harness.run_record(proc)["passed"] == 2`
- `assertIn("not run full tier 3 cases", result_line)` -> `harness.header_cell(proc, "not-run")`
- `assertIn("refusing to run the tests on a stale binary", blob)` -> 拒跑：`rc == 2` 且 `read_result(proc)[0] is None`
- 放行的 stale / unproven -> `header` 的 `stale` / `stale_binary` 格子
- stall / mismatch / drift -> `kind=case` 的 `status=unknown` 与 `reason`（runner 自己搬进去的那句话）
- `[FAIL] ... reason` 行 -> `kind=case` 的 `status=fail` 与 `reason`
- 入口（mise run test/build/clean/bench）的 `[OK]` / `[FAIL]` / `rc=N` / 提示句 -> 入口自己的退出码 + 盘上事实（`ran-tests.marker`、`configure-args.txt`、删没删、结果目录空不空）+ 外部假工具自己的 stdout

### 注入坏法（一次）

挑 `test_run_all_result_file_header.WhatThisRunProducedIsItsOwnShapeTest.test_a_run_that_only_produced_unknowns_has_its_own_code`
（换成读 header 的 `verdict` 格子）。把 `tests/run_all_report.py` 的 `build_header` 里那一格改成永远
`("verdict", "green")`（先从副本 `build/test-tmp/prune06/inject/run_all_report.py` 备份），再跑
`mise run test --tier self-test --no-build --pattern test_run_all_result_file_header -j 1`：

    FAIL: test_a_run_that_only_produced_unknowns_has_its_own_code
      File ".../tests/test_run_all_result_file_header.py", line 149
        self.assertEqual(self.verdict_cell(proc), run_all.RUN_VERDICT_NO_VERDICT, blob)
    AssertionError: 'green' != 'no-verdict'

判什么：那一跑读数 header 的 `verdict` 格子；期望 `no-verdict`，实际拿到 `green`。同一注入还让
`test_a_product_red_run_keeps_the_product_red_code` 与 `test_a_red_alongside_an_undetermined_case_is_still_a_product_red`
一起红（读数：`20261023T114738Z-pattern-j1.jsonl`）。从副本还原后重跑同一模式转绿：
`20261023T114852Z-pattern-j1.jsonl`（21/21，`verdict=green`）。还原后 `git diff --stat tests/run_all_report.py`
为空（逐字节回到原样）。

### 结构判据逐条点名（一条未动）

1. 三档双向覆盖：`test_run_all_tiers.ThreeTiersCoverEverythingTest.test_the_three_tiers_cover_the_whole_tests_directory_both_ways`（未改一字；`--list` 的模块清单仍按它判）。
2. 分块全且不重：`test_run_all_blocks.ParentValidatesThePartitionTest.test_a_partition_that_leaves_a_case_out_is_red_and_names_that_case` 与 `test_a_case_in_two_blocks_is_red_and_names_both_blocks`（都经 `run_all_plan.partition_problems`，未改一字）。
3. 判据不读源码：`test_158_the_source_read_audit` 六条全在（三档 + pattern 窄跑 + 反证 + 不误伤），未改一字。
4. scratch 单落点：`test_scratch_files_have_one_root.ScratchFilesHaveOneRootTest` 八条全在，未改一字。
5. 注册表两向：`test_run_all_tiers.SelfTestMarkerAndRegistryTest.test_the_real_markers_and_the_registry_agree`（SELF-TEST-MODULE 自声明 vs 表）、`RegistryMustBeRealTest.test_the_real_registry_names_real_modules_with_non_empty_reasons`（FULL_TIER_ONLY / PACKAGE_STAGE_CONSUMERS）、`ThreeTiersCoverEverythingTest.test_the_three_tiers_cover...`（表 vs 盘上模块集），未改判法。

### 留下的例外（票面口径内的两处 + 两处要说明）

- 外部工具自己的 stdout：`test_tools_mise_build` 的 `[fake cmake] configure/build/args=`、`test_run_all_prestage` 的
  `[FAKE-PACK] ...`、`test_157` 的 git hook 拒绝行（git 把它搬到 stderr；hook 没有别的面）。
- 搬运事实：`test_run_all_result_file.ResultFileContractTest.test_stdout_is_three_summary_lines_and_the_file_carries_the_rest`
  与 `test_verbose_keeps_the_transcript_on_stdout` 判的正是「stdout 只搬运摘要 / 转录」，按票面例外保留。
- `test_readings_report` / `test_readings_report_writers`：被测的是读者自己的 stdout（它就是答案，机器面是它读的那份
  读数本身，不是另一份读数），未按 runner 话术处理；这一半属于措辞那一刀（05），不在这里动。
- `test_sha256_guard_runs_in_self_test`：sha256 守卫的 stdout 是器械自报（扫了什么、哪一行），没有第二份读数；保留。
- Windows 加载器哨兵：`test_run_all_stale_guard` / `test_tools_mise_test` 里的 `assertNotIn("cannot run it", ...)`
  与 `not a program that can be started`：真把文本文件交给系统加载器会弹模态框卡住无人值守整跑，读数里没有别处
  能记「没碰加载器」；它不是话术锚点，保留并在用例旁写明理由。

### 结论

没有哪一处我认为按票面口径做不得；`test_readings_report(_writers)` 与 `test_sha256_guard` 的 stdout 是
「被测对象自己的答案 / 器械自报」，不属于「runner 话术」，因此按例外处理而不是换形，控制权留给 05 那一刀。
