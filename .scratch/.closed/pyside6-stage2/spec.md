# Spec：菜单改成 QML，窗口自己的命令交给 Python（Stage 2）

Status: done

## Problem Statement

菜单今天是 30 行的 C++ table 加一个 MenuModel。QML 的菜单栏只是 `Instantiator` 套 `backend.menuModel.rows_of_menu(...)`；每一行要声明一个 `Landing` 与一组 `ArgFrom`，`trigger()` 是唯一的执行面。table 是唯一知道行名、所属菜单、label key、快捷键、tick/enabled 的地方；keymap 指向它，`capability_table` 与 `window` 读数也读它。

于是七条需要先问人的命令只能走 `Landing::Script` 加 `trigger_action`；`close_window` 只因为 Python 够不到窗口才存在；菜单的读数与快捷键都要求 table 继续存在。用户想要的是：菜单本身写在 QML 里，每一行直接落到一个显式方法；窗口自己的命令写在 Python 里；table 与随它而来的一整套概念消失。

## Solution

- 菜单改成静态 QML：每行一个 `Action`，`objectName: "mmdm_action_*"`；C++ 的行落到后端显式方法，七条命令落到 data root 的 Python `commands` 对象。
- `mmdm.scope()` 与 `@mmdm.command` 在命令边界打开算子门的作用域，并把一次失败写成状态行的一行。
- 启动与语言切换时跑一次翻译 pass，按 objectName 给 `Action` 填 label/tip/快捷键文字，给 `Menu` 填标题。
- keymap 继续是 C++ 的唯一按键入口，但目标改成 QML 的 objectName，启动时自检。
- 删掉 table、MenuModel、`Landing`/`ArgFrom`、`trigger_action`、菜单读数与 `close_window`；保留 `screenshot` 与 `time_*`。
- 插件菜单行不做；它需要动态菜单模型与插件生命周期，是下一份 spec。

## User Stories

1. 作为用 File 菜单的人，我想看到和今天一样的行、同样的文字与快捷键，这样菜单重写不改变我的习惯。
2. 作为切换语言的人，我想让四个菜单标题与每一行的文字立刻变成新语言，这样不用重启。
3. 作为用键盘的人，我想让快捷键触发和菜单点击同一个 `Action`，这样两条路只有一种行为。
4. 作为用带勾选行的人（面板、显示、物理、播放、预览），我想让勾选状态跟着会话走，这样我知道现在是什么状态。
5. 作为用撤销/重做的人，我想在没有可撤销/可重做的步骤时看到行变灰，这样我不会点一个空操作。
6. 作为导入、保存、导出、设置起始帧的人，我想继续看到 Stage 1 的原生对话框，这样行为不变。
7. 作为退出的人，我想继续看到保存/放弃/取消，并让窗口按我的选择关闭。
8. 作为在结构视图相机行上右键的人，我想让“附着视图”那一行仍然工作，这样右键菜单没有丢。
9. 作为插件作者，我想看到一个 data root 里的 `commands` Python 对象，里面就是窗口自己的七条命令，这样我知道以后自己的命令该长什么样。
10. 作为维护者，我想让这七条脚本继续是唯一实现，`commands` 的 slot 只调用它们的 `main()`，这样 Python 代码仍然可读、可单独跑。
11. 作为写判据的人，我想让每一行有稳定的 objectName，这样我能找到它、触发它，不需要一张 C++ table。
12. 作为写判据的人，我想读一行的 text、checked、enabled，这样我能断言界面状态，而不是读一个模型。
13. 作为写判据的人，我想让 keymap 走同一个 `Action`，这样我测键盘路径时不需要第二套入口。
14. 作为写判据的人，我想让失败的命令在状态行留下一行，这样我能断言失败，而不是去翻 traceback。
15. 作为写判据的人，我想在 `commands` 模块坏掉时仍能启动窗口、使用 C++ 行，这样我能诊断而不是被挡在门外。
16. 作为维护者，我想让 `Landing`、`ArgFrom`、`trigger_action` 消失，这样不存在第二套执行面。
17. 作为维护者，我想让 `MenuModel`、`Projection::menus` 消失，这样菜单只有一个源：QML。
18. 作为维护者，我想让 keymap 指向 objectName 并在启动时自检，这样重命名一行会在启动时被点名，而不是按下去没反应。
19. 作为维护者，我想让 `capability_table` 的 menu 行与 `window` 的 menus 计数消失，这样判据读 QML 树，而不是读一份 C++ 副本。
20. 作为维护者，我想让 `close_window` 消失，这样“关窗”不再是一个算子。
21. 作为维护者，我想保留 `screenshot` 与 `time_*`，这样验收读数与时间轴手势不跟着菜单一起动。
22. 作为维护者，我想让 `--api-json` 如实反映删掉的算子，这样对外表是诚实的。
23. 作为开发者，我想让 `commands` 的作用域复用它已有的 `ScriptScope`，这样嵌套命令（退出里保存）不会开第二套上下文。
24. 作为开发者，我想让命令的失败分类复用 `ScriptReport` 的规则，这样脚本与命令的失败文本只有一套。
25. 作为打包的人，我想让这条路线不新增随包文件或 Qt 模块，这样 Stage 1 的包仍然成立。

## Implementation Decisions

**菜单的形状。** 四个 `Menu` 里静态写 `Action`，每个 `Action` 的 `objectName` 就是今天的 `mmdm_action_*`。行的 `text`、`toolTip`、`Menu.title`、自定义的 `shortcutText` 由一次翻译 pass 在 QML 场景加载完成后、以及每次 `set_language` 后写进去；pass 按 objectName 找对象，用 `an_action_label`、`an_action_tip`、`a_menu_title`、`key_combination_text`，不引入 per-name 查表。`checkable` 由 QML 行自己声明；`checked`/`enabled` 显式绑到后端的格：面板可见性（已有）、`gizmoVisible`、`gridVisible`、`axesVisible`、`bonesVisible`、`physicsOn`、`attached`、`previewName`、`playing`、`canUndo`、`canRedo`。`Action.shortcut` 不设；C++ keymap 仍是唯一按键入口，`shortcutText` 只显示。

**落点。** C++ 行调后端显式方法：`newProject`、`undo`、`redo`、`keypose`、`stepFrame(frames)`、`setPanel(name, on)`、`setDisplay(name, on)`、`setPhysics(on)`、`setAttached(on)`、`setPreview(name)`、`setPlaying(on)`、`helpUsage`、`helpAbout`。七条 Python 命令调 `commands` 的 slot。每个方法把明确的目标值交给已有算子，不再从当前状态反推目标；勾选行把 QML 的 `checked`（新状态）传进去。

**结构视图右键菜单。** 相机行的 `RowMenuItem` 保留；它的“附着视图”行不再从 table 找 `mmdm_action_view_attach`，label 直接用 `an_action_label("mmdm_action_view_attach")`，落点直接调 `setAttached(!attached)`。这条依赖在删 table 之前就要断开。

**commands 对象。** data root 的 `commands` 模块里一个模块级 `Commands(QObject)` 实例，七个 `@Slot` 方法，每个再包 `@mmdm.command`，方法体调用对应 Stage 1 脚本的 `main()`。窗口启动时 import 这个模块，把实例设为 `commands` context property。脚本仍是唯一实现；控制端口还能逐条 fresh 跑。改模块或脚本要重启才进菜单；控制端口仍是运行时改 UI 的路。`close_window` 的脚本在函数里 lazy import `commands`，保存时调 `commands.save_project()`，关窗改用 `mmdm_dialogs` 的窗口句柄调 `close()`，不再调 `close_window` 算子。

**作用域与失败。** `mmdm.scope()` 是一个 context manager，底层用 `SessionHost::open_a_script_scope()` 的 `ScriptScope`；GUI 与 CLI 在启动时注册各自的 opener。`@mmdm.command` 包住 slot：开作用域、调用、异常按现有 `ScriptReport` 规则分类，经 GUI 的 report 钩子写 `failed: …` 到状态行（headless 写 stderr），然后吞掉；成功与取消静默。拒绝给裸拒绝文本；崩溃给 `failed: <headline>`，traceback 另写 stderr。`@Slot` 必须在最外层，PySide6 才看得见签名。嵌套命令复用 `ScriptScope` 的保存/恢复，不会开第二个门。

**keymap。** `run_key_row` 的 `MenuRow` 分支改成按 objectName `findChild` 到 `Action`，调 `trigger()`；`Action` 的 `enabled` 为 false 时触发无效。QML 场景加载完成后跑一次自检：遍历 keymap 的每个 `MenuRow` 目标，找不到的在 stderr 与状态行点名，那个键按下去什么都不做；自检只跑一次，不硬失败。翻译 pass 同时把 `shortcutText` 写进 `Action`。

**读数与 API。** 删 `capability_table` 的 `menu` 行、`window` 的 `menus` 计数、`rows_in_menu`、`menu_title_lines`、`Projection::menus`、`MenuModel`、`trigger_action`、`menu_row_triggered`、`window.trigger`。`set_language` 的 `menus` 字段保留为四个标题的 join（`tr("menu.file")…`，不经过 table）；`menuTitles` 属性删掉，标题由翻译 pass 推；`dockTitles` 保留。`--api-json` 少掉 `trigger_action`、`close_window` 与 table 相关的读数，`MMDM_API_VERSION` 加一；docs 里的 `capability_table`/菜单说明同步。

**失败的 commands 模块。** import 失败时窗口照常启动；`commands` context property 为 null；后端 `commandsReady` 为 false、`commandsProblem` 带原因；七条 Python 行 `enabled: backend.commandsReady`，禁用的 `Action.trigger()` 不会求值 `onTriggered`；C++ 行照常；失败写 stderr 与状态行。窗口自己的关闭按钮仍能关窗。

**插件行。** 这一批不做 `add_menu_item`、不做动态菜单模型、不做插件加载/卸载。应用 QML 是编进 exe 的（`qt_add_resources`），包里的 `qml/` 只有 Qt 自己的模块；插件改不了我们的菜单文件，也不该改 Qt 的 QML。插件菜单行留给下一份 spec。

## Testing Decisions

**好的判据。** 只看外部行为：QML 树上某行的 `text`/`checked`/`enabled`，`Action.trigger()` 之后的会话状态与写出的文件，状态行上的失败文本，`--api-json` 的形状。不看 C++ 内部有没有某个类，也不看像素。

**缝。** 复用已有的，不新增产品钩子：

- QML objectName：用 `findChild` 按 `mmdm_action_*` 找到 `Action`，读属性、调 `trigger()`。这是仓库已有的控件寻址方式。
- 控制端口 `run_script`：驱动活会话、读 `state`/`statusText`/`screenshot`，跑装饰过的命令与失败命令。
- `--api-json`：核对删掉的算子与版本号。
- data root 的 `commands` 模块：import 失败的验收用一份故意写坏的模块替换，启动后读 `commandsReady`/状态行；这是启动级验收，不是产品里的测试开关。
- `window_key`/`keymap`：键盘路径与自检的读数。

**测哪些模块。** QML 菜单行（objectName、text、checked、enabled）、后端方法（`setPanel` 等写出的会话格）、`commands` 的七个 slot（替换 Stage 1 对话框函数驱动）、`mmdm.command` 的作用域与失败文本、翻译 pass（`set_language` 后的 text/title）、keymap 的 objectName 路径、import 失败的启动行为。

**既有先例。** `key_widgets`/`window_key` 的 objectName 寻址；控制端口脚本驱动会话并读 `state`；`--api-json` 的形状判据；Stage 1 的对话框替换缝。

**不测什么。** 原生对话框的 OS chrome（Stage 1 已定）；QML 行的像素位置；keymap 自检的硬失败（它不硬失败）；插件行（不在这一批）。

## Out of Scope

- Stage 1 的七个脚本、原生对话框、`mmdm_i18n`、打包；它们先落地。
- 插件菜单行、插件生命周期、动态菜单模型、`add_menu_item`。
- 把 C++ 动作改写成 Python 命令；能力边界不是路由规则，C++ 动作留在 C++。
- 删除 `screenshot`、`time_*`、`keymap` 读数。
- 热重载 `commands` 模块或脚本；这一批重启生效。
- Linux 验证；这一批仍只 Windows。
- 修改 Qt 自己的 `qml/QtQuick/...` 文件。

## Further Notes

- 上一份 `.scratch/.closed/pyside6-stage1/spec.md` 是 Stage 1；`.scratch/.closed/pyside6-stage2/spec-draft.md` 是整条路线的可行性评估。这一份只覆盖 Stage 2，且以 Stage 1 落地为前提。
- 菜单 QML 是编进 exe 的资源，不是包里的可编辑文件；这是插件行必须走动态模型、不能靠“改一行 QML”的原因。
- `commands` 模块在 data root，用户可改；改完重启生效，控制端口与 Stage 1 脚本仍是运行时改 UI 的路。
- 删 table 会牵动 `capability_table`/`window` 的读数、keymap、结构视图右键菜单与 docs；这些都在票里分开做，避免一次改太多。

## 落地（收口）

- 九张票全部落地。主干读数：全量档 368/368、自检档 387/387、`mise run pack` 123 条 `[OK]`、0 `[FAIL]`（354 项）。
- 菜单的源只剩下 QML：32 行（File 7、Edit 4、View 19、Help 2）各有稳定 `objectName`，文字与四个标题由一次翻译 pass 写，勾选与可用性绑到后端的格，keymap 的十个组合按 `objectName` 找到同一个 `Action`。C++ 的 action table、`Landing`、`ArgFrom`、`MenuModel`、`trigger_action`、`menu_row_triggered`、`window.trigger`、`close_window` 全部消失；`MMDM_API_VERSION` 24 → 25，`--api-json` 100 条算子。
- 七条窗口命令是一个 data root 的 `commands` 对象，七个 `@Slot` 各包在 `@mmdm.command` 里、各跑 Stage 1 那条脚本；模块坏掉时窗口照常启动、七行变灰、C++ 行可用、失败写状态行与 stderr。
- 与整条路线基线 `040a86e4` 的对照：307 例 → 365 例（补 `test_115` 之后 368），基线每一例仍在且绿，58 例新增全部落在本路线新模块。`bf60f36f` 那张对照表量的是 Stage 2 的 04–08（那个提交已经包含 01–03）。
- 用户在这一批中途定了一条：`capability_table` 的菜单行删掉、为它写的一致性判据随之删除。于是产品里再没有第二份菜单清单，README 的导览改成只由 catalog 生成（`readme.walkthrough.note.*` 决定条目与顺序），打包闸里那些读清单的判据一并消失。
- 票面各自的读数、决定与已知遗留写在 `issues/*.md` 的「落地」一节；验收票报的九条发现里两条当场修掉，其余如实记录（`new_project` 不清撤销栈、redo 行只显示两个组合中的一个、同一次请求里读勾是上一次发布的、Stage 2 动了打包脚本是删清单的后果）。

- `last_answer_command` 仍由 `MainWindow::call` 维护，结构/时间/窗口的控件读数还在用；它不是 table 的一部分，不删。
