# H2 oracle 资产（真实 MMD 采集）

这个目录放的是**票 09 的 H2 对照数据**：用 MMDBridge 的 `get_bone_matrix` 在**真实 MikuMikuDance**
里逐帧采集自造样机的骨骼世界矩阵，供 `scripts/h2_compare.py` 做量级对比。

> **已采集（collected: true，票 13/19/28/48/58）**：**八份自造样机的骨骼级真值 + 八次顶点级采集已入库**
> `assets/oracle/{single-body-drop,single-joint-pendulum,single-leg-ik,chain-hang,ikon-nocam,ikoff-nocam,append-translate,t11-two-key-attribution}/oracle.jsonl`
> （MMDBridge 1.2.4 + MMD v9.32 x64，帧范围见下面的记账表，共 **1583 骨骼样本**；
> 最后四份是**票 28**（collect2「`-nocam`」**干净 IK 真值**）、**票 48**（`collect/append-translate` 的 移動付与 真值）与**票 58**（`collect/t11-two-key-attribution` 的「插值曲线归属」真值）入库的 —— 票 28 的两份与票 58 那份都用 `single-leg-ik.pmx` 作载体
> （IK 段全 on / 全 off、零相机键）。**为什么需要它们、入库时改了什么（票 28 = 只改一处；票 48/58 = **零改动**），见下面「票 28」/「票 48」/「票 58」三节**），
> 以及 **8 次顶点级采集**（`chain-hang-vertex-0/-0-another/-1`、`single-leg-ik-vertex-0/-1`、
> `single-leg-ik-vertex-full-0/-1`，各帧 0 的 2 或 24 个顶点；**票 48** 的 `sdef-skin/`（24 顶点 × 帧 0..40 = 984 样本）；**顶点级的语义与坑见下面「使用须知」**）。
> 机器可见的标记在 `status.json`（`collected: true`）。自造样机是我们自己的资产 ⇒
> 按 ADR-0005 **可以进仓库**；入库前已逐字节核对"用户当时载入的模型/动作 == 仓库里这份"
> （`provenance.json` 里的 sha256 与 `assets/fixtures/` 实际文件逐项相同，
> 且 `assets/fixtures/manifest.json` = `4bda8ad7b43340bc0b737f3d9975d7fbc596fe5387a1779f67617396f5959eac`）。
>
> ★ **更正（票 28 记账，别把它当失败）** ★ 上面那个 manifest 摘要是**当时**的值（15 条样机）；
> 票 26 之后 `assets/fixtures/manifest.json` 是 `6c7dd0fe456bed7e6d95f6fdd921a131943b858e19f815fb97e3426c2bd04ecf`（34 条）。
> manifest 摘要**只是诊断量**（见 `tests/oracle_common.py`：样机集合变大**不是**失败），
> 真正钉住入库真值的是**逐条 provenance 的 path + sha256**。
>
> **注意 `collected: true` 不等于"默认调用的 H2 会 PASS"**：
> `scripts/h2_compare.py` 的**默认** oracle 路径是单文件 `assets/oracle/oracle.jsonl`，
> 它仍然不存在（第三方 `hutao` 样本只能待在仓库外 `.dsh/ground/oracle/`）。
> 跑真值要**显式**给路径：`--oracle assets/oracle/chain-hang/oracle.jsonl`；
> 不给 `--oracle` 时仍然是 rc=3 / `NOT_EXECUTED` —— 这是正确状态，不是缺陷。
>
> **真实数据还采到过一份第三方模型的**（MMDBridge 1.2.4 + MMD v9.32 x64，`hutao` + `tok.vmd`，
> 帧 0..120 @30fps，250 骨 × 121 帧 = **30250 样本**）：因为 `hutao.pmx` 是第三方模型（ADR-0005），
> **它只能放在仓库外**（`.dsh/ground/oracle/`）。
>
> 目录里的 `synthetic/` 是**合成对照**（负向自证），**不是** MMD 数据。

## ★ 使用前必读：saba 的适用域（plan §17）★

**saba 不是通用 oracle。** 它有**两个自己的**偏差，都写在这里（票 18 之后补第二条）：

1. **布局**（下标错）：saba 与 nanoem 把骨骼键的 64 字节插值块**只读前 16 字节**
   （saba `VMDAnimation.cpp:20-29`、`:447-450`），而我们与 `mmd_tools` 读的是**真实布局**
   （块起点 0/16/32/48、块内 stride 4；票 10 独立核对 `mmd_tools` 的 `vmd/importer.py:498/547`）。
2. **归属**（票 18 新增）：saba 的 `VMDNodeController::Evaluate` 取的是**左端点键** `key0` 的曲线，
   而真实 MMD（与 `mmd_tools`）用**右端点（目标键）**的曲线。

> **★ 修正一条概括（2026-09-28，重锚时实测）★** 上面第 1 条曾经被概括成「两者只在**线性/默认曲线**上
> 读的是同一份数据」——**这句话是错的**（或者说只在"稠密动作"这个前提成立时才成立）：
> 默认块 `(20,20,107,107)` 里，平移 Z 与旋转的 x1 位正好是**填充字节**，saba 照样把它读成 0。
> 实测：把 append-chain / chain-hang 样机的曲线**全部换成默认曲线**之后，saba 仍差
> **0.1139 / 0.0363**（与本仓库 285eed8b 那代基线记录的同源偏差一致）。**稀疏动作不行**。
> 另外"排除 86 根骨后 0/85,116 / 2.57e-06"那个数是**Blender 对照**（票 12 的表），不是 saba 对照 ——
> 当时被转记到 saba 名下，这里一并更正（saba 在稠密 `tok-baked-hutao.vmd` 上确实能对齐，但原因是
> **每一帧都有键、插值根本没被求值**）。

**真正的适用域（两条等价条件，取一即可）**：

| 条件 | 为什么有效 | 实测 |
|---|---|---|
| 动作**每帧都是关键帧**（插值不被求值） | 曲线读成什么都无所谓 | 稠密 `tok-baked-hutao.vmd`：saba 对齐（票 04 的 oracle 用例全绿） |
| 输入被构造成**两种读法读到同一组曲线**（且每键相同 ⇒ 归属也不参与） | saba 与我们的读法同解 | `tests/test_04_eval.py::dual_read_block`：全区间 **0 个超差样本 / worst 1.49e-05** |
| （反面）稀疏 + 非默认曲线的真实动作 | —— | `tok.vmd` 帧 69..75：**1614/1750 超差、最大 2.217** |

> **saba 只在"插值曲线不参与结果"或"两种读法同解"的输入上是有效 oracle；任何依赖插值曲线的量
> （位置/频率/衰减/相位）在别处不许用 saba 判定** —— 它与我们（与 `mmd_tools`）读的不是同一份数据。

推论：拿 saba 当 H2/求值的替身时（本目录 `synthetic/` 的合成基线就是这类用法），**必须同时声明它落在上面哪一条**；
对真实 MMD 数据则不受此限 —— **MMD 本身才是正确的仲裁者**（真数据落点见仓库外的
`.dsh/ground/oracle/oracle.jsonl`，第三方模型资产只放仓库外）。

## ★ 有两类真值：骨骼级 / 顶点级 —— 各判各的 ★

采集器 `scripts/mmd_oracle_collect.py` 能产**两类**真值。**默认只产骨骼级**：顶点模式默认关，
所以老流程的产物与记账**一个字节都不变**。

| 真值 | 采集 API（真 MMD） | 产物 | **适用判定量** | 看不见什么 |
|---|---|---|---|---|
| **骨骼级** | `get_bone_matrix(at, bone)`（`mmdbridge/src/d3d9/d3d9.cpp:1327`） | `oracle.jsonl`（`{"frame","bone","idx","m"}`） | **物理振幅 / 衰减时间常数 / 主频**（`h2_compare.py` 的表 A/表 B 就是这套）、骨骼 FK/IK 的世界矩阵结果 | **顶点蒙皮**：SDEF、顶点级形变一律看不见（骨骼矩阵里没有顶点） |
| **顶点级** | `get_vertex(buf, vpos)` + `get_vertex_size(buf)` + `get_vertex_buffer_size()`（`d3d9.cpp:840-861`，pybind 注册 `:1513-1515`） | `oracle.vertices.jsonl`（`{"frame","buffer","vertex","p":[x,y,z]}`） | **逐顶点位置**：蒙皮 / 形变（SDEF 的 C/R0/R1 补正、形态 key 的位移量）——「顶点 0 沿 +Y 0.05、顶点 5 沿 −Y 0.05」这类**设计值**可以用它变成**数值** | 骨骼通道（要骨级就另采一份） |

两条**不能互相顶替**：骨骼级看不到蒙皮；顶点级不给你骨骼通道。

★ `buf` **不是**模型实例序号：它是本帧 finish 的**顶点缓冲**下标（`d3d9.cpp:840-843` 返回
`finish_buffer_list.size()`；`bridge_parameter.cpp:5-20`）。所以顶点产物**每行都带 `buffer`**，
配置用 `vertex_buffers` 指定；`p` 是**变形之后**的世界坐标。

怎么开、体积警告（`hutao.pmx` 全顶点 18609 × 121 帧 ≈ 225 万行）、以及「先导 1 帧对编号」的做法见
[docs/mmd-oracle-refresh.md](../../docs/mmd-oracle-refresh.md) 的「顶点模式」小节；
实现与「默认行为逐字节不变」的用例见 `tests/test_09_oracle_vertices.py`。

### ★★ 分析时必须遵守的三条（票 27 实测）★★

采集器把这**三条**已经**机器可读**地写进 `provenance.json` 的 `vertex_stream` 块；分析侧照它办 ——
它们不是“注意事项”，不照做会得出**错误结论**（而不是“数据缺失”）：

1. **顶点流比骨骼流晚 1 帧**：三份带顶点的真值都满足 `V(f) = skin(A(f-1))`（残差 **8.14e-08 /
   7.19e-08 / 1.35e-07**），按**同帧**读则差 **2.6e-02…4.95e-01**（两个数量级）。
   ⇒ **顶点第 f 帧对应骨骼第 f-1 帧**（`vertex_stream.lags_bone_stream_by_frames = 1`）。
   > **未证**：这条到底是“采集器读的时机”还是“MMD 的渲染相位”，本数据**分不出来** —— 别猜。
2. **顶点窗口的第一个采样可能是残留**：`ik-vertex-window` 的首帧 f=15 不匹配任何姿态（最好 **0.468**，
   疑似导出前缓冲区残留）⇒ 分析时**丢弃那一帧的顶点采样**（`first_sample_is_garbage = true`、
   `first_sample_frame` = 本次 StartFrame）。**属正常，不是采集失败**；骨骼级采样不受影响。
3. **帧 0 的物理状态是历史量**：`pendulum-free` 的帧 0 已经带着 **−1721 单位/s** 的速度
   （隐含 a ≈ −80.2，不是干净的 g=98）；`single-body-drop` 的帧 0 已经落地静置。
   ⇒ **别把帧 0 当初始条件/基准** —— 除非采集时确实做过“reset 物理 → 播到第 0 帧 → 再导”
   （按键路径见 `.dsh/ground/collect/README.md` §7.4 与 `docs/mmd-oracle-refresh.md` §3.3）。
   我们这一侧“帧 0 是否从动画姿态起步”仍是**未决的语义选择**（plan §15.2 第 3 条）：
   裁决之前**两侧都不许写成普遍口径**。

> 另外两条同源的纪律（细节见 `docs/mmd-oracle-refresh.md` §3.4 与 `.dsh/ground/collect/README.md` §7.5）：
> **模型动作文件里不许有相机帧**（非空相机段会让 MMD 读不到其后的段，IK 段就在其后；仓库里 9 份
> 带相机段的样机 VMD 已列清单）；**开关值必须机器可读**（配置写 `switches`，采集器原样抄进 provenance）。

### ★ 顶点级真值的**使用须知**（票 19 在入库的 7 份真值上实测；7 份 / 62 个顶点逐点复现，最大误差 4.27e-08）★

1. **`p` 是「变形之后的世界坐标」，不是「形态偏移」。** 判形态/蒙皮时必须按
   `world = Σ_i w_i · (M_i^cur · M_i^rest^-1) · (v_rest + w_morph · offset)` 算 ——
   **逆绑定**与**多骨混合**都在里面。实测（`single-leg-ik` 的形态 `テスト押上`）：
   * 顶点 0 偏移 `(0,+0.05,0)`，它是**单骨权重 w=1.0** ⇒ 世界位移**逐位**等于 `(0,+0.05,0)`；
   * 顶点 5 偏移 `(0,-0.05,0)`，它是 **4 骨权重**(0.4/0.3/0.2/0.1) ⇒ 世界位移是 `(0,+0.04,0)`，
     **不是** −0.05：多骨混合把偏移**缩放（这份姿态下等效 ×0.8）甚至反向**，系数随骨姿态变，不是常数。
   * ⇒ **只有单骨权重(w=1)的顶点，世界位移才逐位等于形态偏移**；多骨顶点必须用上面的公式，
     否则会得出「形态错了」的**错误**结论。
2. **`buffer` 下标 ≡ PMX 顶点号**（这两份样机上恒等）：`single-leg-ik-vertex-full-0` vs `-full-1`
   两份「全缓冲」真值里 **24 个顶点只有 2 个不同**（正是形态表列出的 0 与 5），其余 **22 个逐位相同**。
   ⇒ 可以直接拿顶点号对 PMX 的顶点表（前提是 `buffer` 与模型一一对应，见上面「`buf` 不是模型实例序号」）。
3. **运行间噪声 = 0**：`chain-hang-vertex-0` 与 `chain-hang-vertex-0-another` 的
   `oracle.jsonl` 与 `oracle.vertices.jsonl` **逐字节相同**。所以 `chain-hang-vertex-1`（早 34 秒那次）
   与 `-0` 的差异**不是噪声**，而是**状态差**：那份的**骨矩阵**（`oracle.jsonl` 的 sha 就不同）与
   **形态权重**都和 `-0` 不同 —— 按上面的公式，`-0`/`-another` 是 `w_morph=0`、
   `-1`/`-full-1` 是 `w_morph=1`，两次都能逐点复现到 1e-8。
4. 这 7 份**只采了帧 0**（`frames 0..0`）。要判「逐帧蒙皮」需要另采多帧；且在**IK 开关语义**
   （票 19 第 2 节）定案之前，腿链顶点会被那条分歧主导。

### ★ provenance 的两代形状（只有一条版本轴：`schema`）★

| `schema` | 谁 |
|---|---|
| `"mmdm.oracle.provenance/1"` | **18 份已入库的记账**（6 骨骼级 + 7 顶点级 + `synthetic/` = 票 27 之前那 14 份；
票 28 新加的两份 = `ikon-nocam` / `ikoff-nocam`，它们的 `provenance_sha256` 钉在 `status.json` 里）——
它们是本目录的记账，**不许被悄悄升版**（字节都钉在下面的记账表里） |
| `"mmdm.oracle.provenance/2"` | 采集器 `scripts/mmd_oracle_collect.py` **现在**写的形状（多了 `switches` 与
`vertex_stream` 两个机器可读块）；根下的 `provenance.template.json` 也是 `/2`。
★ **入库的第一份 `/2` 是票 58 的 `t11-two-key-attribution/`**：`switches` 在、`physics_reset` 是布尔（这份是 `false`）、
`collector_sha256` / `collector_path` 在、配置 `vertices: "none"` ⇒ **没有** `vertex_stream`（合法的「没有那条流」，
不是漏记）—— 读侧对它是**按 `/2` 校验**（`check_provenance_schema` / `check_provenance_inputs` 有牙），
不许当成 `/1` 的 UNKNOWN |

读侧（`tests/oracle_common.py` 的 `provenance_switches` / `provenance_vertex_stream`）**同时接受两代**，
而且：`/1` 的开关值与顶点流事实一律是 **UNKNOWN（未知）**，**不是** `null` ——
`null` 在 `/2` 里的意思是“采集时**确实没声明**”，两者混起来就把“不知道”读成了“当时是关的”。
`/2` 缺 `switches` 块、或采了顶点却没有 `vertex_stream` ⇒ 读侧报问题（清单要求把开关值写进配置）。

## 目录内容

| 路径 | 是什么 | 能不能进仓库 |
|---|---|---|
| `status.json` | 机器可见的采集状态（现在是 `collected: true`，见下面"collected 翻转"那条） | 是 |
| `provenance.template.json` | 采集时 `provenance.json` 的字段模板（**`/2`**：`switches` 是每份必填、`vertex_stream` 采了顶点就必有；缺字段的后果写在文件里的 `_template_note`）+ 当前自造样机的 sha256 | 是 |
| `oracle.jsonl` | **真实 oracle 的落点；现在不存在**（`h2_compare.py` 的默认 `--oracle`） | 采集后是（只放自造样机） |
| 同目录的 `provenance.json` | 采集脚本自动写出：MMDBridge/MMD 版本、样机与动作路径 + sha256、帧范围、执行人、时间、`manual_step: true`；**`/2` 起**还有 `switches`（开关值逐字副本）与（采了顶点时的）`vertex_stream` | 是 |
| `oracle.vertices.jsonl` | **顶点级真值的落点**（只在配置了 `vertices` 时产出；现状：仓库内不存在） | 采集后是（只放自造样机） |
| `synthetic/` | 合成对照（六组），证明比较器会 FAIL 也会 PASS | 是（**注明是合成**） |

采集的样机**只能是自造样机**（`assets/fixtures/` 里那一套，由 `mmdm generate_fixtures` 生成，
不含任何受作者 EULA 限制的第三方模型）——ADR-0005 的「模型资产不进仓库」说的是第三方资产。

## 采集 / 刷新流程（人工步骤，不进 CI）

完整步骤见 **[docs/mmd-oracle-refresh.md](../../docs/mmd-oracle-refresh.md)**。摘要：

1. 把 `scripts/mmd_oracle_collect.py` 复制到 `<MMD>/mmdbridge_scripts/`；
2. 在 MMD 里载入 `assets/fixtures/chain-hang.pmx` + `chain-hang.vmd`；
3. MMDBridge 插件设置里选这个脚本、StartFrame=0、EndFrame=60、**ExportFPS=30**；
4. 点「渲染到 AVI 文件」（脚本只在 AVI 导出期间被调用）；
5. 把产出的 `oracle.jsonl` + `provenance.json` 放进本目录，并把 `status.json` 改成 `collected: true`；
5b.（**可选**，只在要判蒙皮/形变时）配置里设 `vertices`，导出后额外得到 `oracle.vertices.jsonl`
    —— 体积与编号注意事项见上面「两类真值」与 refresh 文档的「顶点模式」小节；
6. 记账：在本文件下面的表里补一行 sha256。

**为什么必须人工**：MMDBridge 是 MMD 的 D3D9 GUI 插件，脚本由它的 `Present` 钩子在
「RecWindow（AVI 导出窗口）存在」期间调用（`D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:115-131`
与 `:2425-2501`）。没有 MMD 的 GUI 会话就没有 `RecWindow`，脚本一辈子不会被调用。
所以 `scripts/mmd_oracle_collect.py` 在普通解释器里**故意** rc=3 明确失败。

## 记账表（采集后由人工补全）

| 文件 | 样机 + sha256 | 动作 + sha256 | 帧范围 | MMDBridge / MMD | 执行人 | 采集时间 | oracle.jsonl sha256 |
|---|---|---|---|---|---|---|---|
| `single-body-drop/oracle.jsonl` | single-body-drop.pmx `00045dd945e2fd381d92356d7b0bc8ffcd310235d4f9449b4c9aabfb736b1765` | single-body-drop.vmd `2b453164b15c39cdf274f1aec16fe5c0de7d3f45d1483bfe9f2a1d46c29387f2` | 0..30 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T23:39:37Z | **93 样本（3 骨 × 31 帧）**，sha256 `92538a98353bcc119bb79ac42b73c4f164dcf7e5bda511f203cdaa66cb3ee8ed`；provenance `2d6627dfcafd39b9895536daaa875bdad47b793a9b94e0c440bda29a85a9828a` |
| `single-joint-pendulum/oracle.jsonl` | single-joint-pendulum.pmx `04ee089194523b64d0ff3e64b05d6d0ed745a77bd9bc45d2adf842c30deb00f9` | single-joint-pendulum.vmd `2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25` | 0..40 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T23:40:52Z | **164 样本（4 骨 × 41 帧）**，sha256 `d74b78d5af28d20b026c47171ae4842eda2fcdc396f84f12a75353587ade4455`；provenance `df104eba9bbc250b85bb51320e0c06961449484396d1f96f1ddc52dcc03214f7` |
| `single-leg-ik/oracle.jsonl` | single-leg-ik.pmx `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d` | single-leg-ik.vmd `b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7` | 0..30 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T23:42:06Z | **186 样本（6 骨 × 31 帧）**，sha256 `885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2`；provenance `532adcb362c101d5a70f41cda8a2d269305518e265574f2285a3b5f69c0ca364` |
| `chain-hang/oracle.jsonl` | chain-hang.pmx `d97374c95511b6db642b8e8aa8e5ef8f75b8d41f881a6359371aaac2325313da` | chain-hang.vmd `6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de` | 0..60 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T23:43:31Z | **427 样本（7 骨 × 61 帧）**，sha256 `3f348c18492fb9e67e3565c602ff24ac3d3cc39e2c81da8a29c7e6e57782487b`；provenance `e8d40ee32e299d561a83f892639e579b31a165653f688808386bb0badcdf4681` |
| `ikon-nocam/oracle.jsonl`（**票 28**） | single-leg-ik.pmx `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d` | 采集时喂给 MMD 的 `ikon-nocam.vmd`（0 相机键、IK 段**全 on**）`996e163ece356f12e553fe6303ce300c3ac7fd267ae63328a1dda7c3270b3a5c` = 仓库样机 `assets/fixtures/ik-toggle-on-nocam.vmd`（**逐字节相同**，386 字节） | 0..30 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-28T03:40:00Z | **186 样本（6 骨 × 31 帧）**，sha256 `885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2`（**与 `single-leg-ik/oracle.jsonl` 逐字节相同**）；provenance `fe62f642afd1ea246af8384b3cb93b78456547b6fb83b4aa704f943f8af0da27`（/1；源 provenance `8a3a724d706eecce2b56ec2f6b54293e4bf2224cbd14c7a3a5edddcff30cf2f8`） |
| `ikoff-nocam/oracle.jsonl`（**票 28**） | 同上 | 采集时喂给 MMD 的 `ikoff-nocam.vmd`（0 相机键、IK 段**全 off**；与上一份只差 3 个 IK 位）`aabae791aaf44fdc0e8ef2e80a8670988ac76c6f7ac801a3872ecda81707d4ea` = 仓库样机 `assets/fixtures/ik-toggle-off-nocam.vmd`（**逐字节相同**，386 字节） | 0..30 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-28T03:35:26Z | **186 样本（6 骨 × 31 帧）**，sha256 `c5fdeb2e5b4388f1cae48fa82782e168ef54f3c1d01ade8951625bb8498a490d`；provenance `2ee64b196a398a29ec3bae0e624a55a50d1a31a26f1f14042b5f2f33eba3f507`（/1；源 provenance `ef1339979b7e6e668a6dc17e301c25247715b8e33714a8c0e8b781ae382eb6ed`） |
| `append-translate/oracle.jsonl`（**票 48**） | append-translate.pmx `cda86219d76119d9a7edeb4af87a78f0afae4892727f85592e169c3b344c648e` | append-translate.vmd `c32657511611a90af3601919c0e11dc10641dafe4362fa74d5e4a8e1096ff303` | 0..30 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-28T03:08:23Z | **155 样本（5 骨 × 31 帧）**，sha256 `153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792`；provenance `5a48108224bb0e49cfceaec52ea0c6b5a75b002b86885d089850d969ed0e4fc0`（**零改动**：入库副本与采集现场逐字节相同） |
| `t11-two-key-attribution/oracle.jsonl`（**票 58**） | single-leg-ik.pmx `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d` | two-key-attribution.vmd `ff9d72d4c91324790cf72afd3bf802079323f97ba15853e7b14aeca94eef0334`（帧 0/30 两块**故意不同**） | 0..30 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-29T16:04:53Z | **186 样本（6 骨 × 31 帧）**，sha256 `2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2`；provenance `ac64f0a10691e68881532207c5532fc598a3f87ee3f22998151d7ed6719394ad`（**第一份 /2**；**零改动**：入库副本与采集现场逐字节相同） |

**顶点级真值**（每个目录 = 一次采集运行；`oracle.jsonl` 是同一帧的骨骼级 dump，用于核对骨姿态）：

| 文件 | 样机 + sha256 | 动作 + sha256 | 帧范围 | MMDBridge / MMD | 执行人 | 采集时间 | oracle.vertices.jsonl sha256（+ oracle.jsonl / provenance） |
|---|---|---|---|---|---|---|---|
| `chain-hang-vertex-0/` | chain-hang.pmx `d97374c9…325313da` | chain-hang.vmd `6293cb57…7cb370de` | 0..0 @30fps（帧 0，骨架 7 骨） | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T23:54:02Z | **indices [0,5]，2 样本**，`668081e8411c87b5da38bf5c4381e4cac76dba39a0c49e9a35407db06b3c41b4`；oracle.jsonl `fd04137d16410b4c8627c81eba3041a0c27425be6cbde3425d36f9cf43c16913`；provenance `83809cfb3cd9c6124d270638607806aa57b517e7b6cf51486a4bc5d2f0f08d6b` |
| `chain-hang-vertex-0-another/` | 同上 | 同上 | 0..0 @30fps | 同上 | Koracan | 2026-09-27T23:57:11Z | `668081e8411c87b5da38bf5c4381e4cac76dba39a0c49e9a35407db06b3c41b4`（**与 `-0` 逐字节相同 ⇒ 噪声 0**）；oracle.jsonl `fd04137d…43c16913`（同）；provenance `60914a2cc4bd713358e2377151a9caf276ade059d992f72ee1ae0edb1b20eb87` |
| `chain-hang-vertex-1/` | 同上 | 同上 | 0..0 @30fps | 同上 | Koracan | 2026-09-27T23:53:27Z | `7f8be905ae09eb03891f5fb8f5b662567d3dc669d79e18c0b3e95be56a8aa93f`（**与 `-0` 不同：状态差，不是噪声**）；oracle.jsonl `6b0cd2c1e083d84288202c058318349f8f3a57ee07f535535d86850df300cc41`；provenance `b1fd270f6b6a2fbee625f3b366aa6b77ac85703029c01fc5e25563c2b28305b6` |
| `single-leg-ik-vertex-0/` | single-leg-ik.pmx `8d9bb787…785cc9d` | single-leg-ik.vmd `b8232d8c…022a4ce7` | 0..0 @30fps（骨架 6 骨） | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T23:58:34Z | **indices [0,5]，2 样本**，`6bffbd714ba9269a648a931c9eed163e85dfd1e0db686cdd7f779642405ce7cd`；oracle.jsonl `d05a3ed6a266962543ced11320cacd68a50aac89790790600252d96c3f1555f6`；provenance `f656a6e811bf453336d98f4648fcf66df78faa110077748b198f7bb982b2e811` |
| `single-leg-ik-vertex-1/` | 同上 | 同上 | 0..0 @30fps | 同上 | Koracan | 2026-09-27T23:59:03Z | `bbf049c5248a73cadcfdcbaec2ce84c15578a2d99de3c0bda38dec8227a90655`；oracle.jsonl `d05a3ed6…f1555f6`（**与 `-0` 相同 ⇒ 骨姿态相同，差异纯来自形态**）；provenance `e727b1409a717e164203374b7831adbb926f72d282b97097f3baa14d8d3e888d` |
| `single-leg-ik-vertex-full-0/` | 同上 | 同上 | 0..0 @30fps | 同上 | Koracan | 2026-09-28T00:02:48Z | **mode=all，24 样本**，`62098fd527ab7bbaed0fa423ab379556f19778fda1f916c221d0ac4c78ada6fe`；oracle.jsonl `d05a3ed6…f1555f6`；provenance `a433d9b401353c02d11dd115349a2d115dd2782e02a67b8d2ed0fd8b41e03f2d` |
| `single-leg-ik-vertex-full-1/` | 同上 | 同上 | 0..0 @30fps | 同上 | Koracan | 2026-09-28T00:03:18Z | **mode=all，24 样本**，`a2cccf13427e62fa3a4a53b5a43c97c107f032279fe7a75ba01d1b18e4dd461c`（与 `full-0` **只有顶点 0/5 不同**，其余 22 个逐位相同）；oracle.jsonl `d05a3ed6…f1555f6`；provenance `fa2a5a291471c19fff690049411cea434ebe3904b35edc6da21b81c6977c70de` |
| `sdef-skin/`（**票 48**） | sdef-skin.pmx `2e2feea9dbc4379468b4baf84f85f761d65af99098731486b9cb63d81a4bd09e` | sdef-skin.vmd `d8dcf289db147ac409010bdb942b1fee119efc1898e6b92c48499df28a4fb35e` | 0..40 @30fps（骨架 3 骨 × 41 帧 = 123 样本） | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-28T03:17:21Z | **mode=all，984 样本（24 顶点 × 41 帧）**，`7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa`；oracle.jsonl `67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0`；provenance `8d801e7b005fab0cdee39fce589a580c8597d135708f2417b8857293877fbdf7`（**零改动**：入库副本与采集现场逐字节相同） |

顶点级入库核验与骨骼级同一套门槛：provenance 里 4 个样机的 pmx + vmd sha256 逐项对上
`assets/fixtures/`（manifest `4bda8ad7…`），21 个文件复制后 `cmp` 逐字节相同。
用法与坑见上面「顶点级真值的**使用须知**」；完整语义验证见票 19。

### ★ 票 28：干净 IK 真值入库（`ikon-nocam` / `ikoff-nocam`）★

`.dsh/ground/collect2/` 那两份 **-nocam** 采集（仓库外）已经作为 `assets/oracle/{ikon-nocam,ikoff-nocam}/`
入库。它们证明的不是「腿在动」，而是**「真实 MMD 读到了模型动作里的 IK 开关轨」**：

| 入库目录 | 采集时的动作（= 仓库样机，逐字节相同） | 6 骨 × 31 帧上的实测（**读的就是这次入库的字节**） |
|---|---|---|
| `ikon-nocam/` | `ikon-nocam.vmd`（0 相机键、IK 段**全 on**）= `assets/fixtures/ik-toggle-on-nocam.vmd` | 左ひざ / 左足首 / 左つま先 的世界平移**随帧变化**（左ひざ 相对帧 0 的最大位移 **0.611088**）⇒ MMD **解了** IK |
| `ikoff-nocam/` | `ikoff-nocam.vmd`（0 相机键、IK 段**全 off**，与上一份只差 3 个 IK 位）= `assets/fixtures/ik-toggle-off-nocam.vmd` | 同一批骨的世界平移**逐帧恒等**（每根骨 31 帧只有 1 个位置）⇒ MMD **没有**解 IK（它读了 off 轨） |

（两份里 `左足` 的位置都恒等 —— 髋由父链决定，与票 19 的读数一致；`左足ＩＫ` 那份**目标骨**两份都在动，
因为它由骨键直接驱动。这些读数由 `tests/test_28_clean_ik_truth_ingest.py` 每次跑都从入库字节重算并断言。）

**为什么需要「干净」这一份**：带相机段的输入（`single-leg-ik.vmd`、`ik-toggle-{on,off}.vmd`）会让 MMD
读不到其后的 IK 段（非空相机段挡段，见票 24 / 25）—— 在那类输入上「腿动 / 不动」**分不出**「MMD 忽略 IK 轨」
与「IK 段根本没被读到」。去掉相机段之后这个歧义才消失，所以这两份才是**干净**的证据。

> 一条顺带的实测（**支持但不单独证明**「相机段挡段」那条归因）：`ikon-nocam/oracle.jsonl` 与既有的
> `single-leg-ik/oracle.jsonl` **逐字节相同**（同一个 sha256 `885dedc5…`）。两次输入的差别只在
> 相机段与 IK 位，而两次都是「MMD 全程解 IK」，所以骨矩阵相同 —— 要单独证明「挡段」得做同一动作
> ± 相机段的单变量对照（票 25 做过那样的对照，本目录不重复它是为了不做第二份活副本）。

**入库时改了什么（逐条，可机器核对）**：

1. `oracle.jsonl`：**逐字节复制**（`cmp` 无声）。
2. `provenance.json`：**只改一处** `motion.path` 的 **basename** —— 从采集现场的
   `.dsh/ground/collect2/<run>/<run>.vmd` 换成仓库样机 `assets/fixtures/ik-toggle-{on,off}-nocam.vmd`。
   换成的那份与采集时喂给 MMD 的那份**逐字节相同**（各 386 字节，`cmp` 无声），**sha256 也因此相同**
   ⇒ `motion.sha256` 原样保留，一个字节都没重算。
   **为什么必须改**：`tests/oracle_common.py` 的逐条 pin 门槛按 **basename** 在 `assets/fixtures/` 里解析
   （换机器 / 换 worktree 只有 basename 稳定）⇒ 留着采集现场的路径，仓库内的记账**只能报问题**
   （实测：verbatim 的那一份会让 `check_all_provenances` 报「样机目录里没有 ikon-nocam.vmd」）。
   除此之外，文件末尾追加了一段 `ingest` 记账（源 provenance 的 sha256、原始路径、只改了哪一处、为什么，
   以及 **schema 仍是 `/1`、不许升版**）；**其余字节与源文件逐字节相同** ——
   复现方式在 `tests/test_28_clean_ik_truth_ingest.py` 的 `reconstruct_source_provenance()`
   （源 = 把 `motion.path` 换回 `ingest.motion_path_as_collected`、删掉 `ingest` 块、按采集器自己的
   `json.dumps(indent=2, ensure_ascii=False) + "\n"` 重新序列化）。
3. **两代形状（★ 最容易读错的一处 ★）**：这两份是 **`/1`**（采集当时采集器还没有 `switches` / `vertex_stream`）
   ⇒ 读侧（`provenance_switches` / `provenance_vertex_stream`）一律 **UNKNOWN（未知）**，
   **不是** `null`、更不是「当时是关的」。它们的 `provenance_sha256` 钉在 `status.json` 里 ⇒
   谁把它们升成 `/2`（或改一个字节）**先红**。
4. **没有顶点流，为什么**：这两份是**骨骼级**采集（配置 `vertices: "none"`）⇒ 本来就没有顶点流，
   「顶点流比骨骼流晚 1 帧」那条纪律对它们**不适用** —— 是**没有那条流**，不是漏记。
5. **入库的意义（换机器）**：`.dsh/ground/` 在仓库外 ⇒ 干净真值以前只存在于仓库外，换机器就只剩 skip；
   入库后这份真值**连同它对应的样机字节**一起在仓库里（`motion.sha256` == 仓库样机的 sha256），
   由 `tests/test_28_clean_ik_truth_ingest.py` 每次跑都断言，**不依赖** `.dsh/` 在不在。

### ★ 票 48：两份采集入库（`sdef-skin` / `append-translate`）—— ★ 零改动 ★

`.dsh/ground/collect/{sdef-skin,append-translate}/out/**` 这两份采集的**模型与动作都是入库样机**
（provenance 的 pin 逐项对上 `assets/fixtures/`）⇒ 按 ADR-0005 可入库，已作为
`assets/oracle/{sdef-skin,append-translate}/` 入库。它们让两个用例**摆脱 (c)**（换机器不再需要 `.dsh/`）：

| 入库目录 | 入库的文件（逐字节复制） | 消费者（已改为读库内这份） |
|---|---|---|
| `append-translate/` | `oracle.jsonl`（155 骨骼样本）、`provenance.json` | `tests/test_c3_append_translate.py`（移動付与：付与親 的动画平移 × 付与率） |
| `sdef-skin/` | `oracle.vertices.jsonl`（**984 顶点样本**）、`oracle.jsonl`（123 骨骼样本 = 同一跑的伴生流）、`provenance.json` | `tests/test_14_sdef_real_spherical_deform.py`（读的是**顶点级**那份：`|v21−v22|` 的逐帧真值） |

**入库时改了什么：★ 什么都没改（零改动）★** —— 与票 28 的「只改一处」不同，这次两份 provenance 里的
`model` / `motion` 路径**本来就写着** `assets/fixtures/{sdef-skin,append-translate}.{pmx,vmd}`
（采集当时喂给 MMD 的就是仓库里这两份字节），`sha256` 也本来就命中 ⇒ **没有 `ingest` 块、没有旧→新**，
入库副本与采集现场那份**逐字节相同**（`cmp` 无声；sha256 见上表与 `status.json` 的 `provenance_sha256`）。
★ 先例的意义：**入库的改动可以为零** —— 后来人不必以为每次都要像票 28 那样改一处；判据是
「provenance 的 pin 能不能在仓库里解析到」，而不是「改过没有」。

**两代形状（★ 最容易读错的一处 ★）**：这两份也是 **`/1`**（没有 `switches` / `vertex_stream` 块）⇒
读侧一律 **UNKNOWN（未知）**，**不是** `null`、更不是「当时是关的」；它们的 `provenance_sha256`
钉在 `status.json` 里 ⇒ 谁把它们升成 `/2`（或改一个字节）**先红**。
`sdef-skin` 那一份**有** `vertices` 块（`mode=all`）却**没有** `vertex_stream` 块 ——
按 `/1` 的纪律，顶点流事实照样是 **UNKNOWN**（那份文件没记过），**不是**「没有顶点流」。

**顶点流适用与否**：`append-translate` 是**骨骼级**采集（配置 `vertices: none`）⇒ 没有顶点流
（**不是漏记**）；`sdef-skin` 采了顶点 ⇒ 「顶点流比骨骼流晚 1 帧」那条纪律**对它适用**，
`test_14` 的锚点表就是按 `V(f) = skin(A(f-1))` 位移对齐的（见该文件 docstring）。

**消费者改了什么（逐条）**：`test_14` 的 `TRUTH_SOURCE_REL` 从 `("collect","sdef-skin","out","oracle.vertices.jsonl")`
（现场相对路径）改成 `assets/oracle/sdef-skin/oracle.vertices.jsonl`；`test_c3` 的 `TRUTH_REL` 从
`("collect","append-translate","out","oracle.jsonl")` 改成 `assets/oracle/append-translate/oracle.jsonl`。
**两条用例的判据（sha256 钉 + 数值断言 + 反证）一个字都没改**，只换了「真值从哪来」。
⇒ `tests/test_ground_truth_location.py` 的 `REQUIRED_TRUTH_FILES` 里那两条也随之删掉
（它们不再是「本机有现场却少了文件」的入口）。


| ~~（旧的"未采集"行）~~ chain-hang 的行曾写 pmx `02b08eee0cf346a3b0654fb74cacdb89e3e7fac6e76871fdaddb3380b2c5f7c2` —— 那是 **t02c 重新生成样机之前**的 sha（票 13 核对时发现已过期，已按当前样机改正为 `d97374c9…`）。 | | | | | | | |
| **（仓库内：缺位）** | — | — | — | — | — | — | **`assets/oracle/oracle.jsonl` 不存在** ⇒ `scripts/h2_compare.py` 在仓库内仍是 **rc=3 / NOT_EXECUTED**（正确状态） |
| **（仓库外：已采集）** | hutao.pmx `bdb8fffde42f7527a72f31d670aed8245092a9991a78530a9104599e2a6b104f` | tok.vmd `7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184` | 0..120 @30fps | MMDBridge 1.2.4 / MMD v9.32 x64 | Koracan | 2026-09-27T22:45:47Z | **30250 样本（250 骨 × 121 帧）**；落在仓库外 `.dsh/ground/oracle/oracle.jsonl`（第三方模型资产不得入库，ADR-0005）；provenance 见 `.dsh/ground/oracle/provenance.json` |

### ★ 票 58：「插值曲线归属」的真 MMD 见证入库（`t11-two-key-attribution`）—— ★ 零改动 ★

`.dsh/ground/collect/t11-two-key-attribution/out/{oracle.jsonl,provenance.json}` 逐字节复制成
`assets/oracle/t11-two-key-attribution/`（模型 `single-leg-ik.pmx`、动作 `two-key-attribution.vmd` **都是入库样机** ⇒
按 ADR-0005 可入库）。它回答的是**票 18 那条语义在真 MMD 上到底成不成立**：

* 动作在根骨 `全ての親` 上**只有帧 0/30 两根键**，两根键的 64 字节插值块**故意做得不同**
  （键 0 = `(110,10,120,120)`，键 1 = `(10,110,20,120)`，四条通道都一样）⇒ 中帧姿态**只会匹配一种解释**：
  区间用**左端点**的块，还是**右端点（目标键）**的块。
* 这份是**第一份入库的 `/2` provenance**（`switches` = physics_enabled true / morph_weights 0 / ik_tracks untouched、
  `physics_reset=false`、`collector_sha256=674749c8…`、`vertices="none"` ⇒ 无 `vertex_stream`）；
  `model.sha256` = `8d9bb787…`、`motion.sha256` = `ff9d72d4…`（都命中 `assets/fixtures/` 里那两份字节）。
* **入库时一个字节都没改**（零改动；没有 `ingest` 块）—— pin 本来就指向 `assets/fixtures/` 的 basename。

**判据与读数**（消费者 = `tests/test_58_real_mmd_attribution.py`；读的就是入库字节 + 入库样机）：

| 量 | 实测 |
|---|---|
| **输入一致性**：帧 0 / 帧 30 上我们的 `dump_bones` vs MMD（`全ての親` 世界矩阵） | 旋转/平移**逐位相同**（测地角 0.000000000°）⇒ 输入一致，答案可比 |
| 帧 1..29：**我们（右键归属）** vs MMD，最大测地角 / 最大旋转分量差 | **0.033669°（帧 23）** / **1.270e-04（帧 5）** |
| 帧 1..29：**互换两块（= 左键归属）** vs MMD，最大测地角 | **72.606204°（帧 10）**（最小也有 7.778049°） |
| **归属答案** | ★ **区间曲线归右端点（目标键）管辖** ★ —— 与我们的产品行为一致 ⇒ 没有要改 `src/**` 的东西 |
| 复现值（帧 15） | MMD 84.8181° / 我们 84.8191° / 互换块 15.4757° |

互换实验的做法：把两根键的 64 字节块**对调**写进一份**副本**（不改仓库字节；`ff9d72d4…` → `30ca2639…`，只差 80 字节），
再喂同一个 `dump_bones` —— 我们的求值器取右键的块 ⇒ 那份结果就是「另一种归属」的产物。判据的**反证**即
「互换块后必须红」（`tests/test_58_real_mmd_attribution.py` 把这条也做成了一条会失败的用例，打印两侧数字）。

★ **记账提醒（不影响本判据，但不许省略）** ★ 本份 `physics_reset=false`（采集时没记/没做「reset 物理 → 播到第 0 帧」）：
本动作只驱动 `全ての親`（`parent=-1`、`ik=no`、不在任何 IK 链、身上不挂刚体），且帧 0/30 两侧姿态**逐位相同**、
帧 1..29 与我们的 FK 求值只差浮点噪声 ⇒ 归属结论不受影响；但按 ADR-0009，这份数据的**帧 0 不能当物理初始条件**用。

## 合成对照（`synthetic/`）—— 负向自证，不是数据

真 oracle 拿不到，所以用**参数已知**的合成对照证明 `scripts/h2_compare.py` 不是永远绿的。
结构模板是我们自己的 `mmdm dump_bones` 产物（`synthetic/chain-hang.dump_bones.jsonl`，
它提供帧数/骨名/其余骨骼），`scripts/h2_make_fake_oracle.py` 只把末端骨 `リンク4` 的 y 平移换成一个解析模型：

    pos(t) = 首帧值 + A * amp_scale * exp(-t / (T * tau_scale)) * sin(2*pi*F*freq_scale*t)
    A = 0.6, T = 1.5 s, F = 1.0 Hz, fps = 30, 帧 0..60

于是三条判据的期望比值就是三个乘数。复现命令（把 `<python>` 换成真解释器）：

    cd <repo>
    P=/c/Users/korac/AppData/Local/Programs/Python/Python314/python.exe
    S=assets/oracle/synthetic
    B=$S/chain-hang.dump_bones.jsonl

    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-ours.jsonl       --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y
    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-identity.jsonl   --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y
    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-amp-10pct.jsonl --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y --amp-scale 1.1
    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-amp-50pct.jsonl --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y --amp-scale 1.5
    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-tau-x1.2.jsonl  --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y --tau-scale 1.2
    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-tau-x2.0.jsonl  --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y --tau-scale 2.0
    "$P" scripts/h2_make_fake_oracle.py --baseline $B --out $S/control-freq-x5.jsonl   --amp 0.6 --tau 1.5 --freq 1.0 --bone リンク4 --axis y --freq-scale 5.0

    for n in identity amp-10pct amp-50pct tau-x1.2 tau-x2.0 freq-x5; do
      "$P" scripts/h2_compare.py --ours $S/control-ours.jsonl --oracle $S/control-$n.jsonl \
           --bone リンク4 --axis y --json $S/h2-$n.json; echo "$n rc=$?"
    done
    # tests/test_09_oracle.py 会把这些命令在 build/test-tmp/ 下重跑一遍并断言判定。

**表 A：合成对照（表里的 ours 侧也是合成信号，只验证比较器机制）**

> **别读错**：下表这六组比较的是 `control-ours.jsonl`（**合成**的 ours 侧，与各 oracle 由
> **同一个**生成器、**同一组**参数产出）vs 各 oracle。所以 `生成器自洽` 那一组的 1.000/1.000/1.000
> 是"生成器与它自己比"，**不是**"我们的数据通过了这三条"。
> 那份真实 dump 在这些组里**只当结构模板**。
> 真数据当 ours 的那一组单列在**表 B**。实测（同 `synthetic/control-results.json`）：

| 组 | 这张表在比什么 | 注入的乘数 | 振幅比值 | τ 比值 | 主频比值 | 结论 | rc |
|---|---|---|---|---|---|---|---|
| `identity`（生成器自洽） | 合成 ours **vs 它自己** | 1 / 1 / 1 | 1.000 | 1.000 | 1.000 | 3 PASS | 0 |
| `amp-10pct` | 合成 ours vs 振幅 ×1.1 | **1.1** / 1 / 1 | **1.100** | 1.000 | 1.000 | 3 PASS | 0 |
| `amp-50pct` | 合成 ours vs 振幅 ×1.5 | **1.5** / 1 / 1 | **1.500** | 1.000 | 1.000 | 振幅 FAIL | 1 |
| `tau-x1.2` | 合成 ours vs τ ×1.2 | 1 / **1.2** / 1 | 1.051 | **1.207** | 1.000 | 3 PASS | 0 |
| `tau-x2.0` | 合成 ours vs τ ×2.0 | 1 / **2.0** / 1 | 1.163 | **2.063** | 1.000 | τ FAIL | 1 |
| `freq-x5` | 合成 ours vs 主频 ×5 | 1 / 1 / **5.0** | 1.122 | 0.935 | **5.000** | 主频 FAIL | 1 |

> **★ 重锚（票 03，2026-09-28 + ADR-0009）★ 上面表 A 的行一个字都不删、数字不重写**（那一代是在
> "窗口 = 整个对齐区间"下量出来的）。下面这张表是**同一批对照、同一批数据**，只加上票 03 的**稳态窗**：
> 默认丢掉 tau 包络的第一段（61 帧 → 丢 10 帧 = `len(frames)//segments`，见 `scripts/h2_compare.py` 的
> `DEFAULT_WINDOW` 注释与 `--help`；`--window N` 覆盖、`--window 0` = 不丢暂态）。
>
> 为什么必须有这个窗：帧 0 的绝对量不可比 —— 我们这一侧按 ADR-0009 从**起始帧的动画姿态 + 零速度**
> 起步，oracle 侧（MMD 预览态）的帧 0 是**采集历史量**。把暂态算进窗口，振幅会被暂态峰值污染、
> tau 的包络不再是指数衰减、主频会被暂态的宽频谱泄漏带走。
>
> 判定**一字未改**（rc 与每组的 PASS/FAIL 全同）；变的是 tau / 主频两组的**比值** —— 窗口按**共同的
> 帧栅格**丢帧，而这两组的 oracle 侧做过时间重标定，它丢掉的**自身时间**与 ours 侧不同，于是比值
> 不再精确等于注入的乘数（振幅两组仍然精确：`(max-min)/2` 是线性的，任何窗口都成比例）。
> 票 03 留了一层保险：`--window 0` 下这六个比值**逐组精确回到注入的乘数**
> （`tests/test_09_oracle.py::test_six_control_groups` 两种口径都断言）。

**表 A′：表 A 的同一批对照 + 票 03 的默认稳态窗（丢前 10 帧，判定用帧 10..60）**

| 组 | 注入的乘数 | 振幅比值 | τ 比值 | 主频比值 | 结论 | rc |
|---|---|---|---|---|---|---|
| `identity` | 1 / 1 / 1 | 1.000 | 1.000 | 1.000 | 3 PASS | 0 |
| `amp-10pct` | 1.1 / 1 / 1 | **1.100** | 1.000 | 1.000 | 3 PASS | 0 |
| `amp-50pct` | 1.5 / 1 / 1 | **1.500** | 1.000 | 1.000 | 振幅 FAIL | 1 |
| `tau-x1.2` | 1 / 1.2 / 1 | 1.059801 | **1.255495** | 1.000 | 3 PASS | 0 |
| `tau-x2.0` | 1 / 2.0 / 1 | 1.192109 | **2.576103** | 1.000 | τ FAIL | 1 |
| `freq-x5` | 1 / 1 / 5.0 | 1.029759 | 0.745797 | **5.312500** | 主频 FAIL | 1 |

```bash
# 表 B 那一组（真数据当 ours）用的是**真实 dump**，不是 control-ours.jsonl：
"$P" scripts/h2_compare.py --ours $S/chain-hang.dump_bones.jsonl --oracle $S/control-ours.jsonl \
     --bone リンク4 --axis y --json $S/h2-real-ours.json; echo "rc=$?"
```

**表 B：真数据当 `ours`（这是我们当前的真实状态，也是"合成对照 ≠ 结论"的保险丝）**

| ours | oracle | 振幅比值 | τ 比值 | 主频比值 | 结论 | rc |
|---|---|---|---|---|---|---|
| **真实 dump**（FK 轨迹） | 合成衰减信号 | 1.079（PASS） | **不可测**（包络不衰减，斜率 b = **+0.0917**）→ FAIL | **2.125** → FAIL | **FAIL**（1 PASS / 2 FAIL） | **1** |
| **真实 dump**（同一份，**加票 03 的默认稳态窗**：丢前 10 帧） | 合成衰减信号（同一份） | 1.110（PASS） | **可测**：10.9203 s（比值 **0.188904**）→ FAIL | **1.600** → **PASS** | **FAIL**（2 PASS / 1 FAIL） | **1** |

> **★ 重锚（票 03，2026-09-28 + ADR-0009）★** 上一行（不加窗口）与这一行（加默认窗口）是**同一个输入**：
> 只差"要不要把暂态算进来"。失效的判据集合因此变了 —— 不丢暂态时 tau 的包络整体还在上升阶段
> （拟合斜率 b ≥ 0 ⇒ not_measurable ⇒ FAIL）、主频比值 2.125 落在容差外 ⇒ FAIL（1 PASS / 2 FAIL）；
> 丢掉最前面 10 帧的暂态之后，tau 变成**可测**的 10.9203 s（比值 0.188904，仍然 FAIL）、主频比值
> 1.600 ⇒ **PASS**（2 PASS / 1 FAIL）。**总体结论一个字没变：FAIL。**
> 那句「只有 FK 轨迹时 H2 不可能 PASS，而且不该 PASS」仍然成立、也被测试钉着
> （`tests/test_09_oracle.py::test_real_dump_as_ours_fails_until_physics_lands` 同时断言两种口径）。

> **★ 重锚（票 18，2026-09-28）★** 上表里 **τ 的斜率**从 +0.8918 变成 +0.0917：斜率由 FK 轨迹的
> **中间帧**决定，而票 18 改的正是中间帧的求值结果（帧 0 / 帧 60 是关键帧，值逐位未变）。
> **判定一个字没改**：b >= 0 ⇒ not_measurable ⇒ FAIL。amplitude 与 dominant_frequency 的实测值
> 在票 18 前后**逐位相同**（原因同上：振幅 = (首帧−末帧)/2、主频落在同一个 FFT bin）——
> 所以"这一组必须 FAIL"这条结论与它的数字都原样成立。

**为什么这组必须 FAIL**：这份 dump 是 `dump_bones`（**不带 `--profile`，物理不推进**，
日志里有 `eval.physics_not_advanced`）产出的 **FK 轨迹**：包络不衰减（拟合斜率 b >= 0，所以 τ 算不出来）、
也没有物理振荡（所以主频对不上）。旧产物生成时集成分支的物理还是空实现；**用当前求值器
重新生成后这一点没变**（复现命令里没有 `--profile`，`dump_bones` 给的一直是 FK 轨迹）。
一句话：**只有 FK 轨迹时，H2 不可能 PASS，而且不该 PASS。** 要谈"我们的物理像不像 MMD"，
得拿**物理轨迹**（`bake --ground-truth`，票 05 的物理已在集成里）对真 oracle。
`tests/test_09_oracle.py::test_real_dump_as_ours_fails_until_physics_lands` 把这个现状**锁成了断言**，
就是为了防止以后有人（包括我自己）拿上面的合成对照当成"我们的物理通过了 H2"。

`synthetic/chain-hang.dump_bones.jsonl` 的来历（这份是**我们自己的** dump，不是 MMD 数据）：

    # ★ 该基线在**两次**求值语义修正后各重新生成过一次（两代历史都留在这里，别再只记一代）★
    #   第一代 sha256 = 54cf2608b6b65b26d3c3e631c43e063824ced7d871dd65966fdbd1fe546213
    #     —— 出自 t04 分支 393bb53015035dcbb2a45880f91029e30460a43a，是**票 10「VMD 插值块四通道」
    #        与票 11「rest/pose 分离」落地之前**的求值器产物（那时 nanoem 只读插值块前 16 字节）。
    #   第二代 sha256 = 285eed8b802d0647d2301d32870dbf5d29faea37be44002fe28fd5531c3a16f4
    #     —— **票 10（插值块四通道的真实布局）+ 票 11（rest/pose 分离）都进集成后**重新生成；
    #        生成它的构建 = 集成分支 impl/cli-bake-pipeline @ 5c28264。
    #        （票 10 改变了非默认曲线上的求值结果，chain-hang 帧间差异上界实测 0.0363191。）
    #   第三代 sha256 = c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695
    #     —— **票 18（插值曲线的归属从「左端点键」改成「右端点（目标键）」）** 之后重新生成。
    #        与前两代不同的是：这次动的是**求值结果本身**（关键帧的值不变，中间帧变）。
    #        生成它的构建 = 本 worktree reanchor-after-t18（集成分支 77971d0 + 票 18）。
    #   复现命令一字未变：
    mmdm.exe dump_bones --model assets/fixtures/chain-hang.pmx \
        --motion assets/fixtures/chain-hang.vmd --start 0 --end 60 \
        --output assets/oracle/synthetic/chain-hang.dump_bones.jsonl
    # sha256 = c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695  ← 当前值（第三代）
    # 427 个采样 = 61 帧 x 7 骨（重新生成后仍是 427 行）。
    # 第一代→第二代：极值帧逐位未变，变化的只有中间帧（リンク4 的 y 逐帧最大差 0.010709405）。
    # 第二代→第三代（票 18）：354/427 个采样变了，最差 (frame 28, リンク4) 0.14086；
    #   帧 0 与帧 60 这两个**关键帧**的值逐位未变（票 18 不动关键帧）—— 这也正是表 B 的
    #   amplitude / dominant_frequency 实测值在本次重锚前后**逐位相同**的原因（见上）。

再强调一次：这份 dump 是 **FK 轨迹**（`dump_bones` 不推进物理），**这正是"真 oracle + 真物理 H2 判定"
至今未执行的一部分**。表 A 的合成对照只用来说明**比较器的机制**，与物理无关；
真正的"我们的物理像不像 MMD"要拿**物理轨迹**去对本仓库外的真数据才谈得上
（真数据落在 `.dsh/ground/oracle/`，第三方模型资产只能放仓库外）。

### `synthetic/` 的逐字节记账（★ 本段在**两次**求值语义修正后各重新生成过一次 ★）

整块 `synthetic/` 用**当前**求值器 + `scripts/h2_make_fake_oracle.py`（命令见上）重生成过**两次**，
下面是**三代** sha256 对照。**表 A / 表 B 的结论都没变**（表 A 的六组比值与判定逐位相同；
表 B 仍 FAIL，只有包络斜率随基线更新，见上）。`control-ours.jsonl` 与 `control-identity.jsonl`
逐字节相同是**应该的**：identity 组的 oracle 就是"ours 自己"，同一个生成器同一组参数。

哪一代对应哪次修正：

* **第 1 代** —— 票 10（插值块四通道的真实布局）与票 11（rest/pose 分离）**落地之前**的求值器；
* **第 2 代** —— 票 10 + 票 11 都进集成后（构建 `impl/cli-bake-pipeline @ 5c28264`）；
* **第 3 代（当前）** —— **票 18：插值曲线的归属从「左端点键」改成「右端点（目标键）」**。
  这一次与前两次不同：它动的是**求值结果本身**，所以整块 `synthetic/` 必须跟着重生成。

| 文件 | 第 1 代 sha256（票 10/11 之前） | 第 2 代 sha256（票 10 + 票 11） | 第 3 代 sha256（**票 18**，当前） |
|---|---|---|---|
| `chain-hang.dump_bones.jsonl` | `54cf2608b6b65b26d3c3e631c43e063824ced7d871dd65966fdbd1fe546213` | `285eed8b802d0647d2301d32870dbf5d29faea37be44002fe28fd5531c3a16f4` | `c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695` |
| `control-ours.jsonl` | `ed7b9ca4b49ffeb6baf042c96896045e0679154a83606536d8ab2e70b9495cfb` | `df966f80a1ba58c709bb3b25ad1b1d4baf23be1c34834ef48901237f33ab2b6b` | `2aac1f06362d22b38c3ea67ea3bfbfa8202fdcd7ed42521cb71e6ad4fa2aa247` |
| `control-identity.jsonl` | `ed7b9ca4b49ffeb6baf042c96896045e0679154a83606536d8ab2e70b9495cfb` | `df966f80a1ba58c709bb3b25ad1b1d4baf23be1c34834ef48901237f33ab2b6b` | `2aac1f06362d22b38c3ea67ea3bfbfa8202fdcd7ed42521cb71e6ad4fa2aa247` |
| `control-amp-10pct.jsonl` | `9dadeea11695d5ce55cf5f3d155f68b8decb4fadfaf6a7042e027bc22c34a5a7` | `6ff698a7fc47312428dd0b241c1b1f0256c26ee231bd7424e53e16440f27513d` | `25c927c68bd0f832fb1d4416749822e3e86991943bdcf1c44e42222d80076f57` |
| `control-amp-50pct.jsonl` | `74d73cdb0ac09f441f284459b139a37479ba587150b4b1e1f93db6660843a79f` | `ab72c53c48db7553368189794aaa9783c52bb89aebf3ae55dee96501cd471ecc` | `7487f7a8a0ad7b9d1930ff2fa965f7e32aabe393cc12137454f44b9260dffca9` |
| `control-tau-x1.2.jsonl` | `9fb3e0d6ad4fd6178b5bf712a5555701e9470c4d686b2d9a403ebc874fa6d98a` | `5b048afcca194b493169d2e3297cf5d9a43a81f45ad9a5660cbe0c2d1f9b2212` | `4594320707cd892f026dd54f76bf2be7b691483194b5fdd78f96d0928fceb7e5` |
| `control-tau-x2.0.jsonl` | `5e8fb1342bdfc1030576974612488cf2dd4b33f77f5c2fe9fd130e00dc998970` | `2cfbd3007c4c9695702cc91b87fb03c968a61fe999ee2ad615a6ddf4a11742ca` | `b37a51bbcdd217f606c0d224edb2cd734a30f2e6dc97584dbbc6bc0dd33608eb` |
| `control-freq-x5.jsonl` | `34c5a3970d4eeb29c37d31a43c324bbcdd71edf13e935d745faa3f917284503a` | `38f6fd64e6f2f28b4383d740297b07a68c0f3e2caa50881759e4c905e75b570b` | `bd4904dd31bad50fe33b430c6fce7f3e7ce70f6f94f7772c325030b153965268` |

同目录两份 JSON 的 sha256（不在上面的表里，但也是逐字节记账的一部分）：
`control-results.json` 第 3 代 = `45119054d5f51b96da2e4b30feb7255e0149790d76a52320a1887dc86717ba18`、
**第 4 代（当前，票 03 的稳态窗重锚）= `a4cbe138d159ac3ac009bb23c07621c5acf37ad5ddfed79f1bef220fe25b6c51`**、
`provenance.json` = `815040ccf7ea0901f5ded26275ce58010dc5ba9f35f5bf3a718fd67556ae0c71`（未变）。

> **★ 票 03 的账：哪一代动了、哪一代没动（2026-09-28）★**
> 票 03 改的是**物理初值与起始帧语义**（ADR-0009：初值取自起始帧的动画姿态 + 零速度，且起始帧内不推进
> 物理）与 **H2 的判定窗口**。对这份记账的影响是：
>   * **上面 8 个 `.jsonl` 一个字节都没变**（sha256 与第 3 代逐位相同）：`chain-hang.dump_bones.jsonl`
>     是 **FK 轨迹**（`dump_bones` **不带** `--profile` ⇒ 空物理步进器），物理语义的改动碰不到它；
>     `control-*.jsonl` 是同一个生成器同一组参数产出的（生成器没改，重跑逐字节相同）。所以
>     `tests/test_09_oracle.py` 的 `BASELINE_SHA256` **不变**、表里也不新增 `.jsonl` 的一代 ——
>     这不是"漏记"，是**没变**（重跑生成器命令后逐字节核对过）。
>   * **变了的是判定那一侧**：`scripts/h2_compare.py` 加了稳态窗 ⇒ `control-results.json` 记的实测值
>     换了一代（第 4 代，上面的 sha），表 A′ / 表 B 的新行就是它的读数；
>   * **受影响的其他 golden（都在测试里，已同批重锚并写明理由）**：
>     `test_06_bake.py`（帧 0 的物理差异 0.128096 -> **恰好 0**、最早分歧帧 0 -> 1，峰值 1.14193@6 -> 1.151793@7）、
>     `test_07_export_abc.py`（帧 0 差异 0.0815737 -> **恰好 0**、worst 0.28705 -> 0.28389448@5）、
>     `test_08_h1.py`（落体样机最长连续穿透 2 -> 3；hutao 21 帧那一对 `带避<->L_belt_1_1` 21 帧 ->
>     `R_belt_1_1<->带避` 11 帧，**样机与动作一个字节都没改**）、
>     `test_08_e2e.py`（合成后的 physics 段多了 `start_frame`）、
>     `test_05_profile.py`（physics_probe 的步数口径 = "跑过的 + 起始帧跳过的 = frames × N"）、
>     `test_cli_operator_help.py`（bake 的 `--start` 帮助文本补上了起始帧语义）。

**独立交叉验证（两代各留一次，值得留痕）**：

* 第 2 代 `285eed8b802d0647…` **不是那次运行独有的** —— 票 12 的验收表已经用当时的树量过同一个输入
  （`.scratch/cli-bake-pipeline/issues/12-vmd-key-order.md:100`：「chain-hang 样机 | 0..60 |
  sha256（前 16 位）`285eed8b802d0647` | IDENTICAL」）；
* 第 3 代 `c927da2f…` 同样是**两处独立跑出同一个值**：票 18 的作者在**它自己的** worktree / 构建上
  量到 `c927da2f…`（票面写了这个值「应是」），本次重锚在 `reanchor-after-t18` 这个**另一个**
  worktree、另一次构建上量到同一个 sha256。⇒ 第 3 代就是**当前求值器对这份输入的真值**，
  不是环境或运行次序的偶然。

`chain-hang.dump_bones.jsonl` 的当前 sha256 还被 `tests/test_09_oracle.py` 钉成断言
（`BASELINE_SHA256`，断言旁边写明了它**在两次求值语义修正后各重新生成过一次**、三代值都列着）
—— 基线以后再动，测试会先红（这次就是它先红的）。

## t09a4：票 08 的报告怎么消费 `h2.json`（接口说明）

票 08 的报告**不要** import 本目录的任何东西，只读一个 JSON 文件。约定如下：

* **路径**：`h2.json`，与报告/产物同目录（由调用方决定；`scripts/h2_compare.py --json <path>` 写到哪就是哪）。
  报告侧建议用**相对产物目录**的路径 `h2.json`；文件不存在时**不是错误**，是"未执行"。
* **字段**（`schema = "mmdm.h2/1"`）：
  * `h2_executed`（bool）—— 是否真的做过 H2 判定。
  * `summary.verdict`（`"PASS"` | `"FAIL"` | `"NOT_EXECUTED"`）。
  * `summary.criteria_total / passed / failed / not_executed`（int）。
  * `criteria[]`：每条 `{id, verdict, ours, oracle, ratio, thresholds, definition, rule, reason, unit}`，
    `id` 取 `amplitude` / `decay_tau` / `dominant_frequency`。
  * `inputs.ours.sha256` / `inputs.oracle.sha256`、`alignment`、`signal`、`provenance`（可能是 `null`）。
  * `not_executed_reason`：未执行时的人类可读原因（`h2_executed=true` 时为 `null`）。
  * **（票 03 追加的**可选**扩展，向后兼容）** `window`：稳态窗的说明
    `{frames_dropped, frames_aligned, frames_analyzed, first_analyzed_frame, explicit, rule, segments,
    frame_zero_absolute_not_comparable, note}`。**老 `h2.json` 没有这一段，报告照常工作**
    （报告侧 `window` 渲染成 `null`；`tests/test_03_h2_window.py` 有一条老文件的兼容用例）。
    语义：判定只在**丢掉最前面 `frames_dropped` 帧**之后的稳态窗（首帧 `first_analyzed_frame`）上做，
    因为**帧 0 的绝对量不可比**（ADR-0009：我们这一侧是起始帧的动画姿态 + 零速度，oracle 侧是采集历史量）。
  * **（票 03 的硬要求）** 报告的文本与 JSON 里必须出现**「帧 0 的绝对量不可比」这句话**
    （JSON 字段 `h2.frame_zero_note`，文本行 `[INFO] H2 window: …`）—— **执行与否都要出现**：
    本环境默认路径就是"未执行"，只有把它写进未执行那一路才真的看得见。
    `alignment` 与 `window` 是**两件事**：前者是"两侧对齐到哪些帧"，后者是"判定用了哪一段"。
* **判定规则（硬要求）**：
  1. `h2.json` 不存在 → 报告显示 **H2: not executed**（附"oracle 未采集"），**不是 pass**；
  2. `h2_executed == false` 或 `summary.verdict == "NOT_EXECUTED"` → 显示 **not executed**；
     绝不能把 `criteria` 为空、或某条判据 `verdict` 为空的情况渲染成 pass；
  3. 只有 `h2_executed == true` 且 `summary.verdict` 非空时才显示 PASS/FAIL，
     并把 `criteria[]` 的 `ratio` 与 `thresholds` 一起列出来；
  4. `scripts/h2_compare.py` 的 **rc=3 就是"未执行"**，不是错误，也不影响 H1 的结论。
* **不要**把 `assets/oracle/synthetic/` 的结果当成 H2 的结论：那些是合成对照，
  `h2_executed` 是 true 但 `provenance.synthetic == true`，报告按 H2 渲染时必须带上这个前提。
