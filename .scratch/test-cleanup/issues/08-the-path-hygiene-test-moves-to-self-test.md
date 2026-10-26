# 08: 把测试机器主题的路径卫生模块移到自检档

**What to build:** `tests/test_no_machine_local_paths_in_tests.py` 判的是测试自己怎么写路径，主题是测试机器。把它从快档移到自检档：在 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 里登记并写理由，模块头加 `# SELF-TEST-MODULE:` 行。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc08`（branch `test-cleanup/08-tier-move`）
**Files:** `tests/run_all_collect.py`、`tests/test_no_machine_local_paths_in_tests.py`。
**Depends on:** 无

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --tier self-test --pattern 'test_no_machine*|test_run_all_tiers*' -j 2` 绿。
- [ ] 注册表测试（`test_run_all_tiers`）仍绿，且该模块不再被快档收集。
- [ ] 只改上述文件；判据本体不动。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
