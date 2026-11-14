# 10c2 报告：切换产品，删掉旧界面层与旧命令行层

分支 `stageii/10c2-the-product-switches`，基线 `67ab4c3c`。

| 提交 | 内容 |
| --- | --- |
| `21774034` | 切换：`mmdm.exe` 由 `src/cli` 出、`mmdm_gui.exe` 由 `src/gui` 出；旧的 `src/gui` / `src/cli` 目录消失 |
| `1c285477` | 界面层跑脚本：一个宿主、一个模块、一句句法（Python 宿主搬进宿主层，控制台与落到脚本上的菜单行走同一个解释器） |
| `5b2440e2` | 一个 schema，一份文档：两个前端的 `--api-json` 由同一处写 |
| `b217ae59` | 开场那一步点名模型（重新定基线） |
| `d14dba96` | 界面层那张表说清每条调用做什么；窗口那一个手势（见第五节）也在这一个提交里 |
| `ea461d1c` | 包验收改判产品现在这张脸（四条臂） |

## 一、切换清单（`21774034`）

- 根 `CMakeLists.txt`：`add_subdirectory(src/cli)` 与（Qt 在时）`add_subdirectory(src/gui)`；四条旧 `add_subdirectory` 全删。目标名 `mmdm_next` → `mmdm`、`mmdm_gui_next` → `mmdm_gui`，两个 `_next` 临时名不存在了。
- `src/gui` 的版本资源、`i18n` 目录拷贝、`python_scripts` 拷贝、python3*.dll 拷贝从旧 GUI 目标接过来；`src/cli` 的 python3*.dll 拷贝照旧。
- 旧 `src/gui`、`src/cli` 两个目录整个删掉（含旧的口、旧 `AppSessionHost` 的使用者、旧的 `--window-probe` 那一套）。
- `src/render`、`src/registration` 没有产品读者了（渲染在 `src/gpu_render` + 算子层），本票**不删**，留给票 11。

## 二、句法统一碰到的四处

`python <脚本.py> [-- 参数...]` 一句，两个前端同一句法（`host_next/python_script.cpp` 的 `the_script_this_line_names()` 是唯一一份）：

1. `docs/build/portable.md`（两处提到 `--script` 的段落）；
2. `tools/check_portable_window.py`（旧探针把脚本作为 `--script` 交进去那一处，本票改成 `python <脚本> -- <参数>`）；
3. `tests/door_support.py`（注释里"写成 `--script` 文件"那一句）；
4. `tests/test_06_portable_package.py`（`screenshot` 那一臂的 argv）。

另外 `benchmarks/in_process_command_cost.py` 的进程内那一跑原本是 `python --model ... --motion ... --script <文件>`，改成 `python <脚本> -- <模型> <动作>`（模型与动作由脚本自己 `add_model/select_row/open_motion` 装进去）。

**那个名字还在仓库里的地方**（都不是产品句法，是别的工具自己的选项）：`tools/per_command_baseline.py` 的 `--script-name/--script-path/--script-only`（它自己写的文件叫这个名字）、`mcp/` 里同名的一份。产品的命令行与界面层现在都不认识 `--script`（拿它当 argv[1] 会被点名拒绝）。

## 三、界面层跑脚本（`1c285477`）

`mmdm_gui.exe python <脚本.py> [-- 参数...]`：一个窗口、一个 `ScriptScope`、一段脚本。控制台的 `console` 与落到脚本上的两个菜单行（保存工程、退出）走同一个解释器、同一份会话。

五个随包脚本在新 exe 上（驱动 = 先 `add_model` + `select_row{bt} + `open_motion`，再跑脚本本身）：

| 脚本 | 步数 | 结果 |
| --- | --- | --- |
| `gizmo_probe.py` | 7 | 全 ok（拖拽 20 像素：骨的世界位置从 (378, 496.667) 到 (398, 496.667)） |
| `gizmo_window.py` | 10 | 全 ok |
| `timeline_probe.py` | 8 | 全 ok |
| `close_window.py` | 1 | 停在 `ask_choice`：**离屏没有显示，没人可问** —— 产品按名拒绝，这是正确的拒绝 |
| `save_project.py` | 1 | 停在 `ask_path`：同上 |

顺带补上的一件事：`gizmo_mouse` 的 `press` 此前只选中、从不开始拖 —— 旧产品按下就拖。现在按"指针下有没有手柄"分：有手柄就抓那个手柄，没有就选中并开始拖（`src/gui/interface_viewport.cpp`），于是脚本与鼠标按下是同一条路。

## 四、重新定基线：`tools/door.py`（`b217ae59`）

**这是重新定基线，不是修 bug。** 开场那串调用从三句变四句：

| | 之前 | 之后 |
| --- | --- | --- |
| 脚本 | `new_project` / `add_model` / `open_motion` | `new_project` / `add_model` / **`select_row row=model:0`** / `open_motion` |
| 在 `mmdm.exe` 上跑 | `KeyError: 'data'`（第一句：写算子不再回状态） | 四句全 ok |
| 去掉 `['data']` 再跑 | `open_motion` 按名拒绝：“this scene has no model to hang a motion on … there is no current model either” | `state`：`model_order=['#1'] end_frame=30` |

含义变了的读数：

- **桌面基线（`benchmarks/*`）**：`door_codes` 不再拼 `['data']`（写算子答一句话，没有那一格），记下的命令行因此少一个后缀、多一次调用；`two_models_one_move` 那条的“装配那一笔账”原本挂在 `digest scope=viewport_batch` 上，而这一层**按设计拒绝**算那一份（仪器 `probe_the_digest` 就判这一条），改挂在 `appearance`（这一层唯一的装配入口），`model_usage` 的第二格从 `model_usage_columns` 读到 `columns`。
- **便携包验收**：窗口路径不再点菜单，改成一件脚本走完整条路（见第六节）。
- **判据**：凡是“加进来就是当前模型”的地方都多一句点名（`tests/test_427` 的 `open_the_project`、`tests/test_428`、`tests/test_431`、`tests/two_model_project_support.py`）。工程文件里没有选择这一格（只有 `scene` + `viewport` + `session`），所以“读完工程就有一个当前模型”本来就不成立。

### 删掉/改写的那两条断言

- `tests/test_232_a_spec_writes_the_first_sample.py:305`：原本判“缺规格目录时报的是**默认**目录”。新句子点的是**这一次调用给的那个目录**（默认目录只在没点名时存在），断言改成判那一个目录出现在句子里，并且退出码从 `== 1` 放宽成 `!= 0`（拒绝是 2，产品那四个出口码之一）。
- `tests/test_233_the_camera_section_enters_the_spec.py:124`：原本判读数逐字 `[OK] <名>.vmd: 0 bone keys, 0 morph keys, 3 camera keys`。新读数是 `[OK] <名>.vmd: written, N bytes`。**这一句删掉**，不再改产品去凑它——同一个类里第二条用例已经不 import 产品、自己读 VMD 字节，判的正是“骨键 0、形态键 0、相机键 3”，措辞那条是它的重复。

## 五、一个 schema，一份文档（`5b2440e2`）

`src/host_next/api_document.{h,cpp}` 一处写；两个前端各只交自己的版本号。`src/cli/api_json.*` 与 `src/gui/api_json.*` 四个文件删掉，界面层自己那四个出口码常量也删掉（数字是算子层 `operators::kJudgedYes/kJudgedNo/kRefused/kNoSuchName`）。

| | `mmdm.exe` | `mmdm_gui.exe` |
| --- | --- | --- |
| schema | `mmdm.api.next/2` | `mmdm.api.next/2` |
| 节 | `schema, version, exit_codes, python_module, operators, control_port` | 同左 |
| 算子 | 72 | 111 |

差集 39 条，名字与 10b4 那张清单逐个相同。除 `operators` 之外每一节逐字节相同（`python_module`、`control_port`、`exit_codes` 都比过）。

顺带：111 条里原本每一条都没有 summary（界面层的 `a_call` 从不设它），文档里那 39 节因此空白，包验收的 SKILL 指针判据当场红。现在 39 条各有一句英文人话（`d14dba96`）。

## 六、包验收：改判产品现在这张脸（`ea461d1c`）

旧的窗口路径判据读的是旧实现的探针接口（`[STEP] window op …`、`[OK] window action …`、`$MMDM_FILE_DIALOG_ANSWERS` 那条注入）。这些随旧界面层一起没了，于是四条新臂：

1. **菜单接得上**：那个二进制自己报的菜单表（`--call capability_table` 的 `menu` 那一格，30 行）逐行判——落在调用上的 28 行，命令名必须在这 111 条里；落在脚本上的 2 行，文件必须随包；每行都有显示文本。
2. **那条路走得通**：`python <脚本> -- <参数>` 在包里那个 exe 上走 `new → add_model → select_row → open_motion → 擦洗 → digest → save_project → 回 0 → 回同一帧 → digest → new → open_project → state → digest`，15 条调用全 ok；工程落在包外；读回来有模型有动作、活末帧 == 30（资产清单给的那个数）；存盘前、回绕后、读回来那三个 64 位逐字相同。
3. **控件树**：`--smoke-test` 自己那条汇总读数（18/18 关键控件、4 个菜单、两种语言、gaps=0）。
4. **目录的键齐全**：这张表的每一行在包内 `i18n/catalog.tsv` 里都有那一种语言的文本（34 个键），且没有多出来的 `action.*`。

删掉的：`tools/window_batch.py`（旧 `[VIEWPORT]` 行的解析）、`tools/check_portable_window.py` 里 8 个解析函数与旧的 8 步脚本、`$MMDM_FILE_DIALOG_ANSWERS` 那条注入的用法。`--self-test` 的十一条反证照旧（第 9 条改成“拿掉 `platforms/qoffscreen.dll` ⇒ 窗口路径红并点名 offscreen”）。

## 七、账要清：旧层现在还有人连吗

- `git grep '#include "gui/\|#include "cli/' -- src`：只剩新两层自己的目录（`src/cli/birth_view.*`、`src/cli/main.cpp`、`src/gui/*`）。
- `src/cli` / `src/gui` / `src/cli_next` / `src/gui_next` 四个旧目录名都不在构建图里（`grep -c 'cli_next\|gui_next' build/build.ninja` = 0）。
- **`src/session`、`src/operators`、`src/render` 一个字没动**（票 11 的活）。`mmdm_session_next → mmdm_session` 那条临时边仍在，留给票 11。
- `host_next::AppSessionHost` 与 `HostSessionLender`：**还没死**，但已经不是产品的一条路——新的界面层用 `host::SessionHost`，端口那一侧的 `PortErrands` 现在由 `src/gui/window_gesture.cpp` 自己实现（与命令行那台宿主同一形状）。这两份文件本票**没有删**：它们仍然编译进 `mmdm_host_next`，但没有任何产品入口用到。删它们（连同 `session::AppSession` / `app_picture` / `FileDialogAnswers`）是票 11 的范围。

## 八、发现并补上的一个洞（`d14dba96`）

切换之后，`mmdm_gui.exe` 没有“双击打开窗口”这个手势：不带参数时它按名拒绝，控制端口也从来没有人开过（只有命令行那台无窗口宿主持有端口）。原因是那两百多行住在旧 `src/gui/window_launch.cpp`（57 行）+ `src/gui/control_port.cpp`（418 行）里，随旧层一起删掉了，而影子树那一侧没接过这段。

本票补上（`src/gui/window_gesture.{h,cpp}`，约 230 行）：`QApplication` + `MainWindow` + `ControlPort`（`PortErrands` 用这个窗口的 `SessionHost`），一个 `QTimer` 每次 `refresh_modal` + `drain_once`，端口文件写在数据根 `config/control-port.json`、正常关窗时删掉；`--port N` / `--no-port` 接受，`config/control-port` 写 `off` 就整机关掉（`source=preference`）。`MainWindow` 实现 `host::HostView` 那两个问题（有没有模态、这一次画哪一对像素），模态那格由 `ask_choice` / `ask_path` 自己记账（离屏平台上 `activeModalWidget()` 答错）。

读数：`[PORT] listening=1 address=127.0.0.1 port=1779 protocol=mmdm.control/8 pid=… source=default`；一条 `run_script` 请求回来 `{"status":"ok","result":{"up":-1}}`；未知算子回来 `mmdm.UnknownOperatorError`；`control-port off` 时 `listening=0 source=preference`、不写端口文件。

## 九、六条读数

| 判据 | 读数 |
| --- | --- |
| 1 `--api-json` | 命令行 72 / 界面层 111 / 差 39（名字与 10b4 清单逐个相同）/ schema 同一个 `mmdm.api.next/2` |
| 2 结构自检 | `mmdm_gui.exe --smoke-test`：`key widgets=18/18, menus=4, gaps=0`；`--self-test`：`window=320x200 … top-level widgets=1`；`offscreen session: released devices=1 targets=1 pipelines=1 static_geometry_uploads=0`（`--smoke-test` 与 `--call` 都印这一行） |
| 3 同一输入两次 | `--api-json` 两次 sha256 相同；`--smoke-test` 两次 sha256 相同 |
| 4 包含检查 | `#include "gui/` / `#include "cli/` 只在新两层自己的目录里 |
| 5 仪器与档位 | `instrument done steps=483 failures=0`；fast 134；full 196；`mise run pack` 出 zip |
| 6 兼容层 | 零兼容端口、零转发头、零旧目录残留；产品的 `--script` 不存在 |

`mise run pack` 的读数：`77 entries, 29467693 bytes`，全 11 条反证 + 两个正控都过。

## 十、这一票没做完的部分

- `src/session` / `src/operators` / `src/render` / `src/registration` 及其临时边、`AppSessionHost` / `HostSessionLender` 与 `session::AppSession` / `app_picture` / `FileDialogAnswers` 那一族：票 11 的清单里点名删。

## 十一、末次读数

| 判据 | 读数 |
| --- | --- |
| fast | `cases=134 passed=134 failed=0` |
| full | `cases=196 passed=196 failed=0` |
| 仪器 | `instrument done steps=483 failures=0` |
| 包 | `mise run pack`：`77 entries, 29470563 bytes`，11 条反证 + 两个正控都过 |
| `--api-json` | 72 / 111 / 差 39 / 同一个 `mmdm.api.next/2` |
| 同一输入两次 | `--api-json` 与 `--smoke-test` 各两次逐字节相同 |
| 包含检查 | `#include "gui/` / `#include "cli/` 只在新两层自己的目录 |
| 兼容层 | 零兼容端口、零转发头、零旧目录残留 |

## 十二、两处补写

### 1 `appearance` 与 `viewport_ledger` 分的是两件事

- `appearance` 答的是**版本**：`frame / edit_identity / view_key / pose_sha256 / physics_advanced`。「还是不是同一张画面」读它（`pose_sha256` 逐字回来就是同一张）。
- `viewport_ledger` 答的是**那一批字节的账**：`handovers / beats / picture / frame / instances`。「装了一批没有、交了几次」读它。
- 那一批字节的**身份**（`frame:-?/start:-?/preview:…/edit:<64 位>/instances:N/vertices:N/indices:N`）由 `beat_viewport` 自己答案里 `picture` 那一格给；写它的一处是 `src/operators_next/viewport_scene.cpp` 的 `text()`，读它的只有 `tests/test_428` 这一条判据。

于是裁掉的那两条检查（旧 `appearance.upload_frame / upload_vertices`）不是「换个格再判一遍」：`beat_problems` 的第 1–3 条已经按**那一拍自己的答案**判完了「交的是哪一帧」与「真的交了一批」。两个来源判同一件事，是第二处，不是更严。顺带改的两件：删掉末键之后那条 `set_frame(末帧)` 按名拒绝、游标钳到范围内的帧，于是「同一帧还是同一批字节」按**删前删后都站得住的那一帧（第 0 帧，这个编辑不碰它）**判；撤销之后范围回来了，末帧又可以站，那一份与删之前的末帧逐字比（`tests/test_428` 的 `BYTES_ARM`）。

### 2 窗口开窗手势与控制端口补回来了

这一处不在票面 A–F 里，是**产品主入口**的补齐（`d14dba96`；两处读数补齐在 `91e6c449` / `7693a5d0`）：

- **谁在用它**：`mmdm_gui.exe` 不带参数时（人双击它）走 `the_window_runs()`：`QApplication` + `MainWindow` + `ControlPort`，`app.exec()` 跑控件循环到窗口关掉。其它每个手势（`--call` / `--smoke-test` / `--picture` / `python`）仍是同一扇窗口的无头一跑，不进这一段。
- **端口的活由谁答**：`PortErrands` 由这扇窗口自己实现（`ScriptScope` 开在它的 `SessionHost` 上、`cancel_the_export` 按名喊一条），与命令行那台无窗口宿主同一个形状；模态那一格由 `ask_choice` / `ask_path` 自己记账（离屏平台上 `activeModalWidget()` 答错），`refresh_modal` + `drain_once` 挂在一个 `QTimer` 上（`control_port_poll_interval_ms()`）。
- **端口文件写在哪**：`<便携数据根>/config/control-port.json`，内容 `{address, port, protocol, pid, authentication, limits}`；目录没有就建；窗口正常关掉时删掉，硬结束就留下（下一次启动按端口问一句再决定信不信它）。
- **三条规矩**：
  1. `--port N`：听那个号（0 = 让系统挑一个），`source=command-line`；
  2. `--no-port`：这一跑不要端口，`listening=0 source=command-line`；
  3. `<数据根>/config/control-port` 写 `off`：整机不要端口，`listening=0 source=preference` 且句子里点名那份文件；这份文件不存在 = 新装 = 开着（`source=default`）。

读数：`[PORT] listening=1 address=127.0.0.1 port=1779 protocol=mmdm.control/8 pid=… limits=… file=…config/control-port.json source=default reason="no …config/control-port (a new install: the port is on unless that file says off)"`；一条 `run_script` 请求回来 `{"status":"ok","result":{"up":-1}}`；未知算子回来 `mmdm.UnknownOperatorError`；`control-port` 写 `off` 之后 `listening=0 source=preference`、不写端口文件、那个号上没人听。
