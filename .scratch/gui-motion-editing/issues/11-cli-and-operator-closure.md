# 11: CLI 与算子闭环

**What to build:** 不用 GUI 就能完成一次完整的 FK→IK→编辑→烘焙→导出。

**Blocked by:** 10

**Status:** resolved

- [x] 全部 FK↔IK 操作可从 Python API 与 CLI 调用；GUI 不存在也能跑完一次完整编辑
- [x] 仓库里有一个可运行的脚本示例，把「转换 → 改一帧的目标 → 烘焙 → 导出」串起来
- [x] 每一步的失败都用非零退出码表达，并点名是哪一步

## Answer

**分支 `impl/t11-cli-closure`（基线 master @ 76f5bbd；实现 sha 见本期提交）。**

### 一句话交付

`tools/fk_ik_edit_pipeline.py`（+ 同名 `.bat` + `docs/build/fk-ik-edit-pipeline.md`）是一只**能真的跑**的
样例：它跑在 mmdm 自己的嵌入解释器里（\`mmdm -b --python\`），四步分别是
**转换（CLI 前端）→ 整段接管 + 改一帧目标（Python 前端）→ 烘焙（CLI 前端）→ 导出并自证 sha256（脚本自己）**；
每一步打印 `[step N/4] front=<cli|python|local> <做什么>`，失败以**步号**为非零退出码并往 stderr 写
`[FAIL] [step N/4] <原因>`（原因取自算子自己那行 `[FAIL]`）。

`tests/test_11_cli_closure.py`（新模块，17 条用例）把三个算子**两条前端**钉在一起：同一份参数下产物**逐字节相同**；
同一个坏输入两条路的失败码与文本可比；三条失败路径各自点名步号；外加一条**永久反证** —— 把示例脚本改成
只调 CLI（机械替换调用点上的 `front=API` -> `front=CLI`），**同一条守卫必须红**。

### 边界与纪律（先说清）

* `src/**` **一个字节没改**（本票是"证明已有算子在两条路上都能用"，不是加功能）。唯一例外是**反证实验**：
  为证明"把某个算子做成 CLI-only ⇒ 用例必须红"，临时在 `src/cli/embedded_python.cpp` 里插了 7 行让
  `collapse` 从 Python 前端不可见；跑完把文件**逐字节还原**（sha256 前后都是
  `8585777774f94c2496dc50d3cc07b974d65ba7eaa337811f6dabaddd12e3a158`，`git status -- src` 为空），
  重建后转绿。见下面验收 4 的原始输出。
* **没有新增任何 skip**（本机 `[SKIP-CENSUS] 0 条`）。反证副本、驱动脚本、产物全在 `build/` 下（已 gitignore）。
* 用例数 **729 -> 746**。

### 逐条验收（原始输出）

#### 1. 全量 `cmd //c "tools\test.bat"`

    Ran 746 tests in 214.830s

    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 746 个用例全部通过
    [OK] tests

#### 2. 示例脚本端到端真跑（`tools/fk_ik_edit_pipeline.bat`，默认样机）

    [INFO] fk_ik_edit_pipeline: model=...\assets\fixtures\single-leg-ik.pmx
    [INFO] fk_ik_edit_pipeline: cli=...\build\mmdm.exe (this process's own image (GetModuleFileNameW))
    [INFO] fk_ik_edit_pipeline: source pmx sha256=8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d
    [step 1/4] front=cli    convert: fk_to_ik 建约束图（工程内文件；一个 VMD 字节都不写）
    [INFO] [step 1/4] graph=... bytes=636 sha256=4e17998f3e4c804d553a30aad2a12f961298a99e5ad92693f00e7856214315d1
    [step 2/4] front=python retarget: 整段标成约束驱动（ik_takeover --frames all）
    [step 2/4] front=python retarget: 把第 12 帧的目标移到 0.8,0.45,0（ik_takeover --frame 12 --goal 0.8,0.45,0）
    [INFO] [step 2/4] graph=... bytes=1311 sha256=5f42a08fa4878e5b88ba4e85bf643f7a7e40d9fdbcaa1d15ad7cc0ff6517577b
    [step 3/4] front=cli    bake: collapse 塌陷成纯 FK 并落盘（ADR-0010：消费者只需要未修改的 PMX + 这份 VMD）
    [INFO] collapse.selfcheck: frames=31 samples=186 max_position_error=3.78149082e-07 max_rotation_error=6.01654563e-07 ...
    [INFO] collapse.output: path=... bytes=7451 (source=569 bytes, difference=+6882) bone_keys=64 morph_keys=0 camera_keys=3 ik_frames=3 pmx_ik_fold=on
    [INFO] [step 3/4] baked=... bytes=7451 sha256=3ac492bde5be8b04af6c845d1b9dd4c3816a02d1f977b6e24128914cc8c206b7
    [step 4/4] front=local  export: 组装交付面（未修改的 PMX + 烘焙 VMD）并逐字节核对 PMX
    [INFO] export.pmx: source=... sha256_before=8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d sha256_after=8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d exported=... exported_sha256=8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d unchanged=true
    [INFO] export.vmd: path=... bytes=7451 sha256=3ac492bde5be8b04af6c845d1b9dd4c3816a02d1f977b6e24128914cc8c206b7
    [OK] export: PMX sha256 前后不变（8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d）；产物 VMD sha256=3ac492bd...
    [OK] fk_ik_edit_pipeline: 4/4 步跑完 ...
    [OK] fk_ik_edit_pipeline.bat

产物 sha256 `3ac492bde5be8b04af6c845d1b9dd4c3816a02d1f977b6e24128914cc8c206b7`（7451 字节）**与票 10 验收 3
的整段闭环逐字节相同** —— 两票对同一件事独立给出同一个数；PMX sha256 前后与导出的拷贝三者相同。

#### 3. 三条失败路径（各带非零 rc + 点名第几步）

    $ mmdm -b --python tools\fk_ik_edit_pipeline.py -- --model assets/fixtures/no-such-model.pmx --out-dir ...
    rc=1
    [step 1/4] front=cli    convert: fk_to_ik 建约束图（...）
    [FAIL] [step 1/4] fk_to_ik 退出 1: cannot read model 'assets/fixtures/no-such-model.pmx': file not found: ...
    [FAIL] fk_ik_edit_pipeline: 停在第 1/4 步（退出码 = 1）；它之后的步骤一步都没跑

    $ ... -- --chain hip,nosuchbone --out-dir ...
    rc=1
    [FAIL] [step 1/4] fk_to_ik 退出 1: --chain: no bone named 'nosuchbone' in this model; bones are: 全ての親 (root), 左足 (hip), 左ひざ (knee), 左足首 (ankle), 左つま先 (toe), 左足ＩＫ (leg_ik)
    [FAIL] fk_ik_edit_pipeline: 停在第 1/4 步（退出码 = 1）；它之后的步骤一步都没跑

    $ ... -- --reuse --bindings <单腿样机的图> --model assets/fixtures/append-chain.pmx --out-dir ...
    rc=2
    [step 1/4] front=local  convert: --reuse，沿用现成的约束图 ...
    [step 2/4] front=python retarget: 整段标成约束驱动（ik_takeover --frames all）
    [FAIL] the constraint graph '...' does not match 'assets/fixtures/append-chain.pmx': ... bone indices would point at different bones
    [FAIL] [step 2/4] ik_takeover 失败: ...bone indices would point at different bones
    [FAIL] fk_ik_edit_pipeline: 停在第 2/4 步（退出码 = 2）；它之后的步骤一步都没跑

三条用例还断言：**退出码 == 步号**、`[step N/4]` 之后的步骤横幅不出现、被拒绝的运行**不留产物**
（第 2 条那条还断言被沿用的约束图 sha256 没变 —— 拒绝 = 什么都没做）。

#### 4. 反证（三处，都是"先红 -> 还原 -> 转绿"）

**(a) 把示例脚本改成只调 CLI**（机械替换 3 个调用点上的 `front=API` -> `front=CLI`）：

    rc= 1
    FAIL: test_script_runs_end_to_end_and_names_every_step (...) 
    AssertionError: 'python' not found in {'cli', 'local'} : 示例脚本没有走 python 前端：看到的前端只有 ['cli', 'local']（票 11 要求 CLI 与 Python API 两条路都真的用过）
    FAIL: test_the_batch_wrapper_runs_the_same_script (...)
    FAIL: test_the_real_script_uses_both_fronts (...)
    FAIL: test_a_cli_only_copy_makes_the_same_check_go_red (...)
    Ran 17 tests in 5.153s
    FAILED (failures=4)
    --- 还原（sha256 3be3a8e49aca929699b5ba8c4fe2455bd75be67bc86725f08be2b54dcb3491b6）---
    Ran 17 tests in 5.534s
    OK

★ 口径（2026-09-30 追记）★ 上面那个还原值是 **LF 归一化之后**的 —— 与另外三处（CRLF 时代的 raw 转抄）**不是同一把尺子**；两种口径同时留在这批票面里，就是行尾政策那一轮的化石。
历史转抄、**不是判据**：按今天的口径（ADR-0016），要么按**字节**判（那就得有一条确定行尾的规则），要么明写「我判的是内容」—— 归一化是**没有调用点**的那条路。
**(b) 让失败的那一步不再用步号当退出码**（`raise SystemExit(exc.step)` -> `raise SystemExit(0)`）：

    rc= 1
    FAIL: test_a_chain_bone_that_the_model_does_not_have_names_step_1 (...) (case='链名不存在')
    FAIL: test_a_constraint_graph_from_another_model_names_step_2 (...) (case='图与模型不匹配')
    FAIL: test_a_model_path_that_does_not_exist_names_step_1 (...) (case='模型不存在')
    Ran 17 tests in 4.892s
    FAILED (failures=3)
    --- 还原 ---
    Ran 17 tests in 5.767s
    OK

**(c) 把 `collapse` 做成 CLI-only（源码级，临时 7 行，随后逐字节还原）**：

    SABOTAGE inserted; rebuilding...
    build rc= 0 [OK] ...\build\mmdm.exe
    test rc= 1
    FAIL: test_operator_level_failure_is_code_1_with_the_same_reason_on_both_fronts (...) (operator='collapse')
    FAIL: test_collapse_writes_the_same_vmd_on_both_fronts (...)
    AssertionError: 1 != 0 : ... KeyError: 'unknown operator: collapse'
    Ran 17 tests in 4.943s
    FAILED (failures=2)
    --- 还原（sha256 8585777774f94c2496dc50d3cc07b974d65ba7eaa337811f6dabaddd12e3a158，git status -- src 为空）---
    Ran 17 tests in 4.558s
    OK

★ 只有 `collapse` 的两条用例红了，其余 15 条照旧绿 —— 这条盒子是**定向**的，不是"一坏全红"。
（踩到的坑记一笔：Windows 的 `CopyFile` **会保留源文件的 mtime**，所以"复制原文件回去"之后 ninja 认为
无事可做、`mmdm.exe` 没被重链，用例照旧红；要 `touch` 一下源文件再 build。第一次"还原后仍红"就是这个原因。）

#### 5. `git status --short` 与 `git diff --numstat`

    M .scratch/gui-motion-editing/issues/11-cli-and-operator-closure.md
    ?? docs/build/fk-ik-edit-pipeline.md
    ?? tests/test_11_cli_closure.py
    ?? tools/fk_ik_edit_pipeline.bat
    ?? tools/fk_ik_edit_pipeline.py

    $ git diff --numstat
    199	4	.scratch/gui-motion-editing/issues/11-cli-and-operator-closure.md

四个新文件 + **只有本票面自己**被改（+199/-4）。`src/**`、`cmake/**`、`tests/run_all.py`、
既有的 `tools/*`、`assets/**`、`docs/adr/**` 一个字节都没动。

### 边界披露（**不是辩护**）：参数表校验没过时两条路的码不同

同一个输入（`fk_to_ik` 不给 `--model`）：**CLI rc=2**（main.cpp 的 `InvalidParams` -> `return 2`），
而 `mmdm -b --python` 里未捕获的 **KeyError 让进程以 1 结束**（embedded_python.cpp 把 `InvalidParams` 映射成
`KeyError`；票 06 只给 **FlagScopeError** 定义了 `exit_code`）。**文本是同一句**，码不是。
`unknown operator` 同样是 2 vs 1。

票 11 的边界不许改 `src/**`，所以这条只作为**披露**钉在
`DisclosedInvalidParamsAsymmetryTest`：它对**现状**下断言（`2 != 1`），哪天有人把两边对齐，这条会红，
逼着他回来更新披露与本文件。**要请 tech lead 裁决：这是不是一条要开的洞。**
（flag 适用域那条路是**一致**的：CLI rc=2、`FlagScopeError.exit_code==2`、未捕获时进程 rc=2，
而且 `str(exc)` 与 CLI 那行 `[FAIL]` **逐字节相同**，471 字节；用例按逐字节相等断言。）

### 票 10 登记给我的规模账：**真资产上量不了**（本票最重要的发现）

票 10 的裁决 2 把「在真采集上量一次产物体积与写入耗时，再决定稠密折叠收不收窄」登记给票 11。
我按 `tests/ground_truth.py` 走到了现场（`<repo>/.dsh/ground`，**没有自己拼路径**），实测：

* **`那份第三方动作见证`（骨轨数、骨键数、形态轨数、体量都按政策移除）在烘焙那一步被
  `collapse` 拒绝**：
  `[FAIL] collapse.source_not_reproducible: re-encoding the source motion WITHOUT any takeover gives （体积数字按政策移除）bytes
  against the source file's （体积数字按政策移除）, and the first difference is at byte （数字按政策移除） ... Typical causes: keys of DIFFERENT
  tracks interleaved in the file ... ticket 23 fixed the track ORDER, not interleaving`
  ⇒ 这不是本票引入的，是 `collapse` **刻意**的守卫（拒绝而不是偷偷重排/重写插值块）。同一台机器上
  `那份第三方烘焙见证`（（体积数字按政策移除），MMD 自己烘出来的）也一样（第一处差异的 byte 按政策移除）。
  现场里 `collapse` **接受**的只有小动作：`ikon-nocam.vmd`/`ikoff-nocam.vmd`/`ikoff-oneentry.vmd`/
  `ikoff-bakeshape.vmd`（386..509 字节）、`ik-toggle-mmd-authored/mmd-authored-ikoff0.vmd`（238 字节）、
  `collect3/bake-append-translate/append-translate_baked.vmd`（10397 字节）—— 而这一份模型的层级是**平的**
  （`全ての親` 是所有人的父），**根本不存在两节链**，所以它给不出体积数。
* 真资产上**能**量的那两步（`那份第三方模型见证` （数量按政策移除） + `那份第三方动作见证`，链 `左足,左ひざ` / 末端 `左足首`）：
  `fk_to_ik` （数字按政策移除） ms、`ik_takeover --frames all --motion 那份第三方动作见证` （数字按政策移除） ms，图 （数字按政策移除） -> **（体积数字按政策移除）**
  （接管帧数与 B/帧 按政策移除）。
* 体积公式仍是线性的：**≈（链节骨数）x（帧数）x 111 字节**。用真实 2 节链 + （数量按政策移除）帧算，
  `那份第三方动作见证` 的产物会多出 ≈ **（数字按政策移除） / 共 ≈ （体积数字按政策移除））；票 10 的"~（体积数字按政策移除）"对应 ≈ 6 节链。

**结论（给 tech lead）**：稠密折叠**收不收窄这个问题今天在真资产上问不出来** —— 真资产**连塌陷都进不去**，
卡在另一个已知缺陷上（轨道交错；票 25 `interleaved-tracks` 是它的 owner），而不是卡在稠密范围上。
建议：把"量一次"这件事跟着票 25 走，票 25 落地后拿 `那份第三方动作见证` 重跑一次本节的四步即可得到数；
在那之前**保持现状**（收窄只影响体积，不影响正确性，而且会引入"区间边界插值形状"这个新失效面）。
本节的两处时间/体积都是本机实测；它们**不是 CI 用例**：真值现场不在干净克隆里，而要它就得 skip，与
"skip 基线 0 条、不许增"冲突。

### 没做成 / 没证到（如实登记）

1. **参数表校验的失败码两条路不同**（见上面的边界披露）—— 只披露，没修（越小本票边界）。
2. **真资产上的产物体积/写入耗时量不到**：卡在 `collapse.source_not_reproducible`（轨道交错，票 25）。
   能给的只有"能跑的那两步"的实测时间与线性公式（见上）。
3. **示例脚本只覆盖到"一条链"**：`fk_to_ik` 一次只写一条约束（参数表就是一条 `--chain`），所以样例里
   只有左腿一条链；两条链/多约束的批量转换没有 CLI 路径（也不在本票范围）。
4. **子帧没判据**：折叠是逐帧稠密写（票 10 的披露照旧），本票不碰。
5. **`--reuse` 是给样例加的模式**（不跑第 1 步、用现成的图）：它存在的理由之一是让"图与模型不匹配"
   这条失败路径能从命令行走到第 2 步；如果 tech lead 觉得样例不该有这个开关，删掉它会让第 3 条失败路径
   只能从测试里构造。

---

## ★ tech lead 裁决 A（票 41，2026-09-29）引起的更新：`CLOSURE_VMD_SHA256` 重钉 ★

**改的是哪一行**：`tests/test_11_cli_closure.py:50`（`CLOSURE_VMD_SHA256`）。

| | 值 |
|---|---|
| 旧（票 10 验收 3 时钉的） | `3ac492bde5be8b04af6c845d1b9dd4c3816a02d1f977b6e24128914cc8c206b7` |
| 新（票 41 之后） | `3af5b276eccbe94b459832ea0b6b200a5260d2d56121d8aae40b1c09fffb8bbd` |
| 字节数 | **7451，不变**（`CLOSURE_VMD_BYTES` 一个字没动） |

**为什么字节会变**：闭环产物里那两轨链节键的**写回**从「内部 CCD 的答案」换成了「该帧**求值姿态**」
（票 41 的裁决 A：接管帧（快照）与未接管帧走同一段折叠，**折叠不解算**；ADR-0011 的补记）。
同一个输入、同样 **64 个键**，其中 **8 个键**的旋转差最多 **0.0277 度** —— 那 0.0277 度**正是**旧形状里
内部 CCD 与会话的差（`build/tmp/t41/probe_closure.py` 的原始输出，在 `impl/t41-fold-no-solve` 那一支）：

```
closure_before size=7451 sha=3ac492bd…206b7          (旧：内部 CCD 的答案)
closure_after  size=7451 sha=3af5b276…8bbd          (新：该帧求值姿态)
keys: before=64 after=64 same_key_sets=True
differing keys=8 / 64 | worst |dtranslate|=0.000000e+00 | worst drotation=2.770751e-02 deg
```

**★ 适用域结论（tech lead 要求点名）★**：这次改动**没有**让我们越过票 10 那条**跨软件**地板
（0.0036~0.0041 MMD 单位 / 0.680~0.733 度，真 MMD v9.32 上量的）。把两份产物都用我们自己的求值器重放、
逐帧逐骨比**姿态**（`build/tmp/t41/probe_closure_pose.py`，31 帧 × 6 骨）：

```
worst |dWorldPosition| = 4.499444e-07  单位   （地板 0.0036~0.0041 ⇒ 低约 4 个数量级）
worst  dWorldRotation  = 2.465368e-02 度     （地板 0.680~0.733   ⇒ 低约 1.5 个数量级）
```

⇒ 也就是：**修复把「内部 CCD 的自造偏差」换成了「求值器与会话逐位同源」，产物离真 MMD 只会更近，不会更远**。
判据本身仍然有牙：脚本的写回语义再变一次，这一行的 sha256 就红（这次更新之前那三条一起红＝`FAILED (failures=3)`）。

## 票 56c：值的类别化 + 判据重跑（本轮，追加）

★ 本票面里那份**被移除的第三方见证**的读数（体量 / 样本数 / 结构统计 / 它的摘要）已按同一口径换成
**类别占位符**（`（体积数字按政策移除）` / `（数量按政策移除）` / `（摘要值按政策移除）` / `（数字按政策移除）`），
**结论与关系一个字没改**。被移除的见证不在树里，所以本节原引的原始输出里那些数字**不可再生**。

★ 证据没有消失：同一条判据改在**库内**样机上复跑，下面贴的是**本轮的新原始输出**（类别版）★

```
$ build/mmdm.exe collapse --model <库内样机 content-rich.pmx> --motion build/tmp/t56c/refused-visible2.vmd --output build/tmp/t56c/out.vmd
rc=1
[FAIL] collapse.source_not_reproducible: re-encoding the source motion WITHOUT any takeover gives 215 bytes against the source file's 215, and the first difference is at byte 189. The untouched frames ...
```
（样机由 `tests/test_25_interleaved_tracks.py::refused_visible_bytes()` 现场生成；215 / byte 189 都是**我们自己**样机上的读数。）

`test_25_interleaved_tracks` 本机复跑：`Ran 10 tests` / `OK` / `[SKIP-CENSUS] 0 条`。
