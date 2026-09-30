# FK/IK 编辑闭环的样例脚本怎么跑

`tools/fk_ik_edit_pipeline.py`（票 11）是仓库里**可运行的**样例：把「转换 -> 改一帧的目标 -> 烘焙 -> 导出」
四步串起来，只用 CLI + Python API（ADR-0007 的两条前端）。每一步都以
`[step N/4] front=<cli|python|local> <做什么>` 开头；任何一步失败都以**那一步的编号**为非零退出码，
并往 stderr 写一行 `[FAIL] [step N/4] <原因>`。

## 一条命令（推荐）

    cmd //c "tools\fk_ik_edit_pipeline.bat" [--out-dir <目录>] [--model <pmx>] [--motion <vmd>] [...]

这只 .bat 只做一件事：把下面那条长命令拼出来（ASCII + CRLF，且里面**不写** cmd 的重定向符 —— 连
rem 行里的箭头都会被 cmd.exe 当成重定向执行，票 10 在 `tools/blender_motion_check.bat` 上量到过这个坑）。

## 等价的长命令

    <repo>\build\mmdm.exe -b --python <repo>\tools\fk_ik_edit_pipeline.py -- --out-dir <目录>

**必须**用 `mmdm -b --python` 跑，而不是随便一个 python.exe：ADR-0007 的 Python 前端就是 mmdm 自己的
嵌入解释器里的 `mmdm` 模块（`mmdm.execute_operator`），仓库里没有同名的 pip 包。CLI 那几步由脚本
自己 spawn 子进程；它按 `--mmdm` -> `$MMDM_EXE` -> **本进程自己的映像**（ctypes 的
`GetModuleFileNameW`）-> `<repo>/build/mmdm.exe` 的顺序找二进制，所以不需要任何写死的绝对路径。

## 参数（全部有默认值，默认值指向仓库内的样机）

| 参数 | 默认 | 说明 |
|---|---|---|
| `--model` | `assets/fixtures/single-leg-ik.pmx` | 要编辑的 PMX |
| `--motion` | `assets/fixtures/single-leg-ik.vmd` | 源动作 VMD |
| `--out-dir` | `build/fk-ik-edit-pipeline` | 产物目录（约束图 / 烘焙 VMD / 导出的 PMX 拷贝都落这里） |
| `--bindings` | `<out-dir>/edit.ikgraph` | 约束图（工程内文件）的路径 |
| `--reuse` | 关 | 不跑第 1 步：`--bindings` 指的那份约束图已经存在，直接拿它做第 2 步 |
| `--chain` / `--end` | `hip,knee` / `ankle` | 链（根在前，逗号分隔）与末端骨 |
| `--goal` / `--goal-frame` | `0.8,0.45,0` / `12` | 要改的那一帧与它的新目标点 |
| `--mmdm` | 见上 | CLI 那几步 spawn 的 mmdm 可执行文件 |

仓库根是**向上找** `assets/fixtures/single-leg-ik.pmx` 找出来的（与 `tests/ground_truth.py` 同一个口径），
所以脚本放在工作树里的任何一层都能跑，也不依赖 git 的目录深度。

## 四步各自产出什么

1. **convert**（CLI 前端，`fk_to_ik`）：只写约束图。参数表里根本没有 `--output`，所以「转换不动用户的
   FK 值」不是一句承诺，而是这条路不存在（ADR-0011）。
2. **retarget**（Python 前端，`ik_takeover`）：先 `--frames all` 把**整段**动作标成约束驱动（票 10），
   再 `--frame 12 --goal ...` 真的动一帧的目标。它只改约束图，源 VMD 一个字节都不动。
3. **bake**（CLI 前端，`collapse`）：塌陷回**纯 FK** 并落盘一份烘焙 VMD（ADR-0010 的交付面）。
4. **export**（脚本自己）：把导出面组装到 `--out-dir` —— `<model>.pmx` 的**逐字节拷贝** + 上面那份 VMD
   —— 并用 `hashlib` 核对 PMX 的 sha256 在整条流水线前后**没变**，最后打印产物的 sha256。

看到这三行就算成功：

    [INFO] export.pmx: source=... sha256_before=<H> sha256_after=<H> exported=... unchanged=true
    [INFO] export.vmd: path=... bytes=7451 sha256=3ac492bd...
    [OK] export: PMX sha256 前后不变（<H>）；产物 VMD sha256=3ac492bd...

（`<H>` = `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d`；第二个常量与票 10
验收 3 的整段闭环是同一份产物 —— 两票对同一件事给出同一个数。）

## 失败怎么读

* 退出码 `1..4` = **那一步失败了**（脚本用步号当退出码），stderr 上有 `[FAIL] [step N/4] <原因>`，
  其中 `<原因>` 是算子自己那行 `[FAIL]` 的正文（不是脚本编出来的）；
* 退出码 `2` 也可能是 argparse 的用法错误；
* 退出码 `5` 来自 .bat：它找不到 `build/mmdm.exe`。

三条现成的失败路径（`tests/test_11_cli_closure.py` 各有一条用例钉着）：

    cmd //c "tools\fk_ik_edit_pipeline.bat" --model assets/fixtures/no-such-model.pmx
    cmd //c "tools\fk_ik_edit_pipeline.bat" --chain hip,nosuchbone
    cmd //c "tools\fk_ik_edit_pipeline.bat" --reuse --bindings <别的模型建出来的图> --model assets/fixtures/append-chain.pmx

前两条停在第 1 步，第三条停在第 2 步。

（「这份配方文档有没有写清怎么跑」那一半判在 `docs/verify/test_doc_fk_ik_edit_pipeline.py` —— 判**文档**说法的判据
默认不进全量套件；脚本与 `.bat` 在不在 `tools/` 下那一半仍留在 `tests/test_11_cli_closure.py`。）

## 反证：把一条前端打断

`tests/test_11_cli_closure.py` 的 `ScriptUsesBothFrontsTest` 会把这份脚本复制一份、把调用点上的
`front=API` 全部换成 `front=CLI`（于是它只调 CLI），然后断言**同一条「两个前端都走过」的守卫必须红**
—— 被改过的副本照样 rc=0 跑完、产物逐字节相同，所以红的原因只可能是「Python 前端没被用过」。
## 追加（票 40，实现轮）：从**模型自己**派生约束图 + 抓 IK 骨的**交互入口**

上面那四步里的第 1 步（convert）是「人挑**一条**链」（`fk_to_ik --chain ...`）。票 40 补的是另外两件事，
它们是「在 GUI 里抓 IK 骨的 translate 手柄 = 一次 IK 目标编辑」这条通道的两端。

### 1. `ik_graph_from_model`：把模型自带的**每一条** IK 派生成约束

    <repo>\build\mmdm.exe ik_graph_from_model --model <pmx> --bindings <file.ikgraph>

* 输入只有 `--model`（参数表里**没有** `--motion`/`--output`：派生只看模型，这句话是结构而不是承诺）；
* 逐字段的对应（派生只有一份实现，`src/eval/ik_derive.{h,cpp}`）：
  `end` = PMX 的目标骨、`goal_bone` = **IK 骨自己**（MMD 语义：目标点就是那根骨的世界位置）、
  `links` = PMX 的关节表**反转**（PMX 是末端在前，内部约束要求根在前）、
  `iterations` = `ik.iteration_count` 原样、`limit` = PMX 的逐节角度限制盒原样（弧度）；
* **为什么必须一次带齐所有相交约束**：miku 的 `左足ＩＫ` 与 `左つま先ＩＫ` 共用链节 `左足首`；
  图里只有 `左足ＩＫ` 时 `collapse` 会被票 31 的边界守卫**点名拒绝**（`collapse.fold_boundary` 里
  点出 `左つま先ＩＫ` 与它转到的 `左足首`）。一次派生把 enabled 的 IK 全变成约束 ⇒ 这条前提是
  **构造上成立**的，不必再写第二份「谁和谁相交」的判定；
* ★ 实测规模（不是外推）★ miku（`Tda式ミク・アペンド`，206 骨）：**10 条链 / 47 个链节 /
  **10668** 字节**（`sha256=f22dabeae5500b28c0f9af1ac113a5e6a2d70e110a1159963ad4f0c73f577159`）。
  上一轮设计轮的**原型**（Python，把 PMX 的弧度用 double 换成度）量到的是 10698 字节；差的 30 字节
  = 每一条启用限位盒那两行的**格式精度**：真正的写侧（`ik_constraint_graph.cpp` 的
  `format_limit_degrees`）格式的是 **float32 度**（`-180`、`-0.5`，不是 `-180.000005`、
  `-0.499999996`），10 条里 2 条有盒子 ⇒ 30 字节。判据钉的是**实现写出来的那份字节**；
* 干解一次（静置姿态）：任何一条派生约束**跑不起来**（`kInvalid`）⇒ rc=1 且一条都不写；
  不可达 / 停滞只是日志（票 07 的裁决 2）。

### 2. `ik_takeover` 的**交互入口**（invoke）：抓 IK 骨的 translate 手柄

    invoke（宿主 = GUI 会话）：--chain <IK 骨名|约束名|约束下标> --frame <N>

* ★ 通道的形状（tech lead 的裁决 A，逐条写在 ADR-0011 的补记里）★
  * **约束图不进**编辑请求：它由**会话**持有，交互入口只拿一格**借用视图**
    （`InteractionContext::ik_graph`）。谁持有 / 存哪 / 进不进工程文件（进，作为不透明 blob）/ 撤销
    要一个事务 —— 见那份补记；
  * 编辑请求加的那一格是「**接管哪条链的哪一帧**」；
  * ★ **目标点不进这一格** ★：它已经在 **IK 骨自己的键**里（`motion_set_key --bone <IK 骨>`），
    所以交互入口**点名拒绝 `--goal`**，标记一律是**快照语义**（塌陷时目标点从该帧源姿态里那根
    goal 骨取）；
  * 这一帧这条 IK **关着** ⇒ **点名拒绝**（票 19 的实测：骨会动、画面一个像素都不变的那种静默
    no-op）。判定走 `motion_sampler.h` 的 `ik_switch_on` —— 票 37 的「该帧 IK 是否使能」判据的
    **唯一**实现（票 40 把它从 `motion_edit.cpp` 的匿名 namespace 里导出）；
  * 两条入口（execute / invoke）走**同一份核心**（`eval/ik_takeover.h` 的
    `ik_takeover_mark_frames`）：判据是自检算子 `ik_takeover_probe`（见下），
    `tests/test_40_ik_takeover_invoke.py` 再用 **CLI** 把同一件事做一遍，两组图按**字节 + sha256** 对账。

#### 2.1 自检算子 `ik_takeover_probe`：**怎么跑 / 判什么 / 红了怎么办**

    <repo>\build\mmdm.exe ik_takeover_probe --model <pmx> --motion <vmd> \
        --chain <IK 骨名> --frame <这条 IK 开着的那一帧> --off_frame <这条 IK 关着的那一帧> \
        --pre_graph <派生图> --invoke_graph <invoke 写的图> --execute_graph <execute 写的图>

  例（仓库内样机，实测 45/45）：

    build\mmdm.exe ik_takeover_probe --model assets/fixtures/single-leg-ik.pmx \
        --motion assets/fixtures/single-leg-ik.vmd --chain 左足ＩＫ --frame 20 --off_frame 12 \
        --pre_graph build/pre.ikgraph --invoke_graph build/invoke.ikgraph --execute_graph build/execute.ikgraph

* **它为什么存在**：CLI 只走 `execute`，Python 的 `invoke_operator` 是 `NotImplementedError`，
  GUI 的会话是票 17 的地盘 —— 而这条判据必须打在**真的** `run_operator_invoke("ik_takeover", ...)` 上。
  本算子自己搭起会话（**栈上的 Scene** + 一份由 `ik_derive` 派生出来的图，先例：
  `dump_bones_operator.cpp:174-190` 的栈上 Scene）再走那个入口。形状与 `eval_probe` /
  `physics_selftest` 相同：**自检算子**，不新增二进制（`tests/run_all.py` 的
  `SOURCE_DIR_OWNERS` 目录 census 因此由构造满足）。
* **输出**：每条检查一行 `[INFO] ik_takeover_probe.check: ok <判据>`（红的是
  `[WARN] ... FAIL <判据>`），最后一行
  `[OK] ik_takeover_probe: 45/45 checks passed (the real interactive entry was driven)`。
  ★ **任何一条红 ⇒ 算子 ok=false ⇒ rc=1**（不是 warning、不是 skip）。
* **判什么**（45 条）：① 派生给出的约束数 == 模型 enabled 的自带 IK 数；② invoke 跑过且判定 ok、
  末尾一行是 `[OK]`；③ ★ 图真的变了 ★（接管前后**文本字节** + `takeover.count=1` /
  `takeover.0.frame=<N>`，且改动前是 `takeover.count=0`）；④ 会话的**动作一个字节都没动**
  （`draft_from_motion` + `write_vmd_bytes` 重编码 == 源文件字节）；⑤ 幂等（再抓同一帧
  `already_taken_over=true`、图一个字节不变）；⑥ ★ invoke 写下的图 == execute 写下的图（逐字节）★；
  ⑦ 这一帧这条 IK **关着** ⇒ 点名拒绝（文本里要有骨名、帧号、`SWITCHED OFF`、
  `NOTHING was written`）；⑧ `--goal` 被拒（文本要点出目标点在 **IK 骨自己的键**里）；
  ⑨ 文件类 flag（`--model/--motion/--bindings`）与 `--frames` 被拒（**不许静默忽略**）、
  未声明的 flag 由参数表拒；⑩ 未知链 / 没有图（`ik_graph == nullptr`）/ 没有会话 ⇒ 点名拒绝；
  ⑪ `--chain` 的三种写法（IK 骨名 / 约束名 / 约束下标）都指到同一条约束；⑫ `execute` 拒绝
  `--chain`（那一格只属于交互入口）。
* **它落盘的三份图**（判据的**独立生产者**）：`--pre_graph`（派生）、`--invoke_graph`（交互入口）、
  `--execute_graph`（无头入口）。驱动 `tests/test_40_ik_takeover_invoke.py` 自己用 CLI
  （`ik_graph_from_model` + `ik_takeover`）把同一件事再做一遍，三份图两两按**字节 + sha256** 比
  （fixture 与 miku 各一遍）。

### 3. 判据：「用派生约束折叠出来的产物 == 用模型自带 IK 求值出来的姿势」

配方与判据跑在 `tests/test_40_ik_derive_fold.py`（`single-leg-ik`：一条链、**能出产物**的链）：

1. 编辑写进 **IK 骨自己的键**（`左足ＩＫ` @f20）；
2. `ik_takeover --frame 20`（快照语义）；
3. `collapse` 交产物（rc=0）；
4. 两个**独立生产者**：`dump_bones` 在会话动作上（求值器 + 模型自带 IK 开）与在产物上（纯 FK）；
5. **地板按链现场量**：地板 = 该链**自己的模型 IK** 在**这份动作**里（IK 开着的那几帧）能达到的
   最差残差 `max |末端 − IK 骨|` —— 「哪几帧开着」由**独立解析 VMD 的 IK 段**定出。

实测（本机，`single-leg-ik.pmx` + `single-leg-ik.vmd`）：

| 量 | 值 |
|---|---|
| 地板（会话 `|左足首 − 左足ＩＫ|` 在 IK 开着的 f15..f29 上的最差） | **1.360255668e-04**（f25） |
| 产物的目标到达 @f20 | **7.601680012e-06** |
| 会话的目标到达 @f20 | **7.103517132e-05** |
| 产物 vs 会话（全骨架、全帧最差） | **7.652771463e-05** @f20 `左つま先` |
| 会话 vs 源（这条编辑真的改了姿势） | **4.118509532e-02** @f20 `左つま先` |

两个数逐位复现了设计轮的 `cmp_pose.py`（7.652771e-05 / 7.601680e-06 / 7.103517e-05）。

**限位盒**（票面要求「要么补测、要么点名登记」）——补测了：派生的图**原样带上** PMX 的盒子
（结构断言在 `tests/test_40_ik_graph_from_model.py`）；把盒子关掉再折一遍，**姿势逐值相同**，
只有 `左ひざ` 的旋转里 **15 个矩阵元素**差到 **6e-08**（位置逐位相同；字节不同，因为差的是
`-0.0` 与 `+0.0` 的符号位 —— 同一个姿势、同一个数值）。⇒ 盒子在这条链/这一帧上**不改姿势**，
但它**必须**派生进去（它是 PMX 的语义；没有它同一条链上的其他帧/其他动作就会漂）。

### 4. 登记（**不做**、不掩盖）：miku 上的既有缺陷是**票 41** 的领地

* miku + 一份真实动作 + 只带链节的图：`collapse` rc=1（自检 `max_position_error=（数字按政策移除）` @f100，
  **控制组未编辑也一样红**）—— 设计轮的实测；
* miku + 本仓库动作 + **完整派生图**（10 条）+ **帧 20** 被接管：rc=1，自检红在
  `左足D`/`左ひざD`（**1.17e-04**，刚好越过 1e-4）—— 本轮实测，且**同一条链在帧 0 上是绿的**
  （3.57627869e-06）；
* miku 尾链（12 链节，一份真实动作 + 目标 +0.4）：产物体量与自检读数按政策移除（历史触发点；见证已按政策移除，数字不可再生、不再作为判据），当时是「自检绿」，
  但**产物 vs 会话不同答**（两套解算器不同答）—— 设计轮的实测。

⇒ 本票的判据跑在**能出产物**的链上（`single-leg-ik`）；上面这三条**登记点名**、不用常数掩盖：
它们是「折叠的链节解算与求值器不同答」，由票 41 一处修（**求值器的模型自带 IK 为准**）。

