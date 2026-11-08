# 14: 求值不再收一份场景

**What to build:** `SkeletonEvaluator` 与收 `Scene &` 的那些算子（`src/eval` 里 19 处、`src/session` 里十余处调用点）改成逐调用件：骨架（`const ModelAsset &`）、动作值（`const MotionValue &`）、静态变换、约束图文本、`PoseSet &`。求值那一半不再认识 `Scene`。

**Blocked by:** 13

**Status:** ready-for-agent

- [ ] `grep -rn "Scene" src/eval` 零命中（除注释里不指代类型的地方）
- [ ] 求值读的每一样都是显式参数；资产按模型下标从只读表取
- [ ] 同一帧的求值结果与改前逐字节相同（用现有那条"一帧的六份流"读数证明）
- [ ] `mise run build` 绿、`mise run test --tier fast` 绿；判据被动到的逐条列出

## Comments

顺序（领队）：本票是"换会话地基"三段里的第二段。它做完之后，票 02 的 B1 才有得做（会话持 `EditData`、撤 `Scene`）。
