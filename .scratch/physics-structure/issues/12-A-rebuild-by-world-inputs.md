# T12 [A] 重建由**世界输入**决定，不由帧号决定（T09 的 S5(a) 补完）

**类：** A（不改产物字节：`--check` 必须全绿）　**状态：** 开工
**为什么单独立票：** 这是 T01 原票里唯一被判"造不出会红的反证 ⇒ 不交付"的一条（`09-t01b-remaining.md` 的 S5(a)）。本票按当时的裁决**给它一条注入缝**，让"重建看的是世界输入"这件事有真的会红的判据。

## 症状与证据（当时的判断 + 判官复核）

- 失效集是手写三件套（`cache_` / `frames_` / `world_frame_ = -1`，`src/gui/timeline.cpp:1414-1419`），只从 `refresh_after_edit` 可达；stepper 只在 `frame <= last_frame` 时重建（`src/physics/bullet_physics_stepper.cpp` 的 `begin_frame`）。
- ⇒ 对**同一帧号**换 profile/子步/重力/实例变换，world **完全无感**（今天靠"换这些 = 重建整个会话"掩盖了它）。
- 今天造不出反证的原因：生产入口集合里没有"同帧号换输入"的路。

## 要做的事

1. **让 stepper 的重建判据变成世界输入**：`ResolvedPhysicsInputs`（`src/physics/physics_inputs.h`）已经存在，把它扩成"这一次世界的水印"（例如加一个 `world_digest`/`inputs_digest`：profile 身份 + N + 重力 + 帧率 + 参与实例的身份），stepper 记住建库时那个水印；`begin_frame` 里**水印不同就重建**（帧号只是水印的一部分，不是全部）。
2. **给一条注入缝**（照 `--inject_substep` 的先例，写进 `src/physics/physics_probe_operator.cpp`）：`--inject_input_change <none|gravity|substeps|profile-identity>`，在指定帧**绕过入口**直接改一处 stepper 依赖的输入，并老是老实打一条 `[WARN]` 说"这是一条故意的注入、不在生产路径上"。
3. **判据**（`tests/test_77_physics_invariants.py`）：
   - 正控：干净那一跑在两次 `begin_frame`（同帧号、同输入）之间**不重建**（用报告里的 `world_rewound`，别去匹配散文）；
   - 会红的那一半：`--inject_input_change gravity` ⇒ **必须重建**，且重建后的轨迹与"没注入"不同（否则缝没接上）；`--inject_input_change none` 不许重建；
   - 红臂：把 `begin_frame` 的重建判据改回"只看帧号" ⇒ 上面那条当场红（原始输出）。
4. **字节安全**：默认路径一个字节都不许动（`--check` 全绿）；注入缝只在被点名时生效。

## 验收

1. 墙 `--check` 全绿（改前、改后各一次）。
2. 定向模块 0 fail + 快档 0 fail；红臂原始输出（先红 → 还原 → 转绿）。
3. `git status --porcelain` 干净；回报里点名所有被重锚的既有断言（如有）与理由。
4. `docs/` 不碰（说法走本轮收尾的 T08 第 3 部分）。

## 边界

归本票：`src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_inputs.h`、`src/physics/physics_probe_operator.cpp`、`src/physics/physics_stepper_impl.h`、`tests/test_77_physics_invariants.py`、`.scratch/physics-structure/evidence/rebuild-by-inputs.md`。
**不碰**：`docs/**`、`src/gui/**`（GUI 侧的失效三件套是 T01 的地盘，本票只做 stepper 这一半）、`assets/**`、`src/fixtures/**`。
