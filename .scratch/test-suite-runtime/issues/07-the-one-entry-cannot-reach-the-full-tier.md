# 27: 文档里的唯一入口 `tools\test.bat` **到不了全量档**（`%*` 被转给了 cmake）

**What to build:** 让 `tools\test.bat` 把**属于 runner 的参数**（`--tier` / `-j` / `--pattern` / `--verbose` / `--allow-stale-binary` …）转给 `tests\run_all.py`，其余仍转给 `tools\build.bat`；使文档里那条命令真的能跑到全量档。

**Blocked by:** None

**Status:** ready-for-agent（**登记件**；票 23① 顺手发现，我判为**必须在交付前修**）

## 现场（原始输出在票 23① 的 `probe-testbat-tier-full.log`）

```text
cmd /c "tools\test.bat" --tier full   ⇒  CMake Error: Unknown argument --tier  ⇒  [FAIL] build failed (rc=2)
cmd /c "tools\test.bat" -j 2          ⇒  同理
```

原因：`tools\test.bat` 把 `%*` 透传给 `tools\build.bat`，而后者把它接到 **cmake 的 configure 行**上。
⇒ 后果有两层：
1. **文档是错的**：`docs/build/qt-gui.md` 里写着 `cmd //c "tools\test.bat" --tier full   rem 发布 / 收尾：全量档（重）` —— 那条命令**当场死**（这是 runner 那一轮按 issue 02 的验收要求写进文档的，所以文档与实现对不上）；
2. **"一条命令入口"这个契约没兑现**：spec（issue 02/06）与 `docs/agents/test-disciplines.md` §4 都说"发布与收尾 = 构建 + 全量档"，而唯一入口给不出全量档。

## 交付物 / 验收

- [ ] `tools\test.bat` 分流参数：**runner 的参数**给 `tests\run_all.py`，**其余**给 `tools\build.bat`；★ 分流规则要写进脚本自己的 `rem` 说明与 `--help` 面（若有），**不许**发明第二套入口；
- [ ] **判据**：在假仓库（`tests/test_tools_test_bat.py` 已有的那套：假 ninja/假 cmake/真脚本）上断言 `tools\test.bat --tier full` 走到 runner 且**真的**是全量档（例如：runner 收到 `--tier full`、结果文件头 `tier=full`、或假 runner 桩打印了它收到的参数）；再断言 `-j 2` 同理；**不许**为了这条判据去跑真全量档；
- [ ] **合法路径没被误伤**：`cmd /c "tools\test.bat"`（不带参数）仍是"构建 + 快档"；给 `build.bat` 的参数（例如 `-D…`？照实核）仍能到 build；
- [ ] **反证**：把分流去掉（恢复 `%*` 全给 build.bat）⇒ 上面那条判据红（红的样子应当就是 `CMake Error: Unknown argument --tier`）；
- [ ] **文档对齐**：`docs/build/qt-gui.md` 里那条命令改到**实际可用**的形状（若分流后 `--tier full` 已经能用，就只核对一遍、不必改；`docs/**` 只许动这一处需要对齐的行）；
- [ ] 快档 ⇒ `OK` + 跳过 0 条（贴结果文件路径）；**全量档一次** ⇒ `OK` + 跳过 0 条（贴结果文件路径）—— 这次你可以**直接用它**来证明修复（它就是那条命令）；
- [ ] 用例数只增判据模块那么多；不许新增 skip；不许改 `src/**`；注释按 ADR-0019；★ 并行度**显式 `-j 2`**（机器上可能还有别的 agent）；`MMDM_QT_ROOT` 要同时给 `build.bat`/`test.bat`（票 23① 现在会**拒绝**静默关 GUI）。

## 纪律

* **"唯一入口"必须真的能到文档说的那一档**：文档与实现对不上时，先修实现（除非文档说的是不该存在的东西）；
* 参数分流**只许有一套**规则，且要被判据钉住（否则下一个人还会把它转错地方）。