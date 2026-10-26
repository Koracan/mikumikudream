# 08: 把测试机器主题的路径卫生模块移到自检档

**What to build:** `tests/test_no_machine_local_paths_in_tests.py` 判的是测试自己怎么写路径，主题是测试机器。把它从快档移到自检档：在 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 里登记并写理由，模块头加 `# SELF-TEST-MODULE:` 行。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc08`（branch `test-cleanup/08-tier-move`）
**Files:** `tests/run_all_collect.py`、`tests/test_no_machine_local_paths_in_tests.py`。
**Depends on:** 无

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --tier self-test --pattern 'test_no_machine*|test_run_all_tiers*' -j 2` 绿。
- [x] 注册表测试（`test_run_all_tiers`）仍绿，且该模块不再被快档收集。
- [x] 只改上述文件；判据本体不动。
- [x] 提交到分支，回报 branch + sha + 原始读数。

## Readings

改了什么：

- `tests/run_all_collect.py`：`SELF_TEST_ONLY` 里加一条 `test_no_machine_local_paths_in_tests`，理由写明它判的是测试机器（判据怎么拼路径），不是产品。
- `tests/test_no_machine_local_paths_in_tests.py`：头部加一行 `# SELF-TEST-MODULE: tests/*.py -- ...`。
- 判据本体（`module_offenders` 与那一条用例）一字未动，没有新字符串判据、没有新开关。

删了什么覆盖：无。这一票只换档，判据与断言全留；覆盖从快档整体搬到自检档，触发条件仍是「测试模块里出现用机器本地绝对路径拼路径」。

档位账（同一天、同一棵树，只换这两个文件的 HEAD 版与改后版对比 `--list`）：

| 档 | 改前（HEAD 版） | 改后 |
|---|---|---|
| 快档 | 1722 cases / 242 modules | 1721 cases / 241 modules |
| 自检档 | 325 cases / 29 modules | 326 cases / 30 modules |

改后 `--list --tier fast` 里该模块只出现在「30 more modules belong to the self-test tier (not collected this time)」那一行，名下 0 条用例被收集；`--list --tier self-test` 里收集到 `test_no_machine_local_paths_in_tests.NoMachineLocalPathInATestModuleTest.test_no_test_module_builds_a_path_out_of_a_machine_local_absolute_path`。

原始绿读数（改前，`mise run build` 之后）：

```
[INFO] tier=pattern jobs=2 pattern=test_no_machine*.py|test_run_all_tiers*.py elapsed=30.9s perf=0
[RESULT] passed 12, failed 0, errored 0, skipped 0, unknown 0
#20261026T133555Z-pattern-j2 pattern ...@7392e4b7 (dirty=no, branch=test-cleanup/08-tier-move, stale=no)
counts: cases=12 passed=12 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

改后绿读数（票的验收命令原样）：

```
[INFO] tier=pattern jobs=2 pattern=test_no_machine*.py|test_run_all_tiers*.py elapsed=25.3s perf=0
[RESULT] passed 12, failed 0, errored 0, skipped 0, unknown 0
counts: cases=12 passed=12 failed=0 errored=0 skipped=0 unknown=0 => green
```
`build/test-results/20261026T133656Z-pattern-j2.txt`（改后第一次）、`build/test-results/20261026T133914Z-pattern-j2.txt`（两次注入还原之后又跑一遍）。

读了 `SELF_TEST_ONLY` 的邻居模块也补跑过（`test_140*` / `test_scratch_files*` / `test_158*`）：`passed 26, failed 0`，`build/test-results/20261026T133945Z-pattern-j2.txt`。

红读数（反证在副本上做，做完按 sha256 还原；产品源码与判据本体未动，日志留在 `build/tc08-inj/`）：

1. 把 `SELF_TEST_ONLY` 里这一条从副本删掉（模块头仍带标记）-> `build/tc08-inj/red-a.log`，exit 3：
   ```
   [FAIL] the registry is broken: test_no_machine_local_paths_in_tests: its source carries the SELF-TEST-MODULE: marker but the registry does not name it (a self-test module that is not registered would silently land in the fast tier)
   [FAIL] tests failed (exit 2)
   ```
   判什么：注册表与标记两向一致；期望：注册表点名它；实际：注册表沉默（模块会悄悄落回快档）。
2. 把模块头那行标记从副本删掉（注册表仍点名）-> `build/tc08-inj/red-b.log`，exit 3：
   ```
   [FAIL] the registry is broken: test_no_machine_local_paths_in_tests: the registry names it but its source carries no SELF-TEST-MODULE: marker (the marker is what makes it self-declare; without it the registry entry rots silently)
   [FAIL] tests failed (exit 2)
   ```
   判什么：标记是自报的那一半；期望：源码带标记；实际：没有标记，档位就成了注册表里的一条死记录。

还原：两份副本都按 sha256 与备份比对相等（`run_all_collect.py` 2eabf5b16ae45761…，`test_no_machine_local_paths_in_tests.py` 与备份一致），还原后又跑了一次验收命令，见上（12/12 绿）。

重新立的条件：若这条路径卫生规则改成产品面（例如产品自己声明测试目录的拼法），或注册表的「标记与条目」两向判据被换掉，这张票的移档依据要重判。

