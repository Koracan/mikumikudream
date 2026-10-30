# 03: 界面层与注册表不再读注入

**Status:** claimed

这一片是 `src/gui/**`、`src/registration/**`、`src/control/**` 里的名字。规矩与 01、02 同：只删**错误逻辑分支**；配置旋钮、外部模拟、取读数门留下并写理由。

## 清单（我数的，你可能还会发现别的）

- `src/gui/properties_panel.cpp`：`$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME`
- `src/gui/session_executor.cpp`：`$MMDM_QUIT_PROMPT`、`$MMDM_WINDOW_SYNC_HALF`
- `src/gui/the_catch_up_seam.cpp`：`$MMDM_WINDOW_SYNC_HALF`（同一件事的第二处）
- `src/gui/shell.cpp`：`$MMDM_EXPORT_CANCEL_AFTER`、`$MMDM_EXPORT_PROGRESS`、`$MMDM_VIEWPORT_IGNORE_GEOMETRY`、`$MMDM_WINDOW_HIDDEN_MS`、`$MMDM_WINDOW_ZERO_VIEWPORT`
- `src/registration/registration.cpp`：`$MMDM_OPERATOR_READING_ARM`
- `src/control/**`（若在）：`$MMDM_CONTROL_PORT_MODAL`、`$MMDM_CONTROL_PORT_SEND_FAULT`、`$MMDM_CONTROL_PORT_QUIT_FAULT`、`$MMDM_DATA_DIR_ANSWER_FAULT`、`$MMDM_OPERATOR_ANSWER_FAULT`、`$MMDM_OPERATOR_ANSWER_REFUSAL`、`$MMDM_OPERATOR_SILENT_ANSWER`

## 我的初判（你要自己核，核完列"删/留"表）

- 删：`PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME`、`WINDOW_SYNC_HALF`、`VIEWPORT_IGNORE_GEOMETRY`、`WINDOW_ZERO_VIEWPORT`、`OPERATOR_READING_ARM`——它们都是"把真答案写成假的"。
- 判：`QUIT_PROMPT`、`EXPORT_PROGRESS`、`EXPORT_CANCEL_AFTER`、`WINDOW_HIDDEN_MS`——若它们只是让一条流程走到某一步（造一条慢的导出、一个关闭确认框），那是外部模拟，留。
- 留（大概率）：`src/control` 那几条故障注入——它们让**线路**不可靠（模拟外部），不是让产品逻辑写错。留着并在表里写理由；若某一条其实是把答案写错，就删。

## 判据

每条被删的注入，指着它变红的臂按新规矩处置：能外部伪造读数就换那一档；伪造不出来就**整条连正控一起删**，并在 Report 写清原来拦什么、现在由结构保证什么；只是顺手的注入臂则留正面。

判据号用 **377、378**。

## 验收

`mise run build` 绿；窗口族与界面族既有判据绿（`test_1[0-9]_*`、`test_2[0-9][0-9]_*`、`test_3[0-9][0-9]_*` 你用手上那份能跑的范围）；`mise run lint` 绿；收尾 grep 你这一片 `TEST INJECTION` 零命中（判"留"的若仍打印它，Report 点名）。

## Report

这一片（`src/gui/**`、`src/registration/registration.cpp`、`src/control/**`）的每一条注入都核过了，下面两张表就是结论。`src/operators/export_report.h` 与 `src/cli/**` 不在这张票里（前者的措辞归 05 号票，后者把注入写在 `src/cli/main.cpp`，不在票面点名的三片里）。

### 删（把真答案写成假的）

| 名字 | 在哪 | 原来干的事 | 指着它变红的臂怎么处置 |
| --- | --- | --- | --- |
| `$MMDM_WINDOW_SYNC_HALF` | `src/gui/the_catch_up_seam.cpp`（整条缝的入口）、`src/gui/session_executor.cpp`（窗口那一处唯一的算子调用点） | 把"让控件跟上"这半条缝摘掉，控件就停在旧批次上：控件那一侧报的是上一次的答案，状态那一侧报的是此刻的答案 | `tests/test_185`：换成本跑自己两份真读数拼出来的坏法 —— 把这一格控件那一侧换成同一扇窗口**前一步**交出来的那一份，喂进同一个 `widget_state_problems`，必红并点名 `time_view.frame`。正面那一臂与读数一格没动；`t185-sync-off` 那一台窗口随之消失（4 台 → 3 台），预算跟着改 3。`tests/test_203` 那条"状态行"臂原先用它关掉第二个写者，现在不用了（仍是绿） |
| `$MMDM_WINDOW_ZERO_VIEWPORT` | `src/gui/shell.cpp`（`sync_viewport_size()`） | 交给会话的像素对由控件自己的几何改成 0x0：装配、拾取、`--shot` 都按一个不存在的像素对算 | 两条臂整条删（**连正控一起**）：`tests/test_66` 的 `test_a_zero_viewport_is_refused_by_name`、`tests/test_64` 的 `test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened`。原来拦的是"像素对缺席时装配那一步悄悄往下跑、不按名拒绝"。现在由结构保证：`MainWindow::sync_viewport_size()` 只有一处，交出去的就是 `viewport_->width()/height()`，产品里再没有第二条把 0x0 塞进会话的路；那条按名拒绝的分支照旧在，只是判据造不出它的前提（要一个真的是 0x0 的控件） |
| `$MMDM_VIEWPORT_IGNORE_GEOMETRY` | `src/gui/shell.cpp`（`the_viewport_pixels_moved()`） | 控件尺寸变了也不重交手里那一批：窗口报的像素对与实际控件脱钩 | 没有判据指着它（全仓 `tests/` 零引用），删掉即完；`the_viewport_pixels_moved()` 的正面行为由 `test_64`/`test_66` 的 `[PIXELS]` 那一族照旧判 |
| `$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME` | `src/gui/properties_panel.cpp` | 0 份模型时那一格把"没有模型"写成一份叫 '' 的模型 | `tests/test_286` 的反证换成"把 0 份模型那一支里某一格的取值抽掉"（那一行还是目录自己的句子，只是 `%1` 没有了）：同一套判读必红并点名"left empty"。正面那一臂没动；判读抽成 `cell_problems()`，正控与反证读同一份实现 |
| `$MMDM_OPERATOR_READING_ARM` | `src/registration/registration.cpp` | 把一条算子的"读 / 做"那一格翻个面：声明说读、行为像做 | 原臂本来就没人读（`tests/test_183` 里那条多起的一个窗口进程，结果只塞进缓存、没有任何断言用它），整条删；正控（"读数不落账、动作恰好一行"）不动。现在由结构保证：`a_reading` 是声明里的一个字段，产品里没有第二个能改它的地方 |
| `$MMDM_QUIT_PROMPT` | `src/gui/session_executor.cpp`（`quit_the_window`） | 有未保存的改动时**不问**（"没有被问过，窗还是关了"）：把"脏就问一次"这条规则关掉，还照原样关窗 | 没有判据在用它（`tests/test_130` 三个反证早已换成同一批判读喂改过的读数）；`QuitStep::sentence()` 里那句只有它才走得到的句子一并删。`tests/window_ledger.py` 里那段"最后三跑是反证"的旧说法跟着改掉 |
| `$MMDM_EXPORT_PROGRESS=off`（只是这**一档**，名字本身留） | `src/gui/shell.cpp` | 把导出进度的接线摘掉：导出照跑，进度格永远空着（一个"这件事没有在发生"的假读数） | 唯一用它的是 `tests/test_68` 里一个**没人读**的 `proc_off`（连 `progress-off.vmd` 一起删掉） |

### 留（外部模拟 / 取读数门 / 产品旋钮）

| 名字 | 在哪 | 为什么留 |
| --- | --- | --- |
| `$MMDM_EXPORT_CANCEL_AFTER` | `src/gui/shell.cpp` | 模拟"人在第 n 条进度之后按了取消"：按的是产品自己的取消控件，改的是**外部输入**，产品答案一格不改（`tests/test_68` 的取消那一族读的就是它）。它自己仍打一行 `[WARN] … TEST INJECTION …`（下面点名） |
| `$MMDM_WINDOW_HIDDEN_MS` | `src/gui/shell.cpp` | 模拟"窗口被藏起来多久"（用户最小化 / 系统拿走窗口）：把窗口走过"不可见 → 又可见"，读数仍是被驱动那一侧自己数的拍。不改答案。它自己也仍打那一行 `[WARN] … TEST INJECTION …` |
| `$MMDM_EXPORT_PROGRESS=throw`（与 `stdout` 那一档） | `src/gui/shell.cpp`、`src/operators/export_report.h` | `stdout` 是产品自报读数的那道门（`tests/test_70` 读它），不改答案；`throw` 让**这一侧**的回调在第五条进度上抛一次：坏的是会话那一侧的调用者，产品答案不变（`tests/test_68` 判"抛了以后导出照跑完、产物与 CLI 逐字节相同"）。这一条从外面伪造不出来，而它不改任何一格答案，所以留 |
| `$MMDM_CONTROL_PORT_MODAL` | `src/gui/control_port.cpp` | 桌面上真有一个模态框挂着（端口要答"此刻有模态"）：世界状态，不是产品逻辑写错 |
| `$MMDM_CONTROL_PORT_SEND_FAULT` | `src/control/control_port.cpp` | 让 `send()` 按顺序各失败一次（Win32 错误码 / 返回 0 字节）：**线路**不可靠，外部模拟 |
| `$MMDM_CONTROL_PORT_QUIT_FAULT` | `src/control/control_port_dispatch.cpp` | `answer-only`：对端答了 quit 却不下线。判的是客户端的结论（`--session stop` 读成"跑了、判否"），坏的是对端不是产品 |

票面还点了 `$MMDM_DATA_DIR_ANSWER_FAULT`、`$MMDM_OPERATOR_ANSWER_FAULT`：它们在 `src/cli/main.cpp`；`$MMDM_OPERATOR_ANSWER_REFUSAL`、`$MMDM_OPERATOR_SILENT_ANSWER` 在 `src/operators/registry.cpp`。四处都不在本票点名的三片里，没动。

### 判据（377、378）

- `tests/test_377_the_deleted_names_move_no_answer.py`（**1 台窗口**）：环境里带着上面五条名字起那扇窗口的 python 入口，五个调用之后逐格判：`[PROPS]` / `[TIME-VIEW]` / `[PIXELS]` 三族的 `matched` 每格都是 1（控件那一侧与状态那一侧同一个答案、装配与拾取用的是控件自己的像素对），0 份模型那一块属性面板每一行都是 `prop.state.*` 填上取值；那一跑的输出里也不出现这五条名字中的任何一条。反证由这一跑自己的真读数拼出来：某一格 `matched` 改成 0、0 份模型那一格换成"目录那一行少了 `%1`"的样子，同一个判读必红并点名那一格。窗口预算 1（`tests/window_ledger.py` 的预算表与宿主表各一行）。
- `tests/test_378_the_registry_ignores_the_reading_arm.py`（**不起窗口**，两跑 `mmdm.exe --api-json`）：一次空手、一次带着 `$MMDM_OPERATOR_READING_ARM=<某条读数的名字>`，两次的算子面逐格相同（名字集合、`ways`、`a_reading`、参数表），并且那一跑里读数不止一条（不空转），输出里也不出现那条名字。反证：把一份出口里某条动作算子的 `a_reading` 翻成真，同一个判读必红并点名那条算子。

### 读数

- `mise run build` 绿；`mise run lint` 绿。
- `--tier fast --no-build -j 4`：上面动过的模块（183 / 185 / 203 / 286 / 130 / 114 / 64 / 377 / 378）60 个用例全绿。
- `--tier full --no-build -j 4 --pattern 'test_66*.py|test_68*.py'`：38 个用例全绿（这两条在全量档里）。
- 窗口族与界面族（票面那三片，`--tier fast --no-build -j 4 --pattern 'test_1[0-9]*.py|test_2[0-9][0-9]*.py|test_3[0-9][0-9]*.py'`）：1867 个用例，1854 绿、1 红、5 未判定、7 跳过。红与未判定都不是这一票的改动，两件都在原地可复现：
  - `test_133_the_first_windowless_host.TheLibraryGraphTest.test_the_port_core_tus_compile_without_qt_or_the_interface_layer`：它把 include 目录里带 `gui` 的那一条当成 Qt 的。这棵工作树叫 `hook-gui`，于是 `-I…\.dsh\wt\hook-gui\src` 命中了那一条；主检出里同一份 `compile_commands.json` 的 port-core 那七条 TU 命中 0 条。换一棵不带 `gui` 的工作树就绿，与产品无关。
  - `test_122_the_beat_clock_keeps_its_schedule` 的 5 个用例未判定（`no new block has started for 360s`）：它卡在 `setUpClass` 的 `one_reading()` 里那次 `op=widgets` 上（faulthandler 的栈：`control_port_support.exchange` ← test_122 第 102 行 ← 第 356 行）。用主检出那份没改过的产品 exe（`MMDM_GUI_EXE=<主检出>/build/mmdm_gui.exe`）跑同一份判据，同样卡在同一处 —— 所以不是这一票的改动，是这台机器上"真显示窗口的 widgets 那一读不回话"的环境问题。
- 收尾：`grep -rn 'TEST INJECTION' src/gui src/registration src/control` 只剩两条（`EXPORT_CANCEL_AFTER` 与 `WINDOW_HIDDEN_MS`，见上表）；`build/mmdm_gui.exe` 里那五个删掉的名字各 0 次、`build/mmdm.exe` 里 `MMDM_OPERATOR_READING_ARM` 0 次 —— 交付物里 `TEST INJECTION` 那 59 处在别的几片（session / eval / operators …），由它们各自的票收。
- `tests/test_110*` 一个字没动。

### 留给后面的事

- `tests/` 里还有十几处"跑之前先把这些名字清掉"的清单仍列着 `MMDM_WINDOW_SYNC_HALF` / `MMDM_OPERATOR_READING_ARM`（186 / 193 / 194 / 198 / 204 / 211 / 213 / 214 / 263 / 266 / 269 / 272 / 276 / 329 / 356）。它们是清一个不存在的变量，删不删都不改读数；而这些行里同时住着 01 / 02 两票的名字，我这一票动它只会在合并时让同一行冲突，所以留给收尾那一遍一次扫干净。
