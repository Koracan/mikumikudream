# 02: 前提是硬的，身份是软的

**What to build:** 一次 bench 跑**缺机器前提就拒绝跑**（具名、非零退出码、不出读数）；待测项自己缺身份声明时，那条读数**进文件但标 invalid**。于是"缺前提的读数"与"没跑"长得不一样，谁都不许把前者当回归依据。

**Blocked by:** 01

**Status:** done（2026-10-11，分支 bench/02-premises-are-enforced：`05e3e3f`；已合进 main（merge `5a5e1cc`））

- [x] 逐条缺一项（平台 / 核数 / 频率与电源策略 / 醒着 / `load=` / exe 的 sha）⇒ 拒绝，拒绝文本点名缺的是哪一项、该给什么。
- [x] 缺待测项身份（哪一份预览、世界从哪一帧起、逐字命令行）⇒ 那条读数带 invalid 与**为什么**，同一跑里其余读数照出。
- [x] 反证：喂一份缺前提的跑（必须拒绝）、把身份字段摘掉（那条必须标无效）、一份完整跑与一条 invalid 读数在文件里读得出来是两回事。
- [x] 判据只读外部行为（退出码、拒绝文本、结果文件的行与字段）。

## 落地形状（`05e3e3f`，6 文件 +747/−126）

* **机器前提是硬的**：`premises.collect(exe)` 改成逐格 `{key, value, ok, need}`（`platform` / `cpu-model`（信息格）/ `cpu-count` / `cpu-frequency` / `power-policy` / `machine-awake` / `load` / `exe` / `exe-sha256` / `window-exe` / `window-exe-sha256`）；**任一一格量不出来 ⇒ 在第一条待测项之前拒绝跑**，逐格一句 `[FAIL]`（点名哪一格 + 该给什么），退出码 10（由入口原样转交），**不测任何东西、不写结果文件**。
* **身份是软的**：待测项交回的四格 `command` / `preview` / `world_frame` / `start_frame` 必须**存在且非空**；缺一格 ⇒ 那条读数**仍进文件**（`status=measured`、`invalid=missing-premise: …` 点名缺哪一格与拿到什么），同一跑其余照出，退出码 12；`[RUN] measured=` 只数**可用**的读数。runner **不解析**这几格的值（"两条臂"那种复合字符串是合法绿形状 —— 票 04 正好用它）。
* **`invalid=` 折成一行**（换行折成 ` | `、压空白、400 字符上限并指向转录）：`[ITEM]` 行**红了也永远是一行**；完整 traceback 由子进程写 stderr、`[TRANSCRIPT]` 逐行带上。新增判据 `test_a_run_whose_item_blew_up_is_still_read_one_row_per_item`（夹具项抛多行异常）证明红的那一跑仍是一行一条。
* **名字对不上那一处按裁决收掉**：`--mmdm` 缺省不动（`build/mmdm.exe`），另记 `window-exe` / `window-exe-sha256`（来源仍是 `test_13_gui_shell.gui_environment()`，认 `$MMDM_GUI_EXE`）**并且这两格也卡门**；每条 `[ITEM]` 行多了 `guest-exe=`（这条读数**是哪一份二进制**量出来的），窗口那一族声明它。
* 结果文件形状：`[ITEM]` 行中间插入 `guest-exe=`、新增 `[IDENTITY]` 行族（command / preview / world_frame / start_frame，缺的写 `-`）。
* 自检模块：既有 14 条一条没放松，**新增 11 条**（每格前提逐格反证 + 身份逐格反证 + 空白即缺 + 红跑一行一条 + 完整跑 vs 一条 invalid 是两回事）。

## 复核（tech lead 独立做，main = `5a5e1cc` 合入时）

| 检查 | 结果 |
|---|---|
| 分支状态 | `bench/02-premises-are-enforced` = `05e3e3f`，工作树干净；只动它那 6 个文件，`registry.py` 没动，产品源码 / `.scratch/` / 别的工作树都没碰 |
| 缺前提 ⇒ 拒绝（我自己跑的） | `MMDM_TEST_LOAD= mise run bench --no-build` ⇒ **RC=10**，判词点名 `load` 并说清该给什么，且打印 `nothing was measured and no result file was written`；`build/bench-results` 里的文件数 before=4 / after=4（**没有新文件**） |
| 绿跑（我自己跑的） | 7 条待测项 `7 measured, 0 void, 0 invalid`，RC=0；每行一条 `[ITEM]` + 一条 `[IDENTITY]`；文件头有 `load` / `exe` / `exe-sha256` / `window-exe` / `window-exe-sha256` / `premises = complete` |
| 反证 | 实现子代理：逐格 10 格坏一格的判据（rc=10 + 点名格子 + 零结果文件；"一条待测项都不起"）+ 真待测项摘掉 `preview` ⇒ rc=12 且那条 `status=measured invalid=missing-premise`；**先红**（新判据 + 4 个实现文件 stash 掉 ⇒ 自检档 `passed 216 / failed 21 / errored 4`，缺 `load=` 那一跑当时还是 rc=0）→ **转绿** `242/0` |
| 档位 | 它的工作树：自检档 242/0；快档 2365/0（它的分支还没合 03/04/05 的切分） |

## 登记（本票的偏差与坑）

* **门在 runner 里 ⇒ 不带 `--no-build` 的 `mise run bench` 会先付一次构建再被拒**（前提只有一份实现，而 sha 那一格构建前不存在）—— 已写进入口 docstring，收下。
* **`guest-exe` 是可选格**（不声明写 `-`）—— 这是为了不把当时正在写待测项的 03/04/05 判成 invalid 的**过渡决定**。它们落地之后，六条读数的 `guest-exe` 全是 `-`（只有票 01 那两条声明了）⇒ 我在集成时用**一个提交 `0ecad24`** 给三个模块各自补上 `"guest_exe": os.path.abspath(gui_environment().exe)`（来源仍是同一份实现），现在 7 条读数**每条都点名它来自 `build/mmdm_gui.exe`**。结果文件形状因此变过一次（`[ITEM]` 多 `guest-exe=`、新增 `[IDENTITY]` 行族、`[RUN] measured=` 只数可用读数）—— 票 03 那份旧的反证夹具按旧行形状读就会读不动，这条已记录。
* **一条抛异常的条目 `readings=0` 是既定形状**（它在行里有 `start_ms/end_ms/elapsed`，转录块里有完整 traceback）：让"崩之前量到的数"进文件要改 `子进程 → 父进程` 的协议，而三张票正在写条目 ⇒ 选择**写清**而不是改，收下。
* **`git stash` 是仓库级的**（并行工作树同时 stash 时踩到）：本票控制臂的 `git stash pop` 报 `could not restore untracked files from stash`，把 `docs/adr/0002-absorb-saba-source.md` 留成 `UU`（内容不是它的）；它只还原了那一个路径。**我随后审计了全部 10 棵工作树**：除 `bench-06`（自己那两份在改）与既有的 `clock-01`（别人的 C++ 改动）以外全干净，`git stash list` 只剩 2026-09-28 那条旧条目，`60adf7c..main` 没有任何提交碰过那个 ADR 路径 ⇒ **没有污染任何分支**。教训登记：并行工作树里**不许用 `git stash` 做控制臂**。
* **bench 没有窗口冷启预算这一格**（一跑起 4 台窗口进程，`WINDOW_COLD_START_BUDGETS` 只管 `tests/`）—— 已知缺口（争用侧按 ADR-0037 推迟），本票未动 `tests/run_all_collect.py`。
