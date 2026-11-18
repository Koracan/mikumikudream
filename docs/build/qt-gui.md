# Qt GUI：配置、构建、运行、校验

本文件只讲环境与构建：装 Qt / 设 `MMDM_QT_ROOT` / 编译 / 跑起来与自检 / 校验这个构建 / 打包入口。
「实现长什么样」的唯一可靠标准是代码（`src/`）；「现在的判据是什么」读 `tests/`；指导思想在 `docs/adr/`。

## 版本 pin

| 项 | 值 | 唯一来源 |
|---|---|---|
| Qt | 6.11.2（arch：Windows `win64_msvc2022_64`、Linux `linux_gcc_64`；archives：Windows {qtbase, qtdeclarative}，Linux 多一份 icu —— 那一份 Qt 链的是 ICU 73，发行版给的是更高的 soname。Core / Gui / Widgets 来自 qtbase，Qml / Quick / Quick Controls 与其 qml/ 模块来自 qtdeclarative） | `mise run fetch_qt`（装）＋ `tools/verify_qt.py`（收） |
| 安装位置 | `<repo>/.dsh/qt/6.11.2/msvc2022_64`（Windows）或 `.../gcc_64`（Linux），`.dsh` 已 gitignore | `mise run fetch_qt` |
| 安装器 | aqtinstall commit `7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4`（= `3.3.1.dev79`），GitHub 归档 tarball 的 sha256 `aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57` | `mise run fetch_qt`（装）＋ `verify_qt.py`（只收这个） |
| 运行时库 | Windows 上 /MD（`MultiThreadedDLL`），Debug 配置同样成立；Linux 没有这一层 | `cmake/mmdm_common.cmake` 的 `mmdm_assert_md_runtime_library()` |
| 许可正文 | `licenses/Qt-LGPL-3.0.txt`、`licenses/Qt-GPL-3.0.txt` 两份全文按 sha256 钉死 | `tools/verify_qt.py`（构建时校验，改一个字就红） |
| 逐文件清单 | pin 列的每个必需文件 + sha256，记在安装目录的 `mmdm_qt_stamp.json` | `tools/verify_qt.py` |

## 装 Qt

```sh
    mise run fetch_qt      # 首装约 200 MB：17 MB 安装器 + Qt 的 qtbase 与 qtdeclarative（几分钟）
    export MMDM_QT_FORCE=1                # 已装且通过校验时的重装开关
```

* 已装且通过校验则打印 `[INFO] … already installed and verified` 且 rc=0；任何一步失败都不写 `mmdm_qt_stamp.json`。
* 装到别处：`export MMDM_QT_OUT=<目录>`（默认 `<repo>/.dsh/qt`）；换解释器前缀：`export MMDM_PYTHON_ROOT=<前缀>`（同一个 MMDM_PYTHON_ROOT 构建入口也在用）。

* 脚本自己钉死 `--arch` / `--archives` / `--index-url` 与 tarball 的 sha256；失败时按 rc 点名（缺 python / venv / pip / aqt / 安装 / 校验 / 下载 / 哈希…），照那行 `[FAIL]` 修。
* Linux 上 Qt 的二进制不带你机器上的每一枚依赖：平台插件（`libqxcb.so`）与 Qt 库要发行版提供的 `libglib2.0-0`、`libfontconfig1`、`libfreetype6`、`libxkbcommon-x11-0`、`libxcb-cursor0` 与其余 `libxcb-*`。缺哪一枚，`mise run fetch_qt` 在装完后用 `ldd` 点名（`[FAIL] a platform plugin cannot load its shared libraries: …`）；那一行修掉窗口才起得来。

## 构建

```sh
    export MMDM_QT_ROOT=<repo>/.dsh/qt/6.11.2/msvc2022_64     # Linux 上是 .../gcc_64
    export MMDM_QT_AUTO=1                 # 没显式给 MMDM_QT_ROOT 时自找（工作树里没有 .dsh，Qt 只有主检出那一份）
    mise run build         # 透传成 -DMMDM_QT_ROOT；产出 build/mmdm_gui.exe（QML 场景编在它自己的 Qt 资源里）
    mise run test          # mise run build + 快档（tests/run_all.py --tier fast，默认）
    mise run test --tier full   # 发布 / 收尾：开发版 + 便携版两份构建 + 全量档（重）
    mise run test --tier self-test   # 改测试机器时：只跑判测试机器的那批（只建开发版）
    mise run test --no-build     # 我自己建好了：一份都不建，在盘上那份上测（守卫照旧生效）
```

* `MMDM_QT_ROOT` 未设或空串则 GUI 整体跳过、退出码 0：`[INFO] 跳过 GUI：未设置 MMDM_QT_ROOT（缺的是钉死的 Qt 6.11.2 与它的 arch…）`，随后 `[OK] …mmdm.exe`。没有 GUI 的构建是合法的，不是失败。
* 指向不存在的目录则 configure 红；指向存在但校验不过的目录则 configure 红（逐条 `[FAIL]`）。两种情况都不退化成「跳过 GUI」：路径写错必须当场看得见。
* `MMDM_QT_AUTO=1` 表示未显式给 `MMDM_QT_ROOT` 时按 `.dsh` 的候选顺序自找（`tools/verify_qt.py --print-auto-root`：主检出的 `.dsh/qt/6.11.2/<arch>` 是第一自动候选），找到就打印 `[INFO] MMDM_QT_AUTO=1: Qt found automatically = …` 再照常 configure；一个候选都没有则打印找过的候选、按「这次没有 GUI」继续（rc=0，不是失败）。显式给的 `MMDM_QT_ROOT` 永远优先，`MMDM_GUI_OFF=1` 仍然表示这次就是要没有 GUI。
* 通过校验时 configure 打印 `[OK] Qt 校验通过：…` 再 `find_package(Qt6 COMPONENTS Core Gui Widgets Quick Qml QuickControls2)`；Debug 配置同样成立。
* 开发构建与便携构建建的是同一扇窗 `build/mmdm_gui.exe`；包内因此只有一份 GUI。
* `build/mmdm_gui.exe` 受陈旧守卫管（`tests/run_all.py`）：改过源码要先 `mise run build` 再跑测试，否则 rc=2。
* 档是用例集合的属性：不进快档的模块不被收集（不是 skip），汇总会报「未跑 M 条 + 怎么跑到」。发布与收尾必须显式跑一次全量档并把结果文件路径写下；自检族不在 full 里，所以「跑一切」= `--tier full` 与 `--tier self-test` 两条命令连跑。

## `src/gpu_render/`：一组源文件，不是一个 target

视口里画像素的那一半住在这里：`gpu_frame`、`render_core`、`texture_table`、`viewport_rhi`，加上回答注入缝的 `interface_layer_renderers.cpp`（无界面那一版交的是空表，见 `src/cli/interface_layer_renderers.cpp`）。它们按显式清单编进链接窗口的 target（`src/gui/CMakeLists.txt` 那一份）：那里的 `file(GLOB ...)` 只认本层，子文件夹里的源文件不登记就静默不编译，所以新文件要手动加进那份清单。

文件夹不是 target。它没有自己的库目标，也没有声明 `Qt6::Gui` 的静态库（那会让「全树只有一个 target 链接工具链」变假）。它与 `src/cpu_render/` 刻意不对称：后者是一个不链 Qt 的静态库，前者只是一组源文件。

依赖方向只有一条：`src/gui` 可以 include `gpu_render`，反过来不行——渲染器不知道控件那一层。要换后端时，渲染器只说自己的 `RhiBackend`，`QQuickRhiItem` 那一侧由 `src/gui/viewport.cpp` 翻译。

## 跑 GUI 与自检

```sh
    export PATH=<repo>/.dsh/qt/6.11.2/msvc2022_64/bin:PATH   # Windows：Qt 的 DLL 从这里来（Linux 不需要：构建树 RPATH 已指向 Qt 的 lib）
    build/mmdm_gui(.exe) --version       # 这一份构建的版本串（不建窗口）
    build/mmdm_gui(.exe) --api-json      # 算子表、退出码与 schema 串，JSON（不建窗口）
    build/mmdm_gui(.exe)                 # 不带参数 = **产品窗口**（真窗口；菜单就是真的）
```

窗口能做什么、做成什么样，都由算子回答：`build/mmdm_gui.exe python -` 从标准输入读一段脚本，脚本里按名字调
（`render_frame` 把这一帧画成 PNG，`screenshot` 抓整窗，`beat_viewport` 走一拍，`capability_table` 报控件与菜单）。
命令行只有 `--help` / `--version` / `--api-json` / `python` / `--port` / `--no-port` 六件，没有别的入口。

* 平台：`python` 那一入口在 `QT_QPA_PLATFORM` 为空时进程自己设 `offscreen`（无头）；产品窗口不带参数跑，用的是机器那个会话的平台插件（Windows 是 `windows`，Linux 是 `xcb`）；但那个平台上没有显示时（`$DISPLAY` 与 `$WAYLAND_DISPLAY` 都没有）它落到 `offscreen`，因为 Qt 自己对"没有显示"的回答是中止，而无头的会话仍然是会话。要显式点名就 `export QT_QPA_PLATFORM=xcb`（或 `offscreen`）。
* Windows 的 SDK 布局下只依赖 `<Qt>/bin` 里的那几枚 DLL（动态链接）：把 `<Qt>/bin` 放进 `PATH` 即可。Linux 上 `libQt6*.so.6` 由构建树与安装树的 RPATH 找到，`plugins/` 与 `qml/` 由 Qt 按安装根解析，不用额外设置。
* `build/mmdm_gui.exe` 的 QML 源编在 exe 自己的 Qt 资源里（`src/gui/qml/`），Qt 自己的模块（`QtQuick`、`QtQuick.Controls` 及其 Fusion 样式）从 `<Qt>/qml` 解析。
* 测试入口可以点名窗口程序：`mise run test --mmdm_gui <exe>`（缺省是 `build/mmdm_gui.exe`；只有`tests/window_ledger.py` 里登记为开真窗口的那些模块被重定向，其余模块仍测 `--mmdm` 那一份）。
* 全部 flag 与用法文本的唯一来源是 `src/gui/main.cpp`：`build/mmdm_gui.exe --help`。
* 「跑起来看它能不能画」不是一个 flag：`python -` 里调 `render_frame`（或 `screenshot`），画不出来它当场点名拒绝。
* 发布耗时的读数还是 `MMDM_PUBLISH_READING=1`：窗口关掉时印一行 `[PUBLISH]`，与从前同一个形状。

## 界面语言

窗口这一层的界面文本（菜单与动作含状态提示、面板与窗口标题、树表头、按钮与悬浮提示、
进度条那一格、状态栏那一格，以及时间视图 / 属性面板 / 结构视图自己印在控件上的那几句）走一份文本目录
`i18n/catalog.tsv`（`key<TAB>语言<TAB>文本`，每条 key 都带 `en` 行；值里不许有 TAB / 换行 / 双引号）。
构建把它部署到
exe 同级的 `i18n/catalog.tsv`，界面在运行期读它（改文案只要重跑一次 `mise run build`）。
行尾规则是那个目录自己的 `i18n/.gitattributes`（`text eol=lf`），不要往仓库根加通配。

```sh
    export MMDM_UI_LANG=zh                  # 点名语言（zh / en；不给 = 系统区域，认出是哪种就用哪种）
    export MMDM_I18N_CATALOG=<另一份目录>   # 换一份目录；指到不存在的文件也只是回落，不崩
```

`python` 入口那一行 `[I18N] window i18n: ...` 报的是活控件的读数：语言 / 请求 / 区域 /
回落理由 / 目录状态与条目数 / 窗口标题 / 菜单标题 / 三个面板标题 / 状态栏那一格 / 16 个动作文本。

* 回落链三段，任何一段都不渲染空白：这一种语言的那一行 → 英文默认行 → key 本身。
* 目录读不到时状态栏那一格会点名（`[!] i18n catalog not loaded ...`），标题与动作渲染成 key 本身；
  目录里有坏行时报 `skipped=`，目录读到了就不点名。
* 状态栏常驻那一格始终说得出现在用的是哪一种语言，而且它是个按钮：点一下就在 zh / en 之间切，
  窗口标题、菜单、面板标题、动作文本与状态提示、时间视图与属性面板的活标签立刻重画（同一个进程，不重启）。
* 面板与结构视图的宽度不由文案定（属性面板一个定宽、结构视图三列定宽）：中文一句与英文一句长度不同，
  而面板一宽一窄中央的视口就跟着变。像素同源那条契约不能随语言漂。
* 已知缺口：便携包的文件清单里目前没有这一份（打包那张票归它），所以从包里启动的窗口
  会点名 catalog not loaded 并把标题渲染成 key 本身。开发树与 build/ 下都是齐的。

**v1 不翻译的**：Qt 自带控件自己的字符串（文件对话框的按钮等）保持英文，接受这个现状；
将来要做的是把 Qt 官方 translations 拉进包里。帮助、诊断行、报告行、端口与控制台的结论是
英文接口文本（判据逐字钉着），不进目录；`window.title` 两列相同（品牌名）。
判据读界面文案的地方一律读稳定读数（objectName / 布尔 / 键名 / 计数）或从目录读，
不许留一句跟着机器区域走的中文字面量：已经渲染出来的格子由 `tests/test_82_i18n_catalog.py` 盯着，
`src/` 下一个 CJK 字面量都不许有这件事由 `scripts/lint/source_hygiene.py` 扫（pre-commit 钩子与
`mise run lint` 是同一个实现的两个入口）。

## 校验这个构建 `tools/verify_qt.py`

```sh
    python tools/verify_qt.py --root <repo>/.dsh/qt/6.11.2/msvc2022_64
    python tools/verify_qt.py --self-test      # 正控 + 每条反证
```

* 退出码：`0` 通过（打印 `[OK] Qt 校验通过：…`）、`2` 校验不过（逐条 `[FAIL]`）、`3` 用法 / 参数错。
* 五组断言：① 安装根在、且含 `mmdm_qt_stamp.json`；② stamp 的 qt_version / qt_arch / archives / aqtinstall commit / 版本 / schema 与 pin 精确相等；③ 安装目录自己报的版本（`lib/cmake/Qt6*/Qt6*ConfigVersion.cmake`）也与 pin 相等（只改 stamp 逃不掉）；④ pin 列的每个文件都在、sha256 与 stamp 一致、stamp 的键集合与 pin 精确相等；⑤ 那两份许可正文的 sha256 与 pin 相等。
* 构建期由 `cmake/mmdm_qt.cmake` 调用，把它的 rc 当唯一判据：非 0 则 `FATAL_ERROR`。

## 打包入口

```sh
    export MMDM_QT_ROOT=<Qt 安装根>
    mise run pack                  # 便携构建 + 组装 + 判据 + 归档（没有 Qt 就没有 GUI）
    mise run portable-build     # 只建不打包（给判据 / 测试预热）
```

步骤、包内布局、净化环境验收与反证见 `docs/build/portable.md`。
