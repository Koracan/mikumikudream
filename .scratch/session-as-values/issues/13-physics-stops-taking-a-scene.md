# 13: 物理不再收一份场景

**What to build:** `PhysicsStepper` 那一族（`core/physics_stepper.h` 与 `src/physics/bullet_physics_stepper*`）今天每一格都收 `Scene &`（18 + 18 + 13 + 12 + 11 + 5 + 3 处），读的是刚体、关节、静态变换、姿态与物理档。改成显式收那几样：资产只读表（`const ModelAsset *` 的序列，按模型下标对齐）、静态变换序列、`PoseSet &`、物理档。它不再认识 `Scene`，于是会话的地基才有得换。

**Blocked by:** 12

**Status:** ready-for-agent

- [ ] `core/physics_stepper.h` 与 `src/physics/**` 里 `Scene` 零命中（`grep -rn "Scene" src/physics src/core/physics_stepper.h`）
- [ ] 物理读的每一样都是显式参数：刚体/关节来自资产，静态变换与姿态来自那两条序列，重力来自物理档
- [ ] 物理那一侧`for_each`/`at`/只读表之外不新增容器拷贝
- [ ] 快照两条（`capture_world_snapshot`/`restore_world_snapshot`）仍只写回姿态与它自己的状态
- [ ] `mise run build` 绿、`mise run test --tier fast` 绿；判据被动到的逐条列出（改了什么、为什么那不是放松）

## Comments

顺序（领队）：本票是"换会话地基"三段里的第一段，三段各自一次合并：13 物理 → 14 求值 → 02 会话。不要在同一刀里换两段。
