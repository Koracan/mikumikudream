# 05: 记账分家：会话账 + 前端记录

**What to build:** 会话记自己发生过什么（**真的改了会话**的动作各一行），前端记这一跑做了什么。状态栏仍看得见最近那一条；脚本侧只剩那一格计数（改名），并且**没有**"读整份账"的入口；控制端口 run 答案里那一格改成"这一跑的会话账切片"。

**Blocked by:** 03.

**Status:** landed（落地：main `77461af`（rebase 进 main 后；分支上原为 `45759f2`）；本票一笔。tech lead 复核：自跑一遍快档 2451/0；另用探针自己驱动了一遍那条不变量——`open_model` / `open_motion` / `set_frame` / `select_bone` / `pose:rx` / `keypose` / 有东西可撤的 `undo` 各让**会话账恰好长一行**（记录 0），面板开关与 `help_usage` 让**记录长一行**（会话账 0），而一次拒绝（`pose:tx` 打在不可平移的骨上）**两列都不长**；`account_lines` 那一格现读着 1/2/3/4。bench 由本票跑（`[OK] bench`，8/8，100.082 s，`state_and_log` calls=19 / ms=0.0521）。验收帐见 Comments）

- [x] 一次会话语义的触发让会话账恰好长一行；窗口自己的事（面板开关、帮助）不长；拒绝不长（什么都没做）。
- [x] 脚本读得到那一格计数，读不到整份账。
- [x] 控制端口 run 答案里那一格是这一跑新增的会话账行；状态栏读得到最近一行。
- [x] 数行数的那族判据与量固定开销的那条 bench 相位改成钉**计数差**（不钉行文本），全绿。

## Comments

票 05（分支 `sclr/impl`）—— 记账分家：**会话账**（会话记自己发生过什么）+ **前端记录**（这一跑里这个前端做了什么）。
一条命令收尾时 `AppSession::finish()` 恰好写**一行**，落在哪一列由一处判定（`the_session_is_the_one_it_acts_on(outcome)`）判：
**真的动了会话** ⇒ 会话账；其余（窗口自己的事 / 读数 / 拒绝 / 跑了但判定否 / 被取消）⇒ 前端记录。

### 落地形状

* **两列都在会话对象里**（`src/gui/app_session.h` / `.cpp`）：`account_`（会话账，只增、只追加）与 `record_`（前端记录，只增、只追加），
  各一个写入者（`finish()`）。`command_log()` 改名 `session_account()`，新增 `front_end_record()`；`AppState::commands` → `account_lines`，
  `describe_state()` 那一格文本也跟着改名。两列都**不清空**（`new_project()` 也是）：探针读的是**计数差**，清空会把差读反。
* **判定那一处的形状**（`src/gui/app_session.cpp`，文件内的匿名名字空间）：`outcome.ok` 且（声明表里那一行是 `kind=Action` 且 `context != Window`
  **或** 那六条不在声明表里的前端动作：`pick` / `grab_viewport` / `drag_viewport` / `toggle_physics` / `playback_ticks` / `open_request`）。
  声明表是那 23 行名字的唯一出处（票 03 立的），这里读的是它，不抄名录。
* **窗口那两条不是会话动作**：`window` / `screenshot` 的 `context` 就是 `Window` ⇒ 它们那一行进前端记录（它们自己那条命令产出的是一份窗口读数，
  不是会话状态）。读那四条（状态 / 证据 / 外观 / 摘要）也不进会话账 —— 它们不碰会话（票 04 已经这么答）。
* **前端记录只有探针看得见**：窗口探针的 `[STEP]` 行现在报 `account_delta=… account_lines=… record_delta=… record_lines=…`，
  汇总行报 `account_lines=… record_lines=…`；`check_window_op()` 按三类判：面板开关类 ⇒ **两列都 0**，控制台那一条 ⇒ 记录 ≥ 1，
  其余每一条 ⇒ 两列之和**恰好 1**。**没有第二处读者**：端口 / 脚本 / 命令行都不报前端记录（它记的是"这个前端做了什么"，
  只有前端自己的器械问得到）。

### 那一格计数：`commands` → `account_lines`

* 改名落在四处：状态文档那 25 格里那一格（`src/operators/session_state.cpp` 的表 + `SessionCell::AccountLines`）、`AppState::account_lines`、
  `describe_state()` 的文本格 `account_lines=`、`SessionCells::account_lines`（`src/gui/session_executor.*`）。
* **读它的人**：状态文档自己那一处序列化点；四类前端的 `state` 答卷（端口 / 脚本入口 / 命令行 / 窗口状态栏）；探针的 `[STEP]` / 汇总行；
  以及判据侧（test_59 / 60 / 61 / 62 / 63 / 64 / 65 / 66 / 67 / 68 / 92 / 98 / 107 / 114 / 115 / 123 / 124 / 125 / 126、`tools/check_portable.py`）。
* **新面没有整份账的读者**：会话那一族里"计数"那一行（名字 `log`）照旧**没有算子面**（票 04 也是这么留的），注册表里没有那条算子，
  状态文档里关于账的格子**只有这一个**（名字里带 `account` 的只有它）。旧面 `mmdm.session.log()` 仍在（票 08 删它），它读的**就是**这份账 ——
  新判据把它当**正控**（"账上真的有行"不许是空话），并且用"它交出来的行数 == 那一格计数"把两者钉在一起。
* 那一行 `doc` 那一句也跟着改了（"…so far, one line per action that really acted on it"）—— **`--api-json` 的 `session` 块因此动了一个字符串**
  （schema 仍是 `mmdm.api/2`，端口协议串仍是 `mmdm.control/4`：那两个是票 09 的事）。

### 控制端口那一格

* `run_script` 的答案里 `log` 那一格原来是**空的**（没人填过），今天填的是**这一跑新增的会话账行**（`run()` 里跑前跑后各切一刀，报那一段）。
  它不再只是"操作的日志"：声明表里那一格的说明与它一致（"这一跑真的动过会话的那几行；没有就是空表"）。
* `state_and_log` 那条**量固定开销的相位**照旧量"状态快照 + 记账那一行"，只是那句说明跟着改：那一行在会话账上（真的动了会话时）、
  否则在前端记录上 —— 相位账本身（次数 / 毫秒）没有第二份实现，也没有一条 bench 项在数行数（bench 项读的是毫秒与比值）。
### 判据

新增器械 `tests/test_126_the_account_and_the_front_end_record.py`（17 条，**两次**窗口启动：一次窗口探针跑一串 op，一次离屏控制端口；
已登记进 `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS`）：

* **两列各收什么**：同一次探针调用里跑"两个装载 + `select:0` + 会话语义的四条触发 + 窗口自己的六条触发 + 清空会话那一条"，
  逐条读它那两格计数差 —— 会话语义的每条恰好 +1（会话账），窗口自己的每条 0（那一行在前端记录里），`new_project` 也是 +1（清空会话真的动了它）。
* **每一条 op 恰好一行账**：读探针汇总行那两列（相加 == op 条数），以及会话账那一列 == 这一串里除窗口自己的之外每一条。
* **那一格计数是脚本侧唯一的读者**：脚本里同时读旧面那条读整份账的入口与那一格计数，判"两者相等且都 > 0、账的最后一行是那一条真的动过的动作"；
  再从两份**声明**判整份账没有新面读者：那一行没有算子面、注册表里没有它、状态文档里关于账的格子只有一个。
* **端口 run 答案那一段切片**：跑一条真的动了会话的动作 ⇒ 那一段恰好一行、点的就是那条命令、而且**不是**整份账（跑前账上已不止一行）；
  跑一段什么都不动的代码 ⇒ 那一格是空表；跑一条**被拒**的动作（越界的帧号）⇒ 会话账一格不长、答案里也是空表。
* **状态栏读得到最近那一条**：会话语义的动作之后那一格是"`session:` + 那一条命令现读出来的会话状态"，而且里面那一格计数**就是**这一步的计数。
* **反证常驻**（四条，都只喂同一组判据函数、不改产品）：把某条窗口自己的触发读成"会话账 +1" ⇒ 必须红并点名那一条；
  把"计数那一行有算子面"喂给同一份解析器 ⇒ 必须红；把"那一格装的是整份账"喂给切片判据 ⇒ 必须红；
  把"整份账的行数"喂进去 ⇒ 必须红。每条反证都自带正控臂（喂这一跑自己的读数必须绿）。

**另做了一次产品侧反证**（报告里贴了原始输出）：把判定那一处改成"永不进会话账"（一切进前端记录）⇒ 本模块 8 条红、`test_59` 4 条红（都点名了那一列），
恢复后全绿。

### 改了的既有判据（逐条理由：都是跟着形状走，没有一处放宽）

1. **名字那一格**（`commands` → `account_lines`）：test_92（状态文档那 25 格的清单、`state` 那一份的格清单）、test_98（两路对账时排除的那一格）、
   test_114（静置括号前后那两次读数）、test_124（脚本里读它、拒绝前后比它）、test_123（C++ 器械填的那一格）—— 只改名。
2. **数行数那一族改成钉计数差**（不钉行文本）：test_59（`STEP` 里的行数格改名，新增 `ACCOUNT_LINE` 与 `ACCOUNT_LINE_BY_OP` 两张期望表、
   `account_line_of()` 与 `assert_one_accounting_line()` 两个 helper；触发那一条判据改名成"…writes_exactly_one_line_where_it_belongs"）、
   test_60 / 63 / 65（真的装了 / 装了东西的那些 op ⇒ 会话账 1，拒绝 ⇒ 0）、test_61 / 62 / 64 / 66（每条 op 两列之和 == 1，且会话账那一列按那张表）、
   test_67（帮助 ⇒ 会话账 0 / 前端记录 1）、test_91（控制台 ⇒ 记录 ≥ 1 且会话账 0）、test_28、test_107、test_115（同形）、test_68（导出进度：每次执行恰好一行，
   取消那一次会话账 0），`tools/check_portable.py`（`STEP` 正则 + 那两条臂拆成"两列之和 == op 条数"与"会话账 == op 条数且记录 0"）。
3. **`tests/test_114_the_world_keeps_running.py` 的静置括号那一格**：它原来要求括号里"恰好一条命令"（拿旧那一格计数当"有人干活"的代理）。
   分家之后常驻那一拍自己的账落在**前端记录**里，会话账一动不动 ⇒ 那一条改成"**会话账没长**"（0），"真的有人干活"仍由同一个括号里的常驻相位调用数与控件交接数判
   （本票顺手把"交接数 > 0"写成一条独立断言，原来只隐含在相位判据里）。这是**改严**：原来一条窗口命令就能把这条前提喂饱，现在必须是没有**会话动作**。
4. **`tests/test_98_mcp_can_act.py` 的两路逐字对账**：`log` 那一格原来是"两路都是空的"（`run_script` 没人填它），今天两路各交回**这一跑**的那一行 ——
   而行文本里带着那一格计数（每执行一次往上走一格），两串回应因此逐字比不了 ⇒ 从逐字比的字段表里挪出来，改成**更强**的一条：两路都恰好一行、
   都点同一条命令（原来那两格是"都空"，什么也没钉住）。
5. **`tests/run_all_collect.py`**：新模块的窗口冷启预算 2 条（理由写在表里）。

### 如实记下的决定

* **哪几类算"真的动了会话"**：声明表里 `kind=Action` 且 `context != Window` 的 18 行动作都算；`window` / `screenshot` 不算（它们问的是窗口）；
  四条读数不算（它们不算进会话）。那六条**不在声明表里**的前端路径（`pick` / `grab_viewport` / `drag_viewport` / `toggle_physics` / `playback_ticks` / `open_request`）
  算 —— 它们真的改了会话自己的状态（选中的骨 / 相机 / 物理开关 / 帧号 / 新工程）。
* **`playback_ticks`（时间轴那一拍的滴答）算会话账**：它改的是会话的帧号（真的动了会话）。窗口自己的"视角导航"（orbit / pan / zoom / `align_camera`）不算：
  它们只改窗口看见什么。`mmdm_action_view_align_camera` 的那条触发因此是 0（它只动相机显示），`view_preview_*` / `view_physics` 那几条触发是 1（它们动会话的预览 / 物理开关）。
* **`toggle_physics` 还在那六条例外里**：它今天**没有**算子面（票 06 收），但它是"真的动了会话"的那一类 —— 这是票 06 的一个开口，如实记在这里。
* **控制台那一条窗口命令照旧什么都不写**（面板开关，两列都 0）：它是 `PanelToggle`，连一行都没有 —— 票 03 定的形状，本票没动。
* **被取消的导出**（test_68 那条）落在前端记录：它"跑了但什么都没装"，与"跑了但判定否"同形。
* 旧面那一族的行为**一个字节没动**（行文本、rc 都不动），只多了"这一行落在哪一列"这件事；改名只动了那一格计数的名字。

### 没做 / 没跑

* **`.scratch/session-command-layer-removal/issues/10-the-answer-can-say-it-refused.md` 不存在**（worktree 与主检出里都没有，票 03 的 Comments 提到过它）—— 没去收它的活。
* **全量档没跑**（本票验收不要求；快档 + 自检档 + bench 都跑了）。风险如实说：全量档里与本票相关的几处都是动态读机读出口 / 声明表的（没有第二份抄下来的名录）。
### 验收

```
mise run build                              -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\sclr\build\mmdm.exe
mise run test --tier fast --no-build        -> [RESULT] passed 2451, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 397 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
mise run test --tier self-test --no-build   -> [RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0
MMDM_TEST_LOAD='no other load: nothing else was running on this machine while the bench ran (no build, no test tier, no other bench, no other window process; the agent session that started it was idle and waited for it)' mise run bench --no-build
                                            -> [OK] bench  ([RUN] items=8 measured=8 void=0 invalid=0 elapsed=100.082s)
```

* 快档 2434 → **2451**（多出来的 17 条正是新模块那 17 条），失败 0；自检档 260/0（动了测试机器那张预算表，按纪律 `--no-build` 另跑一次）。
* bench 读数文件：`build/bench-results/20261012T200649Z-bench.txt`（人读 + 同名 `.jsonl`）。量固定开销那条相位：
  `phase.state_and_log` calls=19 / ms=0.0521（`command_phase_magnitude`），8 项 8 测到、0 作废；`load=` 那一格记的就是上面那句。
* **产品侧反证**（改一处判定，跑完恢复）：把 `the_session_is_the_one_it_acts_on()` 改成"永不进会话账" ⇒
  本模块 `[RESULT] passed 9, failed 8`（逐条点名 `account_delta` / `account_lines` 那一列、切片、计数格），
  `test_59_window_wiring.py` `[RESULT] passed 42, failed 4`（`account_lines=0` 逐条点名）；恢复后两边全绿。

### 碰过的文件

产品 13 个：`src/operators/session_state.h` / `.cpp`（那一格改名 + 说明）、`src/operators/session_family.cpp`（`log` 那一行的一句人话）、
`src/gui/app_session.h` / `.cpp`（两列 + 判定 + `account_lines`）、`src/gui/session_executor.h` / `.cpp`（改名）、
`src/cli/embedded_python.h` / `.cpp`（绑定改名、`ScriptReport` 的 `account_*` 三格、`run()` 切片）、`src/gui/timeline_cli.cpp`（一行标签）、
`src/gui/control_port.cpp`（`run_script` 填那一格）、`src/control/control_port_declaration.cpp`（那一格与那条相位的说明）、`src/gui/main.cpp`（探针：两列计数差、三类判词、`[STEP]` / 汇总行）。

测试机器与读数机器 23 个：`tests/test_126_the_account_and_the_front_end_record.py`（新）、`tests/run_all_collect.py`（预算），
以及 `tests/test_28` / `59` / `60` / `61` / `62` / `63` / `64` / `65` / `66` / `67` / `68` / `91` / `92` / `98` / `107` / `114` / `115` /
`123`（`.cpp`）/ `124` / `125`（读者与解析器跟名字走、数行数那条族改成钉计数差）、`tools/check_portable.py`。
