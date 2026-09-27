# H2 oracle 资产（真实 MMD 采集）

这个目录放的是**票 09 的 H2 对照数据**：用 MMDBridge 的 `get_bone_matrix` 在**真实 MikuMikuDance**
里逐帧采集自造样机的骨骼世界矩阵，供 `scripts/h2_compare.py` 做量级对比。

> **未执行（NOT EXECUTED）**：本仓库到目前为止**没有采到任何真实 MMD 数据**。
> 机器可见的标记在 `status.json`（`collected: false`）。
> 缺数据时 `scripts/h2_compare.py` 返回 **rc=3** 且把 `h2.json` 写成
> `h2_executed=false` / `summary.verdict="NOT_EXECUTED"` —— 它不是 PASS，也不许被当成 PASS。
> 目录里的 `synthetic/` 是**合成对照**（负向自证），**不是** MMD 数据。

## 目录内容

| 路径 | 是什么 | 能不能进仓库 |
|---|---|---|
| `status.json` | 机器可见的采集状态（现在是 `collected: false`） | 是 |
| `provenance.template.json` | 采集时 `provenance.json` 的字段模板 + 当前自造样机的 sha256 | 是 |
| `oracle.jsonl` | **真实 oracle 的落点；现在不存在**（`h2_compare.py` 的默认 `--oracle`） | 采集后是（只放自造样机） |
| 同目录的 `provenance.json` | 采集脚本自动写出：MMDBridge/MMD 版本、样机与动作路径 + sha256、帧范围、执行人、时间、`manual_step: true` | 是 |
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
6. 记账：在本文件下面的表里补一行 sha256。

**为什么必须人工**：MMDBridge 是 MMD 的 D3D9 GUI 插件，脚本由它的 `Present` 钩子在
「RecWindow（AVI 导出窗口）存在」期间调用（`D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:115-131`
与 `:2425-2501`）。没有 MMD 的 GUI 会话就没有 `RecWindow`，脚本一辈子不会被调用。
所以 `scripts/mmd_oracle_collect.py` 在普通解释器里**故意** rc=3 明确失败。

## 记账表（采集后由人工补全）

| 文件 | 样机 + sha256 | 动作 + sha256 | 帧范围 | MMDBridge / MMD | 执行人 | 采集时间 | oracle.jsonl sha256 |
|---|---|---|---|---|---|---|---|
| *（未采集）* | chain-hang.pmx `02b08eee0cf346a3b0654fb74cacdb89e3e7fac6e76871fdaddb3380b2c5f7c2` | chain-hang.vmd `6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de` | 0..60 @30fps | — | — | — | — |

## 合成对照（`synthetic/`）—— 负向自证，不是数据

真 oracle 拿不到，所以用**参数已知**的合成对照证明 `scripts/h2_compare.py` 不是永远绿的。
基准是我们自己的 `mmdm dump_bones` 产物（`synthetic/chain-hang.dump_bones.jsonl`），
`scripts/h2_make_fake_oracle.py` 只把末端骨 `リンク4` 的 y 平移换成一个解析模型：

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

实测（同 `synthetic/control-results.json`；2026-09-28 实测，rc 与判定都在里面）：

| 组 | 注入的乘数 | 振幅比值 | τ 比值 | 主频比值 | 结论 | rc |
|---|---|---|---|---|---|---|
| identity | 1 / 1 / 1 | 1.000 | 1.000 | 1.000 | 3 PASS | 0 |
| amp-10pct | **1.1** / 1 / 1 | **1.100** | 1.000 | 1.000 | 3 PASS | 0 |
| amp-50pct | **1.5** / 1 / 1 | **1.500** | 1.000 | 1.000 | 振幅 FAIL | 1 |
| tau-x1.2 | 1 / **1.2** / 1 | 1.051 | **1.207** | 1.000 | 3 PASS | 0 |
| tau-x2.0 | 1 / **2.0** / 1 | 1.163 | **2.063** | 1.000 | τ FAIL | 1 |
| freq-x5 | 1 / 1 / **5.0** | 1.122 | 0.935 | **5.000** | 主频 FAIL | 1 |

`synthetic/chain-hang.dump_bones.jsonl` 的来历（这份是**我们自己的** dump，不是 MMD 数据）：

    # t04 分支 393bb53015035dcbb2a45880f91029e30460a43a 的构建产物
    mmdm.exe dump_bones --model assets/fixtures/chain-hang.pmx \
        --motion assets/fixtures/chain-hang.vmd --start 0 --end 60 \
        --output assets/oracle/synthetic/chain-hang.dump_bones.jsonl
    # sha256 = 54cf2608b6b65b26d3c3e631c43e06382474ced7d871dd65966fdbd1fe546213
    # 427 个采样 = 61 帧 x 7 骨

注意：这份 dump 产生时**集成构建的物理还是空实现**（`eval.physics_not_advanced`），
所以它是 FK 轨迹而不是物理轨迹。**这正是"真 oracle + 真物理 H2 判定"至今未执行的一部分**：
集成分支还没有票 05 的物理步进。合成对照只用来证明比较器的机制，与物理无关。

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
* **判定规则（硬要求）**：
  1. `h2.json` 不存在 → 报告显示 **H2: not executed**（附"oracle 未采集"），**不是 pass**；
  2. `h2_executed == false` 或 `summary.verdict == "NOT_EXECUTED"` → 显示 **not executed**；
     绝不能把 `criteria` 为空、或某条判据 `verdict` 为空的情况渲染成 pass；
  3. 只有 `h2_executed == true` 且 `summary.verdict` 非空时才显示 PASS/FAIL，
     并把 `criteria[]` 的 `ratio` 与 `thresholds` 一起列出来；
  4. `scripts/h2_compare.py` 的 **rc=3 就是"未执行"**，不是错误，也不影响 H1 的结论。
* **不要**把 `assets/oracle/synthetic/` 的结果当成 H2 的结论：那些是合成对照，
  `h2_executed` 是 true 但 `provenance.synthetic == true`，报告按 H2 渲染时必须带上这个前提。
