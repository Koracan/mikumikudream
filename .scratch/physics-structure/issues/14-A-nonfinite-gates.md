# T14 [A，实测若动产物则转 B] 非有限数的两道闸门 —— 写回那一端 + bake 的求值范围

**类：** A（预期不改产物字节：墙 `--check` 全绿）。**但**：若任何一道门让墙里某条产物动了，**转 B 类**，按三件套交（重记基线 + 逐条重锚 + 说法），并在回报里点名。
**档位：** 建议做　**合并理由：** 两件事是同一条不变量（"产物与报告里不出现非有限数"）的两个缺口，共用一条注入缝与一套判据家族。

## 症状与证据

**A. `end_frame` 写回姿态通道之前没有非有限闸门**（原 T03 的第二半，没交付）
- 原票把"注入 NaN 的输入必须可见"判成了两半：feasibility 那一半已交付（`aed3b82`：零容差的盒子里非有限值算越界，红臂走 `--corrupt_nan`）；**写回那一半没有**。
- 当时不交付的理由（成立，所以现在要补缝）：这一版 `--corrupt_nan` 注入的 NaN **到不了回写那一端**（实测报告字段与 warn 都是 0）⇒ 没有可达的反证就不交付（`docs/agents/test-disciplines.md` 1.1）。
- 要做的是**先造一条可达的缝**：例如把 NaN 喂进某个 **mode-1 刚体宿主的骨姿态**（那会经过 `end_frame` 的体→骨），或者喂进 `end_frame` 的输入本身。**没有可达的反证就不要交付这条判据** —— 但要如实回报"缝造不出来"的原因。

**B. bake 的求值范围没有门**
- `src/bake/bake_operator.cpp:238-272` 的求值范围没有任何有限性检查；今天唯一一处检查是 `src/physics/physics_probe_operator.cpp:728-739`（只查刚体位置、只在那一个算子）。
- 相邻的洞（原票已登记）：`max_of`（`src/physics/bullet_physics_stepper.cpp:19-22`）遇 NaN 返回**另一个**操作数；附加阻尼/摩擦的 NaN 逃过 `:717-719` 的 `!=` 与 `:755-760` 的 `==0.0f`；`physics_feasibility.cpp` 那一半已经修好（别再动它）。

## 不变量与主人

- **不变量**：产物与报告里**不出现非有限数**；非有限的输入**必须可见**（点名），不许静默通过。
  **产生者**：`end_frame` 的写回路径 + bake 的求值范围（各一道门）。
  **判据**：① 注入到达写回那一端时，报告/审计正文**点名**它，并且**不把非有限值写进姿态通道**（红臂 = 去掉闸门）；② bake 在求值范围遇到非有限值时点名，且产物里**扫描不到** `nan`/`inf`（红臂 = 去掉门）；③ 既有那条 `--corrupt_nan` 的臂继续绿（别把已修好的 feasibility 那一半弄回去）。
  **说法**：`CONTEXT.md` 的「崩坏」边界 + ADR-0021 的 T03 段（由 T08 写）。

## 验收

1. 墙 `--check`：**18 条产物 0 条不同**（今天那份基线的条数是 18，含 2026-10-03 加的 `dump/fixture-pendulum/profile=stable-defaultN`）。若动了一条 ⇒ 按 B 类走。
2. 两条判据的红臂（先红 → 还原 → 转绿，原始输出）+ 反证三问。
3. 定向模块（`test_77`、`test_05_physics`、`test_06_bake`、`test_72`/`test_73`）+ 快档 0 fail。
4. 回报里点名：缝落在哪一处、为什么**只有**它能到写回那一端；有没有**别的**路径能让非有限值进通道（如果有，如实列出来）。

## 边界

归本票：`src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_probe_operator.cpp`（只加缝）、`src/bake/bake_operator.cpp`、`src/core/physics_report.h`（若要点名）、`tests/test_77_physics_invariants.py`、`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/*`、`src/physics/physics_feasibility.cpp`（已修好的那一半）。
