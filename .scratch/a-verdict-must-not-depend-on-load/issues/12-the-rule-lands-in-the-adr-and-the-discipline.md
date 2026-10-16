# 12: 口径与纪律落纸

**What to build:** 新 ADR：负载属于**测量**不属于**判定**；争用要**按构造**开出来而不是等时间差；**没产出判定**必须与「判定为否」不同形。并在 ADR-0037 那句被推迟的「争用那一侧」上加一个指回它的指针；`PHILOSOPHY.md` 不动。

测试准则里「环境」那一节改写成新口径（不许取时间、上界只有 runner 那道停滞检测、地板例外），跑档位那一节跟着改写；那条临时纪律（全量档使用权只有一份）**随本族落地退场**，并交一份读数：同机两棵树并行各跑一趟全量档都绿（只作读数、不作判据）。

**Blocked by:** 11

**Status:** landed（5caf5459）

- [x] 新 ADR 落地 + ADR-0037 上的指针；`PHILOSOPHY.md` 一个字没动。
- [x] 测试准则两处改写（「环境」+ 跑档位）；全仓不再有任何地方把那条临时纪律写成长期规矩。
- [ ] 一次集成全量档 + 快档 + 自检档 **0/0/0**，读数路径贴出。 —— **交由 lead**（档位读数是 lead 的活；本次交付不含档位读数）
- [ ] 同机两棵树并行各跑一趟全量档的读数（只作读数、不作判据）。 —— **交由 lead**
- [x] spec 与清点表里那条「复现靶子整段作废」的口径与 ADR 对得上（不复述、只指）。

## 作者的收账（这一棒写了什么、为什么）

**新 ADR** = `docs/adr/0043-load-belongs-to-measurement-not-to-judgement.md`（53 行；近几条 ADR 的长度带是 36 / 44 / 89 / 37，落在带内）。骨架：口径段 → `## 决定`（九条机制）→ `## 边界`（写清楚不装作判得全）→ `## 被否决的` → `## 后果` → `## 射程`。它讲规则与机制，不记这一族的过程（无票号、无时间线）；落地前的现场与逐条处置留在本目录里。

**ADR-0037**：只加两处指针 —— 末尾那句「争用那一侧不在本条里，推迟」与后果里那条「上界兜底」，都指到 ADR-0043；正文一个字没改。

**测试准则**（`docs/agents/test-disciplines.md`）：
- §1.3 的「环境」一条改成短句（成因是「机器忙」的红是测试系统的缺陷）+ 指向 §6；
- 新增 **§6 环境：判据不读负载**：6.1 写判据的七条（不取时间 / 不设上界 / 等待只有一个形状 / 前提按构造 / 读数先证形状 / 判不了就说判不了 / 计时搬 bench）+ 一句「这几条由机器判」；6.2 跑档位时的作业纪律五条（跑动期间不许改 `tests/`、agent 在自己的工作树里、注入的故障从副本还原、孤儿窗口按住产物、动 runner 就跑整族假仓库）；
- §4（跑档位）加：迭代用快档 + `--pattern`、三档读同一张码表（含入口的 7 与头部 `verdict` 那一格）、「这一次没有判定」不是「判定为否」、同机并行的几棵树互不让路（令牌退场）、`bench` 要安静机器。
- **没有动编号**（仍是 1/1.1…/2/3/4/5，新的一节排 6）：`tools/check_cjk_literals.py` 与 `tools/mmd_harness/install.py` 里引着「3.2」「§3.4」，重排编号会打断它们，而 `tools/**` 不在我的射程里。

**spec**（`.scratch/a-verdict-must-not-depend-on-load/spec.md`）：七处单句修订（ADR 编号、具名豁免的落地写法、两条缝的名字、runner 3 / 入口 7 + 头部 `verdict`、逐用例的 `NotJudged` 出口、临时纪律已退场、票面索引补 13~16）+ 一节「口径的落点（2026-10-17 补）」；**一处都没删、口径本身没重写**。**清点表**只加一条指针（口径的定论住 ADR-0043，本文件不复述）。

**每一句机制断言都对着今天的代码核过**（`file:symbol`）：`tests/run_all.py` 的 `StallWatch`（唯一那道界、复位只认新块启动、360 s、`$MMDM_TEST_STALL_TIMEOUT`）与 `_run_stage` 上那句「前置阶段没有界」；`tests/run_all_collect.py` 的 `RUN_EXIT_*` 与 `stall_timeout()`；`tests/run_all_report.py` 的 `run_verdict` 与头部那一格 `verdict`；`mise-tasks/test.py` 的 `EXIT_NO_VERDICT = 7`；`tests/not_judged.py` 的 `NotJudged` + `run_all_collect.TimedTextResult.not_judged`；`tests/api_json_support.py` 的 `require_well_formed` / `SHORT_READING_MARK`；`src/operators/export_report.h` 与 `src/operators/progress.h`（同一条上报入口）、`src/session/app_session_load.cpp` 的 `hold_here_until_the_criterion_says_go`；`tests/windowless_host_support.py` 的 `HeldNumber`；`tests/run_all_subtree.py` 的作业对象 + `process_identity` 那族按身份收；`tests/test_133_the_first_windowless_host.py` 的 `second_collection_problems`（判承诺）；`benchmarks/long_range_bake_magnitude.py` / `in_process_command_cost.py` / `beat_clock_hold_band.py`（各自的同跑尺子）；`tests/test_140_the_criteria_take_no_time.py` 的规则表与三张名单的双向对账。

**我故意没写的**：ADR 里没有票号 / 时间线 / 「这一族曾经……」那种叙事（docs 不记历史）；没有把 `.scratch` 里那句「复现靶子」写成 ADR 的一句；没有在 ADR 里复述 `PHILOSOPHY.md`（它是上位口径，ADR 不引用它来立论）；没有替 lead 动 `plan.md` 的台账表。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `5caf5459`（rebase 到 `5e2b5366` 后快进）。`PHILOSOPHY.md` 一个字没动（`git status --porcelain PHILOSOPHY.md` 空）。

- **我复核的**：①`docs/adr/0043-load-belongs-to-measurement-not-to-judgement.md` **52 行**（近几条 ADR 是 36/44/89/37 行，落在带内），结构是「口径 → 决定九条 → 边界四条 → 被否决的 → 后果 → 射程」，**无票号、无时间线**；②它给出的每一条机制断言都有 `file:symbol`（我抽查了其中几条：`RUN_EXIT_*` 0/1/2/3、`mise-tasks/test.py` 的 `EXIT_NO_VERDICT = 7`、`tests/run_all_report.run_verdict()` 那四格、`tests/not_judged.NotJudged`、`tests/run_all_subtree.py` 的 `KILL_ON_JOB_CLOSE`、`tests/test_140…py` 的双向名单）—— **对得上**；③**边界写出来了**（节拍钟采样时刻那类**会漏判而不假红**、AST 判据自己三条看不见的形状、第一个块启动之前没有界、`bench` 记而不判），不是装作判得全；④准则里只改了两处、**编号一律没重排**（`tools/check_cjk_literals.py` 引「3.2」、`tools/mmd_harness/install.py` 引「§3.4」，重排会打断它们）—— 新口径自成一节 **§6**，我在下面记了我的裁定；⑤spec 只加句子与指针、**一处没删**。
- **我拍的（它问的那一处）**：**新口径自成一节（§6）是对的**，不塞回 §1.3。§1.3 是「红了先排除哪四个候选」的归因清单，而这一条是**写判据时**的规则 —— 两者读者与时机都不同；§1.3 那一行改成短句 + 指针，正好。
- **我拒绝/没让它写的**：ADR 里不写票号与叙事（docs 不记历史）；不引 `PHILOSOPHY.md` 立论（它只受约束、不被复述）；把「一趟整跑的使用权只有一份」那条**临时**纪律写成长期规矩 —— 它随这一族**退场**，只在 §4 留一句「同机并行的几棵树互不让路，所以不需要令牌；`bench` 是另一回事（要安静机器）」。
- **集成读数（我跑的，见下面「集成账」那一节）**：快档 `2795/0/0/0/0`、自检档 `360/0/0/0/0`、**全量档 `3210/0/0/0/0`**（`build/test-results/20261016T193543Z-full-j8.txt`）+ 它的验收窄跑 `12/0`。
## 收尾读数（lead 补，票面两条留给 lead 的）

- [x] **一次集成全量档 + 快档 + 自检档 `0/0/0`**：全量档 `passed 3210, failed 0, errored 0, skipped 0, unknown 0`（`build/test-results/20261016T193543Z-full-j8.txt`，头部 `verdict = green`、`prestage = ran once` ⇒ 0 skip）；快档 `2795/0/0/0/0`（`20261016T191717Z-fast-j8.txt`）；自检档 `360/0/0/0/0`（`20261016T191240Z-self-test-j8.txt`）。票 12 落地之后又跑了一遍快档 + 自检档，**同数**（`20261016T200254Z-fast-j8.txt` / `20261016T195811Z-self-test-j8.txt`）。
- [x] **同机两棵树并行各跑一趟全量档的读数（只作读数、不作判据）**：主检出与另一棵同一提交的树（`../mmdm-wt-full-b`）**同时**各一趟全量档，两趟都是 `passed 3210, failed 0, errored 0, skipped 0, unknown 0`（`20261016T195447Z-full-j8.txt` / `20261016T195559Z-full-j8.txt`），启动相差约 70 秒、整段重叠 ⇒ 那条「一趟整跑只有一份使用权」的临时纪律可以退场。**不完美的那一次也记下**：先前第二棵树只跑了开发构建，那一趟 `3060/0/0/**150 skip**/0`（缺便携产物，头部写明缺哪两样怎么补），两趟都绿但用例集不同，所以又按同一套重跑了一趟。
- [x] 验收窄跑（它留给 lead 的那条）：`--pattern 'test_scratch_files_have_one_root|test_71_environment_boundary'` → `passed 12, failed 0, errored 0, skipped 0, unknown 0`。

**lead 复核**：ADR-0043 52 行、无票号无时间线、每一条机制断言都有 `file:symbol` 且我抽查对上；边界四条写出来了（会漏判不假红、AST 三条看不见的形状、第一个块之前没有界、bench 记而不判）；`PHILOSOPHY.md` 一个字没动（`git status --porcelain PHILOSOPHY.md` 空）；准则里只动两处、**编号没重排**（`tools/check_cjk_literals.py` 引「3.2」、`tools/mmd_harness/install.py` 引「§3.4」）；新口径自成一节 §6 —— **我认这个选择**（§1.3 是归因清单，这一条是写判据时的规则，读者与时机都不同）。