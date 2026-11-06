# 万物皆算子：落地顺序与现场

base 提交：`0b00159b`（main，工作树干净）。文档已先行（PHILOSOPHY、ADR 0047、词汇表、spec），本批只写代码。
票面：`.scratch/all-things-are-operators/issues/`（票面为准）。

## 顺序（expand → migrate → contract）

| 波次 | 票 | 前置 |
| --- | --- | --- |
| 1 | 01 读数交回类型化的答案、03 `ask_path` 成算子、07 输入与播放走算子、08 常驻拍归宿主 | 无 |
| 2 | 02 补三格读数（01）、04 第二个模块消失（03）、05 脚本是文件（03）、06 落点只剩两种（05）、09/10 控件改读读数（01、02） | 见左 |
| 3 | 11 窗口不持会话（05、07、09、10）、12 没有全局窗口指针（08、11）、13 只读借条没有可写的一半（11）、14 声明表少四格（05、13）、15 入口表消失（05、07、11） | 见左 |

11 是收口：它要等 07、09、10 全部把直读直写搬走才编得过，不许提前删访问器。

## 每票的验收口径

- 一票一 commit，英文小写祈使句前缀：`readings:` / `ask:` / `input:` / `beat:` / `scripts:` / `landings:` / `refresh:` / `window:` / `borrow:` / `declarations:` / `entries:`。
- 一票一工作树 `.dsh/wt/opNN`，分支 `op/NN`，base 是当时的 main；主检出归 lead（集成档在主树跑）。
- 实现者报自己那趟 `mise run build` 与 `mise run test --tier fast` 的读数与结果文件路径；动到测试机器或构建入口时追加 `--tier self-test`。
- 全量档整跑只在收尾由 lead 跑一次；只收在全量档的模块用 `--tier full --pattern` 窄跑练到。
- 不新增判据（spec「判据决定」）；既有判据按行为改名/改落点，期望值只有"性质变了"才改，并在票面报告里写清换了哪几条。
- 票面由 lead 收账（标 landed、记 lead 那趟读数与前提），实现者不改 `.scratch/`。

## 进度

- **波次 1 派单**（base `0b00159b`）：01 → `.dsh/wt/op01`（4 核）、03 → `.dsh/wt/op03`（4 核）、07 → `.dsh/wt/op07`（3 核）、08 → `.dsh/wt/op08`（3 核）。
- **基线读数**：`20261105T100911Z-fast-j8` = 1379/0 绿（main `0b00159b`，exe `e723abd1`）。
- **01 landed**（`ab37f3c2`）：`OperatorAnswer` + `AnswerShape{None,Text,State,RowModel}`；`state` 交 `AppState`、`row_model` 交 `RowModel`，文本由口序列化；`--api-json` 逐字节不变（sha `eff0304d`，lead 复核同一份）；声明里"答案带数据"变成派生。
- **03 landed**（`33814d94`）：`ask_path(kind)` 成算子（界面层、只挂只读那一半），答案队列搬到宿主面、会话上那格删除；lead 复核：`--api-json` 五格种类齐、注入一条答案答出那条路径、未知名按名拒绝并报全五格。
- **08 landed**（`1b8ae32a`）：`control/resident_beat.*` + `gui/window_beat_clock.*` + `gui/window_view.cpp`；窗口那一侧的钟、日程、推世界、装配、交接全删，`shell.cpp` 1435 → 1401。
- **集成（01+03+08）**：快档 `20261105T110221Z-fast-j6` = 1379/0 绿（main `10e45a74`，dirty=no）。合 08 时三处冲突由 lead 解：`host.h`/`host.cpp` 两侧都留（文件对话框队列 + 宿主的拍），`gui/control_port.cpp` 取 08 的删法（`WindowPortView` 整块），并清掉 03 留在 `shell.h`/`window_view.cpp` 的 `ask_path` 覆写。
- **波次 2 派单**（base `10e45a74`）：02 → `.dsh/wt/op02`（4 核）、05 → `.dsh/wt/op05`（5 核）；07 仍在第一棵树里跑（3 核）。04 排在 05 之后派（04 删 `mmdm_gui` 模块，而今天那两条硬编码脚本还在用它，顺序反了会红）。
- **02 landed**（`af94ead3`）：`display_switches` / `panel_switches` / `playback` 三条读数（界面层，只读，Text 答案），读的就是 `render_display` / `switch_panel` / `play_pause` 写的同一格；lead 复核 `--api-json` 三条都在（98 条算子）。答案形状沿用 `Text` 而不是新造一个布尔形状——09/10 若要 C++ 侧免解析地取值，在它们自己的票里说清。
- **09 派单**（base `21f3eb88`，4 核）：`.dsh/wt/op09`。
- **07 landed**（`12c4a0bd` + 合流 `4aad6527`）：`view_mouse` / `gizmo_mouse` / `viewport_key` 三条输入算子（`interface_viewport_input_operators.*`），视口与时间视图不再写会话（`viewport.cpp` 1026 → 617），`beat` 是新的写算子；播放走格那条调用落在 `control/resident_beat.cpp`（`src/gui/` 一处都不开）；`HostView::the_playback_walks_a_beat` 随"没有人调"删掉；`note_the_call` 里为 `beat` 留了具名例外（拍子只让时间视图落帧，不整窗刷新），读数是播放 22~26 拍 `widgets.refreshes` 2→3→3→4。
- **10 派单**（base `d16e60a8`，4 核）：`.dsh/wt/op10`。派单里明写：02 那三条开关读数是文本答案，菜单勾选要真值 ⇒ 允许在 `AnswerShape` 上加一格小类型，不许在控件里 parse 文本。
- **05 landed**（`91924528`）：菜单行落点是"数据根下的相对 `.py`"（绝对路径具名拒绝、文件不在=不可用），`src/python_scripts/save_project.py` 是第一条真用户（读落点 → 没有就 `ask_path` → 存），两条硬编码脚本 / 那张表 / 两个名字常量全删；`run_file` 每次一份新命名空间、traceback 指盘上文件名与行号；`PACKAGE_TEXT_FILES` 加一行、包内清单 73 个文件逐字节对账。导入 PMX 行回到算子落点（`add_model` + 路径来源参数）。
- **04 派单**（base `ae16b684`，4 核）：`.dsh/wt/op04`。含 lead 追加的一条：两个问人算子声明成可见、散文从窗口模块块搬进可见那一半（`mise run pack` 的文档对账是它的验收门）。
- **09 landed**（`44a8167a` + `27889e8a`）：结构视图与右键菜单只持"上一次答案"（`row_model` + `state`），四个控件文件里 grep 不到会话读写；答案的文本改成按需生成（生成器 + 已生成那一份），按名调用的 `data_json` 逐字节不变（`row_model` 52052 B `a86f99e0`、`state` 938 B `21640603`）。实测每次刷新省 0.95 → 0.03 ms（miku.pmx 206 骨）。
- **10 landed**（`79fb8509`）：`AnswerShape::Switches` + `SwitchCells`（"取不到 ≠ 答了关"），三条开关读数改成这个形状；状态行五格的文本解析器整段删除（五格改由 `AppState` 拼，格式逐字不变）；属性面板与时间视图收类型化答案，时间视图的 `owner_` 与三个行来源成员删除。
- **10 的合流交给它自己**：它与 09 各造了一个 `session::row_model_answer`（09 在 `session/row_model.h`，10 在 `session/operator_list.h`），且给 `structure_menu` 留的转发重载在 09 落地后已无调用者 ⇒ 让它 `git merge main` 合成一处、删重载、`of_switches` 适配按需文本。
- **04 landed**（`db2567e7`）：`ask_choice(question, options)` 成算子（空选项 / 答案不在选项里各自具名拒绝），两个问人算子声明成**可见**；`python_ui_module.cpp` 删除，`import mmdm_gui` 只留一条永远失败的 inittab 并说清"这一版只内嵌一个模块"；宿主面两条问人虚函数与 `UiAskAnswer` 整个类型随之删除；机读清单少 `python_module_gui`、schema `mmdm.api/22`；随包文本只剩一份模块说明（`api_doc.py` −151 行）。**pack 由红转绿**（zip sha `ab96557f…`），它自己那趟全量档 1516/1516 绿、快档 1382/1382 绿。
- **06 派单**（base `3ffd5c4b`，4 核）：`.dsh/wt/op06`（帮助两条成算子、退出那条落成脚本、第三类落点消失）。
- **10 landed**（`79fb8509` + 合流 `59de4213`）：`AnswerShape::Switches` + `SwitchCells`；状态行五格的文本解析器整段删除；属性面板与时间视图收类型化答案。合流时它把与 09 重复的 `row_model_answer` 合成一处（留 09 那份按需文本）、删掉给 `structure_menu` 的转发重载，并给了状态行/菜单勾选/机读清单的逐字对照（两份 md5 相同）。
- **06 landed**（`3ca29e54`）：`AppActionLanding` 只剩 {Operator, Script}，`window_own_commands` 那张小表与 `quit_the_window`/`[QUIT]` 全删；`help_usage`/`help_about` 成算子（payload 走既有携带证据那条路）；退出一条 `src/python_scripts/close_window.py`（脏才问、选存就按存盘那一行、选取消不关）；落点找不到在一处具名拒绝。`[MENU] rows=30 operator=28 script=2`。
- **11 派单**（base `9551cca0`，5 核）：`.dsh/wt/op11`（收口：删 `MainWindow::session()`、借条只在一次调用里、进程全局会话绑定消失、`python` 的作用域由宿主开）。
- **05 补一枪 landed**（`e376fe33`，merge `82f07fa6`）：捕获改成一叠帧（一次执行一帧、只有最外层装捕获、取 traceback 那一段改成暂停记帐）；两层与四层嵌套各留各的 stdout，`test_91` 那三条"stdout 被换掉后仍记帐"的既判据未改期望值。

- **11 landed**（`86d03df7`，merge `bebaec98`）：`MainWindow::session()` 两个重载与成员 `session_` 删除（`src/gui` 里"为了调算子去拿会话"的四种写法一处不剩）；`WindowSessionAccess` 只持宿主引用 + 两个前台名 + 解释器；`SessionAccess` 移进算子层、由 `OperatorDoor::ScriptAccess` 按"这一段跑"携带（可嵌套）；`SessionHost::call` 是全进程唯一的"借条→口→判词"；进程全局会话绑定 `set/clear/bound_session_access` 全删。编译器证据：控件里写 `host_->session().state()` 报 `use of undeclared identifier 'host_'`、驱动文件里写回 `window.session()` 报 `no member named 'session'`。
- **13 / 15 派单**（base `bebaec98`）：13 → `.dsh/wt/op13`（4 核，只读借条没有可写的一半、`flush` 不再是只读）、15 → `.dsh/wt/op15`（5 核，入口表消失、探针变脚本、`--screenshot`/`viewport_render`/`skin_arms` 删除）。12 排在 13 之后派（两张票都要动 `operators/registry.h` 与界面层算子）；14 等 13。

- **13 landed**（`7ae29218`）：`ReadingContext::session` 收窄成 `const Session &`，可写那一份只在 `InteractionContext::writable_session`；`flush` 从只读改成带写那一半（机读清单 `readonly=false`）；五条只读算子的记账改走窗口那两格，不再拿会话；编译器证据：只读算子里 `ctx.session.note_what_this_call_did` → `has type 'const Session', but function is not marked const`、`static_cast` 到可写会话 → `casts away qualifiers`。
- **用户改了一条决定**：`ask_choice` / `ask_path` 改 **Internal**（用户："我想不出用户会想用它们的理由"），`## Operators` 里专门介绍它们的两段连同示例删掉 ⇒ 派 04 的作者在 `.dsh/wt/op04b`（3 核）做，验收门是 `pack` 的文档对账仍绿。
- **12 / 14 派单**（base `0f86ad22`，各 3 核）：12 没有进程全局的窗口指针（借条上五格能力）、14 声明表少四格（含机读清单那一格，号跟着换）。
- **15 landed**（`bc0a0b28`）：入口表那 19 个文件删掉，`mmdm_gui` 只剩 `python`，时间视图与镜像三条探针变成 `src/python_scripts/` 下的脚本并进包内清单，`--screenshot` / `viewport_render` / `skin_arms` 与其判据一起走；抓图只剩 `screenshot` 算子一条路。合流时与 04b 在 `tests/window_ledger.py` 撞了一处（新测的计数 vs 你的决定带来的散文），按"数字取新的、散文按决定"解。
- **14 landed**（`ccb98076`）：`creates_the_session`、`has_session`、`answer_carries_data` 三格删掉（"需要活会话"在本票之前已删）；机读清单 `mmdm.api/22 → /23`，Python 面按答案形状决定要不要解析数据；空工程 `state` 37 → 36 格，唯一差集是 `has_session`。
- **12 landed**（`892342b6`）：`src/operators/window_side.h` 五格能力（抓图 / 泵一拍 / 跑一段控制台 / 按一个菜单项 / 问一句）由宿主填进借条，`g_the_window` 与 `the_window_of_this_call` 归零；`pixel_of` 挪到带写那一半（投影推世界）。留了一处 `dynamic_cast` 还原点（控件算子要具体控件），已记进债。
- **十五张票全部 closed**（`issues/*.md` 标 landed 并附 lead 独立复核）；集成快档 `20261105T173620Z-fast-j4` = 1360/0 绿（main `0c7109a0`，含 14 不含 12）；12 合入后 main `39536dd9` 构建绿，控制口驱动真窗口的播放读数：0.8 s 里游标 0 → 26、暂停 28、`playing=false`。

## 债（收尾前决定：修 / 记进票面 / 留给下一批）

- `g_interrupt_requested` 仍是进程全局，内层脚本一开头会清掉它 ⇒ 外层在此之前收到的打断会丢（05 撞到，同一族"一次运行的状态不许清别人"）。
- 探针入口（`window_probe` / `viewport_probe` / `time_view_probe`）仍自己造会话；`TimeView` 还持 `TimelineSession*` 只为驱动它们 —— 15 收。
- `AppSession::the_row_model_version()` 现在没有读者（窗口改用 `AppState::changes`）。
- `save_project.py` 的"读落点 → 问 → 存"与 `AppSession::save_project` 空路径时自己那份规则并存（05 既成事实，06 没抄它）。
- 帮助 payload 走"携带证据 + 世代号"，三个读者各抄同一串格子（06 说值得收成一处）。
- `closeEvent` 的 spontaneous 分支没有判据（套件造不出窗口系统那一关），只能手验；要进套件需要产品自报一格"这一关是窗口系统发起的"。
- README 的"包内容"那一节没提新目录 `python_scripts/`（打包判据不要求）。
- `tools/check_portable_docs.py:139` 与 `tools/pack_portable.py:292` 的计数消息里还列着 `python_module_gui`（现在恒为 1，只是消息不是判据）。
- `src/render/render_frame_session_operator.cpp:32` 的注释与它那一行对不上（01 发现，改动前就如此）。
- **06 压后**：退出那条脚本要"问一句"，而问一句现在是 `mmdm_gui.ask_choice`、04 之后才是算子 ⇒ 06 排在 04 合入之后派，免得写两遍。
- **已知红（记在 04 头上）**：`mise run pack` 的文档对账报 `other-half-section: … a section for the operator ask_path, which this exit reports as internal`。来路：`tools/api_doc_prose.md` 的窗口模块块里有 `### ask_path` / `### ask_choice` 两节（它们写的是 `mmdm_gui` 的模块 entry），03 把 `ask_path` 做成内部算子后，可见那份文档里出现了内部算子的同名节。04 删窗口模块块时这条自然消失；**但两个问人算子删完之后不许变成没有文档的算子** ⇒ 04 把它们声明成可见（prose 随 `{{operators}}` 生成，散文段从模块块搬进可见那一半、示例换成 `mmdm.invoke_operator`）。只在全量档 / `pack` 里露出来，快档看不到。
- **07 回票待合流**（`12c4a0bd`）：base 是 `0b00159b`，与已合入的 08 正面撞——已发回原代理人 `git merge main`，把"播放走格开一次 `beat` 调用"重挂到 `control/resident_beat.cpp`，并回答"每拍一次整窗刷新"是否越过 08 的验收第 5 条。

## 收尾

**集成读数（main 上，十五张票全部合入）**
- 快档 `20261105T183441Z-fast-j8`：`cases=1360 passed=1360 failed=0 errored=0 skipped=0 => green`（@`96857373`，dirty=no，exe-sha256 `4697614a…`）。
- 全量档 `20261105T183953Z-full-j10`：`cases=1491 passed=1491 failed=0 errored=0 skipped=0 => green`（@`96857373`，dirty=no，同一个 exe-sha256）。
- 包：`build/dist/MikuMikuDream-0.1.0-win64-portable.zip` 77 个文件、30464057 字节、sha256 `6ee8eb9a…`；包内 `docs/PYTHON-API.md`（54782 B）里 `ask_choice` / `ask_path` 零命中，`docs/PYTHON-API-INTERNAL.md`（22713 B）里两节都在（内部那一份的判据要求"出口报的内部算子逐条成节"）；`docs/SKILL.md`、`docs/CONTROL-PORT.md` 里不再有 `--screenshot` / `timeline_window` / `viewport_render`。

**与基线 `20261105T100911Z-fast-j8`（1379/0）的 `readings compare`**
| 模块 | 例数 | 窗口冷启 | 谁改的、为什么 |
|---|---|---|---|
| 整跑 | 1379 → 1360（−19） | — | 见下面五行 |
| `test_128_two_python_exports` → `test_128_one_module_and_the_two_asking_operators` | 7 → 9 | — | 04 重写：一个模块（`mmdm`）而不是两个；04b 又删掉"文档里那两段示例"那一条（示例随你那条决定不存在了） |
| `test_130_quit_with_save_prompt` | 15 → 9 | 预算 8 → 6、实测 5 → 6 | 06：退出那条落成脚本 `close_window.py`，三条臂取代原来那一族 |
| `test_28_gui_screenshot` | 14 → 9 | 预算 28 → 3、实测 16 → 3 | 15：抓图只剩 `screenshot` 算子一条路（`--screenshot` 与它那四臂一起删） |
| `test_181_the_shot_entry_draws_the_frame` | 6 → 0 | — | 15：它判的那个入口不在了（抓图由算子判，`test_28` 与 `test_06` 接手） |
| `test_300_the_two_arms_skin_the_same_pixels` | 4 → 0 | — | 15：两条 skin 臂删掉（spec 点名删 `skin_arms`） |
| `test_122` / `test_125` | 4 / 9（不变） | — | 14：格子删了，判据在原地改判"出口一行都不报" |
| `test_91` | 17（不变） | 预算 31 → 17、实测 18 → 17 | 15：入口清单那几臂删掉，窗口冷启跟着降 |

契约之外的三行（不折进 value）：`PERF blocks 201 → 199`、`floor 132.6 → 138.2`、`work 1060.7 → 1105.8`——测试档自己的性能读数，浮动来自并行度（`-j8` 对 `-j8`，但机器负载不同），不是判据。

**spec「不做的事」逐条核（仓库里的现状，不是转述）**
1. 算子彼此正交、无副作用、不互相调用 —— 本轮不动。现状照旧：`grep -rn 'OperatorDoor::instance().call' src/` = 14 处、7 个文件（`edit_seam` 8、`digest_sources` 2、`app_session_readings` 1，`host` / `resident_beat` / `embedded_python_module` / `gizmo_session_controllers` 各 1）。本批没有新增一处"算子调算子"，也没有去拆已有的那几处。
2. 渲染器与视口那一侧的归属不动 —— 推一拍搬到了宿主（`control/resident_beat.cpp` 发装配与交接），谁装配、谁画像素没变。本批对 `src/render` 的改动只有两处：删 `src/gpu_render/skin_arms.*`（spec 点名要删）与 `render_frame_session_operator.cpp` 的 4 行 const 化（12：让只读的 `render_frame` 在 const 会话上装配一张）。
3. 控制端口的协议不新增动词 —— 仍是 `run_script` / `kill` 两条（`control_port_dispatch.cpp` 的两句拒绝把这两条念出来）。本批只把"跑的那一段"从入口换成算子。
4. 界面层那一侧的用法文本只随入口表删减而删减 —— `usage_text.cpp` 从"每个入口一段"变成三行用法 + 旗标块 + 一段散文；同一批事实（一个名字、几条旗标），没有新增承诺，`--help` 仍只收可选的那一个名字。

**按 ADR 0047 逐字核出来的一处差距（不是缺陷，是"还没字面成立"）**
ADR 第 7 句说"口之外没有第二个地方把引用交出去"。今天 `SessionHost::session()` 仍是公开的，`src/gui` 里 65 处用它，三类：接线（回调 provider、监听、导出进度、事件泵）、答案构造（`the_*_answer(host_.session(), surface)` 那一族）、记账（`note_what_this_call_did` / `land_the_refusal`）。
没有一处拿它**动作**：控件不经过口改不了会话（13 已把它做成类型——只读借条拿不到可写那一半），`Viewport` 手里那个 `gizmo_session_` 指针已经不在了（11/12），控制台拿到的 `mmdm::Session*` 只用来开一次 `ScriptScope`。所以"一个入口"成立、"一个持有者"还只是半字面 ⇒ 记成下一批的第一张票（见债第 1 条）。

**债（决定：下一批第一张票 / 留着）**
1. `SessionHost::session()` 公开 → **下一批第一张票**（上面 65 处，把访问器收私有、只留 `borrow_a_ticket` / `call` 两扇窗）。
2. `src/gui/session_executor.cpp` 唯一的 `dynamic_cast<MainWindow*>(ticket.window)`（26 处控件算子要具体控件）→ 留着：要消掉它就得把控件算子也做成能力 = 抽象窗口面，ADR 0047 的「被否掉的替代」已否掉。
3. `src/session/session_rows.cpp` 唯一的 `static_cast<AppSession&>`（行表两半共用一张实现，11 条只读行里 8 条要调非 const 读命令）→ **下一批**（先把那些读命令变成 const）。
4. `g_interrupt_requested` 仍是进程全局、内层脚本会清 → 留着（没有判据覆盖，记一笔）。
5. 器械里 `TAG_ENTRY` / `TAG_ENTRY_PARAM` 已无发报者（解析分支是死代码）；`test_122_operator_answer_carries_data` 的 exe 名与文件名仍带着已删的格名 → **下一批**改名时一起收（要动 `run_all_graph.py` 14 处）。
6. 探针读的 4 处 `has_session`（`AppPhysics` / `AppViewCamera` / `TimeView::Report` / `GizmoEvents`）与 `time_view` 里那句 no-session 文案 → 留着（读者是 `window_script.cpp` 的自报读数，不是算子面）。
7. `embedded_python_module.cpp` 那句"这一跑没有会话"的拒绝句（14 点名过期）→ 留着：它只在"一段脚本没开作用域"时可到，真实调用点都开；改它等于把两处条件式开作用域改成无条件，不属于声明表。
8. 小账：`AppSession::the_row_model_version()` 无人读；`save_project.py` 与 `AppSession::save_project` 的空路径规则并存；帮助 payload 的三个读者各抄同一批格子；`closeEvent` 的自发分支无判据；README 的包内容一节没提 `python_scripts/`；`check_portable_docs.py` 与 `pack_portable.py` 的计数消息仍列 `python_module_gui`；`render_frame_session_operator.cpp` 的注释与它下面的代码相反；`SessionBorrow` 仍是 `AppSession` 的成员。
9. ADR 0034 里引的读数还有 `has_session=1` → 不改：ADR 记的是当时的决定与它依据的那份读数。

**本批发现并修掉的文档漂移**（`docs:` 那笔提交）：`docs/glossary/operator-layer.md` 的「入口」词条换成「窗口程序的名字」（连同四处交叉引用）、`docs/agents/instrument-self-report.md` 的两行行形（少 `answer_carries_data` / `live_session` / `creates`，删 `ENTRY` 两行）、`docs/glossary/format-distribution.md` 的一句（`python` 入口 → `python --script`）、`GLOSSARY-MAP.md` 的节名。

## 第二批：会话只在调用里（票 16–22）

票面在 `issues/16…22`（`a6e39ab2`）。按"把改动变容易"的顺序排：16（重入合法）与 17（窗口不设防）是预置，19（导出是作业）与 20（控件不持有会话部件）互不依赖，18 等 16，21 等 18，22 收口（等 18/19/20/21）。

- **16 派出**（`ticket/16`，2 核）：口删 `a_listener_may_not_call`，`a_listener_is_running_` 只留给 `listen`/`stop_listening`，`say_the_call` 照旧通知嵌套调用，刷新留在监听里、循环由监听者自防。
- **17 派出**（`ticket/17`，3 核）：删 `WindowSide` 与借条上那一格、`HostView` 不再继承、`dynamic_cast<MainWindow*>` 消失，界面层自己持有这一跑的窗口（`the_window_of_this_call()`）。
- **19 派出**（`ticket/19`，3 核）：导出成作业（start/progress/cancel），邮箱是快照，工作线程自己收尾删目录，窗口定时器轮询；泵与进度回调两条登记死。
- **20/18/21/22 排队**（核数：三棵小树 9 核 + 16 的 2 + 19 的 3 + 17 的 3）。

### 这一批落地的小账（已合入 main）

- `debt/small`（`929c042c` → `08c5ca66`）：删无人读的 `the_row_model_version`、删 `render_frame_session_operator.cpp` 那条与代码相反的注释、两处计数消息不再列已删的 `python_module_gui`、README 包内容补 `python_scripts/`。
- `debt/instrument`（`3573aead` → `d480000f`）：器械删 `TAG_ENTRY`/`TAG_ENTRY_PARAM` 死分支；`test_122_operator_answer_carries_data` 改名成 `test_122_the_answer_shape_is_one_declaration`（目标 `the_answer_shape_test`，`run_all_graph` 16 处引用）。**代价点名**：删掉 `test_no_operator_row_carries_the_answer_data_cell`（它的针就是已删的格名），快档例数 1360 → 1359。
- 改名会在 `tests/__pycache__` 与 `build/` 留下旧名字的 `.pyc`/`.exe`，会让"grep 归零"与 runner 的构建图对账误报——收尾时统一清。

### 文档（等代码落地后由 lead 改）

- ADR 0047 第 10 句：撤掉"进程全局的窗口指针不存在"，只留会话那一半。
- ADR 0026 那句"不进会话账"。
- `docs/agents/instrument-self-report.md` 的行形（`reentry_refused` 那一格若删、`ENTRY` 两行已无发报者）。

### 第二批收尾（七张票全部落地）

| 票 | 合入 main | 一句话 |
|---|---|---|
| 16 监听者里再调算子合法 | `3a888769` | 口删那条拒绝；`a_listener_is_running_` 变深度计数；`reentry_refused` 格删（DOOR 22→21 格） |
| 17 窗口不设防 | `8d7b1a4c` | `WindowSide` 与借条那一格删；界面层自己持窗口；`--api-json` 逐字节相等 |
| 18 刷新读数过门 | `7ba29205` | 一次刷新 11→12 次调用；五条 Internal 读数；门不再写 `data_json`（state/row_model 同哈希，刷新 −45%） |
| 20 控件不持有会话部件 | `c73f5d72` | 控制台只剩解释器；视口/时间视图不留会话；`apply_frame` 是死代码，删 |
| 21 驱动者过门 | `dca06d18` | 22 处归零；`open_session`/`set_profile` 两条 Internal 写路径；答案自带 `record` |
| 19 导出是作业 | `cf8fdb09` | start/progress/cancel；泵与进度回调死；`export_job` 并入 `export_progress`；已知限制写进报告 |
| 22 访问器私有 | `4576f3cb` | 从 `src/gui` 写 `host_.session()` 编译不过；四个登记全消失；借条按次借 |

四棵小树也合完了：`debt/small` `08c5ca66`、`debt/instrument` `d480000f`、`debt/has-session` `961f77bb`、`debt/script-ticket` `b36c7f87`。

**读数（这一批收尾）**

- 快档 `20261106T151650Z-fast-j8`：**1360/1360 绿** @`4576f3cb`（`exe-sha256=4cc61a7f…`）。
- 全量档 `20261106T152430Z-full-j8`：**1493/1493 绿** @`1b22e0c3`。
- 便携包：77 条、30589296 B、sha256 `e069a197…`；`test_06*` 14/14 绿。
- 与上一轮收尾对照：快档 1359 → **1360**（+1，19 的作业那一族）、全量 1491 → **1493**（+2）；包 +125239 B。

**判据改动（这批，逐条）**

- 16：`test_384` 的 `reentering` 场景五格（calls/deepest/ran/scope_calls/implementations 各 +1）；`reentry_refused` 整格删；反证改名改落点。
- 17：`test_148` 的库外见证改成带前台名的那一支（窗口参数没了）。
- 18：`test_122` 加四个形状 case（handles/timeline/properties/status）；无别的判据钉住"刷新直读会话"。
- 19：`test_68` 重写成四类（作业 / 调用不等 / 取消控件 / 反证），删 `session_pumps`、`seq=`、回调抛异常、两条"条比读数慢"的臂；`test_63`/`test_70` 改读 `[EXPORT]` 读数；`test_139`/`test_136` 前提反过来；`test_11/244/255/257/276/284` 加"等读数说 finished"。
- 20：`test_160` 的 `[POINTER]` 行加一格 `drag_under_way`。
- 21：`[GIZMO]` 删两格上传证据；`[PROPS]` 一步的 matched 0→1；`[INFO]` profile 改读答案。
- 22：`test_148` 的 `ALLOWED_FACE` 删 `use_the_surface` 一行。

**文档（这批）**：ADR 0047 第 10 句（窗口不设防）、ADR 0026（不记会话账）、ADR 0043 与 glossary（监听者可重入）、ADR 0024（视口不持会话）、glossary 借条那条（窗口那三件不经过借条）、glossary 新增**作业 (Job)**。

**债表：这批消掉的**

`SessionHost::session()` 公开（→ 私有）、三处交引用（控制台 provider / 视口 gizmo 指针 / `TimeView::session_`）、四个登记、`use_the_surface`、`listen_for_the_project_changed`、`WindowSide` 五格、`ticket.window`、那处 `dynamic_cast<MainWindow*>`、泵与进度回调、`export_job`（并入 `export_progress`）、`reentry_refused` 格、`has_session` 四格、`ENTRY`/`ENTRY_PARAM` 死分支。

**债表：仍开着的**

`SessionBorrow` 仍是 `AppSession` 的成员；`session_rows.cpp` 那处 `static_cast<AppSession&>`（要先让 11 条只读行的读命令变 const）；`g_interrupt_requested` 进程全局；`closeEvent` 自发分支无判据；`save_project.py` 与 `AppSession::save_project` 的空路径规则不一；help 载荷三个读者各抄一份格；`[GIZMO]` 的手柄上传证据整条路无读者；`TimeView::report_line()` 与 `ConsolePanel::last()` 死代码；`test_384` 的 `SCENES` 里 `script` 键写了两遍；`session_executor.cpp` 里 `carried_evidence()` 仍从脚本作用域读会话（合法，但记账）。

**清理**：12 个工作树与分支删掉（`t16…t22`、`debt/*`）；三个 `exp/*`（`fix-ik-writeback`/`physfold`/`pole-probe`）留给用户确认。
