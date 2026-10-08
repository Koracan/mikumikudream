# 06: "连不上"有两种成因，接连接的上限抬大

**What to build:** `listen` 的 backlog 从 8 抬到一个合理值，并把"连不上"那句拒绝写清**两种可能**：**没人开着窗口**，或**端口一时收不下**。今天两者被同一句话吞掉，agent 既会白等也会误判。扫描实测：64 并发就开始掉、400 并发掉掉约 350，而且空闲与占住两种状态逐格相同——所以这不是窗口线程的问题，是收连接那一侧的容量。

**Blocked by:** None（can start immediately）

**Status:** done（本分支只有**包装程序那一半**：两种成因分开说 + 不重试；端口那一侧（backlog 抬大 + 超限那条具名拒绝必然送达）在 `impl/tf2-wire`，它那两条读数以那条 lane 的票面为准）

- [ ] backlog 抬大（它不在三条声明限额里，契约上不可见）；64 / 100 / 200 / 400 并发下的失败率明显下降，判据从一次真跑里读 —— **不在本分支**（`impl/tf2-wire` 那一半）
- [x] 两句拒绝各自具名，并且各有一条判据能造出它（没人开窗口 / 端口一时收不下）—— **包装程序这一侧**：连不上那句拒绝现在两种成因都说，两条判据各判一句（成因一 = 端口文件不在；成因二 = 端口文件指着一位没人监听的端口，两种可能都还在）。端口那一侧那句"超限那条具名拒绝必然送达"在 `impl/tf2-wire`
- [x] 不新增重试：拒绝仍然具名、不静默重试 —— 新判据 `test_one_call_connects_once_and_never_retries`（源码那一半：只有一个 `create_connection` 且不在任何循环里；行为那一半：一次调用打到假端口上的连接数 == 1）
- [ ] 反证：把上限改回 8 ⇒ 那条判据必须红 —— **不在本分支**（backlog 那一半）；本分支的反证是"把连不上那句改回旧措辞 ⇒ 成因二那条红，并点出缺的是哪一半成因"
- [x] 产品字节：否（没有一个产物字节；改的是包装程序那句拒绝的措辞 —— 它在包里那份 `mcp/mmdm-mcp.py` 里，所以它确实进包，见 ## Comments）

## Comments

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
