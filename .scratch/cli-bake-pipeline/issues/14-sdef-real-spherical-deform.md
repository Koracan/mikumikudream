# 14: SDEF（真实球面形变）现在按 BDEF2 求值 —— 一条**已记录的偏差**，不是 bug

**What to build:** 先用真实 MMD 数据判掉"这条偏差有多大、值不值得修"；判完再决定是否实现 SDEF 的 C/R0/R1 补正。

**Blocked by:** 无（但**判决需要真实 MMD 数据**，数据在仓库外，见下）

**Status:** ready-for-agent

## 现状（源码位置）

* `src/eval/skinning.cpp:54-73`：`case VertexBoneType::Sdef` 与 `BDEF1` **共用同一个分支** ——
  按两根骨的世界矩阵与 `weight[0]` 做线性混合，**SDEF 的 C/R0/R1 补正一个都没用**。
* `src/eval/skinning.h:11-12` 已经把这条记成明确缺口（票 04 的票面只要求「SDEF 至少按 BDEF 语义」），
  并写着「C/R0/R1 补正**未实现**……不假装实现了」。
* 读侧**是**把参数读进来的，不是静默丢弃：`src/io/pmx_reader.cpp:195-197`（`sdef_c` / `sdef_r0` / `sdef_r1`），
  存进 `src/core/scene.h:136`，并由 `src/fixtures/probe.cpp:238-240` 暴露出来。
* 写侧不做静默降级：`src/io/pmx_file.cpp:91-92`「SDEF/QDEF skinning is read-only; the write side refuses to emit it」，
  同 `src/io/README.md:126`。
* 票 07 也留过痕：`.scratch/cli-bake-pipeline/issues/07-abc-export.md:318`（「SDEF 仍按 BDEF2 语义，本票没动」）。

## 影响面

* 任何用 SDEF 的顶点（MMD 里肘/膝/捩り这类"弯折处保留体积"的蒙皮）会按 BDEF2 形变 ——
  典型表现是**弯折处体积塌陷 / 糖纸效应**。
* 受影响的下游：`dump_bones --vertices`、`export_abc`（逐帧蒙皮顶点），以及任何以**顶点**为输入的报告。
  **不影响**骨骼世界矩阵（`dump_bones` 的骨架部分、`bake` 写出的 VMD 骨骼通道）—— 那些路径里没有顶点。
* **当前资产上量不到**（本票实测，用一次性脚本读 PMX 顶点蒙皮类型字节数出来的）：
  - `hutao.pmx`：18609 顶点 → `BDEF1=10109, BDEF2=8500, SDEF=0, QDEF=0`（**不含 SDEF**）；
  - `assets/fixtures/*.pmx` 8 份样机：每份 24 顶点，全部 `BDEF1=8 / BDEF2=8 / BDEF4=8`，**一份 SDEF 都没有**。
  ⇒ **仓库里现在没有任何能触发这条缺口的资产**：它既没被验过，也没被证伪过。

  这个分布怎么复核（PMX 2.0 的顶点记录是定长的，不需要任何依赖）：
  `position f3 + normal f3 + uv f2 + addUV×(f4) + **weight type u8**`，再按类型跟
  （BDEF1: 1 个骨索引；BDEF2: 2 个骨索引 + 1 个 f32 权重；BDEF4: 4 个骨索引 + 4 个 f32 权重；
  **SDEF: 2 个骨索引 + 1 个 f32 权重 + C/R0/R1 各 f3**；QDEF 同 BDEF4），最后是 `edge scale f32`。
  从文件头（`PMX ` + version f32 + `globals_count` u8 + globals + 4 段文本）走到顶点段、
  跳过面/纹理/材质段，逐顶点数 weight type 即可。
  实测：`hutao.pmx` 18609 个顶点 → `type 0 (BDEF1) = 10109`、`type 1 (BDEF2) = 8500`、其余为 0。

## 验收思路（判决权在真实 MMD 数据）

真数据在**仓库外**：`.dsh/ground/oracle/oracle.jsonl`（真实 MMD v9.32 x64 + MMDBridge 1.2.4 采集；
`hutao.pmx` sha256 `bdb8fffde42f7527a72f31d670aed8245092a9991a78530a9104599e2a6b104f`、
`tok.vmd` sha256 `7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184`；
帧 0..120 @30fps，250 骨 × 121 帧 = 30250 采样；provenance 在 `.dsh/ground/oracle/provenance.json`）。
**第三方模型资产只能放仓库外**（ADR-0005）。

> ### ★ 骨骼级 oracle 看不见蒙皮；**顶点级采集能力已经存在**，缺的是含 SDEF 的资产 ★
>
> 现有 `.dsh/ground/oracle/oracle.jsonl` 是 **250 骨 × 121 帧的骨骼世界矩阵**，
> **看不见蒙皮**（SDEF 只影响顶点）——所以**不能**拿它判 SDEF。
>
> 但**顶点级真值是能采的**：MMDBridge 暴露 `get_vertex_buffer_size()` / `get_vertex_size(buf)` /
> `get_vertex(buf, vpos)`（D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:840-843 / :845-848 /
> :850-861，pybind 注册点 :1513-1515；buf 是 finish_buffer_list 下标，见 bridge_parameter.cpp:5-20）。
> 本仓的采集器已经加上**可选的顶点模式**（配置 `vertices`，**默认关**；产物 `oracle.vertices.jsonl`，
> 每行 `{"frame","buffer","vertex","p":[x,y,z]}`；步骤见 `docs/mmd-oracle-refresh.md` 的「顶点模式」小节）。
>
> ⇒ 本票的缺口**只剩一半**：**缺一份含 SDEF 的资产**（hutao.pmx 实测 0 个 SDEF，8 份样机也全是 BDEF1/2/4）。
> **一旦有了含 SDEF 的资产，就能用现有采集器直接采顶点级真值**，不需要再造新工具。
> 在此之前本票**不可验收**，也**不许**用骨骼级的 oracle 结果宣称"SDEF 没问题"。

**这套流程采的是骨骼世界矩阵，看不见顶点蒙皮**（顶点级真值现在也能采了，见下面第 2 步），所以顺序是：

1. **先找到含 SDEF 的资产**：`hutao.pmx` 已实测为 0 个 SDEF ⇒ **不能拿它当判据**。
   需要一份含 SDEF 顶点的真实 PMX（MMD 生态里肘/膝用 SDEF 的模型很多），
   并先在它上面数清顶点蒙皮类型分布（本票的票面数字就是这么量出来的）。
2. 要判 SDEF 就必须有**顶点级真值** —— 这一半**已经不是阻塞项**了：采集器 `scripts/mmd_oracle_collect.py`
   **已经加上可选的顶点模式**（配置 `vertices`，**默认关**；走 MMDBridge 的 `get_vertex(buf, vpos)`，
   d3d9.cpp:850-861，采的是 **变形之后的世界坐标**；产物 `oracle.vertices.jsonl`；用例
   `tests/test_09_oracle_vertices.py`；步骤见 `docs/mmd-oracle-refresh.md` 的「顶点模式」小节）。
   所以**资产一到位就能直接采顶点级真值**。想加一份第二意见（mmd_tools/Blender 导入）也可以，
   但第二意见**不是判决**（本仓库的纪律：真实 MMD 才是仲裁者）。
3. 判据建议：挑 SDEF 顶点最敏感的姿态（肘/膝大幅弯折的帧）比**顶点位置**；容差别照抄骨骼级的 1e-3，
   先在真实资产上量基线再定（同一贯纪律：先量、后定阈值，不许为了让谁变绿而放宽）。
4. 结论只有两种：
   - 偏差在可接受范围 ⇒ **结案**（保留 `skinning.h`/票面/README 里的记录，写成"已量化、可忽略"）；
   - 偏差可见 ⇒ 才实现 SDEF 的 C/R0/R1 补正，并用同一份真数据证明它变小。

## 为什么它是"已记录的偏差"，不是 bug

* 票 04 的票面**允许**「SDEF 至少按 BDEF 语义」；实现者没有假装实现，缺口写在头文件与票面里（上面两条引用）。
* 它**不是**读错或静默降级：参数读全了、写侧拒绝而不是丢信息、后果写在注释里。
* 所以处置不是"修 bug"，而是**记账 + 用真数据判它值不值得修**。任何"这里是个 bug"的说法都要先给出
  真实数据上的偏差量。

## Comments

### 2026-09-28 · **资源已就绪、等真值**（分支 `prep-next-collection`，commit `e335674`）

本票此前**无法验收**的原因很硬：`hutao.pmx` 实测 **0 个 SDEF**，8 份旧样机全是 BDEF1/2/4
⇒ 仓库里**没有任何能触发这条缺口的资产**。现在补上了，两条路里我们选了 **(a) 写侧支持 SDEF**：

* **为什么选 (a) 而不是 (b) 手写 patch 脚本**：(a) 的改动只有 4 行（`src/io/pmx_file.cpp` 的
  `put_vertex` 里 SDEF 从 `fail` 改成写 2 骨索引 + 权重 + C/R0/R1），而且资产从此**由生成器产出**：
  确定性、进 manifest、进 README 记账、``mmdm generate_fixtures`` 一条命令可重建、两次生成逐位相同。
  (b) 会产出一份**生成器造不出来**的资产（谁都不知道它怎么来的、下次怎么重建），
  与"样机都由代码写死（CONTEXT.md）"的纪律直接冲突。本轮**只做了 SDEF**，QDEF 仍然拒绝写
  （没有采集需求，多写一种类型 = 多一个没有真值对着的格式）。
* **新资产**：`assets/fixtures/sdef-skin.pmx` + `sdef-skin.vmd`（★ 真实 MMD 载入**未验证**，见下）。
  两骨手肘：`全ての親` → `腕元` → `肘`。
* ★ **孪生顶点设计（这份资产的关键）**：**顶点 21 = BDEF2(0.5/0.5)**、
  **顶点 22 = SDEF(0.5/0.5)**，两者**静置位置 (0.35,1,0)、骨 (1,2)、权重逐位相同**，
  只有蒙皮类型与 9 个 float 的 C/R0/R1 不同（用例逐位断言过）。
  ⇒ 真值里 **v21 与 v22 的世界坐标差 = SDEF 补正本身**，不需要任何"挑哪个姿态/归一化"的假设。
* **C/R0/R1 的取值与理由**（照 saba = MMD 语义，`PMXModel.cpp:396-410` 与 `:1032-1060`）：
  `rw = R0*w0 + R1*w1; R0' = C + R0 - rw; cr0 = (C + R0')/2; p' = rot_blend·(p − C) + (M0·cr0)·w0 + (M1·cr1)·w1`。
  mmd_tools 的 `core/sdef.py` 是同一个公式，且它**导出** SDEF 顶点时用的就是 C = 中心、R0 = R1 = 顶点静置位置。
  所以这里取 **C = 肘 的静置原点 (0.5,1,0)**、**R0 = R1 = 顶点静置位置 (0.35,1,0)**（`make_sdef_skin()` 的注释里可复核）。
* **为什么这份资产能触发蒙皮差异**：SDEF 与 BDEF2 只在"两根骨的**相对旋转**大"时分开，
  而动作把 `肘` 逐帧转 0°→120°（每帧 3°、41 个键 ⇒ 插值不参与，plan §17 的有效条件），
  孪生顶点离关节 0.15~0.35 ⇒ 90° 附近两条公式的差就是同一个量级。
* **我们这一侧的预期**：SDEF 目前按 BDEF2 求值（`src/eval/skinning.cpp:56`），
  所以 dump 出来 **|v21 − v22| 恒为 0.000000000**（帧 0/15/20/29/40 实测）。
  ⇒ 只要真值里它不是 0，这条缺口就被量出来了，且量出来的是"MMD 相对我们"的净差。
* **采集配置**（可直接用）：`.dsh/ground/collect/sdef-skin/mmd_oracle_collect.config.json`
  （帧 0..40、`vertices="all"`、`bones="all"`；24 顶点 × 41 帧 ≈ 984 行顶点产物）。
  步骤见 `.dsh/ground/collect/README.md` §3.6。
* **读回来的独立核验**（"读回来确实是 SDEF 顶点"）：
  1. `src/fixtures/probe.cpp` 的**独立字节校验器**（`case 3` 按 SDEF 布局跳字节）在生成时逐字段比对；
     本轮还给它**补了 C/R0/R1 的逐字段比较** —— 只比 `type` 的话"少写 36 字节"可能被下一次 count 恰好抵消，
     变成假绿；
  2. `tools/pmx_strict_parser.py` 判 `sdef-skin.pmx` "解析到 EOF 精确"（2041/2041）；
  3. `tests/test_c3c5_collect_assets.py` 里还有一份**独立的最小 PMX 遍历器**，逐位读出
     `顶点 22 的类型字节 = 3、C=(0.5,1,0)、R0/R1=(0.35,1,0)`，并断言顶点 21 是 BDEF2 且与它静置位置逐位相同。
* **未证项（必须记账）**：
  1. ★ **`sdef-skin.pmx` 未经真实 MMD 载入验证**（我们这一侧只有独立解析器 + 自己的读侧都接受，
     而"多个独立实现都接受 ≠ 目标实现接受"，plan §20）。采集前**必须**先在真实 MMD 里载入一次；
     `.dsh/ground/collect/README.md` §1 就是这一步。
  2. 真实 MMD 的 SDEF 是否真的按上面那条公式算，**没有证据**（那条公式来自 saba 与 mmd_tools 的独立实现，
     两者一致不等于 MMD 一致）。这正是这份数据要判的。
  3. **`src/io/README.md` 的「SDEF/QDEF 只读」一节现在过期了**（写侧已支持 SDEF）。
     那一行不在本轮的边界里（边界只给了 `src/io/pmx_file.*`），**留给读侧/写侧的 owner 改一行**。

---

## Comments

### 2026-09-28 · **已判：公式是对的；我们的偏差恰好是 |v21 − v22| 本身（最大 0.0716）**（recon2 对账；数据 `.dsh/ground/collect/sdef-skin/out`）

前置核对（全部通过）：`sdef-skin.pmx`（`2e2feea9…`，2041 B）与 `sdef-skin.vmd`（`d8dcf289…`，4625 B）的 path + sha256 与实体文件一致；帧 0..40 连续、无重复、无 NaN；骨骼 123 行 + 顶点 984 行。

1. **`buffer` 下标 ≡ PMX 顶点号（如实测确认）**：用独立 PMX 解析器读出 24 个顶点的静置位置 / 骨 / 权重，再对 24×24 全排列扫描"用真值骨矩阵按蒙皮方程预测"的残差：恒等映射是**唯一**最优（次优比它大 ≥0.1）。且在承认下方第 2 条的 1 帧错位、并对 type-3 顶点用 saba 的 SDEF 公式后，**24 顶点 × 41 帧全部复现到 1.353e-07**（v22 单点 4.77e-08）。
2. ★ **`oracle.vertices.jsonl` 的顶点采样比 `oracle.jsonl` 的骨骼采样晚 1 帧**：真值满足 `V(f) = skin(A(f−1))`，f=1..40 的最大误差 **8.142e-08**；同帧读法则是 7.5e-02。三个采了顶点的数据集**都是**这个关系（`sdef-skin` 1.35e-07、`deform-after-physics` 8.14e-08、`ik-vertex-window` 7.19e-08）。→ 顶点级对账必须显式处理这个错位（`ik-vertex-window` 的**首帧 f=15** 还是坏样本，见票 16 的 Comment）。**这一条不是票 14 的结论，但它影响票 14 的读数**：本 Comment 里"帧 f"的肘角指的是**姿态帧 f−1**（f=15 → 42°、f=29 → 84°）。
3. **真值 `|v21 − v22|`**（v21 = BDEF2 0.5/0.5、v22 = SDEF 0.5/0.5，同静置位置 (0.35,1,0)、同骨对 (1,2)、C=(0.5,1,0)、R0=R1=(0.35,1,0) —— 这些都用独立解析器逐位读过）：f0 / f1 = 0，之后单调增长 —— f2 5.1e-05、f15 **9.963e-03**、f29 **3.853e-02**、f40 **7.163e-02**；方向 ≈ (+0.934,+0.358,0)@f15 → (+0.743,+0.669,0)@f29 → (+0.707,+0.707,0)@f31（肘 90°），即 **SDEF 把 v22 沿 −方向拉回肘（修正 BDEF2 的塌陷）**，全程不反向。
4. **我们现有公式（saba / mmd_tools 那份，saba `PMXModel.cpp:1032-1056` + 读入变换 `:396-410`）复现真值 v22 到 4.77e-08** ⇒ 票面 §1 引的那条公式**是对的**。**注意必须带上 saba 读入时的 `rw / R0' / cr0 = (C+R0')/2` 那一步**：把 PMX 里的 R0/R1 直接喂进运行期公式（跳过读入变换）会差 **0.15**，比 BDEF2 还糟。
5. 我们这一侧（`dump_bones --vertices`，`skinning.cpp` 按 BDEF2 求值）：`|v21 − v22|` **恒为 0.000e+00**（41 帧实测）⇒ 与真值的偏差**恰好等于** `|v21−v22|`。

**结论：公式对不对 —— 对（saba/mmd_tools 那份，且要带读入变换）；差多少 —— 我们错 9.96e-03（f15）/ 3.85e-02（f29）/ 7.16e-02（f40），方向与我们缺失的那一项一致 ⇒ 同量级、同方向，净差就是省掉的那一项本身。** 票面 §1 的预测（"我们按 BDEF2 求值 ⇒ |v21−v22| 恒为 0"）**成立且被真值量化**。

**翻盘条件**：① `sdef-skin.pmx` 被改过（本次模型/动作 sha256 与 provenance 一致）；② 顶点 21/22 的静置位置/骨/权重不再逐位相同，或 C/R0/R1 不是上面那三个值；③ 若将来发现 MMD 的 SDEF 其实是另一条公式（本次它被复现到 4.8e-08，所以只剩"同一结果族"的可能，例如等价的四元数写法）。

