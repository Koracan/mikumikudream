# 05: 链在每一帧都解算

**What to build:** 一条控制器链在"这条控制器轨有值"的每一帧解算，值在首键之前与末键之后按常量外推（与 PMX IK 骨的位置同义）；开关是唯一的闸，逐帧记录保持到下一条。`ik_chains` 的 `driven` 只在这一帧真的解算时为真；每条控制器链报 solved / outcome / residual / requested_distance，够不到时读数给出"离作者目标还差多远"。没有控制器轨的链不解算，画面与今天一样。`ik_collapse` 这一票起暂时具名拒绝，理由写"折叠已是烘焙的一步"，下一票删除它。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 目标只在第 0 帧与第 10 帧有键时，第 5 帧画面跟着解算；`driven` 只在真的解算的帧为真
- [ ] 第 10 帧写一条关，链从 10 关到 19，下一条记录（或没有记录）把它打开
- [ ] 没有控制器轨的链：`driven` 为假，姿态与没有这条链时逐位相同
- [ ] 每链读数带 solved / outcome / residual / requested_distance；把目标放到够不到的地方时，requested_distance 非零
- [ ] `ik_collapse` 被调用时具名拒绝，拒绝里说折叠已是烘焙的一步
