# 02 修复：被物理驱动的关节链不许解体

Status: ready-for-agent
Type: task
Blocked by: 01

## 目标

让 spec.md 的验收口径成立：**每一个关节的链接两体，在整个模拟区间里都不许离开这个关节自己的限位盒**（软约束余量按 profile 写明并给理由）。

## 约束

- 修复必须解释机制，不许是「把迭代数抬到 500」这类把崩坏推后的调参；改 profile 的数值需要独立理由，而且会改掉所有既有逐位产物 ⇒ 默认不允许。
- 允许改 `src/physics/**`、`src/eval/**`、`src/core/physics_stepper.h`。
- **不许**改 `tests/**`、`assets/fixtures/**`、`src/fixtures/**`、`.scratch/**`。
- 既有的逐位承诺不能破：`--profile none` 的求值输出、`physics_selftest`、`physics_probe --synthetic` 三套自检与样机判据必须和修复前**逐位相同**，除非修复本身要求它们变——变了就要在回报里点名哪一条、为什么。
- 「物理开」的产物与「窗口里看见的」必须仍然一致（ADR-0017 的口径）。

## 验收（本票）

1. spec.md 的关节限位口径在第 0..120 帧上成立，且贴出**修前 / 修后**两次原始输出；
2. 修前红、修后绿的对照臂各一次（同一棵树、只换这一处改动）；
3. `mise run build` 绿，`tests/test_05_physics.py` / `tests/test_30_deform_after_physics_frame_order.py` / `tests/test_65_physics_in_the_window.py` 逐条绿，并贴出模块级结果；
4. 没改到的那些自检产物（`--profile none` 的 bake 产物、`physics_selftest` 的输出）与修前逐字节相同，用摘要贴出来。
