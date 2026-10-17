# 07: 两个 Python 出口分家

**What to build:** 算子那一层的出口与界面层那一层的出口分成两个模块。没有窗口的前端里只有前者；后者在那份二进制里**import 期就具名拒绝**（不是"名字不存在"）。机读出口分两块报，缺席那一块整个缺席。

**Blocked by:** 03.

**Status:** landed（落地：main `e18f721`，两笔 —— `6c2bd82` 两个出口分家 + `e18f721` 收尾（含 tech lead 复核的三条与改号）；tech lead 复核（独立于它的自测）：① 自跑快档 **2490 passed / 0 failed / 0 errored / 0 skipped**（`--no-build`，在票的 worktree 里）；② 两块两向 —— `mmdm.exe --api-json` 的键只有 `['python_module']`（界面层那一块**整个缺席**），`mmdm_gui.exe --api-json` 是 `['python_module','python_module_gui']` 且第二块的内容就是 `mmdm_gui` 的 `ask_choice` / `ask_path`；③ 窗口那一份的退出码表里码 2 那一行带着票 10 的 `Ran (refused)`（rebase 把两边都合住了）；④ 命令行那个程序里 `mmdm.exe -b --python` 里 `import mmdm_gui` ⇒ rc=1、`ImportError: mmdm_gui: this front end has no window layer`（具名，且不是解释器那句 `No module named`）；⑤ 我自己复了纯读那条：`mmdm_gui.exe --api-json` 只要求 Qt 的动态库能被加载，不建窗口、不起解释器、stdout 就是那份 JSON。判据模块改号为 `tests/test_128_two_python_exports.py`（127 归票 10））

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
  1. `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS`：新增 `test_128_two_python_exports`（先给 2、收口后是 5，理由见下面那一条）；
     `test_90_help_matches_the_binary` 196 → 197 —— 帮助第一段多起了一行（`--api-json`），而那条判据的
     天性就是"每个起行的名字真跑一次二进制"，所以它真的多起了一次（worker 自己数的，两个数都写在那一条的理由里）。
     判的还是同一件事（帮助里印的名字二进制真的收）。
  2. `src/gui/app_session.cpp` 那句"队列空了"的拒绝**加了一句**（`…or for the user answering nothing…`）：
     那条队列现在同时服务"要一个路径"与"问一句"两种问题，只写 cancelling 对后者是错的。原来的
     `…silently taken for the user cancelling` 那几个字**一个都没动**，`test_59` 那条 marker 因此照旧绿
     （判的还是同一件事：队列空了 = 具名拒绝，不许被静默当成"对方什么都没说"）。
- 判据新增：`tests/test_128_two_python_exports.py`（先 20 条，收口后 24 条）。判的四件事：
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
  - `MMDM_BUILD=build MMDM_EXE=build/mmdm.exe python tests/test_128_two_python_exports.py` → `Ran 24 tests … OK`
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
     注册表与那几张表。**tech lead 已复核：保留**（理由与后续三条要求见最下面那一段）。
  3. **import 那一次失败给的是 `ImportError`**（未捕获时 rc=1，"脚本自己失败"），不是 exit_code 2 的拒绝：
     加第五个拒绝类会动"拒绝那一族"这个名字面，而票 10 明确要用**既有的**那几个类。若要求 `import mmdm_gui`
     也是 rc=2，那是一个**新起一个类名**的决定，应该落在票 10 或 09 里。
  4. `ask_choice(question, options)` 只收"问一句"，`ask_path(kind)` 只吃既有的六个对话框类别名（没有
     再长"另存为 / 打开"这一维）。quit-with-save-prompt/01 要的"保存 / 不保存 / 取消"就是
     `ask_choice(q, ["save", "discard", "cancel"])`，"给我一个路径"就是 `ask_path("save-project")`。
- **tech lead 复核回复（本轮追加）**：
  - **`mmdm_gui --api-json` 保留**（他的理由：spec 第 33 条那条用户故事要"分得出这一版有什么"，而只有窗口
    那一份构建才真的有界面层 —— 只留在命令行那一侧时第二块那个二进制里永远缺席，窗口那一份的"两块都在"也就没
    有可观察面）。按他的三条要求收口：
    1. **纯读有判据**（`TheExitIsPureReadTest`，3 条）：一个**空目录**里跑 ⇒ 那个目录一个文件都没多、
       解释器没起来（没有 `[INFO] embedded CPython` 那一行 —— 那一行只在解释器真起来时印）、也没有任何
       算子输出（没有 `[OK] / [INFO] / [FAIL]` 行）；把平台名换成 Qt 认不出来的那一个 ⇒ 出口照旧 rc=0 且
       **逐字节**与正常那次相同；**控制组**是同一条命令行上真的建窗口的那条入口（`self_test`）⇒ 它在同一个
       平台名下起不来。反证实测（临时让那一段先写一个文件再建一个窗口，重链）：恰好那两条红，判词就是读数本身
       —— `3221226505 != 0 : qt.qpa.plugin: Could not find the Qt platform plugin "no-such-platform-at-all"`
       与 `Lists differ: ['api-json-leftover.txt'] != []`。
    2. **两向都钉住**：命令行那一份的"第二块缺席"按**那个键在不在**判 —— 一个**空块**、一张空表、一个 `null`
       一律红（三个反证臂都在 `TheCounterProofTest` 里）；窗口那一份两块都在，而且第二块的名字 == 窗口那个
       程序里那个模块**自己**的名字、它的入口 == 那个模块里的函数、它的拒绝 == 那个模块里的类（双向，读的是真跑
       一次那个模块印出来的行）。
    3. **不是第三个面**：那一块的内容只来自界面层登记的那一份声明（`ui_entries() / ui_refusals()`），
       两份是**同一段代码**（`append_python_module`）渲染的同一份形状；拒绝那一行按状态从算子层那张表里取，
       不抄第二个类名。反证臂（真做了一次）：把界面层那次登记摘掉再重链 ⇒ 窗口那一份的第二块那几条红
       （`Ran 24 tests … FAILED`，改回来 `OK`）。
  - **一条后果（记在票 09，本票不修）**：随包那三份文档今天是**由命令行那一份出口**渲染的 ——
    `tools/pack_portable.py` 读的是"刚构建出来的那个二进制"（也就是 `mmdm.exe`），`tools/api_doc.py:219`
    那句写着 "the packager renders it from the --api-json output of the mmdm.exe"，`tools/check_portable.py`
    那三处比对读的也是包里那个 `mmdm.exe`。第二块在命令行那一份里缺席之后，包里那份 `docs/PYTHON-API.md`
    （连同 `SKILL.md` 与那份控制端口文档）就只会写算子层，**悄悄漏掉包里同时发出去、而且真有的 `mmdm_gui`**
    —— 内置脚本要用的正是它。可行的路：渲染源换成**窗口那一份**（它是超集：两块都在）。可行性与代价：那一份的
    纯读判据已经钉着它不需要窗口/显示（认不出来的平台名下照样 rc=0、逐字节相同），需要的是那个 exe 能**加载**
    （Qt 的 DLL 要能找到）—— 打包器现在读出口那一步在"刚构建出来"的目录里，那里 Qt 的 DLL 还没就位，所以要么
    那一步挪到 DLL 就位之后（包验收那一侧已经是这个形状：净化环境里跑包内那个 exe），要么给那一步一个 Qt bin 的
    `PATH`；另外那几句"由包里那个 mmdm.exe 渲染"的散文与 `check_portable.py` 的三处比对源要一起改成那个
    二进制。**形状一个字不改**（同一份渲染、同一张形状），所以它是"文档正文 + 打包器读哪一份"的改动。
  - **那两处顺带改的判据：都是机制自己数出来的，不是手抄常量**（逐条）：
    - `test_90_help_matches_the_binary` 196 → 197：那个数是 worker 数的 `window_cold_starts`；那条判据
      对**帮助第一段里每个起行的长名**真跑一次二进制（外加控制组那几次），这一轮帮助里多起了一行（`--api-json`）
      ⇒ 正好多一次。改之前那一次整跑它的原话是 `started 197 windows (budget 196)`（那一条 `[UNKNOWN]`
      在 `build/test-results/20261013T104834Z-fast-j8.txt` 里），改成 197 之后同一条判据绿。
    - `test_128_two_python_exports` 的冷启预算是 **5**：那个模块起 5 次 `mmdm_gui.exe`（机读出口 / 脚本
      入口 / 空目录里的出口 / 认不出来的平台名下的出口 + 那条控制组的真窗口入口），5 这个数是按**实际起的那几条
      命令**数出来的（每条各买一条别处读不到的读数；出口根本不起解释器，所以模块表面永远不能从它读），理由一格
      写在表里。
    - `app_session.cpp` 那句"队列空了"的拒绝 —— 改动前后逐字摆在这里对账（原来的字**一个没动**，新句是
      在原句后面接的）：
      - 改前：`…in total) - an empty queue is a NAMED REFUSAL, it must not be silently taken for the user cancelling (a button that does nothing looks green).`
      - 改后：`…in total) - an empty queue is a NAMED REFUSAL, it must not be silently taken for the user cancelling or for the user answering nothing (a button that does nothing, or a question that nothing answers, looks green).`
      理由：那条队列现在同时服务"要一个路径"与"问一句"两种问题，只写 cancelling 对后者是错的。
      `tests/test_59_window_wiring.py` 那条 marker（`silently taken for the user cancelling`）一个字没动，
      那一族照旧绿。
- 最终一轮（按 tech lead 复核的三条收口之后再跑一遍，快档 + 自检档）：
  - `mise run test --tier fast` → `[RESULT] passed 2475, failed 0, errored 0, skipped 0, unknown 0`
    （`build/test-results/20261013T111424Z-fast-j8.txt`；比上一轮的 2471 多 4 条 = 本票那个模块从 20 条长到 24 条
     —— 模块自身的 4 条新判据就是上面那两处收口；预算 5 次冷启就是这一轮真的数出来的）。
  - `mise run test --tier self-test --no-build`（`tests/run_all_collect.py` 又动了一次：预算那两格）→
    `[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`
    （`build/test-results/20261013T111636Z-self-test-j8.txt`）。
- **改号（rebase 到 4bf27c3 之后）**：本票的判据模块从 `tests/test_127_two_python_exports.py` 改成
  `tests/test_128_two_python_exports.py` —— 票 10 先落，127 那个号归了它（`test_127_the_answer_says_it_refused`）；
  连带改了收集表里那一格键名与模块自己的 scratch 目录名（`t127-…` → `t128-…`）。一个号一个模块。
