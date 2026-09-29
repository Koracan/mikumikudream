# 09: oracle 采集与 H2 对比

**What to build:** 一个把我们的物理结果与真实 MikuMikuDance 做量级对比的离线通路——它不进 CI，但让「大体效果一致」这句要求有据可查。

**Blocked by:** 08

**Status:** in-progress

（通路、比较器、负向自证都做完了；**真 MMD 采集与真数据 H2 判定没有执行**，原因见 Comments 的「未执行清单」，
所以**不是** done。）

- [x] 一个离线脚本，用现成的 MMDBridge 接口（get_bone_matrix）在真实 MMD 中采集自造样机的逐帧骨骼世界矩阵
      —— 脚本写了并按 MMDBridge 的真实接口核对过（Comments 里有文件:行）；**在真实 MMD 里跑这一步未执行**
- [x] 采集结果落成可进仓库的资产（只使用自造样机，不涉及任何受作者 EULA 限制的模型）
      —— 落点、命名、记账表与 provenance 字段都定好了；**真实产物未采集**（`assets/oracle/status.json: collected=false`）
- [x] 刷新流程被文档化：需要真实 MMD、需要人工步骤、明确不进 CI（`docs/mmd-oracle-refresh.md`）
- [x] H2 比较器按宽容差判定：振幅 ±20%、衰减时间常数 ±30%、主频同量级（`scripts/h2_compare.py`，三态实测）
- [x] H2 结果接进 08 的报告 —— 只交付**接口说明**（`assets/oracle/README.md` 的 t09a4 一节），没碰 `src/report/**`

## Comments

**t09a（本段）**：能跑的全部跑了；**真 MMD 采集与真数据 H2 判定没有执行**（见文末「未执行清单」）。

### 交付与落点

- 分支 `t09-oracle`（基于 `impl/cli-bake-pipeline` 的 `5179026`），worktree `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t09`。
- `scripts/mmd_oracle_collect.py` —— 采集器（**在真实 MMD 里由 MMDBridge 加载运行**，人工步骤）。
- `scripts/h2_compare.py` —— H2 比较器（吃两份 JSONL，本机可自动化跑）。
- `scripts/h2_make_fake_oracle.py` —— 负向自证用的合成扰动器（不是采集器）。
- `assets/oracle/status.json`、`provenance.template.json`、`README.md`、`synthetic/**`。
- `docs/mmd-oracle-refresh.md` —— 人工刷新流程。
- `tests/test_09_oracle.py` + `tests/fake_mmdbridge_for_tests/`（测试替身）。
- **比较器放 `scripts/` 而不是 `tools/`**：按 plan §2 的冻结布局（`scripts/  手工/离线脚本（09 的 oracle 采集等）`）。
  这里要分清的是**能力**而不是目录：**比较器可以自动化**（只吃两份 JSONL，本机就能跑，测试里天天跑），
  **采集器不可自动化**（要真实 MMD 的 GUI + MMDBridge 的 AVI 导出会话）。
  两者同放在 `scripts/` 下，并在脚本 docstring 与 README 里各自标注了"可自动化/不可自动化"。

### MMDBridge 的真实接口结论（文件:行；只读参考，**没有复制任何 MMDBridge 代码**）

读的是 `D:\Koracan\source\cpp\mmdbridge\src\`：

1. `get_bone_matrix(at, bone_index)`：**`src/d3d9/d3d9.cpp:1327-1343`**，返回
   `std::vector<float>`，内容是把 `D3DMATRIX mat = ExpGetPmdBoneWorldMat(at, bone_index)`
   按 `for i in 0..3: for k in 0..3: push(mat.m[i][k])` 摊平的 **16 个 float**。
2. `ExpGetPmdBoneWorldMat` 是 MMD 导出 DLL 的函数指针：声明 `src/d3d9/d3d9.h:36`、`d3d9.cpp:552`，
   用 `LOAD_FUNC` 从 MMD 取地址 `d3d9.cpp:626`。
3. ★**两侧矩阵布局不同构，必须转置**★ D3D/D3DX 是**行向量**约定（p' = p·M），平移在第 4 行 →
   摊平后下标 **12/13/14**。MMDBridge 自己也是这么用的：`src/d3d9/vmd.cpp:660-667` 把 D3DMATRIX
   原样塞进 `Imath::Matrix44`，`:725-727` 用 `local[3][0..2]` 取平移。
   而我们的 `dump_bones` 是行主序 + 列向量约定，平移在 **3/7/11**
   （`src/eval/dump_bones_operator.cpp:6-7` 的注释，实测 dump 也确认：`アンカー` 的 y=2 落在 `m[7]`）。
   所以采集器默认把 D3DMATRIX **转置**成我们的布局（配置 `matrix_layout: "dump_bones"`）；
   不转置两侧就不同构，比较器会读出完全不同的平移。**这是本票最要命的一条接口事实。**
4. 脚本是怎么被加载/调用的：
   - 路径 = `base_path + "mmdbridge_scripts/" + ScriptName`（ini `[Settings] ScriptName`），
     文件**整份读成文本**：`d3d9.cpp:754-781`（`reload_python_script`）。
   - 每个导出帧用 `py::eval<py::eval_statements>(script, __main__.__dict__)` **整份重跑**：
     `d3d9.cpp:1587-1633`（`run_python_script`）。**没有 main() 入口、没有 argv、没有 `__file__`。**
   - 调用点在 D3D9 的 `Present` 钩子里：`d3d9.cpp:2473-2501`，三重门控
     `IsValidFrame()`（= `g_isAviExporting`，`:2425-2428`；RecWindow 创建时置真，`:115-119`）
     && `IsValidCallSetting()`（ini `ScriptCallSetting==1`，`:2420-2423`、`:2088-2095`）
     && `IsValidTechniq()`；同一目标帧只跑一次（`:2496-2500` 的 `exportedFrames`）。
   - 脚本在 `mmd_30fps_frame == start_frame` 时被 reload（`:2491-2495`）；因为都是往同一个
     `__main__` 字典里 exec，**模块级全局变量在帧之间是保留的**，但状态最终仍以磁盘文件为准。
5. 其它用到的 API（均在 `d3d9.cpp:1509-1585` 的 `PYBIND11_MODULE` 里注册）：
   `get_object_size()` `:1255`、`get_object_filename(at)` `:1283`、`get_bone_size(at)` `:1260`、
   `get_bone_name(at,i)` `:1310`（CP932→UTF-8）、`get_frame_number()` `:1198`（导出期 = `int(time*export_fps)`）、
   `get_start_frame()/get_end_frame()` `:1210/:1215`、`get_export_fps()` `:1230`、`get_base_path()` `:1104`。
   **MMDBridge 没有暴露版本号**（模块里没有对应的 `m.def`），所以 provenance 里的
   `mmdbridge_version` / `mmd_version` 只能人工填；MMD 可执行文件名与 sha256 由采集器自己探测。
6. 官方文档坐实触发时机：`docs/how_to_use.md:33` "The Python script will execute when render to AVI file."

### 采集器 `scripts/mmd_oracle_collect.py`

- 按上面的接口写：**顶层脚本**（每帧整份重跑）、不用 `__file__`、配置从
  `MMDM_ORACLE_CONFIG` 或 `<base_path>/mmdbridge_scripts/mmd_oracle_collect.config.json` 读；
  逐帧门控照抄 `mmdbridge_vmd_mode1.py:81-113` 的写法（`frame == start` 截断 /
  `start <= frame <= end` 写 / `frame == end` 收尾，并在结束时弹 messagebox）。
- 输出与 `dump_bones --format json` **同构**：`{"frame":N,"bone":"<PMX 原名>","idx":K,"m":[16]}`；
  同目录写 `provenance.json`（MMDBridge/MMD 版本、样机与动作路径 + **sha256**、帧范围、执行人、时间、
  `manual_step: true`、矩阵布局、MMD 可执行文件探测结果、采样数）。
- **没有 MMD 环境时必须明确失败**：`python scripts/mmd_oracle_collect.py --help`（或任何参数、或没有参数）
  都打印"此脚本必须在 MMDBridge 环境内的 MMD 中运行" + 用法，**rc=3，一个文件都不建**（实测过）。
- 额外要求 `ExportFPS == 30`：不是 30 就拒采（弹框 + warning，不写任何数据）——
  采的是"逐 MMD 帧"的帧号，必须和 `dump_bones --start/--end` 同一把尺子。
- **实测（用测试替身驱动，不是真 MMD）**：`tests/fake_mmdbridge_for_tests/`（测试替身，
  **不是 MMDBridge 的代码**，是照 `d3d9.cpp` 的签名自己写的）按 `d3d9.cpp:1587-1633` 的方式
  把采集器跑了 5 帧：写出 15 个采样、**转置正确**（替身给 D3D 的 12/13/14，我们收到 3/7/11；
  非平凡旋转块也被转置）、provenance 字段齐全（sha256/帧范围/manual_step 都在）。

### 比较器 `scripts/h2_compare.py`

输入两侧同构 JSONL，按 `(frame, bone)` 对齐；`--key idx` 改按 `(frame, idx)`（骨名对不上时用），
`--shift N` 表示 oracle 的帧号 f 对齐到我们的 f+N（与 plan §10 的 `compare_pose_jsonl.py --shift` 同向）。

三条判据的**定义**（同时写进 `h2.json` 的 `criteria[].definition` 与 `--definitions`）：

1. **振幅 ±20%**：在两侧共有帧区间上取所选信号的 `(max-min)/2`；比值 = oracle/ours ∈ [0.8, 1.2]。
2. **衰减时间常数 ±30%**：把区间等分成 6 段（`--segments`），第 i 段取 `A_i=(max-min)/2` 作包络值、
   横轴 `t_i=(段内平均帧号-首帧)/fps`，对 `ln A_i = a + b·t_i` 做最小二乘，`τ = -1/b`；
   比值 = τ_oracle/τ_ours ∈ [0.7, 1.3]。`b >= 0`（不衰减）或有效窗口 < 3 个 → `not_measurable` → **FAIL**
   （宁可红，不要静默绿）。
3. **主频同量级**：去均值 → Hann 窗 → 零填充到 ≥8N 的 2 的幂 → FFT → 取 k≥1 的幅度最大 bin，
   `f = k·fps/Nfft`；比值 = f_oracle/f_ours ∈ [0.5, 2.0]。
   **"同量级"的操作化定义 = 相差不到一个因子 2。** 理由：票面自带的负向自证要求"主频 ×5 **必须** FAIL"，
   阈值必须比 5 紧；若把"同量级"读成"同一个数量级（10 倍以内）"，×5 反而会判 PASS，与票面自相矛盾。
   这个选择写进了 `--definitions` 与 `criteria[].rule`，可用 `--freq-min/--freq-max` 改。

**信号怎么取（骨骼/关节意义）**：`--signal pos`（默认）= 所选骨世界平移的某一轴
（`--axis auto` 取我们这侧 peak-to-peak 最大的轴，**两侧用同一个轴**）；`--signal swing` = 关节摆角，
即 `(tip-pivot)` 相对首帧方向的夹角（`--pivot-bone` 指定支点骨）；`--signal angle` = 世界旋转
相对首帧的测地角。链式下垂样机取**末端骨** `リンク4` 的 y 平移；单关节振子取摆角。
不指定时自动选骨（三轴跨度最大的那根，平手按 (idx, bone) 取最小，保证确定性）。

**退出码**：0 = 三条全 PASS；1 = 有 FAIL；2 = 用法/数据错误（不是判据结论）；
**3 = 缺 oracle 数据（未采集）**。rc=3 时 `h2.json` 里 `h2_executed=false`、
`summary.verdict="NOT_EXECUTED"`、`criteria=[]`，**任何一条判据都不会是 PASS**
（`tests/test_09_oracle.py` 有专门断言这一条：缺数据绝不算 PASS）。

### 实测：比较器三态

| 场景 | rc | `h2.json` 的 summary | 说明 |
|---|---|---|---|
| oracle 文件不存在（含默认路径 `assets/oracle/oracle.jsonl`） | **3** | `NOT_EXECUTED`，criteria=[] | 真 oracle 未采集 |
| oracle 存在但是空文件 | **3** | `NOT_EXECUTED` | 同上 |
| identity（oracle = ours） | **0** | `PASS` 3 PASS / 0 FAIL | |
| 振幅 ×1.5 的假 oracle | **1** | `FAIL`（振幅 FAIL） | |
| 两侧都恒为 0 | **1** | `FAIL`（振幅"比值不可定义"） | 0 不是 PASS |
| 骨名对不上且没给 `--key idx` | **2** | 数据错误 | 不静默 |
| `--shift -1` 对齐帧号 +1 的 oracle | **0** | `PASS` | 61 帧全对齐 |

### 实测：合成对照六组（表 A，负向自证的硬证据）

结构模板是**我们自己的** dump（`assets/oracle/synthetic/chain-hang.dump_bones.jsonl`，
来自 t04 分支 `393bb53015035dcbb2a45880f91029e30460a43a` 的 `mmdm.exe dump_bones`，
427 个采样 = 61 帧 × 7 骨，sha256 `54cf2608b6b65b26d3c3e631c43e06382474ced7d871dd65966fdbd1fe546213`）。
`scripts/h2_make_fake_oracle.py` 只把末端骨 `リンク4` 的 y 平移换成
`首帧值 + A·amp_scale·exp(-t/(T·tau_scale))·sin(2πF·freq_scale·t)`（A=0.6, T=1.5s, F=1.0Hz, 30fps, 帧 0..60），
于是三条判据的期望比值**就是**三个乘数。

> **★ 措辞更正（响应集成方复核）★ 下表这六组的 `ours` 侧也是合成信号**
> （`control-ours.jsonl`，与各 oracle 由**同一个**生成器、**同一组**参数产出），
> 也就是「生成器 vs 它自己」；那份真实 dump 在这些组里**只当结构模板**（帧数/骨名/其余骨骼）。
> 所以 `identity` 那一行的 1.000/1.000/1.000 **不是**"我们的数据通过了这三条"，
> 这张表证明的是**比较器的机制**。真数据当 `ours` 的那一组单列在**表 B**。

| 组（表 A：合成 ours） | 这张表在比什么 | 注入乘数 (amp/tau/freq) | 振幅比值 | τ 比值 | 主频比值 | 判定 | rc |
|---|---|---|---|---|---|---|---|
| `identity`（生成器自洽） | 合成 ours **vs 它自己** | 1 / 1 / 1 | 1.000 | 1.000 | 1.000 | 3 PASS | 0 |
| `amp-10pct` | 合成 ours vs 振幅 ×1.1 | **1.1** / 1 / 1 | **1.100** | 1.000 | 1.000 | 3 PASS | 0 |
| `amp-50pct` | 合成 ours vs 振幅 ×1.5 | **1.5** / 1 / 1 | **1.500** | 1.000 | 1.000 | **振幅 FAIL** | 1 |
| `tau-x1.2` | 合成 ours vs τ ×1.2 | 1 / **1.2** / 1 | 1.051 | **1.207** | 1.000 | 3 PASS | 0 |
| `tau-x2.0` | 合成 ours vs τ ×2.0 | 1 / **2.0** / 1 | 1.163 | **2.063** | 1.000 | **τ FAIL** | 1 |
| `freq-x5` | 合成 ours vs 主频 ×5 | 1 / 1 / **5.0** | 1.122 | 0.935 | **5.000** | **主频 FAIL** | 1 |

完整机器可读证据在 `assets/oracle/synthetic/control-results.json`（这六组在 `groups` 里，
每条判据的实测值、比值、阈值、判定、rc 都有；文件顶部还有一个 `warning` 字段专门提醒
"ours 侧是合成的"）。`tests/test_09_oracle.py::test_six_control_groups`
每次跑测试都会把这六组重算一遍并断言判定与比值，所以这六组数字不是一次性贴图。

### 实测：表 B —— **真数据当 `ours`**（诚实状态锁，新增）

    "$P" scripts/h2_compare.py --ours assets/oracle/synthetic/chain-hang.dump_bones.jsonl \
         --oracle assets/oracle/synthetic/control-ours.jsonl --bone リンク4 --axis y --json h2.json

| ours | oracle | 振幅比值 | τ 比值 | 主频比值 | 判定 | rc |
|---|---|---|---|---|---|---|
| **真实 dump**（票 04 的 FK 轨迹） | 合成衰减信号 | 1.079（PASS） | `null`（ours 侧 not_measurable：包络**在长**，斜率 b = +0.9868）→ **FAIL** | **2.125** → **FAIL** | **FAIL**（1 PASS / 2 FAIL） | **1** |

**为什么这一组必须 FAIL、而且不该被"修好"**：这份真实 dump 产生时**集成构建的物理还是空实现**
（`eval.physics_not_advanced`），它是**票 04 的 FK 轨迹**——包络单调上升（τ 因此不可测）、
没有物理振荡（主频对不上）。一句话：**票 05 的物理合进集成之前，H2 不可能 PASS，也不该 PASS。**
票 05 落地后请重跑这一组；那时若**仍然** FAIL，才说明我们的物理真的与真实 MMD 差着量级。

这一组被 `tests/test_09_oracle.py::test_real_dump_as_ours_fails_until_physics_lands` **锁成断言**
（断言里写清了"这是我们**当前**的诚实状态 + 票 05 落地后重跑"），目的就是**防止以后有人拿表 A 的
合成对照当成"我们的物理通过了 H2"**。同一条测试还断言合成 ours 与真实 dump 的 sha256 不同。

### t09a4：票 08 的报告怎么消费 `h2.json`（只定义接口，**没碰** `src/report/**`）

写在 `assets/oracle/README.md` 的「t09a4」一节。要点：报告只读（相对产物目录的）`h2.json`，
看 `h2_executed` / `summary.verdict` / `summary.passed|failed|not_executed` / `criteria[]` /
`inputs.*.sha256` / `not_executed_reason` / `provenance`；**`h2.json` 不存在、或
`h2_executed==false`、或 `verdict=="NOT_EXECUTED"` → 报告必须写 not executed，绝不许写 pass**；
`h2_compare.py` 的 **rc=3 就是"未执行"**，不是错误，也不影响 H1 的结论。

### 未执行清单（明确不闭环的地方）

1. **真实 MMD 采集本身：未执行。** 本环境装不了、也不能驱动真实 MikuMikuDance 的 GUI；
   MMDBridge 只在 MMD 的「渲染到 AVI 文件」期间（RecWindow 存在时）调用脚本
   （`d3d9.cpp:115-131`、`:2425-2501`），没有这个 GUI 会话就没有数据。
   机器可见标记：`assets/oracle/status.json` 的 `collected: false`，
   且 `assets/oracle/oracle.jsonl` **不存在**（`tests/test_09_oracle.py` 里也断言了这一点）。
2. **真数据的 H2 判定：未执行。** 前提是第 1 条。现在跑
   `h2_compare.py --oracle assets/oracle/oracle.jsonl` 只会得到 rc=3 / `NOT_EXECUTED`，
   本票**没有**把它算成 PASS，也没有拿合成对照冒充真数据结论。
3. **我们这一侧的物理轨迹也还没有**：集成分支（`5179026`）里没有票 05 的物理步进，
   `dump_bones` 现在跑出来的是 FK 轨迹（日志里有 `eval.physics_not_advanced`）。
   "物理 vs 真实 MMD"的对比在票 05 合进集成之前根本无法成立。这里的合成对照只用来说明
   **比较器的机制**，与物理无关。
4. **采集器只在测试替身上跑过**，没有在真 MMD 里跑过。替身是照 `d3d9.cpp` 的签名与调用方式
   自己写的（没有复制 MMDBridge 的代码），它能证明代码路径（转置、帧门控、JSONL 形状、provenance），
   但不能替代真实 MMD 的行为确认。

### 验收命令

    P=/c/Users/korac/AppData/Local/Programs/Python/Python314/python.exe
    # 1) 采集器在无 MMD 环境下必须明确失败（rc=3，且不建任何文件）
    "$P" scripts/mmd_oracle_collect.py --help ; echo rc=$?      # -> rc=3
    # 2) 比较器三态
    "$P" scripts/h2_compare.py --ours assets/oracle/synthetic/control-ours.jsonl ; echo rc=$?   # 缺 oracle -> rc=3
    "$P" scripts/h2_compare.py --ours ...ours --oracle ...identity --json h2.json ; echo rc=$?  # -> rc=0
    "$P" scripts/h2_compare.py --ours ...ours --oracle ...amp-50pct --json h2.json ; echo rc=$? # -> rc=1
    # 3) 表 B：真数据当 ours —— 现在**必须** rc=1（票 05 合入前不该 PASS）
    "$P" scripts/h2_compare.py --ours assets/oracle/synthetic/chain-hang.dump_bones.jsonl \
         --oracle assets/oracle/synthetic/control-ours.jsonl --bone リンク4 --axis y --json h2.json
    echo rc=$?                                                                  # -> rc=1
    # 4) 六组合成对照 + 表 B 的断言（生成 + 判定；见 assets/oracle/README.md 的复现命令）
    "$P" -m unittest discover -s tests -p 'test_09_oracle.py' -t tests -v
    # 5) 全量回归
    cmd //c tools\test.bat

实测（第一轮，集成 HEAD `5179026`）：`test_09_oracle.py` **13 个用例全绿**；
第二轮（本轮增补表 B 之后）**14 个用例全绿**，见文末「第二轮：响应集成方复核」。
全量 `tools\test.bat` 的结果见下一条 Comments。

**`cmd //c tools\test.bat` 实测（第一轮，集成 HEAD `5179026`）**：构建通过，
`Ran 88 tests ... OK` / `[OK] 88 个用例全部通过` / `[OK] tests` / `RC=0`
；第二轮在集成 HEAD `d0a44eb` 上重跑，见文末。
本段只新增 `scripts/**`、`assets/oracle/**`、`docs/mmd-oracle-refresh.md`、`tests/test_09_*`、
`tests/fake_mmdbridge_for_tests/**`，**没有改任何源码目录、`src/report/**`、别人的 tools/tests、
`assets/fixtures/**`、顶层 CMakeLists、`cmake/**`、`third_party/**`、`.dsh/vendor/**`**
（`git status` 只有本段新增的文件 + 这张票自己）。

**`assets/fixtures/**` 只读使用**：合成对照的结构基准由 `assets/fixtures/chain-hang.pmx/.vmd` 生成，
没有改动它们（sha256 记在 `assets/oracle/README.md` 的记账表里：
pmx `02b08eee...f7c2`、vmd `6293cb57...70de`）。

**提交**：实现提交 `e80e6cb6b9d2973af1756933ea5225533b7cc358`（分支 `t09-oracle`）；
本行所在的票据更新是它的后继提交（只改这张票 + `assets/oracle/.gitattributes`）。
`assets/oracle/.gitattributes` 里给 `*.jsonl/*.json/*.md` 打了 `-text`：oracle 资产是逐字节记账的（README 与 provenance 里有 sha256），`core.autocrlf=true` 会让新 checkout 的字节
与记账值不符——和 `assets/fixtures/.gitattributes` 同一个理由。

---

### 第二轮：响应集成方复核（表 A 措辞更正 + 新增表 B「真数据当 ours」）

集成方（tech lead）按票面命令复现六组时发现：拿**真实** dump 当 `ours` 对不上那张表，
读 `tests/test_09_oracle.py` 才看出表 A 的 `ours` 侧也是**合成信号**
（`control-ours.jsonl` 与各 oracle 由同一个生成器、同一组参数产出），
`identity` 那行其实是「生成器 vs 它自己」。
**这个意见是对的：第一轮的措辞会让人读成"我们的数据通过了这三条"。** 本轮按它的要求改：

**1) 表 A 的措辞更正**（票 + `assets/oracle/README.md` + `synthetic/control-results.json` 三处同步）

- 表头改成「表 A：这张表在比什么」，逐行写清；
- `identity` 那行改名为「**生成器自洽（合成 ours vs 它自己）**」；
- 表下加一句：**本表的 `ours` 侧同为合成信号**，那份真实 dump 在这些组里**只当结构模板**
  （提供帧数/骨名/其余骨骼），所以这张表证明的是**比较器的机制**，不是"我们的物理通过了 H2"；
- `control-results.json` 顶部新增 `warning` 字段（同样的话），每条记录新增 `label`，
  逐条写明"在比什么"；`real_ours_group` 单列。

**2) 新增表 B（第 7 组）：真数据当 `ours`** —— `--ours` = 真实的
`synthetic/chain-hang.dump_bones.jsonl`（票 04 的 **FK 轨迹**），`--oracle` = 合成衰减信号
（`control-ours.jsonl`）：

| ours | oracle | 振幅比值 | τ 比值 | 主频比值 | 判定 | rc |
|---|---|---|---|---|---|---|
| **真实 dump** | 合成衰减信号 | 1.079（PASS） | `null`（ours 侧 not_measurable：包络**在长**，斜率 b = **+0.986754**）→ **FAIL** | **2.125** → **FAIL** | **FAIL**（1 PASS / 2 FAIL） | **1** |

（与集成方复核给的数字一致；它报的斜率是 +0.9823、我这边默认 `--segments 6` 实测 +0.986754 ——
这个斜率依赖分段数（5 段 0.97363 / 6 段 0.98675 / 7 段 0.998996），两者结论完全相同：b > 0 → τ 不可测。）

**3) 把它锁成断言**：`tests/test_09_oracle.py::test_real_dump_as_ours_fails_until_physics_lands`

- 断言 rc=1、`summary.verdict == "FAIL"`、`failed == 2`；
- `amplitude` PASS 且比值 ≈ 1.079124；`decay_tau` FAIL 且 `ratio is None`、
  reason 含 `not_measurable` 与 `不衰减`；`dominant_frequency` FAIL 且比值 ≈ 2.125
  （ours 0.46875 Hz / oracle 0.996094 Hz）；
- `inputs.ours.sha256` 必须等于那份**真实 dump** 的 sha256（证明 ours 侧真的是真数据）；
- docstring 里写明：**这是我们当前的诚实状态**；**票 05 的物理合进集成之前，H2 不可能 PASS，
  而且不该 PASS**；票 05 落地后请重跑这一组，那时若**仍然** FAIL 才说明我们的物理真的有问题，
  届时再来改这个断言；
- `test_six_control_groups` 结尾再加一条断言：**合成 ours 与真实 dump 的 sha256 必须不同**
  —— 顺手防住"把表 A 当成真数据 PASS"这条歧路。

**4) 文档同步**：`assets/oracle/README.md` 的合成对照一节拆成**表 A / 表 B**，
表 B 附复现命令与"为什么这组必须 FAIL"；`docs/mmd-oracle-refresh.md` 不变
（它的第 5 节已经写了"要拿物理轨迹得等票 05"）。

**验收（第二轮，基于集成分支 `d0a44eb`）**

- `cmd //c tools\test.bat`：**`Ran 117 tests ... OK` / `[OK] 117 个用例全部通过` / `RC=0`**
  （集成方那边是 116，本轮新增表 B 的那个用例 → 117）。
- `tests/test_09_oracle.py` **14 个用例全绿**；从版本库 checkout 的树（临时 worktree，用后即删）
  复跑同样 14 绿，且 `chain-hang.dump_bones.jsonl` 的 sha256 与记账值一致。
- 本轮 `git status` 只动了：这张票、`tests/test_09_oracle.py`、`assets/oracle/README.md`、
  `assets/oracle/synthetic/control-results.json`。**没有**碰源码、`src/report/**`、
  别人的 tools/tests、`assets/fixtures/**`、顶层 CMakeLists、`cmake/**`、`third_party/**`、
  `.dsh/vendor/**`。

### reanchor-after-t18：基线第三次重生成（2026-09-28）

票 18（插值曲线归属：左端点 → **右端点/目标键**）动的是**求值结果本身**，所以这份结构基准必须再生成一次。

**命令一字未变**（`assets/oracle/README.md` 里那条），产物：

* `chain-hang.dump_bones.jsonl`：`285eed8b…` → **`c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695`**
  （427 样本不变；354/427 个采样变了，最差 (frame 28, リンク4) 0.14086；帧 0/60 是关键帧、逐位未变）。
* 6 份 `control-*.jsonl` 跟着重生成；`control-results.json` 的 `baseline_sha256`/`baseline_note` 同步；
  `provenance.json` 的 baseline 说明同步。**表 A 的六组比值与判定逐位未变**（ours 侧是合成信号、
  真实 dump 只当结构模板），表 B 仍 FAIL / `failed == 2`。
* 表 B 里**只有 τ 的斜率**随基线变：`+0.8918` → `+0.0917`（b ≥ 0 的**判定**不变）。
  `amplitude`（1.079124…）与 `dominant_frequency`（0.469 / 0.996 / 2.125）**逐位相同** ——
  因为振幅 = (首帧−末帧)/2、帧 0/60 是关键帧、主频落在同一个 FFT bin ⇒
  **`test_09_oracle.py` 的数值断言一个都不用改**，只改了被钉的 `BASELINE_SHA256` 与两处过期的说明文字。

**README 保留三代历史**（并写清每代对应哪次修正）：第 1 代 `54cf2608…`（票 10/11 之前）、
第 2 代 `285eed8b…`（票 10 布局 + 票 11 rest/pose，构建 `5c28264`）、第 3 代 `c927da2f…`（**票 18**）。
**两条结论语义未动**：表 A 只证明**比较器的机制**、表 B 才是**诚实读数**。

**独立交叉验证**：第 3 代 `c927da2f…` 与票 18 作者给的值**逐位相同**（不同 worktree、不同构建）。

**顺带修正 README 的「saba 的适用域」一节**：旧文"两者只在**线性/默认曲线**上读的是同一份数据"
**不成立**（默认块的 Z/旋转 x1 是填充字节；稀疏动作实测仍差 0.1139/0.0363），真正的条件是
「插值不被求值（稠密）」或「两种读法同解」；同时更正被转记的 `0/（样本数按政策移除） / （读数按政策移除）`（那是 **Blender** 对照）。
`tests/test_04_eval.py` 的 `SABA_INTERPOLATION_NOTE` 同步。

**实测**：`tests/run_all.py --pattern test_09_oracle.py` → `Ran 14 tests` / `OK`。
