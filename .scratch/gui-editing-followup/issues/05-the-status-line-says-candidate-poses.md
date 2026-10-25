# 05: 状态行说 candidate_poses=n，不说散文

**What to build:** 拿着候选姿态时，状态行现在挂两句散文：`this drag moved N bones`，以及 `N bones hold candidate poses that waits to be keyed: Return writes it, Esc drops it`（后者由 `AppSession::finish` 拼进 `product_summary`）。要改成：状态行只说**机器可读的那几格**，其中新增一格 `candidate_poses=<整数>`（此刻有几根骨握着候选，没有候选就是 `0`）；那两句散文从状态行里退场。

**Status:** ready-for-agent

- [ ] 会话状态多一格 `candidate_poses`（整数；没有候选是 0，不分单复数、不拼句子）
- [ ] 状态行的那几格从四个变五个（`undo_depth` / `undo_cursor` / `physics` / `preview` / `candidate_poses`），顺序固定、每次只印这几格
- [ ] 拖一根骨但还没回车：状态行里 `candidate_poses=1`；拖三根：`candidate_poses=3`；回车之后（键写下去）：`candidate_poses=0`
- [ ] 那两句散文不再出现在状态行里（判据读整条状态行，逐句断言它们不在了）
- [ ] 状态行之外的那两处（动作结果的 `product_summary`、日志行）里也不许再拼候选那句散文；`this drag moved N bones` 那句留着，但不进状态行
- [ ] 抬起来、拒掉（物理骨 / IK 链头 / 没选中）的每一次，`candidate_poses` 都回到它该有的数
- [ ] ADR-0051 加修订（状态行说哪几格）、索引摘要一句、词汇表的状态行那一条跟着改

## Comments
