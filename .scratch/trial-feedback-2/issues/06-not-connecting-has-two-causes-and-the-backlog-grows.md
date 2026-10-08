# 06: "连不上"有两种成因，接连接的上限抬大

**What to build:** `listen` 的 backlog 从 8 抬到一个合理值，并把"连不上"那句拒绝写清**两种可能**：**没人开着窗口**，或**端口一时收不下**。今天两者被同一句话吞掉，agent 既会白等也会误判。扫描实测：64 并发就开始掉、400 并发掉掉约 350，而且空闲与占住两种状态逐格相同——所以这不是窗口线程的问题，是收连接那一侧的容量。

**Blocked by:** None（can start immediately）

**Status:** done（分支 impl/tf2-wire，提交 9723191 + 9cd59f3；票面这一份与证据随其后一次提交，验收证据见文末 ## Comments）

- [x] backlog 抬大（它不在三条声明限额里，契约上不可见）；64 / 100 / 200 / 400 并发下的失败率明显下降，判据从一次真跑里读
- [x] 端口这一侧的"端口一时收不下"那句具名拒绝（`32 connections are already open…`）**必然送达**，并且有一条判据能造出它（改前送达 ~75% / 改后 100%，见下）—— 超出上限的那些拿到的确实是一句**具名拒绝**，不是裸 RST。把"没人开着窗口"与"端口一时收不下"**两种成因分开说**的那半句住在包装程序 `mcp/mmdm-mcp.py` 里，**不在本分支**（另一条 lane）
- [x] 不新增重试：拒绝仍然具名、不静默重试
- [x] 反证：把上限改回 8 ⇒ 那条判据必须红
- [x] 产品字节：否

## Comments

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

**不属于本票的那一半**：`mcp/mmdm-mcp.py` 里"连不上"那句拒绝要写清两种成因（没人开着窗口 / 端口一时收不下）—— 包装程序不是我的文件，由另一条 lane 做。
