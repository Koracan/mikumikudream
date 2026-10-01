# 27: 文档里的唯一入口 `tools\test.bat` **到不了全量档**（`%*` 被转给了 cmake）

**What to build:** 让 `tools\test.bat` 把**属于 runner 的参数**（`--tier` / `-j` / `--pattern` / `--verbose` / `--allow-stale-binary` …）转给 `tests\run_all.py`，其余仍转给 `tools\build.bat`；使文档里那条命令真的能跑到全量档。

**Blocked by:** None

**Status:** done（`tools\test.bat` 分流已落地：有 runner 参数 ⇒ 整条命令行给 runner（build.bat 不带参数）、没有 ⇒ 整条原样给 build.bat、混用 ⇒ rc=6 并点名两条命令；快档与全量档各一跑都是 `[OK] tests` + `跳过 0`；`docs/build/qt-gui.md` 第 31 行核对后未改）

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

- [x] `tools\test.bat` 分流参数：**runner 的参数**给 `tests\run_all.py`，**其余**给 `tools\build.bat`；★ 分流规则要写进脚本自己的 `rem` 说明与 `--help` 面（若有），**不许**发明第二套入口；
- [x] **判据**（已在假仓库上落地）：在假仓库（`tests/test_tools_test_bat.py` 已有的那套：假 ninja/假 cmake/真脚本）上断言 `tools\test.bat --tier full` 走到 runner 且**真的**是全量档（例如：runner 收到 `--tier full`、结果文件头 `tier=full`、或假 runner 桩打印了它收到的参数）；再断言 `-j 2` 同理；**不许**为了这条判据去跑真全量档；
- [x] **合法路径没被误伤**：`cmd /c "tools\test.bat"`（不带参数）仍是"构建 + 快档"；给 `build.bat` 的参数（例如 `-D…`？照实核）仍能到 build；
- [x] **反证**：把分流去掉（恢复 `%*` 全给 build.bat）⇒ 上面那条判据红（红的样子应当就是 `CMake Error: Unknown argument --tier`）；
- [x] **文档对齐**（核对后**未改**，见 Comments）：`docs/build/qt-gui.md` 里那条命令改到**实际可用**的形状（若分流后 `--tier full` 已经能用，就只核对一遍、不必改；`docs/**` 只许动这一处需要对齐的行）；
- [x] 快档 ⇒ `OK` + 跳过 0 条（贴结果文件路径）；**全量档一次** ⇒ `OK` + 跳过 0 条（贴结果文件路径）—— 这次你可以**直接用它**来证明修复（它就是那条命令）；
- [x] 用例数只增判据模块那么多；不许新增 skip；不许改 `src/**`；注释按 ADR-0019；★ 并行度**显式 `-j 2`**（机器上可能还有别的 agent）；`MMDM_QT_ROOT` 要同时给 `build.bat`/`test.bat`（票 23① 现在会**拒绝**静默关 GUI）。

## 纪律

* **"唯一入口"必须真的能到文档说的那一档**：文档与实现对不上时，先修实现（除非文档说的是不该存在的东西）；
* 参数分流**只许有一套**规则，且要被判据钉住（否则下一个人还会把它转错地方）。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-27`，分支 `impl/27-one-entry-reaches-full`；基线 `master 3dc19a8`（= 本票登记件那一版）；**实现 + 判据提交 `3fee9a2`**；票面提交见本节末尾（本轮小步提交：先落实现与判据，再落票面证据，最后收尾）。
* 一次性现场（主树 `.dsh/evidence/`）：`t27-build.log`、`t27-portable-build.log`、`t27-counter-proof-tests.log`、`t27-counter-proof-real-accident.log`、`t27-criteria-raw.txt`、`t27-fast-j2.log`、`t27-full-j2.log`，探针 `t27-probe-args.bat` / `t27-probe-quote-eq.bat` / `t27-probe-shift.bat`。

### 分流规则（唯一一套，住 `tools\test.bat` 的 rem 头 + `--help` 面）

* **有 runner 参数**（`--tier V` / `--jobs N` / `-j N` / `--pattern V` / `--mmdm V` / `--verbose` / `--allow-stale-binary` / `--list`，以 runner `--help` 为准）⇒ **整条命令行**给 `tests\run_all.py`，`tools\build.bat` **不带参数**；
* **没有任何 runner 参数** ⇒ **整条命令行原样**给 `tools\build.bat`（`-D…` 落在这里、接到 cmake configure 行），runner 用默认快档；
* **两者混在一条命令行** ⇒ `[FAIL]` + rc=6，点名两条该分开跑的命令（不静默改写参数）；
* `-h` / `--help` / `/?` 打这条规则，不 build 也不跑测试。

为什么不是"按参数重建一遍再分发"（**实测**，探针 = `.dsh/evidence/t27-probe-args.bat` / `t27-probe-quote-eq.bat`）：

```text
cmd //c t27-probe-args.bat -DABC=ON --tier "a b"
[1=-DABC][2=ON][3=--tier]      ⇒ %1/%2 在 '=' 处被拆开
[all=-DABC=ON --tier "a b"]    ⇒ %* 原样
cmd //c t27-probe-quote-eq.bat "-DABC=ON"
[1=-DABC][2=ON]                ⇒ 加引号也救不了
```

⇒ 只有**没动过的 `%*`** 能把 `-DNAME=VALUE` 原样送到 configure 行。所以这套分流保住了一条**无损**路径（build 参数原样转发），并把"混用"**按名字拒绝**，而不是让它死在 cmake 里（那正是本票要修的病）。

顺手修掉的第二个坑：`shift` 会连 `%0` 一起移位（探针 `t27-probe-shift.bat`：`[BEFORE dp0=D:…\evidence\]` → `[AFTER1 dp0=D:…\mikumikudream\]`）⇒ 参数扫描里一旦 `shift`，后面的 `%~dp0` 就不是本脚本的目录了。所以 `%~dp0` 在扫描**之前**存进 `TOOLS`，build.bat 用 `%TOOLS%build.bat` 调。（第一版就是这么红的：`'"…\build-tier\build.bat"' is not recognized`。）

### 判据（`tests/test_tools_test_bat.py` 的假仓库 + 假 cmake + 真脚本那套，**没有**跑真全量档）

假 `build.bat` 现在①把它收到的参数记进 `build-args.txt`，②像真 cmake 一样拒 runner 参数（`CMake Error: Unknown argument <flag>` + rc=2）；假 runner 桩把**自己 argv 里读到的**档/并行度写进结果文件头（`tier=` / `jobs=`），所以判据判的是"runner 真的收到了什么"，不是"输出里出现了哪个词"。原始输出：`.dsh/evidence/t27-criteria-raw.txt`。

| 命令行 | `build.bat` 收到 | 假 runner 结果文件头 | rc |
|---|---|---|---|
| `--tier full` | `args:`（一个参数都没有） | `tier=full` / `argv=--tier` / `argv=full` | 0 |
| `-j 2` | `args:` | `jobs=2` / `argv=-j` / `argv=2` | 0 |
| `-DMMDM_PORTABLE_BUILD=ON` | `args:-DMMDM_PORTABLE_BUILD=ON`（`=` 原样保住） | `tier=fast`，argv 里没有那个 `-D…` | 0 |
| （不带参数） | `args:` | `tier=fast`，stdout 里 build 行在 runner 行之前 | 0 |
| `--tier full -DMMDM_PORTABLE_BUILD=ON` | （没跑） | （没跑） | 6 |
| `--help` | （没跑） | （没跑） | 0 |

用例：`Ran 12 tests … OK`（模块内 7 → 12，+5 条都是判据模块自己的：tier / jobs / build 参数 / 混用 / 无参数 / help 里的新增那几条）。

### 反证：把分流去掉（恢复 `%*` 全给 build.bat）⇒ 判据红，红的样子就是那条 CMake 错误

做法：`git checkout master -- tools/test.bat`（原样）→ 跑判据 → 跑真树上的事故命令 → `git checkout HEAD -- tools/test.bat` 还原。原始输出 `.dsh/evidence/t27-counter-proof-tests.log` / `t27-counter-proof-real-accident.log`。

```text
[1] 判据（原样脚本）：Ran 12 tests … FAILED (failures=5)
  FAIL test_the_tier_switch_reaches_the_runner_and_not_the_build
       AssertionError: 2 != 0 : … CMake Error: Unknown argument --tier
       [FAIL] build failed (rc=2), tests were not run
  FAIL test_the_jobs_switch_reaches_the_runner_and_not_the_build … CMake Error: Unknown argument -j
  FAIL test_a_build_argument_still_reaches_the_build_and_not_the_runner（build 的参数也被转给了 runner）
  FAIL test_runner_and_build_arguments_in_one_line_are_refused_by_name（rc 2 != 6）
  FAIL test_help_prints_the_usage_without_building_or_running（--help 被转给 build，build 与 runner 都跑了）

[2] 真树上的事故命令（原样脚本，MMDM_BUILD_DIR 指一次性目录，避免碰已有构建目录）
$ MMDM_QT_ROOT=… MMDM_BUILD_DIR=… cmd //c "tools\test.bat --tier full"
[INFO] configure D:\…\wt\t-27 -> D:\…\evidence\t27-accident-build
CMake Warning: Ignoring extra path from command line: "full"
CMake Error: Unknown argument --tier
CMake Error: Run 'cmake --help' for all supported options.
[FAIL] cmake configure failed (rc=1); no build was attempted
[FAIL] build failed (rc=2), tests were not run
accident rc=2

[3] 还原脚本后：Ran 12 tests … OK
```

### 计数账

* 判据模块 `tests/test_tools_test_bat.py`：7 → 12 条（+5）；其中原来那条 `test_the_tier_switch…` 是**空判据**（假 build.bat 忽略参数 ⇒ 原样脚本下它也是绿的）本轮改成真判据（假 build.bat 像 cmake 一样拒 runner 参数 + 记录参数），所以"新增条数"（+5）小于"改动条数"。
* 快档用例数（`--tier fast --list`）：`master` 1590 条 / 112 个模块 → 本分支 **1595 条 / 112 个模块**（+5）。
* 全量档用例数（`--tier full --list`）：`master` 1652 条 / 115 个模块 → 本分支 **1657 条 / 115 个模块**（+5）。
* `src/**` 一个字节没动（`git diff --stat master…impl/27-one-entry-reaches-full` 只有 `tools/test.bat`、`tests/test_tools_test_bat.py` 两处 + 本票面）。

### 快档那一跑（`-j 2`，便携构建产物在位，原始输出 `.dsh/evidence/t27-fast-j2.log`）

```text
[INFO] tier=fast jobs=2 pattern=test_*.py 耗时=433.7s
[RESULT] 通过 1595，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 62 条（怎么跑到：… --tier full）；异配置 0 条
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-27\build\test-results\20261001T231536Z-fast-j2.txt
[OK] tests
FAST_RC=0
```

（同一份结果文件的副本：`.dsh/evidence/t27-20261001T231536Z-fast-j2.txt`。）

* 命令：`cmd //c "tools\test.bat" -j 2`（`MMDM_QT_ROOT` 给到）。`jobs=2` 就是"`-j 2` **真的**到了 runner"的现场证据（默认是 `min(cpu_count, 8)`）。
* ★ 老实记一笔：**第一次**跑（`.dsh/evidence/t27-fast-j2-first-try-13-skips.log`）是 `跳过 13`，13 条全是"便携构建的产物不在"（这棵新工作树没有 `build\portable-build`，结果行自己给了取回命令）——照它给的取回命令跑了 `cmd //c "tools\pack.bat" --build-only`（`.dsh/evidence/t27-portable-build.log`，rc=0）之后就是上面的 `跳过 0`。这不是本票引入的 skip（主树本来就有那份产物），也不是"包产物那几条被跳过才变绿"。

### 全量档那一跑（本轮**只跑一次**，就是文档那条命令；原始输出 `.dsh/evidence/t27-full-j2.log`）

```text
[INFO] tier=full jobs=2 pattern=test_*.py 耗时=770.9s
[RESULT] 通过 1657，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 0 条（怎么跑到：… --tier full）；异配置 0 条
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-27\build\test-results\20261001T232931Z-full-j2.txt
[OK] tests
FULL_RC=0
```

（副本：`.dsh/evidence/t27-20261001T232931Z-full-j2.txt`。）

* 命令：`cmd //c "tools\test.bat" --tier full -j 2` —— 前缀**逐字**就是 `docs/build/qt-gui.md` 第 31 行那条（`cmd //c "tools\test.bat" --tier full`），`-j 2` 是本轮纪律要求的显式并行度。
* `build\test-results\` 下本轮只有**一份** `-full-j2` 结果文件（上面那份）——"全量档一次"没打折扣。
* 两档都 `跳过 0` ⇒ 0-skip 基线（全量档也成立）没动。

### 文档对齐（`docs/build/qt-gui.md` 第 31 行）

* 那行**没改**：分流之后它已经就是"实际可用"的形状 —— 全量档那一跑的前缀逐字就是它。证据：`git diff --stat master..impl/27-one-entry-reaches-full -- docs/` 输出为空（`docs/**` 本轮一字未动）。

### 没做成的 / 边界（照实写）

* **混用不逐参数分流，而是 rc=6 拒绝**：实测 cmd 在 `=` 处分词、引号也救不了 ⇒ 任何"按参数重建"的分流都会把 `-DNAME=VALUE` 拆成两个参数（长成"cmake 不认识这个参数"的样子）。宁可**响亮拒绝**（rc=6 + 点名两条命令），也不静默改写参数。要同时给两类参数时：先 `tools\build.bat -D…`、再 `tools\test.bat --tier full`（各自一次）。
* 合并写法不在分流规则里：`--tier=full` / `-j2` 会落到 build.bat 那侧（cmake 报未知参数）。两种写法（两个 token）都写进了 rem 与 `--help` 面。
* 本轮实测 `770.9s`（全量档）与 `433.7s`（快档）都带"这一台机器 + 便携产物在位 + `-j 2`"的前提，**只进票面不进 docs**。
* `-h` / `--help` / `/?` 打的是**本入口**的规则；runner 自己的参数面仍由 runner 讲（`"%PY%" tests\run_all.py --help`）。

