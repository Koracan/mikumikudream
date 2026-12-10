# 03: 窗口只有一把把手

Parent: ../spec.md

**What to build:** mmdm.ui 与 mmdm.dialogs 合成 mmdm.window。今天在这两个模块上的每个入口在 window 上同名可用、语义不变：气泡、问话、按键、指针、控件刷新、窗口对象本身。没有窗口的跑法里，这些入口照旧打印一句到 stderr 并返回同一个没有窗口的答案，脚本继续。69 个引用点跟改，旧两个模块删除，ADR 0026 里点名 ui 的那一句改成 window。

**Blocked by:** 01

**Status:** resolved

- [x] 脚本 from mmdm import window 之后，今天在 ui 与 dialogs 上的入口逐个同名可用
- [x] 没有窗口时每个入口仍打印一句 stderr、返回同一个答案，不抛
- [x] mmdm 下不再有 ui 与 dialogs
- [x] 涉及问话、按键、指针、控件刷新的用例全绿
- [x] ADR 0026 里那把把手叫 window

## Comments

- 分支 pas-03；提交 e37de322 `scripts: one window handle`（claim 是 25c83d29 `docs: claim ticket 03`）。
- 读数：`mise run build` OK；`mise run test --tier fast -j 6` 717/717 绿；`mise run test --tier self-test -j 6` 392/392 绿（exe-sha256 209b95772135a24e1ba9b00590a521de94b675cb7c37fdeb6b93516937e1f784）。
- 全仓 grep（排除 .scratch/、.agents/、build/）：`mmdm\.ui\b`、`mmdm\.dialogs\b`、`from mmdm import ui`、`from mmdm import dialogs` 共 0 处（rg 退出码 1）；`\bui\.` 与 `\bdialogs\.` 也 0 处。
- 无窗口实跑：`build/mmdm.exe python build/accept_window.py` rc=0；ui 那 10 个入口各在 stderr 说一句并答 `'no window'`；open_path、save_path、integer、choice 各在 stderr 说一句并答 None；全程不抛。build/python_scripts/mmdm 下只剩 i18n.py 与 window.py。
- 改了 80 个文件：tests 38、src/python_scripts 22（含删 ui.py、dialogs.py 合成 window.py）、docs 8、tools 4、plugins 4、src/gui 1、src/host 1、mcp 1、benchmarks 1。
- 偏差：src/gui/interface_window.cpp 的 6 条错误前缀（mmdm.ui.press_key / mmdm.ui.pointer）随改为 mmdm.window.*；src/host/python_script_internal.h 注释里的模块名同改（只这一个词）。`_nobody_can_answer` 增加“没有 QCoreApplication 就没有窗口”的判定：此前 CLI 里问话会去构造没有 QApplication 的 QFileDialog 并崩溃，现在按本票要求答 None 并在 stderr 说一句；offscreen 分支原样。tools/portable/check_portable_stub.py 的事实键 ui 改名 mmdm-window；menu_row_support 的驱动模块键改为 mmdm.window，test_106 的断言改看 window.py。
- 注释：window.py 里的注释全部来自原 ui.py 与 dialogs.py，没有新写。
