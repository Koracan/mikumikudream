# 07: 连接中途发送失败要有名字

**What to build:** `write_clients()` 里有两条**静默**的关连接路：`send()` 返回**非 WOWOULDBLOCK 的错误**（例如内存压力下的 `WSAENOBUFS`）、
以及 `send()` 返回 **0 字节** —— 两条都直接 `client.dead = true` 然后 break，**不打日志、不计数**。
给它们名字：一行点名理由的 stderr（照同一份文件里发送超时那行 `[WARN] control_port: …` 的口径，把 `WSAGetLastError()` 的值带出来），
外加一个**可分**的计数（「错误」与「0 字节发送」分开），并让它出现在端口报出来的那组计数里（与 `dropped` / `undelivered` 同侧的读法）。

**Status:** done（分支 impl/tf2-wire，提交 e95533b；票面这一份与证据随其后一次提交，验收证据见文末 ## Comments）

- [x] 两条路各自有名字且**可分**：错误那条把 `WSAGetLastError()` 的数值带进那行字；0 字节那条单独说（没有合成一句含糊的「写失败」）
- [x] 计数出现在**可观测的出口**里，并且一条判据能从**一次真跑**里把它读出来（不是靠读源码）
- [x] 反证：两条路各真的发生一次（照 `MMDM_CONTROL_PORT_MODAL` 那种无头注入的先例做可控注入）⇒ 判据红；摘掉名字后同样红。三档原始输出见下
- [x] 三个限额的数值与判定点**一个字不动**；正常路径（回完即关）**不许**留下任何新日志、新计数
- [x] 判据在快档跑（这一族需要一台**带注入**启动的窗口 ⇒ 预算表 `test_92_control_port` 21 → 22，自检档读数见下）

## Comments

**落地**（提交 `e95533b`）

- 两条路各一行自己点名的 `[WARN] control_port: …`（口径照发送超时那行：**理由 + 已经写到哪儿为止 + "; the connection was dropped"** + `fflush`）：错误那一行带 `Win32 error %d`（`WSAGetLastError()` 的值），0 字节那一行**单独**说（它没有错误码，也不许被折进上面那句）。
- 计数：`queue.send_errors` / `queue.send_zero` 各一格（在端口报出来的那组计数里、与 `undelivered` 同侧读法）；两条都**另加**进 `dropped` —— 「写不出去」仍然有一个总数，而"是哪一种写不出去"也读得出来。`test_92` 的 `QUEUE_FIELDS` 跟着长了两格。
- 可控注入（照 `$MMDM_CONTROL_PORT_MODAL` 的先例）：`$MMDM_CONTROL_PORT_SEND_FAULT=error,zero` 是一列、按顺序**各放一枪**（第一次能放的那一次 `send()` 用掉头一档）：`error` 那一枪报 `WSAENOBUFS`(10055)，`zero` 那一枪报 0 字节。它在端口线程起来**之前**读一次（只由端口线程读），所以同一台窗口随后还能正常服务。
- 判据新一族 `TheSendFailureHasANameTest`（@ `tests/test_92_control_port.py`）：三条请求 + 一条读计数的普通请求。三样读数互相钉 —— **那行字里"写到哪儿为止"的数 == 对端真收到的字节数**，而且**小于整条答案的字节数**（那才是"半截"）；0 字节那条必须单独一行；两格计数各 1、且它们的和 == `dropped`；注入放完之后那一条正常请求不许留下任何新行、新计数。
- 顺手改正一处**过时注释**（票 06 第二笔落地时漏掉的）：`Client::refused_unfinished` 那句原来写着"名额用完那条拒绝的收尾今天一个字都不动"，现在它走的是同一条收尾路。
- 三个限额的数值与判定点一个字没动；注入那几处以注释写明它是**判据的开关**，不是产品行为。

**实测读数**（一次性脚本 `build/test-tmp/t11-control-port/send-fault-readings.py`，跑完即弃、不进仓）

```
port=4202  injection=error,zero
request #1 -> 0 bytes back, ends with NUL: False   （error 那一枪：对端手里是半截响应）
request #2 -> 0 bytes back, ends with NUL: False   （zero 那一枪）
request #3 -> 1213 bytes back, ends with NUL: True （注入放完 ⇒ 正常一条，完整答案）
WARN  [WARN] control_port: a response could not be written (0 of 1213 bytes were on the wire, Win32 error 10055); the connection was dropped
WARN  [WARN] control_port: a response stopped at a zero-byte send (0 of 1213 bytes were on the wire); the connection was dropped
counters  window.dropped=2  {"…", "delivered": 3, "undelivered": 0, "send_errors": 1, "send_zero": 1, "abandoned": 0, "depth": 0, …}
warn lines after the ordinary request: 2
```

（两行各自的"0 of N"与对端真收到的 0 字节**相等**，而且 N > 0 ⇒ 对端拿到的确实不是整条答案。`dropped` 这个总数一直报在**窗口**那一块读数里，两条新路的细分报在 `queue` 那一块 —— 一封普通答案里两块同时在，所以那条 `dropped == send_errors + send_zero` 的判据是在**同一次真跑**里读出来的。）

**验收读数**

1. `mise run test --pattern "test_92_control_port.py|test_99_mcp_kill.py"`
   → `passed 177, failed 0, errored 0, skipped 0, unknown 0`（elapsed 51.2s；test_92 cases=154 / **window_cold_starts=22 / 预算 22**，test_99 cases=23 / 1）
   结果文件 `build/test-results/20261008T184445Z-pattern-j8.txt`
2. `mise run test --tier self-test --no-build --pattern "test_run_all_cold_start_budget.py"`
   → `passed 9, failed 0`（`build/test-results/20261008T184502Z-pattern-j8.txt`）
   （`tests/run_all_collect.py` 只动 `test_92_control_port` 那一行：21 → 22，理由写在那一行的说明里：注入是**启动开关**，这一族必须自己起一台带注入的窗口，上面那些窗口没有一台能带它。）

**反证（三档原始输出）**

- ① 摘掉 `++counters.send_errors` ⇒ 红的是
  `AssertionError: 0 != 1 : queue.send_errors=0: exactly one send failed with an error on this window (the injected one): {'…', 'send_errors': 0, 'send_zero': 1, …}`；还原 ⇒ `Ran 4 tests … OK`。
- ② 摘掉 0 字节那一行 ⇒ 红的是
  `AssertionError: 0 != 1 : a zero-byte send has to be said on a line of its own (folding both deaths into one vague 'the write failed' is what this criterion is against); the lines it has: ['[WARN] control_port: a response could not be written (0 of 1215 bytes were on the wire, Win32 error 10055); the connection was dropped']`
  —— 同一跑里错误那一档与计数那两条**仍然绿**（"可分"不是"一起红"）；还原 ⇒ `Ran 4 tests … OK`。
- ③ 正常路径那条的反证：把注入换成 `error,zero,error` ⇒ 第三条请求也被截断、第三行出现、`send_errors` 变 2 / `dropped` 变 3，判据红的写的是
  `the ordinary request after the injections left a new warning line on the window's stderr`；改回 `error,zero` ⇒ `Ran 4 tests … OK`。

**与票 05 互相点名**：这张管"写不出去要有名字"，那张管"谁还在等"（`queue.abandoned`）。两条路都在同一段收尾路径上，`queue` 那一块现在把三件事分开报：`send_errors` / `send_zero`（写不出去）、`undelivered`（没人收）、`abandoned`（没人等）。
