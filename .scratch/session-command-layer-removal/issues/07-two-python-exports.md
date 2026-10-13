# 07: 两个 Python 出口分家

**What to build:** 算子那一层的出口与界面层那一层的出口分成两个模块。没有窗口的前端里只有前者；后者在那份二进制里**import 期就具名拒绝**（不是"名字不存在"）。机读出口分两块报，缺席那一块整个缺席。

**Blocked by:** 03.

**Status:** ready-for-agent

- [x] 命令行那个程序里 import 界面层出口会当场失败，并给出具名的话（说清"这个前端没有窗口那一层"）。
- [x] 窗口那个程序里两块都在；机读出口分两块报，命令行那一份里第二块缺席。
- [x] "问一句 / 要一个路径"这条界面层能力可被脚本调用，答案仍可由驱动方喂（自动化那条路与今天同形）。
- [x] 算子那一层不链接、不导入界面那一层（命令行那个程序仍不链接 Qt）。

## Comments

- 形状（落地）：两个出口是**两个模块**，名字 `mmdm` / `mmdm_gui`。
  - **算子层那一层**（`execute_operator` / `invoke_operator` 与那四个拒绝类）留在原处、一字未动
    （`src/cli/embedded_python.cpp` 的 `mmdm`）；`mmdm.session.*` 照旧没动（票 08 的事）。
  - **界面层那一层**住 `src/gui/python_ui_module.cpp`（新文件）：`ask_choice(question, options)` 与
    `ask_path(kind)` 两个模块入口。它在 `src/gui` 里 —— `SOURCE_DIR_OWNERS` 里 `src/gui` 只属于
    `mmdm_gui.exe`，所以"算子那一层不链接界面那一层"是构建图说了算的：`ninja -t inputs mmdm.exe` 里
    `src/gui` **0 个**节点（`src/cli` 6 个，621 个节点），`mmdm_gui.exe` 里 `src/gui` 72 个
    （694 个节点），照 mmdm.exe 配方编的 `operator_answer_carries_data_test.exe` 里 `python_ui_module` 0 个。
    命令行那个程序仍不链 Qt（它的链接行一个字没动）。
  - `src/cli` 只留**登记口**：`register_ui_python_module(init, entries, refusals)` + 没有那一层时
    **那一次具名拒绝**那一个 init（两处起停共用一份：脚本入口与窗口那个长活解释器）。模块名只有
    `ui_python_module_name()` 一处；拒绝那一族只有算子层那四个类（界面层那一块的那一行按状态从那张表里
    **取**，不抄第二个类名），`mmdm_gui.ContextRefusedError is mmdm.ContextRefusedError`（判据钉着）。
    票 10 只需要在既有的那几张表上加格、不动措辞。
  - **能力以模块入口给出**（不是往脚本命名空间塞回调）：`ask_path(kind)` 的 kind 是既有的那六个对话框
    类别名（`file_dialog_kind_name` 一处），答复走**同一个** `ask_file`、**同一条**答案队列
    （`MMDM_FILE_DIALOG_ANSWERS`）与同一套"这条路径能不能用"的判词 —— 自动化那条路与今天同形（驱动方
    按顺序喂 `save;<路径>;...`）。
- **机读出口分两块**：`python_module`（算子层，键名与形状不变）+ `python_module_gui`（界面层，
  **同一段代码**渲染同一个块形状）。命令行那一份里第二块**整个缺席**（不是空表，也不是空对象）；窗口那一份
  两块都在。⇒ `--api-json` 现在是**两个前端都有的全局 flag**（同一份渲染：`api_json.cpp` 也编进
  mmdm_gui），否则"两块"这件事在命令行那一侧永远只有一块、判不出来。
- **改了哪两处既有判据**（都只说清理由，没有放宽）：
  1. `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS`：新增 `test_127_two_python_exports`（2）；
     `test_90_help_matches_the_binary` 196 → 197 —— 帮助第一段多起了一行（`--api-json`），而那条判据的
     天性就是"每个起行的名字真跑一次二进制"，所以它真的多起了一次（worker 自己数的，两个数都写在那一条的理由里）。
     判的还是同一件事（帮助里印的名字二进制真的收）。
  2. `src/gui/app_session.cpp` 那句"队列空了"的拒绝**加了一句**（`…or for the user answering nothing…`）：
     那条队列现在同时服务"要一个路径"与"问一句"两种问题，只写 cancelling 对后者是错的。原来的
     `…silently taken for the user cancelling` 那几个字**一个都没动**，`test_59` 那条 marker 因此照旧绿
     （判的还是同一件事：队列空了 = 具名拒绝，不许被静默当成"对方什么都没说"）。
- 判据新增：`tests/test_127_two_python_exports.py`（20 条）。判的四件事：
  1. 命令行那个程序里 `import mmdm_gui` 在 **import 期**失败：rc≠0、import 之后那一句没跑、话里点出
     `mmdm_gui` 与"没有窗口那一层"这个具名事实，而且**不是**解释器那句 `No module named`。
  2. 出口按层报：命令行那一份只有算子层那一块（`python_module_gui` 这个键不在），窗口那一份两块在、
     第二块的名字就是窗口那个程序里那个模块自己的名字（名字从模块读，判据不抄第二份名单）。
  3. 出口那一块 == 那个模块里真的有的东西（**双向**）：入口 == 模块里的函数、拒绝 == 模块里的类。
  4. 界面层那条能力真的能被脚本调用：问一句取回驱动方喂的答复、要一个路径取回喂的那条路径；三条拒绝臂
     （答复不在那一列里 / 队列空了 / 类别名不认识）都 rc=2 且点名叫出它判了什么（读的是那一次真跑印出来的行）。
  反证臂（同一判定必须红并点名）：摘掉界面层那一块 / 往命令行那一份里塞一个**空**第二块 / 把入口名改一个
  字符 / 把那一句拒绝换成 `No module named` ⇒ `TheCounterProofTest`。另有一次**真的把接线摘掉**的实测
  （把 `register_ui_python_module` 那一次调用注释掉再重链、跑同一个模块）：`Ran 20 tests in 1.319s` /
  `FAILED (failures=11, errors=3)`，红的是"窗口那一份没有第二块""那个模块没被 import 进来""四条答案臂
  一个读数都没有"这一族；改回来之后 `Ran 20 tests in 1.764s` / `OK`。
- 跑过的命令：
  - `mise run build` → `[OK] build/mmdm.exe`
  - `mise run test --tier fast` → `[RESULT] passed 2471, failed 0, errored 0, skipped 0, unknown 0`
    （结果文件 `build/test-results/20261013T105438Z-fast-j8.txt`）
  - `mise run test --tier self-test --no-build`（动了 `tests/run_all_collect.py`）→
    `[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`
    （`build/test-results/20261013T105632Z-self-test-j8.txt`）
  - `mise run portable-build`（`src/gui/CMakeLists.txt` 动了目标源文件清单）→
    `[OK] build/portable-build/mmdm.exe`；那一份的两条出口也真读过：`mmdm.exe` 报
    `['python_module']`、`mmdm_gui.exe` 报 `['python_module','python_module_gui']`
  - `MMDM_BUILD=build MMDM_EXE=build/mmdm.exe python tests/test_127_two_python_exports.py` → `Ran 20 tests … OK`
- **没做**：`mmdm.session.*` 一个字没动（票 08）；`mmdm.api` / `mmdm.control` 的版本字符串没动（票 09）；
  `mcp/` 没动；没给 `mmdm_gui --python` 那条路（它压根不绑会话）加东西；没改 `tools/api_doc.py` 与包内
  那三份文档的正文（票 09 的事）。
- **不确定的 / 边界上拿不准的**（请 tech lead 判）：
  1. **第二块的键名**：ADR-0041 写"报两份 `python_module`"。我做成**两个键**（`python_module` +
     `python_module_gui`）而不是把 `python_module` 变成一个列表：那个键的**形状**被包内文档渲染器
     （`tools/api_doc.py`）与既有判据读着，改成列表会顺手改掉文档那一段（那是票 09 的正文）。两个键的
     **块形状**由同一段代码渲染，命令行那一份里第二块整个缺席。
  2. **给窗口那个程序加了 `--api-json` 这个全局 flag**：票面只写"机读出口分两块报"，而今天 `--api-json`
     只在命令行那一侧 ⇒ 不这么做的话"第二块"永远只有命令行那一份、判不出来。它不建窗口、不起解释器、只读
     注册表与那几张表。**这一处是本票自己收的边界**：若决定它只留在命令行那一侧，把 `src/gui/main.cpp` 那一段
     与 `entries.cpp` 那一行删掉即可（那时判据里"第二块"那几条要改成"只有命令行那一份"）。
  3. **import 那一次失败给的是 `ImportError`**（未捕获时 rc=1，"脚本自己失败"），不是 exit_code 2 的拒绝：
     加第五个拒绝类会动"拒绝那一族"这个名字面，而票 10 明确要用**既有的**那几个类。若要求 `import mmdm_gui`
     也是 rc=2，那是一个**新起一个类名**的决定，应该落在票 10 或 09 里。
  4. `ask_choice(question, options)` 只收"问一句"，`ask_path(kind)` 只吃既有的六个对话框类别名（没有
     再长"另存为 / 打开"这一维）。quit-with-save-prompt/01 要的"保存 / 不保存 / 取消"就是
     `ask_choice(q, ["save", "discard", "cancel"])`，"给我一个路径"就是 `ask_path("save-project")`。
