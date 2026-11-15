# 真实 MMD 采集的对照数据（`assets/oracle/`）

## 目的

这里面是**真 MikuMikuDance**（+ MMDBridge）采下来的对照数据，用来判「我们 vs 真 MMD」：
H2 量级对比（`scripts/h2_compare.py`）与各用例的数值真值。

| 真值 | 采集 API | 产物 | 判什么 | 看不见什么 |
|---|---|---|---|---|
| **骨骼级** | `get_bone_matrix` | `<run>/oracle.jsonl` | 物理振幅 / 衰减时间常数 / 主频、骨骼 FK/IK 的世界矩阵 | 顶点蒙皮（SDEF、顶点形变） |
| **顶点级** | `get_vertex*` | `<run>/oracle.vertices.jsonl` | 逐顶点位置：蒙皮 / 形变（SDEF 补正、形态位移量） | 骨骼通道（要骨级就另采一份） |

两类**不能互相顶替**。本目录只放**自造样机**（`assets/fixtures/`）的采集结果；第三方模型资产只能待在
仓库外（`.dsh/ground/oracle/`）。`synthetic/` 是**合成对照**（负向自证），**不是** MMD 数据。

## 怎么用

* 真值要**显式给路径**：
  `scripts/h2_compare.py --ours <dump.jsonl> --oracle assets/oracle/<run>/oracle.jsonl --bone <骨名> --axis y --json h2.json`；
  默认 `--oracle` 是单文件 `assets/oracle/oracle.jsonl`，它**不存在** ⇒ 不给路径时 rc=3 /
  `NOT_EXECUTED` 是**正确状态**，不是缺陷。
* 每一份的采集现场读它自己的 `provenance.json`；**机器可见的总账是 `status.json`**
  （样机 / 帧范围 / 样本数 / `sha256` / `provenance_sha256`）。要引用某个数字就先按 `status.json`
  与盘上的字节重算 —— 本 README 不重复记那张表。

### 读数据的纪律（照 `provenance.json` 的 `vertex_stream` / `physics_reset` 办）

1. **顶点流比骨骼流晚 1 帧**（`lags_bone_stream_by_frames = 1`）⇒ 对账时顶点第 f 帧对骨骼第 f-1 帧。
2. **顶点窗口的第一个采样可能是残留**：`first_sample_is_garbage = true` 时**丢弃那一帧**的顶点采样
   （属正常，不是采集失败；骨骼级采样不受影响）。
3. **帧 0 的物理状态是历史量**：`physics_reset = false` 的那一份，帧 0 **不得**当初始条件 / 基准
   （要干净初值就走「reset 物理 → 播到第 0 帧 → 再导」）。
4. 采集输入：模型动作里**不许有相机帧**（非空相机段会让 MMD 读不到其后的 IK 段）；
   **开关值必须机器可读**（配置写 `switches`，采集器原样抄进 provenance）。

### 顶点级真值的使用须知

* `p` 是**变形之后的世界坐标**，不是形态偏移 ⇒ 判形态 / 蒙皮必须按
  `world = Σ_i w_i · (M_i^cur · M_i^rest^-1) · (v_rest + w_morph · offset)` 算（逆绑定与多骨混合都在里面）。
  **只有单骨权重（w = 1）的顶点**，世界位移才逐位等于形态偏移。
* `buffer` 是**本帧 finish 的顶点缓冲下标**，不是模型实例序号 ⇒ 产物每行都带 `buffer`，
  配置用 `vertex_buffers` 指定；`buffer` 与模型一一对应时下标 ≡ PMX 顶点号。

### 两代 `provenance` 形状（只有一条版本轴：`schema`）

* `/1`：**没有** `switches` / `vertex_stream` ⇒ 读侧对开关值与顶点流事实一律 **UNKNOWN（未知）**，
  **不是** `null`（`null` 在 `/2` 里的意思是「采集时**确实没声明**」），更不是「当时是关的」。
* `/2`：`switches` 必填；采了顶点就必有 `vertex_stream`（`vertices: "none"` 的那份没有它是合法的
  「没有那条流」，不是漏记）。有牙的校验在 `tests/oracle_common.py`。
* 已入库的 `/1` 记账**不许**悄悄升版：字节钉在 `status.json` 的 `provenance_sha256` 里。

### saba 的适用域（plan §17）

**saba 不是通用 oracle**：它读插值块的方式与我们 / `mmd_tools` 不同（块布局，以及区间曲线归左端点键
还是右端点键）。拿 saba 当 H2 / 求值的替身（本目录 `synthetic/` 就是这类用法）时，
**必须同时声明它落在下面哪一条**：

* 动作**每帧都是关键帧**（插值根本没被求值）；或
* 输入被构造成**两种读法读到同一组曲线**（且每个键相同 ⇒ 归属也不参与结果）。

任何**依赖插值曲线**的量（位置 / 频率 / 衰减 / 相位）在这两条之外**不许**用 saba 判定；
对真实 MMD 数据不受此限 —— **MMD 本身才是正确的仲裁者**。

## 怎么采（人工步骤，不进 CI）

1. 把 `scripts/mmd_oracle_collect.py` 与 **`tools/hashing.py` 两份一起**复制到 `<MMD>/mmdbridge_scripts/`
   （采集器要自己算自己的 sha256，也要给每份输入算摘要；找不到任何一份就报错、一个字节都不写）；
2. 在 MMD 里载入样机（`assets/fixtures/` 的模型 + 动作）；
3. MMDBridge 插件里选这个脚本、StartFrame / EndFrame、**ExportFPS = 30**；
4. 点「渲染到 AVI 文件」（脚本只在 AVI 导出期间被调用）；
5. 产物 `oracle.jsonl` + `provenance.json` 放进 `assets/oracle/<run>/`，并在 `status.json` 里加一条；
5b.（只在要判蒙皮 / 形变时）配置里打开 `vertices`，额外得到 `oracle.vertices.jsonl`；
6. 提交：`assets/oracle/**` 可以进仓库（只限自造样机的结果）。

配置 `mmdbridge_scripts/mmd_oracle_collect.config.json`（或用 `MMDM_ORACLE_CONFIG` 指到别处）：

| 键 | 值 | 作用 |
|---|---|---|
| `output_dir` | 路径（默认 `<MMD>/out/oracle`） | 产物落点 |
| `objects` | `[0]` / `"all"` | 采哪几个模型实例 |
| `bones` | `"all"` / 骨名或骨序号的列表 | 采哪些骨 |
| `matrix_layout` | `"dump_bones"`（默认）/ `"d3dmatrix"` | 输出前是否把 D3DMATRIX 转置成我们的布局（平移 3/7/11） |
| `vertices` | `"none"`（默认）/ `"all"` / 顶点序号列表 | 额外采顶点级真值 |
| `vertex_buffers` | `"all"` / 缓冲序号列表 | 只在 `vertices != "none"` 时生效 |
| `sample` | 名字 | 写进 provenance 的样机名 |
| `operator` | 名字 | 执行人 |
| `model_path` / `motion_path` | 路径（**必填**） | 两者的 sha256 进 provenance |
| `physics_reset` | 布尔 | 采前做没做「reset 物理 → 播到 StartFrame → 导」 |
| `switches` | 对象 | 原样抄进 provenance 的开关值（采集器不猜） |
| `collector_path` | 路径（可选） | 显式指定这一次在跑的是哪份副本 |

在**普通解释器**里跑采集器**故意** rc=3（没有 MMD 的 GUI 会话就没有 `RecWindow`，脚本不会被调用）
—— 这是明确失败，不要「修」它。

## `synthetic/`（合成对照）

用**参数已知**的合成信号证明 `scripts/h2_compare.py` **会 FAIL 也会 PASS**：结构模板是我们自己的
`mmdm dump_bones` 产物 `synthetic/chain-hang.dump_bones.jsonl`（提供帧数 / 骨名 / 其余骨骼），
`scripts/h2_make_fake_oracle.py` 只把末端骨 `リンク4` 的 y 平移换成解析模型（振幅 / τ / 主频三个乘数）。

* 六组对照的期望：`identity`、`amp-10pct`、`tau-x1.2` 各 3 PASS；`amp-50pct`、`tau-x2.0`、`freq-x5`
  各 FAIL 一条判据（rc=1）。
* 拿**真实 dump** 当 `ours` 的那一组**必须 FAIL**：`dump_bones` 不给 `--profile` ⇒ 那是 **FK 轨迹**
  （物理没推进）。这条锁在 `tests/test_12_oracle.py`，防止有人把合成对照读成「我们的物理通过了 H2」。
* 复现命令 / 参数 / 窗口两代口径以 `tests/test_12_oracle.py` 为准（它每次跑都重跑一遍并断言判定与比值）；
  `synthetic/control-results.json` 是它的实测产物。

## 报告侧怎么消费 `h2.json`（t09a4）

票 08 的报告**不 import** 本目录的任何东西，只读一个 `h2.json`：

* **路径**：相对**产物目录**的 `h2.json`（`scripts/h2_compare.py --json <path>` 写到哪就是哪）；
  文件不存在**不是错误**，是「未执行」。
* **判定规则**：`h2.json` 不存在、`h2_executed == false`、或 `summary.verdict == "NOT_EXECUTED"`
  ⇒ 显示 **H2: not executed**（附「oracle 未采集」）—— **绝不能渲染成 pass**；只有
  `h2_executed == true` 且 verdict 非空时才显示 PASS/FAIL，并列出 `criteria[]` 的 `ratio` 与 `thresholds`。
  `rc=3` 就是「未执行」，不影响 H1 的结论。
* **字段**：以 `scripts/h2_compare.py` 的输出为准（`schema = "mmdm.h2/1"`；`window` 段是票 03 追加的
  **可选**扩展，老 `h2.json` 没有它 ⇒ 报告按 `null` 渲染、照常工作）。
* 报告的文本与 JSON 里必须出现**「帧 0 的绝对量不可比」**（`h2.frame_zero_note` / `[INFO] H2 window: …`），
  **执行与否都要出现**；`alignment`（对齐到哪些帧）与 `window`（判定用了哪一段）是两件事。
* `synthetic/` 的结果**不是** H2 的结论：那几份 `h2_executed == true`，但 `provenance.synthetic == true`，
  报告按 H2 渲染时必须带上这个前提。
