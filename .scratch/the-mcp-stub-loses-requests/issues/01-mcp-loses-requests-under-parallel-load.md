# 01: mcp 那条判据在 8 路并行下偶尔丢请求（桩上"请求字节没到"）

**What to build:** 让 `tests/test_98_mcp_can_act.py` 那两条墙钟型红不再出现 —— 先按 `diagnosing-bugs` 定位（是桩、是端口、是摊包、还是同机负载），再决定修哪儿；修完要有能失败的路。

**Blocked by:** None (can start immediately)

**Status:** landed（落地：main `8ec85a26` 两笔：`22f4380e` 侦察 + `8ec85a26` 修复）。**tech lead 复核**（独立于它：自己重跑两档 + **自己写脚本核那条不变量**）：

- **读数**：`mise run build` 绿；快档 `2725/0/0/0/0`（481.9s）+ 自检档 `260/0/0/0/0`（141.6s）；**集成全量档** `passed 3150, failed 0, errored 0, skipped 0, unknown 0`（1000.5s —— 这一趟是在票 08/12/10 之上再叠这一笔）。
- **我自己写的不变量现场**（`build/test-tmp` 之外、不依赖它的锤子）：活管道 `rc=0 / 672 B`（正控）；**读者没了 ⇒ `rc=2` + 那句点名**（`[FAIL] data dirs: the answer could not be written to stdout (stdout took none of it (errno 22 …)); nothing was done`）—— 修前这一格是**`rc=0` 配零字节、一声不响**；注入 `MMDM_DATA_DIR_ANSWER_FAULT=drop` ⇒ `rc=2 / 0 B`；`drop-late` ⇒ 先送 577 B、最后那句送不出去 ⇒ `rc=2` + 点名。**两边对照，这一票的不变量成立**。
- **它的先红 → 后绿**：`36 passed / 3 failed`（`…T115637Z-pattern-j8.txt`，含 `0 != 2 : an answer nobody could receive left rc=0 (the judged-yes with a lost answer shape)`）⇒ `40 passed / 0 failed`（`…T123623Z-pattern-j8.txt`）；`drop-late` 那一臂的红撞在一趟被负载压着的快档里。
- **它据实说的那一句我认**：修后负载读数（16×300 与 16×250，共 8800 次调用）**0 命中** ⇒ "每次都响"在负载读数里**没有实例**，实例来自确定性臂。⇒ 这一票的承诺是 **"丢了就响"，不是"不再丢"** —— 这正是我要的形状。
- [x] 复现手段写进票面（16 分片 × 350 轮、≈0.06%/次调用 + 两次撞上的原始红）。
- [x] 根因换成一句可检验的话：**"rc=0（判定是）今天不保证答案送达"** —— `--data-dir` 那六行人话只进流缓冲、全靠 CRT 退出期 flush，而 `main()` 里另外两条答案路径都显式 flush；不变量 = **判定是必须意味着答案已经送出去了**。
- [x] 修完的先红 / 后绿原始输出 + 两档读数与结果文件（见上）。
- [x] **没有放宽任何余量、没有跳过任何用例**（它自己的快档里 `test_99` 那条**安静时绿**，那是负载读数不是放宽）。

**拍板**：① 产品修复按"显式 flush + 核对 ⇒ 具名拒绝 rc=2"落（**不许 `rc=0` 配零字节**）；② 注入开关 `MMDM_DATA_DIR_ANSWER_FAULT=drop | drop-late` 照 `MMDM_CONTROL_PORT_SEND_FAULT` 那一族，**两档**（第二档专门给"最后那一句"的核对留一条能失败的守卫）；③ 包装程序那侧 notes **永远**点名"收到几个字节" —— 下一次现场就能自解释。

**同机另有一处同形观察（不同程序，记在这里当旁证）**：2026-10-15 我在票 10 的自检档里撞到 `test_tools_mise_build…test_configure_failure_never_reaches_the_build_step` 红（`'rc=5' not found in ''` —— 那是**子进程一个字节都没吐**），**单独重跑该模块两次都是 22/0**。形状与这一票同类（"孩子的话没到"），但**程序不同**（那是构建入口，不是 `--data-dir`），所以本票的修复**不声称**覆盖它；若它再出现，按"先复现再修"另立一条（把它当**同一族**的第四处观察）。

**留给别的票**：裸 pid 收尾那一处**已另立一票**（`.scratch/killing-a-child-by-bare-pid/`），它给的两处行号（`tests/test_133_the_first_windowless_host.py:249`、`tools/check_portable_host.py:503`）与 `killprobe.py` 的原始读数我已照抄进那张票。

## 现象（两次观察，都发生在同一台机器 8 路并行、且同时有别的树在构建 / 跑判据时）

1. 2026-10-14，票 02 的实现者那趟快档（8 路）：`test_98_mcp_can_act.TheUndoStackMovesTest` 红 —— 判词 `answered rc=0 without a config directory line`（它现场摊出来的 `build/test-tmp/t98-mcp-can-act/package/mmdm.exe --data-dir` 那一次没打出 config 那一行）。单独跑 test_98 = 35/0，整档重跑 2620/0。
2. 2026-10-14，拆长文件批 2 提交后第一趟快档：`TheVerbsSpeakTheCommandLinesArgumentsTest.test_the_act_the_deleted_verb_generated_goes_through_py` 红 —— 桩上"请求字节没到"（`got [] != expected …`）。原样重跑一次即绿，整档再跑 2620/0。
3. **2026-10-15，主树集成全量档（8 路，合入拆长文件批 6 之后）**：`TheOperatorVerbActsOnTheWindowTest.test_an_operator_that_needs_the_context_borrows_this_windows_session` 红 —— 判词与第 1 次**同类**：`[FAIL] mmdm-mcp: refusing: that program's --data-dir answered rc=0 without a config directory line (tried: …\build\test-tmp\t98-mcp-can-act\package\mmdm.exe)`。当时同机在跑三条票的树（08 / 10 / 12 各自构建与档位）＋这一趟集成档 ⇒ 全档 3123 pass / 1 fail（结果文件 `build/test-results/20261015T103939Z-full-j8.txt`）。**单独重跑两次都绿**（各 35/0，见 `build/lead-t98-rerun1.log` / `build/lead-t98-rerun2.log`）。

两次都**不是**被测产品的改动引起的（一次是纯搬位置，一次只动了判据模块的切口）；两次都在**同机负载高**时出现；两次**重跑即绿**。

## 纪律提醒

- 按 `docs/agents/test-disciplines.md` §1.3 先排除四个候选（控制组 / 通道 / 现场 / **环境**），**不许**放宽容差、不许把用例排除出去当"修好"；"复现不出来的超时红不当产品缺陷修"那条也适用 —— 所以**先做出能重复打出来的复现**，再动手。
- 这是判据机器自己的缺陷（假红会吃掉整跑的可信度）。修完要有**能失败的路**：一条能重复打出来的复现（例如把并发度或那一段时序钉住），并贴"先红 → 修好 → 转绿"的原始输出。
- 若根因在**产品**（端口半关、写答案的时序），那就按产品缺陷修，并在票面写清是哪一条不变量被破坏。

## 验收

- [ ] 复现手段写进票面（命令、并发度、大约重跑几次能撞上）。
- [ ] 根因换成一句**可检验**的话（不是"偶发"）。
- [ ] 修完之后：能失败的路 + 先红 / 后绿的原始输出；快档 + 自检档读数与结果文件路径。
- [ ] 没有放宽任何余量、没有跳过任何用例。

## Comments

- tech lead 记（2026-10-14）：两次观察分别记在 `.scratch/cli-session-host/issues/02-host-object-and-drain-seam.md` 与 `.scratch/splitting-long-files/issues/01-…md` 的进度一节里；这一票把它单独收口。
## 侦察（2026-10-15，`mcpfix/01` @ `8c16eb55`；**未改任何产品/判据代码**）

### 一、复现手段（负载型，可重复打出来）

```
py build/test-tmp/hammer98/stage_once.py build/test-tmp/hammer98/hb-pkg
for i in $(seq 0 15); do py build/test-tmp/hammer98/hammer_wrapper2.py build/test-tmp/hammer98/hb-pkg $i 350 \
     build/test-tmp/hammer98/logs/h2-$i.json > build/test-tmp/hammer98/logs/h2-$i.log 2>&1 & done
# 同机负载：另跑一趟真档位（mise run test --no-build）
```

锤子的形状就是 test_98 那条路：带线程与桩端口的父进程 → `python mcp/mmdm-mcp.py op version`
→ `mmdm.exe --api-json` → `mmdm.exe --data-dir`。

* 并发度：16 分片 × 350 轮（每轮 2 次子进程启动）＋同机一趟 8 路快档。
* 撞上的比例：**约 3400 次包装程序调用里 2 次（≈0.06% 每次调用）**；两次都**重跑即绿**。
* 另一形状上同量级：**1200 轮 × 2 臂里 2 次（≈0.08% 每次子进程启动）**（见二）。

原始红（`build/test-tmp/hammer98/logs/h2-13.log` / `h2-6.log`，逐字）：

```
[BAD] shard=13 {"i": 161, "rc": 2, "stdout_len": 0, "stderr_len": 202, "stdout_hex": "", "stderr_raw":
  "[FAIL] mmdm-mcp: refusing: that program's --data-dir answered rc=0 without a config directory line
   (tried: D:\\...\\hammer98\\hb-pkg\\mmdm.exe); nothing was done\n", ...}
[BAD] shard=6  {"i": 212, ... 同上 ...}
```

判词与现场第 1 / 第 3 次**逐字同类**，而且 `stderr_len=202` 就是那句话本身的长度 ⇒ `refuse()` 的
`notes`（= 子进程那几行）**是空的** ⇒ **包装程序一个字都没收到**（现场那两笔的判词尾巴同样直接接空）。

### 二、丢在哪一半：子进程的"送达"，不是"读"

`py build/test-tmp/hammer98/hammer_paired.py build/mmdm.exe 1200 16` —— 每轮把同一条命令跑两次：
一次 stdout/stderr 走**管道**、一次走**真文件**，16 线程，同一台负载机。

```
[MISMATCH] {"i": 282,  "pipe": [0, 712], "file": [0, 0]}      <- 文件那一臂丢了
[MISMATCH] {"i": 1078, "pipe": [0, 0],   "file": [0, 707]}    <- 管道那一臂丢了
{"rounds": 1200, "threads": 16, "rcs": {"pipe": {"0": 1200}, "file": {"0": 1200}}, "mismatch": 2, "both_lost": 0}
```

* 两种通道**都丢过**（各一次，`rc=0`）⇒ **不是管道 / 句柄继承那一半**，是**子进程自己没把答案送出去**。
* `logs/paired.log` 里没有任何 `[INFO]` 行 ⇒ 那些字节也没落在父进程自己的 stdout 上 ⇒ 一个字都没出去。
* 同一趟里包装程序**先**成功跑过一次 `--api-json`（≈100 KB 的 JSON；否则判词会是 `--api-json` 那一句）
  ⇒ 同一个进程里"读"是好的，坏的是那次 `--data-dir` 的**送达**。
* CPython 3.14 的 Windows `subprocess` 全套读过（`_get_handles` / `_make_inheritable` /
  `_filter_handle_list` / `_execute_child` / `_close_pipe_fds` / `Handle`）：读端 `Detach()` 进 CRT fd、
  子端各关一次，没有双关；mise 3.14.7 与 3.14.6 这几段逐字节相同 ⇒ 不是它的记账错。

### 三、根因那句话（可检验）

**`rc=0`（判定是）今天不保证答案送达**：`mmdm.exe --data-dir` 那六行人话（实测 697–712 B）只写进
C++ 流缓冲，**全靠 CRT 的退出期 flush 送出去，程序自己不 flush 也不核对** —— 它是 `main()` 里
**唯一**这样的答案路径（`--api-json` `src/cli/main.cpp:262` 与 `run_operator_command`
`src/cli/main.cpp:158` 都显式 flush）。
被破坏的不变量一句话：**「判定是」必须意味着「答案已经送出去了」**；今天它可以带着零字节的答案返回 0。

确定性读数（`py build/test-tmp/hammer98/measure_flush.py build/mmdm.exe`）：

```
arm 1 (live pipe)   : rc=0 stdout=697 bytes stderr=0 bytes
arm 2 (reader gone) : rc=0 stderr=0 bytes b''      <- 答案送不出去，仍然判 0，一声不响
VERDICT: judged-yes with a lost answer
```

### 四、第二条**确定**的路（同机会吃掉别人子进程的答案）

`py build/test-tmp/hammer98/killprobe.py build/mmdm.exe`：

```
control: rc=0 stdout=712 stderr=0
kill after 0.002s: rc=1 stdout=0 stderr=0 taskkill='SUCCESS: The process with PID 718880 has been terminated.'
kill after 0.060s: rc=1 stdout=0 stderr=0 taskkill='SUCCESS: ...'
```

⇒ 按**裸 pid** 收尾会把一个完全健康的 `mmdm.exe` 打得一个字都不剩，而仓里真有这样的收尾
（`tests/test_133_the_first_windowless_host.py:249`、`tools/check_portable_host.py:503`）；
高负载下 pid 回收极快，这种"收尾"会落到**别人刚起的那个子进程**上 ⇒ 同一个"答案没到"的形状。
（现场那两笔的子进程是 `rc=0`，所以**现场那两笔不是**这条；两条路各自成立。）

### 五、已排除 / 未排除

* **现场**：`t98-mcp-can-act` 全仓只有本模块摊；同 checkout 两份整跑被 `build/test-tmp/run-all.lock` 挡住；
  **并发摊包会撞**，但撞出来是**响的**（第一版锤子自己踩到：6400 次里 21 次 `rc=2` +
  `can't open file .../mmdm-mcp.py`，见 `logs/hb-*.log`）⇒ 与现场的静默形状不是一回事（登记为测试机器
  的另一条脆弱处）。
* **通道的读那一半**：见二。
* **环境**：是**条件**不是**因**——安静时 4800 + 1200 次一发不中。
* **未排除**：子进程内部那一次为什么不让字节出去（退出期 flush 没跑 / 流没接上 / 被外力收掉）。
  钩子已就位：`build/test-tmp/hammer98/hb-pkg-instr`（同一份包装程序 + 只在"没拿到那一行"时在同进程里
  再问一次：管道一臂 + 文件一臂，写 `instr-diag-<pid>.json`）。
* **本票没落任何修复**：现场那两笔的**触发条件仍未钉死**（只在负载下约 1e-3 出现），
  按 diagnosing-bugs 的纪律在这里停下交现场，而不是凭假设改产品。
## 修复（2026-10-15，同一票）

### 六、落了什么

1. `src/cli/main.cpp` 的 `run_data_dir_command`：答案写完之后**显式 flush 并核对**
   （`the_answer_went_out`），送不出去 ⇒ **具名拒绝 rc=2**（`data dirs: the answer could not be
   written to stdout (…); nothing was done`），**不再可能"判 0 而零字节"**。这就是那条不变量：
   **判定是（rc=0）必须意味着答案已经送出去了。** 六行人话一个字节没动（正控逐字节不变）。
2. 验收注入（判据的开关，不是产品行为）：`$MMDM_DATA_DIR_ANSWER_FAULT=drop` —— 在**读它的那一处**
   （`run_data_dir_command` 开头）写清了它是什么、只注入"送达变成否"这一件事；与
   `$MMDM_CONTROL_PORT_SEND_FAULT` / `$MMDM_SESSION_HOST_CLAIM_HOLD` 同族。
3. `mcp/mmdm-mcp.py` 的 `config_dir`：拿不到那一行时 notes **永远**点名"收到几个字节"（stdout/stderr
   各几字节）并附子进程自己那几行 —— 下一次现场自解释，不再只是一句"没有那一行"。
4. 判据：`tests/test_98_mcp_can_act.py` 新增 `TheDataRootAnswerIsDeliveredTest`（4 条）：
   正控（健康 stdout 照旧 config 行 + rc=0）、注入臂（rc=2 + 具名）、**不给答案留读者**那一臂
   （不用任何注入：判的就是不变量本身）、包装程序臂（rc=2，且 notes 里有字节数与子进程那句理由）。

### 七、先红 → 后绿（原始输出）

**红**：把两处产品改动 stash 掉、用**未修复**的 exe，跑
`mise run test --no-build --allow-stale-binary --pattern test_98_mcp_can_act`
（`--allow-stale-binary` 的理由：这一趟就是要拿未修复那一版的读数）⇒
`build/test-results/20261015T115637Z-pattern-j8.txt`，`passed 36, failed 3`：

```
[FAIL] …TheDataRootAnswerIsDeliveredTest.test_an_answer_nobody_is_listening_for_is_a_named_refusal:
  AssertionError: 0 != 2 : an answer nobody could receive left rc=0 (the judged-yes with a lost answer shape):
[FAIL] …TheDataRootAnswerIsDeliveredTest.test_an_answer_that_cannot_be_written_is_a_named_refusal:
  AssertionError: b'[INFO] data mode: explicit\r\n…793 chars…' != b'' : a refusal wrote to stdout:
[FAIL] …TheDataRootAnswerIsDeliveredTest.test_the_wrapper_names_what_it_received_when_the_child_cannot_deliver:
  AssertionError: 0 != 2 : the wrapper did not refuse although the data-root answer could never be written (rc=0):
```

**绿**：`mise run build` 之后同一趟 ⇒ `build/test-results/20261015T120425Z-pattern-j8.txt`，
`passed 39, failed 0, errored 0, skipped 0, unknown 0`。
### 十、两档读数（都是修复后的 exe / 判据）

（读数都取**最后一版代码**：`drop-late` 那一臂加完之后又各跑了一遍。）

* **快档**（安静，`mise run test --no-build`）：`passed 2725, failed 0, errored 0, skipped 0, unknown 0`
  —— `build/test-results/20261015T124238Z-fast-j8.txt`。
  （加 `drop-late` 之前那一趟也是 `2724/0`：`build/test-results/20261015T122008Z-fast-j8.txt`；
  再往前被锤子压出来的那一趟里唯一那条红是
  `test_99_mcp_kill…test_a_status_answers_at_once_while_a_bounded_long_task_is_in_flight` ⇒
  `20261015T124238Z` 这一趟安静时为 **绿**。）
* **自检档**（`mise run test --no-build --tier self-test`）：`passed 260, failed 0, errored 0, skipped 0, unknown 0`
  —— `build/test-results/20261015T124518Z-self-test-j8.txt`（本票动了 `tests/test_98_mcp_can_act.py`，
  这一档必跑）。
* `mise run build` 绿（`logs/build-fix3.log`）。
* 单模块（判据那一趟）`passed 40, failed 0`：`build/test-results/20261015T123623Z-pattern-j8.txt`。


**同一把刻度的三条确定性臂**（`py build/test-tmp/hammer98/measure_flush.py build/mmdm.exe`）：

```
修前: arm 1 (live pipe)   : rc=0 stdout=697 bytes stderr=0 bytes
      arm 2 (reader gone) : rc=0 stderr=0 bytes b''      <- 判 0 配零字节、一声不响（现场形状）
修后: arm 1 (live pipe)   : rc=0 stdout=697 bytes stderr=0 bytes      <- 正控逐字节不变
      arm 2 (reader gone) : rc=2 stderr=[FAIL] data dirs: the answer could not be written to stdout
                            (stdout took none of it (errno 22: Invalid argument; failbit=1 badbit=1)); nothing was done
      arm 3 (ANSWER_FAULT=drop): rc=2 stdout=0 bytes stderr=[FAIL] data dirs: the answer could not be
                            written to stdout (stdout took none of it (errno 0: No error; failbit=1 badbit=1)); nothing was done
```

### 八、修复后的负载读数（允许还撞上，但必须每次都**响**）

* **修前**：16 分片 × 350 轮（≈3400 次调用，同机另有一趟快档在跑）撞 **2** 次，两次都**静默**
  （`stderr` 就是那句 `answered rc=0 without a config directory line`，`notes` 空 ⇒ 零字节）。
* **修后**（同一把锤子、同一个包形状）：
  * ① 16 × 300（4800 次调用，同机没有档位）：**0 次**（每片 `rcs {0: 300}`，`bad=0`）；
  * ② 16 × 250（4000 次调用，**同机另有一趟快档在跑** —— 与修前撞上时同一个条件）：
    **0 次**（`bad=0`；那趟被压着的快档自己也只红了一条"未修复那一版的 `drop-late` 臂"，
    见十一）。
  ⇒ 修后这两趟**没撞上**，所以"每次都是响的"这句在**负载读数里没有实例**；有实例的是**确定性**
  三条（arm 2 / arm 3 / 判据里那两条）：它们造的就是同一个局面（答案送不出去），修前是
  `rc=0` 配零字节，修后是**具名拒绝 rc=2**。**这一版不承诺"不再丢"，承诺的是"丢了就响"。**

### 十一、注入的两档与它的反证（第二档刚加）

`$MMDM_DATA_DIR_ANSWER_FAULT` 同一个开关两档（与 `$MMDM_CONTROL_PORT_SEND_FAULT=error,zero` 同形）：
**drop** = 一个字都送不出去；**drop-late** = 前一半送得出去、最后那一句（`[OK] …`）没送出去。
第二档是"最后一行"那道核对的反证 —— 没有它，那几行核对就是一条**没有失败路径**的守卫（§1）。

* **先红**（未修复的 exe；红线正是在一趟被锤子压着的快档里撞出来的）——
  `build/test-results/20261015T123326Z-fast-j8.txt`，`passed 2724, failed 1`：

      [FAIL] …test_an_answer_that_breaks_after_the_first_line_is_a_named_refusal:
        AssertionError: 0 != 2 : a half-delivered answer was not refused (rc=0):

* **后绿**（`mise run build` 之后）—— 见十（`passed 40, failed 0`）。

### 九、给 lead 另开那张票的两处行号（裸 pid 收尾）

* `tests/test_133_the_first_windowless_host.py:249` —— `subprocess.run(["taskkill", "/F", "/PID", str(pid)], …)`
* `tools/check_portable_host.py:503` —— 同一形状（`taskkill /F /PID`）
* 读数（`py build/test-tmp/hammer98/killprobe.py build/mmdm.exe`）：`control: rc=0 stdout=712 stderr=0`；
  `kill after 0.002s / 0.060s: rc=1 stdout=0 stderr=0 taskkill='SUCCESS: The process with PID … has been terminated.'`
  ⇒ 健康的子进程被打成一个字节都不剩；高负载下 pid 回收快，这一枪会落到别人刚起的子进程上。


