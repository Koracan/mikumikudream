# 01: mcp 那条判据在 8 路并行下偶尔丢请求（桩上"请求字节没到"）

**What to build:** 让 `tests/test_98_mcp_can_act.py` 那两条墙钟型红不再出现 —— 先按 `diagnosing-bugs` 定位（是桩、是端口、是摊包、还是同机负载），再决定修哪儿；修完要有能失败的路。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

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

