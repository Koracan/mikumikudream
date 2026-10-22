# 03: 一行 = 声明 + 实现（删掉字符串门）

**What to build:** 会话声明表的每一行同时带着「跑什么」与「会不会被拒」。字符串门整个消失：名字不再被分派，只当标签用。「这条动作会被拒吗」与「跑起来会不会拒」问的是同一段判定。参数从文本到类型的转换只在一处发生。加一条会话操作时，不填实现就是编译错误。

**Blocked by:** 02

**Status:** done

- [x] 字符串门那一族符号（接口、答案结构、宿主注入入口、两侧实现类、参数收集、前置判定、名字分派）在整个仓库里不再存在
- [x] 加一行不填实现 → 编译错误（反证：故意删掉某一行的实现，构建必须红并点名）
- [x] 参数值从文本到类型的转换只在一处；会话实现里不再有自己的解析
- [x] 「有哪几条会话操作」只有一个来源（声明表与注册表逐名对账仍绿）
- [x] 「谁在问」那一格（surface）仍正确出现在状态文档里，四条前端的取值一个不变
- [x] 账行正文不再带那个前端前缀；在账行正文里找前缀的那条断言删除（它读的是措辞）
- [x] 交互上下文里那一格是不透明标记：算子 API 那个叶子库仍然不认识任何实现（库图判据仍绿）

## Comments

### 做了什么

**一、交互上下文换了两格 + 一格"谁在问"**（`src/operators/interaction_context.h`）

- 新增两个**空基类** `SessionMarker` / `HostMarker`（没有一格成员、没有一个虚函数，构造与析构 protected
  —— 它们只用来"是不是空"和静态向下转换；算子 API 那个叶子库仍然不认识任何实现）。
- `SessionActions* session_actions` 换成 `SessionMarker* session`（空 = 这个前端没有能动的会话），
  新增 `HostMarker* host`（空 = 这一台没有窗口）与 `std::string surface`（谁在问）。
- `AppSession` 继承 `SessionMarker`；界面层那一份会话访问（`WindowSessionAccess`）继承 `HostMarker`
  （见下面"按纪律做的判断"里那一条：这一格为什么不是 MainWindow）。

**二、每一行 = 声明 + 实现**（`src/session/session_decls.h` / `.cpp` + 新文件 `session_rows.h` / `.cpp`）

- `SessionDeclImpl` 是那一对类型化函数指针（`OperatorResult (*run)(SessionMarker&, const Params&,
  const std::string& surface)` 与 `std::string (*refusal)(const SessionMarker*, ...)`），**没有默认构造**；
  `SessionDecl` 最后一格是它。于是表里哪一行少写这一格，编译就过不去。
- 22 行各一个符号（`kStateRow` … `kTogglePhysicsRow`），每行两个函数（`run_x` / `refusal_x`）：
  `run_x` 的第一句就是 `refusal_x`（**同一段**前置判定），所以"拒绝 = 什么都没做"在实现里也成立。
- 名字退回标签：`session_rows.cpp` 里没有一处 `if (name == ...)`；参数**只**按名字从 `Params` 取。
- 那一份实现就是原来的 `session_action_host.cpp` 改名搬家（拆成"一行一个函数"），`state` / `digest` /
  `dump_bones` 那三条的结论与钉子逐字照旧（它们进账、进状态栏）。

**三、参数值从文本到类型只在一处**（`src/operators/registry.h` / `.cpp`）

- 新增 `param_text` / `param_integer` / `param_number`（空 = 取到了；非空 = 一行具名理由），以及
  `one_line`（结论折一行的唯一一处，顶掉被删掉的 `fold_line`）。
- 会话实现里的 `parse_int` / `parse_double` 与它们那几句自拼的拒绝句整个删掉；同一件事现在只有框架
  那一句（`param_text_problem` 与 `not_this_type` 是同一处拼的）。
- **措辞变了的几处（预期）**：`set_frame` / `select_bone` / `edit_pose` / `keypose` 的数值参数以前那几句
  "`set_frame needs frame as a decimal integer, got 'None'`" 现在换成框架那一句
  "`operator 'set_frame': refusing: --frame must be an integer (got 'None'); nothing was done`"。
  `select_bone` 的负下标仍是一条具名拒绝（那一句也归框架那个模板）。

**四、一次算子调用只有一条路**（`src/cli/embedded_python.h` / `.cpp`）

- `SessionAccess::run_the_operator`（虚，带默认实现）+ 自由函数 `run_the_operator_here`：借上下文
  （那条借条）→ 那一处 `call_operator`。**`Way::Invoke` 在四个前端的那几个文件里只出现一次**（就在
  `run_the_operator_here` 里）。
- `WindowSessionAccess::run_the_operator` 只加两件窗口自己的杂务：跑之前 `sync_viewport_size()`（点名
  要外观那几条）、跑完 `sync_resident_beat()`。控制台 / 探针 / 脚本出口 / 控制端口 / 菜单那条路都经它。
- 界面层那两条算子（`window` / `screenshot`）改成**直接实现**（`src/gui/interface_layer_operators.cpp`）：
  从上下文那一格宿主标记静态向下转换回这个前端的会话访问，再问 `the_window()`；空 = 没有窗口 ⇒
  `missing_context_reason(kNeedsWindow, name)` 逐字照旧。抓窗口那一套（先 `show_the_session_now()`、
  抽一遍 `processEvents`、把"这一段点了名"那一位付掉）就在那一条实现里。

### 删掉了哪些符号与为什么

- 文件：`src/operators/session_actions.h`、`src/session/session_action_host.h`、`.cpp`。
- 符号：`SessionActions`、`SessionActionAnswer`、`SessionActionHost`、`WindowSessionActions`、
  `SessionCaller`、`collect` / `Collected`、`value_of`、`refused`、`fold_line`、
  `session_action_refusal`、`run_session_action`、`use_the_session_actions`、`session_actions`、`collect`、
  `parse_int` / `parse_double`（会话这一侧那两份）。
- 为什么：那一族一起构成**第二个执行面**（名字 + 位置参数 + 关键字参数 + 自己一套收参数 / 形状判定 /
  "谁在问"标签）。删掉之后"有哪几条会话操作"只剩声明表一处，名字只当标签用；`SessionBorrow` 只摆那三格；
  `fold_line` 的位置由 `one_line`（算子层那一处）接手。

### 反证（都真跑过，读数抄在下面）

1. **一行少写实现 ⇒ 构建红**（把 `set_frame` 那一行最后一格删掉再构建）：
   ```
   session_decls.cpp(34): error C2440: “初始化”: 无法从“initializer list”转换为
     “std::vector<mmdm::SessionDecl,...>”
   session_decls.cpp(34): note: 元素“13”: 没有从“initializer list”到“_Ty”的转换
   ```
   射程：编译器点的是**表那一行**与**那一行在表里的位置**（第 13 个元素 = `set_frame`），不是它自己的
   行号 —— MSVC 对这种 initializer-list 失败只报到外层那一行。按名字点名那一行的是判据那一侧
   （下面第 3 条：`test_a_row_whose_implementation_is_gone_is_named`）。改完恢复，构建绿。
2. **字符串门回来 ⇒ 判据红并点名文件与行号**（`test_145` 的反证：往一份语料里塞
   `auto x = SessionActionAnswer{};`）：`src/session/pretend.cpp:2: the string gate's symbol
   'SessionActionAnswer' is still here`。空语料也红。
3. **某一行没有实现 ⇒ 点名**（`test_145`）：把 `const SessionDeclImpl kStateRow{` 改成一个别的名字 ⇒
   `kStateRow ... has no definition there (the row says what it does and nothing does it)`；把某一行那一格
   写成空 ⇒ 点名那一行的名字。空表红。
4. **第二个解析器 / 第二处调算子 / 第二份杂务 ⇒ 红**：`parse_int` 塞回那一份实现 ⇒ 点名；
   `Way::Invoke` 抄第二份 ⇒ "the one way an operator is invoked shows up in 2 place(s)"；
   `sync_viewport_size()` / `sync_resident_beat()` 各抄一份到另一个前端模块 ⇒ 点名那一行；空的前端集合红。
5. **账行正文里的前端前缀 ⇒ 红**（`test_126` 的反证）：喂一行 `[OK] app-session set_frame: ...` ⇒
   `the account line names the front end that asked ('app-session')`。
6. **没有界面层那台宿主不交"我是谁" ⇒ 红**（`test_135` / `test_141` 的反证）：把 `use_the_host(` 那一行
   从 `src/cli/session_host.cpp` 摘掉 ⇒ 点名那个文件。

### 验收计数

- `CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build`：两个 exe 都在（`build/mmdm.exe` / `build/mmdm_gui.exe`），
  另有四个 C++ 器械（`motion_edit_invoke_identity_test` / `operator_answer_carries_data_test` /
  `operators_install_test` / `session_state_shape_test`）。
- `mise run test --no-build -j 12`（快档整档）：**2901 cases / 2901 passed / 0 failed / 0 errored /
  0 skipped / 0 unknown => green**（读数：`build/test-results/20261018T084534Z-fast-j12.txt`）。
  上一趟（jaen 之前）的那一次里 `test_122_the_beat_clock` 有 6 条 unknown：那是**我这一票的一个真缺陷**
  —— 脚本那条路曾经绕过了带窗口杂务的那一处（`Way::Invoke` 那一条被直接调了），于是脚本装载之后常驻
  那一拍再也没被问过、`resident` 永远是 0，模块在 `while first["resident"] <= 0` 上打转。改成脚本那条路
  也经 `SessionAccess::run_the_operator` 之后那一族绿（`test_122_the_beat_clock` 单独跑 20/20 绿）。
- 受影响的族逐族绿：`test_124`（27）、`test_125`、`test_126`（18）、`test_131`、`test_135`、
  `test_137`、`test_138`、`test_141*`、`test_143`、`test_98`、`test_06`、新的 `test_145`（14）。

### 按纪律做的判断（要复核的几处）

1. **`HostMarker` 的实现不是 MainWindow，是那个前端的会话访问（`WindowSessionAccess`）**。票面建议
   交 MainWindow，但抓窗口那一条要在跑之前把"这一段脚本点了名"那一位**当场付掉**，而那一位是**每一前端
   一份**的（控制台与端口各一份；放在 MainWindow 上会让控制台的一次点名漏给端口的下一条脚本，多交一批
   字节）。所以标记指向"出得了那一位、也拿得到那个窗口"的那一个对象；`the_window()` 在离屏空壳上答空，
   `as_a_host_marker()` 于是也答空 —— "这一台有没有真窗口"仍然只有一处判定。
2. **`SessionAccess::run_the_operator` 是新的那一处缝**（虚 + 默认实现 + 一个自由函数）。它顶掉的是
   "每个前端各自 borrow + call_operator"那几份；四个前端与菜单那条路都经它，窗口的杂务就写在它两侧。
   它**不是**一条新的执行面：它只借上下文、只调那一处 `call_operator`，没有名字分派、没有第二份判词。
3. **`AppSession::use_the_host(host, surface)`** 顶掉了 `use_the_session_actions(actions)`：宿主交给会话
   的两格（不透明宿主标记 + 谁在问）。没有窗口那一台交 `(nullptr, "control_port")`；窗口那一台在端口
   起来时把那个前端的会话访问交进来（端口那条 Python 出口借的是会话自己那条借条）。
4. **账行正文去掉的只是"哪个前端在问"那个前缀**（`[OK] set_frame: <结论> | <状态>`）：命令名与结论都在。
   `tests/test_126` 里找 `app-session ` 的两条断言删掉（其中一条是计数判据里的身份针，换成
   "这一格是这一次新增的那几行"这一条；另一条整条删），另加一条**集合判据**：账行正文里不许出现
   `app-session` / `console` / `window_probe` / `script_entry` / `control_port`（"谁在问"只在状态文档
   那一格）。`tests/test_98` 与 `tests/test_06` 里同一个前缀的两处也一并删掉/换掉（它们读的也是措辞）。
5. **`SETUP THE PARAMETER CELLS`：表里每一行现在把"面有几条路"那一格也写出来**（`SessionDeclFaceKind::Interactive`）。
   这不是新事实：`impl` 那一格在最后，聚合初始化不能跳过中间那一格，所以原来的"默认值"变成了"必须写"。
   `tests/test_124` 的 `parse_rows` 随之多读一格（`impl`），并按它判"每一行的实现在不在"。
6. **`fold_line` 的名字没有留**（它在那份删除清单里）：它的位置由算子层的 `one_line` 接手（脚本那一行账
   与这一族的结论各读它一次）。
7. 我发现并顺手改正的**副本**（不是产品行为）：`src/gui/session_executor.h` 那段注释说探针那条 op 的
   surface 是 `"window_probe"`，而产品里那个值今天不存在（探针那条 op 走的就是控制台面板，surface 是
   `console`）。按"代码是事实、文档是副本"，我改的是注释。**"window_probe" 这个取值产品从来没有过**，
   票面第五条说的"四条前端的取值不变"实际是三个取值 + 一个只在注释里的名字。

### 没做的与为什么

- **票面要求"点名那一行"，编译器给的粒度是"表那一行 + 那一行是第几个元素"**：MSVC 对 initializer-list
  失败只报到外层那一行。要换到"点名那一行自己的行号"，得把每一行改成一次函数调用（`the_row(kXxxRow, ...)`），
  而那会把"表按位置读"的那一份读法（`parse_rows`，全仓只有一处）整个重写。我判断不值得：构建照样红、
  位置也是那一行的唯一身份，而**按名字点名**由 `test_145` 那条判据负责。留给下一个人决定要不要换形状。
- `docs/adr/0041` 的补记没写：那是票 11（收尾记录）的事，本票不涨版本号（spec F 节）。
- spec 的 Out of Scope 那八条一条都没碰（手势那条路、前端记录搬家、入口参数组撞名、`pixel_of`、
  编辑后收尾两个施行者、`open_request` 的结构化参数、时间轴直连、公共头视图）。
