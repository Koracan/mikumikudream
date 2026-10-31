# 01: 重立只读命令那条 bench 待测项

**What to build:** 把 `read_only_command_slope` 从"拿墙钟斜率判产品"改成"只记不判"，并在读数里写下"什么时候该重新立"。三档规模（1x/2x/4x）照旧各量几遍取最小，斜率与毫秒照旧转录，只是不再有一条闸拿它判红。

**Blocked by:** 无

**Status:** resolved

- [x] 三档规模照旧各量 4 遍取最小，读数里三档的斜率与毫秒都还在
- [x] 整趟跑不再因为这条待测项而不 measured（同一天两次连跑都是全 measured、退出码 0）
- [x] 读数里带一句可判的话说出重新立的条件：当产品能为一条只读命令自报"这一趟访问了几个键"时，按计数重立，绝对毫秒只记不判
- [x] 反证：把闸加回去、并给汇总喂一组"规模翻倍、时长翻十倍"的读数，判据必须红；同一组读数在改后的汇总里必须绿，而转录行照写

## 今天的样子

闸是 0.5 微秒/键，判的是同跑内相邻两档的斜率；判红时抛异常，于是记录停在 void，整趟退出码 11——它的红与"这台机器量不出来"长得一模一样。上一批收尾那天正是这么被误读了一次（同一条单跑两次是 -0.53 / -0.13）。

## 判不了什么

本票不判任何产品行为：它删的是一条判据，不是产品的一条路。

## Comments

### 做了什么

`benchmarks/cost_vs_project_size.py`：

- 删掉 `MAX_READ_SLOPE_US_PER_KEY`（0.5 微秒/键）、`BEFORE_READ_POINTS` 与 `read_slope_problems()`：这条待测项的读数里再没有一个斜率会变成判词 —— 它不抛、不让那条读数是 void、不让整趟跑退出码 11。
- 新增 `read_only_points(scales)`（三档各取 min-of-N 的**那一个括号**）与 `read_only_readings(points, repeats, tracks, span)`（这条读数唯一的拼法）：三档各自的 `duration_ms_scale_*` / `keys_scale_*`、相邻两档的 `slope_us_per_key_*_to_*`、`reads_per_scale`、`tracks` / `span` / `key_axis`，以及重新立那一格都进读数。键数撞上时斜率那一格缺席并说出为什么（除零没有答案，而抛异常正是这一票要拿掉的那件事）。
- 新增 `RESTAND_CELL = "restand_on_reading"` / `RESTAND_ON_READING = "read_only_traversal_keys_touched"` 与 `restand_declaration()`（这一格的唯一一份）：它的值不是判词，是一条产品读数名 —— 产品一旦能为一条只读遍历自报"这一趟访问了几个键"，判据按那个计数重立，绝对毫秒继续只记不判。
- `read_only_command_slope()` 现在只做四件事：量三档（每档 4 个括号取最小）、对身份（与今天逐字相同的那一条）、拼读数、把三个点、两个斜率与重新立那一格打成三行 `[BENCH]` 转录。
- 编辑那一半（`EDIT_EXCESS_FRACTION` / `edit_excess_problems()` / 它的控制臂与反证臂）一个字节都没动，它照旧判。

`benchmarks/run_bench.py` 与 `benchmarks/report.py` 没有动：status 机器今天已经分得开 measured / void / invalid，这一票不需要它多知道一件事。

### 判据在哪

新模块 `tests/test_267_the_read_only_bench_item_only_records.py`（5 例，全绿）。它不起窗口、不取时间：喂进去的是点（键数 / 毫秒），读出来的是这条待测项拼读数的那一处与一次真跑的 bench runner。

1. 第一格（三档照旧各量 4 遍、斜率与毫秒都在）→ `TheScalesAreStillTranscribedTest` 两例。
   `test_each_scale_keeps_its_keys_and_its_milliseconds`：三档的 `keys_scale_*` / `duration_ms_scale_*` 与喂进去的三个点逐格相同，headline 是最大那一档的毫秒，`reads_per_scale=4`，`tracks` / `span` 照抄。`test_the_two_adjacent_slopes_are_still_written_down`：`slope_us_per_key_1x_to_2x` 与 `..._2x_to_4x` 都在，值等于判据自己从两点算出来的那条线（期望值不来自被测那一侧的 `slope_us_per_key`，由本模块自己算）。红的路：把斜率那一格拆掉、或者三档只写一行，这两条就红。
2. 第二格（整趟跑不再因为这条待测项而不 measured）→ `TheRunNoLongerRecordsThisItemAsUnmeasuredTest.test_a_run_of_the_tenfold_reading_is_measured_and_exits_zero`：一棵假 bench 树（`test_run_all_bench_machine_face.make_fake_bench` 那一棵，跑的是真的 `benchmarks/run_bench.py`），树里唯一那条待测项把这条待测项的读数拼法重放在 15038 键 127.6 ms → 30076 键 1276 ms → 60152 键 12760 ms 这组点上；判的是 runner 的判词：退出码 0、`[ITEM] status=measured invalid=-`、`[RUN] items=1 measured=1 void=0`，并且结果文件里三档的毫秒与键数、两个斜率、`restand_on_reading` 逐格在。
3. 第三格（重新立那句话是机读的）→ `TheReadingSaysWhenToReStandTest.test_the_reading_names_the_reading_it_would_be_re_stood_on`：那一格必须是一个读数名（`^[a-z][a-z0-9]*(_[a-z0-9]+)+$`，不是一句散文）、名字里带 `keys`、不带 `duration` / `_ms`（判决落在计数上，绝对毫秒只记录），并且与 `restand_declaration()` 是同一个串（一处事实一处来源）。红的路：把那格换成一句话、或者删掉，这一条就红。
4. 反证（同一组数，判据与汇总各判一次）→ `TheSameNumbersAreRecordedAndNotJudgedTest.test_a_duration_that_grows_tenfold_is_recorded_without_a_verdict`：那组"规模翻倍、时长翻十倍"的点喂进去，不抛；两个斜率逐格写出来，并断言它们**大于老那条闸的 0.5**（所以这条绿不是因为喂进去的数温和），三档的毫秒照写。它的红路就是下一节那次注入：把 0.5 那道闸塞回拼读数的那一处，5 例全红；其中跑 runner 那一例的红正是 `bench item read_only_tenfold handed back no reading: ... 76.367 us per key, over the 0.500 us/key ceiling` —— 整趟跑因此 void / 退出码 11，与"这台机器量不出来"长得一模一样，正是这一票拿掉的那个形状。

### 先红后绿

先红（`dc20f60f` 的 `benchmarks/` + 刚写下的本模块；树因此 `dirty=yes`）：

```
mise run test --no-build --pattern 'test_267*' -j 4
[INFO] tier=pattern jobs=1 (asked for 4, there are only 1 blocks to hand out, in 1 modules) pattern=test_267*.py elapsed=2.3s perf=0
[RESULT] passed 0, failed 2, errored 3, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_267_the_read_only_bench_item_only_records.TheRunNoLongerRecordsThisItemAsUnmeasuredTest.test_a_run_of_the_tenfold_reading_is_measured_and_exits_zero: [FAIL] bench item read_only_tenfold handed back no reading: read_only_tenfold raised AttributeError: module 'cost_vs_project_size' has no attribute 'read_only_readings'
[FAIL] test_267_the_read_only_bench_item_only_records.TheSameNumbersAreRecordedAndNotJudgedTest.test_a_duration_that_grows_tenfold_is_recorded_without_a_verdict: AssertionError: this item's reading path judged a slope: it raised AttributeError: module 'cost_vs_project_size' has no attribute 'read_only_readings' -- a slope is recorded now, never a verdict
[ERROR] test_267_the_read_only_bench_item_only_records.TheReadingSaysWhenToReStandTest.test_the_reading_names_the_reading_it_would_be_re_stood_on: AttributeError: module 'cost_vs_project_size' has no attribute 'read_only_readings'
[ERROR] test_267_the_read_only_bench_item_only_records.TheScalesAreStillTranscribedTest.test_each_scale_keeps_its_keys_and_its_milliseconds: AttributeError: module 'cost_vs_project_size' has no attribute 'read_only_readings'
[ERROR] test_267_the_read_only_bench_item_only_records.TheScalesAreStillTranscribedTest.test_the_two_adjacent_slopes_are_still_written_down: AttributeError: module 'cost_vs_project_size' has no attribute 'read_only_readings'
counts: cases=5 passed=0 failed=2 errored=3 skipped=0 unknown=0 => not green
note: not green: failed=2, errored=3
[FAIL] tests failed (exit 1)
```

反证那一跑（把 0.5 那道闸塞回 `read_only_readings()` 的斜率那一行，同一组数、同一条命令）：

```
mise run test --no-build --pattern 'test_267*' -j 4
[INFO] tier=pattern jobs=1 (asked for 4, there are only 1 blocks to hand out, in 1 modules) pattern=test_267*.py elapsed=2.5s perf=0
[RESULT] passed 0, failed 5, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_267_the_read_only_bench_item_only_records.TheReadingSaysWhenToReStandTest.test_the_reading_names_the_reading_it_would_be_re_stood_on: AssertionError: INJECTED GATE: 1x -> 2x costs 2.740 us per key, over the 0.500 us/key ceiling
[FAIL] test_267_the_read_only_bench_item_only_records.TheRunNoLongerRecordsThisItemAsUnmeasuredTest.test_a_run_of_the_tenfold_reading_is_measured_and_exits_zero: [FAIL] bench item read_only_tenfold handed back no reading: read_only_tenfold raised AssertionError: INJECTED GATE: 1x -> 2x costs 76.367 us per key, over the 0.500 us/key ceiling
[FAIL] test_267_the_read_only_bench_item_only_records.TheSameNumbersAreRecordedAndNotJudgedTest.test_a_duration_that_grows_tenfold_is_recorded_without_a_verdict: AssertionError: this item's reading path judged a slope: it raised AssertionError: INJECTED GATE: 1x -> 2x costs 76.367 us per key, over the 0.500 us/key ceiling -- a slope is recorded now, never a verdict
[FAIL] test_267_the_read_only_bench_item_only_records.TheScalesAreStillTranscribedTest.test_each_scale_keeps_its_keys_and_its_milliseconds: AssertionError: INJECTED GATE: 1x -> 2x costs 2.740 us per key, over the 0.500 us/key ceiling
[FAIL] test_267_the_read_only_bench_item_only_records.TheScalesAreStillTranscribedTest.test_the_two_adjacent_slopes_are_still_written_down: AssertionError: INJECTED GATE: 1x -> 2x costs 2.740 us per key, over the 0.500 us/key ceiling
counts: cases=5 passed=0 failed=5 errored=0 skipped=0 unknown=0 => not green
note: not green: failed=5
[FAIL] tests failed (exit 1)
```

注入撤掉之后（代码提交 `e92dbdea`，`dirty=no`）：

```
mise run test --no-build --pattern 'test_267*' -j 4
[INFO] tier=pattern jobs=1 (asked for 4, there are only 1 blocks to hand out, in 1 modules) pattern=test_267*.py elapsed=2.7s perf=0
[RESULT] passed 5, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T103211Z-pattern-j4 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p01@e92dbdea D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p01\build\mmdm.exe (dirty=no, branch=p01-bench-item, exe-sha256=a1cb5c8fee83c82a01c397a4af39f23b8fb667f6e3f3454577a529cb1b4fc9d0, cpus=14, stale=no)
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

既有判据的窄跑（同一棵树上一次跑，取与本票相邻的那几族；输出长，pattern 与判词行照抄）：

```
mise run test --no-build --pattern 'test_140*|test_scratch_files_have_one_root*|test_no_machine_local_paths_in_tests*|test_109*|test_179*|test_run_all_bench_machine_face*|test_run_all_tiers*|test_267*' -j 4
[INFO] tier=pattern jobs=4 pattern=test_140*.py|...|test_267*.py elapsed=76.2s perf=0
[RESULT] passed 60, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T103145Z-pattern-j4 pattern ...@e92dbdea ... (dirty=no, branch=p01-bench-item, ...)
counts: cases=60 passed=60 failed=0 errored=0 skipped=0 unknown=0 => green
```

整档快档没有跑：那是收尾那一步（调度者做）。

### 两趟 bench（同一天连跑，同一个提交 `e92dbdea`）

两跑的判词行与三档的斜率 / 毫秒（读数文件在 `build/bench-results/`）：

```
第一跑（墙钟 234s）
[INFO] 13 item(s), 13 measured, 0 void, 0 invalid, elapsed 224.439s
[FILE] build/bench-results/20261028T102416Z-bench.txt
[READING] item=read_only_command_slope key=duration_ms_scale_1x value=29
[READING] item=read_only_command_slope key=duration_ms_scale_2x value=31
[READING] item=read_only_command_slope key=duration_ms_scale_4x value=33
[READING] item=read_only_command_slope key=keys_scale_1x value=15038
[READING] item=read_only_command_slope key=keys_scale_2x value=30076
[READING] item=read_only_command_slope key=keys_scale_4x value=60152
[READING] item=read_only_command_slope key=reads_per_scale value=4
[READING] item=read_only_command_slope key=slope_us_per_key_1x_to_2x value=0.132996
[READING] item=read_only_command_slope key=slope_us_per_key_2x_to_4x value=0.066498
[READING] item=read_only_command_slope key=restand_on_reading value=read_only_traversal_keys_touched
[ITEM] item=read_only_command_slope ... status=measured ... invalid=-
退出码 0（[OK] bench）

第二跑（墙钟 329s）
[INFO] 13 item(s), 13 measured, 0 void, 0 invalid, elapsed 317.684s
[FILE] build/bench-results/20261028T102950Z-bench.txt
[READING] item=read_only_command_slope key=duration_ms_scale_1x value=29
[READING] item=read_only_command_slope key=duration_ms_scale_2x value=31
[READING] item=read_only_command_slope key=duration_ms_scale_4x value=32
[READING] item=read_only_command_slope key=keys_scale_1x value=15038
[READING] item=read_only_command_slope key=keys_scale_2x value=30076
[READING] item=read_only_command_slope key=keys_scale_4x value=60152
[READING] item=read_only_command_slope key=reads_per_scale value=4
[READING] item=read_only_command_slope key=slope_us_per_key_1x_to_2x value=0.132996
[READING] item=read_only_command_slope key=slope_us_per_key_2x_to_4x value=0.033249
[READING] item=read_only_command_slope key=restand_on_reading value=read_only_traversal_keys_touched
[ITEM] item=read_only_command_slope ... status=measured ... invalid=-
退出码 0（[OK] bench）
```

编辑那一半在两跑里都照旧判并且绿（`edit_excess_over_digest_growth` 也是 `status=measured`，它的 `digest_growth_ms` / `allowed_excess_growth_ms` 两格照写）。

### 判不了什么

- "这条待测项真的在真窗口上各量了 4 次"由那两趟 bench 的转录行回答（`reads_per_scale=4` 是它自己报的，本模块判的是"读数拼法说 4"与"同一组点交给 runner 仍然 measured"）：本模块不起窗口，它判的那一处不量墙钟。
- 斜率今天低（0.13 / 0.03–0.07 微秒/键）**不是**"产品这条路上没问题"的结论：这一票删的是一条判据，不是产品的一条路。将来它涨回去，这份读数也不再红 —— 那正是这张票的取舍，重新立的条件写在 `restand_on_reading` 那一格里，由产品那条计数读数兑现。
- 三档键数撞上时（`key_axis` 那一格会说）斜率那一格缺席：这一格今天没有判据看着，样本生成器 `scale_motion.build_scales` 自己保证三档键数不同并判共享帧域；本模块只断言正常读数里那一格在、值是两点之间那条线。

### 越界与跨票

- `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 在合并时由调度者补上：本模块判的是读数机器（这条待测项的读数拼法 + runner 的 status 机器），按纪律它属于自检档，所以 `# SELF-TEST-MODULE:` 标记与那张表的登记在同一个提交里一起落下（两向对账由 `self_test_registry_problems()` 当场验过）。它因此不再进快档，跑 `--tier self-test --pattern 'test_267*'`。
- `--pattern test_267` 会被归一成 `test_267.py`、一个用例都收不到（`tier=pattern jobs=1 ... in 0 modules`、`counts: cases=0 ... => green` —— 一次假装绿的跑）；本票的三次跑用的是 `--pattern 'test_267*'`。
- `benchmarks/cost_vs_project_size.py` 里 `measure_family()` 的 docstring 原来写"三个只读括号 + 两个编辑括号"（今天两处都是 4），顺手改成按 `READ_REPEATS` / `EDIT_REPEATS` 说，同一个提交。
