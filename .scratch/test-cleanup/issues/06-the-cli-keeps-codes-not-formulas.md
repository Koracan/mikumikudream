# 06: CLI 判据只留退出码、类型、具名值与标记

**What to build:** 按 `audit-03.md` §2.6 的第 5、9 条改 `tests/test_01_cli.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc06`（branch `test-cleanup/06-cli`）
**Files:** 只改 `tests/test_01_cli.py`。
**Depends on:** 无

- 删 `assertIn("dt=1/(30*%d)" % n, out)`；保留 `N=n`、`steps=90*n`、rc=0、无 `[FAIL]`。
- 删 `assertIn('JSON {"ok": true}', p.stdout)`；保留 `SCRIPT_OK` 与 rc。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_01*' -j 2` 绿。
- [ ] 删掉的两条写清：dt 没有数值读数、探针 JSON 是探针自己的格式化。
- [ ] 只改上述文件；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
