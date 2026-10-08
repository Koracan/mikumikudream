# 06: "连不上"有两种成因，接连接的上限抬大

**What to build:** `listen` 的 backlog 从 8 抬到一个合理值，并把"连不上"那句拒绝写清**两种可能**：**没人开着窗口**，或**端口一时收不下**。今天两者被同一句话吞掉，agent 既会白等也会误判。扫描实测：64 并发就开始掉、400 并发掉掉约 350，而且空闲与占住两种状态逐格相同——所以这不是窗口线程的问题，是收连接那一侧的容量。

**Blocked by:** None（can start immediately）

**Status:** done（两半都已合入 master：端口那一侧 = backlog `SOMAXCONN` + 超限那条具名拒绝必然送达（`impl/tf2-wire`，9723191 / 9cd59f3）；包装程序那一侧 = "连不上"那句拒绝写清两种成因 + 不重试（`impl/tf2-client`，9114297）；验收证据见文末 ## Comments）

- [x] backlog 抬大（它不在三条声明限额里，契约上不可见）；64 / 100 / 200 / 400 并发下的失败率明显下降，判据从一次真跑里读
- [x] 两句拒绝各自具名，并且各有一条判据能造出它（没人开窗口 / 端口一时收不下）：端口这一侧"超限那条具名拒绝"**必然送达**（改前 ~75% / 改后 100%，见下），超出上限的那些拿到的是一句**具名拒绝**而不是裸 RST；"两种成因分开说"那半句住在包装程序 `mcp/mmdm-mcp.py`（`impl/tf2-client`，见文末第二节）
- [x] 不新增重试：拒绝仍然具名、不静默重试
- [x] 反证：把上限改回 8 ⇒ 那条判据必须红（端口那一侧）；包装程序那一侧的反证是"把连不上那句改回旧措辞 ⇒ 成因二那条红并点名缺的是哪一半成因"
- [x] 产品字节：否

## Comments：端口那一侧（`impl/tf2-wire`）

**落地**（提交 `9723191`）

- `::listen(opened, 8)` → `::listen(opened, SOMAXCONN)`：backlog 是**收连接那一侧的容量**，不是这条线的契约（`control_port_limit_fields()` 一个字没动）。用内核自己的上限，而不是我们自己再钉一个数；端口自己那个"同时在挂 32 条"仍然是唯一**有名字**的上限（超出它的那些会被具名拒绝，不是连不上）。
- 新增容量判据（`TheThreeLimitsExistTest.test_a_burst_of_concurrent_connections_is_not_refused_by_the_kernel`）：64 / 100 / 200 / 400 四档**同时**发出去的裸连接，读 `connect()` 抛 OSError 的条数（必须为零），并且把"端口收下了但没跑"的具名拒绝分开数（400 那一档必须 > 0：上限仍然咬得住）。它折进**既有那台窗口**（`window_cold_starts=21/21`），所以 `tests/run_all_collect.py` 的预算表**没动**、也没有自检档读数要贴。
- 没有新增任何重试。

**实测读数**（一次性脚本 `build/test-tmp/t11-control-port/burst-readings.py`，跑完即弃、不进仓；每一档 = attempted / connect_failures / refusals / answers / unreadable）

```
backlog=8（改前）
level=64   attempted=64   connect_failures=12   refusals=0   answers=52   unreadable=0
level=100  attempted=100  connect_failures=46   refusals=0   answers=54   unreadable=0
level=200  attempted=200  connect_failures=141  refusals=0   answers=59   unreadable=0
level=400  attempted=400  connect_failures=342  refusals=0   answers=58   unreadable=0
        first connect failure: ConnectionRefusedError: [WinError 10061] 由于目标计算机积极拒绝，无法连接。
backlog=SOMAXCONN（改后）
level=64   attempted=64   connect_failures=0    refusals=11   answers=32   unreadable=21
level=100  attempted=100  connect_failures=0    refusals=40   answers=32   unreadable=28
level=200  attempted=200  connect_failures=0    refusals=167  answers=32   unreadable=1
level=400  attempted=400  connect_failures=0    refusals=238  answers=64   unreadable=98
```

**为什么是这个数**：8 那一档从 64 条并发就开始掉（12/64），400 条掉 342；要让 400 条一条都不掉，accept 队列就不能由我们自己钉一个数，所以取 `SOMAXCONN`（这个平台上就是内核自己的上限）。

**验收读数**

1. `mise run test --pattern "test_92_control_port.py|test_99_mcp_kill.py"`
   → `passed 173, failed 0, errored 0, skipped 0, unknown 0`（elapsed 50.0s；test_92 cases=150 / 21 冷启，test_99 cases=23 / 1 冷启）
   结果文件 `build/test-results/20261008T182207Z-pattern-j8.txt`

**反证：把 backlog 改回 8 重建** → `passed 149, failed 1`，结果文件 `build/test-results/20261008T182000Z-pattern-j8.txt`，点名的就是那一列读数：

```
[FAIL] test_a_burst_of_concurrent_connections_is_not_refused_by_the_kernel: the four levels:
 {"64": {"attempted": 64, "connected": 52, "connect_failures": 12, "refusals": 0, "answers": 52, "unreadable": 0},
  "100": {… "connect_failures": 46, …}, "200": {… "connect_failures": 141, …}, "400": {… "connect_failures": 342, …}}
```

还原（`SOMAXCONN`）⇒ 上面第 1 条的 `passed 173`。

**第二次提交 `9cd59f3`：超限那条具名拒绝要送达**（它让上面那条验收成立）

- 成因（实测隔离）：backlog 抬大之后四档里还有一批 `unreadable` —— 连上了、只拿到 RST 而不是那句具名拒绝（400 那一档 98 条、64 那一档 21 条）。隔离实测（同一个 burst，但每条连接**只连上、只读、不发请求**）⇒ 四百条里**零条 RST**、四百条全拿到那句 "32 connections are already open on this port; this one was not run; nothing was done"。也就是说这条拒绝的**送达**取决于"端口关连接的时候收缓冲里还有没有没读的字节"：超限那条分支**从不读请求**，带着那些字节 close 会被系统换成 RST，刚写出去的拒绝被冲掉。这不是新机制、也不是新限额 —— **票 10 已经给"客户端超时"那条具名拒绝用过同一条路**。
- 修法：`accept_new()` 那条"名额用完了"的分支跟着 `timeout_clients()` 走**同一条收尾路** —— `clients.back().refused_unfinished = true` ⇒ `write_clients()` 把那句话写完先半关发送那一半（`SD_SEND`），`drain_client()` 再把入站读干才关。没有第二条收尾路。
- 判据跟着加两档断言：超限那些拿到的必须是那句**具名拒绝**（`refused` + `exit_code 2` + 点名上限），而且 `unreadable` 那一列必须归零（剩下的每一条都点名出来）。

读数（每一档 = attempted / connect_failures / refusals / answers / bad_refusals / unreadable）

```
改前（SOMAXCONN，无 drain）
level=64   attempted=64   connect_failures=0   refusals=11   answers=32   bad_refusals=0   unreadable=21
level=100  attempted=100  connect_failures=0   refusals=40   answers=32   bad_refusals=0   unreadable=28
level=200  attempted=200  connect_failures=0   refusals=167  answers=32   bad_refusals=0   unreadable=1
level=400  attempted=400  connect_failures=0   refusals=238  answers=64   bad_refusals=0   unreadable=98
改后（9cd59f3）
level=64   attempted=64   connect_failures=0   refusals=32   answers=32   bad_refusals=0   unreadable=0
level=100  attempted=100  connect_failures=0   refusals=76   answers=24   bad_refusals=0   unreadable=0
level=200  attempted=200  connect_failures=0   refusals=200  answers=0    bad_refusals=0   unreadable=0
level=400  attempted=400  connect_failures=0   refusals=368  answers=32   bad_refusals=0   unreadable=0
```

**它的反证**：把 `refused_unfinished` 那一句摘掉重建 ⇒ `passed 149, failed 1`（`build/test-results/20261008T182725Z-pattern-j8.txt`），点名

```
400 concurrent connections: 88 of them connected and then got no whole answer at all
(ConnectionResetError: [WinError 10054] 远程主机强迫关闭了一个现有的连接。) - the refusal written for
them was replaced by a reset, so the caller sees a bare socket error instead of the named refusal
```

还原 ⇒ `passed 173, failed 0`（`build/test-results/20261008T182919Z-pattern-j8.txt`）。三个限额的数值与判定点一个字没动；正常路径（回完即关）零新日志零新计数；窗口预算仍 21/21。

**本票的另一半**：`mcp/mmdm-mcp.py` 里"连不上"那句拒绝要写清两种成因（没人开着窗口 / 端口一时收不下）—— 包装程序不是端口那一侧的文件，由包装程序那一侧落地，证据见下面第二节。

---

## Comments：包装程序那一侧（`impl/tf2-client`）

**分支** `impl/tf2-client`，**提交** `9114297`（trial-feedback-2 06（包装程序这一半）：连不上那句拒绝写清两种成因，且不重试）。端口那一侧的 backlog + 送达是 `impl/tf2-wire` 的地盘，本分支一个字都没动端口那一侧。

**改了什么**（`mcp/mmdm-mcp.py` 的 `exchange()` 里 `create_connection` 失败那条）：

```
[FAIL] mmdm-mcp: refusing: the control port at 127.0.0.1:1 did not take this connection ([WinError 10061] 由于目标计算机积极拒绝，无法连接。): either no live window is publishing it (that file may be left over from a window that is gone), or the port cannot take this connection right now (its listen queue is full, or it refused this connection) (tried: …\config\control-port.json); nothing was done
        the last window to publish a port file was pid 424242
```

（上面这一行是判据那条构造的真跑读数：rc=2、stdout 空、地址:端口 `127.0.0.1:1`、`tried` 那条路、pid `424242`、操作系统自己那几句都还在。旧句子只有 `nothing is listening at 127.0.0.1:1 (…)` —— 两种成因被吞成一句。）两句里的标记是判据的元素：`no live window` 与 `cannot take this connection`；`no live window is publishing a control port` 那句与"端口文件不在"那条拒绝**同一个意思、同一个写法**（成因一在两处都这么点名）。

**判据（`tests/test_97_mcp_skeleton.py`，包装程序当外部工具那条缝；预算仍 1、不新起窗口）**

* 成因一：既有 `test_without_a_port_file_it_refuses_by_name_and_never_looks_like_a_reading` 加一句 —— 那句点的就是"没有活着的窗口在发布控制端口"（`no live window is publishing a control port`）；
* 成因二：既有 `test_a_port_file_that_points_at_nobody_refuses_by_name`（端口文件指着一位没人监听的端口）加判：两种成因的标记都在、地址:端口在、pid 在、操作系统自己那句的**前缀**也在（判据自己复现一次那个异常取 `[WinError 10061]` 这一节 —— 这样它不用写死平台与语言）；
* 不重试：新 `test_one_call_connects_once_and_never_retries`，两半合起来 ——
  * 源码那一半：`mcp/mmdm-mcp.py` 里只有**一个** `create_connection`，而且它不在任何 `For` / `While` 里（重试的写法就是把它放进循环）；AST 读法沿用本模块既有那条（`test_no_timeout_is_set_on_the_socket_at_all`）；
  * 行为那一半：一次 `status` 打到假端口上的连接数 == 1（一个连接 = 一条请求）。

**绿（原始输出）**

```
$ mise exec -- python -m unittest -v tests.test_97_mcp_skeleton.NoLiveWindowTest
test_a_port_file_that_points_at_nobody_refuses_by_name … ok
test_help_names_what_it_looked_the_name_up_in … ok
test_list_and_help_work_without_a_live_window_and_send_not_a_single_request … ok
test_one_call_connects_once_and_never_retries … ok
test_the_operator_list_defaults_to_the_visible_ones … ok
test_without_a_port_file_it_refuses_by_name_and_never_looks_like_a_reading … ok
Ran 6 tests in 8.432s
OK
```

验收：

```
$ mise run test --no-build --pattern "test_97_mcp_skeleton.py"
[RESULT] passed 29, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T185515Z-pattern-j8.txt
[MODULE] module=test_97_mcp_skeleton cases=29 blocks=1 window_cold_starts=1 window_cold_start_budget=1
[OK] tests
```

**反证（红 → 还原 → 绿）**：把那句改回旧措辞（只报 `nothing is listening at <地址:端口>`，别的都不动）：

```
test_a_port_file_that_points_at_nobody_refuses_by_name … FAIL
AssertionError: 'no live window' not found in '[MCP] window pid=424242 … [FAIL] mmdm-mcp: refusing: nothing is listening at 127.0.0.1:1 ([WinError 10061] …) (tried: …); nothing was done
        the last window to publish a port file was pid 424242' : the refusal does not name the first cause (no live window is publishing it): …
test_without_a_port_file_it_refuses_by_name_and_never_looks_like_a_reading … ok
Ran 6 tests in 6.551s
FAILED (failures=1)
```

（判词点名缺的就是**成因那一半**；成因一那条仍绿 —— 它管的是另一句、另一条成因。还原之后 29/0，见上面那条验收。）

**队列满那个构造：这台机器上不肯拒绝（如实报告）**

要造的"端口这一刻收不下"那条路，我先试了监听队列满的假监听（`listen(sock, 1)` 之后连开几条连接但不 `accept`）：

```
$ mise exec -- python build/test-tmp/t91-probe/backlog.py
listening on 13355
pre-connect 0 queued
pre-connect 1 refused: timed out
the wrapper-like connect: REFUSED -> TimeoutError timed out
```

也就是：队列满时这台机器**不是**立刻拒绝，而是把 SYN 挂着（第二条 2 s 就 `TimeoutError`）。包装程序那条路 `settimeout(None)`（真正的出口是 kill），所以那一条构造会让它**挂着**而不是立刻具名拒绝 —— 那不是一条能判的构造（也正因为它挂着，`connect` 失败那条路上"试了几次"从监听那一侧**数不到**：没人监听的端口不计数、队列满又不断言）。

所以成因二那条判据用的是**指着一位没人监听的端口**（`LOSING_PORT = 1`，既有那条构造）：那条路上操作系统自己说的是 `actively refused`（`[WinError 10061]`），它就是"端口这一刻收不下这条连接"那一半的现场证据；而那句拒绝现在**两种可能都说** —— 谁也没法从一次失败里分辨是"窗口不在了"还是"端口收不下"，所以句子必须把两种都交给 agent。

**没做／边界**

* **backlog 抬大**与那两条并发读数：`impl/tf2-wire` 那一半（本分支一个字没动 `src/gui/control_port.cpp` 或那三条声明限额）。
* **失败那条路上的"连接尝试数"**：没有一条便宜且确定的构造（见上），所以"不重试"由源码那一半 + 成功路上"一次调用一个连接"两半合起来判；**反证**在源码那一半上是确定的（把 `create_connection` 放进循环 ⇒ 那条判据红）。
* `test_98_mcp_can_act.py` 在改完之后又跑了一次（那一族也经包装程序）：33/0（`20261008T190835Z-pattern-j8.txt`）。`test_99_mcp_kill.py` 没跑（它是另一条 lane 的文件，且那一族有 300 s 级的等待，我在一次合并跑里等到判据自己的时间上限就停了 —— 那句措辞与 kill 那几条无关：它们判的是端口的回应与命令行的三句拒绝）。
