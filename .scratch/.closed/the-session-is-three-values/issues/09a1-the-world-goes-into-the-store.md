# 09a1: 世界进存储（PhysicsStepper + WorldLedger）

**What to build:** 时间线机器的第一块——世界。`PhysicsStepper` + `PhysicsWorldReadings` + `WorldLedger` 搬进算子层，作为派生存储的一格，按 `WorldKey`（start/prev/now 那几格）命键。它一落地就还掉票 05a6 的两条债：`world_diagnostics` 与 `reset_physics`。

**Blocked by:** 07b1（值里要能有一份模型，否则世界没东西可算）

**Status:** ready-for-agent

- [ ] `struct WorldSlot` 进 `DerivedStore`：自带 `bytes()`、不带 `let_it_go()`（`settle` 永远不动它——世界重建最贵）
- [ ] 账里多一行 `world`；`the_order_a_cap_drops_them()` 不动它（并在注释里说清为什么）
- [ ] `world_diagnostics`：答七格（world_builds / snapshot_restores / replayed_frames / hit / substeps / steps / elapsed_ms）
- [ ] `reset_physics`：把那一格换掉（不是置失效旗子还留着载荷）
- [ ] 器械：加一份模型 → 走一帧 → `world_diagnostics` 的七格有非零 → `reset_physics` → 下一帧重建（world_builds 加一）
- [ ] 旧树零改动

## Comments

算法在 `src/session/timeline_world.cpp`（545 行）与 `timeline_world_snapshot.cpp`（58 行）：世界回退、快照环、重放那一段是当年试出来的知识，搬；编排（先取哪一格、按什么顺序调）按新会话写。

两条 05a6 留下的约定：这两条算子住在 `ledger_family.cpp`（它俩读的/换的就是这本账的一格）；形状照它已有的 `a_ledger_reading`，形参表不用加。

## 技负责扩了一点射程（2026-11-13）

世界要动，得有**一个人站上某一帧**。今天新层里没有这样的调用：`set_frame`/`step_frame` 在票 06b，而它们正是世界前进的入口。所以这一票把 `set_frame` 与 `step_frame` 一起拿过来（`AnswerWith<View>`：写的是游标；世界的前进是缓存的变化，不进答案），票 06b 因此只剩 `pick` 与 `render_display`。

验收因此变成三段：加一份模型 → `set_frame` 走一帧（世界的账有非零）→ `reset_physics` 后下一帧重建（`world_builds` 加一）。
