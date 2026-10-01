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
- [ ] 构建目录里 GUI 是开的（缓存里 Qt 相关是 ON）、而这次环境**没有** `MMDM_QT_ROOT` 时：**拒绝并点名**（"这次会关掉 GUI，而当前构建目录是开的：要么给 `MMDM_QT_ROOT`，要么显式声明你要关掉"），**不许**静默重配。
- [ ] 判据：在一个"GUI 开着"的构建目录上、不带 `MMDM_QT_ROOT` 跑 `build.bat` ⇒ **非零退出 + 点名**，且缓存**没被改**；把 `MMDM_QT_ROOT` 加回去 ⇒ 绿。
- [ ] 反证：把"拒绝"改回"静默重配" ⇒ 上面那条红。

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