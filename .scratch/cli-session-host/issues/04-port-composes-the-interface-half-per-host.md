# 04: 端口按宿主组合界面层那一半

**What to build:** 一台宿主能收什么，由它自己那一侧声明：算子层那一半共享（线、队列、信封、会话读数、控制块、端口状态 / 跑算子 / 跑脚本 / 让宿主退出），界面层那一半（窗口读数、活控件读数、把一拍交给窗口那半格、状态栏那行字）由界面层自己声明与实现。**没有界面层的宿主上，那一半根本不在表里**；"本宿主服务哪些请求"由端口状态报出。普通答案的信封从此只带会话读数与控制块，窗口那几格搬进按需块。

**Blocked by:** 03

**Status:** landed（落地：main `4daea9c7` + 补账 `8b2c18df`，两笔；rebase 后线性合入）。**tech lead 复核**（独立于它的自测：先在那棵树里重跑，再合进主树跑集成档；另外我自己写了一份端到端现场读数，不跑它的脚本）：

- **快档**（它那棵树、最终树）`passed 2674, failed 0, errored 0, skipped 0, unknown 0`（258.5s）；
- **自检档** `passed 260, failed 0, errored 0, skipped 0, unknown 0`（104.9s）；
- **集成全量档** `passed 3076, failed 0, errored 0, skipped 0, unknown 0`（565.6s，`build/test-results/20261014T203820Z-full-j8.txt`）；
- **我的现场读数**：`mmdm.exe --api-json` → `ops = [status, run_operator, run_script, phases, kill, quit]`（6 条）、`blocks = [widgets, phases, window]`、顶层**没有** `control_port_interface` 这个键；`--session start` 起的那台宿主：`status.ops` 同 6 条，`{"op":"phases"}` **rc=0 带八格**（刚起来全 0；跑过一条 `run_operator version` 之后 `state_and_log` 被推进），`widgets` / `window` 各 rc=2 具名拒绝并点名它服务哪几条、普通答案带 `state` **不带** `window`、`--session stop` rc=0。

**我退回过一处**：它第一版把 `phases` 整条划进界面层那一半（于是没有窗口的宿主读不到**它自己那份工作的账**）。证据是它自己写下的注释 `(void)view; (void)readings; return gui::phase_totals_json();` —— 那一块**一格视图都不碰**，读的是 `src/session/phase_ledger.cpp` 里那份累计账（Qt 无关）；ADR-0042 那句是"界面层那一半（… `phases` 的**窗口半格**）"，是**窗口那半格**不是整条请求。补账里它把 `phases` 挪回共享那一半（读者搬进 `src/control/control_port_declaration.cpp`），界面层那一半只剩 `widgets` 与 `window`；**没有**做成"同一条请求两台宿主两种字段集"（声明仍只有一处八格，窗口那半格在没窗口的宿主上读 0 —— 诚实读数）。

**其余三条拍板**：① 出口新增的 `control_port.blocks`（信封块词汇，两台宿主逐条相同）**认** —— "名字必须来自出口"这条纪律要有据可依，比去改 `test_84` 的 wanted 名单干净（09 会连同两个号一次说清）；② `{"op":"window"}` 与算子 `window` 同名不同命名空间（09 的文档里写清）；③ `test_92` 里模态那两条改成"第三枪问 `{"op":"window"}`、判那一块里的 `modal`"**认**（同一个事实换了住处）。它报的"四类前端同码同句对只在端口上的那几条字面上不可达"这个读法我也认（那层由既有 `test_132` 管），并要求它写进了 commit message。

- [x] 有窗口的宿主：那些按需条目照旧答得出；窗口那几格不再出现在每一封普通答案里。
- [x] 没有窗口的宿主：那些条目**不在**表里（不是"在但拒绝"，也不是会话里多一格"没有"）。
- [x] 端口状态里读得到"本宿主服务哪些请求"，而且它与那张表是同一处来源（`test_134` 双向逐条对账 + 三条反证）。
- [x] 机读出口报得出两份表（第二份在没有界面层的前端**整个缺席**）。
- [x] 既有判据按新形状重锚（那一族的字段集合），口径不变（`test_92` / `test_15` / `test_98` / `test_99` / `test_133` + `tools/control_port_doc.py` / `control_port_prose.md` / `prose_forms.py`；**未动** `test_84` / `test_115`）。

**留给 05 / 06 / 09**：

- **05**：`response_fields` 里 `window` 那一格已删（窗口读数现在是一块**按需**读数）；`state.has_window` 等会话状态的格子**没动**（那是 05 的活）。
- **06**：端口文件与"至多一台后台宿主"那些格子没动；`status` 现在多一格 `ops`。
- **09**：协议号仍是 `mmdm.control/5`（一个字节没动）；`blocks` 这份词汇、第二张表、三块按需读数都还没进 `docs/`；`docs/CONTROL-PORT.md` 的渲染源仍是窗口那台的出口。
