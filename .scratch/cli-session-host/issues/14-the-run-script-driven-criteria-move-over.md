# 14: 把跑脚本驱动的那一族判据搬过去（票 08 的补充）

**What to build:** 票 08 已经把“形状不变就能搬”的那一小撮搬完，并逐条记下“搬不动”的理由；其中最大的一条理由是“没有界面层的宿主上跑脚本那条请求具名拒绝”。票 13 把那条理由拿掉之后，**那一族按期望值一个字节不动地搬过去**（换的是启动器，不是期望值），冷启预算表按**实际启动数**重锚。票 08 正在被做，**不改它的票面** —— 这一票是它的补充。

**Blocked by:** 13

**Status:** ready-for-agent

- [x] 从票 08 的清单里把“因为那台上跑不了脚本而留下”的那一族搬完（逐模块一批，一批一 commit，每批两档绿）。
- [x] 搬走的那批：期望值**逐字节相同**（脚本那一条前端仍是驱动，覆盖没有被搬薄）。
- [x] 按**被测形状**留下的那两类不动、理由逐条非空：判窗口那一跑的；以及判被测形状本身的（例如“普通答案的顶层键集”、“一条命令一次请求”那个括号）。
- [x] 冷启预算表按实际启动数改（多起一次就多一次，别手抄常量），越界仍然空判。
- [ ] 迁移之后日常那一档与发布那一档的读数各留一份，并带前提。**——只做了发布档 + 自检档**：用户中途下的档位纪律把快档从每一批的读数里去掉了（快档是发布档的子集，重复跑就是白烧机器）。发布档那四份读数与前提在下面的记账表里；要不要补一趟快档**由 lead 拍**。
- [x] 迁移清单与理由写在判据自己的记账里，并指回票 11 与票 13（不重复它们的证据）。

## 落地记账（票 14 自己写的）

**搬走**（逐模块一批、一批一 commit；每批的期望值 diff 只有「开在哪台宿主上 / 起谁 / 前提那一行」，
用例数一条不少，那一行 `window_cold_starts` 从表里的数落到**实测 0**）：

| 批次 | 模块 | commit | 表里那笔预算 → 实测 | 用例数 |
|---|---|---|---|---|
| 1 | `test_104_edit_digest_once` | `47d90488` | 1 → 0 | 8 |
| 2 | `test_109_the_cost_stops_growing_with_the_project_size` | `d35d3bbd` | 1 → 0 | 3 |
| 3 | `test_125_the_readings_are_their_own_operators` | `442c6fe1` | 1 → 0 | 14 |
| 4 | `test_101_the_queued_request_gets_its_answer` | `d36ab051` | 1 → 0 | 3 |
| 5 | `test_108_the_packaged_texts_say_what_an_ordinary_answer_carries` | `8bed3518` | 1 → 0 | 8 |
| 6 | `test_118_the_packaged_texts_say_which_copy` | `3ec77d9a` | 1 → 0 | 13 |
| 收尾 | 两行改判 + 删空类 + 预算重锚 | 本笔 | — | — |

起跑口**只有一处**：`tests/windowless_host_support.py` 的 `PortOnAHostWithNoWindow`（面与
`tests/control_port_support.py` 的 `Port` 逐条对上，换掉的只有**起谁**：`mmdm --session start` 起的
mmdm.exe，一个 Qt 进程都不起；起/问/收那条缝仍是 `tests/test_133_the_first_windowless_host.py` 的
`a_running_host` 一份实现；**一条臂一份数据根、先清**）。

**留下**（逐条理由非空、各自点名自己那一类；见 `tests/run_all_collect.py` 的 `WINDOW_HOST_REASONS`）：

- `test_99_mcp_kill` ⇒ `[window-run]`：它读 `op=window` 那一块（`tests/test_99_mcp_kill.py:113` 的
  `WINDOW_REQUEST`、`:633` 的 `window_reading()`、`:742-747` 那条「窗口自己的 `event_polls` 计数器在
  卡住前后真的动了」，同一块里还有 `statusbar_port`），而整条判据的要害是 `:771` 那条
  `test_the_kill_was_answered_while_the_window_thread_was_stuck()` —— **那条窗口线程真的被死循环卡住
  期间**那条命令照样答得回来（`:777-779` 的 5 秒界）。
- `test_115_switching_and_resetting` ⇒ `[interface-entry]`：`tests/switch_reset_support.py:302` 的
  `the_from_the_start_arm()` 走的是 **`mmdm_gui python --script`** 那个**进程入口**（`:328-336` 起进程、
  `:347` 拼 argv），而 `tests/test_115_switching_and_resetting.py:551` / `:570` 拿它当参照；票 13 给
  那台宿主的是 `run_script` 这个 **op**，不是进程入口。

**08 的归属被实测纠正了（照实记，不是补漏）**：票 08 当初把上面这两行归成 `[script-blocked]`，理由是
「它驱动的是 run_script」。把那一类**整类**搬完、逐行核过之后，实测说这两行真正把它钉在窗口宿主上的
**不是**那条理由：一条要的是窗口自己的那两格读数与「窗口线程真被卡住」那个场景，另一条要的是界面层里的
**进程入口**。于是它们改判成 `[window-run]` / `[interface-entry]`。⇒ `[script-blocked]` 这个类在搬完
之后**空了**（没有行的类是对世界的一句假话），它的定义从那两张表里删掉；空键删掉的读数是
`grep '"script-blocked"' tests/run_all_collect.py` = **0 处**（表里只剩两句解释它为什么没有了的注释）。

**冷启预算表按实测重锚**：迁前 **76 行 / 合计 1652 / 实测 1652**；迁后 **73 行 / 合计 1649 / 实测 1649**
（逐行相同、`[OVER-BUDGET]` 0 条）；`cold_start_budget_problems() == []`、
`host_distribution_problems() == []`。两张表怎么来的、那一族为什么搬得动，见**票 11** 的 Decision
（用户拍 (A)：把脚本那条缝还给宿主）与**票 13** 的收账（那条请求在那台上真的跑、拒绝落在**那一条
能力**上）—— 这里不重复它们的证据。

**读数**（每一批量在**同一棵树的同一个 build** 上；二进制 = 那一趟 `mise run build` 的产物，无 C++ 改动；
同机有别的树在跑，见下）：

| 批次 | 发布档（`--tier full`） | 自检档（`--tier self-test`） |
|---|---|---|
| 3 | 3167/0/0/0/0（533.2s，`20261016T041229Z-full-j8.txt`） | 266/0/0/0/0（89.5s，`20261016T041404Z-self-test-j8.txt`） |
| 4 | 3167/0/0/0/0（476.6s，`20261016T045616Z-full-j8.txt`） | 266/0/0/0/0（78.3s，`20261016T045739Z-self-test-j8.txt`） |
| 5 | 3167/0/0/0/0（506.8s，`20261016T050916Z-full-j8.txt`） | 266/0/0/0/0（78.8s，`20261016T051040Z-self-test-j8.txt`） |
| 6 | 3167/0/0/0/0（507.9s，`20261016T052220Z-full-j8.txt`） | 266/0/0/0/0（80.0s，`20261016T052346Z-self-test-j8.txt`） |
| 收尾 | 3167/0/0/0/0（504.5s，`20261016T054923Z-full-j8.txt`） | 266/0/0/0/0（86.8s，`20261016T055056Z-self-test-j8.txt`） |

第 1、2 批的读数在它自己那两个 commit 的 message 里（那一版还带快档）。

**两处按负载/墙钟红，如实记**（判据一个字没动，都按纪律**原样重跑**转绿）：
1. `test_136_the_host_lives_once_per_data_root` 的竞争臂（`round='with the claim held open'`，`--session stop`
   报 rc=1）在第四批第一趟全量档上翻红：**成因是同机并行的另一趟窄 pattern 跑**（12:26 本地那趟
   `test_13[36]*`，正好压在那趟全量档中间）；那条臂窄跑两轮 16/16 全绿，随后的全量档里它 pass（6.382s）。
   按用户口径这属于**测试系统的缺陷**（判据的结论不许取决于这台机器当时有多忙；与负载有关的量属于
   `mise run bench`），**不记成 flaky**，指向
   `.scratch/a-verdict-must-not-depend-on-load/issues/01-a-verdict-must-not-depend-on-load.md`（修它不在这
   一票的范围里）。
2. `test_16_selection` 那一块 worker `rc=1`、报 **0 例**（第二趟全量档，整跑 3135/0/0/0/1 —— 那条已知假红
   的形状：那一块 0 例、整跑 1 unknown）⇒ 原样重跑即绿。
3. **同一条 `test_136` 又红了一次，换了一个臂**（收尾那趟全量档：`TheLeftoversTest.test_a_round_leaves_nothing_behind`，
   `--session stop is not green: rc=1 stdout='' stderr=''`，整个用例只跑了 2.012s；原样重跑即绿）。
   这一趟**别的树没有在跑任何档位**（读数：`mmdm-wt-pid` 最新一份是 12:26 的 pattern 跑、主树最新是 10:07，
   而这一趟是 13:25–13:36）⇒ 第一次那条"别人并行"的解释**解释不了这一次**。两次的症状**同形**：
   一条 `mmdm.exe --session stop` 在两秒内回来、`rc=1`、stdout 与 stderr **都是空的**（`--session stop` 的
   每一条出口都至少印一句话，包括"宿主没在 10 s 内停下"那一档 ⇒ 它是在印之前就被**收掉**了：
   被 `taskkill /F` 收掉的进程就是 `rc=1` + 两路空）。有一处现成的嫌疑人（**假设，未证实**）：
   `tests/test_133_the_first_windowless_host.py:248` 的 `kill_process(pid)` 是**按号**收
   （`taskkill /F /PID <n>`，没有身份判据），而同一个模块的别的块在 `finally` 里收自己那台宿主时用的
   就是它；全量档里 8 个块并行、宿主又都是短命进程 ⇒ 号被回收给刚刚起来的这条 `--session stop` 是完全
   可能的，而那条弱守卫 `process_image_name(pid) == "mmdm.exe"` 在这里认不出谁是谁（两边都是 mmdm.exe）。
   这属于**判据的结论取决于机器当时的状态**那一族（与上面第 1 条同族，已立票
   `.scratch/a-verdict-must-not-depend-on-load/issues/01-a-verdict-must-not-depend-on-load.md`；
   真要修，修的是那条按号收的助手与它那几处调用点 —— **不在本票范围**）。

**由此立的档位纪律**：谁握着全量档令牌跑整跑，**同机任何人（都不例外）都不跑任何档位，窄 pattern 也算**。
本票的读数按用户新下的档位纪律只跑了**发布档 + 自检档**（快档是发布档的子集，不再重复跑）。

## Comments

- 这一票只动**判据的启动器**，不动期望值：期望值变了就是搬错了。
- 与 (B) 那条路无关：脚本仍是驱动，所以“脚本那一条前端的覆盖由谁接手”这个问题不必回答。
