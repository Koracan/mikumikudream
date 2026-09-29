# 19: 四份自造样机真值入库 + 第一次 IK 对账（票号说明：本票的用例前缀是 `tests/test_13_*`，见文末）

**What to build:** 把用户采到的四份**自造样机**真值核验后入库 `assets/oracle/<sample>/`，并用它们回答
三件一直没答案的事：(1) 我们的 IK 解在真实 MMD 里对不对；(2) 帧 0 的物理初值/相位；(3) `chain-hang` 的真实 H2。

**Blocked by:** 无（数据已在 `.dsh/ground/oracle/`，只读）
**Status:** done（入库 + 测量完成；两处**语义分歧**已定位并建议开票，本票不实施）

---

## 1) 入库核验（ADR-0005 可提交性的**前提**，先做后入）

**结论：8/8 sha256 全部对上，可以入库。**

| 样机 | 样机(pmx) sha256 | 动作(vmd) sha256 | 帧 | 骨 | 样本 | oracle.jsonl sha256 |
|---|---|---|---|---|---|---|
| single-body-drop | `00045dd9…b736b1765` | `2b453164…c29387f2` | 0..30 | 3 | 93 | `92538a98…3ee8ed` |
| single-joint-pendulum | `04ee0891…deb00f9` | `2aa06659…8c1f25` | 0..40 | 4 | 164 | `d74b78d5…de4455` |
| single-leg-ik | `8d9bb787…785cc9d` | `b8232d8c…022a4ce7` | 0..30 | 6 | 186 | `885dedc5…296fc2` |
| chain-hang | `d97374c9…325313da` | `6293cb57…7cb370de` | 0..60 | 7 | 427 | `3f348c18…782487b` |

* `provenance.json` 里 8 个 path/sha256 与 `assets/fixtures/` 里的**实际文件**逐项相同；
  `assets/fixtures/manifest.json` = `4bda8ad7b43340bc0b737f3d9975d7fbc596fe5387a1779f67617396f5959eac`（与 tech lead 给的值一致）。
* 复制到仓库后又 `cmp` 过一遍：四份 oracle.jsonl + 四份 provenance.json **逐字节相同**（`.gitattributes` 里 `*.jsonl -text` 保证入库不被换行改写）。
* 骨名与 `idx` 与 PMX 完全一致（**我们这四份样机的骨数 7/6/4/3 逐份全对** —— 就是上表那四份的「骨」列，
  逐份对上 `assets/fixtures/manifest.json` 的 `counts.bones`；`idx` 与 PMX 顺序不一致的样本 = 0）。
  ★ 本行原来还带着一个**前置计数**（历史触发点；那是第三方模型见证的骨数，按政策移除、不可再生、不再作为判据）★
* 旋转块正交归一：最大偏差 `2.568e-07`（四份里最差的一份）。
* **平移确实在 3/7/11**：`single-leg-ik` 的 FK 腿链（左足→左ひざ→左足首→左つま先）跨帧世界距离恒等于 PMX 静置骨长
  0.33/0.34/0.1616（极差 ~1e-7）。**布局错了这条距离就不是常数** —— 这是判据，不是假设。
* 顺带测到一条**约定**：把 3x3 读成行主序时它是"局部→世界"旋转的**转置**；正确变换是
  `p_i = Σ_j M[4i+j]·q_j + t_i`（单摆帧 0 上：列约定差 0.015、行约定差 0.985）。位置/测地角差不受影响，
  但以后谁要用它算"把局部点变到世界"必须按这条。
* **帧号对齐**（shift 0/±1，逐骨逐帧位置差中位）：`single-body-drop` shift 0 = **0.0000**；
  `single-leg-ik` shift 0 = **0.0000**；`single-joint-pendulum`(FK) shift 0 = **0.0152** < −1 = 0.0172 < +1 = 0.0323
  ⇒ **帧号严格对齐，没有差一帧**。（`chain-hang` 没有骨轨、纯物理，它的 shift 比较反映的是物理差不是相位。）

**入库动作**：`assets/oracle/{single-body-drop,single-joint-pendulum,single-leg-ik,chain-hang}/{oracle.jsonl,provenance.json}`；
README 记账表补 4 行（含每个 jsonl 的 sha256）；`status.json` 的 `collected` 由 **false 翻到 true**。

> **记在票面：`collected` 从 false 翻到 true 只有这一次合法时机** —— 真实 MMD 数据第一次进仓库。
> 翻转的同时加了 `default_oracle_missing: true` 与 `default_oracle_note`，因为
> `scripts/h2_compare.py` 的**默认** oracle 路径是单文件 `assets/oracle/oracle.jsonl`，而它**仍然不存在**
> （第三方 `那份第三方模型见证` 样本按 ADR-（数字按政策移除） 只能待在仓库外 `.dsh/ground/oracle/`）。
> 所以 `collected: true` **不等于**"默认调用会拿到数据"：不带 `--oracle` 仍然是 `rc=3 / NOT_EXECUTED`（正确状态）。
> `tests/test_13_oracle_samples.py::test_collected_flag_does_not_imply_a_default_oracle` 把这条钉住了。
>
> 顺带改正 README 记账表里过期的 `chain-hang.pmx` sha：`02b08eee…` 是 **t02c 重新生成样机之前**的值，
> 当前是 `d97374c9…`（`assets/fixtures/manifest.json` 也对得上）。

---

## 2) `single-leg-ik`：**第一次**把 IK 与真实 MMD 对账（本票最重要的一条）

VMD 的 IK 开关轨（逐字节读出来的）：帧 0 `enabled=0`、帧 15 `=1`、帧 30 `=0`。

**判别量 A：真值里"脚踝(左足首) 到 IK 目标(左足ＩＫ)"的距离。**
实测：帧 2..29 全部 **≤ 0.00012**，帧 0 = 0.0100、帧 1 = 0.0034、帧 30 = 0.00024。
⇒ **MMD 在帧 0..30 的每一帧都在解 IK**，它**没有**按 VMD 的开关轨把 IK 关掉。
我们按轨办事：只在 15..29 解 IK，0..14 与帧 30 停在静置姿态。

**判别量 B：分段的逐骨误差**（位置 = 世界坐标差；旋转 = 测地角）

| 窗口 | 骨 | 位置 均值 / 最大 | 旋转 均值 / 最大 |
|---|---|---|---|
| **双方都在解 15..29** | 左足 | 0.0000 / 0.0000 | **0.680° / 0.732°** |
| | 左ひざ | 0.0036 / **0.0041** | 0.680° / 0.733° |
| | 左足首 | 0.0001 / **0.0002** | 0.680° / 0.733° |
| | 左つま先 | 0.0014 / **0.0015** | 0.680° / 0.733° |
| | 左足ＩＫ | 0.0000 / 0.0000 | 0.003° / 0.012° |
| **MMD 解、我们不解 0..14** | 左足 | 0.0000 / 0.0000 | 58.78° / **137.61°** |
| | 左ひざ | 0.3024 / 0.6111 | 111.53° / **180.00°** |
| | 左足首 | 0.6194 / 0.6800 | 111.53° / 180.00° |
| | 左つま先 | 0.8297 / 0.8769 | 111.53° / 180.00° |
| **帧 30（同上）** | 左ひざ / 左足首 / 左つま先 | 0.0957 / 0.4577 / 0.6068 | 92.72° |

* 左足的位置**每一帧都一致（0.0000）**——髋由父链决定；分歧全在**旋转**。
* 帧 0 真值的姿态是"脚踝被折到髋上"（左足首 y=0.760、左ひざ y=0.420 不动、旋转块出现 −1 的 180° 翻转）
  —— 正是"目标点 = 髋那个点"的极限折叠解，**不是**静置姿态。这是"MMD 在解 IK"的形态学证据。

**判别量 C（反事实）：如果把 IK 关掉**（用我们帧 14 的静置姿态去比 15..29 的真值）：
左ひざ 0.1582（最大 0.2171）、左足首 **0.5000**（0.5509）、左つま先 0.6830（0.7588）。
对比带 IK 的实测 0.0036 / 0.0001 / 0.0014 ⇒ **差 100 倍以上**。

**结论（三条）**：
1. **我们的 IK 解与真实 MMD 一致**：双方都在解的窗口里，位置最大差 **0.0041**、旋转最大差 **0.733°**。
   这是"我们的 IK 对不对"这个问题的**第一次**真值回答（票 16 记的"IK 链从未与任何 oracle 对过账"到此结束）。
2. **IK 的开关语义与 MMD 不一致**：MMD 全程解，我们按 VMD 轨关。影响面就是上表 0..14 与帧 30 那一档
   （位置最大 0.877、旋转最大 180°）。**这是语义分歧，不是解算器错**。
3. IK 关掉会让误差涨两个数量级 ⇒ IK 不但"要有"，而且必须是**现在这个解**。

**这条不能在仓库内自动化**（需要真 MMD），所以票面只记：建议开票查 IK 开关语义（见第 5 节）。

---

## 3) 帧相位与初值：`single-body-drop`

**判别量：真值 `落下物` 的 y 逐帧。**
实测：`y(f) = 0.200 + 0.0233·f + 漂移`，前 9 帧的增量略大（0.0275→0.0234）之后**恒为 0.02333 = 0.7/30**
（正好等于父骨 `全ての親` 的动画速率），漂移在 f≥10 饱和到 **+0.0117**。
0.2 = 球的半径（地面顶面 y=0）⇒ **MMD 的帧 0 已经是"已落地并静置"的状态**。

| 判别量 | 真值 | 我们（N=2） |
|---|---|---|
| 帧 0 相对静置(=1.0)的物理位移 | **0.80**（已落地） | **0.082**（刚起步，y=0.918） |
| 落地帧 | **≤ 0（帧 0 之前就落完了）** | **3**（y=0.245；之后围 ~0.32 小幅振荡） |
| 帧 10..30 与真值的 `|Δy|` 均值 | — | **0.0020**（N=4：0.0275；N=1：26.7，穿地到 −52.6） |
| 全程 `|Δy|` 均值 / 中位 / 最大 | — | 0.0487 / 0.0020 / **0.7184（最大就在帧 0）** |

* **重力**：这份样本**没有自由落体段**（帧 0 已经落地）⇒ **不能用它反解 g**。
  "g ≈ −98 单位/s²"仍然只由 那份第三方模型见证 那 （数量按政策移除）窗口支撑（−97.82…−98.16，离散 <0.3%）。本票不修改那条结论。
* **有效步长**：这份干净样机上"最接近 MMD"的是 **N=2**（稳态 0.0020），N=4 反而差 13 倍（0.0275），N=1 穿地。
  ⇒ 与 那份第三方模型见证 上"最接近 N=4"**相反**。原因大概率是**初值不同**（MMD 已静置、我们一律从静置姿态起步），
  所以"哪个 N 最接近"**不能**写成普遍结论，更不能写进 CONTEXT。
* **帧相位结论（要修 C1 的口径）**：MMD 的帧 0 **既不是"零步"也不是固定的"静止初值"**——
  那份第三方模型见证 那份上它接近动画姿态（|O0−F0| （数字按政策移除） vs |O0−R| （数字按政策移除）），这份上它是**已经完全静置**（看了 0.8 单位）。
  两者都只能由"导出前编辑器里物理跑到哪"解释 ⇒ **帧 0 的物理状态是采集侧的历史量，不是可复现的初值**。
  建议：采集流程里"先 reset 物理、再播到第 0 帧、再导"，否则帧 0 永远不可比（这条属于采集文档/票 09 的边界）。

---

## 4) `single-joint-pendulum`：定性分歧（**归因 inconclusive**）

情报：`支点` = 刚体 mode 0（跟随骨）+ VMD 动画（位置 (0,-1,0.5)、旋转 30° 绕 X，带非默认曲线）；
`棒` = mode 1（动态，质量 1，ld 0.01 / ad 0.02）；关节 = **P2P，上下限全 0**，锚点在 `支点` 刚体原点 (0,1,0)；
静置时杆从锚点斜下 45°（局部偏移 (0.3,−0.3,0)），CM 在锚点**下方** ⇒ 物理上是个**稳定**摆。

| 判别量（帧 0..40） | 真值 | 我们（N=2） |
|---|---|---|
| `支点` 位置差 / 旋转差 | — | **≤0.0002 / ≤0.0174°**（动画+插值管线一致） |
| `棒` 相对"父骨 FK 姿态"的偏离 | 中位 **0.0451** / 最大 **0.0811** | 中位 0.3388 / 最大 0.5770 |
| `棒` 世界方向相对静置的最大偏角 | **12.15°** | **83.41°** |
| `棒` 相对父骨 `支点` 的旋转差 均值/最大 | **1.487° / 2.925°** | **49.818° / 84.186°** |
| 双方 `棒` 位置差 中位 / 最大 | — | 0.3264 / 0.5752 |
| `先端` 相对其父骨 `棒` 的偏离 | 中位 0.0017 / 最大 0.0417 | 0.0000（先端无刚体，纯 FK） |

* **形态**：真值的杆**几乎不动**（方向相对静置只偏 1.4°→12.1°，且**单调**、不振荡），
  我们的杆是**真摆**（±38°、周期 ~13 帧 ≈ 2.3 Hz）。真值的杆更像是"被父骨拖着走"。
* **两条反证**说明这不是"MMD 物理整体没开"：`single-body-drop` 的球**确实掉了**（偏离 FK 0.81）、
  `chain-hang` 的链**确实在动**（偏离 FK 0.029..0.084）⇒ 这是**样本/关节级**现象。
* **inconclusive（归因未定）**：现有数据无法区分
  (a) MMD 侧这条 P2P 链上物理没被推进（休眠/未激活），还是
  (b) 我们的锚点/限位/阻尼语义与 MMD 不同（同样的"上下限全 0"，chain-hang 的 `ヒンジ` 在真值里能转 10.4°，
      所以"全 0 = 锁死"这个假设**已被这条数据否掉**）。
* 结论：**不要**据此改限位语义；要一份**静止支点**的单摆真值来分离这两个假设（见第 5 节）。
* 也正因为这条，`single-joint-pendulum` 上"shift 最优 = +1"这种相位读数**不能**当相位证据用
  （它测到的是摆的相位差，不是帧错位）。

---

## 5) `chain-hang` 的真实 H2（票 09 的**原始场景**，第一次真的跑得动）

命令（仓库内第一次能跑，因为 oracle 已入库）：

```
<mmdm> dump_bones --model assets/fixtures/chain-hang.pmx --motion assets/fixtures/chain-hang.vmd \
        --start 0 --end 60 --profile profiles/stable.json --substeps <N> --output ours.jsonl
<python> scripts/h2_compare.py --ours ours.jsonl --oracle assets/oracle/chain-hang/oracle.jsonl \
        --bone リンク4 --axis y --json h2.json
```

| ours | 振幅比 | τ 比 | 主频比 | 结论 | rc |
|---|---|---|---|---|---|
| **N=2（stable 默认）** | 0.578123/0.516735 = **0.893816 PASS** | 真值侧不可测（b=+0.341456）FAIL | 0.46875/0.46875 = **1.000000 PASS** | **FAIL（2 PASS / 1 FAIL）** | 1 |
| N=4 | 0.503067/0.516735 = **1.027170 PASS** | 两侧都不可测 FAIL | **1.000000 PASS** | FAIL（2/1） | 1 |
| N=1 | 0.740967/0.516735 = 0.697379 FAIL | 真值侧不可测 FAIL | 0.527344/0.46875 = 0.888889 PASS | FAIL（1/2） | 1 |
| FK（不给 --profile） | 0.406218/0.516735 = 1.272060 FAIL | 两侧都不可测 FAIL | **1.000000 PASS** | FAIL（1/2） | 1 |

* **rc=1，如实报**：唯一红的判据是 `decay_tau`，而它在**真值侧就不可测**（包络还在长，b=+0.341 > 0）
  ⇒ 这是 plan §19 的**适用域**问题（"不会停的运动"上 τ 没有判别力），**不是我们物理失败的证据**。
* **主频完全对上**（0.46875 vs 0.46875，N=2/N=4/FK 都是 1.000000），振幅在 N=2 差 10.6%、N=4 差 2.7%。
* 附一份**逐骨**误差（N=2，帧 0..60，位置：均值/最大）：リンク0 0.0300/0.0799、リンク1 0.0637/0.1063、
  リンク2 0.1116/0.1880、リンク3 0.1563/0.2442、リンク4 0.1832/0.2737；`アンカー` 0.0001/0.0002（=跟随骨）。
  旋转：リンク0 最大 26.9°、リンク1 11.1°、リンク2 15.5°、リンク3 16.8°、リンク4 16.9°。
  ⇒ 误差沿链放大，但**量级**与真值同阶（双方相对 FK 的偏离都是 0.03..0.08）。
* 顺带：`chain-hang` 的 `リンク4` 双方位置差中位 0.195 而双方各自偏离 FK 都 ≤0.084 ⇒ 两条链**弯的方向/形状不同**，
  不是"谁更软"的单标量差。这条与单摆那条都属于"物理语义/求解器"面的问题，留给后续票。

---

## 6) 未证项 / 顺带发现（只记账，不改）

* **IK 开关语义的真因未定**：只有这一份样本。可能是 MMD 忽略 VMD 的 IK 轨，也可能是我们**写侧**把
  `enabled` 写反/写错位（读侧逐字节核对过，写侧没有独立校验）。**不要**据此改读/写侧。
* **单摆的物理差异根因未定**（上面 4. 的 (a)/(b)）。
* **顺带发现（inert IK 轨）**：`single-body-drop`/`single-joint-pendulum`/`chain-hang` 的 VMD 里各有一条
  **给非 IK 骨**写的 IK 轨（`全ての親`/`支点`/`アンカー`），MMD 与我们都不理它（无副作用），
  但 `mmdm inspect` 会把它列进 `motion.ik_tracks`。样机生成器为什么写它、要不要继续写，建议在票 02 侧核一遍。
* 我没有跑 bake/ABC 端到端（不在边界），**没有改任何 `src/**`**，没有动别人的测试。
* 本票的"入库核验"只覆盖**自造样机**这条路径；第三方模型样本（那份第三方模型见证）的入库路径按 ADR-（数字按政策移除） **永远关闭**。

## 7) 建议开票（不实施）

1. **IK 开关语义**（优先）：再采两份同一 PMX 的真值——一份 VMD 全程 `enabled=1`、一份全程 `=0`
   （其余键一模一样）；若 MMD 两份都全程解 ⇒ MMD 忽略该轨（我们要跟）；若不同 ⇒ 我们的读/写侧有问题。
2. **单摆物理**：采一份**支点静止**的单摆真值（去掉 `支点` 的动画）——能一句话分开"MMD 没推进"与"我们语义不同"；
   再把 P2P 锚点约定（关节 origin 是模型空间还是 body 空间）与"上下限全 0"的语义逐条对照。
3. **帧 0 初值**：在采集文档（票 09 边界）里写死"先 reset 物理 → 播到第 0 帧 → 再导"，
   否则帧 0 带着编辑器历史，任何跨实现的帧 0 比较都不成立（本票第 3 节的两份数据就是两个反例）。

## 8) 顶点级真值入库（7 次采集；用户采的，我核验 + 建立语义）

**入库核验（与骨骼级同一套门槛）：7/7 全部对上，已入库。** provenance 里 4 个样机的 pmx + vmd sha256
与 `assets/fixtures/` 实际文件逐项相同（manifest `4bda8ad7…`），21 个文件复制后 `cmp` 逐字节相同；
仓库里目录名与 `.dsh/ground/oracle/` 下**一模一样**（1:1 可追溯）。记账进 `README.md`（7 行，含每个 jsonl 的 sha256）
与 `status.json` 的 `collected_vertex_samples`（含 `morph_applied` 标注）。**`collected` 没有再翻一次**（已在 true 上）。

| 运行 | 样机 | 顶点配置 | 样本 | `oracle.vertices.jsonl` sha256 | 形态 |
|---|---|---|---|---|---|
| `chain-hang-vertex-0` | chain-hang | indices [0,5] | 2 | `668081e8…b3c41b4` | 未应用 |
| `chain-hang-vertex-0-another` | 同上 | 同上 | 2 | `668081e8…`（**逐字节相同**） | 未应用 |
| `chain-hang-vertex-1` | 同上 | 同上 | 2 | `7f8be905…6a8aa93f` | 已应用 |
| `single-leg-ik-vertex-0` | single-leg-ik | indices [0,5] | 2 | `6bffbd71…405ce7cd` | 未应用 |
| `single-leg-ik-vertex-1` | 同上 | 同上 | 2 | `bbf049c5…7a90655` | 已应用 |
| `single-leg-ik-vertex-full-0` | 同上 | all（24 顶点） | 24 | `62098fd5…78ada6fe` | 未应用 |
| `single-leg-ik-vertex-full-1` | 同上 | 同上 | 24 | `a2cccf13…e4dd461c` | 已应用 |

### 语义：**世界位移 ≠ 形态偏移** —— 实测，并验证成一个可用的模型

我把 7 份真值 / **62 个顶点逐点**用

```
world = Σ_i w_i · (M_i^cur · M_i^rest^-1) · (v_rest + w_morph · offset)
```

复现（骨矩阵取**同一次采集**里的 `oracle.jsonl`，静置骨位取 PMX）：**最大误差 4.27e-08**（float 精度）。
⇒ 结论（已写进 README「使用须知」）：

1. **`buffer` 下标 ≡ PMX 顶点号**：`single-leg-ik-vertex-full-0` vs `-full-1` 的 24 个顶点里
   **只有 2 个不同**（顶点 0 与 5，正是 PMX 形态表 `テスト押上` 列出的那两个），其余 **22 个逐位相同**。
2. **顶点 0 的世界位移 = `(0,+0.050000,0)`**，与写进文件的形态偏移**逐位相同**（它是**单骨权重 w=1.0**）。
3. **顶点 5 的世界位移 = `(0,+0.040000,0)`**，而形态偏移是 `(0,-0.05,0)` ⇒ **缩放 0.8 且反向**
   （它是 **4 骨权重** 0.4/0.3/0.2/0.1：混合把偏移投影+缩放；这个系数随骨姿态变，**不是常数**）。
   ⇒ **只有单骨权重(w=1)的顶点，世界位移才逐位等于形态偏移**；多骨顶点必须按上式算，
   否则会得出「形态错了」的**错误**结论。
4. **两次运行逐位相同 ⇒ 那 4~8% 不是噪声**：`chain-hang-vertex-0` 与 `-0-another` 的
   **三个文件全部逐字节相同**（噪声 0）。而 `chain-hang-vertex-1` 与 `-0` 的差
   （顶点 0 的 y +0.0519、顶点 5 的 y −0.0540）**不是噪声**：那次的 `oracle.jsonl` sha 就不同
   （**骨姿态不同** = 链路物理状态不同），且 `w_morph` 也不同（`-0`/`-another` 是 0、`-1`/`-full-1` 是 1）；
   两次都能用上面的公式各自复现到 1e-8。
   ⚠️ 那 0.0519/0.0540 是「**姿态差 + 形态差**」的混合量，不要当成纯形态量引用。
5. 顺带一条**最干净的 A/B**：`single-leg-ik-vertex-0` 与 `-1` 的 `oracle.jsonl` **逐字节相同**
   ⇒ 这两次骨姿态完全一样，顶点的差异**纯**来自形态。

用例 `tests/test_19_vertex_oracle_samples.py`（4 条）把 1/2/3/4 都钉住了：文件 sha256 与 status.json 双向一致
+ provenance 钉样机、记录形状与 `buffer=0`、**只有 0/5 两个顶点能动**、`Δv0=(0,+0.05,0)` 且
`Δv5=(0,+0.04,0)≠形态偏移`、以及「重采逐字节相同」与「`-1` 的骨矩阵确实不同」。

### 未证 / 建议（不实施）

* 这 7 份**只采了帧 0**。要判「逐帧蒙皮」得另采多帧 —— 建议采**帧 15..29**（那时我们的 IK 也在解），
  就可以做**第一次顶点级蒙皮对账**（`mmdm dump_bones --vertices` vs 真值）。
* 我们的 CLI **没有**「设形态权重」的入口，所以对账时应拿 `w_morph=0` 的那几份
  （`chain-hang-vertex-0`/`-0-another`、`single-leg-ik-vertex-0`/`-full-0`）。
* 顶点级真值**不能**替代骨骼级（没有骨通道），反向也不行（骨骼级看不到蒙皮）—— README 已有。
* 采集侧建议：把「形态开/关」这种**配置**写进 provenance（现在只能靠 `w_morph` 反推），
  否则将来分不清某次跑的是哪一支；顺带把 `bounds`（顶点缓冲条数）也记上。

## 9) 修掉两条「钉错对象」的断言（manifest 摘要 → 逐样机 sha256）

**症状（集成分支 379 用例 / 2 红，同一根因）**：`tests/test_13_oracle_samples.py` 与
`tests/test_19_vertex_oracle_samples.py` 各钉了一个 `MANIFEST_SHA256 = "4bda8ad7…"`；
采集资源那批把 `assets/fixtures/manifest.json` 从 **15 条加到 27 条**（**既有样机一个字节未变**）后，
两条都 **假红**（实得 `d080bb67…`）。

**为什么是「钉错对象」**：那条断言钉的是「样机集合永不增长」，它想表达的是
「已入库的 provenance 钉住了仓库里真实存在的那些样机文件」。前者在「加一份新样机」时必红，
后者应当继续绿。

**改法**（新增 `tests/oracle_common.py`，两处共用 —— 常量与逻辑都收敛到一处）：
* `check_all_provenances()`：走遍 `assets/oracle/*/provenance.json`，**逐条记录**断言
  `path` 的 basename 在 `assets/fixtures/` 里存在、且 `sha256` 等于实际文件的 sha256；
* manifest 摘要降级为**诊断量**（`fixture_census` / `census_message` 只打印，不作失败条件，
  打印里写明「样机集合变了本身不是失败」）；
* `make_tampered_oracle_root()`：在**临时目录**里造被改过的副本（改一个 hex 字符 / 指向不存在的文件 /
  抹掉 sha），两条用例各有一条**反证**断言「必须红」（不动仓库文件）；
* `make_grown_fixtures()`：在**临时目录**里造「样机集合长大」（真样机全拷 + 再加 12 份新样机），
  断言逐条检查**仍然全绿**、且新增的 12 份**不在任何 provenance 里**。

**三种状态（实测）**：

| 状态 | 怎么跑 | 结果 |
|---|---|---|
| **改前红** | 把 `HEAD` 里那份**旧**用例的 `FIXTURES` 指到 `.dsh/wt/integration/assets/fixtures`（27 条） | `old13` **RED**（「样机 manifest 变了…」）、`old19` **RED**（期望 `4bda8ad7…` 实得 `d080bb67…`）= **2 红** |
| 改前绿 | 同一份旧用例指向本 worktree（15 条） | 两条都 green ⇒ 红的**只**是「集合变大」 |
| **改后绿** | `MMDM_ORACLE_FIXTURES_DIR=<integration>/assets/fixtures <py> tests/run_all.py --pattern "test_1[39]_*.py"` | **15/15 全绿**；普查行打印 manifest `d080bb67…`(27 条)、**19 个样机没有任何 provenance**、**22 条 provenance 记录全部命中** |
| 改后绿 | 默认（本 worktree，15 条） | 15/15 全绿；全量 **361 用例 / 7 红**（那 7 条是既有的票 18 + test_08_h1，与本票无关） |
| **反证红** | `test_a_tampered_provenance_sha256_is_caught`（两个文件各一条，含 3 种破坏模式） | 每种模式各报一条问题，用例已把「必须红」钉住 |

**新用例名**（可单独跑）：
* `tests/test_13_oracle_samples.py::OracleSampleFilesTest::test_every_provenance_pin_points_at_a_real_fixture_file`（★ 修好的那条）
* `tests/test_13_oracle_samples.py::OracleSampleFilesTest::test_a_tampered_provenance_sha256_is_caught`
* `tests/test_13_oracle_samples.py::OracleSampleFilesTest::test_a_grown_fixture_set_does_not_fail_this_check`
* `tests/test_13_oracle_samples.py::OracleSampleFilesTest::test_manifest_census_is_diagnostic_only`
* `tests/test_19_vertex_oracle_samples.py::VertexOracleSampleTest::test_bytes_match_status_and_provenance_pins_the_fixtures`（在原有用例里替换掉那条常量断言）
* `tests/test_19_vertex_oracle_samples.py::VertexOracleSampleTest::test_a_tampered_provenance_sha256_is_caught`
* `tests/test_19_vertex_oracle_samples.py::VertexOracleSampleTest::test_a_grown_fixture_set_does_not_fail_this_check`
* `tests/test_19_vertex_oracle_samples.py::VertexOracleSampleTest::test_manifest_census_is_diagnostic_only`

**顺带修的同根因过期数字**：`assets/oracle/provenance.template.json` 里 chain-hang.pmx 的 sha256 还是
**t02c 之前**的 `02b08eee…`（实际 `d97374c9…`）。README 描述它是「字段模板 + **当前**自造样机的 sha256」，
所以按当前样机改正了；这条现在由 `diagnostics_for_other_provenances()` 每次跑都**打印**，
但**不参与断言**（它是模板，不是真值记账，不跟样机集合绑定）。

**边界**：只动了 `tests/test_13_*.py`、`tests/test_19_*.py`、新增 `tests/oracle_common.py`、
`assets/oracle/provenance.template.json` 与本票；没碰别人的测试与 `src/**`。

## Comments

* 分支/工作树：`checkout-t13`（从集成分支 `693ca4e` 拉的），`build/mmdm.exe` 就地构建（没有并发构建）。
* 用例：`tests/test_13_oracle_samples.py`（4 条：字节身份 / provenance 钉样机 / collected 语义与默认路径 / 结构与 3-7-11 布局）。
  **本票编号说明**：`13-*` 已被 `13-third-party-notices.md` 占用，所以票面用 `19-`，而用例前缀按 tech lead 的边界指令仍是 `test_13_*`。
* 所有测量脚本在仓库外 `D:\Koracan\source\cpp\mikumikudream\.dsh\t13\`（`struct_check.py` / `fixture_info.py` / `analyze1..3.py` / `analyze_ik*.py` / `moved.py` / `joint_lock_test.py` / `fk_rigid_test.py`），
  我们的 dump 也在那里（`ours_<sample>_<fk|phys1|phys2|phys4>.jsonl`）。`.dsh/ground/**` 只读。
