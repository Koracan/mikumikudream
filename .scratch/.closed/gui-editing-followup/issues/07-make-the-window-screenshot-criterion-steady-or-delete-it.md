# 07: 把写一张窗口 PNG 那条判据稳住，稳不住就删

**What to build:** `tests/test_98_mcp_can_act.py` 里 `TheScreenshotVerbWritesTheWindowTest.test_it_writes_a_png_the_size_of_that_window` 在满载的全量档（`-j 14` / `-j 8`）里偶发红：`AssertionError: 2 != 0 : the real window refused the screenshot`。隔离跑 3/3 绿（本批之前之后都一样），所以它红的是"真窗口还没准备好就被要求截图"这一类抖动。

**Status:** resolved

- [x] 先说清根因：那一跑退出码 2 是从哪一句拒绝出来的（读产品自己的那句拒绝，别猜），以及它为什么在负载下更容易出现 —— 那一句话**已经不在任何读数里**（判据只贴了 stderr，宿主答的那格 `refusal` 被扔了，见 Comments 第 1 条）；产品在这条路上能答出那个形状的拒绝里，唯一与负载有关的那一支按构造做了出来（端口的 1000 ms 客户端投递闸），读数逐字见 Comments 第 2 条
- [x] 改成等在产品自报的读数上，或换一条不受"窗口还没画完"影响的判法；**不许**用固定睡眠 —— 处置成"删"，三条候选路都走到底了（Comments 第 4 条），没有一条能留着不弱化
- [x] 稳定判据的证明（隔离 20 次 + 带负载 5 次）—— 这是"留"那一支的验收；本票落在"删"那一支（`docs/agents/test-disciplines.md` §0.2「测试负载相关：即使测试本身不读时间，它测的产品行为也可能负载影响。这种测试不留。」）。删完整个模块跑了 6 趟：`cases=20 pass=20 fail=0 error=0 skip=0 unknown=0`（Comments 第 5 条）
- [x] 判据仍然能为它存在的那个理由变红 —— 被删的那条不再有红；它留下的那面覆盖今天由别处判（Comments 第 6 条），本模块仍在的具名红是 headless 那条（`missing-window` 那句话变了就红）
- [x] 若做不到，就删掉那一条（保留同模块里稳定的那些），并写清删掉的是哪一面覆盖、为什么稳不住 —— 见 Comments 第 3、6 条
- [x] 别动同模块里其它用例的判法 —— 只拿掉了这一条与只它用的 helper（`png_size`、`import struct`），其余 20 条一条没动

## Comments

### 1. 那一跑红的是宿主的答案，而那句话被扔了

`rc=2` 配空 stderr 只可能是这一种形状：宿主自己在答案里写了 `exit_code=2 / refused=true`，包装程序原样送出去（`mcp/mmdm-mcp.py` 的 `emit_response`），stderr 上一个字都没有 —— 客户端自己拒的时候一定在 stderr 留一句 `[FAIL] mmdm-mcp: refusing: ...`。按构造验过（临时脚本，未进仓库）：拿一个答 `exit_code=2` 的桩端口喂包装程序，读数 `rc=2 / stderr=b'' / stdout 就是那条答案逐字节`。

所以父会话给的那份全量档读数（`20261025T124710Z-full-j14.txt`）里 traceback 停在 `the real window refused the screenshot: ` 之后什么都没有，与这个形状一致：**宿主答了一句具名拒绝，而判据只把 stderr 打进消息，`refusal` 那一格被扔了 —— 那一句话已经不在任何读数里。** 我不猜它。

### 2. 产品那几支能答出这个形状的拒绝里，唯一与负载有关的一支

它在产品的控制端口上，不在截图上：客户端连上之后迟交请求，端口当场答

```
control_port: refusing: the client had not delivered a whole request within 1000 ms (max_request_bytes=1048576 client_timeout_ms=1000 send_timeout_ms=10000); that limit is about delivering the request, not about how long the answer may run; the connection was dropped and nothing was done
```

`exit_code:2`、`refused:true`、stderr 空。做法：一个临时客户端连上真窗口的端口，等 1.3 s 再交一条 `{"op":"window"}`（`build/repro07/slow_client.py`，未进仓库）。这条 1000 ms 闸是产品自己的、而且它自己有判据：`tests/test_92_limits_and_preferences.py` 的 `test_a_client_that_never_sends_is_dropped_by_name` / `test_a_slow_client_gets_the_named_refusal_not_a_socket_error`。也就是说：这一臂成不成，取决于这台机器当时让不让那个客户端在 1 s 内把请求交上去 —— 判据自己没有可判事件可等（`window` 那格读数里没有"画好了"这一格，`flush` 的 dirty/frames 说的是视口这一拍），等不到。

其余几支（`grab()` 空 pixmap / 写不下去 / 读回不完整 / 窗口尺寸为 0）只在产品真坏时出现，它们该红；但判据当时把回答扔了，所以**它红的时候分不出自己看见的是哪一支** —— 同一条缺陷的另一半。

### 3. 删除

拿掉 `TheScreenshotVerbWritesTheWindowTest.test_it_writes_a_png_the_size_of_that_window`，连同只它用的 `png_size()` 与 `import struct`。`tests/window_ledger.py` 两处理由跟着改成这一族今天真正看着的臂（`WINDOW_COLD_START_BUDGETS` 的 4 不变：offscreen / display 两扇窗口 + 两跑脚本入口仍在；`WINDOW_HOST_REASONS` 的 `[window-run]` 那半改成"两张 PNG 改完要不一样"）。模块 docstring 记了删掉的是哪一条与重新立的条件。

### 4. 为什么不是"稳住它"（三条路都走到底了）

- **等产品自报"可以截了"**：`window` 那格读数只有 width/height/uploads/viewport_height/time_view_height；`flush` 说的是视口这一拍追没追上。要造"这一扇窗口的画已经跟上"这一格是产品侧新面，而它解决不了上面那支拒绝 —— 拒绝发生在窗口被问到之前。
- **有界重试（只在拿到那句具名 1000 ms 拒绝时重来）**：ADR-0043「被否决的」第一条就是**不许重跑一次**；而且那句具名拒绝只是我能证明的一支，不是那一跑红过的证据 —— 按它重试等于拿一次猜测去赌。
- **换一条不受"窗口还没画完"影响的判法**：它留下的那一面已经不独有（第 6 条），换就是复制别处同一件事（"一处事实，一处来源"）。

### 5. 读数（全量档那一次红 → 删 → 六趟绿）

那一次红是父会话那份全量档（`20261025T124710Z-full-j14.txt`，见第 1 条）；同一棵树上的隔离跑在改动前是绿的，这也是为什么它只在满载档里现：

改动前，同一台机器上：

```
$ mise run test --no-build --pattern 'test_98*' -j 1
[RESULT] passed 21, failed 0, errored 0, skipped 0, unknown 0     (#20261025T131856Z-pattern-j1, 26.1s)
```

改动后，六趟（`build/test-results/*-pattern-j1.txt` 的 `[RUN]` 行逐字）：

```
20261025T135214Z [RUN] tier=pattern jobs=1 elapsed=25.2s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0
20261025T135250Z [RUN] tier=pattern jobs=1 elapsed=22.2s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0
20261025T135319Z [RUN] tier=pattern jobs=1 elapsed=22.3s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0
20261025T135346Z [RUN] tier=pattern jobs=1 elapsed=20.8s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0
20261025T135415Z [RUN] tier=pattern jobs=1 elapsed=22.3s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0
20261025T135445Z [RUN] tier=pattern jobs=1 elapsed=23.5s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0
```

第七趟是提交之后在提交的那份树上跑的（`#20261025T135951Z-pattern-j1`，`dirty=no stale=no`，sha256 `ee16d517…`）：`[RESULT] passed 20, failed 0, errored 0, skipped 0, unknown 0`。

全量档的分母随之从 21 变成 20（这一条是本票唯一拿掉的用例）。同时跑过两处与这一票射程有关的机器那半（窄 pattern，不是档位）：

```
$ mise run test --no-build --pattern 'test_run_all_cold_start_budget|test_140_the_criteria_take_no_time|test_71*' -j 3
[RESULT] passed 26, failed 0, errored 0, skipped 0, unknown 0   (14.4s)
```

一处**按设计改新期望**：`tests/window_ledger.py` 的 `test_98_mcp_can_act` 两处（预算理由与 host-class 理由）原来写着"one real-display window proves the screenshot operator really writes that window as a PNG"，那一臂已经不在了 —— 改成"两张 PNG 改完要不一样"（它今天真正在判的那件事）。冷的启动数没变（4），所以预算数字不动。

### 6. 少了哪一面覆盖，以及按 §8 主问它为什么会误咬

原来它唯一看着的是：**mcp 包装程序**的 `py` 动词驱动**真显示窗口**写出一张 PNG，且这张 PNG 的 IHDR 尺寸等于同一条路上 `window` 块报的 width/height。

今天这一面：同一个算子在真窗口上的那几格读数（答案里的 path/bytes/sha256/width/height、`normalized` 自洽、IHDR == 那一跑的窗口、面板开关后画面真的变）由 `tests/test_28_gui_screenshot.py` 的 `SessionScreenshotTest` 判（走窗口自己的脚本入口，不经端口那一次来回）；包装程序驱动**同一扇真显示窗口**截图仍由本模块 `TheWindowFollowsThePortTest` 判；无真窗口时那条具名拒绝由 `test_a_headless_window_refuses_the_screenshot_by_name_and_writes_nothing` 判。**今天没人看着的只有一句**：端口的 `window` 块 geometry 与那张 PNG 尺寸是同一个窗口（本来就是"两处报同一件事"，本仓并不喜欢这种形状）。重新立的条件写在模块 docstring 里。

§8 主问（"产品换同样正确的写法，它仍然绿吗"）：**不**，而且能点名是哪一种合法改动 ——
- 端口的 `client_timeout_ms`（今天 1000）与 wire 的 `poll_interval_ms`（今天 50）是**产品自己报出来的数**，没有任何判据钉它们的值（`test_92_limits_and_preferences` 是从 status 答案里读这两个数再折算 tick 的）。把它们改成 300 / 20 是一次合法改动、其余判据全绿，而这一条的红率跟着变 —— 因为它判的其实是那两个数配这台机器忙不忙。
- `mcp/mmdm-mcp.py` 是产品代码：在 `create_connection` 与 `sendall` 之间多加一步合法的前置（例如多读一格配置、默认报一次 pid），这一条的红率也跟着变，产品一字未错。

反过来，同一件事实换个写法照样能判：走窗口自己的脚本入口（test_28 那一条）没有客户端那一段，产品真写不出图时它照样红。

### 7. §0.3 那种形状的顺手检查

本模块里没有"断言某个读数有几格"的断言：唯一的 `len(requests) == 2` 数的是桩端口收到的请求条数（不是读数），`response["log"][0]` 点的是具体那一格。所以这一处不用改。

### 8. 一条现场（不作判据）

改动后有一趟（在我自己压了 14 个自旋进程、同机另一棵树在跑全量档的时候）整个模块 5 分钟没有推进，两扇窗口都还活着；我在 runner 的 360 s 停滞检测收走它之前把它杀了，所以那一趟没有判定记录。它像"机器被压得极慢"，不像死锁；其余六趟都在 21–25 s 内跑完（上面第 5 条）。
