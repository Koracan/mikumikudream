# FK/IK 编辑闭环的样例脚本怎么跑

`tools/fk_ik_edit_pipeline.py`：把「转换 → 改一帧的目标 → 烘焙 → 导出」四步串起来，只用 CLI + Python API。每步以 `[step N/4] front=<cli|python|local> <做什么>` 开头；任何一步失败都以那一步的编号为非零退出码，并往 stderr 写 `[FAIL] [step N/4] <原因>`。

## 一条命令（推荐）

    cmd //c "tools\fk_ik_edit_pipeline.bat" [--out-dir <目录>] [--model <pmx>] [--motion <vmd>] [...]

等价的长命令：

    <repo>\build\mmdm.exe -b --python <repo>\tools\fk_ik_edit_pipeline.py -- --out-dir <目录>

必须用 `mmdm -b --python`（Python 前端 = mmdm 自己嵌入解释器里的 `mmdm` 模块，仓库里没有同名 pip 包）。CLI 那几步由脚本自己 spawn 子进程，按 `--mmdm` → `$MMDM_EXE` → 本进程自己的映像（ctypes 的 `GetModuleFileNameW`）→ `<repo>/build/mmdm.exe` 找二进制。仓库根是向上找 `assets/fixtures/single-leg-ik.pmx` 找出来的。

## 参数（全部有默认值）

| 参数 | 默认 |
|---|---|
| `--model` | `assets/fixtures/single-leg-ik.pmx` |
| `--motion` | `assets/fixtures/single-leg-ik.vmd` |
| `--out-dir` | `build/fk-ik-edit-pipeline` |
| `--bindings` | `<out-dir>/edit.ikgraph` |
| `--reuse` | 关（开了就不跑第 1 步，直接拿 `--bindings` 做第 2 步） |
| `--chain` / `--end` | `hip,knee` / `ankle` |
| `--goal` / `--goal-frame` | `0.8,0.45,0` / `12` |
| `--mmdm` | 见上 |

## 四步各自产出什么

1. **convert**（CLI 前端 `fk_to_ik`）：只写约束图（参数表里根本没有 `--output`）。
2. **retarget**（Python 前端 `ik_takeover`）：先 `--frames all` 把整段动作标成约束驱动，再 `--frame 12 --goal ...` 真的动一帧的目标；只改约束图，源 VMD 一个字节都不动。
3. **bake**（CLI 前端 `collapse`）：塌陷回纯 FK，落盘一份烘焙 VMD。
4. **export**（脚本自己）：把 `<model>.pmx` 的逐字节拷贝 + 上面那份 VMD 组装到 `--out-dir`，用 `hashlib` 核对 PMX 的 sha256 在整条流水线前后没变，最后打印产物的 sha256。

看到这三行就算成功（`<H>` = `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d`）：

    [INFO] export.pmx: source=... sha256_before=<H> sha256_after=<H> exported=... unchanged=true
    [INFO] export.vmd: path=... bytes=7451 sha256=3ac492bd...
    [OK] export: PMX sha256 前后不变（<H>）；产物 VMD sha256=3ac492bd...

## 失败怎么读

- 退出码 `1..4` = 那一步失败了（脚本用步号当退出码），stderr 上有 `[FAIL] [step N/4] <原因>`，`<原因>` 是算子自己那行 `[FAIL]` 的正文。
- 退出码 `2` 也可能是 argparse 的用法错误。
- 退出码 `5` 来自 `.bat`：它找不到 `build/mmdm.exe`。

三条现成的失败路径（`tests/test_11_cli_closure.py` 各有一条用例钉着；前两条停在第 1 步，第三条停在第 2 步）：

    cmd //c "tools\fk_ik_edit_pipeline.bat" --model assets/fixtures/no-such-model.pmx
    cmd //c "tools\fk_ik_edit_pipeline.bat" --chain hip,nosuchbone
    cmd //c "tools\fk_ik_edit_pipeline.bat" --reuse --bindings <别的模型建出来的图> --model assets/fixtures/append-chain.pmx

反证：`tests/test_11_cli_closure.py` 的 `ScriptUsesBothFrontsTest` 把脚本复制一份、把调用点上的 `front=API` 全部换成 `front=CLI`（只调 CLI），断言「两个前端都走过」的守卫必须红（副本照样 rc=0 跑完、产物逐字节相同，所以红的原因只可能是 Python 前端没被用过）。

## 从模型自己派生约束图

    <repo>\build\mmdm.exe ik_graph_from_model --model <pmx> --bindings <file.ikgraph>

- 输入只有 `--model`（参数表里没有 `--motion`/`--output`，派生只看模型）。
- 逐字段对应（派生只有一份实现 `src/eval/ik_derive.{h,cpp}`）：`end` = PMX 的目标骨；`goal_bone` = IK 骨自己；`links` = PMX 的关节表反转（根在前）；`iterations` = `ik.iteration_count` 原样；`limit` = PMX 的逐节角度限制盒原样（弧度）。
- 一次带齐所有相交约束（miku 的 `左足ＩＫ` 与 `左つま先ＩＫ` 共用链节 `左足首`；图里缺一条会被 `collapse.fold_boundary` 点名拒绝）。
- 实测规模（miku，206 骨）：10 条链 / 47 个链节 / 10668 字节，`sha256=f22dabeae5500b28c0f9af1ac113a5e6a2d70e110a1159963ad4f0c73f577159`；限位盒按 float32 度格式（`-180`、`-0.5`）。
- 干解一次（静置姿态）：任何一条派生约束跑不起来（`kInvalid`）⇒ rc=1 且一条都不写；不可达 / 停滞只是日志。

## 交互入口（invoke）：抓 IK 骨的 translate 手柄

    invoke（宿主 = GUI 会话）：--chain <IK 骨名|约束名|约束下标> --frame <N>

- 约束图不进编辑请求：它由**会话**持有，交互入口只拿一格借用视图（`InteractionContext::ik_graph`）；图进工程文件（作为不透明 blob）。谁持有 / 存哪 / 撤销一个事务见 ADR-0011 的补记。
- 编辑请求加的那一格是「接管哪条链的哪一帧」；目标点不进这一格：它已经在 IK 骨自己的键里（`motion_set_key --bone <IK 骨>`），所以交互入口点名拒绝 `--goal`，标记一律是快照语义（塌陷时目标点从该帧源姿态里那根 goal 骨取）。
- 这一帧这条 IK 关着 ⇒ 点名拒绝；判定走 `motion_sampler.h` 的 `ik_switch_on`（唯一实现）。
- 两条入口（execute / invoke）走同一份核心（`eval/ik_takeover.h` 的 `ik_takeover_mark_frames`）；`tests/test_40_ik_takeover_invoke.py` 再用 CLI 把同一件事做一遍，两组图按字节 + sha256 对账。

## 自检算子 `ik_takeover_probe`

    <repo>\build\mmdm.exe ik_takeover_probe --model <pmx> --motion <vmd> \
        --chain <IK 骨名> --frame <这条 IK 开着的那一帧> --off_frame <这条 IK 关着的那一帧> \
        --pre_graph <派生图> --invoke_graph <invoke 写的图> --execute_graph <execute 写的图>

例（仓库内样机，实测 45/45）：

    build\mmdm.exe ik_takeover_probe --model assets/fixtures/single-leg-ik.pmx \
        --motion assets/fixtures/single-leg-ik.vmd --chain 左足ＩＫ --frame 20 --off_frame 12 \
        --pre_graph build/pre.ikgraph --invoke_graph build/invoke.ikgraph --execute_graph build/execute.ikgraph

- 输出：每条检查一行 `[INFO] ik_takeover_probe.check: ok <判据>`（红的是 `[WARN] ... FAIL <判据>`），最后一行 `[OK] ik_takeover_probe: 45/45 checks passed (the real interactive entry was driven)`。任何一条红 ⇒ 算子 `ok=false` ⇒ rc=1。
- 判什么（45 条）：① 派生给出的约束数 == 模型 enabled 的自带 IK 数；② invoke 跑过且判定 ok、末尾一行是 `[OK]`；③ 图真的变了（接管前后文本字节 + `takeover.count=1` / `takeover.0.frame=<N>`，改动前 `takeover.count=0`）；④ 会话的动作一个字节都没动（`draft_from_motion` + `write_vmd_bytes` 重编码 == 源文件字节）；⑤ 幂等（再抓同一帧 `already_taken_over=true`、图一个字节不变）；⑥ invoke 写下的图 == execute 写下的图（逐字节）；⑦ 这一帧这条 IK 关着 ⇒ 点名拒绝（文本里要有骨名、帧号、`SWITCHED OFF`、`NOTHING was written`）；⑧ `--goal` 被拒；⑨ 文件类 flag（`--model/--motion/--bindings`）与 `--frames` 被拒（不许静默忽略）、未声明的 flag 由参数表拒；⑩ 未知链 / 没有图 / 没有会话 ⇒ 点名拒绝；⑪ `--chain` 的三种写法（IK 骨名 / 约束名 / 约束下标）都指到同一条约束；⑫ `execute` 拒绝 `--chain`。
- 它落盘三份图（判据的独立生产者）：`--pre_graph`（派生）、`--invoke_graph`（交互入口）、`--execute_graph`（无头入口）。驱动 `tests/test_40_ik_takeover_invoke.py` 自己用 CLI（`ik_graph_from_model` + `ik_takeover`）把同一件事再做一遍，三份图两两按字节 + sha256 比（fixture 与 miku 各一遍）。

## 判据：用派生约束折叠出来的产物 == 用模型自带 IK 求值出来的姿势

配方与判据在 `tests/test_40_ik_derive_fold.py`（`single-leg-ik`：一条链、能出产物的链）：

1. 编辑写进 IK 骨自己的键（`左足ＩＫ` @f20）；
2. `ik_takeover --frame 20`（快照语义）；
3. `collapse` 交产物（rc=0）；
4. 两个独立生产者 `dump_bones`：在会话动作上（求值器 + 模型自带 IK 开）与在产物上（纯 FK）；
5. 地板按链现场量：地板 = 该链自己的模型 IK 在这份动作里（IK 开着的那几帧）能达到的最差残差 `max |末端 − IK 骨|`，「哪几帧开着」由独立解析 VMD 的 IK 段定出。

限位盒：派生的图原样带上 PMX 的盒子（结构断言在 `tests/test_40_ik_graph_from_model.py`）；把盒子关掉再折一遍，姿势逐值相同，只有 `左ひざ` 旋转里 15 个矩阵元素差到 6e-08（位置逐位相同）。

## 登记（不做、不掩盖）

miku 上的既有缺陷（miku + 真实动作 + 只带链节的图；完整派生图 + 帧 20 接管；尾链）都是「折叠的链节解算与求值器不同答」，由一处统一修（求值器的模型自带 IK 为准）。本票的判据只跑在能出产物的链（`single-leg-ik`）上，不用常数掩盖。
