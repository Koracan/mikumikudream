# 15: PMX 的 movable / rotateable 门控未实现（我们与 saba、mmd_tools 一致地忽略）

**What to build:** 先用真实 MMD 数据判定"这两个标志位到底门控什么、我们忽略它们会不会产生可观测差异"，再决定是否实现。

**Blocked by:** 无（判决需要真实 MMD 数据，数据在仓库外）

**Status:** ready-for-agent

## 现状（源码位置 + 实测）

* 读侧把两个标志位读了进来：`src/io/pmx_reader.cpp:221-222`
  （`nanoemModelBoneIsMovable` / `nanoemModelBoneIsRotateable`）→ `src/core/scene.h:81-82` 的
  `Bone::movable` / `Bone::rotateable`。
* 它们**只**被 `inspect` 打印出来：`src/io/inspect_operator.cpp:140`（JSON 的 `flags.movable/rotateable`）。
* **`src/eval/**` 与 `src/physics/**` 没有一处读它们**（全仓 grep：只有上面这几处 +
  `bullet_physics_stepper.cpp:372-373` 里一句讲 mass 0 的注释，与这两个位无关）
  ⇒ **门控没有实现**：动画、付与/付与親、IK、物理写回都会照常移动/旋转这些骨。
* 实测（`hutao.pmx`，250 骨，用我们自己的 `mmdm inspect --format json` 数的）：
  - `movable=false` **234** 根（其中 `rotateable=true` 232 根、`rotateable=false` 2 根）；
  - `movable=true` 16 根。
  ⇒ 真资产上这不是"少数角落"，而是**绝大多数骨**：忽略它就等于对 234/250 根骨不做门控。

## 与参考实现一致 vs 与 MMD 一致

* **saba**：`saba/src/Saba/**` 里 `movable`/`rotateable` **一次都没出现**（grep 0 命中；
  只有 vendored 的 imgui/json/sol2/spdlog 里恰好有同名词）⇒ saba 也完全忽略。
* **mmd_tools**：它**读**这两个位，但只映射成 Blender 的**编辑器锁**，不参与求值：
  - `mmd_tools/core/pmx/importer.py:424-427`：
    `if not pmx_bone.isRotatable: b_bone.lock_rotation = [True,True,True]`、
    `if not pmx_bone.isMovable: b_bone.lock_location = [True,True,True]`；
  - `mmd_tools/core/pmx/exporter.py:476-477`：反过来从 `lock_location`/`lock_rotation` 导出这两个位；
  - `mmd_tools/core/pmx/exporter.py:491` 只在"连不连接"的判断上用了一次 `not pmx_bone.isMovable`。
* 所以我们的行为是"**与参考实现一致**"：两份独立实现都不拿它当求值门控。
  但**参考实现一致 ≠ 与 MMD 一致**：PMX 把这两个位定义为"该骨可被移动 / 可被旋转"
  （`isMovable = (flags & 0x0004)`、`isRotatable = (flags & 0x0002)`，
  `mmd_tools/core/pmx/__init__.py:996-997`）。它到底只是**编辑器里禁止用户拖动**，
  还是**连动画/物理/IK 都不许动它**，我们**没有证据**。

## 验收思路（判决权在真实 MMD 数据）

真数据在**仓库外**：`.dsh/ground/oracle/oracle.jsonl`（真实 MMD v9.32 x64 + MMDBridge 1.2.4；
`hutao.pmx` sha256 `bdb8fffde42f7527a72f31d670aed8245092a9991a78530a9104599e2a6b104f`、
`tok.vmd` sha256 `7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184`；
0..120 @30fps，250 骨 × 121 帧；provenance 在 `.dsh/ground/oracle/provenance.json`）。
**第三方模型资产只能放仓库外**（ADR-0005）。

判定的关键点：**找一根 `movable=false` 的骨，它在真实 MMD 里被动作/物理/IK 真的动了**
（hutao 有 234 根候选，不用碰运气）：

1. 用 `mmdm inspect` 列出 `movable=false` 的骨，并标出它们里哪些有 VMD 轨道、哪些被物理驱动、
   哪些是 IK 链上的 link（`inspect` 的文本模式逐骨打了 `ik=yes/no`、`append_parent` 等）。
2. 在真数据里看这些骨的逐帧世界矩阵**是否随帧变化**：
   - 若真实 MMD 里**也**动了 ⇒ 这两个位**不**是求值门控（与 saba / mmd_tools 的忽略一致），
     本票直接结案，写成"**有真数据支持的行为**"；
   - 若真实 MMD 里**不动**（而我们动了）⇒ 门控是真的；偏差量 = 我们与真数据的差，
     再决定在哪一层实现（动画通道？付与？IK link？物理写回？）—— 注意一层改错会同时动 234 根骨。
3. 我们这边的读数用**同一模型 + 同一动作 + 同一帧范围**跑 `dump_bones`（物理开 / 关各一次）即可对比。
4. 纪律：判据落在"**逐帧是否变化**"这类可判定的性质上；**不许**为了让哪边变绿而放宽阈值或挑帧。

## 备注（为什么先记账、不直接照 MMD 实现）

* 这是一条"**已知可能与 MMD 不同、但两份参考实现都这么做**"的缺口。在没有真数据之前，
  照规范原文去实现等于**猜测**，而且会一次性改变 234/250 根骨的行为 —— 风险与证据严重不匹配。
* 本票**只记账**：不改 `src/eval/**` / `src/physics/**` 的任何行为。

## Comments

### 2026-09-28 · 边界澄清（分支 `prep-next-collection`，commit `e335674`）

* 本轮为了"下一轮真值采集"补了一批样机，其中 **`物理後変形`（`deform_after_physics`，PMX flags `0x1000`）**
  那一份**不属于本票**（本票是 `movable`/`rotateable` 门控），它落在**新开的票 C5**：
  `.scratch/cli-bake-pipeline/issues/C5-deform-after-physics-ordering.md`。
  两者都在"PMX 骨骼标志位"这一族里，很容易混，所以在这里指一下。
* **本票仍然没有资产**（如实记账）：`movable=false` 有 234 根候选（`hutao.pmx`），
  所以本票**不需要新样机**就能判 —— 它要的只是"逐帧是否变化"这类可判定性质，
  而 `hutao.pmx` 与 `tok.vmd` 的真值已经在手（`.dsh/ground/oracle/` 只有 4 份自造样机的；
  hutao 的第三方真值按 ADR-0005 **只留在仓库外**）。若以后确实要一份自造样机来判它，
  最小形状是：**一根 `movable=false` / `rotateable=false` 的骨**（父骨与它同时有 VMD 平移+旋转键）
  **+ 一根同样但两个位都为 true 的对照骨**，其余逐字段相同 —— 本轮**没有造**。
* 本票**只记账**：不改 `src/eval/**` / `src/physics/**` 的任何行为。

