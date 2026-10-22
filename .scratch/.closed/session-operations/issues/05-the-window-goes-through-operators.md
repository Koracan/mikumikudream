# 05: 窗口改会话的入口全部走算子（含窗口语法搬去界面层）

**What to build:** 窗口里每一个改会话的入口都走 invoke 算子：菜单的算子落点、探针的窗口操作入口、大纲与属性面板的两条回调、退出流程的保存支、以及「按参数组开一个会话」那条脚本入口。窗口操作那门语法（定义、解析、渲染）从会话库搬到界面层 —— 它是界面层的方言。改完之后，「窗口里还有哪些直调会话操作的地方」只剩手势与构造，由一条白名单判据钉住。

**Blocked by:** 02, 03

**Status:** done

- [x] 窗口里改会话的每一处都走 invoke 算子；「借上下文 + 调算子 + 从答案拼结论」抽出来之后只有一处
- [x] 窗口操作语法的定义、解析、渲染都在界面层，会话库不再有它；那条「去会话库找语法」的反证改到新家之后两向都能判
- [x] 白名单判据：界面层直调会话操作的调用点必须落在一张具名白名单里，多一处就红并点名那一处
- [x] 行为面：每一处改造前后的结论、账、状态、要上传的那批字节的身份逐字相同（同一跑里对照）
- [x] 一次点击仍恰好留一行账（计数差判据仍绿）
- [x] 窗口探针那条命令行的语法文本仍由一处渲染（帮助里那段与拒绝尾部那段逐字同一份）

## Comments

### 一、一个形状（第 1 条勾）

`MainWindow::run_the_session_operator(name, params, action = name)` 与 `run_the_path_operator(name, path)`
（`src/gui/shell.cpp` / `src/gui/shell.h`）都落到 `mmdm::gui::run_the_operator_call(...)`
（`src/gui/session_executor.cpp`）：**凑参数 -> 借上下文跑那条 invoke 算子 -> fold_the_answer -> 接上答案
带不走的几笔**。菜单那一行（`run_menu_action` -> `run_the_operator_row`）读的是同一份，所以「借上下文 +
调算子 + 折答案」在整棵树里只有一处。

转过来的支（`run_window_op`）：open-model / open-motion / open-project / save-project / export-baked-vmd /
dump-bones / frame / undo / redo / select / pick / keypose；两条回调：大纲（`select_model` / `select_bone`）、
属性面板（`edit_pose`）。再加 `timeline_cli.cpp` 那条脚本入口里的 `--frame`（`open_request` 是构造，留在
会话自己）。**没转**的是宿主面（assemble / play / ledger / orbit / pan / zoom / align / pixel-of /
view-mouse / mouse / pose / outline-row / close-window / console / trigger）与记账（refuse / note_console）：
它们不改会话语义，白名单里逐条写着理由。

### 二、白名单判据（第 3 条勾）

`tests/test_146_the_window_paths_are_whitelisted.py`。射程写在模块头：**会话语义的动作**（那十八个名字从
声明表读出来，不是另抄一份）∪ 白名单自己点名的宿主面名字；纯读数（state / views / meta / selected_pose /
gizmo / timeline_session …）不在射程内，而新加一条会话操作必须先在那张表里有一行，于是自动进射程。
接收者只认 `session` / `session_` / `session()` 三个自称（`panel->set_frame`、`out.refuse`、
`window.viewport_ledger()` 因此不算）。

当前读数：**31 处 / 5 类** —— 手势 2、构造 6、宿主面 12、记账 10、反证开关 1。

反证（每条都真跑一遍，读数是红的那一句）：
* 往 `src/gui/shell.cpp` 尾部塞一行 `session_.set_frame(3);` ⇒ 红，点名
  `src/gui/shell.cpp:NNNN calls the session's set_frame directly and is NOT in the whitelist: session_.set_frame(3);`
* 白名单里点一条代码里没有的 `redo` ⇒ 红（`the whitelist lists redo … and the source has none: a stale entry is a blank pass`）
* 同一个名字在同一份文件里多一处（`align_camera` ×2）⇒ 红（`the whitelist says 1 direct call(s) of align_camera, the source has 2`）
* 空白名单 ⇒ 红；空扫面（`{}`）⇒ 红（"this criterion spins on nothing"）

### 三、方言搬家（第 2、6 条勾）

`WindowOpKind` / `WindowOp` / `parse_window_op` / `window_op_grammar` 逐字搬到
`src/gui/window_op_dialect.h` + `src/gui/window_op_dialect.cpp`（含那段语法文本），会话库只剩「会话语义」。
`session/gizmo.cpp` 里那条指路的注释改指新家。`tests/test_91_console_and_executor.py` 那条「把语法里那个词
摘掉必须红」的反证从 `src/session/app_session.cpp` 改指新家，并**加了另一半**：会话库任何一份 .cpp/.h 里
都不许再出现 `console:`。

test_146 的第二半同形两向：
* 真树 ⇒ 绿（方言的家 = `src/gui/window_op_dialect.cpp`，299 份 src 源文件里只有它带着那段文本）
* 把三样搬回 `src/session/app_session.cpp` ⇒ 红并点名它（`… still carries 'enum class WindowOpKind' …`）
* 同一份文件换个位置（假装它在 `src/session/`）⇒ 红 —— 只动"它是谁"这一格，判定翻面
* 语法文本留在 `.cpp`、解析搬到别处 ⇒ 红（`the parser and the rendered grammar have to live in one file`）
* 空扫面 ⇒ 红

### 四、行为面（第 4、5 条勾）——同一跑里对照

同一个探针、同一串 op、同一份夹具，只换 exe（改造前 / 改造后），逐行比：

| 场景 | op 数 | 读数行 | 逐字不同 |
| --- | --- | --- | --- |
| 主（全 15 条改写过的 op）| 15 | 335 | **0** |
| 对话框答路径（open-model: / save-project: 空路径）| 2 | 149 | **0** |
| 对话框拒绝（只剩无会话那一条）| 2 | 143 | 4 |
| 全无会话（8 条 op 全拒）| 8 | 232 | 28 |

主那一跑的 335 行里含 `[STEP]`（结论/账计数/状态文档/上传身份）、`[STATUS]`、`[PROGRESS]`（`session_*` 那几格）、
`[GIZMO]`（`edit_*`）、`[PIXELS]` / `[NAV]` / `[TIMELINE]` / `[TIMELINE-LIVE]` / `[OUTLINE]` / `[PROPS]` /
`[CONSOLE]` / `[MENU]` / `[VIEWPORT]` / `[PHYSICS]` / `[I18N]` / `[OK]` / `[INFO]` / `[WARN]` 各 15 行 ——
**一个字节都没动**（含 `upload=` 那份摘要）。不稳定的读数先归一（`op_ms=` / `ticks=` / `session_pumps=` /
`first_event_ms=` / `last_event_ms=` / `(read N ms)` / 临时目录名）。

剩下 32 行差异全是**同一件事**：没有会话时那句拒绝换了主人。以前是各个会话实现自己那句
（`set_frame(1): there is no session yet (first new project / import a model) …`），现在是这一族的同一句
（`set_frame: refusing: the interactive context carries no scene (ctx.scene == nullptr), so there is no session to
act on and nothing was done`）—— 因为这条 op 现在走的是那一条算子，拒绝发生在上下文规则那一处（票 04
已经有同一条先例：pick / toggle_physics 那两臂）。受影响的判据按新事实重锚（`test_59` / `test_60` /
`test_63` / `test_65` / `test_68` 的"没有会话"那几条）：判据不抄整句，只钉 `command=` 是谁、缺的是哪一样
（`carries no scene`）、以及"没有会话可动"这件事本身。

一次点击一行账（第 5 条勾）仍绿：`test_59`（一条 op 恰好一行、落在指定那一列）、`test_61` / `test_62` /
`test_64` / `test_66`（每条 op 的计数差）、`test_126`（会话账与前端记录两列的计数差）、`test_68`（导出
那一次只写一行）。

### 五、答案带不走的那几笔（这一票唯一的机制新增）

算子面的答案只有**文本与数据**两半，于是会话动作结论里那几格在答案里必然缺席，缺席会被读成"这一条命令
什么都没带出来"。做法与票 04 的 `AppWriteBack` 同形：会话上一个 `AppCarriedEvidence` 格，`finish()`（每条
命令的公共尾巴）一处写、按**世代号**取 —— 装载账与 `[DIALOG]` 那一行、产物那一句、导出过程账
（`[PROGRESS]` 的 `session_*`）、会话自己问来的那条路径与它从哪来（`from_queue` 那一格）、这一条命令写进
账里的那一行、以及结论那一档状态（`ok` / `refused` / `cancelled`）。号不动 = 这一条命令没带出来（"没带"
与"带了但读数掉了"因此分得开）。其中三格是踩出来的：不这么做，装载那 11 行 `[INFO] timeline:` 会消失、
导出/落盘的状态栏丢产物那一句、`from_queue` 从 1 变 0、取消那一次的状态从 `cancelled` 退成 `refused`。

### 六、判过的判断（要复核的三处）

1. **拒绝的措辞变了**（第四节那 32 行）：只变"没有会话"这一类，其余拒绝逐字不动。这是走算子带来的、票 04
   已定的那条先例，不是顺手改的。
2. **`timeline_cli.cpp` 的 `--frame` 也收了**：那条路此前在 `open_request` 之后直调 `set_frame`。收进去之
   后"路径 + 会话 + 帧"三者的次序与问人那一处一字不改（`WindowSessionAccess` 的构造提前到那一段之前，只
   多一次对象构造）。
3. **`AppCarriedEvidence` 多了 `status` / `log_line` 两格**：`status` 是行为面要求（取消那一档不能退成
   refused），`log_line` 是脚本入口原样打印那一行的需要。两者都只有一个写者（`finish()`）。

### 七、不在这一票里的（照 spec 的 Out-of-Scope，记一行）

视口控件与时间轴面板仍直连活对象（`TimelineSession` 那些 `session->go_to(…)` 不在这一条的射程里，它不是
会话动作）；`pixel_of` 挪游标那个缺陷仍由它自己那条判据钉着（本票不修）；宿主面那几族的名字仍是 `view_*`
/`toggle_view` 这套（票 06 改名归类）；`mmdm.api` 版本号未动（票 11）。
