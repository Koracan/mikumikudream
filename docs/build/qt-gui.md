# Qt GUI

本文件只讲环境与构建：实现看 `src/`，判据看 `tests/`，指导思想在 `docs/adr/`。

## 0. pin

| 项 | 值 | 唯一来源 |
|---|---|---|
| Qt | 6.11.2；Windows `win64_msvc2022_64`、Linux `linux_gcc_64`。Windows 取 qtbase + qtdeclarative，Linux 多一份 icu（那一份 Qt 链 ICU 73，发行版给的是更高的 soname）；两边都装 `qtshadertools` 模块。模块走 aqt 的 `--modules`，写进 `--archives` 会被静默丢掉（aqt 照旧 rc=0）；它带来的是构建期的 qsb，运行期不需要 | `mise run fetch_qt` 装、`tools/runtime/verify_qt.py` 收 |
| 安装位置 | `<repo>/.local/qt/6.11.2/<arch>` | `mise run fetch_qt` |
| 安装器 | aqtinstall（commit 与 tarball 的 sha256 钉死） | `tools/runtime/verify_qt.py` |
| 运行时库 | Windows 上 /MD，Debug 同样 | `cmake/mmdm_common.cmake` |
| PySide6 / shiboken6 | 版本 = Qt 的 pin（6.11.2），wheel 必须 abi3；wheel 按平台记录（Windows `win_amd64`、Linux `manylinux_2_34_x86_64`），装进 `$MMDM_PYTHON_ROOT` 的 site-packages | `mise run fetch_pyside6` 装、`tools/runtime/verify_pyside6.py` 收 |

逐文件清单与 sha256 记在安装目录的 `mmdm_qt_stamp.json`；两份许可正文按 sha256 钉死。

## 1. 装

    mise run fetch_qt                       # 首装约 200 MB，几分钟
    mise run fetch_pyside6                  # 装钉死的 Python 绑定（版本 = Qt 的 pin）
    export MMDM_QT_FORCE=1                  # 已装且通过校验之后要重装
    export MMDM_QT_OUT=<目录>               # 装到别处（默认 <repo>/.local/qt）

已装且通过校验就打印 already installed 且 rc 0；任何一步失败都不写 stamp。Linux 上装完用 `ldd` 核平台插件的依赖，缺哪一枚它点名。

## 2. 构建

    export MMDM_QT_ROOT=<repo>/.local/qt/6.11.2/msvc2022_64      # Linux 上是 .../gcc_64
    mise run build        # -> build/mmdm_gui.exe；QML 源编在它自己的 Qt 资源里
    mise run test         # 构建 + 快档（档位见 docs/agents/test-running.md）

- `MMDM_QT_ROOT` 未设或空串 = 整体跳过 GUI、rc 0：没有 GUI 的构建是合法的。指到不存在的目录、或存在但校验不过，都是 configure 红。
- `MMDM_QT_AUTO=1`（`mise.toml` 默认）在没显式给 root 时按仓库根目录的 `.local` 自找，没有就按「这次没有 GUI」继续。显式给的优先，`MMDM_GUI_OFF=1` 表示这次就是要没有 GUI。
- 开发构建与便携构建建的是同一扇窗 `build/mmdm_gui.exe`，包里因此只有一份 GUI。
- `build/mmdm_gui.exe` 受陈旧守卫管：改过源码要先 `mise run build` 再跑测试，否则 rc 2。

## 3. `src/gpu_render/`

一组源文件，不是一个 target：按显式清单编进链接窗口的 target（`src/gui/CMakeLists.txt`）。那里的 `file(GLOB ...)` 只认本层，新文件要手动加进清单，不加就静默不编译。

着色器不走这张清单：`qt_add_shaders` 按目录收 `src/gpu_render/shaders/*.vert` 与 `*.frag`，每个 stage 烘成一份 `:/shaders/<文件>.qsb`。烘哪几个变体必须在那个调用里点名（`HLSL 50`；qsb 不点名就只出 SPIR-V），漏了就是事后才发现有个后端没着色器。缺 `Qt6::qsb` 是 configure 红（`cmake/mmdm_qt.cmake`），不是「编一版没有着色器的」。

## 4. 跑

    export PATH=<repo>/.local/qt/6.11.2/msvc2022_64/bin:$PATH   # Windows：Qt 的 DLL 从这里来（Linux 不需要）
    build/mmdm_gui --version       # 版本串，不建窗口
    build/mmdm_gui --api-json      # 算子表等，JSON，不建窗口
    build/mmdm_gui                 # 不带参数 = 产品窗口

窗口能做什么由算子回答：`build/mmdm_gui python -` 从标准输入读一段脚本（`render_frame` 把这一帧画成 PNG、`screenshot` 抓整窗、`beat_viewport` 走一拍、`capability_table` 报控件、语言与算子名）。flag 与用法文本的唯一来源是 `--help`。

`python` 那一入口在 `QT_QPA_PLATFORM` 为空时进程自己设 `offscreen`；产品窗口用机器那个会话的平台插件，那个平台没有显示时也落到 `offscreen`。`mise run test --mmdm_gui <exe>` 可以点名窗口程序（只有登记为开真窗口的模块被重定向）。

## 5. 界面语言

窗口这一层的界面文本走 `i18n/catalog.tsv`（`key<TAB>语言<TAB>文本`，每条 key 都带 `en` 行；值里不许有 TAB / 换行 / 双引号），构建把它部署到 exe 同级。行尾规则是那个目录自己的 `i18n/.gitattributes`。

    export MMDM_UI_LANG=zh                  # 点名语言（zh / en；不给 = 系统区域）
    export MMDM_I18N_CATALOG=<另一份目录>   # 换一份目录；指到不存在的文件也只是回落

- 回落链三段：这一种语言 → 英文默认行 → key 本身。
- 状态栏那一格是按钮：点一下在 zh / en 之间切，同一个进程里立刻重画，不重启。
- 面板与结构视图定宽：中文一句与英文一句长度不同，宽度跟着文案走，中央视口就跟着变，像素同源那条契约随之漂。
- v1 不翻译 Qt 自带控件的字符串；帮助、诊断、报告与端口结论是接口文本，不进目录。哪种文本进目录见 `docs/adr/0048-text-is-split-by-its-reader.md`。
- 判据读界面文案一律读稳定读数（objectName / 布尔 / 键名 / 计数）或从目录读；`src/` 下的 CJK 字面量由 `scripts/lint/source_hygiene.py` 扫。

## 6. 校验

    python tools/runtime/verify_qt.py --root <repo>/.local/qt/6.11.2/msvc2022_64
    python tools/runtime/verify_qt.py --self-test      # 正控 + 每条反证
    python tools/runtime/verify_pyside6.py --root $MMDM_PYTHON_ROOT     # 绑定与 Qt 同一个版本、abi3
    python tools/runtime/verify_pyside6.py --self-test --root $MMDM_PYTHON_ROOT

rc 0 通过、2 校验不过（逐条 `[FAIL]`）、3 用法错。它核五件事：安装根与 stamp 在；stamp 的版本 / arch / archives / aqtinstall commit 与 pin 精确相等；安装目录自己报的版本也对（只改 stamp 逃不掉）；pin 列的每个文件都在且 sha256 对；两份许可正文的 sha256 对。构建期由 `cmake/mmdm_qt.cmake` 调用，非 0 即 `FATAL_ERROR`。

## 7. 打包入口

    mise run pack               # 便携构建 + 组装 + 判据 + 归档
    mise run portable-build     # 只建不打包

步骤、包内布局、净化环境验收见 `docs/build/portable.md`。
