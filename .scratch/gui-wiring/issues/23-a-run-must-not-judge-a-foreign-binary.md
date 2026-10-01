# 23: 一次整跑**不许**拿"构建图里根本没有的二进制"当被测物

**What to build:** ① `tools/build.bat` 在"构建目录里 GUI 是开的、而这次环境没有 `MMDM_QT_ROOT`"时**不许静默把 GUI 关掉重配**；② runner 里"被测二进制**不在**当前构建图里"这件事，**不许**只打印一条 WARN 就继续判 —— 那会让一次"绿/红"变成对**树上不存在的代码**的判决。

**Blocked by:** None（但 ① 与 runner 的 ② 可以同一轮做；② 与 `test-suite-runtime` 那一轮天然同路）

**Status:** ready-for-agent（**登记件**；由 tech lead 自己的一次验收事故暴露）

## 事故（原始事实）

我跑权威验收时的命令是 `build.bat`（**没带 `MMDM_QT_ROOT`**）→ `pack.bat --build-only`（带了）→ `test.bat`。结果：`Ran 1601 tests / FAILED (failures=8)`。

8 条全在**新票自己的判据**上，而且失败文本是**旧产品文本**：
* `test_69` × 5：关于框里还写着"Qt 6.11.2 源码 tarball 的 URL 与 md5 记在 docs/build/qt-gui.md"（票 16 已经删掉那句）；
* `test_70` × 3：GUI 还把空 problem 渲染成"算子没有给出点名信息（内部错误）"（票 15 已经改掉），以及 scratch 目录名还是**旧形状** `mmdm-export-baked-vmd-8f2a5315ff1e50d4`（没有 pid）。

查下来：`build/mmdm.exe` 是**新的**（23:57），而 `build/mmdm_gui.exe` 是 **17:28**（6.5 小时前）；主构建目录的 CMake 缓存里 `NANOEM_ENABLE_QT:BOOL=OFF` ⇒ **这次配置里没有 GUI target**，所以 `build.bat` 只链了 CLI 与三个测试 exe（日志里主阶段 79 步、无 `mmdm_gui.exe`；唯一那次 `mmdm_gui.exe` 链接在**便携树**的 105 步里）。

而 runner **早就知道**这件事，它打了一行 WARN 然后**故意不判**：

```text
[WARN] …\build\mmdm_gui.exe **不是当前构建图的 target**（ninja: error: unknown target 'mmdm_gui.exe'）：它多半是另一次配置（例如带 Qt 建过一次、这次 GUI 是 OFF）留下的产物，本次配置根本不会重建它 ⇒ **不参与陈旧判定**。要让它重新受守卫，就用同一套配置 build 一次；不再需要它就删掉。
```

⇒ 于是 **GUI 那批用例是对着一个 6.5 小时前、树上已经不存在的二进制判的**：`test_69`/`test_70` 红，而它们红的正是**已经修好的东西**。

## 两条缺陷（各自要会红）

**① `tools/build.bat` 静默改配置**（这是事故的起因）
- [x] 构建目录里 GUI 是开的（缓存里 Qt 相关是 ON）、而这次环境**没有** `MMDM_QT_ROOT` 时：**拒绝并点名**（"这次会关掉 GUI，而当前构建目录是开的：要么给 `MMDM_QT_ROOT`，要么显式声明你要关掉"），**不许**静默重配。
- [x] 判据：在一个"GUI 开着"的构建目录上、不带 `MMDM_QT_ROOT` 跑 `build.bat` ⇒ **非零退出 + 点名**，且缓存**没被改**；把 `MMDM_QT_ROOT` 加回去 ⇒ 绿。
- [x] 反证：把"拒绝"改回"静默重配" ⇒ 上面那条红。

**② runner：被测二进制不在构建图里 ⇒ 不许继续判**（这是事故被放大的原因）
- [x] 需要一个二进制的模块，若该二进制**不在当前构建图**（`unknown target`）或**不存在** ⇒ 该模块**不许**被当成正常跑：要么**红并点名**（"这个二进制不是本次配置的产物，跑它等于判别的代码"），要么**被排除并计数点名**（"未跑 M 条：因为 X 不是本次配置的 target，重建它的命令是 …"）。**现状（WARN + 不判陈旧 + 照跑）不行。**
- [x] 判据（在缺件/异配置场景下也能跑）：把构建目录换成"GUI OFF"的配置、留着旧的 `mmdm_gui.exe` ⇒ 那些模块**红或按名排除**，且汇总里点出"未跑 M 条 + 怎么重建"；用同一套配置重建 ⇒ 绿。
- [x] 反证：把"照跑"改回来 ⇒ 上面那条红（这就是本次 8 条假红）。

## 纪律（补）

* **"绿"必须是对"树上那份代码"的判决**：被测物若不是本次配置的产物，那这份结论无效 —— 这与"skip 必须点名"是同一条纪律的另一面。
* 验收命令必须**显式带全环境**（`MMDM_QT_ROOT` 要同时给 `build.bat` 与 `pack.bat`）；本票 ① 就是让"忘了给"这件事**响亮地失败**而不是静默降级。

## Comments（只记 ② 的那一半）

* 判据模块 `tests/test_run_all_foreign_binary.py`（3 条）在合并后的树上跑绿（含在 `.dsh/evidence/criteria-run-all.txt` 的 58 条里）。
* 判据：假仓库里留一枚**上一次配置**留下的 `mmdm_gui.exe`（真的能执行）⇒ 跑它的模块**不许被判**：stdout 汇总 `mmdm_gui.exe 不是本次配置的 target ⇒ 未跑 1 条（test_aaa_window）（重建：cmd //c "tools\build.bat"）`，结果文件里那个模块是 `[NOT-RUN] 未跑：它执行了 …`，另一个不碰它的模块照常 `通过 1`；构建图认得它之后就照常判（`通过 2`、`异配置 0 条`）。
* 反证（红 → 还原 → 绿，原始输出 `.dsh/evidence/counter-proof-merged.log`）：把 `elif entry["hits"]: entry["status"] = "foreign"` 摘成 `elif False:` ⇒ `FAIL: test_a_module_that_runs_a_foreign_artifact_is_not_judged`、`AssertionError: 'mmdm_gui.exe 不是本次配置的 target' not found in '[RESULT] 通过 2…'`；`git checkout -- tests/` 还原 ⇒ `OK`。
* ★ **① （`build.bat` 在"GUI 是开的"构建目录上不许静默关掉 GUI）本轮没有做**，仍是上面六个未打勾的框。本轮整跑一律显式带 `MMDM_QT_ROOT`（这是 ① 没做时的绕法，不是 ① 的替代品）。

## Comments（① 这一轮：`build.bat` 不许静默把 GUI 关掉）

**分支 / 基线 / commit**

* 工作树 `.dsh/wt/t-23`，分支 `impl/23-build-must-not-drop-gui`，基线 `master @ fd6000d`（`fd6000df4e5ab6959934ff763b332084941962ce`）。
* 实现 + 判据：`d209fc4`（`tools/build.bat`、新增 `tools/gui_cache_guard.py`、`tests/test_tools_build_bat.py`）。

**做了什么**

* `tools/build.bat` 在 configure **之前**（pin 检查之后）跑 `tools/gui_cache_guard.py`：缓存说「上次 configure 是带 GUI 的」而这次既没有 `MMDM_QT_ROOT` 也没声明关掉 ⇒ `[FAIL]`（python 侧点名）+ rc=7（bat 侧再点名），**停在 configure 之前** ⇒ 缓存一个字节都没动。
* 缓存里真正的键（**实测**，不是照抄票面那句）：`MMDM_QT_ROOT:PATH=<非空>`、`Qt6*_DIR:PATH=<非空>`（这台机器上 10 条：`Qt6_DIR` / `Qt6Core_DIR` / `Qt6CorePrivate_DIR` / `Qt6CoreTools_DIR` / `Qt6EntryPointPrivate_DIR` / `Qt6Gui_DIR` / `Qt6GuiPrivate_DIR` / `Qt6GuiTools_DIR` / `Qt6Widgets_DIR` / `Qt6WidgetsTools_DIR`）。第二条必要：用一份探针工程实测，空串 `-DMMDM_QT_ROOT=` 只把第一条清成 `MMDM_QT_ROOT:PATH=`，`Qt6*_DIR` 会留在缓存里 —— 那正是事故之后的形状。
* 出路两条，没有第三条：给 `MMDM_QT_ROOT`，或 `set MMDM_GUI_OFF=1`（唯一新增的开关，写进 `build.bat` 的 env 注释）。
* 假构建目录长什么样（判据都用它，**没碰主检出的 `build/`**）：`tests/test_tools_build_bat.py` 原有的假仓库 —— `build/`（里面放真格式的 `CMakeCache.txt`，如 `MMDM_QT_ROOT:PATH=D:/fake-qt/6.11.2/msvc2022_64` + `Qt6_DIR:PATH=…/lib/cmake/Qt6`，或事故形状 `MMDM_QT_ROOT:PATH=` + `Qt6Core_DIR:PATH=…`）、真脚本拷贝（`build.bat` / `verify_python_pin.py` / `gui_cache_guard.py`）、假 `bin/cmake.bat`（`%1=="-S"` 打 `[fake cmake] configure`、`%1=="--build"` 打 `[fake cmake] build`）、假 `vcvars64.bat` ⇒ 「有没有 configure 过」在判据里是可观测的。

**判据与反证的原始输出**（`.dsh/` 是一次性目录，不随分支走）

* 先红（判据先写、接线前：`.dsh/evidence/step1-red-criteria.log`）：`AssertionError: 0 != 7 : 构建目录里 GUI 是开的、这次又没给 MMDM_QT_ROOT，必须拒绝`，同一份输出里 `[INFO] configure` 与 `[fake cmake] configure` 都在（老行为就是静默重配）、`Ran 5 tests in 3.640s`、`FAILED (failures=2)`；三条合法用例当时就绿。
* 后绿（接线后整模块：`.dsh/evidence/step2-green-module.log`）：`Ran 14 tests in 13.064s` / `OK`（9 条原有 + 5 条新）。
* 真树上的拒绝（**就是事故那条命令**，不带 `MMDM_QT_ROOT`：`.dsh/evidence/step7-real-refusal.log`）：`RC=7`；`build/CMakeCache.txt` 的 sha256 跑前跑后都是 `6749a0ed4064222675ca64b79a2f166f7064a1650e3a4d77c10caaf1270c0436`；判词点名 `…\build\CMakeCache.txt（MMDM_QT_ROOT=D:/…/qt/6.11.2/msvc2022_64、Qt6CorePrivate_DIR=…（等 11 条））` 与两条出路。
* 反证（把「拒绝」改回「静默重配」：`if "%GUARD_RC%"=="3" goto :gui_would_be_dropped` 与 `if not "%GUARD_RC%"=="0" goto :gui_guard_failed` 两行摘成 rem；`.dsh/evidence/step6-counter-proof-red.log`）：`AssertionError: 0 != 7`（两条拒绝用例红）、`Ran 5 tests`、`FAILED (failures=2)`，三条合法用例仍绿 ⇒ 只动了被测的那一样；改回两行后 `git status --porcelain` 空（= 与 commit 逐字节相同），重跑 `.dsh/evidence/step6-counter-proof-restored-green.log` = `OK`。
  * 反证三问：① 被测的数真的变了（rc `7 → 0`）；② 只动了那一样（对照臂三条仍绿）；③ 不写这段代码会红 —— 会，就是上面「先红」那份。
* **合法路径没被误伤**（真树 + 真 cmake，不是假目录）：
  * 从没配过 GUI 的构建目录：`cmd /c "tools\build.bat"`（不带 `MMDM_QT_ROOT`）⇒ `-- [INFO] 跳过 GUI：未设置 MMDM_QT_ROOT…`、`[OK] …\build\mmdm.exe`、`RC=0`；缓存里只有一条空的 `MMDM_QT_ROOT:PATH=`、`Qt6*_DIR` 一条都没有（`.dsh/evidence/step4-real-fresh-no-qt.log`）。`docs/build/qt-gui.md` 那段说的就是这一面，行为没变。
  * 带 `MMDM_QT_ROOT`：`RC=0` / `[OK] …\build\mmdm.exe`，缓存里 10 条 `Qt6*_DIR`（`.dsh/evidence/step5-real-with-qt.log`）；随后同前缀 `tools\pack.bat --build-only` ⇒ `RC=0` / `[OK] portable build only`（`.dsh/evidence/step8-real-pack-build-only.log`）。
  * 显式声明关 GUI：`MMDM_GUI_OFF=1` + 一个「GUI 开着」的缓存 ⇒ 照常 configure + 成功（`test_declaring_the_gui_off_lets_the_build_go_on`）。
* 计数账（`tests/run_all.py --list`；基线 = 主检出 @ master）：快档 **1585 → 1590**（+5）、模块 **112 → 112**；全量档 **1644 → 1649**（+5）、模块 **115 → 115**。**没有新增 skip**：新用例只带该模块原有的 `skipUnless(os.name == "nt")`。
* 档位：假目录 + 假 cmake（整模块 14 条 11.6s）⇒ **在快档**（没有进 `FULL_TIER_ONLY`）。
* 快档（`cmd /c "tools\test.bat"`，显式带 `MMDM_QT_ROOT`；`.dsh/evidence/step9-fast-tier.log`）：`[INFO] tier=fast jobs=8 pattern=test_*.py 耗时=151.7s`；`[RESULT] 通过 1590，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 59 条…；异配置 0 条`；`[OK] tests`；结果文件 `build/test-results/20261001T222546Z-fast-j8.txt`。（这一档走的是文档那条唯一入口，它的 `%*` 不能带 `-j`/`--tier`，见下面的顺手发现；构建那一步全程 `CMAKE_BUILD_PARALLEL_LEVEL=2`。）
* 全量档（`python tests/run_all.py --tier full -j 2`，显式带 `MMDM_QT_ROOT`；`.dsh/evidence/step10-full-tier.log`）：`[INFO] tier=full jobs=2 pattern=test_*.py 耗时=779.6s`；`[RESULT] 通过 1649，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 0 条…；异配置 0 条`；结果文件 `build/test-results/20261001T223947Z-full-j2.txt`（HEADER 里 `prestage = 已跑一次：…pack_portable.py…`、`stale = 每个**受守卫**的被测二进制的构建输入都不比它新…`、`collected = 1649 条（tier=full；模块 115 个）`）。

**没做成 / 顺手发现**

* `docs/**` 一个字没改；「已经带 Qt 配过的构建目录」这一面文档里没有，本票把它写在这里。
* `pack.bat` 会继承同一套拒绝（它调 `build.bat`）：曾经带 Qt 的 `build\portable-build` 不会再被悄悄降级成没有 GUI 的包；要故意打一个没有 GUI 的包就 `set MMDM_GUI_OFF=1`。
* ★ 顺手发现（**不在本票范围，没有改**）：`tools\test.bat` 把 `%*` 同时转给 `build.bat` 与 `run_all.py`，而 `build.bat` 又把它接到 configure 命令行上 ⇒ `cmd /c "tools\test.bat" --tier full`（文档推荐的那条唯一入口）在 configure 就死：`CMake Error: Unknown argument --tier` / `[FAIL] cmake configure failed (rc=1)` / `[FAIL] build failed (rc=2), tests were not run` / `RC=2`（`.dsh/evidence/probe-testbat-tier-full.log`），`-j 2` 同理（`Unknown argument -j`）。本轮全量档因此用 runner 自己打印的那条命令跑。
