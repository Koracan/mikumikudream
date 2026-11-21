# 01: Qt Quick 进钉住的工具链，影子树空壳与七步脚本骨架

**What to build:** 新 GUI 的第一张票只做「能建、能开、能核对」。qtdeclarative 进钉住的工具链（取回配方、安装校验 stamp、打包白名单、钉白名单的判据、`mise run pack` 验收一起改），开发构建同时产出产品那份 GUI 与 `mmdm_gui_next.exe`，便携构建只产出产品那份。新 exe 起来是一个空的 `ApplicationWindow`（有标题、菜单栏与状态行占位）。测试入口加一个与 `--mmdm` 同形的参数，用来点名窗口那份 GUI。最后立起「七步交互脚本」的骨架：控制端口驱动、开窗、关窗、报退出码——这一张票只要求它跑通首尾两步。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 取回配方与安装校验都带上 qtdeclarative，校验红则 `mise run fetch_qt` 红
- [x] 打包白名单与钉它的判据跟着改，`mise run pack` 仍绿（包变大是接受的），包里仍只有一份 GUI
- [x] 开发构建产出两份 GUI，便携构建只产出产品那份
- [x] 新 exe 在真窗口与 offscreen 下都能起来、能退出，退出码 0，`--api-json` 答 JSON
- [x] 测试入口能点名用哪份 GUI（缺省仍是产品那份），窗口冷启动预算不因此翻倍
- [x] 七步交互脚本骨架能跑通「开窗 → 关窗 → 退出码 0」并把读数写进票面
- [x] 票面含「有意为之 / 框架机械工作」清单（本票覆盖移植外壳与构建那一段）

## 读数

工具链（日志 `.dsh/scratch/gui-next/round2/g01-fetch.log`，一行命令真重装了一遍）：

    MMDM_QT_FORCE=1 MMDM_QT_OUT=<主检出>/.dsh/qt mise run fetch_qt    # rc=0，aqt 86.7 s（tarball 已在盘上）
    python tools/verify_qt.py --root <主检出>/.dsh/qt/6.11.2/msvc2022_64
      [OK] ... archives=['qtbase', 'qtdeclarative'] / 57 files identical byte for byte / 2 license texts ...
    python tools/verify_qt.py --self-test
      [OK] self-test: 14/14 behaved as expected

这里是 `fetch_qt.py` 三处旧缺陷的修复之后跑的：aqtinstall 的版本问的是 venv 里的解释器（不是任务自己那个）；`--archives` 按 aqt 的接口逐个 argv 元素传；写给 stamp 的那一处用逗号分隔（与 `verify_qt.py --write-stamp` 的切法一致）。stamp 现在钉 57 个文件：3 个导入库、14 枚运行期 DLL、各 cmake 包、离屏平台插件，以及窗口 import 的 12 个 QML 模块各自的 `qmldir` 与 release 插件。

构建（日志 `g01-build.log`）：

    mise run build      # rc=0
    build/mmdm_gui.exe        7,531,520 B   产品那份（QtWidgets）
    build/mmdm_gui_next.exe   6,026,xxx B   影子树那份（QML）

便携构建目录 `build/portable-build/` 里没有 `mmdm_gui_next.exe`（只有 `mmdm.exe` / `mmdm_gui.exe` / 两个测试 exe）：`src/gui_next/CMakeLists.txt` 在 `MMDM_PORTABLE_BUILD` 下直接 return。

新 exe 的出口：

    build/mmdm_gui_next.exe --api-json   # rc=0，125,913 B，json.loads 通过；schema=mmdm.api/3、72 条算子

七步脚本（唯一实体 `.dsh/scratch/gui-next/round2/seven_steps.py`，形状 `<exe> [windows|offscreen] [--shots DIR] [--steps 1,7]`）：

    python seven_steps.py <工作树>/build/mmdm_gui_next.exe offscreen --steps 1,7 --shots .../g01-offscreen
      STEP1 open   1.27 s  pid=793000 port=6218 protocol=mmdm.control/8 address=127.0.0.1 data_root=<临时目录>
      STEP7 close  1.95 s  0
      EXITCODE: 0 (0x0)
    python seven_steps.py <工作树>/build/mmdm_gui_next.exe windows --steps 1,7 --shots .../g01-windows
      STEP1 open   1.52 s  pid=634708 port=6223 protocol=mmdm.control/8 address=127.0.0.1 data_root=<临时目录>
      STEP7 close  1.13 s  0
      EXITCODE: 0 (0x0)

windows 那一趟自己先钻进 `with_window_lock.py`（同一时刻只有一扇真窗口）；关窗先问控制端口的 `close_window` 算子（票 08 之后才有），没有就退到窗口消息：真窗口 `WM_CLOSE` 到该 pid 的顶层窗口，offscreen 没有原生窗口，发 `WM_QUIT` 到该 pid 的线程让 Qt 自己的事件循环从 exec 返回。全程不移动指针、不合成点击。

快档（日志 `g01-fast.log`）：

    mise run test --tier fast
      [RESULT] passed 92, failed 0, errored 0, skipped 0, unknown 0

打包（日志 `g01-pack.log`）：

    mise run pack      # rc=0
      [OK] the zip is built: build/dist/MikuMikuDream-0.1.0-win64-portable.zip
      [INFO] 261 entries, 37,855,801 bytes, sha256=2ec0d3e02b114ca7c573ecbf2a004e3f66e52faef09d97024c4d068bdcd3a3b7

包里只有一份 GUI：`MikuMikuDream.exe`（另外三枚 `.exe` 是命令行 `mmdm.exe` 与内嵌 CPython 的 `python/python.exe`、`python/pythonw.exe`，都不是第二份 GUI）。manifest 的 qt 一节：archives `['qtbase','qtdeclarative']`，白名单 198 条（27 条运行库 / 插件 + 171 条 `qml/...`）。

## 打包带 Quick 的决定与它的代价

包里带 Quick/QuickTemplates2/QuickControls2 那一族 DLL 与 `qml/` 目录（12 个模块整份收，debug 变体不收），理由不是「以后要用」：

- 收尾票是纯改名、零逻辑，包里装什么必须在它之前就位；钉住的 Qt 现在就是 qtbase+qtdeclarative，白名单判据判的是「这一份 Qt 给了什么、包里放了什么」，两者要逐条对得上。
- 「箱子里没有死重」按「包里只能有一份 GUI」成立：Quick 的 DLL 与 `qml/` 是这一份 Qt 的一部分，不是第二份 GUI。

代价写在判据里：`windeployqt` 只对链了 Quick 的程序列那一族，而包里那个入口是 QWidget 那扇窗，所以 Quick 的 DLL 与整个 `qml/` 在 `QT_EXTRA` 里各有一条写清的理由（判据按目录形态认前缀），交叉核对对它们是单边的；「这一份安装确实有这些模块」那一半由 `tools/verify_qt.py` 的 pin 逐一钉住（每个模块的 `qmldir` 与插件 DLL）。

包内布局的实测（把刚构建的 `mmdm_gui_next.exe` 拷进暂存树根，PATH 只留 `C:\Windows\system32;C:\Windows`、不带任何 `MMDM_*`、cwd 在包外）：

    config/control-port.json: {"address":"127.0.0.1","port":7513,"protocol":"mmdm.control/8",...}
    [PORT] listening=1 ... file=<临时数据根>/config/control-port.json
    exit 0

它从包里那几枚 Qt DLL 与 `<包根>/qml` 解析到了 `import QtQuick.Controls` 与 Fusion 样式（QML 的 import 走的是 Qt 自己的模块目录，缺失时会在加载那一刻失败，而不是画错）。一条读数：Qt 报 `QFontDatabase: Cannot find font directory <包根>/lib/fonts`，包内没有 `lib/fonts`，Windows 上用系统字体；这一条留给票 02 的观感验收看。

## 测试入口 `--mmdm_gui`

- `tests/run_all.py --mmdm_gui <exe>`，缺省 `build/mmdm_gui.exe`（产品那份）；`mise run test --mmdm_gui ...` 原样透传。
- 只重定向 `tests/window_ledger.py` 的 `WINDOW_COLD_START_BUDGETS` 里登记的那些模块：块的 env 里给它们 `MMDM_GUI_EXE`（那已是 `tests/gui_shell_support.py` 的现成缝），其余模块仍测 `--mmdm` 那一份。缺省路径不在盘上时不设，机器没有 Qt 构建时那些模块照旧响亮 skip。
- 冷启动预算不翻倍：计数器按可执行文件名认，`mmdm_gui_next.exe` 不在 `WINDOW_BINARY_NAMES` 里，所以它起的窗口一个都不计（预算没翻倍，也还没有人看着它；等它变成产品那份时再把名字加进去）。
- 重定向的现场：`test_50_the_range_shrinks_and_the_cursor_stays` 对着产品那份是绿的（快档 92/92 里就有它），加上 `--mmdm_gui build/mmdm_gui_next.exe` 之后窗口那一臂收到的是新 exe 自己那句 `this front end has no session to run a request on`（空壳还没有会话），即环境变量真的到了那一块。

## 有意为之 / 框架的机械工作

本票覆盖移植外壳与构建那一段。

有意为之（产品语义，必须在）：

- QML 源编进 exe 自己的 Qt 资源（`qt_add_resources`，`:/qml/Main.qml`），不依赖盘上的路径；Qt 自己的模块仍从 `<Qt 根>/qml` 解析。实测注意：Qt 6.11 的版本无关命令 `qt_add_resources` 读的变量由 `find_package` 在**它所在的那个目录作用域**里设；`cmake/mmdm_qt.cmake` 在函数里 `find_package`，所以 `src/gui_next/CMakeLists.txt` 自己再 `find_package(Qt6 ...)` 一次，否则资源会静默地一个都不加。
- 壳：一个 `ApplicationWindow`（标题、菜单栏、状态行占位），`QQuickStyle::setStyle("Fusion")`，缺省 1280x800；根对象与菜单栏 / 状态行的 `objectName` 按第二轮脊梁约定取 `mmdm_main_window` / `mmdm_menubar` / `mmdm_statusbar`，票 02 接管时不用改名。
- 出口是**一份**：`--api-json` 用 `host/api_document` 那一份 writer；`main()` 第一句装算子表（算子层各 family + 渲染器表 + 贴图解码器），所以现在答的是 72 条真实算子，缺的是界面层那 42 条（票 02 起逐票补）。
- 控制端口照旧：同一个 `host::ControlPort` 与同一份 declaration；`--port N` / `--port 0` / `--no-port`、`<数据根>/config/control-port.json`（address / port / protocol / pid / authentication / limits）、启动那一行 `[PORT]`、`config/control-port` 的 off 偏好开关，都是同一套形状。这个票窗口后面还没有会话，所以一条请求会得到端口自己那句拒绝（`run_the_code_request` 的 no-session 分支），不是第二份实现。
- 取回与校验：archives 是 `qtbase,qtdeclarative`；`REQUIRED_FILES` 是运行期导入链（dumpbin 在 pin 的那份安装上逐枚量过）+ 每个 QML 模块的签名（`qmldir` 与 release 插件）；版本仍由安装目录自己的 `ConfigVersion.cmake` 独立回答。
- 构建分工：开发构建 `src/gui` 与 `src/gui_next` 两个 target；便携构建只要产品那份；符号仍在 `mmdm::gui`，带 next 的只有链接目标与产物名。
- 打包：运行库白名单 + QML 模块目录 + 一条写清理由的 `QT_EXTRA`；`qmltooling/` 进禁收目录；包内 Qt 文件与 `manifest.json` 的 qt 一节是同一份白名单。

框架的机械工作（不复刻，理由）：

- QWidget 的布局协商、`QMainWindow` / dock 的几何谈判、手工脏区：QML 的 `ApplicationWindow` 与 Quick Controls 自己负责，新树不写第二份。
- 旧树那 25 个自绘控件类：本票一个都不搬；新树以后只用 Quick Controls 的控件。
- 旧窗口算子的实现（`interface_window/structure/time/viewport`）：本票只落成空注册（函数在、一条算子都不加），各自的票再填；控制端口那条 `run_script` 因此暂时拿不到会话。
- 逐文件手工部署清单：仍然由 `windeployqt` 交叉核对 + 白名单说话，没有第二份「要拷哪些 DLL」的名单。

## 留给下一票的

- 控制端口关窗（`close_window` 算子，票 08）：本票的七步脚本已经先问它，没有就退窗口消息，所以票 08 接上之后脚本不用改。
- 界面层那 42 条算子：四张空注册各归票 02/04/05/08。
- 七步脚本的中间五步现在是 `skipped`（`steps.json` 里带理由），各票往 `bodies` 里填自己的步骤。
- `QFontDatabase` 那条 `lib/fonts` 读数：包内不带 Qt 的字体目录，用系统字体；观感验收时看它。
