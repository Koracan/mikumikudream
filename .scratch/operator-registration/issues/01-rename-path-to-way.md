# 01: 把"路"这个词统一成 way

**What to build:** 代码里"一次调用走哪条路"只剩一种写法：类型叫 `Way`，位集叫 `Ways`（`kWayExecute` / `kWayInvoke`），会话声明表里参数的适用域那一格叫 `ways`，那三个位常量改成 `kOnTheSessionWay` / `kOnTheHeadlessWay` / `kAsAPinOnTheSessionWay`。规则：代码里 `path`/`paths` 只表示文件路径；中文注释里的"路"不动。

这是一次 wide refactor（机械替换，编译器找齐），单独成一票，好让后面每一票的红只指向一件事。

**Blocked by:** None（可立即开始）

**Status:** ready-for-agent

- [x] 类型 `Way` 替换原 `ExecutionPath` 的全部引用；两个值改名后全仓编译通过
- [x] 参数的适用域那一格与三个位常量改名；同一行里不再出现"字段叫 paths、参数名是 path、常量叫 Path"这种挤在一起的写法
- [x] 行为零变化：机读出口的 stdout、每个算子的帮助、每条拒绝的文本逐字节不变（动手前抓一次快照，改完对照）
- [x] 那条把三个常量名当字面量读源码的既有判据同步更新（否则它会假红），并仍然只认这一处
- [x] 快速档全绿

## Comments

- 快照对照（逐字节）：对这颗改名后的 exe 抓 `snap/01`，445 个文件；`diff -r snap/base snap/01` **无输出**（零差异）。基线 `api-json.out` 的 sha256 仍是 `76135fb9892ae5e6807e0031c41afc34ab23fc34fef3faf3e31b044e381c742b`。
- 快速档：读数 `build/test-results/20261017T163157Z-fast-j14.txt`（`mise run test -j 14`），cases=2795 / passed=2795 / failed=0，退出码 0。单跑的安全网：`test_32*` 26 例绿、`test_83*` 13 例绿、`test_124*` 8 例绿。
- 本票**不**引入 `Ways` / `kWayExecute` / `kWayInvoke`：那是「参数适用域 / 算子声明有哪几条路」要用的位集，属于 05/06 票。本票只改名，不留没人用的新符号 —— 看到类型只有 `Way { Execute, Invoke }` 而没有位集，是对的，不是漏了。
- 收尾轮（第二个 commit）：上一轮按首轮口径留下的同类名字全部清掉 —— `SessionDeclFaceKind::TwoPaths` → `TwoWays`（含 `session_decls.h` 注释里那个符号）、局部 `two_paths` → `two_ways`、`make_the_two_path_operator` → `make_the_two_way_operator`、`session_action_host.cpp` 的 `this_path_takes` / `this_path_pins_it` → `this_way_takes` / `this_way_pins_it`；`test_124` 的 `FACE_KINDS` 字面量、`face_kind` 那处比较、三个 Python 常量名（`ON_THE_SESSION_WAY` / `ON_THE_HEADLESS_WAY` / `AS_A_PIN_ON_THE_SESSION_WAY`）与它们的用处同步。`test_141` 从 test_124 引入 `ON_THE_HEADLESS_*` —— 那是「用处」，不同步就 ImportError（实测红过一次），所以这一条也算进本轮的同步面。
- 收尾轮验收：`mmdm.exe` 的 sha256 仍是 `e98f1874…`（与收尾前**逐位相同**：只改标识符，机器码没动）；`snap/01b` 445 个文件、`diff -r snap/base snap/01b` **无输出**、`api-json.out` 的 sha256 不变；快速档读数 `build/test-results/20261017T164639Z-fast-j14.txt`，cases=2795 / passed=2795 / failed=0，退出码 0。
- 收尾轮**明确没动**（都是字符串或判据的散文名字，不是产品词汇）：`register_the_session_faces()` 那条 `[FAIL]` 文本 "one name with two paths"、`gui/gizmo_cli.cpp` 两条 `[FAIL]` 里的 "the two paths"、各判据断言文案里的 "two paths"（文本冻结）；参数名叫 `path` 的那几条（`open_model(path)` / `screenshot(path)` 等，真的是文件路径）；判据自己的散文名字 —— 模块 `test_129_one_name_two_paths`、类 `TheTwoPathsAreOneImplementationTest`、`window_ledger.py` 里按模块名登记的那几行、`test_124` 的 `two_path_problems`。因此 `TwoPaths` 那个字面串仍会在 `tests/test_129_one_name_two_paths.py:485` 的类名里出现一次，这是按口径保留、不是漏改。
