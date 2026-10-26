# 19: §8 的 207 个"留"抽读

**What to build:** `audit-03-remaining.md` §8 的 207 个模块是按形状 + 族理由给的"留"，不等于逐条读过。抽读其中 40 个（跨 A-E 五族，优先候选是"契约数 / 资产数 / 值"的），逐条按同一把尺子判；发现 §0.3 就记下来，不改测试。

**Status:** ready-for-agent
**Type:** research
**Worktree:** `.dsh/wt/tc19`（branch `test-cleanup/19-spotcheck`）
**Files:** 只写 `.scratch/test-cleanup/audit-03-spotcheck.md`。不改测试、不改产品。
**Depends on:** 无

- 输出：抽读的 40 个模块名、每条候选的原文 / 真事 / 合法改动会红在哪 / 动作；没发现就逐模块写"抽读后留"。
- 发现候选也不改代码；下一批按这份文件开票。

**Acceptance:**
- [ ] 40 个模块覆盖 A-E 五族，名单与结论齐全。
- [ ] `git status` 只显示新增的 spotcheck 文件；提交并回报 branch + sha。
