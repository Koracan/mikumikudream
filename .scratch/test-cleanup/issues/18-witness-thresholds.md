# 18: 读 C++ 见证里的几何阈值（test_160 / test_194）

**What to build:** `audit-03-remaining.md` §11 说 test_160 / test_194 的几何阈值藏在 `tests/*.cpp` 见证里。读那两份见证，判断阈值是不是"今天实现量出来的"；是就改成同跑两臂之差或规范界，并在 Python 侧能红；不是就写清为什么是产品目标。

**Status:** ready-for-agent
**Type:** research + fix
**Worktree:** `.dsh/wt/tc18`（branch `test-cleanup/18-witness-thresholds`）
**Files:** `tests/test_160*`、`tests/test_194*` 及它们用的 `tests/*.cpp` 见证。其它文件禁止改。
**Depends on:** 无

- 只碰这两个模块与它们的见证；不动别的 C++ 见证。
- 若阈值是实测值：改成规范 / 相对关系；跑对应模块并给产品级反证。
- 若阈值是规范或产品目标：在票里写清依据，不改。

**Acceptance:**
- [ ] 结论与证据写进票；改了就 `mise run build` 后对应 pattern 绿，并有反证。
- [ ] 只改上述文件；提交并回报 branch + sha。
