# 03: commands 对象 + File 菜单

**What to build:** File 菜单变成静态 QML；新建、导入模型、导入动作、打开、保存、导出、退出各自落到显式方法，七条命令由 data root 的 Python commands 对象执行；退出仍然问保存/放弃/取消并按选择关窗；commands 模块坏掉时窗口仍能启动，六条数据命令变灰，C++ 行可用。

**Blocked by:** 01, 02

**Status:** done

- [x] File 菜单的每一行都能从 QML 触发，行为与旧菜单一致；label、菜单标题、快捷键文字由翻译 pass 填。
- [x] 七条命令的 slot 在 `@mmdm.command` 里调用 Stage 1 脚本的 `main()`；对话框替换后仍能驱动保存/导出/起始帧等流程。
- [x] 退出行的保存走 `commands.save_project()`，关窗走 PySide6 的窗口句柄；不再调 `close_window` 算子。
- [x] `commands` import 失败时窗口启动、`commandsReady` 为 false、六条数据命令的 `enabled` 为 false、失败写 stderr 与状态行。
- [x] 切换语言后 File 的标题与行文字更新。

## 落地

- `277f337f`：File 菜单成静态 QML（7 个 `ShellAction`，`objectName` 就是今天的 `mmdm_action_*`）；行的外观抽进 `ShellMenuRow.qml`，与另外三个菜单的委托共用；四个菜单标题只剩翻译 pass 一个写入者。
- `src/python_scripts/commands.py`：模块级 `Commands(QObject)`，七个 `@Slot()` 在最外层、包在 `@mmdm.command` 里，每个用 `runpy.run_path` 跑 Stage 1 那条脚本（脚本末尾自己调 `main()`，所以跑文件就是调它一次，没有第二份实现）。窗口启动时经嵌入解释器 import 一次、登记成 `sys.modules["commands"]`，再用 `publish_commands(QObject*)` 设为 `commands` context property（占位值必须在 QML 加载前设，测过：加载后再加解析不到）。
- 坏模块：窗口照常开、`commandsReady=false`、`commandsProblem` 带路径与异常、七行命令变灰（票 08 之前这里是六行 + 起始帧行仍属表，票 04 之后为七行）、C++ 行可用、窗口自己的关闭按钮仍能关。
- 退出行改成 `commands.the_commands.save_project()` + `QGuiApplication.focusWindow().close()`；`close_window` 算子不再被引用（票 08 删掉）。File 七行在这一票离开 action table，`rows_in_menu` 改读 QML `Menu.count`。
- 合并后我跑 `mise run pack` 抓到一处真红：File 行离开表后，README 导览的「动作清单」（当时从 `capability_table` 读）少了这七行，而 catalog 里那七条 `readme.walkthrough.note.*` 还在。`059295ee` 把它改对：翻译 pass 与清单共用一次场景遍历，清单是「场景的行 + 表里还没搬的行」，`check_menu_wiring` 与 README 逐字比对重新变绿。32 行（File 7 + 表 25）、`window.menus` = `file 8, edit 4, view 22, help 2`。
- 另一处越界修正：解释器已在运行时 `run_python_script` 会撞 `PyImport_AppendInittab() may not be called after Py_Initialize()`（窗口启动 import `commands` 就会初始化解释器）。现在它 join 已有的解释器、在共享 `__main__` 里跑、`sys.argv` 按脚本自己的参数设好、离开时不提前 finalize；三面都判过（`mmdm_gui python`、`mmdm python`、窗口跑完脚本干净退出）。
## 落地

- `277f337f`：File 菜单成静态 QML（7 个 `ShellAction`，`objectName` 就是今天的 `mmdm_action_*`）；行的外观抽进 `ShellMenuRow.qml`，与另外三个菜单的委托共用；四个菜单标题只剩翻译 pass 一个写入者。
- `src/python_scripts/commands.py`：模块级 `Commands(QObject)`，七个 `@Slot()` 在最外层、包在 `@mmdm.command` 里，每个用 `runpy.run_path` 跑 Stage 1 那条脚本（脚本末尾自己调 `main()`，所以跑文件就是调它一次，没有第二份实现）。窗口启动时经嵌入解释器 import 一次、登记成 `sys.modules["commands"]`，再用 `publish_commands(QObject*)` 设为 `commands` context property（占位值必须在 QML 加载前设，测过：加载后再加解析不到）。
- 坏模块：窗口照常开、`commandsReady=false`、`commandsProblem` 带路径与异常、七行命令变灰（票 08 之前这里是六行 + 起始帧行仍属表，票 04 之后为七行）、C++ 行可用、窗口自己的关闭按钮仍能关。
- 退出行改成 `commands.the_commands.save_project()` + `QGuiApplication.focusWindow().close()`；`close_window` 算子不再被引用（票 08 删掉）。File 七行在这一票离开 action table，`rows_in_menu` 改读 QML `Menu.count`。
- 合并后我跑 `mise run pack` 抓到一处真红：File 行离开表后，README 导览的「动作清单」（当时从 `capability_table` 读）少了这七行，而 catalog 里那七条 `readme.walkthrough.note.*` 还在。`059295ee` 把它改对：翻译 pass 与清单共用一次场景遍历，清单是「场景的行 + 表里还没搬的行」，`check_menu_wiring` 与 README 逐字比对重新变绿。32 行（File 7 + 表 25）、`window.menus` = `file 8, edit 4, view 22, help 2`。
- 另一处越界修正：解释器已在运行时 `run_python_script` 会撞 `PyImport_AppendInittab() may not be called after Py_Initialize()`（窗口启动 import `commands` 就会初始化解释器）。现在它 join 已有的解释器、在共享 `__main__` 里跑、`sys.argv` 按脚本自己的参数设好、离开时不提前 finalize；三面都判过（`mmdm_gui python`、`mmdm python`、窗口跑完脚本干净退出）。
