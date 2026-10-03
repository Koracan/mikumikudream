# T15 [A] 概念债清理：**同一套引擎数学只有一处实现** + 原 T15 余下那几条

**类：** A（不改产物字节：墙 `--check` 必须 18 条全绿）
**档位：** 建议做　**合并理由：** 全是**字节中立**的整洁工作，同一片代码（`src/physics/*` 的数学与分支），同一条验收（墙 + 形状判据），拆开做只是多几次往返。

## 症状与证据（原 T15 里当时"只回报、没动"的那几条）

- **三份重复的引擎数学**：`src/physics/physics_feasibility.cpp:127-138`/`:56-74`/`:78-96` 与 `src/physics/bullet_physics_stepper.cpp:53-59` 各有一份欧拉分解，另有 Bullet 自带的 `btMatrixToEulerXYZ`（含转置访问）—— 同一条数学三处实现。
- **不可达分支**：`Unknown` 模式（`bullet_physics_stepper.cpp:634`）与 `Unknown` 形状（`:584`）—— 生产读侧已经拒绝它们（`src/io/pmx_reader.cpp:626-633`）。
- **死常量**：休眠阈值在 `disable_deactivation=true`（`:675-680`）时不起作用 ⇒ `body_active`（`src/physics/physics_stepper_impl.h:69`，读于 `:1187`）在所有出厂 profile 里是常量。
- **未用**：`world_built()`（`:1013`）。
- （探针那几处"死局部"在今天的文件里对不上票面行号 —— 那几个变量都在用，**别再动**；审计正文截断与那几条矛盾注释已经由 T01b 的 S6 修掉。）

## 不变量与主人

- **不变量**：同一套引擎数学只有**一处**实现；不可达的分支不许留在生产代码里当"看起来会走到"的样子。
  **产生者**：合并后的那一处实现 + 读侧的枚举。
  **判据**：① 墙（浮点等价 —— 注意 bake 的 manifest 里带 feasibility 读数，所以逐位不同墙就会红）；② 形状判据：扫描"分解欧拉的代码"只许有一处（红臂 = 在别处再写一份必须点名 `文件:行`）；③ 对每条要删的分支，**证明它不可达**（读侧的枚举清单 + 生产路径里没有它的调用者），删掉之后判据仍绿。
  **说法**：ADR-0019（"只说代码做的事"）+ 一条 ADR 修订（由 T08 写）。

## 验收

1. 墙 `--check`：18 条 0 条不同（**这是本票的核心判据**：合并数学必须逐位等价）。
2. 形状判据 + 它的红臂；每条删除的分支的"不可达"证据。
3. 若发现某条分支**可达**（那就不是死代码）⇒ **不要删**，如实回报并给出反例。
4. `mise run test --tier full` 0 fail / 0 skip。

## 边界

归本票：`src/physics/physics_feasibility.cpp`、`src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_stepper_impl.h`、`src/physics/math.h`（若合并落在这里）、`tests/test_77_physics_invariants.py`（或本票新建的模块）、`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/*`、`third_party/**`（Bullet 是 vendor，只能调用不能改）。
