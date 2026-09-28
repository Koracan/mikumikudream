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

## 反证：把一条前端打断

`tests/test_11_cli_closure.py` 的 `ScriptUsesBothFrontsTest` 会把这份脚本复制一份、把调用点上的
`front=API` 全部换成 `front=CLI`（于是它只调 CLI），然后断言**同一条「两个前端都走过」的守卫必须红**
—— 被改过的副本照样 rc=0 跑完、产物逐字节相同，所以红的原因只可能是「Python 前端没被用过」。
