# 02: 界面层注册自己的算子（截图与窗口读数归界面层）

**What to build:** 有窗口的那一版能注册自己的算子，没有窗口的那一版注册零条。截图与窗口读数成为界面层的算子：名字、参数表、上下文位、实现全在那一侧。会话声明表里那两行与「这一行要不要宿主能力」那一列随之消失。行为面：有窗口时两条算子照旧答得出、答案形状逐字不变；没有窗口时这两个名字**根本不存在**（不是「有但拒绝」）。

**Blocked by:** 01

**Status:** done

- [x] 有窗口那一版：两条算子存在，行为与改动前逐字相同（同一跑里对照，含拒绝时那一句与退出码）
- [x] 无窗口那一版：这两个名字不存在；机读出口不报它们；经控制端口问它们是「没有这条算子」那一档
- [x] 会话声明表不再有「要不要宿主能力」这一列，也没有任何一行提到窗口
- [x] 随包三份文本的内容不变（它们由有窗口那一版渲染）
- [x] 受影响的判据族全部改到新事实：机读出口那一族、无窗口宿主那一族、界面层缺席那一族、库图那一族、以及那个 C++ 器械里那条集合身份；每一族各自带反证

## Comments

### 做了什么

- **界面层自己的算子清单，链接期合成。** `src/operators/interface_layer_operators.h` 只声明
  `std::vector<Operator> interface_layer_operators()`（算子 API 那个叶子库仍然一个实现都不认识）；
  `src/gui/interface_layer_operators.cpp` 交出 window 与 screenshot 两条**完整**声明（名字 / summary
  逐字搬 / 参数表 / `context_requirements = kNeedsWindow` / 只有 invoke / `writes_edit_data = false` /
  `answer_carries_data = true` / 可见 / 上下文规则 / invoke）；`src/cli/interface_layer_operators.cpp`
  交空表。组合根多一行 `{"interface", interface_layer_operators}`（名字母序那一格，十个模块），
  注释写明这条清单是哪一个前端交的、为什么"这台宿主有哪些算子"是链接期事实。
- **空表那一份的落点：源文件列表，不是新库。** 把同一个 `.cpp` 加进四个 headless 目标的源文件列表
  （`mmdm`、`motion_edit_invoke_identity_test`、`operator_answer_carries_data_test`、
  `operators_install_test`）。理由：与既有先例 `src/cli/control_port_interface.cpp`（"这个前端交进来的
  界面层那一半"）同形；为一个只装一个 `.cpp` 的静态库，库图会多一条要解释的边（tests/test_143 那张
  "每个库为什么链叶子"的表就得跟着多一行），而它换来的只是省下四行源文件列表。
- **名字只有一处。** `src/gui/interface_layer_operators.h` 交出那两个名字符号，算子清单与
  `WindowSessionActions` 的调度（以及"哪几条动作点了名要外观"那一问）读同一份 —— 名字写第二遍时，
  一处改了另一处只会静默地变成"这条名字没人认得"。
- **界面层按自己的声明认这两条。** `WindowSessionActions::run/refusal` 先问 `answers_the_window(name)`：
  没有真窗口 ⇒ `missing_context_reason(kNeedsWindow, name)`（与改动前逐字相同）；有真窗口才轮到这一层
  自己那份形状判定（抓窗口要一个路径 —— `the_screenshot_needs_a_path` 一处实现，`capture_the_window`
  读同一句，那是原来两处手写同一句话的收拢）。参数按**名字**读（参数表就是声明里那一张，框架已经按它
  收过值），不再走会话声明表那份 `collect`。
- **会话库彻底不认识它们。** `session_decls.cpp` 删两行；`SessionDeclRequirement` 与
  `needs_the_host_capability()`、`SessionDeclContext::Window` 整个消失；
  `session_action_refusal` / `run_session_action` 的 `the_host_has_the_capability` 参数一并删掉
  （前置判定不再有"这一台有没有那种能力"这一维）；`app_session.cpp` 那条"哪条命令真的动了会话"的判定
  也不再需要排除窗口那两条。
- **一处事实一处来源。** "把一条会话动作的答案变成算子答案"那两半（invoke 与上下文规则）从
  `session_operator_list.cpp` 的匿名命名空间搬到 `session/operator_list.h`
  （`invoke_as_the_session_action` / `the_session_action_context_rule`）：会话声明表那几行与界面层那两条
  读同一处，不然就是两份会漂的转交。

### 验收读数（同一跑里对照）

- 构建：`CMAKE_BUILD_PARALLEL_LEVEL=5 mise run build` ⇒ `[OK] build/mmdm.exe`（`build/mmdm_gui.exe` 同时重建）。
- 收尾：`mise run test --no-build -j 5` ⇒ **passed 2886, failed 0, errored 0, skipped 0, unknown 0 => green**
  （full tier 415 / self-test 423 未跑，按纪律）。
- 无窗口那一版：`build/mmdm.exe --api-json` ⇒ rc=0、**46** 条算子，`"name":"window"` 与
  `"name":"screenshot"` 一次都不出现（grep 计数 0）。
- 有窗口那一版：`build/mmdm_gui.exe --api-json` ⇒ 48 条，**整份字节与改动前逐字节相同**
  （102884 B，对照臂 = 主检出 `build/mmdm_gui.exe`，同一个基线 94f92995）。两条算子的行逐格与改动前相同：
  `window` = summary「what the window in front of this session shows; refused by name when there is none」/
  ways [invoke] / context_requirements [window] / writes_edit_data false / answer_carries_data true / params []；
  `screenshot` 另带 `path`（required、takes_value、ways [invoke]、type text）。
  两个前端的算子表相差的**正好**是 `["screenshot","window"]`，共有的 46 行逐格相同。
- 随包三份文本：用打包那一趟同一份渲染器（`tools/api_doc.py` / `skill_doc.py` / `control_port_doc.py`）
  对改动前与改动后的窗口那一版出口各渲染一次 —— CONTROL-PORT 32141 B（sha256 前缀 bad95fda）、
  PYTHON-API 60929 B（a7bb08c1）、SKILL 15542 B（4575cf43），三份**逐字节相同**。

### 反证怎么跑的（每族一条，都在绿的那一趟里真跑过）

- **机读出口那一族**（tests/test_124 的 `TheInterfaceLayerRegistersItsOwnOperatorsTest`）：正控是
  "两个前端的表相差的正好是界面层那几条 + 共有行逐格相同"；反证三条 —— 抽掉一条共有算子 / 改共有行的
  summary / 喂两份一样的表 ⇒ 同一判定红并点名。
- **无窗口宿主那一族**（tests/test_135 的 `TheTwoSentencesTest`）：一台 `mmdm.exe` 宿主 +
  一台离屏窗口端口。两档各判各的：没有界面层 = `unknown operator: <名字>`（rc=2，且**不是**缺窗口那句）；
  有界面层没有真窗口 = 今天那句（rc=2；同一进程里端口与 Python 出口两条路逐字相同）。反证：把两档的答案
  互换喂进对方的判定 ⇒ 两边都红并点名；一条两个名字都不带的句子在两问上都红。
- **界面层缺席那一族**（tests/test_137 的 `TheSameRequestOnEveryFrontEndTest`）：命令行的脚本面与
  没有界面层那台宿主**同码同句**（"没有这条算子"）。反证四条：改一句 / 改一个码 / 换成"缺窗口"那句 /
  让那一跑不再被拒 ⇒ 都红并点名。
- **那张表不再认识窗口**（tests/test_135 的 `no_window_in_the_table_problems`，由
  tests/test_141_the_sources_say_it 的 `TheTableKnowsNoWindowTest` 判）：反证三条 —— 写回一行 `window` /
  把某一行的上下文那格写成 `Window` / 喂空表 ⇒ 都红并点名。
- **C++ 器械那条集合身份**（tests/test_32_invoke_identity.cpp）：`want_context_rule` 现在是
  "声明表里有面的行 **∪** `interface_layer_operators()` 交进来的那些"，等号仍是双向的。这个器械链的是
  空表，所以它今天读到的数字没变 —— 但等号的方向变了：界面层那份清单里有一条没进注册表，或者注册表里
  多了一条两处都没声明的，都当场红（"没有算子面的行必须在表里说明为什么"那一条仍由 test_124 的
  `face_problems` 判，没有丢）。

### 按纪律做的判断

- **"没有这条算子"那一档的码是 2，不是 3。** 注册表那一份映射（ADR-0024）说"没有这个名字"是**拒绝**
  （rc=2），rc=3 是"这个前端没有这条**入口**"（NoExecute / NoInvoke）—— 一个不存在的名字走不到那两档。
  所以判据判的是"点的是哪一件事"（两句不许互相冒充、都点名那个名字），不是"哪个码"；票面"rc=3 / 具名没有"
  里的另一半（具名没有）就是这一条。
- **那一对名字仍是判据自己写的期望值**（tests/test_135 的 `THE_WINDOWS_OWN_NAMES`）：它们的**存在**
  由有界面层那一台正控（答案按名字拒绝、点名缺窗口），**缺席**由另一台判；机读出口那一侧的同一件事
  （两个前端相差的正好是它们）在 test_124，两处不重复抄一份名单。
- **测试预算跟着改了。** tests/test_124 多一次 `mmdm_gui --api-json`（窗口预算 2 → 3），
  `tests/window_ledger.py` 的预算表与宿主分布那两条理由都跟着说清那一次买的是什么。
  tests/test_135 的预算没动（它仍是那一次离屏端口）。
- **tests/test_142 的三个数**跟着变：模块表 9 → 10 行、声明 49 → 47、算子 48 → 46；界面层那一行在这个
  器械里是 `interface=0` —— 那是**读数**，不是"这一份清单不在"。

### 我没做的与为什么

- **没删字符串门**（票 03）。
- **没改版本号**（`mmdm.api/7` / `mmdm.control/6` 不动）：出口的格子一个没变，变的是"这一版有没有那两行"，
  而那是这一版**二进制**的事实 —— ADR-0041 的补记已经把"界面层那一半在没有窗口的前端里整个缺席"定成
  不是版本语义。
- **没动 `tools/pack_portable.py` 与那三份散文源**：渲染器的输入字节没变（上面那三份的读数就是证据）。
- **没跑 `--tier full`**，也没碰 ADR（补记是收尾那一票的事）。

### 复核提的那一处：判据渲染的那一份出口（本票就收掉了）

我把"判据渲染的那三份文本"这处**第二来源**留在身后了，复核把它打回来了 —— 它确实是这一票引进来的：

- tests/test_108 与 tests/test_118 的 `api_exit()` 读的是 `build/mmdm.exe --api-json`，注释还写着"三份文本
  都是从它渲染出来的"；打包那一趟（`tools/pack_portable.py` 的 packaged_api_exit）读的是**窗口那个程序**
  的出口。改动前两个出口逐字节相同（所以那句话曾经为真），现在它们差界面层那两条算子 —— 于是这两条判据
  拿一份**少两条算子**的出口去渲染包里那三份。它们判的是散文与示例，所以仍然绿，而那正是"两处事实，
  各自看起来都对"的形状。
- 收口：两个模块的取数口改到**打包那一趟读的那一个**出口（`mmdm_gui --api-json`，离屏），各自只有
  一个函数（`api_exit()`，走 tests/test_13_gui_shell 的 `run_gui` —— "跑一次窗口那个程序"只有那一处实现），
  新增常量 `GUI_EXIT` 只用于判词。它们因此从"不起窗口进程"变成起窗口进程：文件头的声明改成
  `# WINDOW-MODULE:` 并说清为什么，`tests/window_ledger.py` 的预算表与宿主分布那两张表各加一行
  （那两张表是两向判的，所以原来的 `WINDOWLESS_HOST_MODULES` 那两行同时删掉）。
- **预算数取实测**：worker 自己那个计数器对这两个模块读到的都是 **1** —— 同一文件里那 2 / 3 处调用点是
  **同一条命令行**，`run_gui` 把它们记成一次。所以预算写 1 而不是调用点数（写成 2 / 3 会让"第 3 次真的
  另起一个窗口进程"从预算底下走过去）。读数（同一趟的 `[MODULE]` 行）：test_108
  `window_cold_starts=1 window_cold_start_budget=1`、test_118 `window_cold_starts=1 window_cold_start_budget=1`。
- **逐字节对照（同一趟里做的）**：从这两个模块**新的**取数口读一次出口（48 条算子），用打包那一趟同一份
  渲染器（`tools/api_doc.py` / `skill_doc.py` / `control_port_doc.py`）渲染三份文本，与**改动前同一个出口**
  渲染出来的那三份（也就是包里现在那三份）比：CONTROL-PORT 32141 B `bad95fda…`、PYTHON-API 60929 B
  `a7bb08c1…`、SKILL 15542 B `4575cf43…` —— 三份 `identical=True`。
- tests/test_84b 没动：它本来读的就是包里那个窗口程序的出口。

### 这一轮的验收读数

- 窄跑 `--pattern "test_108*.py|test_118*.py|test_84b*.py|test_140*.py|test_run_all_cold_start_budget.py|
  test_run_all_blocks.py|test_run_all_stale_guard.py|test_tools_mise_test.py"` ⇒ passed 154, failed 0, errored 0,
  skipped 53, unknown 0 => green（53 条 skip 全是 test_84b 那族"缺 portable-build 产物"的既有 census，
  与这次改动无关）。
- 整档 `mise run test --no-build -j 5` ⇒ **passed 2886, failed 0, errored 0, skipped 0, unknown 0 => green**。
- 自检档 `mise run test --no-build --tier self-test -j 6`（动了 runner 的预算表 ⇒ 整族假仓库都要跑）⇒
  **passed 423, failed 0, errored 0, skipped 0, unknown 0 => green**。
