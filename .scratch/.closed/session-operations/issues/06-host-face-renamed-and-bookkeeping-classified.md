# 06: 宿主面改名与记账归类

**What to build:** 视图状态那一族（轨道旋转 / 平移 / 推拉 / 对齐会话相机 / 鼠标导航 / 面板显隐）归宿主面并改名带上 view 一词；记账那一族（拒绝构造、控制台一行、上传账本、装配读数、像素投影、帮助、退出）从命令堆里划出去、改名让「记账」由名字说出来；播放那一拍从会话账改到前端记录。行为不变，分类与名字变了。

**Blocked by:** 05

**Status:** done

- [x] 视图状态那六条名字带 view，且账上仍只记前端记录（不污染会话账与会话状态文档）
- [x] 记账那九条划到记账面、名字说出「记账」；前端记录与会话账两列照旧，各自仍有「恰好一行」的判据
- [x] 播放那一拍改记前端记录；「每条动作恰好一行账、落在对的列」那条判据改到新分类之后仍绿
- [x] 反证：把任意一条挪到另一列，判据必须红并点名那一列

### 一、做了什么

| 旧名字 | 新名字 | 它写的那一行（command） |
| --- | --- | --- |
| `refuse` | `note_refusal` | 调用方给的那个名字（outline / playback_ticks / console / view_navigation / quit / 算子没跑起来那几条）|
| `note_console` | `note_console`（不变）| `console` |
| `viewport_ledger` | `note_viewport_ledger` | `upload_ledger` |
| `assemble_viewport_command` | `note_viewport_assembly` | `assemble_viewport` |
| `pixel_of` | `note_bone_pixel` | `pixel_of` |
| `help_usage` | `note_help_usage` | `help_usage` |
| `help_about` | `note_help_about` | `help_about` |
| `quit` | `note_quit` | `quit` |
| `note_playback` | `note_playback`（不变）| `playback_ticks` |

视图状态那一族六条：`orbit_view` / `pan_view` / `zoom_view` / **`align_view`（原 `align_camera`）** /
`navigate_view` / `toggle_view`。**只有一条原来不在这个口径上**（`align_camera`），其余五条本来就带 view
（鼠标导航那条的 C++ 名字是 `navigate_view`；票面写的 `view_mouse` 是窗口 op 方言 `view-mouse:` 的读法）。
改的是会话对象上的方法名（`src/session/app_session.h` 与那五份实现的定义、`src/gui/shell.cpp`、
`src/gui/session_executor.cpp` 的调用点）；`app_session.h` 里给两族各写了一小段注释，说清它们为什么不是会话操作。

`src/session/app_session.cpp` 里那条分界（`the_session_is_the_one_it_acts_on`，两列的唯一一处判词）把
`playback_ticks` 从"也真的动了会话"那份名单里去掉 —— 它现在落在前端记录里。名单从四条变三条
（`grab_viewport` / `drag_viewport` / `open_request`）；控件推帧那条路本身没动（实时预览的骨架，不在这一条
切割线里），改的只是这一笔记账落在哪一列。

### 二、九条是怎么数出来的（票面说九条，实测九条）

spec D 的「记账那一族」列了**七项**：拒绝构造 / 控制台一行 / 上传账本 / 装配读数 / 像素投影 / 帮助 / 退出。
今天会话对象上的方法清单是**九条**，差在两处，两处都说得出：

* 「帮助」是**两条**方法（`note_help_usage` / `note_help_about`）：一条读用法文本，一条读关于框那几行，
  各自恰好写一行、各自有自己的 command；
* 票面单独点名的那一拍 —— `note_playback` —— 也在这份清单里（它本来就叫 note_，本票只改它落在哪一列）。
  7 − 1 + 2 + 1 = 9。

**没有算进这九条的**（各自为什么）：
* `carry_session_log`（app_session_load.cpp）：把会话自己的 [WARN]/[FAIL] 行搬进结论的旁注，不写任何一列、
  也不构造一行账 —— 它是"结论带出来的那几笔"，不是记账；
* `assemble_viewport` / `appearance` / `evidence` / `name_the_appearance`：读数本身（不写账）；本票算的是
  把它们写成**一行账**的那条命令（`note_viewport_assembly` 等）；
* `ScriptBinding::note` / `OperatorResult::refuse`：别的类上的同名动作（执行器自己的、答案结构的），不在会话对象上。

### 三、判据（改了哪几条）

* `tests/test_126_the_account_and_the_front_end_record.py`（这一族的家）新增一节与一个新类
  `TheHostFaceIsNamedAndStaysOffTheSessionAccountTest`：一台离屏窗口探针跑**十五条**宿主面的 op
  （六条视图状态 + 九条记账，外加两条装载做正控），逐条读 `[STEP]` 行的两列计数差。行为那四条：
  ① 六条视图状态的 op 各自**恰好一行、落在前端记录**；② 九条记账的 op 同上；③ 整串里只有那两条装载
  长会话账（`account_lines=2` / `record_lines=15`）；④ 播放那一拍 `account_delta=0 / record_delta=1`。
  名字那一族是两条集合判据（同一份读数）：会话对象上的方法从五份实现的 `AppSession::name(` 定义读出来
  （唯一读法，判据里不另抄名单），**以 `_view` 结尾的恰好这六个**、**以 `note_` 开头的恰好这九条**，且这十五个
  名字都不在声明表里、也都不在这一版的算子面里。另加一条：会话状态那份文档里没有视图状态这一格。
  实测打印：`[T126] the host face: 87 method(s) on the session object, 6 carry view / 9 say note_; this run's
  account/record lines=('2', '15')`。
* `tests/test_59_window_wiring.py`：那张逐 op 的"落在哪一列"表里 `("play:", 1)` → `("play:", 0)`（一处事实，
  test_61 / 62 / 64 / 66 都读它，所以它们跟着翻面而不必各改一句）。
* `tests/test_146_the_window_paths_are_whitelisted.py`：白名单那几格改成新名字（`align_view`、
  `note_viewport_assembly`、`note_viewport_ledger`、`note_bone_pixel`、`note_refusal` 两项共 5+3 处），
  计数一条没动：仍然是 **31 处 / 5 类**（手势 2、构造 6、宿主面 12、记账 10、反证开关 1）。
* `tests/window_ledger.py`：test_126 的窗口冷启预算 2 → 3（多的那一跑是宿主面那十五条 op：它与那串 trigger
  不能共用一次窗口 —— 那一跑要保持"每条 op 恰好一行、全绿"的形状）。实测 `window_cold_starts=3
  window_cold_start_budget=3`。

### 四、反证读数（每条都真跑一遍；同一批判定函数喂坏输入）

| 喂进去的坏输入 | 判定函数 | 红的那一句（原文） |
| --- | --- | --- |
| `align_view` 改回 `align_camera` | `view_state_naming_problems` | `'align_view' is not a method on the session object any more: the view-state family lost one of its six (a rename has to be followed by this criterion)` |
| `note_viewport_assembly` 改回 `assemble_viewport_command` | `bookkeeping_naming_problems` | `'note_viewport_assembly' is not a method on the session object any more: the bookkeeping family lost one of its nine` |
| 记账那一条长进声明表 | 同上 | `'note_playback' is a row of the session declaration table: bookkeeping is not a session action (its one line belongs in the front-end record)` |
| 记账那一条长出算子面 | 同上 | `'note_console' is an operator of this version: bookkeeping has no operator face (a bookkeeping method is not something a script calls)` |
| 视图状态那一条长进声明表 | `view_state_naming_problems` | `'align_view' is a row of the session declaration table: the view state is not a session action (it changes the editor camera / panel cells, not the edit data)` |
| 相机那一格进状态文档 | `view_cell_problems` | `the state document has the cell 'editor_camera': the view state (editor camera / which panels are shown) is not a session cell` |
| 空名字集 / 空文档 | 三条 | `not one AppSession method was read out of src/session: this criterion judges nothing` / `the state document has no cell at all` |
| `pan:10,5` 那一行被喂成落在**会话账**上 | `host_face_column_problems` | `pan:10,5 (pan_view, view state): wrote 1 line(s) to the SESSION ACCOUNT and 0 to the FRONT-END RECORD (expected the front-end record: this one does not change the session)` |
| `assemble` 那一行被喂成落在**会话账**上 | 同上 | `assemble (note_viewport_assembly, bookkeeping): wrote 1 line(s) to the SESSION ACCOUNT and 0 to the FRONT-END RECORD` |

两族"挪到另一列"各有一条，且红里点名那一列（`SESSION ACCOUNT` / `FRONT-END RECORD`）；每条反证旁边都有正控
（这一跑自己的读数在那两族上是空的 problem 表）。空集 / 空文档也是红。

### 五、行为不变（同一个跑里前后对照）

同一个探针、同一串 19 条 op（两条装载 + 本票那十五条 + `view-mouse:move` / `view-mouse:release` 两条拖拽相位）、
同一份夹具，只换 exe（改名 / 改列之前那一份、之后那一份），逐行比：

* 两次都是 **424 行**；
* 逐字不同的是 **6 行**：其中 1 行是 `(read N ms)` 那种计时读数（不稳定，先归一），另外 5 行是**同一件事** ——
  `play:3` 那一格从会话账挪到前端记录，以及它带出来的两列计数：

```
before  [STEP] window op 17 play:3 ... account_delta=1 account_lines=3 record_delta=0 record_lines=15
after   [STEP] window op 17 play:3 ... account_delta=0 account_lines=2 record_delta=1 record_lines=16
```

  （另外三行是 `[STATUS]` op17 / op18 与 `[STATE]` 末尾那几行里同一个 `account_lines=3` → `2` —— 它们读的就是那一格计数。）
* 其余 18 条 `[STEP]`（含 `upload=` 那一份身份、以及那两列计数之外的每一格）逐字相同：六条视图状态各
  `account_delta=0 / record_delta=1`（`orbit` / `pan` / `zoom` / `align_camera` / `view_navigation` /
  `toggle_panels`），九条记账各 `account_delta=0 / record_delta=1`（`outline`（被拒）/ `console` /
  `upload_ledger`（被拒）/ `assemble_viewport` / `pixel_of` / `help_usage` / `help_about` / `playback_ticks` /
  `quit`）。**改名一个字节都没漏到产品输出里**：账行正文里的 command 名（`align_camera` / `upload_ledger` /
  `assemble_viewport` / `pixel_of` / `help_usage` / `quit` …）逐字不变 —— 那是**前端那一行账的身份**，
  不是会话对象上的方法名（见第七节第 1 条）。

### 六、验收计数

* `CMAKE_BUILD_PARALLEL_LEVEL=6 mise run build`：绿（两个 exe + 四个 C++ 器械）。
* 收尾整跑：`mise run test --no-build -j 6` → **cases=2932 passed=2932 failed=0 errored=0 skipped=0
  unknown=0 => green**（`build/test-results/20261018T112117Z-fast-j6.txt`；同一个 exe sha256，收尾那一跑）。
* 自检档（动了测试机器那一半：`tests/window_ledger.py`）：`--tier self-test --no-build -j 6` →
  **423 passed / 0 failed**（`build/test-results/20261018T111441Z-self-test-j6.txt`）。
* 射程内那几个全量档模块（`test_59 / 60 / 61 / 62 / 63 / 64 / 65 / 66 / 67 / 91 / 114 / 119`）用 `--pattern` 窄跑：
  **407 passed / 0 failed**；`test_126` + `test_146`：**43 passed / 0 failed**（随后 `test_126` 单跑 30 passed）。
  没有跑 `--tier full`。
* test_126 的窗口冷启：`window_cold_starts=3 window_cold_start_budget=3`。

### 七、要复核的判断

1. **只改了会话对象上的方法名，没有改账行里的 command 名**（`align_camera` 那条 op 的 `command=` 仍是
   `align_camera`，`upload_ledger` / `assemble_viewport` / `pixel_of` / `help_usage` / `quit` 同理）。理由：
   command 名是**那一行账的身份**，另有一批判据钉着它（`test_66` 的 `command=align_camera`、`test_59` 的落点表、
   `window_own_commands()` 的键，以及被随包文本判据钉住的菜单 objectName `mmdm_action_view_align_camera`）；
   而票面这一条判的是"会话对象上那六条 / 那九条"的名字。结果是产品可见的字节一个都没动（第五节）。
2. **`note_refusal` 这个名字**：`refuse` 是"构造一条拒绝"的动词，读作 `session.note_refusal("outline", …)`。
   复核若觉得它更像"拒绝构造"而不像"记账"，改名要动方法一处 + 调用点 8 处（`shell.cpp` 5 / `session_executor.cpp` 3）
   + 声明与定义，以及 `test_146` 那两格。
3. **test_126 的窗口冷启预算 2 → 3**：多出来的那一跑只说一件事（宿主面那十五条 op 各自落在哪一列）。它与
   已有那一跑不能共用窗口 —— 那一跑必须保持"每条 op 恰好一行、全绿"的形状，而宿主面这一串里有两条被拒的 op。
4. **判据的射程（写在模块头）**：名字那两条集合判据判的是"以 `_view` 结尾 / 以 `note_` 开头"的名字。一条
   既不叫 view 也不叫 note_ 的第十条记账方法不在它的射程里（没有名字可判）；本模块不说它不存在。
