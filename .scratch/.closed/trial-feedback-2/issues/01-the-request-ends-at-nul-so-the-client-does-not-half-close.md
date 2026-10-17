# 01: 请求以 NUL 结尾就够：客户端不半关

**What to build:** 包装程序的一次请求 = 连上、发"紧凑 JSON + NUL"、**不半关**、读到 EOF。端口那一侧本来就认 NUL 结尾（半关只是它接受的另一种结束方式），所以这是删掉一次多余的系统调用，不是新形状。改完之后，**一条要等两分钟以上的请求不再丢答案**：今天它会在整整 120.0 s 上被环境拆掉（半关 + 空闲才被拆，不半关空等 700 s 无事），客户端收到一句"the control port at … stopped answering"，而端口照跑到底、把答案写进一条没人读的连接。这条形状只写一处（包内那份控制端口文档），并且有判据看着。

**Blocked by:** None（can start immediately）

**Status:** done（合入 master：包装程序那一半 + 两条判据 = `impl/tf2-client` 3a3f124（合入 3e28186）；裸客户端那一半与包内文档那一节 = `impl/tf2-wire` 175ffd7 + e93ca0b（合入 b57f62a）。验收证据见文末 ## Comments）

- [x] 一次请求只靠 NUL 结尾就结束：客户端发完"紧凑 JSON + NUL"**不半关**，端口照常收、照常排队、照常答（线那一侧一个字节都不改）
- [x] 快档、秒级那条形状判据：把客户端指向一个**只收不答**的假服务端，断言它在写出答案之前**看不到 EOF**。今天这条会红（半关的客户端会立刻把 EOF 送过去），改完是绿
- [x] 全量档、真窗口那条：真端口 + 一条超过 120 s 的活，**排队中的**那条请求必须拿到答案，且端口自报的 `queue.waited_ms` 大于 120000；今天的实测是客户端在 120.0 s 死、不半关的客户端 212.3 s 拿到答案 —— **绿的那次读数：长活 220.4 s、`waited_ms=219751`（第一条本身只等了 59 ms）**
- [x] 包内那份控制端口文档的**客户端形状**一节改成这条，并且只有这一处写它（那份文档仍是客户端形状的唯一来源）—— 由 `impl/tf2-wire` 落地（提交 `e93ca0b`）：散文源 `tools/control_port_prose.md` 的「## One conversation」一节改成「连上 → 发紧凑 JSON + NUL → **不半关** → 读到答案的结尾；请求的结束就是那个 NUL 字节」，并写清半关仍被端口接受（既有行为不变）但不是客户端该用的形状、代价是半关后闲下来的连接会被环境拆掉；零数字、零表格行、标题未动，渲染那一族（`test_84_api_json_exit.py`）103/0。证据见文末「裸客户端与包内文档那一半」
- [x] 照 ADR-0034（请求以 NUL 结尾就够：客户端不半关）实现；包内那份控制端口文档那句指向它，三条实测与"为什么拆根因而不用心跳"的裁决已经住在那一份里，本票不另写第二份（**这一份提交做的是包装程序那一半**：删掉那次 `shutdown(SHUT_WR)`，docstring 改成新形状并点名包内那份文档与 ADR-0034 是这条形状的唯一住处；包内文档那一节本身由 `impl/tf2-wire` 改，证据在那边）
- [x] 仓里那套共用同一形状的裸 socket 客户端跟着改；"包装程序与裸客户端逐字节相同"那条既有判据仍然绿，且两个客户端的形状一致 —— 由 `impl/tf2-wire` 落地（提交 `175ffd7`）：`tests/test_92_control_port.py` 抽出模块级 `exchange()`（默认**不半关**，`half_close` 只留给专门判半关收尾的那条用例）、`Port.ask_raw` / `ask_slow` 跟着、`tests/test_99_mcp_kill.py` 的假端口与 `relay_once()` 改成读到 NUL 为止、`tools/check_portable.py` 的 `PackagedPort.ask_json` 不再半关；新快档类 `TheClientKeepsTheConnectionOpenUntilTheAnswerTest` + 只收不答的 `LateAnsweringPort`（不起窗口）。证据见文末「裸客户端与包内文档那一半」
- [x] 反证：把半关加回去，快档那条与全量档那条都必须红（贴"先红 → 修好 → 转绿"）
- [x] 产品字节：PMX / VMD / ABC / 烘焙 manifest 一个都不动（本票不碰 `src/`、不碰任何产物）；包内那几份文本仍在既有的行尾规则下 —— 本票改的四个 `.py` 都是 `text=set eol=lf` 且盘上是 LF（`git check-attr` 与逐字节看换行）。包内清单里那几条 sha256 会随 `mcp/mmdm-mcp.py` 这份**文本**变（spec 的类 A/B 说的就是这件事）；打包链的"逐字节可复现"判据（`test_06` / `mise run pack`）不在本票跑的范围内 —— 它要一份便携构建

## Comments

**分支** `impl/tf2-client`（基于 master `0d05c71`），**提交** `3a3f124`（`trial-feedback-2 01：请求以 NUL 结尾就够——客户端不半关（包装程序那一半 + 两条判据）`）。

**落地的东西**（只这五处，一个字都没多改）：

- `mcp/mmdm-mcp.py` —— `exchange()` 删掉 `sock.shutdown(socket.SHUT_WR)`（请求的结束靠结尾那个 NUL 字节）。docstring 改成新形状（连上 → 发"紧凑 JSON + NUL" → **不半关** → 读到 EOF），并点名 `docs/CONTROL-PORT.md` 与 ADR-0034 是这条形状的唯一住处。`json_request()` / `settimeout(None)` 那条超时纪律 / 透明性（stdout 逐字节 = 端口那一串，退出码 = `exit_code`）**一个字节都不改**。
- `tests/test_97_mcp_skeleton.py` —— 新类 `TheRequestEndsAtTheNulByteTest` + 只收不答的假服务端 `LateAnsweringPort`（快档那条形状判据）；同模块的假端口改成读到那个 NUL 为止（新 helper `read_request()`），两条客户端 helper（`raw_request()` / `relay_once()`）跟着改成不半关。**这个类不起窗口**。
- `tests/test_98_mcp_can_act.py` —— 它的假端口 `StubPort._one()` 同样改成读到那个 NUL 为止（**只改这一处**：客户端不再半关之后，读到 EOF 的那一版会把它的每一条判据都挂到自己的读超时上）。
- `tests/test_101_the_queued_request_gets_its_answer.py`（新建）—— 全量档那条真窗口判据。
- `tests/run_all_collect.py` —— 新模块进 `FULL_TIER_ONLY`（真窗口 + >120 s 的活，约 4 分钟）与 `WINDOW_COLD_START_BUDGETS`（1，理由：一个离屏窗口服务整段剧情，窗口线程那条长活与排在它后面的请求是同一条窗口上的两次调用）；源码里的 `# WINDOW-MODULE:` 那句标记是第三处。

**验收 1／快档那条（`mise run test --pattern "test_97_mcp_skeleton.py"`）**

```
[INFO] tier=pattern jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_97_mcp_skeleton.py elapsed=36.2s perf=1
[RESULT] passed 28, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\tf2-client\build\test-results\20261008T174449Z-pattern-j8.txt
[OK] tests
```

结果文件里那一行冷启读数：`[MODULE] module=test_97_mcp_skeleton cases=28 blocks=1 window_cold_starts=1 window_cold_start_budget=1`（新类一笔都没添）。新类的四条用例逐条 `status=pass`。

**验收 2／全量档那条（`mise run test --tier full --no-build --pattern "test_101_*.py"`）**

怎么跑到它的：**这一档不打包**。`--tier full` 默认会追加 `mise run portable-build`（打包前置阶段要便携那份），而这一条判据不读包、只读 `build/mmdm.exe`，所以用 `--no-build` 在盘上那份上忠实测（陈旧守卫照旧；它没红）。命令与读数：

```
[INFO] --no-build: no configure, no build; the tests run on the exe already on disk
[INFO] tier=pattern jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_101_*.py elapsed=221.4s perf=1
[RESULT] passed 3, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\tf2-client\build\test-results\20261008T174303Z-pattern-j8.txt
[OK] tests
```

**端口自报的读数**（结果文件里那一行 `[t101][READING]`，是本票要的那个数）：

```
[t101][READING] the long script ran 220.4s; the long request: exit_code=0 waited_ms=59; the request queued behind it: exit_code=0 waited_ms=219751 (the call itself took 220.1s)
```

`[MODULE] module=test_101_the_queued_request_gets_its_answer cases=3 blocks=1 window_cold_starts=1 window_cold_start_budget=1`。

**验收 3／反证（把 `sock.shutdown(socket.SHUT_WR)` 加回去）**

快档（同一棵树，只有包装程序那一行不同）：

```
FAIL: test_the_client_sent_no_eof_before_the_answer_was_written (tests.test_97_mcp_skeleton.TheRequestEndsAtTheNulByteTest.test_the_client_sent_no_eof_before_the_answer_was_written)
AssertionError: True is not false : the client sent EOF 0 ms before the answer was written: one request ends at the NUL byte, not at a half close. A half-closed connection sits there idle and is torn down at 120.0 s, so the answer of every request that has to wait two minutes is lost in flight (ADR-0034)
Ran 4 tests in 0.931s

FAILED (failures=1)
```

（同组另外三条——仪器控制、请求字节、答案逐字节——仍然绿：红的是被测的那一样。仪器控制那条自己造一条**真的半关的**裸 socket 客户端，报得出 True，所以上面那个 False 是读数而不是"这台仪器永远说 False"。）

全量档：

```
[INFO] tier=pattern jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_101_*.py elapsed=121.8s perf=1
[RESULT] passed 0, failed 3, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\tf2-client\build\test-results\20261008T173822Z-pattern-j8.txt
[FAIL] …test_its_answer_reports_waiting_longer_than_the_two_minute_constant: AssertionError: '' is not true : the request that queued behind the long one got no answer at all (the wrapper exited 2 and said: [FAIL] mmdm-mcp: refusing: the control port at 127.0.0.1:10475 stopped answering ([WinError 10060] 由于连接方在一段时间后没有正确答复或连接的主机没有反应，连接尝试失败。) (tried: …\t11-control-port\mcp-t101/config\control-port.json); nothing was done)
[FAIL] …test_the_long_task_really_ran_and_occupied_the_window: AssertionError: 120.30221499997424 not greater than or equal to 200.0 : the long call came back after 120.3s: that was not the long request this criterion needs
[FAIL] …test_the_queued_request_got_its_answer: …（同一句：排队那条一个字节都没拿到）
[t101][READING] the long script ran 120.3s; the long request: no answer at all (rc=2, the wrapper said: … stopped answering ([WinError 10060] …)); the request queued behind it: no answer at all (rc=2, …)
```

即：**120.0 s 就死了**（两次 wrapper 调用都是 `WinError 10060`、rc=2、stdout 空），与 ADR-0034 记的那个常数逐位相同（实测这次是 120.3 s，含调度）。摘掉那一行之后：快档 28 passed / 全量档 3 passed（上面两份绿）。

**验收 4／未跑多少条 + 怎么跑到（本仓规矩）**

这一轮的四次跑都是 `--pattern` 覆盖：按 `tests/run_all_collect.py` 的 `reports_scope()`（ADR-0028），**pattern 覆盖是显式窄跑，射程句不出现**（不是空值），所以那两行 `[RESULT]` 后面没有 "; not run …" 从句。档位自己的射程读数用 `--list`（只收集、不执行，几秒）取：

```
$ mise run test --tier fast --no-build --list
[INFO] 2096 cases (tier=fast; 120 modules)
[INFO] 17 more modules belong to the full tier (not collected this time): test_03_qt_whitelist, test_04_crt_app_local, test_06_portable_package, test_101_the_queued_request_gets_its_answer, test_15_packaged_acceptance_extended, test_60_file_actions, test_61_outliner_and_properties, test_62_viewport_timeline_binding, test_63_export_baked_vmd, test_65_physics_in_the_window, test_66_viewport_navigation, test_68_export_progress, test_69_strings_point_at_real_things, test_70_atomic_bake_products, test_84b_packaged_api_doc, test_86_deterministic_relink, test_93_control_port_notices_in_the_package; run them with: mise run test --tier full
[INFO] 15 more modules belong to the self-test tier (not collected this time): test_71_environment_boundary, test_run_all_blocks, test_run_all_cold_start_budget, test_run_all_foreign_binary, test_run_all_lock, test_run_all_parallel, test_run_all_perf, test_run_all_prestage, test_run_all_result_file, test_run_all_skip_path, test_run_all_stale_guard, test_run_all_tiers, test_scratch_files_have_one_root, test_tools_mise_build, test_tools_mise_test; run them with: mise run test --tier self-test

$ mise run test --tier full --no-build --list
[INFO] 2493 cases (tier=full; 137 modules)
[INFO] 15 more modules belong to the self-test tier (not collected this time): …; run them with: mise run test --tier self-test
```

也就是说：我这一轮跑的两次 `--pattern` 之外，快档还有 2096 条（120 个模块）、全量档还有 2493 条（137 个模块，含本票这条）、自检档 15 个模块没跑；跑法分别是 `mise run test` / `mise run test --tier full` / `mise run test --tier self-test`。**整档全跑这一轮没做**（全量档是发布/收尾动作，且它要先 `mise run pack`）。

**顺带（同一份提交里的必要小改）**：`tests/test_98_mcp_can_act.py` 的假端口改成读到那个 NUL 为止，并且单独跑了一次确认它仍然绿：

```
$ mise run test --no-build --pattern "test_98_mcp_can_act.py"
[INFO] tier=pattern jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_98_mcp_can_act.py elapsed=32.0s perf=1
[RESULT] passed 28, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\tf2-client\build\test-results\20261008T174526Z-pattern-j8.txt
[OK] tests
```

**不在这一份提交里的两半（交接）**：包内那份控制端口文档的「客户端形状」一节，以及仓里那套共用同一形状的裸 socket 客户端（`tests/test_92_control_port.py` 的 `Port.ask_raw` / `ask_slow` 默认半关、`tests/test_99_mcp_kill.py` 的假端口读到 EOF、`tools/check_portable.py` 那条客户端）由 **`impl/tf2-wire`** 做。其中 `test_99` 那一处是**会红**的：它的假端口读到 EOF 才动手，而客户端不再半关之后那条读永远等不到结尾（实测 15 s 内没有答案、假端口一条请求都没记下、wrapper 线程还活着），它自己的 `conn.settimeout(300)` 会让那几条用例在 ~300 s 之后红 —— 所以那一半要跟本票一起合入。

**登记自检**：`run_all.registry_problems(FULL_TIER_ONLY) == []`、`run_all.cold_start_budget_problems() == []`、`tier_modules("test_*.py","full")` 含 `test_101_…` 而 `"fast"` 不含它（三处登记对得上）。
---

## Comments：裸客户端与包内文档那一半（`impl/tf2-wire`）

**分支** `impl/tf2-wire`，**提交** `175ffd7`（裸客户端那一半）与 `e93ca0b`（包内文档那一半），两者随 `b57f62a` 合入 master。

**落地**：

- `tests/test_92_control_port.py` —— 裸 socket 客户端的形状抽成**模块级** `exchange(port, payload, read_timeout, half_close=False)`（一处实现、一处开关）：默认**不半关**，请求的结束靠结尾那个 NUL 字节；`Port.ask_raw` / `ask_slow` 都走它，`half_close=True` 只留给那条专门判"半关也算说完话"的既有用例（`ask_halves(half_close=True)`）。新增**不起窗口**的快档类 `TheClientKeepsTheConnectionOpenUntilTheAnswerTest` + 只收不答的假服务端 `LateAnsweringPort`（收全请求后先观察一段时间，看对端有没有在答案写出来之前送 EOF）。
- `tests/test_99_mcp_kill.py` —— 假端口 `StubPort._one()` 改成**读到那个 NUL 为止**、`relay_once()` 不再半关。这一处是**会挂住**的那一处：包装程序不再半关之后，读到 EOF 的假端口永远等不到结尾（它自己的 `conn.settimeout(300)` 会让那几条用例在 ~300 s 后红）。合并预演：把包装程序里那次 `shutdown` 临时摘掉（不提交）⇒ `test_99` 23 passed。
- `tools/check_portable.py` —— `PackagedPort.ask_json` 那条客户端不再 `shutdown(SHUT_WR)`（"仓里那套共用同一形状的裸 socket 客户端跟着改"）。
- `tools/control_port_prose.md` —— 「## One conversation」一节改成新形状（见上面那条勾选）。零数字、零表格行、标题未动。

**验收读数（原始输出）**

快档那条形状判据（该模块不起窗口）：

```
$ python tests/test_92_control_port.py TheClientKeepsTheConnectionOpenUntilTheAnswerTest -v
Ran 2 tests in 1.02s
OK
```

反证（把 `sock.shutdown(socket.SHUT_WR)` 加回 `exchange()`）：

```
FAIL: test_the_shared_client_shape_does_not_half_close
AssertionError: the client sent EOF (it half-closed) **before** the answer was written: … A request ends
at its NUL byte, not at shutdown(SHUT_WR).
Ran 2 tests in 1.05s
FAILED (failures=1)
```

摘掉 ⇒ 2 tests OK（1.05 s）。

```
$ mise run test --no-build --pattern "test_92_control_port.py|test_99_mcp_kill.py"
[RESULT] passed 166, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T174641Z-pattern-j8.txt
```

包内文档那一节：`mise run test --no-build --pattern "test_84_api_json_exit.py"` ⇒ 103 passed / 0 failed（渲染、协议号恰好一次、散文零数字与零表格行那几条都在里面）。

**边界**：这一半不改 `src/`（线那一侧一个字节都没改）、不碰任何产物字节；`mcp/mmdm-mcp.py` 那一次 `shutdown` 的删除属于包装程序那一半（本票上面的 Comments）。
