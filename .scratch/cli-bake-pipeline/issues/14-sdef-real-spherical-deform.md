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
