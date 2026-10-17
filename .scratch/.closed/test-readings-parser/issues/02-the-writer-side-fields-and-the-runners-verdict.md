# 02: 写入端那四件字段 + runner 收尾印 verdict（后置，未派）

**What to build:** 需求书 `../spec.md` §一 的四件（**提案**，解析器造不出来）：

1. `header` 从散文变结构化：`run_id / checkout / branch / head / dirty / exe_sha256 / exe_mtime / stale(bool) / cpu_count`。
2. `module` 记录补 `passed / failed / errored / skipped / unknown / elapsed`（今天只有 cases/blocks/冷启/status ⇒ 想知道「哪个模块红了几条」得自己 join 三千多条 case）。
3. `block` 记录补现场：`log_path`（或尾巴几百字节的 `tail`）。
4. `header.compare` 结构化（它是「怎么比两趟」的中心定义）。

**外加**（同一票，因为都是「一处来源」）：runner 收尾时调解析器印 `verdict`（2–6 行）—— 这正是 `§四` 表里那一行，也是唯一让跑档位依赖解析器的地方，所以它与上面四件**同一票、同一棵树**。

**Blocked by:** 01（先把解析器的库与 CLI 做出来）+ 「判据不读负载」那一族的 runner 票（01/02/03）落地 —— 它们正在改同一个写入端。

**Status:** landed —— 两笔：`readings:` 票本体（写入端那四件 + 收尾印 verdict）+ 本收账（它要写落地 sha，所以 genuinely 分开）；rebase 到当时 main `2697fecf`。本票末尾的「落地」一节是 agent 自记的收账 + 待 lead 拍的三件。

**候选（可能同票、可能要另立）**：一条 ADR 把读数的词汇（run / tier / block / case / 未跑 / 形状事实）钉下来，并更新 `docs/adr/summary.md`。需求书 §七 说「读数格式算架构决定」。

**验收（草稿，派的时候按当时的主干收紧）**：写端四件各有一条会红的反证（拿坏字段喂解析器 / 喂判据）；`tests/test_run_all_result_file.py` 与 `tests/test_readings_report.py` 两向对账；快档 + 自检档各一趟 0/0/0；`docs/agents/test-disciplines.md` 那一行跟着更新。

## 消费者（后加的，来自解析器那一族）

`tools/test_readings.py`（票 readings/01 已落地）现在只能问**那份读数那棵树今天**的 HEAD，并在 `verdict` 里带一行 note 明说这件事 —— 因为文件里没有 `head` / `dirty` 格。**这两格落地之后，解析器那条 note 必须消失**（读数自带身份，不让读的人去猜时点）。这就是本票第 1 条那两格的第一个具体消费者。

---

## 落地（agent 自记，2026-10-17）

**Status: landed** —— 票本体那一笔（`readings:` 写入端那四件字段 + runner 收尾印 verdict）+ 本收账这一笔
（它要写落地 sha，所以 genuinely 分开）。工作树 `../mmdm-wt-readings-02`（已 rebase 到当时 main `2697fecf`）。

### 一、四件字段各自落成什么（+ 谁在读它）

| §一 | 落地 | 写在哪 | 读它的那一侧 |
|---|---|---|---|
| 1 头部身份 | 九格：`run_id / checkout / branch / head / dirty / exe_sha256 / exe_mtime / cpu_count / stale_binary`（**量得到才写**，量不到就缺席 —— 缺键是事实，编一个值不是） | `tests/run_all_report.py` 的 `identity_cells()`（正常那一趟与短路那一趟**同一份实现**） | `tools/test_readings_identity.identify()` **优先文件**；`identity_line()` 把那几格印在第一行（`exe-sha256= / cpus= / stale=` 只在文件真记着时才印，老读数那一行逐字不变） |
| 2 模块账 | module 记录 + 六格 `passed/failed/errored/skipped/unknown/elapsed`（耗时 = 它那几块的**累计**：块并发，模块耗时不是一段时间） | `tests/run_all_report.py` 的 `module_scoreboard()`（与逐条 [CASE] 行**同一份账**） | `tools/test_readings_verbs` 的 `modules`（记录在场就以它为准，并说清是哪种账）+ `account.module_count_mismatches()`（两份账不一样时点名，形状事实） |
| 3 块的现场 | block 记录：`transcript`（= 提案里的 `log_path`，**load/02 已落地**）+ 新的一格 `log_tail`（那块自己转录的尾巴，≤12 行 / ≤600 字，写入端当场读；人读那份旁边照旧挂着整块转录） | `tests/run_all_collect.py`（`BLOCK_LOG_TAIL_*`）+ `tests/run_all_report.py`（`block_log_tail`） | `failures --tail`：机读那份也答得出「红的那块最后说了什么」 |
| 4 `header.compare` | 一行 JSON（`COMPARE_CONTRACT`：`ignore.{header,elapsed,block_rows,skip_census_lines,ran_lines}` + `equivalent{how,order}` + `note`），人话那一句**由同一份声明渲染**（`compare_note`） | `tests/run_all_collect.py`（`COMPARE_CELL / COMPARE_NOTE`） | `tools/test_readings_compare`：JSON 优先、老读数那一整句原样照读；**不认识的键报出来并保留**；两种渲染映射到**同一条契约**（`compare_signature`），一份老读数与一份新读数照样可比 |
| 外加：收尾印 verdict | `print_verdict()`（**唯一**一处调用）：跑完把**这一跑自己报下的那一份读数**（按它的运行号 `run_id` 认：恰好一份才念，零份 / 多份都只印一句如实的话）交给 `tools/test_readings.py` 念，印它给的身份 + 计数 + ≤4 条 note（多了折成一句并指路 `mise run readings -- verdict`） | `mise-tasks/test.py` | 判据 `TheEntryPointPrintsTheVerdictTheReaderGaveTest`：印出来的那几行与 `verdict_lines(load_run(<同一份文件>))` **逐字相同**，而入口自己的码一个也不变 |

### 二、提案里没有照字面落的那几处（各带证据）

1. **`stale(bool)` 改名 `stale_binary`（`yes`/`no`）**：`stale` 那一格**已经**是散文判词，且被两个不在本票 Own 里的判据锚着 —— `tests/test_run_all_stale_guard.py` 读 `stale = ` 那一行并断言它含 "are not newer than it" / "build graph" / "conservative" 等句子；`tests/test_run_all_result_file.py` 的 `HEADER_KEYS` 也要这一格在。改名就是顺手改那一族判据。散文那格照旧，布尔另起一格。
2. **`exe_mtime` 不是第二份事实**：人读那格 `exe-mtime` 是给人看的本地时刻，新格是**同一个时刻**的纪元秒（同一次 `os.path.getmtime` 喂两格）。它让身份在 `--json` 里机器可比。
3. **`cpu_count` 我判它该记**：一台机器几核**只有写的时候**问得到（树与机器都可能不在），而记它是**纯事实**、不是负载声明（`load` 那一格退场是对的：没有判据读它，也不该有谁为它回答什么）。它在身份行里以 `cpus=N` 出现。
4. **模块的 `elapsed` 只进机读那份的记录**：人读那份的 `[MODULE]` 行**不能**带 `elapsed=` —— `tests/test_run_all_blocks.py` 有一条显式的反向判据（"the module row must not carry an elapsed any more"），而那一行还被 `test_run_all_cold_start_budget.py` 按行尾锚着。
5. **模块耗时没有写进 `header.compare` 的 `elapsed` 从句**：写进去就是声明「另一条契约」——`comparable` 要求两份带**同一条**契约，一份老读数与一份新读数从此比不了。代价：模块耗时的差异落在 compare 的「契约外」那一类（**报出来、不折进等价判词**）。**这一处要不要改由 lead 拍**（改了就要接受跨年代不可比）。

### 三、我**越界**改了一处（请 lead 追认或退回）

`tests/run_all.py` **六行**（Own 名单里没有它，但头部那几格只能在 `whole_run()` 那两处装配）：
`build_header(...)` 多两个关键字参数（`run_id=run_id_of(path)`、`stale_binary=bool(stale)`）+ 短路那一趟（打包前置阶段失败）也写上身份那几格（同一份实现）+ `short_circuit()` 多一个 `stale` 参数。

- **为什么非在那里**：`run_id` 必须取自**真的写了那个文件**的那个路径（在 `build_header` 里另算一遍要再取一次 UTC 戳，跨过一秒就是另一趟的名字）；`stale` 布尔只有 `whole_run()` 手上才有。
- **不退的代价**：短路写下的那份读数仍然没有身份（读者仍要挂那句「这是那棵树今天的 git」），而 `stale(bool)` 只能整个拒掉。

### 四、我自己跑过的（全是窄跑，没跑整档）

- `mise run build` rc=0。
- `mise run test --no-build --pattern 'test_run_all_result_file|test_readings_report'` = **102 passed / 0 failed**（`build/test-results/20261017T000606Z-pattern-j8.txt`）。
- **纪律要求的那一整族假仓库**（动过 runner 任一份就得跑）：`--pattern 'test_run_all_*|test_tools_mise_test|test_tools_mise_clean|test_140_the_criteria_take_no_time|test_scratch_files_have_one_root|test_sha256_guard_runs_in_self_test|test_readings_report|test_run_all_result_file'` = **378 passed / 0 failed / 0 skipped / 0 unknown**（`build/test-results/20261017T002143Z-pattern-j8.txt`）。
- **headline 读数**（同一份文件，只读它自己）：

```
$ mise run readings -- verdict build/test-results/20261017T002143Z-pattern-j8.txt
#20261017T002143Z-pattern-j8 pattern ...\mmdm-wt-readings-02@bd69b9b5 ...\build\mmdm.exe (dirty=no, branch=readings/02, exe-sha256=fcb09ec9…, cpus=14, stale=no)
counts: cases=378 passed=378 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

身份**从文件里**读出来（那几格是**写的时候**记的；`head` 那一格记的是**那一刻**那棵树的 HEAD —— 收账这一笔落在它之后，所以那个 sha 不是分支尖，而这正是那几格的用处：读数说的是**当时**，不是现在），**一句猜的注脚都没有**。

- **反证（十处注入，逐条先红后绿）**：`dirty` 恒 no / `stale_binary` 恒 no / 模块 `failed` 写死 0 / 块的 `log_tail` 写死 "-" / 比较契约加一个读者不认识的从句 / 身份不再优先文件 / 那句注脚恒不发 / 入口自己拼两行代替读者的答案 / 读者忘了「这份读数说它是谁」（见 §六）/ 收尾那一处「挑一份、不再数」（见 §六）。注入驱动在 `build/test-tmp/readings-02/driver.py`（`mise run clean` 会清掉）；每一条红都点名那一格（`dirty` / `failed` / `log_tail` / `ignore.group_by` / `head` / "not recorded in this file" / 身份行与计数行）。

### 五、待 lead 拍的三件（+ 一处顺手记下的偏差）

1. **ADR（§七、本票顶部的候选）**：它要钉的是**词汇与关系**，不是这一次的字段表 —— 至少要决定：`run / tier / stage / module / block / case / 未跑 / 未判定` 这几个词各自的唯一含义；「一趟读数 = 一对孪生」；「头部是自由键值袋、身份那几格**量得到才写**」；「怎么比两趟」住 `header.compare` 且只有一处来源；「读者永远不进写入路径，唯一例外是跑档位收尾那**一次**调用」。要不要立、要不要与那一族（票 12 自己那条 ADR）合写，由 lead 拍。
2. **`exe_sha256` 在假仓库里缺席**：它只走 `tools/hashing.py`（唯一实现），而整跑的判据在假仓库里跑真的 runner、那种树里没有 `tools/` ⇒ 那一格**缺席**（不许抄第二份实现；`tools/check_sha256_implementations.py` 是别人的文件、不在本票 Own 里，所以不能登记豁免）。真树上它照旧记着。两条可走的路：给假仓库补一份 `tools/hashing.py`（改 `run_all_harness`，别人的文件），或登记一条豁免。
3. **`docs/agents/test-disciplines.md` 那一句我一个字没动**：它说读者「只读、不跑测试、不重算 pass/fail」—— 加了收尾那一次调用之后这句话**仍然成立**（收尾念的是**同一趟**的读数，不是第二个判决），所以按「只在它已经错了时才改」放过。若 lead 认为该补，建议就一句：跑档位收尾时入口会印这一份读数的 verdict（2~6 行），只此一处。
4. **一处偏差（不是本票，报上去）**：`tools/test_readings.py` 的 import 块**重复**了 —— 12 个 `from test_readings_*.py import (...)` 里有 6 个是第二遍（第二遍那几份还少几个名字）。本票只往第一遍里加新名字，没动那个重复块。

### 六、收尾那一句怎么认「这一跑写下的那一份读数」（本票第二笔，被 lead 那句「答案就是你刚落地的那一格身份」改出来的）

第一笔它靠**名字的差**（跑前 / 跑后各扫一次结果目录）认，于是**自检档**上认不出：那一档的判据自己就在同一个结果目录里起嵌套整跑、写下别的读数，它只能印 `no verdict printed: this run left 3 readings …`。改后的规则（**不看钟表、没有 mtime**）：

1. runner 收尾**自己**报它写下的那一份 —— `[FILE] <路径>` 那两行（人读那份在前），这一跑的 `run_id` 就是那个文件名主干；
2. 在结果目录里数一遍**自己记着这个 `run_id`** 的读数（用读者那一份实现 `test_readings.reading_id`：只读每份开头那一小段，有 `run_id` 那一格就用它、没有的老读数退回文件名）；
3. **恰好一份 ⇒ 念它**；**零份 / 多于一份 ⇒ 印一句如实的话，并说清它看到几份、都是谁**，一个字判决也不印。

于是「跑一趟档位收尾会印这一份读数的 verdict」在自检档上也是真的（`docs/agents/test-disciplines.md` 那一句现在可以无条件写）。为此入口把 runner 的输出**逐行原样转发**（`-u` + 一个按字节的 tee）：那一份读数只有 runner 自己报得准，而「跑的时候就看得到输出」和「stdout 原样、不重编码」都不许丢。

两条判据（都住 `TheEntryPointPrintsTheVerdictTheReaderGaveTest`）：①别人（另一个 `run_id`）在同一目录里也写了读数 ⇒ 这一跑照样只认自己那一份，而且**不**念别人的；②同一条 `run_id` 落在**两个名字**下（被复制过一份）⇒ 印 `no verdict printed: 2 reading(s) …` 并点名那两个名字，`printed_verdict == []`（一个字判决也不印）。

反证两处（同一驱动，先红后绿）：读者忘了「这份读数说它是谁」（只信文件名）⇒ ②红了（本该一个字也不印，却念了一份判决）；收尾那一处改成「挑一份、不再数」⇒ ②同样红了。两处都从副本还原后转绿。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上 `bfa7dc4a`（票本体）+ `c127bc92`（票面收账）。两笔的理由（收账要写落地 sha）**认**。

- **headline 我亲手验的**：在真读数上 `mise run readings -- verdict` 现在印 `#20261017T003142Z-pattern-j8 pattern …@c127bc92 …\build\mmdm.exe (dirty=no, branch=readings/02, exe-sha256=fcb09ec9…, cpus=14, stale=no)` —— **身份从文件里读出来**（commit / branch / dirty / exe-sha / cpus / stale 全是文件记的），**那句猜的注脚一个字都没有**。这正是票 01 说「这两格落地之后必须消失」的那一条。
- **四件字段的去向我全部认**：①`stale(bool)` **改名 `stale_binary`**（`stale` 已经是散文判词格、被 `test_run_all_stale_guard.py` 与 `HEADER_KEYS` 两处锚着 —— 同一个键两个意思就是头部不可读的开始）；②`exe_mtime` 只是同一时刻的机器写法，不是第二份事实；③`cpu_count` **保留**（它是**产出这份读数的机器的事实**，只有写的时候问得到 —— 不是本 feature 退休掉的那种「负载声明」）；④模块 `elapsed` **只进机读记录**、**故意不进 compare 契约**（写进契约 = 另立一条契约 ⇒ 一份老读数与一份新读数从此比不了：**一处契约**比多一个数字值钱）。
- **它把「`block.log_path` 其实 load/02 已落地（叫 `transcript`），真正缺的是那一小截 `log_tail`」查出来并只补缺的那件** —— 字段单子是**提案**，它照着代码核过才动手，这正是我要的。
- **越界的那六行 `tests/run_all.py`：追认**。理由决定性：`run_id` 必须取自**真的写了那个文件**的那个路径（另算一遍要再取一次 UTC 戳，跨一秒就是另一趟的名字），而 `stale` 布尔只有 `whole_run()` 手上才有。**在 Own 名单之外动文件并报上来**是正确做法。
- **`tools/test_readings.py` 的 import 块重复**：不是这一票的活，收进 `readings/03`。
- **它的诚实边界我记下**：没跑档位；短路那一趟带身份但无判据（已收进 `readings/03`）；自检档上入口认不出「这一跑自己的那一份读数」时印 `[INFO] no verdict printed: this run left 3 readings …` 而**不猜**（它明确拒了「取 mtime 最新」：同 checkout 另一趟被锁拒掉的一瞬会把**别人那一份**念成这一跑的）—— 这个拒绝是对的；`exe_sha256` 在假仓库里缺席（写入端不许抄第二份哈希实现），判据自己把前提开出来；`docs/agents/test-disciplines.md` 一字未动。
- **我拍的（它问的五件）**：①ADR **另立一条**（不与本 feature 的 ADR-0043 合写：那条讲负载属测量，这条讲读数词汇），**已开 `readings/03` 未派**；②四件字段按它的处置全部接受（见上）；③六行**追认**；④重复 import 收进 `readings/03`；⑤准则那一句**由我写**，等它的补一笔让那句话无条件成立之后再落纸。
- **补一笔（我已派回同一作者）**：入口用**这一跑自己的 `run_id`** 去找它写下的那一份读数 —— **恰好一份 ⇒ 印 verdict；0 份或不止一份 ⇒ 照旧印 `[INFO]` 并说出看到几份**，**永不猜、永不取最新**。这样那句要写进准则的话才无条件成立。
- **集成读数（我跑的）**：自检档 `383/0/0/0/0`（比 02 之前多 23 条 —— 它新加的 9 条结果文件判据 + 14 条读者判据）、快档 `2800/0/0/0/0`（同一份树；**这一趟入口自己印了 verdict 那两行**）；自检档那一趟印的是 `[INFO]`（它那三个嵌套读数），正是补一笔要做的形状。
## 我那道闸上翻出来的一条红：不是写入端的问题，是一条**没构造出来的前提**（lead 查的，已退回补一笔）

**现场**（`build/test-results/20261017T005016Z-self-test-j8.txt`，自检档 `passed 384, failed 1`）：
`test_readings_report.TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_a_legacy_reading_gets_the_note_and_the_block_still_matches` —— 入口印的是 `dirty=yes`，判据自己随后问出来的是 `dirty=no`，同一份假读数、同一棵树。

**根因**（我读代码定的）：这一条臂用的是**老读数**（文件里没有 `head`/`dirty` 那几格），于是身份走「问那棵树自己的 git」那条退路（`tools/test_readings_identity.py:111`），而 `tree_of_exe` 从假 exe 的路径往上找到的是**包着它的那个仓库 = 主检出**（假树住在 `<main>/build/test-tmp/…` 里，自己不是 git 仓库）。`dirty` 就是 `bool(git status --porcelain 的行)` —— **主检出里任何未跟踪或改过的行都算**，而它在**同一条用例的两个时刻**各读了一次。

**我量过的三件**：①单跑那个模块 `passed 51, failed 0`（主检出前后都是 0 行脏）；②随后一整趟自检档 **`passed 385, failed 0, errored 0, skipped 0, unknown 0`**，同一条绿；③那一趟我每**一秒**采一次主检出的 `git status --porcelain`，**一个非空样本都没有** —— 所以档位自己不会弄脏主检出，翻红那次是包着它的检出在我无法指认的某一瞬间脏了（我自己的工具或别的进程；是哪一件不重要）。

**结论**：这条臂的期望值**是包着它那个仓库的活状态** ⇒ 它的红绿取决于机器上还有谁在动 —— 正是这一族要治的病。周围的树干不干净**不是它的夹具构造出来的事实**，而它在一条用例里读了两次。

**已退回同一作者补一笔**：①**把前提构造出来** —— 让假树自己是 git 仓库（`git init` + 一次提交 + 一份 `build/` 的 `.gitignore`），退路问的就是**它**，脏不脏由夹具说了算；②**两条构造出来的反证**：故意把主检出弄脏（就地改一个被跟踪的文件、`cp` 还原）时它必须**照旧自洽（绿）**，而把**夹具自己那棵树**弄脏时它必须红并说出是哪一行；**改之前**第一条应当是红的（那就是「它读错了树」的证据）；③顺手：那格 `reason=` 现在印的是 `? ^^`（多行断言的**第一行**恰好是 difflib 标记）—— 让断言的第一行是一句人话。

**记一笔方法**：这条红我没当成「再跑一遍就好」。按这一族的规矩，一条**取决于外面在忙什么**的判据必须换成**构造出来的前提**；测出来的东西（单跑绿、整趟绿、采样全程 0 脏）只说明它**间歇**，不说明它**对**。
### 七、那一条臂的前提：怎么构造的、怎么反证的（补一笔，已落地）

**修法**（`tests/test_readings_report.py` 的 `entry_repo`）：那棵假树现在**是它自己**的 git 树 —— `git init` + 一个它自己的 commit + 真仓那两行忽略表（`build/`、`__pycache__/`），再留一个被 git 盯着的 `marker.txt` 让「脏」有东西可脏（与写入端那条判据同一套做法）。
那条臂因此钉三样：这棵假树**自己**的 `git status --porcelain` 是空的（红的时候把**是哪一行**印出来）、身份行里是**它自己的** commit、而且 `dirty=no`；另加一条臂（`dirty=True`）把同一棵假树弄脏 —— 同一棵树反过来答 `dirty=yes`、commit 还是它自己的。

**「它原来读错了树」的证据**（判据自己造的两棵树，两个时刻各在一个进程里 —— 正是那条臂的两个时刻：入口那一次子进程 / 判据自己这一次）：

```
时刻一（这台机器是干净的）
  plain（没有自己的仓库）  …\premise-demo\plain@82b63e34 … (dirty=no,  branch=readings/02)
  own（自己的 git 树）     …\premise-demo\own@cc24010   … (dirty=no,  branch=master)
时刻二（checkout 里多了一个没人跟踪的文件）
  plain（没有自己的仓库）  …\premise-demo\plain@82b63e34 … (dirty=yes, branch=readings/02)   <- 答案跟着这台机器变了
  own（自己的 git 树）     …\premise-demo\own@cc24010   … (dirty=no,  branch=master)       <- 一动不动
```

前一种就是修之前那条臂的假树（同一个问题两个答案 ⇒ 那条臂的 `assertEqual` 判的就是这两个）；后一种是修完之后：它答的是**它自己**那棵树（commit 与分支都不是外面那棵 checkout 的）。

**反证**（两处，都从副本 `cp` 还原后转绿）：①把夹具改成「自己脏」（改一个被它 git 盯着的文件）⇒ 那条臂当场红，信息以一句话开头并带上**是哪一行**脏的（`marker.txt`）；②把「自己的仓库」那一行从夹具里去掉（回到修之前的形状）⇒ 那条臂也红，而且红的信息说的是这棵假树**不干净**（外面那棵 checkout 的改动被算到了它头上）—— 这两条正是「前提没构造出来」这个病的两个症状。

**没做成的**：想**再演一次** lead 那次间歇红（让 checkout 在一趟里时脏时净，赌它两个时刻跨过去）—— 我试了，没成，也不打算硬凑：那两个时刻之间的窗口只有毫秒级（入口读 git 到判据读 git），撞上的概率很低，这正是它**间歇**的原因。改用上面那种**确定性**的两个时刻（我自己决定何时让机器变），同样的两行，一个被机器牵着走、一个不牵 —— 这就是那条红的机制，只是不需要运气。

**顺手**：`assert_prints_the_readers_answer` 那两处比较从 `assertEqual(列表)` 改成以一句话开头的断言信息 —— 以前结果文件里 `reason=` 那一格读到的是 difflib 的 `?          ^^`。
## 补一笔 landed（前提按构造开出来）+ 一处**我拍错了、作者纠正了我**（lead 收账，2026-10-17 凌晨）

**Status: landed** —— main 上 `0f2507eb`。

- **我拍错的那一处，值得记下来**：我让它做的那条反证是「**让外面那棵 checkout 稳定地脏着**，判据必须照旧自洽（绿）」，并断言「**改之前**这一条应当红」。它先量了再动代码：修之前、就地改一个被跟踪的文档让 checkout 稳定地脏 ⇒ **`passed 51, failed 0`（绿）** —— 因为那条臂的**两个时刻看到的是同一个脏状态**，它跟自己自洽。**红只发生在两个时刻之间状态变了**（入口那次子进程读完 git 到判据自己读 git，只有毫秒级窗口）—— 这正是它**间歇**的原因，也正是我那道闸撞上的那一次。
  - **教训（记进这一族的账）**：一条判据的红若是「外面在动」，那么**要构造的是「动」，不是「脏」**。一条**稳定**地不干净的周围环境是自洽的；把它当成反证会在改前改后**都绿**，什么也证明不了。它没有去硬凑一次运气，而是把那两个时刻**确定性地**摆出来（同一条臂的两个输入，两个进程各读一次、中间由它决定这台机器变一次），把修前形状（**没有自己仓库的普通目录**躺在 checkout 肚子里）与修后形状（**自己的 git 树**）并排放在同一份读数里：前者跟着机器变（`dirty=no` → `dirty=yes`），后者一动不动（`dirty=no`，commit 与分支都是它自己的）。**我认这个纠正，也认它这个做法。**
- **修法我认**：`entry_repo` 给假树**它自己的 git 树**（`git init` + 它自己的 commit + 真仓那两行忽略表 `build/`、`__pycache__/` + 一个被跟踪的 `marker.txt`）—— 与写入端那条判据同一套做法（一处形状两处用）。那条臂现在钉三样：这棵假树的 `git status --porcelain` 是空的（红时把**脏的那一行**印出来）、身份行里是**它自己的** commit、`dirty=no`；另加一条臂（同一棵树 + `dirty=True` ⇒ `dirty=yes`、commit 照旧是它自己的）。
- **它给出的关键读数（我认）**：修完之后、让 checkout **稳定脏** 跑 3 次 + 每 **150 ms 脏净切换** 跑 4 次 ⇒ **7/7 全绿**；其中第二种正是我那道闸上翻红那个形状。**这就是「不再看外面那棵 checkout」的证据。**
- **顺手那件（我要求的小事）也落了**：`assert_prints_the_readers_answer` 的两处比较改成**以一句话开头**的断言信息、并把两份答案都带在那句里（原来结果文件里那格 `reason=` 读到的是 difflib 的 `?          ^^`）。
- **集成读数（我跑的）**：自检档 `386/0/0/0/0`、快档 `2800/0/0/0/0`；**两趟入口都自己印了 verdict**（`…@0f2507eb … (dirty=no, branch=readings/02 …)` / `counts: … => green`）—— 自检档那一趟以前是 `no verdict printed` 那句，现在它认得出**自己**那一份（嵌套整跑在同一个结果目录里写下别的读数也不影响）。