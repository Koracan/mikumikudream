# 13: 物理不再收一份场景

**What to build:** `PhysicsStepper` 那一族（`core/physics_stepper.h` 与 `src/physics/bullet_physics_stepper*`）今天每一格都收 `Scene &`（18 + 18 + 13 + 12 + 11 + 5 + 3 处），读的是刚体、关节、静态变换、姿态与物理档。改成显式收那几样：资产只读表（`const ModelAsset *` 的序列，按模型下标对齐）、静态变换序列、`PoseSet &`、物理档。它不再认识 `Scene`，于是会话的地基才有得换。

**Blocked by:** 12

**Status:** resolved

- [x] `core/physics_stepper.h` 与 `src/physics/**` 里 `Scene` 零命中（`grep -rn "Scene" src/physics src/core/physics_stepper.h`）
- [x] 物理读的每一样都是显式参数：刚体/关节来自资产，静态变换与姿态来自那两条序列，重力来自物理档
- [x] 物理那一侧`for_each`/`at`/只读表之外不新增容器拷贝
- [x] 快照两条（`capture_world_snapshot`/`restore_world_snapshot`）仍只写回姿态与它自己的状态
- [x] `mise run build` 绿、`mise run test --tier fast` 绿；判据被动到的逐条列出（改了什么、为什么那不是放松）

## Comments

顺序（领队）：本票是"换会话地基"三段里的第一段，三段各自一次合并：13 物理 → 14 求值 → 02 会话。不要在同一刀里换两段。

## Comments

落地：`5a0b939a`（`mig/core`，20 文件 +399/−316）。物理侧只收一张按模型下标对齐的 `PhysicsModelSource{asset, motion, transform}` 表加姿态表；表只有一个构造点 `src/core/physics_model_sources.h`。世界不再存 `built_on`/`posed_from`，快照收 `const PoseSet &`，恢复两条把 `Scene` 整格删掉。行为逐字节不变由 149 行物理探针产物 `diff` 为空证明（骨矩阵 sha 逐帧相同）。欠一条：表里那一格 `const MotionValue *` 供判词 `the_key_before` 使用，票 05 把判词换成两把键比一次之后应当从表里删掉。
