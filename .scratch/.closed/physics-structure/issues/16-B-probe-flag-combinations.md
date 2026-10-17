# T16 [B] 探针的 flag 组合：`--motion` 与 `--synthetic`（以及 `--model`）同时给

**类：** B（会把某一类输入的 rc 从 0 改成非 0，或至少多一条点名 WARN —— 按选定的形态定）。
**档位：** 登记不做（第三轮之后）　**来源：** T13 的判官复核（2026-10-03）在探针的 flag 面上量到的一处「接近静默无效」。

## 症状与证据

- 探针今天允许 `--motion` 与 `--synthetic` 同时给：动作**真的被读进来**并按骨名采样到实例 0
  （`load_motion_file` → `scene.models[0].motion`），但合成场景的骨名（`make_body` 那一批）与 VMD 的键名
  多半一个都对不上 ⇒ 姿态通道发布的是静置姿态，效果上等于没给动作，而没有任何一句话说这件事。
- 同类：`--synthetic` 与 `--model` 也可以同时给（`--synthetic` 赢，`--model` 被忽略）。
- 这不是 T13 引入的：T13 之前 `--synthetic`/`--model` 就已经允许同时给；T13 只是把 `--motion` 加到了同一个面上。

## 不变量与主人

- **不变量**：一个 flag 要么被兑现，要么**点名拒绝**；不许「被读进来但一个字节都不影响结果」。
  **产生者**：探针的 flag 面（`physics_probe_flag_scope_error` + 算子内部的 flag 处理）。
  **判据**：① 同时给这三者的任意组合时，**要么**结果真的不同（动作的键真的落在某根骨上），**要么**
  一条点名的 WARN/拒绝（含「哪个 flag 没有效果、为什么」）；② 红臂 = 把那条 WARN/拒绝拿掉就红；
  ③ 已有的静默 flag 矩阵（`tests/test_29_silent_flags.py`、`tests/test_flag_scope_sinks_into_operators.py`）继续绿。
  **说法**：由 T08 的下一轮写进 ADR-0019/0022 的探针那一节。

## 验收

1. 决定形态并在回报里说明理由（拒绝 rc 用哪一族：解析/flag_scope = 2、算子期 = 1，见 ADR-0007）。
2. 判据 + 红臂（先红 → 修好 → 转绿）+ 反证三问。
3. 字节墙：若某条既有用例的 rc 或措辞变了，按 B 类三件套交（重记基线 + 逐条重锚 + 说法）。
4. `mise run test --tier full` 0 fail / 0 skip。

## 边界

归本票：`src/physics/physics_probe_operator.cpp`、`src/core/flag_scope.cpp`、`tests/test_29_silent_flags.py`、
`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/*`、别的票面。
