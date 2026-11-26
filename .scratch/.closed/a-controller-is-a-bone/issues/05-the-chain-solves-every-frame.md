# 05: 链在每一帧都解算

**What to build:** 一条控制器链在"这条控制器轨有值"的每一帧解算，值在首键之前与末键之后按常量外推（与 PMX IK 骨的位置同义）；开关是唯一的闸，逐帧记录保持到下一条。`ik_chains` 的 `driven` 只在这一帧真的解算时为真；每条控制器链报 solved / outcome / residual / requested_distance，够不到时读数给出"离作者目标还差多远"。没有控制器轨的链不解算，画面与今天一样。`ik_collapse` 这一票起暂时具名拒绝，理由写"折叠已是烘焙的一步"，下一票删除它。

**Blocked by:** None (can start immediately)

**Status:** done (605bc4cc)

- [x] 目标只在第 0 帧与第 10 帧有键时，第 5 帧画面跟着解算；`driven` 只在真的解算的帧为真
- [x] 第 10 帧写一条关，链从 10 关到 19，下一条记录（或没有记录）把它打开
- [x] 没有控制器轨的链：`driven` 为假，姿态与没有这条链时逐位相同
- [x] 每链读数带 solved / outcome / residual / requested_distance；把目标放到够不到的地方时，requested_distance 非零
- [x] `ik_collapse` 被调用时具名拒绝，拒绝里说折叠已是烘焙的一步

## Comments

605bc4cc 落地（合并提交 b27b6def），fast 档 549/549。控制器半成了求值的一步：`SkeletonEvaluator::solve_controller_half` 在 `evaluate()` 末尾跑，烘焙的 `evaluate_range` 与预览的 `derived_store().pose_at` 走同一段，物理写回之后那一趟再跑一次同一段。

验收读数（lead 独立跑）：只有 0 与 10 有目标键时 0..11 每一帧 `driven/solved/converged`，第 5 帧的骨矩阵与无轨时不同；无控制器轨时 `driven False solved False`，0/5/10 三帧的骨矩阵 sha256 与改动前的二进制相同；够不到的目标读到 `requested_distance 64.87` 与作者写下的 `requested_goal`；第 10 帧关、第 20 帧开时 10..19 读关。

链计划有两份记忆（算子层的 `ChainPlanSlot` 与求值器 `Runtime` 里的那一份），事实仍只有 `ik_plan_chains` 一处，两份都是它的记忆而不是第二个来源。真要并成一份得把 `ChainPlanSlot` 搬进 `eval` 并改派生存储的格子记账，这一票没做。

开关轨在首条记录之前取首条记录的值（`ik_switch_at` 既有行为，未改），所以只在第 10 帧写一条"关"会让 0..9 也读关；这与"没有记录就是开"不冲突——清掉唯一那条记录后整条轨消失。
