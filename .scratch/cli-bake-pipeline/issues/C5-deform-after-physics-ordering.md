# C5: 物理後変形（`deform_after_physics`，flags `0x1000`）的两遍次序在真实 MMD 里怎么落地

> 票号说明：本票是票 19 归类出来的"骨骼标志位一族"缺口的第二项（第一项是票 15 的
> `movable`/`rotateable`）。tech lead 在本轮资源准备里给的编号是 **C5**，所以文件名用 `C5-`。

**What to build:** 先用真实 MMD 数据判定"开了 `物理後変形` 的骨在两遍求值里到底怎么算"，
再决定 `src/eval/skeleton_evaluator.cpp` 的 `after_physics` 那一遍要不要改。

**Blocked by:** 无（样机与配置已就绪；判决需要真实 MMD 数据，数据在仓库外）

**Status:** ready-for-agent（★ **资源已就绪、等真值**；★ **写侧不需要任何扩展**）

---

## 1. 现状（源码位置 + 实测）

* 读侧早就读了：`src/io/pmx_reader.cpp:225` 把 flags 的 `0x1000` 读成 `Bone::deform_after_physics`
  （nanoem 的 bitfield 第 12 位 = `is_affected_by_physics_simulation`，与 `pmx_file.h:49` 的
  `kDeformAfterPhysics = 0x1000` 同一格）。
* **写侧也能表达**：`src/io/pmx_file.cpp` 的 `put_bone` **无条件**把 flags 写成 u16，
  没有 per-flag 分支 ⇒ 造这份样机**不需要扩展写侧**（本轮的实测结论）。
* 求值侧的实现（我们）：`src/eval/skeleton_evaluator.cpp:302-318` 的 `evaluate_pass(bool after)`：
  第一遍只算 `after_physics == false` 的骨，物理之后那一遍只算 `after_physics == true` 的骨；
  两遍各自 `update_all_globals()`。头文件 `skeleton_evaluator.h:11-14` 的语义来源是 saba 的
  `MMDModel.cpp:156-170`（`UpdateNodeAnimation(false)` → 物理 → `UpdateNodeAnimation(true)`）。
* **为什么以前验不了**：`hutao.pmx` 里 **0 根**骨带这个标记（`mmdm inspect` 数的），
  8 份旧样机也一根都没有 ⇒ 仓库里**没有任何样本能比"两遍次序"**。

## 2. 新资产（★ 资源已就绪）

| 文件 | 形状 | 判什么 |
|---|---|---|
| `assets/fixtures/deform-after-physics.pmx` | `物理親あり`+`下游あり`（父骨**开** `0x1000`）与 `物理親なし`+`下游なし`（**不开**），两对**除那一个位以外逐字段相同**；两根父骨各被一个**模式 2**（物理演算 + ボーン位置合わせ）的刚体驱动；一根静态地面刚体；24 个顶点蒙在这四根骨上 | 两对骨的**世界矩阵逐帧差** |
| `assets/fixtures/deform-after-physics.vmd` | 两根父骨**逐帧** +0.04 X（0..1.2）；两根下游骨**逐帧**绕 Z 2°（0..60°） | 同上 |

* **为什么用模式 2 而不是模式 1**：模式 2 每帧都要拿**骨骼的姿态**去对齐刚体，
  而"物理後変形"正是在**第一遍**里不算这根骨自己的局部变换 ⇒ 两遍次序的差别必然从这条对齐路径上漏出来。
  模式 1 只把物理结果写回骨（`recompute_local` 会因 `has_physics_world` 直接返回），
  两遍次序对它的**最终**输出没有可见影响。
* **内部负控**：`物理親なし`/`下游なし` 与另一对只差 `0x1000`（用例 `test_c3c5_collect_assets.py`
  断言 `flags` 只差这一个位、刚体都是一样的模式/质量/位置、动作同号）⇒ 差值只能归因于这个标记。
* 生成器里的定义：`src/fixtures/fixture_specs.cpp` 的 `make_deform_after_physics()`
  （带 ≥1 形态 + `表情` 表示枠；manifest 里 `serves = "C5"`）。
* **采集配置（可直接用）**：`.dsh/ground/collect/deform-after-physics/mmd_oracle_collect.config.json`
  （帧 0..30、`bones="all"`、`vertices="all"`，24 顶点 × 31 帧 = 744 行）。
  ★ **采集时必须确认菜单里的「物理演算」是开的**。步骤见 `.dsh/ground/collect/README.md` §3.5。

## 3. 我们这一侧的预期（实测，stable profile / 2 子步，用于对账）

| 骨 | 世界 x @帧 0 / 5 / 30 |
|---|---|
| `物理親なし`（无标记） | 0 → 0.2 → **1.2**（跟着动画走） |
| `物理親あり`（有标记） | 0 → 0 → **0**（全程停在静置位姿） |

* 两对的最大旋转差 **37.30°**、最大平移差 **1.74 / 1.82** ⇒ 差别**很大**，骨骼级真值就能判。
* 我们这边的机制是：第一遍不算带标记的骨 ⇒ `publish_pose` 发布出去的是它的**静置**世界矩阵
  ⇒ 模式 2 的对齐目标一直是静置位姿 ⇒ 它永远不动。
* **三种可能的真值形状**：
  1. 真值里标记生效（两对**成对地**不同）⇒ 我们与 MMD 同向，再比数值细节；
  2. 真值里两对**完全一致**（标记不改变这两遍的输出）⇒ 说明 MMD 在这条路径上不这么用它
     （或者模式 2 的对齐不看第一遍的姿态），我们要重新定这条语义；
  3. 真值里只有一半对得上（例如父骨不同、下游骨相同）⇒ 两遍次序的作用点与我们想的不一样。

## 4. 验收思路

1. 采（或拿到）`.dsh/ground/collect/deform-after-physics/out/{oracle.jsonl,oracle.vertices.jsonl}`；
2. 我们这一侧用**同一模型 + 同一动作 + 同一帧范围**、**同一 profile 名与子步数**跑
   `dump_bones --profile profiles/stable.json --substeps 2`（子步数不可复合，见 profile 的 notes）；
3. 判据先落在**可判定的性质**上：`(物理親あり, 物理親なし)` 的逐帧世界矩阵是否成对地不同、
   `下游あり/下游なし` 是否跟着不同；同样的性质在我们这一侧是不是也成立。先量基线再定阈值。
4. 若结论是"我们要改"：改的落点在 `evaluate_pass` / `recompute_local` 的 `has_physics_world` 早退，
   而且要同时保住票 11 的帧相位契约（帧 k 的产物包含帧 k 自己的子步）与幂等性。

## 5. 未证项（必须记账）

* ★ **`deform-after-physics.pmx` 未经真实 MMD 载入验证**（我们这一侧只有独立解析器 + 自己的读侧都接受；
  plan §20 的教训：多个独立实现都接受 ≠ 目标实现接受）。采集前**必须**先在真实 MMD 里载入一次。
* "两遍次序的差别只在'第一遍的世界矩阵被谁消费'时可见"这条**机制解释是我们读代码得到的**，
  它对不对要由这份数据判；本轮**没有改 `src/eval/**` 的任何行为**。
* 我们没有扫过"哪些下游消费者会看到第一遍的姿态"（模式 0 刚体、IK 链、付与——本轮只把模式 2 这条
  最可能漏出差别的路径做成了样机）。若真值显示差别在别处，C5 要补样机。
* 写侧不需要扩展这件事有**实测支撑**（`put_bone` 无条件写 flags），但仍然属于"我们的写侧自证"，
  真正的裁决者还是 MMD 载入。
