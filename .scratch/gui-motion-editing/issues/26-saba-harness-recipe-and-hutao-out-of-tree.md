# 26: saba oracle harness 的配方进 git + hutao 用例挪到仓库外档

**What to build:** 把「saba 交叉验证用的独立 oracle」从「一台机器上的一个 exe + 从没进过 git 的源码与构建配方」
变成「进版本库的配方 + 一条命令可重建」；并把唯一依赖第三方资产的那条用例挪进显式的**仓库外档**。

**Status:** done（2026-09-28）

## 事故（为什么开这张票）

阶段一的清理 `rm -rf .dsh/vendor` 删掉了 `.dsh/vendor/saba-harness/`（`saba_dump.exe` + `compare_bone_dumps.py` + README）。
那套 harness 的**源码与构建配方从来没进过 git** ⇒ `tests/test_04_eval.py` 的 5 条 saba 交叉验证用例从此
**静默跳过**，而且**无法重建**（只能重写一遍）。同时被删的 vendor 参考源（nanoem/bullet/alembic/imath）已由票 02 的
`tools/fetch_vendor_refs.bat` 兜住；**saba 这一支当时漏了**，本票补上。

## 交付物

| 位置 | 内容 |
|---|---|
| `tools/saba_harness/**`（进 git，8 个文件）| `saba_dump.cpp` / `saba_physics_stub.cpp` / `CMakeLists.txt` / `build.bat` / `compare_bone_dumps.py` / `README.md`（配方与基线）/ `selftest.py` / `fidelity.py` |
| `tools/verify_saba_harness.py`（进 git）| **pin 的唯一之家**（`SABA_URL` / `SABA_REV`）+ `--fetch` 取回/部署/重建/校验 + `--deploy` 只重新部署配方 + `--status` |
| `tools/fetch_saba_harness.bat`（进 git）| 取回入口（沿用仓库的 CPython pin 纪律）|
| `tools/vendor_refs.py`（改）| 登记参考源 `saba-harness`（指向 exe）+ `FETCH_COMMANDS`（每份参考源各带取回命令）；`require()` 的 kind 判定用 `FILE_REFS` |
| `tests/test_04_eval.py`（改）| saba 定位改走 `vendor_refs`（不再手拼 `SABA_DIR`）；`setUp()` 取代 import 期 `skipUnless` |
| `tests/test_out_of_tree_hutao_oracle.py`（新）| hutao 那条用例搬到这里（**仓库外档**）；helper 从 `test_04_eval` 导入，不复制 |
| `tests/test_26_saba_harness_recipe.py`（新）| 守卫：配方必须**被 git 跟踪** + 取回链路连通 + 沙箱反证 + 显式指定却缺必须红 |
| `tests/test_02_vendor_verify.py`（改）| 既有守卫的循环加进 `verify_saba_harness.py` / `saba-harness` |

## 校验分两层（强的在上）

1. **永远要**：`REVISION.txt` 点名的 revision == pin；配方文件齐；产物在；**部署的副本逐字节 == 仓库配方**。
2. **有上游 clone 时额外**：clone 的 HEAD == pin，且部署的 `src/` 与 clone 的 `src/` **逐字节相同**
   （只信一个自述文件不够；这条能抓住「源码被改过」）。

`$MMDM_SABA_UPSTREAM` 或 `<vendor>/saba-upstream` 提供 clone；`--fetch` 会 clone 到后者。

## 三态与反证（原始输出见 Comments）

| 检查 | 改前（红） | 改后（绿） | 反证（必须红） |
|---|---|---|---|
| 5 条 saba 用例 | `skipped=5`（理由只有一句「oracle 不在本机」）| `Ran 42 tests / OK`、`[SKIP-CENSUS] 0 条` | 把 oracle 指成坏二进制 ⇒ `FAILED (failures=5)`（不是 skip）|
| 部署 == 配方 | —（没有这条检查）| `[OK]` | 部署副本加一个字节 ⇒ `[FAIL] 部署的 harness 与仓库配方不一致：saba_dump.cpp（配方 aa8cb6b8b16f / 部署 cd0bd042b0d7）` |
| 部署 src == 上游 src | —（没有这条检查）| `[OK] 上游 clone 的 src 逐字节一致` | 部署的 `Saba/Base/Path.cpp` 加一行 ⇒ `[FAIL] …（1 处，例：Saba/Base/Path.cpp(内容不同)）` |
| 配方被 git 跟踪 | —（没有这条检查）| 守卫绿 | `git rm --cached tools/saba_harness/saba_dump.cpp` ⇒ `[FAIL] … 在盘上但**没有被 git 跟踪**` |
| harness 不在本机 | skip 理由缺候选与命令 | 理由含**全部候选路径**（按查找顺序、标存在与否）+ 取回命令 | — |
| `$MMDM_VENDOR_DIR` 显式指了却没有 | — | 沙箱用例绿 | `VendorRefBroken: … 这个 vendor 根里没有这一份参考源`（**红**，不是 skip）|
| `MMDM_SABA_DUMP` 指错 | 之前被当成「没有 oracle」静默跳过 | 点名红 | `AssertionError: MMDM_SABA_DUMP=… 显式指定了却不在` |
| 真值现场在、hutao 具体文件不在 | — | 外档用例绿 | `AssertionError: 真值现场里缺这条用例要的第三方资产（现场在而具体文件不在 ⇒ 红）` |

## 保真度：重建出来的 oracle 与旧 harness 的数字对照

| 用例 | 旧基线（plan §12 / 测试注释）| 重建版实测 |
|---|---|---|
| append 适用域（tol 1e-4）| 0 超差 / ~1.49e-5 | **over=0/105, max_abs=1.49091e-05** |
| append 负控 | ~0.2401（f6 `abcd日本語ですテスト`）| **0.240066**（同骨同帧）|
| chain-hang 适用域 | 0 超差 | **over=0/427, 9.06e-06** |
| chain-hang 负控 | ~0.1515（f28 `リンク4`）| **0.151528**（同骨同帧）|
| single-leg-ik FK 适用域（`--no-ik`）| 0 超差 | **over=0/90, 4.71818e-06** |
| single-leg-ik FK 负控 | ~0.0582（f13 `左足ＩＫ`）| **0.077596**（f9 `左足ＩＫ`）⚠ 见下 |
| single-leg-ik 链适用域 | 0 超差 | **over=0/30, 1.49e-07** |
| single-leg-ik 链负控 | ~0.0662（f15 `左足ＩＫ`）| **0.0662028**（同骨同帧）|
| hutao 0..20（tol 1e-3）| 33/5250、2.07e-3 | **paired=5250 over=33 max_abs=2.0723e-03 max_rel=4.0961e-04**（`右人指先`）|
| 比较器自比（129750 样本）| 0/129750 | **0/129750, max_abs=0** |
| 比较器 `--shift 1` | 122809 | **121663**/129500 ⚠ 见下 |
| 比较器换动作 | 125213 | **125213**（逐位相同）|
| `vmd_matched_bones` | 108/366、239/239 | **108/366、239/239**（与 plan §12 逐字相同）|

两条 ⚠ 都是**如实报出的偏差、没有为了对齐数字改任何东西**：

* `--shift 1`：旧值 122809/129500 只剩一个数字、代码没留。重建版对错位后两端各 250 个**没有对手**的样本按
  `missing_samples` 单独报（不算超差）⇒ 121663。判据未动（仍大量超差 + 非零退出），且同一套 dump 上
  「换动作」得到 125213 **逐位相同** ⇒ 数据一致，差的只是尾部/配对口径。口径已写死在 README §5/§8。
* FK 负控 0.0776 vs 旧注释 0.0582：差异**只在 IK 骨 `左足ＩＫ` 自己**（同区间其余 5 骨差值 **0**），
  量级与机制（saba 转置读曲线）相同；测试判据是 `> 1e-3`，不受影响。

## `MMDPhysics.cpp` 对 vendored Bullet 2.76 编过（plan §12 的交叉验证）

干净重建 `BUILD_RC=0`、**25/25 步**、`grep -c error = 0`，其中 `[21/25]` 编译的是**上游原封的** `MMDPhysics.cpp`
（CMake target `saba_mmdphysics_bullet_compile_check`）。运行用的 exe 用 `saba_physics_stub.cpp` 顶替它 ——
与 `dump_bones` 不给 `--profile` 时的 `NullPhysicsStepper` 同语义（否则两边比的就不是 FK/IK 求值了）。

## 未证项（如实列出）

1. `compare_bone_dumps.py --key bone` 分支没有仓内用例覆盖（现有用法全是 `--key idx`）。
2. `--exclude-bone` 的通配只在「单腿 IK」那条真实用例上验过。
3. saba 的**真物理路径**没跑过：`MMDPhysics.cpp` 只做编译校验，未链接进运行 exe。
4. `--shift 1` 与 FK 负控的两个旧数字无法复原到逐位相同，原因只能定性（见上）。
5. hutao 那条用例在干净克隆上仍然会 skip（它要第三方资产）—— 这是**设计如此**（外档），但因此它只在
   现场齐备的机器上被真的跑过。

## Comments

### 原始输出（2026-09-28，分支 `impl/t26-saba-harness-recipe`，基线 `a89a967`）

**① 改前（5 条 skip；理由只有一句、没有候选也没有取回命令）**

```
$ python tests/run_all.py --pattern test_04_eval.py
Ran 42 tests in 2.308s
OK (skipped=5)
[SKIP-CENSUS] 跳过 5 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   test_append_chain_matches_saba (…OracleCrossCheckTest…) :: saba oracle 不在本机（.dsh/vendor/saba-harness），跳过交叉验证
[SKIP-CENSUS]   test_chain_hang_matches_saba … :: （同上）
[SKIP-CENSUS]   test_hutao_baked_walk_is_within_bounded_residual … :: （同上）
[SKIP-CENSUS]   test_single_leg_ik_excludes_the_ik_chain … :: （同上）
[SKIP-CENSUS]   test_single_leg_ik_fk_only_matches_saba … :: （同上）
```

**② 改后（harness 就位；5 条真的跑）**

```
$ python tests/run_all.py --pattern test_04_eval.py
Ran 42 tests in 8.480s
OK
[SKIP-CENSUS] 跳过 0 条
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 42 个用例全部通过
```

**③ 本票落地后的全量（本树构建 + 全量）**

```
$ cmd /c tools\test.bat
Ran 721 tests in 188.054s
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 721 个用例全部通过
```

（AGENTS.md 第 2 条里那条「基线 5 条」已更新为 0，并写明唯一仍可能 skip 的是仓库外档那一条。）

**④ 反证 A：harness 不在 ⇒ 响亮 skip（缺哪个文件 / 全部候选 / 取回命令，三条齐）**

```
Ran 41 tests in 2.046s    # test_04_eval（hutao 那条已搬走）
OK (skipped=4)
[SKIP-CENSUS]   test_append_chain_matches_saba (…OracleCrossCheckTest.test_append_chain_matches_saba) ::
  vendor 参考源不在本机（干净克隆 / 还没取？）：要参考源 saba-harness ->
  D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\saba-harness\saba_dump.exe。
  vendor 根 = D:\Koracan\source\cpp\mikumikudream\.dsh\vendor；找过的候选（按查找顺序）：
    <anchor>/.dsh/vendor（anchor=…\.dsh\wt\t26） -> …\.dsh\wt\t26\.dsh\vendor(不存在);
    祖先 …\.dsh\wt 下的 .dsh/vendor -> …(不存在); 祖先 …\.dsh 下的 .dsh/vendor -> …(不存在);
    祖先 …\mikumikudream 下的 .dsh/vendor -> …\.dsh\vendor(存在); …（其余祖先逐条列出）
  这一份可再生成：跑 cmd //c "tools\fetch_saba_harness.bat"（内部按 pin 取回并重建）
```

**⑤ 反证 B：把 oracle 指成坏二进制 ⇒ 失败（不是 skip）**

```
$ MMDM_SABA_DUMP=build/mmdm.exe python -m unittest test_04_eval.OracleCrossCheckTest
Ran 5 tests … FAILED (failures=5)
AssertionError: saba_dump failed (2): [FAIL] unknown global option: --pmx
```

**⑥ 反证 C/D/E：三条「必须红」的分支（从 `tests/` 起跑）**

```
C) MMDM_SABA_DUMP=/nonexistent/saba_dump.exe …
   AssertionError: MMDM_SABA_DUMP=… 显式指定了却不在（显式指定却不在 = 环境坏了，不是「没有 oracle」；取回：…）
D) （藏起 hutao.pmx；真值现场仍在）…
   AssertionError: Lists differ: [] != ['.dsh/ground/hutao/hutao.pmx'] :
                   真值现场里缺这条用例要的第三方资产（现场在而具体文件不在 ⇒ 红）：…hutao.pmx
E) git rm --cached tools/saba_harness/saba_dump.cpp …
   AssertionError: False is not true : …tools\saba_harness\saba_dump.cpp 在盘上但**没有被 git 跟踪**
   —— 配方必须进版本库，否则删掉就没法重建
还原后：test_26_saba_harness_recipe 8 条 OK；test_out_of_tree_hutao_oracle 1 条 OK；git status 干净。
```

**⑦ 反证：部署侧漂移两条（沙箱里的那条是自动化用例，这里给手工版原文）**

```
A) 部署副本加一个字节：
   [FAIL] 部署的 harness 与仓库配方不一致：saba_dump.cpp（配方 aa8cb6b8b16f / 部署 cd0bd042b0d7）
          —— 改了一边必须重新部署（修法：<python> tools/verify_saba_harness.py --deploy）
B) 部署的 src 加一行（有上游 clone 时）：
   [FAIL] 部署的 src 与上游 clone 的 src 不一致（1 处，例：Saba/Base/Path.cpp(内容不同)）
          —— 源码被改过就说明 pin 是假的
还原后： [OK] saba harness 就位：exe=…saba_dump.exe（saba 29b8efa8b31c；部署==配方）
         [OK] 上游 clone 的 src 逐字节一致：D:\Koracan\source\repos\saba（HEAD=29b8efa8b31c）
```

**⑧ 本票自己抓到的一次真实漂移（不是我事后编的例子）**：给配方 README 加了「本目录是配方」的头之后，
校验器当场红 —— `[FAIL] 部署的 harness 与仓库配方不一致：README.md（配方 9d07186d2b1e / 部署 1c4322722c29）`，
`--deploy` 重新部署后转绿。这条正是「部署 == 配方」检查存在的意义。

### 2026-09-28 合并到主干后的一次真实发现（留档）

把票 26 合并进 `master` 后跑全量，`test_the_verifier_is_green_on_this_machine` **红了**，红信息指名 7 个配方
文件「部署 != 配方」。原因不是内容，而是**行尾**：仓库开着 `core.autocrlf=true`（且没有 `.gitattributes`），
同一份文本在**检出**的工作树里是 CRLF、在 blob 里是 LF；而部署的副本是 `shutil.copyfile` 的字节拷贝。
集成工作树里配方是 LF（我的工具写进去的）⇒ 绿；合并到主干后 git 重新检出、配方变 CRLF ⇒ **假报漂移**。

修法：比较时**按 git 的规矩归一化行尾**（CRLF -> LF）再算 sha256（`normalized_sha256`；配方比较与
「部署 src == 上游 src」两处都用它）。归一化之后比的仍是**内容** —— 反证照旧会红：

```
（master，配方 CRLF / 部署 LF）      $ python tools/verify_saba_harness.py   ->  rc=0  [OK] 部署==配方
（反证：往部署副本尾部加一行内容）   $ python tools/verify_saba_harness.py   ->  rc=1
   [FAIL] 部署的 harness 与仓库配方不一致：saba_dump.cpp（配方 aa8cb6b8b16f / 部署 b2b244fd3abe）
          —— 内容不一致（行尾已按 git 的规矩归一化），改了一边必须重新部署（修法：… --deploy）
```

同时修掉我在本票里引入的一处**行尾噪声**：`tests/test_02_vendor_verify.py` 的 blob 被我改成了 CRLF
（仓库里抽查 300 个文件只有它一个是 CRLF，其余全是 LF）⇒ 已改回 LF。教训：在 `core.autocrlf=true` 的仓库里
用脚本原地改文件时，必须按**那份文件当时的行尾**构造锚点与写入内容；否则要么锚点匹配不上（我这次踩了两遍），
要么把行尾带偏。
