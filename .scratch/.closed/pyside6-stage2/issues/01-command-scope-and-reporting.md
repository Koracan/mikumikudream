# 01: 命令边界的作用域与失败上报

**What to build:** 一个用 `@mmdm.command` 装饰的函数，在脚本已经返回之后（例如 QTimer 回调里）被调用时，也能像脚本一样调用算子；它失败时状态行只多一行 `failed: …`，成功或取消则什么也不说。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 控制端口脚本安排一个 QTimer；脚本返回后它调用装饰过的函数，函数里的算子写入生效。
- [x] 装饰过的函数抛拒绝时，statusText 出现裸拒绝文本；抛普通异常时出现 `failed: <headline>`，traceback 写 stderr。
- [x] 成功与取消不改变状态行。
- [x] 装饰过的函数里再调一个装饰过的函数，两层都能调算子，退出后门的作用域恢复。
- [x] `@Slot` 在最外层时，PySide6 仍能看见签名并被 QML 调用。

## 落地

- `c9b1401c`：`mmdm` 模块里加了 `scope()` 与 `@mmdm.command`（由 `src/host/python_module.cpp` 注入 Python 源码，和拒绝类型同一路）。`with mmdm.scope():` 打开的就是脚本运行器那一层 `OperatorDoor::ScriptScope`，嵌套不再开第二道门，退出时把上一层的作用域原样放回；`@mmdm.command` 开作用域、调函数、按既有 `ScriptReport` 规则分类失败（拒绝给裸文本、其余给 `failed: <headline>` 并把 traceback 另写 stderr），然后吞掉异常，成功与取消什么都不说。
- 作用域 opener 由前端自己注册：`mmdm::CommandFront`（`src/host/python_script.h`），构造时登记、析构时撤销，于是「注册」就是「存在」。GUI 由 `MainWindow` 实现（写状态行），无窗口宿主由 `NoWindowFront` 实现（写 stderr，`mmdm python` 与 `mmdm --session host` 各构造一个）。
- `text_of_a_report` 从 `src/gui/window.cpp` 的匿名空间搬到 `src/host/python_script.cpp`，窗口那三处调用改读同一份；`script_record_line` 也读它，拒绝的措辞只有一处。
- 读数：旧形状（QTimer 回调里裸调算子）报 `ContextRefusedError`；同一回调经 `@mmdm.command` 把 `set_frame(23)` 写进会话（0 → 23）。拒绝 → 状态行 `unknown operator: no_such_operator`（裸文本）；普通异常 → `failed: a command that fails` 且 traceback 在 stderr；成功与取消不动状态行。嵌套两层都能调算子，出门后门恢复关闭。`@Slot()` 在最外层时 PySide6 仍看得见 `go()` 的签名，`QMetaObject.invokeMethod` 能跑。
- 欠账（票 08 一并还）：`--api-json` 的 `python_module.entries` 当时只列 `invoke_operator`；`tools/api_doc_prose.md` 需要两节散文。两者都在 Stage 1 的 08 补上，`test_100` 绿。
## 落地

- `c9b1401c`：`mmdm` 模块里加了 `scope()` 与 `@mmdm.command`（由 `src/host/python_module.cpp` 注入 Python 源码，和拒绝类型同一路）。`with mmdm.scope():` 打开的就是脚本运行器那一层 `OperatorDoor::ScriptScope`，嵌套不再开第二道门，退出时把上一层的作用域原样放回；`@mmdm.command` 开作用域、调函数、按既有 `ScriptReport` 规则分类失败（拒绝给裸文本、其余给 `failed: <headline>` 并把 traceback 另写 stderr），然后吞掉异常，成功与取消什么都不说。
- 作用域 opener 由前端自己注册：`mmdm::CommandFront`（`src/host/python_script.h`），构造时登记、析构时撤销，于是「注册」就是「存在」。GUI 由 `MainWindow` 实现（写状态行），无窗口宿主由 `NoWindowFront` 实现（写 stderr，`mmdm python` 与 `mmdm --session host` 各构造一个）。
- `text_of_a_report` 从 `src/gui/window.cpp` 的匿名空间搬到 `src/host/python_script.cpp`，窗口那三处调用改读同一份；`script_record_line` 也读它，拒绝的措辞只有一处。
- 读数：旧形状（QTimer 回调里裸调算子）报 `ContextRefusedError`；同一回调经 `@mmdm.command` 把 `set_frame(23)` 写进会话（0 → 23）。拒绝 → 状态行 `unknown operator: no_such_operator`（裸文本）；普通异常 → `failed: a command that fails` 且 traceback 在 stderr；成功与取消不动状态行。嵌套两层都能调算子，出门后门恢复关闭。`@Slot()` 在最外层时 PySide6 仍看得见 `go()` 的签名，`QMetaObject.invokeMethod` 能跑。
- 欠账（票 08 一并还）：`--api-json` 的 `python_module.entries` 当时只列 `invoke_operator`；`tools/api_doc_prose.md` 需要两节散文。两者都在 Stage 1 的 08 补上，`test_100` 绿。
