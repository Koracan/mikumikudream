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

把 `scripts/mmd_oracle_collect.py` 复制到 `<MMD>/mmdbridge_scripts/`：

    copy scripts\mmd_oracle_collect.py "<MMD>\mmdbridge_scripts\mmd_oracle_collect.py"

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
  "notes": "链式下垂样机，帧 0..60"
}
```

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

**体积警告**：`"all"` 是**逐帧全顶点**。`hutao.pmx` 18609 顶点 × 121 帧 ≈ **225 万行**、几百 MB，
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

## 3. 在 MMD 里采集

1. 打开 MMD，载入 `assets/fixtures/chain-hang.pmx`，再把 `chain-hang.vmd` 拖到模型上；
2. 菜单 **MMDBridge -> 插件设置**：
   * ScriptName = `mmd_oracle_collect.py`
   * StartFrame = `0`，EndFrame = `60`
   * **ExportFPS = 30**（采集器只在 ExportFPS=30 时工作：它采的是逐 MMD 帧的帧号，
     和 `mmdm dump_bones --start/--end` 同一把尺子；不是 30 会拒绝写出数据并弹框提醒）；
   * ScriptCallSetting 勾上（`ScriptCallSetting=1`）；
3. 关掉插件设置，点 **文件 -> 渲染到 AVI 文件**（脚本**只**在 AVI 导出期间被调用）；
   导出过程会逐帧跑，MMD 会正常往前走；
4. 导出结束时会弹一个 messagebox 告诉你写了多少采样、写到哪。

产物在 `output_dir` 下：

* `oracle.jsonl` —— 逐帧逐骨的 JSONL，与 `mmdm dump_bones --format json` **同构**：
  `{"frame":N,"bone":"<PMX 原名>","idx":<序号>,"m":[16 个数，行主序，平移在 3/7/11，MMD 左手系]}`
* `provenance.json` —— MMDBridge/MMD 版本、样机与动作路径 + **sha256**、帧范围、执行人、
  执行时间、`manual_step: true`、矩阵布局、探测到的 MMD 可执行文件名与哈希。
* 选了多个模型实例时，每个实例一个 `oracle.obj<N>.jsonl`（骨名/序号会在实例间撞车，
  所以多实例不合并到一个文件里）。单实例时额外复制一份 `oracle.jsonl`。
* （只在配置了 `vertices` 时）`oracle.vertices.jsonl` —— 逐帧逐顶点的世界坐标，见上面「顶点模式」。

## 4. 记账

1. 把 `oracle.jsonl` 与 `provenance.json` 放进 `assets/oracle/`；
2. 把 `assets/oracle/status.json` 的 `collected` 改成 `true`，并更新 `reason`；
3. 在 `assets/oracle/README.md` 的记账表里补一行：文件、样机 + sha256、动作 + sha256、
   帧范围、MMDBridge / MMD 版本、执行人、时间、`oracle.jsonl` 的 sha256
   （`certutil -hashfile <file> SHA256` 或 `sha256sum`）；
4. 提交：`assets/oracle/**` 可以进仓库（自造样机的结果）。

## 5. 跑 H2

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

## 6. 出问题时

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
| `h2_compare.py` 说对齐不到共同帧 | 骨名不同 / 帧号整体偏移 | `--key idx`、`--shift`、`--bone-index` |
| 报告里 H2 显示 not executed | `h2.json` 不存在或 `h2_executed=false` | 正常，说明还没采；按本文档采完即可 |
