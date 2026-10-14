# 03: 第一台没有窗口的宿主

**What to build:** 一条完整但很窄的路：点明"起会话" → 起一台**后台宿主**（终端立刻返回、印出端口号与 pid）→ 经控制端口问一次会话状态 → 把它收掉。这条路上不需要 Qt，也不需要界面层。

**Blocked by:** 02

**Status:** landed（落地：main `e40c5040`，一笔；rebase 后线性合入）。**tech lead 复核**（独立于它的自测：先在那棵树里重跑，再合进主树跑集成档）：

- **快档**（它那棵树）`passed 2644, failed 0, errored 0, skipped 0, unknown 0`（`…-fast-j8.txt`，我这趟 249.4s）—— 基数 2620 + 这条新判据那 24 例；
- **自检档** `passed 260, failed 0, errored 0, skipped 0, unknown 0`（99.2s）；
- **集成全量档** `passed 3046, failed 0, errored 0, skipped 0, unknown 0`（`build/test-results/20261014T184835Z-full-j8.txt`）。

**五条勾的证据（我读过原件，不是只听它的话）**：

- **勾 1 三条手势**：`--session start` 印 `[SESSION] start address=… port=… protocol=mmdm.control/5 pid=… authentication=none`；`--session host` 原地阻塞、收到具名 `quit` 后 rc=0；`--session stop --port N` rc=0 且**宿主真的走了**（pid 不在、那个端口不再答应 —— 不是听答案自报）；不带值 / 认不出来 / 缺 `--port` / `--port` 不是端口号 / `--port` 给两次 / 认不出的选项：六条全部 rc=2 + stdout 空 + 点名。**不作算子**这条也判了：那三个手势名不在 `--api-json` 的算子名单里（对照臂：`version` 在），帮助里只有 `start` / `stop` 两行。
- **勾 2 父进程有界等待**：正常那跑印出端口与 pid（`status` 报的是同一个数）；超时那跑（注入 `$MMDM_SESSION_HOST_PUBLISH=silent`）rc=2、**stdout 一个字节都没有**、stderr 点名那个界与被收掉的 pid，而那个 pid 之后不在了。
- **勾 3 不链 Qt / 不链界面层**：`mmdm.exe` 的链接行 Qt 0 命中（**对照臂**：同一个判定喂 `mmdm_gui.exe` 必须红并点名 Qt6Core / Qt6Widgets）；`src/control` 三个 TU 的编译命令里 Qt 的 `-I` 与 `src/gui` 的 `-I` 都是 0（对照臂：界面层的 TU 上必须看得见那个目录）。
- **勾 4 这条路上答得出的**：`status`（控制类、不带会话读数、带 `control` 块）、`run_operator`（无头那几条；答案里 `state` 那一块走的是**共享渲染**那一份：`has_window=false`、`surface=control_port`）、`quit`（控制类，宿主收摊）。
- **勾 5 新判据**：`tests/test_133_the_first_windowless_host.py`（24 例 / 4 块）。我读了它的臂：正控（起-问-收整条读数，含进程映像名与加载的模块）＋反证（有界等待超时那一臂、只答不退那一臂、把一份带 `mmdm_gui.exe` 的账喂进判定必须红、**空账必须读成问题**、把无视图宿主那份 `surface` 写成别的名字必须红、把 `quit` 的控制类那一位关掉必须红）。runner 自己那一行 `[MODULE] module=test_133… cases=24 blocks=4 window_cold_starts=0 window_cold_start_budget=-` —— "真的没起窗口"是**机器读数**，不是注释。

**三条拍板**：

① `--session host` 不进帮助（内部可见，与内部算子同一个意思）：**认**。
② **协议号不升**（仍旧 `mmdm.control/5`）：**认** —— 本批"承诺变化一次说清"在票 09；新加那条控制类 `quit` 的理由写在声明那一段里。
③ `tests/run_all_collect.py` 四张表**一张都不加行**：**认** —— 窗口冷启预算表的行要求模块自己声明 `WINDOW-MODULE`（自检档双向判，它两条路都实测过），而这条模块恰恰一个窗口都不起；它用模块自己的块声明（四块、理由非空）+ 两条实测会红的路覆盖登记。

**留给后面几票的**（它逐处指了落点）：

- **票 06**：`stop --port` 是今天的**临时形状** —— 06 接"同一份便携数据根上至多一台后台宿主、第二次发起点名拒绝并报出已有宿主的端口与 pid、`stop` 改读那个端口文件、陈旧端口文件按连一次问答判活后点名清掉、清队列时每条排队请求各回一句具名拒绝、中断正在跑的那条（`kill` 契约一个字没动）"。
- **票 04**：`window` / `widgets` / `phases` 那几块按宿主**编译期组合**的声明表收口（今天无窗口宿主上"window 不进信封、widgets 与 run_script 具名拒绝"是临时形状）。
- **票 05**：这台宿主要能跑会话面那几条算子（含 `state`）—— 已写进 05 的票面（"本票必须收"，`e3683720`）。

**两条给后面几票的注意事项**：① `src/` 的注释里**不许写票号 / ADR 指针**（既有判据 `test_71` 会红）—— "留给某票"的指向要写成自足的话，票号只允许出现在 commit message 与 `tests/` 里；② 这台机器上连一个没人听的回环端口要 ~2 s 才回拒绝（不是立刻 RST），"端口不再答应"那种读数要按这个延迟等（新判据自己的探活界是 5–10 s，那不是放宽既有判据）。

- [x] 命令行多一条手势：起会话（后台）、让它退、以及子进程自己阻塞着跑的那一条（内部可见）；不带值点名拒绝。
- [x] 父进程有界等待子进程发布端口号，然后印出端口与 pid；超时就"什么都没发生"，并把刚收的子进程收掉。
- [x] 端口核心（线、队列、信封、控制类、算子与脚本派发）不链 Qt，也不链界面层。
- [x] 这条路上答得出的：端口状态、跑一条算子（无头那几条；会话面那几条是票 05 的活 —— 见 Comments）、让宿主退出。
- [x] 新增一条判据：起 → 问会话状态 → 收掉，整条不起 Qt 进程。
