# FK/IK 编辑闭环的样例脚本怎么跑

`tools/fk_ik_edit_pipeline.py`：把转换、给控制器写键、烘焙、导出四步串起来，只用 CLI + Python API。每步以 `[step N/4] front=<cli|python|local> <做什么>` 开头；任何一步失败都以那一步的编号为非零退出码，并往 stderr 写 `[FAIL] [step N/4] <原因>`。

## 一条命令（推荐）

    mise run fk_ik_edit_pipeline [--out-dir <目录>] [--model <pmx>] [--motion <vmd>] [...]

等价的长命令：

    <repo>\build\mmdm.exe -b --python <repo>\tools\fk_ik_edit_pipeline.py -- --out-dir <目录>

必须用 `mmdm -b --python`（Python 前端 = mmdm 自己嵌入解释器里的 `mmdm` 模块，仓库里没有同名 pip 包）。CLI 那几步由脚本自己 spawn 子进程，按 `--mmdm`、`$MMDM_EXE`、本进程自己的映像（ctypes 的 `GetModuleFileNameW`）、`<repo>/build/mmdm.exe` 的顺序找二进制。仓库根是向上找 `assets/fixtures/single-leg-ik.pmx` 找出来的。

## 参数（全部有默认值）

| 参数 | 默认 |
|---|---|
| `--model` | `assets/fixtures/single-leg-ik.pmx` |
| `--motion` | `assets/fixtures/single-leg-ik.vmd` |
| `--out-dir` | `build/fk-ik-edit-pipeline` |
| `--bindings` | `<out-dir>/edit.ikgraph` |
| `--reuse` | 关（开了就不跑第 1 步，直接拿 `--bindings` 做第 2 步） |
| `--chain` / `--end` | `hip,knee` / `ankle` |
| `--controller-key` / `--key-frame` | `0.3,-0.3,0` / `22` |
| `--mmdm` | 见上 |

`--controller-key` 是**控制器自己的键里那段平移**（相对它静止位置的动画位移），不是命令行上的一个目标点：样例模型的 `左足ＩＫ` 静止在 `(0.5, 0.75, 0)`，默认值于是把那一帧的目标放到 `(0.8, 0.45, 0)`。`--key-frame` 要在模型自带 IK 开着的那一段里（样例动作从第 15 帧起开），求值器才解得动那个目标。

## 四步各自产出什么

1. **convert**（CLI 前端 `fk_to_ik`）：只写约束图（参数表里根本没有 `--output`）。不给 `--goal_bone` 时，图里那条约束的目标 = **驱动这条链的那根模型自带 IK 骨**（模型在那儿没有 IK 时才退回末端骨）；这根骨就是这条链的控制器。
2. **retarget**（CLI 前端 `motion_set_key` + Python 前端 `ik_takeover`）：先 `motion_set_key --bone <控制器> --frame <--key-frame> --translation <--controller-key>` 写下那一帧的键，再 `ik_takeover --frames all --output <out-dir>/edit-keyed-all.vmd` 让整段动作的每一帧都由这个控制器驱动（已经有键的帧不动）。产物是 `<out-dir>/edit-keyed-all.vmd`，源 VMD 一个字节都不动。
3. **bake**（CLI 前端 `collapse`）：把第 2 步那份动作塌陷回纯 FK，落盘 `<out-dir>/<model 名>-baked.vmd`。
4. **export**（脚本自己）：把 `<model>.pmx` 的逐字节拷贝 + 上面那份 VMD 组装到 `--out-dir`，用 `hashlib` 核对 PMX 的 sha256 在整条流水线前后没变，最后打印产物的 sha256。

看到这三行的**形状**就算成功（具体的字节数与 sha256 以那一次运行的输出为准）：

    [INFO] export.pmx: source=... sha256_before=<H> sha256_after=<H> exported=... unchanged=true
    [INFO] export.vmd: path=... bytes=<N> sha256=<H2>
    [OK] export: PMX sha256 is unchanged before and after (<H>); the product VMD has sha256=<H2>

## 失败怎么读

- 退出码 `1..4` = 那一步失败了（脚本用步号当退出码），stderr 上有 `[FAIL] [step N/4] <原因>`，`<原因>` 是算子自己那行 `[FAIL]` 的正文。
- 退出码 `2` 也可能是 argparse 的用法错误。
- 退出码 `5` 来自入口任务：它找不到 `build/mmdm.exe`。

三条现成的拒绝路径（都不需要真资产）：

    mise run fk_ik_edit_pipeline --model assets/fixtures/no-such-model.pmx        # 停在第 1 步
    mise run fk_ik_edit_pipeline --chain hip,nosuchbone                          # 停在第 1 步
    mise run fk_ik_edit_pipeline --reuse --bindings <给别的模型建的图> --model assets/fixtures/single-leg-ik.pmx   # 停在第 2 步

最后一条判的是对账：图记着自己为哪一份模型建（名字 + 骨数），换一份模型来读就按名拒绝，不猜。

## 从模型自己派生约束图

    <repo>\build\mmdm.exe ik_graph_from_model --model <pmx> --bindings <file.ikgraph>

- 输入只有 `--model`（参数表里没有 `--motion`/`--output`，派生只看模型）。
- 逐字段对应（派生只有一份实现 `src/eval/ik_derive.{h,cpp}`）：`end` = PMX 的目标骨；`goal_bone` = IK 骨自己；`links` = PMX 的关节表反转（根在前）；`iterations` = `ik.iteration_count` 原样；`limit` = PMX 的逐节角度限制盒原样（弧度）。
- 每条约束都自报来源：`source=model`、`pole.controller=` 空（图文本是 `mmdm.ik.constraint-graph/2`，每条约束的每一格都必须写出来）。
- 一次带齐所有相交约束（miku 的 `左足ＩＫ` 与 `左つま先ＩＫ` 共用链节 `左足首`；图里缺一条会被 `collapse.fold_boundary` 点名拒绝）。
- 限位盒按 float32 度格式（`-180`、`-0.5`）；图的规模随模型走，以那一次运行的输出为准。
- 干解一次（静置姿态）：任何一条派生约束跑不起来（`kInvalid`）就 rc=1 且一条都不写；不可达 / 停滞只是日志。

## 交互入口（invoke）：抓控制器的 translate 手柄

    invoke（宿主 = GUI 会话）：--chain <控制器名|约束名|约束下标> --frame <N>

- 约束图不进编辑请求：它由**会话**持有，交互入口只拿一格借用视图（`InteractionContext::ik_graph`）；图进工程文件（作为不透明 blob）。
- 抓取写下来的是控制器自己的键：`motion_set_key --bone <控制器>` 那一格就是那个值（0029：值只有一个地方）。所以请求里没有"目标点"这一格，两个入口都按名拒绝 `--goal`（它只说了一句"去给控制器写键"）。
- 这一帧这条 IK 关着 ⇒ 点名拒绝；判定走 `motion_sampler.h` 的 `ik_switch_on`（唯一实现）。
- 键已经在 ⇒ 什么都不写；确实要补键时，execute 入口把补好的动作写进 `--output`，源动作从不就地改写。
- 两条入口（execute / invoke）走同一份核心（`eval/ik_takeover.h` 的 `ik_takeover_resolve_subject` 解析这条链的那条约束、`ik_takeover_ik_off_message` 出那句拒绝）。图在两条入口上都不写（前后逐字节相同）；`tests/test_40_ik_takeover_invoke.py` 再用 CLI 把同一件事做一遍，两份**动作**按字节 + sha256 对账。

## 自检算子 `ik_takeover_probe`

    <repo>\build\mmdm.exe ik_takeover_probe --model <pmx> --motion <vmd> \
        --chain <控制器名> --frame <这条 IK 开着的那一帧> --off_frame <这条 IK 关着的那一帧> \
        --pre_graph <派生图> --invoke_motion <invoke 写出来的动作> --execute_motion <execute 写出来的动作>

例（仓库内样机）：

    build\mmdm.exe ik_takeover_probe --model assets/fixtures/single-leg-ik.pmx \
        --motion assets/fixtures/single-leg-ik.vmd --chain 左足ＩＫ --frame 20 --off_frame 12 \
        --pre_graph build/pre.ikgraph --invoke_motion build/invoke.vmd --execute_motion build/execute.vmd

- 输出：每条检查一行 `[INFO] ik_takeover_probe.check: ok <判据>`（红的是 `[WARN] ... FAIL <判据>`），最后一行是 `[OK] ik_takeover_probe: N/N checks passed (the real interactive entry was driven)`。任何一条红则算子 `ok=false`，rc=1。
- 判什么：清单的唯一来源是代码（那个算子自己的检查表，每条都点名会失败的路）；本文件不再抄一份。
- 它落盘三份产物（判据的独立生产者）：`--pre_graph` 是派生图（探针自己写，随后当成 execute 入口的 `--bindings`），`--invoke_motion` 是窗口入口写出来的动作，`--execute_motion` 是无头入口写出来的动作。`tests/test_40_ik_takeover_invoke.py` 自己用 CLI（`ik_graph_from_model` + `ik_takeover`）把同一件事再做一遍：派生图（探针 vs CLI）、一次抓取写出来的动作（invoke vs CLI）、两条入口写出来的动作（invoke vs execute），两两按字节 + sha256 比（fixture 与 miku 各一遍）。

## 判据：用派生约束折叠出来的产物 == 用模型自带 IK 求值出来的姿势

配方与判据在 `tests/test_40_ik_derive_fold.py`（`single-leg-ik`：一条链、能出产物的链）：

1. 编辑写进控制器自己的键（`motion_set_key --bone 左足ＩＫ --frame 20`）；
2. `ik_takeover --frame 20` 确保那一帧有键（键已经在，于是什么都不写，也就不需要 `--output`）；
3. `collapse` 交产物（rc=0）；
4. 两个独立生产者 `dump_bones`：在会话动作上（求值器 + 模型自带 IK 开）与在产物上（纯 FK）；
5. 地板按链现场量：地板 = 该链自己的模型 IK 在这份动作里（IK 开着的那几帧）能达到的最差残差 `max |末端 − IK 骨|`，「哪几帧开着」由独立解析 VMD 的 IK 段定出。

限位盒：派生的图原样带上 PMX 的盒子（结构断言在 `tests/test_40_ik_graph_from_model.py`）；把盒子关掉再折一遍，姿势逐值相同，只有 `左ひざ` 旋转里少数矩阵元素有 1e-8 量级的差（位置逐位相同）。

## 登记（不做、不掩盖）

miku 上的既有缺陷（miku + 真实动作 + 只带链节的图；完整派生图 + 帧 20 接管；尾链）都是「折叠的链节解算与求值器不同答」，由一处统一修（求值器的模型自带 IK 为准）。这里的判据只跑在能出产物的链（`single-leg-ik`）上，不用常数掩盖。
