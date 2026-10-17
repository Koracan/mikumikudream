# a-verdict-must-not-depend-on-load：落地编排与现场

口径、清点、票面全在 `spec.md` / `census/` / `issues/`（上一棒已提交 `ff9a52d2`）。本文件只记**这一棒怎么派、落在哪、到哪了**。

## base 与工作树

- base 提交：`3fc58636`（我自己那一笔 `plan:`；它坐在 cli-session-host 收尾的 `b3eb6e50` 之上）。之后 main 又被 cli-session-host 推进到 `83e3b30f`，各票**开工前 rebase 到当时 main**，集成用 `--ff-only`（快进）。
- 一票一工作树：`git worktree add -b load/NN ../mmdm-wt-load-NN main`；一票一 commit，前缀 `load:`。
- 集成在主树（跑档位）；工作树做完就退休。

## 波次（编号即依赖序，票面里写 Blocked by）

1. **01 / 04 / 07** —— 已全部 landed。**这一波在 main 上的集成读数**：快档 `2772/0/0/0/0`（`20261016T141325Z-fast-j8.txt`，260.7 s）+ 自检档 `270/0/0/0/0`（`20261016T141656Z-self-test-j8.txt`，198.5 s）。
2. **02 / 05**（← 01；05 是「等待原语」，02 是「死得看得见」）。**并行的理由**：一个在 runner 侧、一个在 support 模块侧；两边的接口只在一处（`tests/run_all_harness.py` 归 02，别的 support 模块归 05）。
3. **03 / 08 / 10**（← 02、05+07、04）：03 在 runner/report/入口码表，08 在 test_92*/136 那几条抢时间窗的臂，10 在 benchmarks + test_106/79/122 + 块间那条。**10 排在 02/05 之后**（它要改 `tests/test_run_all_blocks.py` 的 B1 与 support 侧的读数形状）。
4. **06**（← 05）：30+ 模块的语义扫尾，**单独一棵树**（它要改的模块正是 03/08/09/10 改过的那些，并行会打架）。
5. **09**（← 08）：`free_port` 契约 + 400 条连接，落在 test_133/136/92_limits 上 —— 与 06 的扫描面重叠，所以排在 06 之后。
6. **11**（← 05/06/07/08/09/10）：自检档那条结构判据，排在所有转换之后，不放豁免名单。
7. **12**（← 11）：新 ADR + ADR-0037 上的指针 + 测试准则两节 + 集成读数 + 同机两棵树并行的读数。

## 临时纪律（随本族落地退场）

- **整跑使用权只有一份**，由 lead 分配；在飞期间各工作树只用窄 `--pattern`。
- `mise run bench` 要在**安静**的时候跑（它自己就是那个安静括号）；由 lead 安排。
- 工作树的 `mise run build` 是各树自己的 `build/`；整跑锁按 checkout 分，两棵树互不挡。

## 进度

| 票 | 状态 | 分支/commit | lead 读数与拍板 |
| --- | --- | --- | --- |
| 01 停滞检测成为唯一那道界 | **landed** | `load/01` = `bc8af9fe` | 快档 2772/0 + 自检档 270/0；我自己的卡死探针现场见票面 |
| 04 负载声明退场 | **landed** | `load/04` = `ef9b3463` | 自检档 267/0 → 合并后 270/0；**欠一次真 bench**（lead 安排） |
| 07 产品侧一条具名的按住缝 | **landed** | `load/07` = 合并 `78dca41a` | `[T139]` 逐字读数见票面 |
| 02 死得看得见 | **landed**（回归已收） | `load/02` = `6edfd3a6`（含收尾那一笔） | 自检档在 landed 的 main 上**红**：`write_report` 的原子替换在高并发下抛 `PermissionError: [WinError 5]`（窄跑 56/0 两趟不复现 ⇒ 负载/并行下才现的 race）。 快档（02 landed 后）也红：`build/test-results/20261016T145521Z-fast-j8.txt` = `passed 2728, failed 0, errored 0, skipped 0, unknown 44`，44 条**全在一个整模块块**（`test_92_kill_and_the_control_class`，worker 172）—— 同一个 `os.replace`。 已退回原作者：不许重试、不许设界，把「原子替换」这个形状改掉，并在**并行上下文**里证明 |
| 05 等待原语去掉数字 | **landed** | `load/05` = `9145d18c` | 快档 2772/0（`20261016T144113Z-fast-j8.txt`）；四份原语模块里 0 处时钟 / sleep / 时长（我 grep 过） |
| 03 未判定 ≠ 判定为否 | **landed** | `load/03` = `2ba05cf5` | 码表 0/1/2/**3** + 入口 **7**；头部多一格 `verdict`；丢清单记账闭合；图问不到 = 具名未判定。我已复核过形状与「没加时钟」；一笔收尾在飞（打包短路那一跑也归 3 + `tests/test_run_all_prestage.py:108` 跟着改） |
| 06 调用点跟随 | **landed**（余项 = 票 13） | `load/06` = `48877874` | 451 处时长清掉（136 文件）；`test_114` 跨度改产品自报格数；`test_70` 具名余项 ⇒ 票 13；清点表落 `census/call-site-sweep-06.md` | 射程含**借来的 helper**（05 报上来三份：`tests/portable_support.py`、`tests/test_13_gui_shell.py`、`tests/test_59_window_wiring.py`）—— 它不另开票，判给 06 |
| 08 抢时间窗的那几条按构造改写 | **landed** | `load/08` = `4786564e` | 用 07 那条 `$MMDM_EXPORT_HOLD` 缝；含 05 交过来的两处（`queue.polls`、C6） |
| 09 共享资源每臂独占 | dispatched | | 端口号契约 + 400 条留计数 + **进程号/尸体存活时长**（census 补记那条真红） |
| 10 计时读数住进 bench | **landed** | `load/10` = `62bb8670` | 含 B1（`tests/test_run_all_blocks.py` 那条两块墙钟之差）改成判「同时活着的块数」 |
| 11 自检档那条结构判据 | blocked (09) | | 豁免名单已收在票面（含 `test_122` `asked()`）；**判 AST 不判文本**；「借来的资源」单独一类 |
| 12 口径与纪律落纸 | blocked (11, 13) | | ADR + 纪律重写 + 全量档 + 两树并行读数 + 安静时的一趟 bench |

## 记下待办 / 边界（不另开票，除非用户发话）

- **第一个块启动之前没有界**：前置打包阶段、规划子进程、数未跑桶子进程现在都没有超时（01 按「只剩一道界」的字面执行）。打包阶段挂住 ⇒ 整跑会一直等（那时还没有块可判）。这是 01 报上来的边界，留待下一棒或用户裁。
- **`tests/run_all_harness.py` 的 `timeout=900`**：01 说它在 05/06/11 的射程里 —— 我把那个文件判给 **02**（它本来就要改这个 harness）。
- **窗口冷启预算表不是负载判据**（spec 已记）；**秒数常量不重估**（ADR-0037 第 6 条）。

## 集成账（2026-10-16 晚，lead）

- **当前 main**：`bd4c7caf`（08 + readings 的拆分/写入端认识 + 我那一笔冷启理由修正）。
- **最新集成读数（我跑的，main 上）**：自检档 `330/0/0/0/0`（`build/test-results/20261016T160547Z-self-test-j8.txt`）+ 快档 `2778/0/0/0/0`（`build/test-results/20261016T161059Z-fast-j8.txt`）。
- **已 landed**：01 / 02（含回归收尾）/ 03（含收尾）/ 04 / 05 / 07 / 08 / 10。**还差**：06（调用点语义清扫，**下一票**，射程已加厚）、09（端口号 + 400 条 + **进程号/尸体存活时长**这条新加的）、11（自检档那条结构判据 —— 判 **AST** 不是 grep 文本；「借来的资源」要带理由的具名豁免）、12（ADR + 纪律重写 + 全量档 + 两树并行读数 + 安静时的一趟 bench）。
- **一条作业纪律（我踩过）**：**整档跑动期间不许改 `tests/` 里的文件**。我在一趟自检档跑的中途就地改了 `tests/run_all_collect.py`，那一趟自己报了出来 —— `the plans do not line up: the parent says 31 block(s) in total, this process computed 19 (did somebody change the modules in tests/ while the run was in progress?)`，外加那几条 `SyntaxError`，61 条用例记成未判定。**那 61 条是我的，不是代码的**；重跑（干净树）是 `330/0`。
- **集成时抓到的两件事**：①快档一条真红（`test_133` 的「第二次收」那条臂，见 census 补记 ⇒ 归票 09）；②08 自己抓到自己两处形状问题（C6 基线、C7 字据键）—— 都在它的提交里。
### 加票 13（2026-10-16，lead）

- **13 test_70 的诚实证人（产品自报的进度与提交事件）**：06 清点表里唯一剩下的余项，`Blocked by: 06`，已派出（工作树 `../mmdm-wt-load-13`）。它今天**会因负载而红**（判据自己数采样次数当地板 + 一次读回重试），所以必须在收尾的全量档之前收掉；这是**产品侧**的活（`src/**`）。
- 编号规则照旧：数字 = 依赖顺序；13 排在 11/12 之前落地，但 12 的全量档读数要等它。
### 作业纪律的第二条（2026-10-16/17 夜，两次都在这上面栽过）

1. **整档跑动期间不许改 `tests/` 里的文件**（票 06 的作者把它写进注释、我自己踩过一次：那一趟 61 条用例记成未判定，跑动自己在判词里报 `did somebody change the modules in tests/ while the run was in progress?`）。
2. **子 agent 的相对路径不是它自己那棵树**：`run_code` 里 `tests/…` 是按**会话工作目录**（= 主检出）解析的。票 14 的作者因此把两处编辑打进了主检出（当时主检出一趟快档在飞）。它当场自报、`cp` 还原、cwd 切到工作树；我核过：主检出 `git status` 空、那一趟读数 `2783/0/0/0/0`、**分母与前一趟一致**（2783 = 2782 + 我随后修掉的那条 `test_71`）⇒ 没有用例增删、没有块划分漂移，污染不成立。**从此 dispatch 模板里点名这一条**。
3. **孤儿窗口会按住 build/mmdm_gui.exe**：8 个 `mmdm_gui.exe --port 0`（父进程全死，5 个主检出 + 3 个 `mmdm-wt-load-08`）让 `mise run build` 以 `LNK1104` 失败；杀掉孤儿后 `[OK]`。**新票 15** 管这件事。

### 加票 14 / 15（2026-10-16/17 夜，lead）

- **14 读数自带完整性检查（help 页那一族）**：两条一次性 help 短读（0 字符 / 少一行）进了 census 的「含糊处」。**已授权扩到那份 per-case 未判定出口**（作者发现判据说不出一句「这一次我判不了」—— 一处口径缺件，约 10 行、三份 `run_all*.py`、单独一笔提交）。
- **15 被杀的整跑不许留下窗口进程**：它按住 `build/mmdm_gui.exe`（LNK1104 现场），而且一个不该在跑的窗口正是「机器状态决定判决」的一种。收整棵进程树 + 只收这一趟自己起的（pid + 创建时间）。

### 集成账（2026-10-17 凌晨，lead 补）

- **当时 main**：`dc1ede8e`。**快档 `2783/0/0/0/0`**（`build/test-results/20261016T181026Z-fast-j8.txt`）+ **自检档 `330/0/0/0/0`**（`20261016T180356Z-self-test-j8.txt`）+ **全量档那条窄跑 `23/0/0/0/0`**（`test_70_atomic_bake_products`，用 `--tier full --pattern` 练到）。
- **票 13 落地后我修的一处**（`dc1ede8e`）：它在产品注释里写了「票 13」，被 `test_71_comments_carry_no_ticket_or_doc_pointer` 当场点名（`src/session/app_session_load.cpp:1050` 等四处），去掉票号 —— 这是我的疏忽：dispatch 模板里该点名「源码注释不许出现票号/文档指针」这条仓规，已补进 15 的模板。
### 加票 14 的第一笔/第二笔 landed + 票 11 第一笔 landed（2026-10-17 凌晨）

- **11** `cefc0cc5`：结构判据 `tests/test_140_the_criteria_take_no_time.py`（918 行，判 AST）+ `SELF_TEST_ONLY` 一行。今天 **0 处违规**、5 处具名豁免、机器那半 10 个模块逐条带理由且**双向**（空登 = 空白通行证 ⇒ 红）。补一笔在飞：把「判词队列那种上界」也收进来（靠**名字约定**认时长读数 + 两处具名豁免）。
- **14** `24e6c266` + `a861abb5`：help 页读数**自带成形检查**（读数事故不再说成产品缺陷）+ **逐用例的「这一次判不了」出口**（`status=unknown` 带整句理由 ⇒ 整跑 no-verdict，无第二套账）。第三笔在飞：信号搬进共用小家（**判据不许 import 机器那半**）+ 端到端常驻臂搬进自检档。
- **15** 在飞（worktree `../mmdm-wt-load-15`）：per-block Job Object（`KILL_ON_JOB_CLOSE`）+ 按身份收子树 + `tools/build_holders.py` 与 `mise-tasks/build.py` 那 6 行（**已授权**：LNK1104 要说出是谁按着文件）。它量过：这个解释器**已经在**一个 job 里，嵌套指派仍成功；只杀 block 时孙进程活着，关掉最后一个 job 句柄时它们在下一次枚举里就没了（0 次额外轮询）。
- **票 12 的入口条件**（写下来免得漏）：11 补一笔 + 14 第三笔 + 15 落地之后，才做 `12`（ADR + 纪律重写 + **全量档** + 两树并行读数 + 安静时的一趟 bench）。
### 读数补一笔（票 14 落地之后的那一趟门）

- **自检档 `344/0/0/0/0`**（`build/test-results/20261016T184150Z-self-test-j8.txt`；11 那条结构判据 + 14 的出口都在这一档里）+ **快档 `2797/0/0/0/0`**（`build/test-results/20261016T184646Z-fast-j8.txt`；比 11 落地那一趟多 14 条 —— 票 14 在 `test_132` / `test_84_*` 里新加的常驻臂）。

> **一处我自己的错，记在这里**：上面那两个文件名我第一次是**凭记忆写的**（写成 `184238Z` / `184850Z`），`ls -t build/test-results/` 对过之后才改成真名。教训与票 04 那条一样：**引用读数先 `ls` 一眼**，「刚才大概是这个时间」不是文件名。

### 票 15 landed / 票 16 立项未派（2026-10-17 凌晨）

- **15** `2c2902cf`：`tests/run_all_subtree.py`（每块一个 Job Object，`KILL_ON_JOB_CLOSE`，句柄只由整跑持有 ⇒ 被杀的整跑**不需要跑任何代码**就把整棵子树带走）+ 块自己那行 `[SUBTREE] held:/NOT HELD:` + 退化路径按身份收子树 + `tools/build_dir_holders.py`（只读）与 `mise-tasks/build.py` 那 6 行（`LNK1104` 现在点名是谁按着产物）。判据 5 条（含反空过与「不许越界收别人的窗口」）。**rebase 冲突我解的**（与票 14 抢 `RUNNER_PARTS` 同一个元组）：两份都留。
- **16 旧孤儿窗口的清扫**（`mise run clean`，只认这一棵树）：**已立项、未派**，不阻塞票 12。
- **此刻 main 是红的，原因与修法都明确**：票 14 第三笔加了 `not_judged.py` 之后，两份**各有一份手写 runner 拷贝名单**的模块没跟上 —— `tests/test_tools_mise_clean.py:34`（快档 16 条）与 `tests/test_tools_mise_test.py:38`（自检档 16 条），合计 **32 条**，形状都是 `ModuleNotFoundError: No module named 'not_judged'`（后者的 clean-plan 那几条是它启动的假跑死在 import 上、留下看起来活着的锁，于是 clean 拒绝删 `build/test-tmp/`）。**已退回同一作者**：不要延那份名单，改成从唯一实现（`run_all_harness.RUNNER_PARTS`）取，并顺手查另一份是否同病 —— 「一处事实一处来源」这条纪律就是为了拦这个。
### 集成账（2026-10-17 凌晨，票 12 落地这一趟 —— **本 feature 的收尾**）

**main = `5caf5459`**（本族最后一张票落地）。三档读数（我跑的，同一份树）：

| 档 | 读数 | 结果文件 |
| --- | --- | --- |
| 快档 | `passed 2795, failed 0, errored 0, skipped 0, unknown 0` | `build/test-results/20261016T191717Z-fast-j8.txt` |
| 自检档 | `passed 360, failed 0, errored 0, skipped 0, unknown 0` | `build/test-results/20261016T191240Z-self-test-j8.txt` |
| **全量档** | **`passed 3210, failed 0, errored 0, skipped 0, unknown 0`** | `build/test-results/20261016T193543Z-full-j8.txt` |

- **全量档那一趟的头部逐字**：`verdict = green`、`tier = full`、`jobs = 8`、`stall-timeout = 360s`、`prestage = ran once`（便携产物齐）⇒ **0 skip**，是全套。
- **同机两棵树并行各跑一趟全量档（只作读数、不作判据）—— 票 12 那条临时纪律退场的读数**：
  - 主检出（`build/test-results/20261016T195447Z-full-j8.txt`）与另一棵**同一提交**的树（`../mmdm-wt-full-b`，`build/test-results/20261016T195559Z-full-j8.txt`）**同时**各跑一趟全量档：两趟都是 **`passed 3210, failed 0, errored 0, skipped 0, unknown 0`**、头部 `verdict = green`、`jobs = 8`、`stall-timeout = 360s`、`prestage = ran once`（**0 skip**，两趟都是全套）。两趟的启动只差约 70 秒、整段重叠。
  - **这一趟之前还有一次不完美的并行读数，一并记下**：我先给第二棵树只跑了开发构建（`mise run build`）再 `--no-build --tier full`，于是它 `passed 3060, failed 0, errored 0, **skipped 150**, unknown 0` —— 150 条是自己的构建缺了便携产物（头部逐字写了缺哪两样、找过哪些路径、怎么补：`mise run portable-build`），**两趟都绿、没有一条红可以归给另一棵树**，但那次不是同一套用例。所以我按同一套重跑了一趟（上一条）。
- **票 12 自己的验收窄跑**：`mise run test --no-build --pattern 'test_scratch_files_have_one_root|test_71_environment_boundary'` → `passed 12, failed 0, errored 0, skipped 0, unknown 0`。
- **收尾时 main 上的待办**：`16`（旧孤儿窗口的清扫，已立项未派）、`readings/02`（写侧把 `head`/`dirty` 与 runner 末尾的 `verdict` 写成字段 —— **等用户点头**）、以及票 12 记下的那几处**具名边界**（节拍钟采样时刻会漏判、AST 判据三条看不见的形状、第一个块之前没有界、`bench` 记而不判）。
- **收尾那一趟（`main = c0acf8bf`，即票 12 + 我的两笔台账之后）**：自检档 `360/0/0/0/0`（`build/test-results/20261016T195811Z-self-test-j8.txt`）、快档 `2795/0/0/0/0`（`build/test-results/20261016T200254Z-fast-j8.txt`）—— 与票 12 之前**同数**（它只动 `docs/**` 与 `.scratch/**`，一个模块都没动）。三档合起来：**0 fail / 0 error / 0 skip / 0 unknown**。

### 这一族收尾时的状态（2026-10-17 凌晨，lead）

- **落地顺序**（main 上一个 commit 一个票）：`ef9b3463` 04 → `bc8af9fe` 01 → `78dca41a` 07 → `9145d18c` 05 → `90570644`+`6edfd3a6` 02 → `35213991`+`2ba05cf5` 03 → `62bb8670` 10 → `4786564e` 08 → `c99d8102`+`48877874` 06 → `5ba0dfb9`+`4365cdb7` 09 → `bcdb7617` 13 → `cefc0cc5`+`b536f289` 11 → `24e6c266`+`a861abb5`+`64423b31`+`5e2b5366` 14 → `2c2902cf` 15 → `5caf5459` 12；其中 `cefc0cc5` 之后我修过一处产品注释里的票号（`dc1ede8e`）。
- **没有派出去的票**：`16`（旧孤儿窗口的清扫 —— 已立项、未派，不阻塞任何东西）、`readings/02`（写侧把 `head`/`dirty` 与 runner 末尾的 `verdict` 写成字段 —— **等用户点头**）。
- **留给未来的具名边界**（都不假装判得全）：①节拍钟采样时刻那类**会漏判而不假红**；②AST 判据自己三条看不见的形状（名字说不出来是时长的、读数写在右边的、把上界先算成布尔量的）；③第一个块启动之前**没有界**；④`bench` 记而不判；⑤`test_140` 的名字约定是**约定**，不是语义分析。
- **这一族的产物**：`tests/not_judged.py`、`tests/run_all_subtree.py`、`tests/test_140_the_criteria_take_no_time.py`、`tests/test_run_all_not_judged.py`、`tests/test_run_all_subtree.py`、`tools/build_dir_holders.py`、`docs/adr/0043-*`、`docs/agents/test-disciplines.md` 的 §6 与 §4、以及十四条判据/机器改动（见各票的收账）。