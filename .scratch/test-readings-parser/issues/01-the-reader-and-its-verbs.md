# 01: 测试读数的解析器（库 + CLI + 壳 + 自检档判据）

**What to build:** `tools/test_readings.py` —— 只读的读数解析器（单文件、只用标准库），把一趟结果文件的机读孪生（`.jsonl`）**与人读那份（`.txt`）**读成「可 grep、自带身份、有界」的几段输出。需求书在 `../spec.md`（正文原样保留，含七个动词、四条输出硬要求、四条边界）。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## 要交的东西

1. **库**（可 import，名字要稳；与 `tools/check_portable*.py` 同形）：
   - `load_run(path)` —— 吃 `.jsonl` **或** `.txt`（老证据、别人贴的证据常常只有 `.txt`）→ 一份规范化读数：`header` / `runs` / `stages` / `modules` / `blocks` / `perfs` / `cases`，外加 `unknown_kinds`（**报出来并保留**，不许静默丢）与 `format_version`（今天没有这一格 ⇒ 如实说没有）。
   - `verdict(readings)` —— 一行身份 + 一行计数（形状照需求书 §二.1）；**身份那几格能从文件里拿到的就从文件里拿，拿不到的按下面的规矩拿**。
   - `compare(a, b)` —— 结构化差异；忽略哪些字段**由 `header.compare` 那份契约决定**，不让用户选；相同的折叠成计数；只在一趟里存在的 case 单独一类。
2. **身份那几格（这条最值钱）**：树与 exe 从 `header.exe` 与结果文件路径读；**commit 与「脏不脏」只读地问那棵树自己的 git**（`git -C <tree> rev-parse --short HEAD`、`git status --porcelain`），**问不到就如实说问不到**（不许猜、不许把当下这台机器的 HEAD 当成那份读数那棵树的 HEAD），这一路**只读、不写、不改任何东西**。
3. **CLI**（`main()`，子命令与需求书 §二 一一对应）：`verdict` / `failures` / `modules` / `not-run` / `compare A B` / `timing` / `latest` / `find`；出口 `--limit` / `--all` / `--json` / `--md`；`--tail` 才去展开一块的现场。**退出码**：0 全绿 / 1 有非通过 / 2 用法错。
4. **mise 壳**：`mise.toml` 里 `[tasks.readings]`（薄壳、参数透传；照 `[tasks.portable-build]` / `[tasks.pack]` 的形状）。
5. **自检档判据** `tests/test_readings_report.py`（它判的是**读数机器**）：正控 + 反证成对；夹具**归它自己**（放它自己拥有的小目录，别塞 `src/fixtures`），至少覆盖真形状的这几样：**0 例 + `rc=1` 的块**、**被截断的文件**、**未知 `kind`**、**只有 `.txt` 的老证据**、**两趟之间该被忽略与不该被忽略的字段**。登记：`tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 加一行（**理由非空**）+ 模块源码里那句 `SELF-TEST-MODULE:` 标记（那两样是**双向**判的）。
6. **一行文档**：`docs/agents/test-disciplines.md` 里指一下这个工具（让下一个 agent 找得到它）。

## 边界（照做）

- **只读**：不改结果文件、不触发跑测试、**不重算** pass/fail（从记录里读，别自己判）。
- **不碰 `mise run test` 的契约**（需求书 §五）：解析器是读者，不进写入路径，也不让跑档位依赖它。
- **永不裁定 `flaky`**：只给形状事实（`rc` / `cases` / 两路输出在不在 / 同时有没有别人在跑），裁定留给人。
- **容忍未知**：未知 `kind` / 未知字段**报出来并保留**。**不许假定头里有哪些键**（`load = …` 那一格已经被删掉了）。
- **默认输出有界**（十几行以内）；**身份字段永不截断**；一段输出**第一行永远是身份**（`#run_id tier tree@commit exe`）。
- 词汇与 runner 一致（passed/failed/errored/skipped/unknown，顺序固定）；`--json` 与 `--md` 两个出口都要。
- 代码字符串字面量英文；注释/docstring 不做要求；**`tests/test_*.py` 里不许取时间**（本仓口径：时钟 / `sleep` / 把时长交给超时参数都不许），新增判据自己也要守。

## 验收（做完再 commit）

1. `mise run build` rc=0。
2. `mise run test --no-build --pattern test_readings_report` rc=0 —— 贴 `[RESULT]` 与结果文件路径。
3. **拿真读数自证**（**只读**主检出里别人那棵树的现场：`D:/Koracan/source/cpp/mikumikudream/build/test-results/*`）：把每个子命令的**原始输出**贴回来，至少要有 —— ①一份全绿快档的 `verdict`（含第一行身份，树 / commit / 脏不脏 / exe 都点出来）；②一份**有红**的 `failures`（`reason` 那行要看得见）；③一次**真 `compare`**（拿 `20261016T141325Z-fast-j8` 与 `20261016T141656Z-self-test-j8` 这种不同档的对比，或同一档两趟）；④一份**只有 `.txt`** 的老证据（`20261008T*.txt` 里挑一份）上的 `verdict`。
4. 反证（红 → 绿，贴原始输出）：把夹具弄坏一处（例如让未知 `kind` 静默丢掉、或把 `compare` 的忽略契约拆掉）⇒ 判据红并点名。
5. `git status` clean；一票一 commit，前缀 `readings:`；报回 branch + commit sha。

## 与别的票的边界（同机并行）

- 「判据不读负载」那一族正在改 `tests/run_all*.py`。你在 `tests/run_all_collect.py` 里**只许动 `SELF_TEST_ONLY` 那一行**（登记你自己的模块），别顺手重构、别动别的表。
- **机器纪律**：只用窄 `--pattern` 跑；别跑整档（快档 / 全量档 / 自检档都算整档，令牌归 tech lead）；别跑 `mise run bench`；**主检出只读**（读它的结果文件可以，改一个字都不行）。
- 你那棵树里没有 `build/test-results/`（那是各 checkout 自己的）⇒ 真读数请**只读**主检出的。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `0ad549f5`（开工先 rebase 到当时 main `8a6c8c89`，无冲突后快进；原分支尖 `7f62b5c4`）。工作树 `../mmdm-wt-readings-01` 退休。（**一笔后续修复在飞**：见下面「一处不一致」。）

- **我独立复核的**：①`tools/test_readings.py` 里 **0 处写操作**（`open(…, "w")` / `os.replace` / `shutil` / `mkdir` / `unlink` 都没有）—— 只读是真做出来的；②`tests/test_readings_report.py` 里 **0 处**时钟 / `sleep` / 时长；③在 landed 的 main 上 `mise run test --no-build --pattern test_readings_report` = `passed 24, failed 0`（`build/test-results/20261016T150610Z-pattern-j8.txt`）；④**我自己拿真读数用它**（这张票的目的就在这）：`verdict` 在那一趟「44 unknown」的读数上报 `not green` 并点名 `unknown=44`（没有把它读成 fail）；`failures` 在它上面如实说 `failures: none` 且把 44 条未判定单独指出来；`compare` 在我两趟快档之间把 2772 条折叠成 identical；身份那一行（`#<run_id> <tier> <tree>@<commit> <exe> (dirty=…, branch=…)`）跟着每段输出走。
- **我拍的（它问的四件）**：
  1. **commit 的时点**：保留现状 + 那行 note（今天文件里没有 `head` / `dirty` 格 ⇒ 只能问那棵树**现在**的 HEAD）；**不**改成「拒绝报 commit」（那会丢掉唯一能回答「这份读数属于哪棵树」的那一格）。真正的修法在票 02 的写入端字段 —— 已在那张票面上记一句：那两格落地之后，解析器这条 note 必须消失。
  2. **契约没点到的行**（`[PERF]` / `[STAGE]` 的耗时）：**只进「outside the contract」那一节**，报告但不折进等价判词。
  3. **默认宽度**（`failures` 6 项 / 其余 10 项 / ≤15 行）：**认**；不加 `--scope`（还没有人需要它）。`not-run` 把 `collected` / `not-run` 两句整行印出来是可以的（那两句就是「没跑什么」）。
  4. **工作树并行期间 `dirty=yes` 会常见**：**认** —— 形状事实，不参与任何判决，留在身份行里让人看得见。
- **一处不一致（已退回它做一笔后续）**：我拿两趟**只差 `[PERF]` 提示行**的快档读数对比时，`changed:` 里出现 `perf record count : 5 -> 18` 且 `value: different`，而 PERF 各行本身又被放在「outside the contract」里 —— 一个**提示**把一次比较判成了「不同」。裁定：等价判词只讲**证据**（用例判决、模块/阶段记录、未跑集合、stage rc）；提示行只进 outside 那一节（或单列一行 `hints:`），不许进 `changed:`、不许把 `value` 变成 different。
- **一处我记下的偏差（不改，留报）**：`tools/test_readings.py` **1933 行**，而本仓一直在把长文件往 ≤1500 行推（`.scratch/splitting-long-files/`）。这一份是**刻意的单文件**（需求书 §四 写的、用户认过的落点）⇒ 收下，但记在这里；用户要拆另开票。（`tests/test_readings_report.py` 876 行，在阈值内。）

### 那一处一致性修正（后续一笔，已收）

**`9a376574`**（`readings/01` 的第二笔，rebase 到 `11047d18` 后快进）：`[PERF]` 的**条数**也按契约归类（进「契约外」那一类），并在输出里单列一行 `hints:`；逐行明细照旧留在契约外那一节，只是不再折进 `value`。判据 +1 条（25 条）。

- **我在 landed 的 main 上自己核过**：`mise run test --no-build --pattern test_readings_report` = `passed 25, failed 0`（`build/test-results/20261016T151523Z-pattern-j8.txt`）；并且**用我那一对真读数**复跑：

```
value: equivalent (2772 case(s) identical and folded; 0 case(s) only in a; 0 only in b)
hints: [PERF] records 5 -> 18 (the runner calls a perf row a hint, not a verdict: it is reported below and takes no part in the value)
outside the contract (17 difference(s), reported and not folded into the value): PERF block x1, PERF cases x5, PERF elapsed x5, PERF module x5, PERF record count x1
```

⇒ 当初那句 `value: different` 是我用出来的那处不一致，现在两趟只差提示行的读数读成 **equivalent**，而真不一样的（跨档、用例集有 churn）照旧 `value: different` rc=1。
