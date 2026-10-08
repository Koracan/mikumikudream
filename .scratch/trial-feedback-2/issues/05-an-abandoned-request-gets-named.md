# 05: 没人要的活被点名

**What to build:** 调用方消失（进程被杀、终端被关、harness 收刀）**不取消**那条活——取消的出口永远只有 `kill`——但它必须**看得见**。端口线程每个 tick 对"答案还没写出去"的连接做一次**非阻塞 peek**：对端关掉写的那一半立刻读得到 EOF，于是那条请求被标成无主，这个事实进 `status` 的答案，并且**可分地**进端口自己那组计数。今天端口察觉不到：对端的 FIN 躺在收队列里没人读，答案照写进一条没人读的连接、还计入 `delivered`。

**Blocked by:** 04（它给 `status` 加字段与计数，那张先落地）

**Status:** done（分支 impl/tf2-wire，提交 315eba3；票面这一份与证据随其后一次提交，验收证据见文末 ## Comments）

- [x] 从**一次真跑**的读数里能读到"有没有无主的活"（不靠读源码）；队列里排着的那类同样算
- [x] 计数**可分**（无主 / 写不出去 / 没人收 各是各的），与既有那组计数同侧读法
- [x] 反证：摘掉 peek ⇒ 必须红；反证二：正常路径（回完即关）不许留下任何新日志、新计数
- [x] 与票 07 互相点名：这张管"谁还在等"，那张管"写不出去要有名字"；两张最好接着做（同一段收尾路径）
- [x] 产品字节：否

## Comments

**落地**（提交 `315eba3`）

- `notice_abandoned_requests()`（端口线程每个 tick，紧跟在 `hand_requests_over()` 之后）：对 `answer_pending && !answered` 的连接做一次 `recv(MSG_PEEK, 1)` —— **读到 0 字节**（对端关掉了写的那一半）才把那条请求标成无主；读到字节一律**不消费**；`WSAEWOULDBLOCK` 与别的错误什么都不做（不在这条路上新造死法）。每条连接只 peek 到一次（`Client::abandoned` 置上就不再 syscall）。
- **覆盖面**：这个事实带着 `sequence` 走两条路 —— 还在排队的（`PendingRequest::abandoned`，进队列）与正在跑的（`RunningRequest::abandoned`，窗口线程取件时从 `PendingRequest` 带过来），端口线程按 `sequence` 找得到它。
- **读数两处，各司其职**：`queue.abandoned` = 端口线程自己那组计数里**累计**发现过的条数（与 `delivered` / `undelivered` / `dropped` 同侧同读法）；`control.abandoned` = 控制类回答里**此刻**无主的条数（在跑 + 排着）。声明表 `control_port_control_block_fields()` 的 meaning 写清「无主（abandoned） / 写不出去（dropped） / 没人收（undelivered）」各是各的数。
- 既有语义一个字没改：答案照旧写出去（对端可能只是半关、还在读），`delivered` 的读法不动，正常路径（回完即关）不留新日志、不动新计数。
- 判据都从**一次真跑**里读（不读源码），并且**复用了票 04 那台被死循环卡住的窗口**：`window_cold_starts=21/21`，`tests/run_all_collect.py` 的预算表**没动**（所以没有自检档读数要贴）。

**验收读数（原始输出）**

1. `mise run test --pattern "test_92_control_port.py|test_99_mcp_kill.py"`
   → `passed 172, failed 0, errored 0, skipped 0, unknown 0`（elapsed 48.5s；test_92 cases=149 / 21 冷启，test_99 cases=23 / 1 冷启）
   结果文件 `build/test-results/20261008T181102Z-pattern-j8.txt`
2. `mise run test --no-build --pattern "test_84_api_json_exit.py"`
   → `passed 103, failed 0, errored 0, skipped 0`（elapsed 5.3s）`build/test-results/20261008T180313Z-pattern-j8.txt`

**反证一：摘掉 peek**（`wire_tick` 里那一行不调）→ `passed 146, failed 3`，结果文件 `build/test-results/20261008T180502Z-pattern-j8.txt`，点名的两句是

```
test_a_status_names_the_queued_request_nobody_is_waiting_for: ['control.abandoned=0: nobody is named as unowned although a caller went away (expected at least 1)', "queue.abandoned=0: the port's own counter does not say it found a caller gone (expected at least 1)"]
test_the_two_abandoned_readings_are_two_different_things: AssertionError: 0 not greater than or equal to 1 : the cumulative reading forgot the caller that went away: {'…', 'cleared': 3, 'abandoned': 0, 'depth': 0, …}
```

还原 ⇒ 上面第 1 条的 `passed 172`。（顺带一条读数：那一跑里 `cleared: 3` —— 两条普通请求 + 那条无主的，说明它确实是**排在队伍里**被 kill 清掉的。）

**反证二：正常路径不许动任何一格**（常驻判据 `TheClientGetsAResponseTest.test_the_normal_path_leaves_no_unowned_reading_and_no_new_warning`：发一条普通请求、读到答案、回完即关 ⇒ `queue.abandoned` 前后不变且为零、`control.abandoned` 为零、端口自己那行 `[WARN] control_port:` 不多一行）。它的**负控**是让 peek 把每一条"还没写出去"的连接都当成 EOF：`passed 146, failed 3`（`build/test-results/20261008T180901Z-pattern-j8.txt`），点名的是

```
test_the_normal_path_leaves_no_unowned_reading_and_no_new_warning: AssertionError: 2 != 1 : an ordinary request (answer read, connection closed by the port) moved the 'nobody is waiting' counter: {'…', 'abandoned': 1, …} -> {'…', 'abandoned': 2, …}
```

还原 ⇒ 上面第 1 条的 `passed 172`。

**这一跑里同时判到的两条读数**（同一台窗口、同一条 status）：`control.abandoned == 1` 与 `queue.abandoned >= 1`，队列 `depth` 从二变三（peek 读走一个字节都没有），`control.running` 照旧点名那段死循环；kill 之后"此刻"那一格回零、"累计"那一格不回落。

**票外的一件仪器修复**（单独提交 `e3ea1c1`）：`tests/test_99_mcp_kill.py` 的 `setUpClass` 抛出去时 `tearDownClass` 不跑，留下的 `mmdm_gui.exe` 会锁住 `build/mmdm_gui.exe`（下一次链接 LNK1104）。修法是把那段剧情搬进 `scenario()`、`setUpClass` 包一层 try/except，任何逃出去的异常先把 `Port` 收掉再原样抛出。反证：同一处临时加一句 raise ⇒ 有回收时进程表里没有 `mmdm_gui`、把那句 `cls.port.close()` 摘掉时留着 PID 260060（已收掉并复原）。

**票 01 的第三处**（单独提交 `e93ca0b`）：`tools/control_port_prose.md` 的「## One conversation」一节原来写着"半关是结束一条请求的正常办法"，改成"一次请求 = 连上、发紧凑 JSON + NUL、不半关、读到答案的结尾"，并说清半关仍被端口接受、但它不是客户端该用的形状（半关之后闲下来的连接会被环境拆掉，要等的答案就丢在传输里）。验收：`mise run test --no-build --pattern "test_84_api_json_exit.py"` ⇒ `passed 103, failed 0`（`build/test-results/20261008T181205Z-pattern-j8.txt`）；散文零数字、零表格行由那一族钉着。`.scratch/trial-feedback-2/issues/01-*.md` 未动（那一份由另一条 lane 收尾）。

**如实记一条偶发**：这一轮里 `TheKillCancelsTheCancellableLongWorkTest.test_the_cancelled_export_installed_nothing` 在**满载**的那一跑红过一次（`build/test-results/20261008T180131Z-pattern-j8.txt`：kill 落在 `running_ms=85`，那段烘焙仍把产物装上了）。它是一条**时间窗**判据（协作取消要在下一个进度界到之前生效），单独连跑三次都绿（`Ran 5 tests … OK` ×3），本票没改它、也没放宽它 —— 记在这里供集成期判断。

**不属于本票的那一半**：`mcp/mmdm-mcp.py` 的用法文本与 `tools/skill_prose.md` 那句分工（另一条 lane）；`control_port_prose.md` 里的数一律由出口渲染（本票没往散文里写任何数字）。
