# 05: 等待原语去掉数字

**What to build:** 家族共用的那几个等待/读原语换成「**等一个可判事件、本身不设界**」：等一行自报出现、等一个进程真的走掉、等一条答案到达、等一个产物可读。唯一的上界是 01 那道停滞检测。

**Blocked by:** 01

**Status:** landed（9145d18c）

- [ ] 那些原语里不再有任何时长（也没有 sleep）；每一条都写清它等的是哪个事件。
- [ ] 等不到时**没有**「几秒后放弃」的分支：结局由 01 那道界给出（整块未判定）。
- [ ] 每一条改形的原语都带一句「它等的是什么、把哪两种结局分开」，并带会红的反证（把旧形状注入回去必须被 11 那条判据红并点名）。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `9145d18c`（开工先 rebase 到当时 main `8f210a46`，无冲突后快进；原分支尖 `dd1afd2f`）。工作树 `../mmdm-wt-load-05` 退休。

- **我独立复核的**：①四份原语模块（`tests/control_port_support.py` / `windowless_host_support.py` / `switch_reset_support.py` / `physics_invariants_support.py`）里 **0 处** `time.` / `sleep(` / `timeout=` / `read_timeout` / `deadline`（grep 无命中）—— 等待全部换成可判事件；②23 份文件的 diff 读过：**机械跟随**那一批（18 个模块）只删掉了被取消的那个参数，语义未动（`test_92_kill` 那 13 处、`test_127` 自己那个转发 helper、`test_119` 的 `Port(timeout=)` 都在这一类里）；③`ask_slow` 的节拍改读**产品自报的事实**（每读一块先问一条 `status`：答得出来就说明线那一侧又转了一轮），不再睡 1 ms；④每条原语都在 docstring 里写清「等的是什么、把哪两种结局分开」。
- **集成读数（landed 的 main 上）**：快档 `2772/0/0/0/0`（`build/test-results/20261016T144113Z-fast-j8.txt`，370.6 s —— 同机还有别的树在跑，所以比干净那趟慢）。自检档那一趟**红**，但红在**票 02**（`build/test-results/20261016T144459Z-self-test-j8.txt`：两处 `PermissionError [WinError 5]` 出在 02 新加的现场写盘那条路，不是本票）⇒ 本票的自检档读数等 02 的修复落地后重跑（见 `plan.md`）。
- **我拍的**：
  1. **失败形状的改变：认**（spec §二.7 的原话）。端口/命令**永远不答**时，原先 120 s / 900 s 之后抛 `socket.timeout` / `TimeoutExpired` 是具名红；现在原语不设界 ⇒ 那一块被停滞检测杀掉、整块记**未判定**。这不只是判词措辞：它把「这块为什么没有结论」从「等超时了」改成「整跑不再推进」。`Port.__init__` 等不到 `[PORT]` 那行时也不再返回 `port=None`（原来那条 red 同理变成未判定）。
  2. **`test_it_needed_more_than_one_poll_to_get_out` 那一格**：它今天读的是 `window.event_polls`（窗口线程**按定时器**走的计数，时间的代理），地板 2。05 已经把它的**前提**按构造开出来了（开头 3 块各等一拍，那个数从 3~5 抬到 8~10），但那一处事实是端口自报的 `queue.polls`（实测 9~10）。⇒ **判给票 08**：把那一格换成 `queue.polls`（或整条判据挪去一个它自己的形状）。
  3. **`ABANDON_SETTLE_SECONDS`（test_92_limits 那一臂）**：`send_and_stay_silent` 去掉那 0.2 s 之后，「端口看见 FIN」到「被judged 的那条 status」之间的间隔从 ~0.5 s 缩到 ~0.3 s。它本来就是清点表的 C6（等队伍排满）⇒ **判给票 08** 一起按构造改。
  4. **票 11 的射程里那三份借来的 helper**：`tests/portable_support.py`（3 处 subprocess 超时）、`tests/test_13_gui_shell.py`（1 处）、`tests/test_59_window_wiring.py`（3 处）—— 它们不在本族任何票的 Own files 里。⇒ **判给票 06**（它的票面就是「全仓判据模块里不再有待时长的调用」，射程含借来的 helper）。
  5. **死常量**：`tests/test_119_nothing_replays_unless_named_in_real_time.py` 的 `READ_TIMEOUT_S`、`tests/test_92_kill_and_the_control_class.py` 的 `WARN_SECONDS`、`tests/test_92_limits_and_preferences.py` 的 `cls.gap` ⇒ **票 06/08**（06 扫全仓；08 在它那几个模块里顺手带走）。
  6. 它的抛砖脚本（`check_load_shapes.py` / `check_call_sites.py` / `probe_slow_reader_margin.py`）住在 `.dsh/load-recon/`（gitignore、`mise run clean` 会清）⇒ 票 11 必须**自己**把那段反证重做一遍（它票面里那条「注入旧形状必须红并点名」），不是引用这几个脚本。
