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
* 真解释器：`C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe`（PATH 上的 `python` 是坏的 shim）。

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
| `h2_compare.py` 说对齐不到共同帧 | 骨名不同 / 帧号整体偏移 | `--key idx`、`--shift`、`--bone-index` |
| 报告里 H2 显示 not executed | `h2.json` 不存在或 `h2_executed=false` | 正常，说明还没采；按本文档采完即可 |
