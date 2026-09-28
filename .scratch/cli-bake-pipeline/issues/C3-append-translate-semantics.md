# C3: 移動付与（平移付与）的**源**取错了 —— 我们（与 saba 不同）只吃骨骼形态的变化，不吃动画平移

> 票号说明：本票是票 19 第 7 节"建议开票"清单里的第 4 项（"付与平移语义"），
> tech lead 在本轮资源准备里给的编号是 **C3**，所以文件名用 `C3-` 而不是 `NN-`。

**What to build:** 先用真实 MMD 数据判定"付与親的**动画平移**会不会被 `移動付与` 传给子骨"，
再决定 `src/eval/skeleton_evaluator.cpp` 的 `apply_append` 里平移源该取哪一个。

**Blocked by:** 无（样机与配置已就绪；判决需要真实 MMD 数据，数据在仓库外）

**Status:** ready-for-agent（★ **资源已就绪、等真值**）

---

## 1. 现状（源码位置 + 我们与 saba 的差异）

* 写侧/读侧都没问题：`移動付与` 是 flags 的 `0x0200`（`src/io/pmx_file.h:46` 的 `kAppendMove`），
  写侧无条件把 flags 写成 u16（`put_bone`），读侧 `src/io/pmx_reader.cpp:227` 映射成 `bone.append.translation`。
* **问题在求值的"源"上**：`src/eval/skeleton_evaluator.cpp:291-299`

  ```cpp
  if (ap.translation) {
      Vec3 source;
      if (!ap.local && has_append(pi)) {
          source = ps.append_translate;              // 付与親自己也在吃付与
      } else {
          source = ps.base_translate - ps.initial_translate;   // ← 这里
      }
      st.append_translate = source * ap.ratio;
  }
  ```

  `base_translate` 在 `prepare_frame` 里被重置成 `initial_translate`，此后**只被骨骼形态（`apply_morphs`）改**；
  VMD 的动画平移存在另一个字段 `anim_translate` 里（`recompute_local` 才把两者相加）。
  ⇒ **我们实际取的是"骨骼形态带来的位移"，动画平移被完全忽略。**
* **saba 取的正是动画平移**：`saba/src/Saba/Model/MMD/PMXModel.cpp:1366-1381`
  ```cpp
  appendTranslate = m_appendNode->GetTranslate() - m_appendNode->GetInitialTranslate();
  ```
  而 `MMDNode` 里 `SetTranslate` 由 `UpdateAnimation` 从 VMD 灌入（`m_initTranslate` 是静置偏移）
  ⇒ saba 的源 = **动画平移**。
* 也就是说：这条缺口**不用等 MMD 也能看见**（我们与 saba 不一致），
  MMD 的真值是用来裁决"谁对"的（plan §17：逐帧稠密键上 saba 仍是有效 oracle）。

## 2. 新资产（★ 资源已就绪）

| 文件 | 形状 | 判什么 |
|---|---|---|
| `assets/fixtures/append-translate.pmx` | `全ての親` → `付与親`；`移動付与子1`（率 1.0）与 `移動付与子2`（率 0.5）**只开 0x0200、不开 0x0100**；`対照` 骨与子1 左右对称但**没有付与标记** | 子1 / 子2 的**世界平移**随帧怎么走 |
| `assets/fixtures/append-translate.vmd` | `付与親` **逐帧稠密**平移 0..30，每帧 +0.3 X（帧 30 时 +9.0）；子1/子2/`対照` **没有任何键** | 同上 |

* **变量隔离**：只开 `移動付与`（`0x0200`）⇒ 旋转付与不参与；`付与親` 的旋转全程是单位四元数
  ⇒ 观测到的位移只能来自平移付与。`対照` 骨是**样机内部负控**（它必须全程不动）。
* **动作逐帧稠密**：插值不参与求值 ⇒ saba 在这份动作上是**有效 oracle**（plan §17 的有效条件），
  所以这份数据同时给出"MMD 怎么算"与"我们和 saba 谁和 MMD 一致"两个答案。
* 生成器里的定义：`src/fixtures/fixture_specs.cpp` 的 `make_append_translate()`
  （带 ≥1 形态 + `表情` 表示枠，plan §20；manifest 里 `serves = "C3"`）。
* **采集配置（可直接用）**：`.dsh/ground/collect/append-translate/mmd_oracle_collect.config.json`
  （帧 0..30、`bones="all"`、`vertices="none"`）。步骤见 `.dsh/ground/collect/README.md` §3.1。

## 3. 我们这一侧的预期（实测，用于对账）

```
mmdm dump_bones --model assets/fixtures/append-translate.pmx --motion assets/fixtures/append-translate.vmd \
                --start 0 --end 30 --output ours.jsonl --format json
```

| 骨 | 世界 x @帧 0 / 10 / 20 / 30 |
|---|---|
| `付与親` | 0 → 3.0 → 6.0 → **9.0** |
| `移動付与子1`（率 1.0） | 1.0 → 1.0 → 1.0 → **1.0**（不动） |
| `移動付与子2`（率 0.5） | 2.0 → 2.0 → 2.0 → **2.0**（不动） |
| `対照` | 1.0 → 1.0 → 1.0 → **1.0**（不动，符合预期） |

⇒ 三种可能的真值形状：
1. 真值里子1 ≈ +9.0、子2 ≈ +4.5 ⇒ **MMD 传动画平移，我们错了**（saba 对）；
2. 真值里子1/子2 与 `対照` 一样全程不动 ⇒ **我们是对的，saba 错**（那就把这条差异写进 saba 适用域）；
3. 别的形状（例如只有一半、或与"付与親的**世界**位移"成比例）⇒ 两条实现都只是近似，按真值重新定义源。

## 4. 验收思路

1. 采（或从用户手上拿到）`.dsh/ground/collect/append-translate/out/oracle.jsonl`；
2. 按 **§3 的命令**在我们这一侧 dump 一遍，按 `(frame, bone)` 对齐，只比 `付与親` / `子1` / `子2` / `対照` 四根骨；
3. 判据落在**可判定的性质**上（"子1 的位移是否随付与親的平移单调增长""子2 是否约为子1 的一半"
   "`対照` 是否恒为 0"），不要一上来就定浮点容差；先量基线再定阈值（一贯纪律）。
4. 若结论是"我们错了"：改的只有 `apply_append` 的平移源一处，且要**保住既有契约**
   （`ap.local`、付与親自己也在吃付与时的链式行为、骨骼形态带来的位移也不能丢）。
   改完必须用**同一份真值**复量一次，并检查有没有别的票的判据跟着动（`append-chain.pmx` 上的用例）。
5. ★ **与 ADR-0004 的联动**：bake 对受付与影响的骨骼写的是**逆变换后的局部值**
   （`docs/adr/0004-bake-collapses-to-pure-fk.md`）。逆变换要减掉的东西**取决于付与的源**：
   若源是动画平移，逆变换必须把动画平移一起减掉；若源只是形态位移，就不该减。
   ⇒ 这条语义定下来之前，bake 的付与逆变换**不能算已验证**。请把本票的结论回写进 ADR-0004。

## 5. 未证项（必须记账）

* ★ **`append-translate.pmx` 未经真实 MMD 载入验证**（我们这一侧只有独立解析器 + 自己的读侧都接受；
  "多个独立实现都接受 ≠ 目标实现接受"，plan §20）。采集前**必须**先在真实 MMD 里载入一次
  （`.dsh/ground/collect/README.md` §1）。
* 我们与 saba 的差异是**读代码**得到的（`skeleton_evaluator.cpp:291-299` vs `PMXModel.cpp:1366-1381`），
  **没有跑过 saba 的 harness 验证**（本轮的边界不含 `src/eval/**`，也没有改任何行为）。
* 本票**只记账 + 已备资源**：**没有改 `src/eval/**` 的任何行为**。

---

## Comments

### 2026-09-28 · **已判：真值支持 saba 的语义，我们错**（recon2 对账，集成分支 HEAD；数据 `.dsh/ground/collect/append-translate/out`）

前置核对（全部通过）：model/motion 的 path + sha256 与实际文件逐字节一致；帧 0..30 连续、无缺帧、无重复、无 NaN；worktree 的 fixtures 与采集时用的主仓文件 sha256 相同。

| 骨 | 真值世界 x @0 / 10 / 20 / 30 | 相对帧 0 的位移 @30 |
|---|---|---|
| `付与親` | 0 → 3.0 → 6.0 → 9.0 | **+9.0**（自洽检查）|
| `移動付与子1`（率 1.0）| 1.0 → 4.0 → 7.0 → 10.0 | **+9.0** |
| `移動付与子2`（率 0.5）| 2.0 → 3.5 → 5.0 → 6.5 | **+4.5** |
| `対照`（无付与标记）| 1.0 → 1.0 → 1.0 → 1.0 | 0（负控通过）|

逐帧恒等式：`max|c1 − p| = 4.77e-07`、`max|c2 − 0.5·p| = 2.38e-07`（float32 噪声）⇒ 子骨的位移**恰好**等于付与親的**动画**平移 × 付与率。

**变量隔离已独立核实**（不是照抄票面）：
* 独立 PMX 解析器读 `append-translate.pmx`：子1 / 子2 的**父骨都是 `全ての親`（idx 0）**、`append_parent = 1`、`flags = 0x021e`（只开 0x0200，不开 0x0100）、率 1.0 / 0.5；无刚体、无关节。
* 独立 VMD 解析器读 `append-translate.vmd`：只有 `付与親` 一条轨（**31 键，帧 0..30 稠密**，+0.3/帧，末键 (9,0,0)）；子1 / 子2 / `対照` **0 个键**。
⇒ +9.0 / +4.5 **只能**来自 `移動付与`：层级继承解释不了（父骨是 `全ての親`），旋转付与没开，付与親旋转全程单位四元数。

我们这一侧（与票面 §3 同一命令）：`付与親` 0→9.0（与真值逐帧重合），`子1` 恒 x=1.0、`子2` 恒 x=2.0、`対照` 恒 1.0 ⇒ 与真值最大差 **9.000000 / 4.500000**。

**结论：真值形状 = 票面 §3 的第 1 种。MMD 把付与親的动画平移按付与率传给子骨 ⇒ saba 的 `GetTranslate() − GetInitialTranslate()` 是对的口径，我们 `apply_append` 的 `base_translate − initial_translate` 错。** 落点仍是 §4.4 那一处；§4.5 的联动同时成立：**bake 的付与逆变换必须把动画平移一起减掉**，否则 ADR-0004 的 bake 在付与骨上是错的 —— 请一并回写 ADR-0004。

**翻盘条件**：① 同一样机重采后 `子1` 的位移不再等于付与親的动画位移（或 `付与親` 自己的位移不是 9.0 ⇒ 模型/VMD 被换过）；② 发现子1/子2 的父骨其实挂在 `付与親` 上（本次实测父骨 = 0，已排除）；③ `付与親` 这一侧带了 `local`（本次实测它没开付与，两种口径同解）。
