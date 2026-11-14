# 14: 求值不再收一份场景

**What to build:** `SkeletonEvaluator` 与收 `Scene &` 的那些算子（`src/eval` 里 19 处、`src/session` 里十余处调用点）改成逐调用件：骨架（`const ModelAsset &`）、动作值（`const MotionValue &`）、静态变换、约束图文本、`PoseSet &`。求值那一半不再认识 `Scene`。

**Blocked by:** 13

**Status:** resolved

- [x] `grep -rn "Scene" src/eval` 零命中（除注释里不指代类型的地方）
- [x] 求值读的每一样都是显式参数；资产按模型下标从只读表取
- [x] 同一帧的求值结果与改前逐字节相同（用现有那条"一帧的六份流"读数证明）
- [x] `mise run build` 绿、`mise run test --tier fast` 绿；判据被动到的逐条列出

## Comments

顺序（领队）：本票是"换会话地基"三段里的第二段。它做完之后，票 02 的 B1 才有得做（会话持 `EditData`、撤 `Scene`）。

## Comments

落地：`d2a6055b`（26 文件 +323/−256）与落地注 `f8ea6b53`（`mig/core`）。求值侧只收一张按模型下标对齐的 `EvaluationModelSource{asset, motion, transform}` 表（唯一构造点 `src/core/evaluation_model_sources.h`）加姿态表与帧号；`grep -rn "Scene" src/eval` 零命中。逐字节不变由同一份器械在改前/改后各编译一次跑帧 0..11 证明：一帧六份流与 `PoseSet` 逐骨水印两条产物 `diff` 为空（物理开与物理关各一对）。

留一个问号（下一段不必处理，票 05 时定）：`PhysicsModelSource` 与 `EvaluationModelSource` 是两张形状相同的三格表。没有合的理由是物理那一格的 `motion` 已定在票 05 跟着判词一起删，而求值永久要它；若票 05 之后两者仍是同形，合并方向是 `src/core` 一张中性名行加一个构造点。
