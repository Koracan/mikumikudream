# 21: 收尾

**What to build:** 把这一轮收干净：一次全量整跑、与基线的读数对照、逐条核 spec 的 Out of Scope 在仓库里的现状、把删掉的判据列清楚、清掉工位树与分支。

**Blocked by:** 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20

**Status:** ready-for-agent

- [ ] `mise run test --tier full` 整跑绿（不是 fast、不是 --pattern）
- [ ] `mise run readings -- compare` 对照表：与基线逐项比，变慢的逐项给原因
- [ ] 逐条核 spec 的 Out of Scope 在仓库里的现状（哪些仍然成立、哪些已经默默变了）
- [ ] 删掉的判据清单：每条一行——它判什么、今天由什么保证（类型 / 分层 / 只写一处 / 没人保证但我们接受）。这一轮预计删掉的至少有：链接图普查、相位计数那一族、写面普查、随写挪行模型那一族里已被身份键取代的部分
- [ ] 清理：`git worktree remove --force` 每棵、`git branch -d` 每条；`git worktree list` 只剩主检出
- [ ] 旧 slug 的状态：`session-as-values` 里已 resolved 的留作记录，未完成的票在 `README.md` 的表里指向本 slug 的哪一票（已写）

## Comments

这一票不写产品代码。它存在的理由：这一轮改动面横跨内核、会话、算子、宿主与判据，没有一次全量整跑就没有「绿」这句话；而删掉的那些判据如果不列出来，半年后没人知道那块曾经有人看着、后来为什么不看了。

