# Spec：引入 PySide6，用 Python 写界面、改界面、做插件

Status: draft（可行性评估与技术路线；本文没有实现任何产品改动）

## 问题

目标有三条：

1. control port 上跑的 Python 脚本能在运行时改这个窗口（给人用，也给判据用）。
2. 插件是 Python 程序：PySide6 管 Qt，`mmdm` 管会话。
3. `mmdm_gui` 自己的界面有相当一部分由 Python 写。

现在这三条一条都不成立：Python 已经嵌在窗口里（`src/host/python_host.cpp`），但它只有 `mmdm.invoke_operator` 一个出口，够不到任何 Qt 对象；窗口的控件全部由 QML（2014 行）与 C++ 后端（约 12000 行）写死；"插件"这个词在词汇表里还是 `内置脚本` 的 avoid 项。

## 结论

可行。最危险的一环——PySide6 与宿主 Qt 在同一个进程里共用一套 Qt——已经在真机上跑通，不是纸面推演：

- 在 `mmdm_gui.exe` 的嵌入 CPython 3.14.7 里 `import PySide6` 成功，`QLibraryInfo` 指向宿主那份 Qt 6.11.2，不是 PySide6 自带的副本。
- control port 上的一段脚本拿到了活窗口的 `QQmlApplicationEngine`，编译了一段 QML，把结果挂进正在显示的 Scene，并用 `QTimer` 在脚本返回之后把它改成绿色；前后两张截图都取自窗口本身。
- 同一个进程里，Python 定义的 `QObject` 作为 context property 交给 QML，QML 能调它的 slot。
- Python 能定义 `QQuickPaintedItem` 子类并画进 Scene；也能用 `qmlRegisterType` 把 Python 类注册成 QML 类型，再让 QML 的 `import` 用上它（红条与蓝条在截图里都在）。

路线里**不引入 QtWidgets**。PySide6 的 Qt 支持本来就包含 QtQml/QtQuick；这个窗口的外壳已经是 QML，插件的界面也由 QML 承载，Python 写的是 QML 组件、backend `QObject` 与自定义 Quick item。QtWidgets 只在"要一个 Python 写的传统控件面板"时才需要，而那等于另一次外壳决定，不在这次射程里。

推荐路线：外壳继续用 QML，不动 2014 行 QML 与 C++ 投影；插件由「QML 组件 + Python backend」组成，必要时用 `qmlRegisterType` 引入 Python 写的 QML 类型。短期链路 = 启动时加载一个插件、control port 能挂载/卸载面板、插件回调里能调算子。

## 已实测的事实

| 事实 | 读数 | 影响 |
| --- | --- | --- |
| PySide6 版本 | 6.11.2（`cp310-abi3`，Requires-Python `>=3.10,<3.15`） | 与钉死的 Qt 6.11.2 同版本；CPython 3.14 在范围内 |
| 同进程共用 Qt | `qVersion()=6.11.2`，`QLibraryInfo` 的 lib/qml/plugins 全是 `.dsh/qt/6.11.2` | 宿主先加载 Qt，PySide6 的 `.pyd` 按名字复用它（两份都在盘上；剪掉 PySide6 副本的那一版未实测） |
| 两份 Qt 的字节 | 宿主与 PySide6 的 `Qt6Core/Gui/Widgets/Qml/Quick` 哈希都不同 | 同版本、同 `QLibraryInfo.build()`（仅 Python 版本后缀不同），不是同一份文件 |
| 引擎可达 | `QQmlEngine.contextForObject(root.contentItem()).engine()` 得到宿主的 `QQmlApplicationEngine` | 不需要 C++ 改动就能在运行时编译 QML |
| 动态挂载 | `QQmlComponent(engine).setData(...)` + `setParentItem` 后，注入的红色矩形出现在截图里 | 目标 1 的核心动作成立 |
| 脚本返回后仍能改 | `QTimer.singleShot(400, ...)` 把矩形改成绿色，第二张截图是绿的 | Qt 事件循环在脚本返回后照常调 Python |
| QML 调 Python | 作为 context property 的 Python `QObject`，其 `@Slot` 被 QML 的 `Component.onCompleted` 调用 | 目标 2 的 Python→QML 方向成立 |
| Python 定义 QML 类型 | `qmlRegisterType(TypedBar, "MmdmProbe", 1, 0, "TypedBar")` 后，`import MmdmProbe 1.0` 的 QML 建出了这个 Python 类 | 插件能给 QML 添新元素，不只是塞字符串 |
| Python 自绘 | `QQuickPaintedItem` 子类的 `paint()` 在截图里画出红条；`PySide6.QtQuick` 也暴露 `QSGNode`/`QSGGeometryNode` | 需要自绘的面板/叠加层可以不写 C++ |
| 绘制线程 | 离屏平台上 `paint()` 在 GUI 线程（main=239228 paint=239228） | 真实窗口可能走 threaded render loop，`paint()` 可能落在渲染线程：把它当纯绘制，别在里边调算子 |
| 回调里的算子 | `QTimer` 回调里 `mmdm.invoke_operator('state')` 抛 `ContextRefusedError`（"no script is running"） | 插件回调要一个作用域，这是当前最大的 API 缺口 |
| 退出顺序 | Python `QObject` 挂在 QML 上、注入一个 item、再 `close_window`，进程 rc=0 | 这个最小场景的 `Py_FinalizeEx` 是干净的 |
| 导入成本 | `import PySide6` 约 0.34 s（含 QtWidgets 的那次） | 启动时预导入一次，别放在每次请求里 |
| 体积 | PySide6-Essentials 解包 207 MB：`.pyd` 25 MB、Qt DLL 100 MB、qml 23 MB、plugins 9.6 MB、shiboken 3.2 MB | 剪掉与宿主重复的 Qt DLL/QML 后约 30–40 MB |
| embeddable 运行时 | 官方 3.14.6 embed 加 `Lib\site-packages` 到 `._pth`，再放 PySide6，独立进程能导入；`mmdm_gui` 指向它也能导入并与宿主 Qt 共用 | 便携包可以走 `python/Lib/site-packages` |
| CLI 进程 | `mmdm.exe`（不链 Qt）里 `import PySide6` 也成功，`QLibraryInfo` 指向 PySide6 自带的 Qt | 如果剪掉 PySide6 的 Qt 副本，CLI 里这条导入会失败（可以接受，见待决策） |

实测环境：Windows 11、`build/mmdm_gui.exe`（开发版）、offscreen 平台、mise 的 CPython 3.14.7。Linux 没有测。

QtWidgets 也单独测过一次：`QGuiApplication` 下创建 `QWidget` 直接 abort，把宿主换成 `QApplication` 并链 `Qt6::Widgets` 后能 show。这条只回答"将来真要 QtWidgets 要付什么"，不是这次路线的一部分。

## 本仓的约束

- ADR 0020：窗口是会话的投影，发布只对变了的格子发通知。插件如果任意改内建面板的控件，就是第二个来源。插件面板必须是叶子视图：自己读写会话只经算子，自己的局部状态自己持有；不参与内建投影的发布。
- ADR 0027 / PHILOSOPHY：会话只有一条进路，界面与脚本手里没有会话。插件拿会话也只能 `mmdm.invoke_operator`；新的 API 不许把 `SessionHost` 交给 Python。
- ADR 0006：Python 不是第三层，是各层的出口。PySide6 只许出现在界面层的出口（`mmdm_gui`），CLI 与算子层不链、不导入。
- 词汇表把「插件」列为 `内置脚本` 的 avoid 项。引入插件就是引入一个新概念：它和内置脚本的区别（有 UI、有生命周期、有启用开关）要进 `docs/glossary/interface.md`，并有一条 ADR。
- 唯一的对外承诺是算子表的 Visible 部分（`mmdm.api/21`）。插件 API 是不是第二份承诺，要先拍板；如果是，它得有自己的版本号。
- 便携包现在故意不装 site-packages（`tools/python_embed.py` 的 `STDLIB_DROPPED`），`._pth` 只认两行。装 PySide6 是改这条政策，不是加一个文件。
- 第三方清单是逐文件、带 sha256 的白名单（`docs/glossary/format-distribution.md`）。PySide6 与它自带的 Qt 副本要么逐文件进清单，要么剪掉。

## 方案

### 不采用的几条

- **QtWidgets 面板**：PySide6 能写，但把 QWidget 放进 Quick 场景没有公共 API；要么另开顶层窗口（不属于这个窗口的界面），要么把外壳改成 `QMainWindow`（重写 2014 行 QML 与整套投影）。这次不做；将来真有复杂表格/树的需求，再单独评估外壳。
- **插件跑在另一个进程里**：Python 进程用 PySide6 开自己的窗，经 control port 与宿主说话。彻底绕开 Qt-in-Qt，但改不了宿主的界面，目标 1 与 3 都不成立。
- **只用 QML、不引入 PySide6**：加一条"从字符串加载 QML"的算子就够了，判据也能改界面。但插件写不了 Qt 对象、注册不了 QML 类型、也自绘不了，目标 2 不成立。
- **整份 PySide6 原样进包**：能用，但包里多一份 100 MB 的 Qt，且进程里有两份同版本不同字节的 Qt 模块。只作为第一版的懒办法，不作为终点。

### 推荐形状

**插件是什么。** 一个目录，里面是普通 Python 包，暴露 `register(api)`；`api` 提供窗口/引擎句柄、挂载点、会话调用与作用域。插件贡献界面的方式有三种，按需要选：

1. QML 组件 + Python backend。组件是内联字符串或随包的 `.qml` 文件；backend 是带 `Property`/`Slot`/`Signal` 的 `QObject`。这是面板的默认写法。
2. Python 定义的 QML 类型。用 `qmlRegisterType` 把 Python 类注册进一个命名空间，QML 里 `import` 之后像普通类型一样用；适合可复用的控件或带逻辑的 item。
3. 自绘 item。`QQuickPaintedItem` 用 `QPainter` 画，或者 `QQuickItem` + `QSG*` 直接进 scene graph；适合波形、曲线、叠加层这类 QML 组合不划算的东西。

**挂载点。** 外壳给几个具名槽（先复用现有 dock：`help`、`console`，或加一个空的 `plugin` 面板）。槽是 QML 里一个 `Item`，由 `backend.register_named` 登记；Python 按名字找到它，把组件 `setParentItem` 进去并锚满。卸载 = 删组件、清 context。

**句柄。** 第一版用已经验证的发现方式：`QGuiApplication.topLevelWindows()` 里 `objectName == "mmdm_main_window"` 的那个 `QQuickWindow`，`QQmlEngine.contextForObject(contentItem).engine()`。context wrapper 必须活到组件销毁：把它交给临时变量会在下一次分配时让 engine wrapper 变成 "already deleted"（实测踩过）。把 wrapper 缓存在一个模块级对象里，窗口关闭时失效。

第二版再换成宿主发布的显式句柄：C++ 把 `QQmlEngine*`/`QQuickWindow*` 的地址作为 `quintptr` 放进 context property，Python 用 `shiboken6.wrapInstance` 包回来（实测返回的是同一个 wrapper）；这样不再依赖 QML 内部的 creation context。

**作用域。** 这是必须补的一小块 C++：插件回调（QTimer、按钮、QML 信号）不在任何 `ScriptScope` 里，`invoke_operator` 现在会拒绝。做法是给 `mmdm` 加一个 `scope()` 上下文管理器（一个 `PyType`，构造时 `OperatorDoor::ScriptScope` + 宿主会话，析构时关闭），Python 侧的插件装饰器自动套上。语义：一次回调 = 一个最外层作用域，收尾压一次 checkpoint；回调里再嵌套调用不会再开一层。不许让 `mmdm` 在没有作用域时去"猜"一个会话。

**生命周期。** 窗口 `load_scene()` 之后、`app.exec()` 之前初始化解释器并加载插件（失败只打印一行并跳过，不能挡住窗口）。关窗顺序：插件 `unload` → QML 组件/context 释放 → 引擎销毁 → 解释器 `Py_FinalizeEx`。插件自绘的 item 在渲染线程上的回调不能碰会话；数据在 GUI 线程上快照好再交给绘制。

**打包。** 钉 `PySide6-Essentials==6.11.2` + `shiboken6==6.11.2`，校验脚本与 `verify_qt.py` 并列（版本必须等于 Qt 的 pin，ABI 必须是 abi3，wheel 的 sha256 进清单）。随包时剪掉与宿主重复的 `Qt6*.dll`、`qml/`、`plugins/`，只留 `.pyd` 与 `shiboken6`（这一版没有实测：阶段 1 的第一件事就是剪一份出来跑通，跑不通就退回整份 wheel）；`._pth` 加一行 `Lib\site-packages`（或单独的 `python/plugins`），`python_embed.py` 的 dropped 策略与 `check_stdlib_layout` 一起改。许可：PySide6 是 LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only，与 Qt 同一族；`THIRD_PARTY_NOTICES` 加一节，`licenses/` 的 LGPL 正文可复用，但要写明是 Qt for Python。

### 三条目标各自的落点

1. **control port 改界面**：已经成立（挂载 QML、改属性、截图、定时器）。产品化只差"稳定的 `mmdm.ui` 助手模块"与"插件目录在 `sys.path` 上"（现在只有 `run_file` 会把脚本目录插进 `sys.path`，`run_fresh` 不会）。
2. **插件**：PySide6 管 Qt、`mmdm` 管会话的形状成立；缺口是作用域、生命周期、稳定句柄与打包。
3. **内建界面部分用 Python 写**：在 QML-first 下成立，指的是"面板的 QML 组件、backend 与自定义 item 由 Python 提供"。

## 技术路线

**阶段 0（已完成，不产生产品改动）**：本文所有实测。脚本留在 `.dsh/pyside6-spike/`（被 `.gitignore` 挡住）。

**阶段 1：链路产品化，先不动任何内建面板。**

- `cmake`/`mise`：钉 PySide6 版本并校验；开发机上把 wheel 装进 mise 的 CPython 前缀，或用 `$MMDM_PYSIDE_DIR` 指过去。
- `tools/verify_pyside.py`：版本 == `verify_qt.QT_VERSION`、`abi3`、wheel 哈希；configure 期红，和 Python pin 同一个风格。
- 宿主：`MainWindow` 在 `load_scene()` 后初始化解释器，把 `python_plugins` 目录加进 `sys.path`，加载启用列表里的插件；关窗时反序收掉。不需要改 `QGuiApplication`。
- `mmdm`：加 `scope()` 与 `window_handle`/`engine_handle`（先走 `contextForObject`，或直接给地址）；`--api-json` 的 `python_module.entries` 补上新增的名字。
- Python 侧：随包的 `mmdm_ui.py`（挂载/卸载/槽/作用域装饰器）+ 一个示例插件；目录与 `python_scripts` 一样由 CMake 拷到 exe 旁。
- 文档：词汇表加"插件"与"插件面板"；ADR 记"PySide6 只在界面层的出口"与"插件回调 = 一个作用域"。

**阶段 2：迁一个最薄的面板。**

候选是 Help（`HelpPanel.qml` 27 行，数据只有 `backend.helpText`，没有交互）。做成一个 Python 插件：backend 暴露 `helpText` 属性，QML 组件从 Python 模块里取；或者反过来，把 Help 的 QML 文件搬进插件目录。验收：帮助面板的内容与现在逐字一致，`help` 算子与 `--api-json` 不变，截图对得上。

**阶段 3：迁一个带状态与交互的面板。**

Console（72 行 QML + `ConsolePanel` 后端）或 Properties（210 行 + 模型）。这一阶段才真正回答"插件面板怎么知道会话变了"：要么给插件一条"会话变更"回调（宿主在发布后调用），要么让插件自己按算子轮询。前者要新增 C++ 调用点，后者会浪费一拍；这是阶段 3 的设计题。

**阶段 4（只在需要时）：自绘与复杂控件。**

如果出现 QML 组合写不好的面板（波形、曲线、大表格），先试 `QQuickPaintedItem`，再试 `QSG*`；仍然不够，才回到"要不要 QtWidgets/换外壳"那张桌子，并且那时才需要把宿主换成 `QApplication`。

## 风险

| 风险 | 现状 | 应对 |
| --- | --- | --- |
| 版本锁死 | Qt 6.11.2 ↔ PySide6 6.11.2 必须同版本；Qt 换 patch 时 PySide6 可能还没发 | 两个 pin 一起升；缺 PySide6 时窗口照开、插件响亮跳过 |
| 两份 Qt | 同版本、同 build 串，不同字节；私有 ABI 的风险在 `Qt6::GuiPrivate`（RHI） | 让一份 Qt 权威：包里剪掉 PySide6 的 Qt；升级时跑一遍 QML、RHI 视口、截图、自绘 item 的冒烟 |
| wrapper 所有权 | `contextForObject` 的临时 context 会让 engine wrapper 失效 | wrapper 缓存到模块级；关窗顺序写死并测 |
| 回调无作用域 | 实测 `ContextRefusedError` | 阶段 1 的 `scope()`；插件 API 默认套上 |
| 绘制线程 | 离屏上 `paint()` 在 GUI 线程；真实窗口的 threaded loop 可能换线程 | `paint()` 只读快照、不调算子；需要会话数据时在 GUI 线程准备好 |
| 卡界面 | 所有 Python UI 在 GUI 线程；慢插件冻住窗口 | 文档写清；control port 的 `kill` 只对解释器循环有效，卡在 C++ 里的不响应 |
| 体积 | 原样 207 MB；剪后约 30–40 MB | 逐文件白名单；与 `verify_qt` 同一套哈希纪律 |
| 许可 | PySide6 与它自带的 Qt 都是 LGPL/GPL 三选一 | 加 `THIRD_PARTY_NOTICES` 一节；包里附 LGPL 正文与源码获取途径 |
| 便携布局 | 现在明确不装 site-packages | 改 `python_embed.py` 与 `pack_portable.py`；在脱掉 Qt/Python 的机器上验一遍 |
| Linux | 没测；PySide6 是 manylinux_2_34，宿主 Qt 是 linux_gcc_64 + ICU 73 | 单独一次 spike；先确认 QPA 插件、QML 模块、RHI 后端 |
| 术语与承诺 | "插件"是 avoid 词；插件 API 可能是第二份对外承诺 | 词汇表 + ADR；API 版本号先不并进 `mmdm.api` |
| 判据依赖 wheel | 用 PySide6 写判据，CI 就得有这份 wheel，且必须是宿主那套 Qt | 判据只在 GUI 进程里用；不在 `mmdm.exe` 里导入 PySide6 |

## 待决策

1. 插件贡献 UI 的默认写法：QML 组件 + backend（推荐）、Python 定义的 QML 类型、还是自绘 item？三者可以并存，问的是文档与示例先教哪一种。
2. 插件 API 算不算对外承诺？进 `mmdm.api` 的版本号，还是另起一个 `mmdm.ui/<n>`？
3. 插件从哪里加载：数据根的 `plugins/`（用户可改、跟着工程走）还是 exe 旁的 `python_plugins/`（随包、只读）？两者的信任级别不同。
4. PySide6 随包是整份 wheel（省事、多 100 MB）还是剪掉 Qt 副本（干净、要求宿主 Qt 覆盖用到的模块）？
5. CLI（`mmdm.exe`）里允许 `import PySide6` 吗？允许 = 插件脚本能在无窗口的跑里开自己的 Qt 窗；不允许 = 剪掉 Qt 副本后自然失败，但失败要有一句人话。

## 验收

链路跑通的读数，按现在的实测形状：

- control port 发一段脚本：导入 PySide6、找到活窗口、`QQmlComponent` 挂一个带文字的矩形、调 `screenshot` 算子；截图里出现那段文字（同一份可执行文件，前后两张图）。
- 脚本返回后 `QTimer` 把颜色改掉，第二张截图是改后的颜色。
- 脚本创建 Python `QObject` 作 context property，QML 的 `Component.onCompleted` 调到它的 slot。
- `qmlRegisterType` 注册的 Python 类型能被 QML 的 `import` 建出来，`QQuickPaintedItem` 子类画的条出现在截图里。
- 插件回调里 `mmdm.invoke_operator('state')` 返回 `ok`（阶段 1 的 `scope()` 之后）。
- 关窗后进程 rc=0；插件开过窗口的那一版也 rc=0。
- 便携包在剥掉 PATH 上 Qt 与 Python、清空 `MMDM_*` 的机器上打开窗口、加载同一个插件、截出同一张图。
