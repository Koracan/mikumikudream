# MMDBridge oracle 采集流程（人工步骤，不进 CI）

**这张票买的是什么**：让「我们的物理/求值结果与真实 MMD 大体一致」这句话有据可查。
做法是在**真实 MikuMikuDance** 里用现成的 MMDBridge 接口逐帧采下骨骼世界矩阵，再用
`scripts/h2_compare.py` 按宽容差（振幅 ±20%、衰减时间常数 ±30%、主频同量级）对比。

**为什么不进 CI**：MMDBridge 是 MMD 的 D3D9 插件，要 GUI 会话；采集脚本由 MMDBridge 在
**「渲染到 AVI 文件」**期间逐帧调用（`mmdbridge/src/d3d9/d3d9.cpp:115-131` 的 RecWindow CBT 钩子
与 `:2425-2501` 的 `IsValidFrame() = g_isAviExporting` 门控）。没有 MMD 的窗口，脚本不会被调用。
仓库的 CI / 测试只覆盖比较器与采集脚本的**失败路径**与**合成对照**，真实数据靠本流程人工产出。

**当前状态**：未执行。机器可见标记见 `assets/oracle/status.json`（`collected: false`），
`assets/oracle/oracle.jsonl` 不存在 → `scripts/h2_compare.py` 返回 rc=3 并写 `NOT_EXECUTED`。

## 0. 前置条件

* MikuMikuDance（MMDBridge 的包里带的是 v9.32 x64，`package/MikuMikuDance_v932x64/`）；
* MMDBridge 已装好（`d3d9.dll` 与 `mmdbridge_scripts/` 在 MMD 目录下）；
* **自造样机**：`assets/fixtures/chain-hang.pmx` + `assets/fixtures/chain-hang.vmd`
  （由 `mmdm generate_fixtures` 生成；不含任何受作者 EULA 限制的第三方模型）。
* ★ **别拿「模型动作」去测「相机段之后的段」**：本页用的 `chain-hang.vmd` 与另外 6 份老样机的
  **模型动作里带 3 条相机键** —— 那是**历史违规**（登记在 `assets/fixtures/README.md` 的清单里，字节冻结；
  在 MMD 里相机动作与模型动作本来就是两个文件）。真实 MMD 实测：**非空相机段会让它读不到其后的段**
  （plan §21.4；`ikoff-nocam` vs `ik-toggle-off` 的单变量对照）。所以：
    * 只关心**骨键**（本页下面的 H2 流程就是这样）⇒ 不受影响；
    * 要判**相机段之后的段**（IK 开关轨、光照、自阴影）⇒ 必须用**不带相机段**的样机
      `assets/fixtures/ik-toggle-on-nocam.vmd` / `ik-toggle-off-nocam.vmd`；
    * 相机动作本身另用 `assets/fixtures/camera-only.vmd`（只含相机段，骨/形态/IK 段全空）。
* 真解释器：`C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe`（PATH 上的 `python` 是坏的 shim）。
* （**只有**要采顶点级真值时才需要）带 `get_vertex*` 的 MMDBridge（`d3d9.cpp:840-861`）。
  老版本没有这三个函数：采集器会 WARN，并把顶点模式自动降级为不采 —— **骨骼采集不受影响**。

## 1. 安装采集脚本

把**两份**文件复制到 `<MMD>/mmdbridge_scripts/`：

* `scripts/mmd_oracle_collect.py` —— 采集器本体；
* `tools/hashing.py` —— sha256 的**唯一**实现（ADR-0016）：采集器要「自己算自己」、要给输入算摘要。

采集器**不是单文件**：它在现场按候选顺序找 `hashing.py`（与配置同目录 -> `<base_path>/mmdbridge_scripts/`
-> `__file__`），一处都找不到就**报错、一个字节都不写** —— 错误信息里会列出它找过的**所有**候选。




**不要**直接改仓库里的那份去跑：MMDBridge 读的是 MMD 目录下的副本。

## 2. 写配置

在同一个目录下放 `mmd_oracle_collect.config.json`（或用环境变量 `MMDM_ORACLE_CONFIG`
指向别处的同名文件）：

```json
{
  "output_dir": "D:/Koracan/source/cpp/mikumikudream/assets/oracle",
  "objects": [0],
  "bones": "all",
  "sample": "chain-hang",
  "operator": "<你的名字>",
  "model_path": "D:/Koracan/source/cpp/mikumikudream/assets/fixtures/chain-hang.pmx",
  "motion_path": "D:/Koracan/source/cpp/mikumikudream/assets/fixtures/chain-hang.vmd",
  "mmdbridge_version": "<MMDBridge 的版本号：它没有暴露版本 API，必须人工填>",
  "mmd_version": "MikuMikuDance v9.32 x64",
  "switches": {
    "physics_enabled": true,
    "morph_weights": 0,
    "ik_tracks": "untouched"
  },
  "physics_reset": true,
  "notes": "链式下垂样机，帧 0..60"
}
``

★ **`model_path` / `motion_path` 是必填**（票 01）：它们（而不是 MMD 当前打开的什么）就是
「这份真值是关于哪份字节的」那一半，采集器会把两者的 **sha256** 写进 `provenance.json`。路径取不到、
或者文件读不了 ⇒ **采集流程报错并停**，一个字节都不写 —— 旧版会写 `"sha256": null`，那份 provenance
看着齐全，读侧的门槛（`tests/oracle_common.py::check_provenance_inputs`）却查不出任何东西。`

`switches` 是**机器可读**的开关值（清单要求必填；本轮实测口径：物理演算**开**、形态权重 **0**）：
采集器**只原样复制**它到 `provenance.json` 的 `switches` 块，**绝不自己猜**；配置里没写就三个键都记 `null`
并打一行 WARN。三个键：`physics_enabled`（菜单「物理演算」开/关）、`morph_weights`（形态权重，尤其是
w_morph 0/1）、`ik_tracks`（IK 轨是 `"on"` / `"off"` / `"untouched"`）；额外键也一并原样抄过去。

`physics_reset` 是**布尔**（票 01，ADR-0009）：`true` = 本次采集前做过下面第 4 节第 2 步的
「**reset 物理 → 播到 StartFrame → 导**」；没写 / 不是布尔一律记 **`false` 并打 WARN** ——
**不许用 `null` 冒充**（`null` 的意思是「没记」，而这条数据要回答「帧 0 能不能当初始条件」）。
**配置里不要声明 `collector_sha256`**：那个值由采集器**自己算自己**（见第 5 节的产物说明）。

`matrix_layout` 保持默认（`dump_bones`）：采集器会把 MMDBridge 的 **D3DMATRIX**（行向量约定，
平移在摊平后的 12/13/14）**转置**成我们 `dump_bones` 的布局（平移在 3/7/11）。
不转置两侧就不同构，比较器会读出完全不同的平移。

### 顶点模式（可选；默认关）

MMDBridge 除了骨骼矩阵，还暴露**顶点级** API（签名照抄源码，不是猜的）：

| API | 源码 | 返回 |
|---|---|---|
| `get_vertex_buffer_size()` | `D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:840-843` | `size_t`：本帧 finish 的**顶点缓冲**个数 |
| `get_vertex_size(buf)` | `:845-848` | `size_t`：第 buf 个缓冲里的顶点数 |
| `get_vertex(buf, vpos)` | `:850-861` | `std::vector<float>`（pybind 绑成 `VectorFloat`，`:1583`）：3 个 float = 世界坐标 (x, y, z) |

pybind 注册点 `:1513-1515`；官方样例的用法就是双层循环（`package/MikuMikuDance_v932x64/mmdbridge_scripts/other_scripts/mmdbridge_obj_general.py:53-56`）。

★ **`buf` 的索引空间**：它是 `finish_buffer_list` 的**下标**（本帧 finish 的顶点缓冲的绘制顺序），
**不是** `get_object_*` 的模型实例序号（`d3d9.cpp:840-843` + `bridge_parameter.cpp:5-20`）。
所以顶点产物里**每行都带 `buffer`**，配置也用 `vertex_buffers` 单独指定；`objects` 对顶点模式不适用。
> 三个函数都**不需要**先 bind 模型实例：`at` 就是上面那个缓冲下标，取的是**当前这一帧**已经 finish 的缓冲。
> 和骨骼级一样，必须在 **AVI 导出期间**的逐帧回调里调用（`d3d9.cpp:2425-2501`）才有数据；
> 下标越界或缓冲不存在时 `render_buffer()` 返回一个**空缓冲**（`bridge_parameter.cpp:5-20`），
> Python 侧表现为 `get_vertex_size(buf) == 0`（不是崩溃）。顶点是**一次一个**取的（`get_vertex(buf, vpos)` 返回 3 个 float）。

顶点坐标已经是**变形之后**的世界坐标，所以**与 `matrix_layout` 的转置无关**。

配置（在 `mmd_oracle_collect.config.json` 里加这两把键）：

```json
{
  "vertices": [0, 5],
  "vertex_buffers": "all"
}
```

* `vertices`：`"none"`（**默认**）/ `"all"` / `[顶点索引, ...]`。默认 `none` = 与旧行为**逐字节相同**：
  不产生顶点文件、`provenance.json` 里也**没有任何**顶点字段。
* `vertex_buffers`：`"all"`（默认）或 `[缓冲序号, ...]`，只在 `vertices != "none"` 时生效。
* 产物：额外一份 `oracle.vertices.jsonl`，每行 `{"frame":N,"buffer":B,"vertex":K,"p":[x,y,z]}`
  （`p` = 世界坐标）；`provenance.json` 里多一个 `vertices` 块（mode / buffers / indices / file / samples）。

**体积警告**：`"all"` 是**逐帧全顶点**。一份真实模型 × 上百帧会写出**几百万行**、几百 MB（历史触发点；见证已按政策移除，数字不可再生、不再作为判据），
而且 MMD 里逐顶点调用 Python 很慢。建议：

1. 先只导 **1 帧**（StartFrame = EndFrame = 关心的那一帧）确认 `buffer` / `vertex` 编号对得上
   （例如形态实验里要看的那两个顶点）；
2. 再把 `vertices` 收窄成**关心的索引列表**（必要时配 `vertex_buffers`），只跑需要的帧区间。

**两类真值，各判各的**（选哪一类取决于要回答的问题）：

| 真值 | 采什么 | 能判什么 | 看不见什么 |
|---|---|---|---|
| 骨骼级 `oracle.jsonl` | 每帧逐骨世界矩阵 | 物理振幅/衰减/主频、骨骼 FK/IK 结果 | **顶点蒙皮**（SDEF、顶点形变） |
| 顶点级 `oracle.vertices.jsonl` | 每帧逐顶点世界坐标 | **蒙皮/形变**（SDEF 的 C/R0/R1 补正、形态 key 的位移量） | 骨骼通道（要骨级就另采一份） |

顶点模式**默认关**，就是为了不动已经发布过的采集流程与已有记账（见 `assets/oracle/README.md` 的适用域一节）。

---

## 3. ★ 分析时必须遵守的三条（采集器已把它们记进 provenance）★

这三条都是**本轮在真实 MMD v9.32 上的实测结论**（票 27，依据见
`.scratch/cli-bake-pipeline/issues/27-collect-semantics.md`）。它们不是“注意事项”，是**读数据的规矩**：
不照做会得出**错误结论**（而不是“数据缺失”）。

### 3.1 顶点流比骨骼流**晚 1 帧** ⇒ 对账时必须错位

三份带顶点的真值都满足 `V(f) = skin(A(f-1))`：残差 **8.14e-08 / 7.19e-08 / 1.35e-07**；
按**同帧**读同一个窗口则差 **2.6e-02…4.95e-01**（差两个数量级）。
⇒ 拿顶点真值对账时，**顶点第 f 帧 = 骨骼第 f-1 帧**。采集器会写进 provenance：

```json
"vertex_stream": {
  "lags_bone_stream_by_frames": 1,
  "first_sample_is_garbage": true,
  "first_sample_frame": 15
}
```

> **未证**：这条到底是“采集器读的时机”还是“MMD 的渲染相位”，本数据**分不出来** ——
> 不许把它写成结论。

### 3.2 顶点窗口的**第一个采样可能是残留** ⇒ 丢弃

`ik-vertex-window` 的首帧 f=15 不匹配任何姿态（最好 0.468，疑似导出前缓冲区残留）。采集器把
`vertex_stream.first_sample_is_garbage = true` 与 `first_sample_frame`（= 本次 StartFrame）记下来；
**分析时把那一帧的顶点采样丢掉**（属正常，不是采集失败）。骨骼级采样不受影响。

### 3.3 帧 0 的物理状态是**历史量** ⇒ 采集前必须先 reset 物理（采集器把它记进 `physics_reset`）

`pendulum-free` 的帧 0 已经带着 **-1721 单位/s** 的速度（隐含 a ≈ -80.2，不是干净的 g=98）；
`single-body-drop` 的帧 0 已经落地静置。⇒ **帧 0 不是“初始条件”，是上一段状态的遗留**。
分析帧 0 的物理量（速度 / 位置 / 反解初值）之前，先确认采集时做过 §4 的第 2-3 步
（reset 物理 → 播到第 0 帧 → 再导）；没做过就**别把帧 0 当基准**。
我们这一侧“帧 0 是否从动画姿态起步”是**未决的语义选择**（plan §15.2 第 3 条）：
裁决之前，**两侧都不许写成普遍口径**。

★ 采集器从票 01 起把这条记成机器可读的 **`physics_reset`（布尔）**：做过下面第 4 节第 2 步才写
`true`；没写/不是布尔一律记 `false` 并 WARN —— **不许用 `null` 冒充**（见第 5 节的产物说明）。

### 3.4（同一条纪律）模型动作文件里**不许有相机帧**

MMD 里模型动作与相机动作是**两回事**（用户裁决，plan §21.4/§21.5）。非空相机段会让 MMD
**读不到它之后的段**（IK 段就在其后：`ik-toggle-off` 与 `ikoff-nocam` 只差 183 字节的相机段，
结果从“照解 IK”翻成“遵守 IK-off”）⇒ 拖进 MMD 的模型动作 VMD 必须 **0 个相机键**。
带相机段的样机清单与受影响的行见 `.dsh/ground/collect/README.md` §7.5。

## 4. 在 MMD 里采集

0. **先确认这份 VMD 0 个相机键**（§3.4：模型动作文件里不许有相机帧；带相机段会让 MMD 读不到其后的段）；
1. 打开 MMD，载入 `assets/fixtures/chain-hang.pmx`，再把 `chain-hang.vmd` 拖到模型上；
2. ★ **先 reset 物理 → 播到第 0 帧 → 再导**（§3.3；每一份都要做）★：菜单 **`物理演算`**（CHS `物理运算`）
   **先取消勾选、再重新勾上**（丢掉旧物理状态；之后保持**开**）；把时间轴 / `フレーム` 输入框设成 **0**，
   点帧控制条的 **▶ 再生** 让它从第 0 帧真的走一遍，再按 **■ 停止**。**不要**直接拖到中间帧就导；
3. 菜单 **MMDBridge -> 插件设置**：
   * ScriptName = `mmd_oracle_collect.py`
   * StartFrame = `0`，EndFrame = `60`
   * **ExportFPS = 30**（采集器只在 ExportFPS=30 时工作：它采的是逐 MMD 帧的帧号，
     和 `mmdm dump_bones --start/--end` 同一把尺子；不是 30 会拒绝写出数据并弹框提醒）；
   * ScriptCallSetting 勾上（`ScriptCallSetting=1`）；
4. 关掉插件设置，点 **文件 -> 渲染到 AVI 文件**（脚本**只**在 AVI 导出期间被调用）；
   导出过程会逐帧跑，MMD 会正常往前走；
5. 导出结束时会弹一个 messagebox 告诉你写了多少采样、写到哪。

产物在 `output_dir` 下：

* `oracle.jsonl` —— 逐帧逐骨的 JSONL，与 `mmdm dump_bones --format json` **同构**：
  `{"frame":N,"bone":"<PMX 原名>","idx":<序号>,"m":[16 个数，行主序，平移在 3/7/11，MMD 左手系]}`
* `provenance.json` —— MMDBridge/MMD 版本、样机与动作路径 + **sha256**、帧范围、执行人、
  执行时间、`manual_step: true`、矩阵布局、探测到的 MMD 可执行文件名与哈希；另外还有这些
  **机器可读**字段（分析侧就靠它们，别去猜）：
  * `physics_reset` —— **布尔**（票 01）：本次采集前是否做过「reset 物理 → 播到 StartFrame → 导」。
    没做过就是 `false` ⇒ **别把帧 0 当初始条件**（见 §3.3）；**永远不会是 `null`**。
  * `collector_sha256` + `collector_path` —— 采集器**自己算自己**的 sha256（票 01）。算的是
    `collector_path` 指的那份**副本**：MMDBridge 执行的是 `<MMD>/mmdbridge_scripts/` 下那份（脚本被
    整份 exec 到 `__main__`，它自己没有 `__file__`）。配置里写 `collector_sha256` **没有任何作用**
    —— 旧版就是"从配置里抄一个可能为 null 的字符串"，于是「钉住采集器版本」是空转的：钉的是那句手写
    字符串，不是代码。找不到副本 ⇒ 采集器报错并停（也可以用配置键 `collector_path` 显式指定你在跑
    哪一份）；找过的候选会写进 `collector_note`。
  * `switches` —— 配置里 `switches` 的**逐字副本**（`physics_enabled` / `morph_weights` / `ik_tracks`；
    配置没写就是 `null`，采集器会 WARN）；
  * `vertex_stream` —— 只在采了顶点时出现：`lags_bone_stream_by_frames`（=1）、
    `first_sample_is_garbage`（=true）、`first_sample_frame`（= 本次 StartFrame）。
  * `schema` —— 新写入的产物自称 **`"mmdm.oracle.provenance/2"`**；**已入库的历史记账**
    （`assets/oracle/**/provenance.json`，含 `synthetic/`）**留在 `/1`**，不许被悄悄升版。
    **（票 28 起是 14 份：6 骨骼级 + 7 顶点级 + `synthetic/`；新入库的 `ikon-nocam` / `ikoff-nocam`
    也是 `/1` —— 见 §8。）**
    读侧（`tests/oracle_common.py` 的 `provenance_switches` / `provenance_vertex_stream`）
    **同时接受两代**，而且 `/1` 的开关值/顶点流事实一律是 **UNKNOWN（未知）** ——
    **不是** `null`（`null` 在 `/2` 里的意思是“采集时确实没声明”）。
* 选了多个模型实例时，每个实例一个 `oracle.obj<N>.jsonl`（骨名/序号会在实例间撞车，
  所以多实例不合并到一个文件里）。单实例时额外复制一份 `oracle.jsonl`。
* （只在配置了 `vertices` 时）`oracle.vertices.jsonl` —— 逐帧逐顶点的世界坐标，见上面「顶点模式」。

## 5. 记账

1. 把 `oracle.jsonl` 与 `provenance.json` 放进 `assets/oracle/`；
2. 把 `assets/oracle/status.json` 的 `collected` 改成 `true`，并更新 `reason`；
3. 在 `assets/oracle/README.md` 的记账表里补一行：文件、样机 + sha256、动作 + sha256、
   帧范围、MMDBridge / MMD 版本、执行人、时间、`oracle.jsonl` 的 sha256
   （`certutil -hashfile <file> SHA256` 或 `sha256sum`）；
4. 提交：`assets/oracle/**` 可以进仓库（自造样机的结果）。

## 6. 跑 H2

    P=/c/Users/korac/AppData/Local/Programs/Python/Python314/python.exe
    "$P" scripts/h2_compare.py \
        --ours <我们的 dump_bones.jsonl> \
        --oracle assets/oracle/oracle.jsonl \
        --bone リンク4 --axis y \
        --json h2.json
    echo "rc=$?"

* 先要有我们这一侧的 dump：
  `mmdm.exe dump_bones --model assets/fixtures/chain-hang.pmx --motion assets/fixtures/chain-hang.vmd --start 0 --end 60 --output ours.jsonl`
  （**注意**：要拿物理轨迹，得等票 05 的物理步进合进集成；在那之前 dump 是 FK 轨迹。）
* 退出码：`0` 全 PASS；`1` 有 FAIL；`3` 缺 oracle（未采集）——rc=3 **不是**错误，是"没采过"。
* 人工采集与我们的帧号可能差 1（VMD 帧 vs MMD 帧），用 `--shift` 对齐；
  骨名对不上（MMD 显示名 vs PMX 原名）时用 `--key idx --bone-index N`。
* 判定与理由写进 `h2.json`，票 08 的报告按 `assets/oracle/README.md` 的接口说明消费它。

## 7. 出问题时

| 现象 | 原因 | 处理 |
|---|---|---|
| 普通解释器里跑脚本，rc=3 | 正常：没有 MMDBridge 上下文 | 按本文档在 MMD 里跑 |
| AVI 导出期间什么都不发生 | ScriptCallSetting 没勾 / ScriptName 没选 | 插件设置里改 |
| 弹框提示 ExportFPS != 30 | 采集器要求逐 MMD 帧 | 把 ExportFPS 改成 30 |
| 没有写出任何文件，只有一行 warning | `objects` 没有对应实例（`get_object_size()` 不符） | 先在 MMD 里载入样机；或把 `objects` 改成 `"all"` |
| 顶点文件没出现 | `vertices` 还是默认 `"none"` | 把 `vertices` 设成 `"all"` 或 `[索引...]` |
| 顶点模式被跳过，只有一行 warning | 这个 MMDBridge 没有 `get_vertex*`（老版本） | 升级 MMDBridge，或只用骨骼级真值 |
| 顶点文件巨大 / 导得很慢 | `vertices = "all"` 是逐帧全顶点 | 收窄成 `[索引...]`，并只跑需要的帧 |
| 顶点行的 `buffer` 和模型实例序号对不上 | `buffer` 是**顶点缓冲**下标，不是模型实例序号 | 见「顶点模式」小节：先导 1 帧确认编号 |
| provenance 里 `switches` 三个键都是 `null` | 配置里没写 `switches`（清单要求必填） | 按 §2 的样例补上结构化字段（采集器不猜） |
| 采集器抛「找不到 hashing.py」 | 现场只装了采集器那一份 | 把 `<repo>/tools/hashing.py` 也复制进去（§1：**两份一起**），或补到与配置同目录那一边 |
| 采集器抛「找不到采集器自己的副本」 | 它没装在 `<MMD>/mmdbridge_scripts/` 下（或名字不是 `mmd_oracle_collect.py`） | 按 §1 复制成那个名字，或用配置键 `collector_path` 指定你在跑的那一份 |
| 采集器抛「`motion_path` 读不了 / 没有 `motion_path`」 | 配置里的 `model_path` / `motion_path` 不是本次真正喂给 MMD 的那两份文件 | 按 §2 改成真实路径（两者的 sha256 必须进 provenance，**不许**让采集器写 null） |
| provenance 里 `physics_reset` 是 `false` | 采集前没做「reset 物理 → 播到 StartFrame → 导」 | 按 §4 第 2 步做一遍再采；那一批数据的帧 0 **不能**当初始条件 |
| 读侧说 `/1` 的开关值是 UNKNOWN | 那是**历史记账**，它确实没记过开关值 | 正常（票 27）：`UNKNOWN` ≠ `null`；要开关值就重新采一份（`/2`） |
| 顶点对账总是差一帧 | 顶点流比骨骼流**晚 1 帧**（§3.1） | 按 `vertex_stream.lags_bone_stream_by_frames` 错位 |
| 顶点窗口第一帧对不上 | 首个采样疑似导出前缓冲区残留（§3.2） | 丢掉那一帧（`first_sample_frame`） |
| 帧 0 的物理量像是接着上一段算的 | 帧 0 是**历史量**（§3.3） | 采集时先 reset 物理 → 播到第 0 帧 → 再导 |
| `h2_compare.py` 说对齐不到共同帧 | 骨名不同 / 帧号整体偏移 | `--key idx`、`--shift`、`--bone-index` |
| 报告里 H2 显示 not executed | `h2.json` 不存在或 `h2_executed=false` | 正常，说明还没采；按本文档采完即可 |

## 8. 已经在仓库里的「干净 IK 真值」（票 28，2026-09-28）

**分析 IK 开关语义时不要再去 `.dsh/ground/collect2/` 找** —— 那两份已经入库：

| 入库目录 | 采集时喂给 MMD 的动作（= `assets/fixtures/` 里那份，**逐字节相同**） | 读出来的事实 |
|---|---|---|
| `assets/oracle/ikon-nocam/` | `ik-toggle-on-nocam.vmd`（0 相机键、IK 段**全 on**） | 腿链三根骨的世界平移**随帧变化** ⇒ MMD 解了 IK |
| `assets/oracle/ikoff-nocam/` | `ik-toggle-off-nocam.vmd`（0 相机键、IK 段**全 off**） | 同一批骨**逐帧恒等** ⇒ MMD 读了 off 轨、没解 IK |

* 两份都是**骨骼级**（`vertices: "none"`）⇒ 没有 `vertex_stream`（§3.1 那条**不适用**，不是漏记）；
* 两份的 `provenance.json` 是 **`/1`** ⇒ 读侧的开关值一律 **UNKNOWN（未知）**，**别**当成「当时是关的」；
* 入库时只改了一处：`motion.path` 的 **basename** 换成仓库样机（`sha256` 同一个值，因为两份文件逐字节相同），
  原始路径与源 provenance 的 sha256 记在文件的 `ingest` 块里；
* 守门的用例：`tests/test_28_clean_ik_truth_ingest.py`（含目录普查与五组反证）、
  `tests/test_13_oracle_samples.py`（`collected_samples` 的计数钉子）。
