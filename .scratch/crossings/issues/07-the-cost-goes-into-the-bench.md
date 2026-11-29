# 07: 把账记进 bench

**What to build:** 一条 bench 项，在真工程上端到端量 `crossings`：四臂（腕、脚、根、零转角）各自的每候选耗时，加上每帧固定成本的分项（落定、蒙皮、准备）。它替掉随旧算子删掉的 `trial_call_cost.py` 那一臂。bench 只交原始样本，统计在分析器一处，没有 FAIL。

**Blocked by:** 05, 06

**Status:** ready-for-agent

- [ ] `mise run bench <name>` 能跑出样本，样本里能分开读到四臂的每候选耗时与每帧固定成本
- [ ] 样本按 miku + 一段 lamb 动作跑，帧是采样的若干帧，不是一帧外推
- [ ] 旧算子那一臂的名字与形状不再出现在任何 bench 项里
- [ ] 读数里没有任何一条被当成判据（没有 FAIL、没有阈值判定）
