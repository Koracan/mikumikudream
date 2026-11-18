- 界面文案目录的键齐全：这张菜单表的每一行在包内那份 `i18n/catalog.tsv` 里都有它那一种语言的文本，
  而且没有多出来的键（`check_catalog_keys()`）；
# 便携包：一条命令产出解压即用的包（Windows 给 .zip，Linux 给 .tar.gz）

## 一条命令

    set MMDM_QT_ROOT=<Qt 安装根>      （Linux 上 mise run fetch_qt 之后就自动找得到，不用设）
    mise run pack

三件事缺一步都不产出归档：① 校验嵌入 CPython 的 pin（`tools/verify_python_pin.py`）；② 建一次便携构建到 `build\portable-build\`（`MMDM_BUILD_DIR` + `MMDM_PORTABLE_BUILD=ON`，走 `mise run build`）；③ 组装、判、打归档（判据是 `tools/check_portable.py`，打包脚本是 `tools/pack_portable.py`）。

只建不打包（给判据 / 测试预热）：`mise run portable-build`

产物（Windows 是 `-win64-portable.zip`，Linux 是 `-linux-x64-portable.tar.gz`）：

    build\dist\MikuMikuDream-0.1.0-win64-portable.zip              发布物
    build\dist\MikuMikuDream-0.1.0-win64-portable.build-info.json  生成时间等（不进包）
    build\dist\stage\MikuMikuDream-0.1.0-win64-portable\          暂存（解开的包树）

`build/**` 被 `.gitignore` 覆盖（打包脚本自己用 `git check-ignore` 判一次）。

这份包本身是产品：它的必需项就是下面这张布局表，包判据（`tools/check_portable.py`）逐条核它。包内多一份文件
就是改变已有产物语义，每加一份都要同步改这张布局表与部署白名单（`docs/PYTHON-API.md`、`docs/SKILL.md`、
`docs/CONTROL-PORT.md`、`docs/PYTHON-API-INTERNAL.md` 都是这样长出来的；白名单的两个方向都判）。

## 包内布局（必需项，Windows）

    MikuMikuDream.exe       GUI（用户双击的入口）
    mmdm.exe                CLI —— 不链 Qt（windeployqt 说它「不是 Qt 程序」，有判据）
    python314.dll python3.dll
    Qt6Core/Gui/Widgets/Network/OpenGL.dll
    Qt6Qml/QmlMeta/QmlModels/QmlWorkerScript.dll            QML 引擎
    Qt6Quick/QuickTemplates2/QuickControls2*.dll            Quick 与 Quick Controls（含 Basic / Fusion 样式）
    qml/QtQml/ qml/QtQuick/ ...                           窗口 import 的那些 QML 模块（整份目录：qmldir + .qml + 插件）
    platforms/qwindows.dll  platforms/qoffscreen.dll      真窗口 / 无头，两个都要
    styles/ imageformats/ generic/ tls/ networkinformation/   白名单里的插件
    MSVCP140*.dll VCRUNTIME140*.dll                        app-local 的 VC++ 运行库（全包只一份）
    python/                 python314.zip（标准库）、python314._pth、*.pyd、自带第三方 DLL 与 LICENSE.txt
    licenses/               许可与第三方声明
    manifest.json           每个文件的相对路径 + 大小 + sha256 + 组件
    README.txt              面向用户（目录里第一种语言；其余每种语言一份 README.<lang>.txt）
    i18n/catalog.tsv        界面文案目录（**按字节搬**，落在 <exe 目录>/i18n/ 里；tr() 按用户区域挑语言）
    docs/PYTHON-API.md      Python API 说明（**打包时从窗口那个程序的 --api-json 渲染**，见下）
    docs/PYTHON-API-INTERNAL.md  内部算子清单（**同一趟、同一个出口、同一个渲染函数，只留 Internal**；不是承诺）
    docs/SKILL.md           SKILL（**同一趟、同一个出口**渲染：指向 PYTHON-API.md 的行号指针，自己不含表）
    docs/CONTROL-PORT.md    控制端口协议说明（**同一趟、同一个出口**渲染；散文源在 tools/ 里，见下）

## 包内布局（必需项，Linux）

    MikuMikuDream            GUI（与 Windows 那一个同一个入口名，只是没有扩展名）
    mmdm                     CLI —— 不链 Qt（导入表里没有任何 libQt6*，有判据）
    lib/libQt6*.so.6  libicudata|icui18n|icuuc.so.73      运行库落在 lib/（Qt 在这个平台上的布局就是它）
    plugins/platforms/libqxcb.so  plugins/platforms/libqoffscreen.so
    plugins/xcbglintegrations/  plugins/imageformats/  plugins/generic/  plugins/tls/
    qml/QtQml/ qml/QtQuick/ ...                           窗口 import 的那些 QML 模块（qmldir + .qml + lib*qmlplugin.so）
    python/lib/libpython3.14.so.1.0
    python/lib/python3.14/                                标准库（这个 CPython 前缀本身：产品把 <exe 目录>/python 当 home）
    python/LICENSE.txt
    qt.conf                 告诉 Qt 这个包的 plugins/ 与 qml/ 在哪（那个平台上的 Qt 否则只问编译进去的前缀）
    licenses/ manifest.json README*.txt i18n/ docs/ mcp/ python_scripts/

这一份里**没有** VC++ 运行库：那个平台的 C/C++ 运行库属于发行版（glibc / libstdc++），包里再塞一份是另一种
（更坏的）承诺。它要求的是**发行版底线**：Ubuntu 24.04 / Debian 13 一档 —— libc、libstdc++、libxcb-*、
libxkbcommon-x11-0、libxcb-cursor0、fontconfig/freetype、libGL，以及 ICU 74（nanoem 用系统那一份；
Qt 自带的那一份 ICU 73 随包走，两条 ABI 互不相干）。

运行时来源也换了一个形态：Windows 那一份是官方 embeddable 归档（sha256 钉死），这里没有那种东西 ——
运行时就是**构建链自己那个 CPython 前缀**（$MMDM_PYTHON_ROOT，系列由 tools/verify_python_pin.py 钉住）：
tools/python_embed.py 只收标准库与那份共享库，跳过 __pycache__（.pyc 里记着构建机的绝对路径）、
site-packages / ensurepip / idlelib / tkinter / lib-dynload / sysconfigdata（每一条都在 STDLIB_DROPPED 里带理由）。

两个入口的 RUNPATH 是 $ORIGIN:$ORIGIN/lib:$ORIGIN/python/lib（cmake/mmdm_common.cmake 在 MMDM_PORTABLE_BUILD
时换掉构建树里那一串绝对路径）：包在哪台机器上解开，它就从自己旁边找库。于是构建目录里跑那两个 exe 要
LD_LIBRARY_PATH（mise run pack 自己给），包里一格环境变量都不要。

Qt 白名单的**双向核对**在这个平台上也还在，只是问的人换了：那边问 windeployqt --list relative，这里读**导入表**
（readelf -d）—— 从窗口那个程序与每一个白名单插件出发，闭包里出现的每一个 Qt 库都必须在白名单里（否则 Qt 的
需求变了），白名单里的每一个运行库也必须被走到（否则收了一个没人加载的文件）。

## 包内那四份文档都是**生成**的

`docs/` 下那四份（`PYTHON-API.md`、`PYTHON-API-INTERNAL.md`、`SKILL.md`、`CONTROL-PORT.md`）都是打包时从刚构建
出来的那个窗口程序 `MikuMikuDream.exe --api-json` 渲染的，而且是同一趟、同一个出口：读一次出口，渲染四份
产物（SKILL 里的行号就是对同一趟渲染出来的那份 `PYTHON-API.md` 数的）。那份 Python API 说明的名字与表整段
来自出口的机器可读表面（版本、每个算子的名字 / 一句摘要 / 参数表 / 可见性 / 只读那一格、
两层模块表面各自的入口、四种拒绝与退出码语义），另加与渲染器并排的散文源 `tools/api_doc_prose.md` 里的几段
散文（模块那一节、每条 entry 各自的用法介绍与它那段示例、常规答案里有什么、两种预览）。内部算子清单是那份
文档的另一半：同一个渲染函数、只把过滤器换成内部那一半，散文源 `tools/api_doc_internal_prose.md` 只装骨架与
头一段三句（它是什么、它不是承诺、什么时候该读它）。控制端口那一份多一个并排的散文源
`tools/control_port_prose.md`：它给出四节结构与出口给不出的那几句话，名字与数字整段由出口注入，散文里没有
一行表、一个数字。

- 每一份都是"渲染与判据共用一份形状"：那份 Python API 文档是 `tools/api_doc.py` 的 `api_doc_text(payload)` /
  `api_doc_problems(payload, text)`（少一节 / 多一节 / 少一个参数 / 少一条 entry 的用法介绍都红并点名是哪一条）；
  内部算子清单是 `tools/api_doc_internal.py` 的 `api_doc_internal_text(payload)` /
  `api_doc_internal_problems(payload, text)`（出口的 internal 那一半两向对账、可见算子一条都不许混进来、每一条读/做
  那一格与出口对得上）；SKILL 是
  `tools/skill_doc.py` 的 `skill_doc_problems(...)`（指针双向）；控制端口那份是 `tools/control_port_doc.py`
  的 `control_port_doc_problems(payload, text)`（集合与逐条摘要双向）。不打包也想读内部那份清单：
  `mise run api-internal`（入口 `mise-tasks/api-internal.py`）读**窗口那个程序**的出口（与打包那一趟同一个
  来源；`--exe` / `$MMDM_EXE` 可点名别的程序，缺省那个不在就具名拒绝、不退回命令行那份），把它渲染到
  stdout —— 同一份出口下与包里那一份逐字节相同。
- **逐字节可复现**：没有生成时间、没有绝对路径、行尾恒 LF。
- 四份都进包内清单（`files[]` 与 `text_files[]`，含大小与 sha256），也要过部署白名单的双向核对
  （`check_portable.check_text_files`：白名单里有而包里没有 = 红，包里有而白名单里没有 = 红，每一条都要有理由）。
  放法、清单组件、白名单条目与必需项判据都读 `tools/portable_common.py` 的 `PACKAGE_TEXT_FILES`，加一份随包
  文本只在那张表里加一行。包内那一份与渲染结果逐字节相同、含 CR 即红那几条在
  `check_portable.check_api_doc` / `check_api_internal_doc` / `check_skill_doc` /
  `check_control_port_doc`（判据在 `tests/test_34_packaged_api_doc.py`）。
- 行尾规则住在暂存根的那份 `.gitattributes` 上（`* text eol=lf`，不做仓库根通配）。判据用
  `git check-attr text eol -- <包内那份文件>` 核它读到的是 `text=set` / `eol=lf`。规则载体不进包，它管的是
  暂存树，不是给用户的字节。

单跑那几条判据：

    <python> tools\check_portable.py --root <包树>     # 全部判据里就包含它们

## 包里每一种语言各一份 README

界面文案按用户的区域选语言。包里每一种语言都要各渲染一份 README，而「有哪几种语言」只有一个来源，即包内
那份语言目录 `i18n/catalog.tsv`。它的第一行声明了自己的形状：`#` 开头是注释、空行忽略、数据行是
`key<TAB>lang<TAB>text`，第 2 个字段是语言。

- 语言是每次渲染的显式参数（`render_env(language)`）。不点名就渲染，那份字节会跟着构建机的区域走，
  `render_env()` 宁可抛也不替调用方猜一种。共享的净化环境里一个语言 / 区域都不留。
- 语言顺序取目录里第一次出现的顺序，所以「哪一种语言的 README 叫 `README.txt`」也由目录决定；其余按
  `README.<lang>.txt` 分开。目录不在、或有一行不像数据行，打包红并点名路径 / 行号。
- 菜单名按语言从那份目录里取，所以打包时先把目录搬进暂存目录再读菜单清单，否则 `tr()` 回落成 key，
  README 的菜单那一节会印一串 key。
- 判据 `tools/check_portable.py` 的 `check_readmes()`：语言集合两向（少渲染一种 / 多渲染一种都红并点名那种
  语言），每一份与用同一种语言读回来的菜单清单逐字一致。
- README 的散文（每一节的标题、每一句说明、每一条人话）住在同一个目录里，按语言取（`readme.*` 那一族
  key）。那一句在每一种语言下都要有，缺一列就打包红，不回落英文（回落就等于两份 README 又变成同一份）。
  范围与判据见下面「README 的「按语言」范围」。

## 那份界面文案目录自己也要随包走

`i18n/catalog.tsv` 是按字节搬进包的（`PACKAGE_TEXT_FILES` 里 `origin="repo:…"` 那一族），它落在
`<exe 目录>/i18n/catalog.tsv`，那正是 `tr()` 找它的地方。不带它窗口里每个菜单项都会变成 key。

- 行尾规则有两条，各管一棵树：仓库里那一份由 `i18n/.gitattributes` 管，暂存区里那一份由打包器写在暂存根的
  那份 `.gitattributes` 管（`* text eol=lf`，不做仓库根通配）。两份的 sha 相同（搬的是字节），而它们的字节
  都被 `manifest.json` 记着，所以两边都要有确定的规则。
- 判据 `tools/test_34_packaged_api_doc.py`：包里那一份与仓库里那一份逐字节相同、`tr()` 找得到它、
  它在包内清单与部署白名单里各有一条（带理由）、两棵树的行尾规则都确定。

## 逐字节可复现

`tools/portable_common.py` 的 `write_zip` 钉死四件事：文件顺序 = 按路径排序；mtime = 常量 1980-01-01 00:00:00；压缩级别 = deflate 9；zip 元数据（`create_system = 0`、`external_attr = 0`、不加 extra field、不写目录条目）。生成时间不在包里：`generated_at` 住在包外的 `build-info.json` 里（清单里搜不到 `generated_at` / `2026-`，有判据）。

### exe 的字节在**链接期**就定下来了

链接器默认把构建时刻写进 PE 头：同一份源码、同一批目标文件，再链一次会得到不同的 exe。我们自己的可执行
target 全部带 MSVC 的 `/Brepro`（`cmake/mmdm_common.cmake` 的 `mmdm_apply_common_settings`），所以"再链一次"
必须逐字节相同。上面"重打一次逐位相同"那条判据要真的成立，先得有这一条。

自己验一遍（只删 exe，不重编译；两个 sha256 必须相同）：

    del build\mmdm.exe && mise run build && sha256sum build\mmdm.exe
    del build\mmdm.exe && mise run build && sha256sum build\mmdm.exe

判据分两半：快档的形状臂读构建系统生成的那张图（`tests/test_35_link_determinism_flag.py`：每条 link.exe 的
链接行都要带那个开关）；全量档的重链臂真的链两次比字节
（`tests/test_36_deterministic_relink.py`，在探针构建目录里跑，不碰 `build\` 与
`build\portable-build\`）。

## 依赖清单（每项都有判据）

- **Qt 6.11.2（qtbase 与 qtdeclarative）**：白名单在 `tools/portable_common.py` 的 `QT_DLL_WHITELIST` +
`QT_PLUGIN_WHITELIST` + `QT_QML_MODULES`（运行库与插件逐文件列；QML 模块按目录整份收，目录里的
`qmldir` 与插件由 `tools/verify_qt.py` 的 pin 逐枚钉住）。取候选用 `windeployqt --dry-run --list relative`，环境由 `tools/deploy_qt.py` 的
`windeployqt_env()` 自己给：PATH 只留 pin 的那一份 Qt 的 `bin`，不继承调用者的。windeployqt 靠 PATH 解析
依赖，吃调用者的 PATH 会让候选清单随机器变（本机实测 13 / 14 / 15 三种；那多出来的 `dxcompiler.dll` 甚至
不是 pin 的那一份 Qt 带出来的，是 windeployqt 在 PATH 上的另一份 Qt / Windows SDK 里找到的）。然后双向
核对：白名单里每一条要么在候选里、要么在 `QT_EXTRA` 里有理由（QML 模块与 Quick 那一族 DLL 是后者：
windeployqt 只对链了 Quick 的程序列它们）；它列的每一条要么在白名单里、要么在 `QT_DROPPED` 里有理由
（多余一条就红）。不收 `sqldrivers/`、`translations/`、`qmltooling/`、`dxcompiler.dll`、
`d3dcompiler_47.dll`、一切 Qt debug DLL。Qt 版本由 `tools/verify_qt.py` 判（读安装记录并核每个必需文件的
sha256），打包时调用它。`platforms/qoffscreen.dll` 必须在白名单里并写明理由（GUI 在 `QT_QPA_PLATFORM` 为
空时自己设 offscreen，只收 qwindows 的包起不来）。
- **CPython（兼容性 pin = `3.14` 系列）**：判据是系列（major.minor）。嵌入那份运行时的 ABI 与标准库形状由它
决定，pin 的唯一来源是 `tools/verify_python_pin.py` 的 `PIN_SERIES`。同一系列里换 patch 放行（报告里照原样
打出实际解释器的完整版本，那是事实）。
- **我们随附的那一份（事实）= CPython 3.14.6**：官方 Windows embeddable 包（python.org），归档名 `python-3.14.6-embed-amd64.zip`，sha256 `df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c`（12,570,832 字节），取自 https://www.python.org/ftp/python/3.14.6/ 。取回用 `mise run fetch_python_embed`。这一份是事实，不是 pin：它的身份是这把 sha256（`tools/python_embed.py`
的 `SHIPPED_VERSION` / `PUBLISHED_SHA256`），发布物的可复现性靠它自己的哈希，不靠 pin。
- **VC++ 运行库**：MSVCP140.dll / MSVCP140_1.dll / MSVCP140_2.dll / VCRUNTIME140.dll / VCRUNTIME140_1.dll，取自 `[VS]\VC\Redist\MSVC\<工具集版本>\x64\Microsoft.VC*CRT\`。版本规则：不旧于工具集（主版本相同、次版本不低于），判据是运行库自己的 VERSIONINFO 与工具集目录名对账；全包 `vcruntime*.dll` 每个名字恰好一份（embeddable 包自带的那一份按版本去重删掉）。`tools/deploy_crt.py` 每次打包都重新读工具集版本并判版本规则。来源写进包内 `manifest.json` 的 crt 一节，用相对形态（`<Redist>/x64/Microsoft.VC145.CRT/<文件>`）。构建机的绝对路径不许进包。

分发依据：https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files。可分发文件只限 `[VS]\VC\redist` 下那一份、不许修改、不许带 `debug_nonredist`；
同一条规则允许 app-local 部署。我们没有安装器，所以这些 DLL 的维护与安全更新由发布者承担：换工具链就要重新取一份，重新跑一次打包与净化环境验收。若将来许可收紧：如实改成「要求用户安装 VC++ Redistributable」，写进包内说明与本文件，不许假装便携。

## 便携数据落在哪

- 解到可写的位置，数据就在 exe 旁：`config/` `projects/` `cache/`。
- 解到不可写的位置（Program Files、只读介质）则自动落到 `%LOCALAPPDATA%\MikuMikuDream`，并打一条可见的
  `[WARN]`，不崩（rc 仍是 0）。
- 判据出口：`mmdm.exe --data-dir` 打印模式 / 数据根 / 三个子目录 / 为什么，并真的把目录建出来。
- 逃生口：`$MMDM_DATA_DIR`（直接指定数据根）与 `$MMDM_DATA_MODE=portable|user`（强制某一条路）。
- `config/` 里还住着控制端口那两份：`control-port`（偏好开关，一行 `on` / `off`，不在 = 默认开）与
  `control-port.json`（GUI 起来时写的：端口号、绑定地址、pid、三条限额；窗口正常关掉时删掉，
  崩了会留下，它里面记着 pid）。读法：端口号在启动那一行 stdout 与这个文件两处，两处是同一个数字；前一行也带着协议号，
  与出口里那一格是同一个串。判据：`tests/test_381_the_wire_runs_one_request.py`。

## 净化环境验收（本地就能跑，不需要第二台干净机器）

    <python> tests/run_all.py --tier full --pattern "test_11_portable_package.py|test_16_packaged_acceptance_extended.py" --mmdm build\mmdm.exe

那批用例自己会：把 zip 解到仓库外、剥掉 PATH 上的 Qt/Python、清空所有 `MMDM_*` 变量、cwd 定在干净区，然后跑：

- CLI：`--version` / `--python-info`（必须说 `python home source: portable`）/ `--data-dir`（数据根 = 解压位置）；
- GUI：整段脚本从标准输入进去（`python -`），读一次 `capability_table`：每个控件 `present` 为真、每条菜单行
  印得出字，每种语言各读一遍；
- 窗口路径：解压出来的 `MikuMikuDream.exe` 跑 `python - -- <参数...>`（与命令行同一句法，整段脚本从标准输入来，
  脚本自己的参数只在 `--` 之后）。
  它走完导入 PMX → 导入 VMD → 擦洗 → 存工程 → 新建 → 读工程，判三条：① 每一条调用都答 ok；② 会话里有模型有动作
  且活末帧 == 动作末帧；③ 存盘之前与读回来之后，同一个帧那个值的内容摘要逐字相同。输入
  （`assets/fixtures/single-body-drop.{pmx,vmd}`，按资产自己的清单核对 sha256）从包外带进去，cwd 在包外。
  跑不起来或某一步点名拒绝就是红，不是 skip；
- 界面文案目录的键齐全（`check_catalog_keys`）：这张菜单表的每一行在包内那份 `i18n/catalog.tsv` 里都有它那
  一种语言的文本，且没有多出来的键；
- 控制端口在净化环境里真的连得上（`check_control_port_in_purified_env`）：不带任何 flag 起包里那个 GUI
  （"新装"就是没有偏好文件，默认开），读 stdout 那一行 `[PORT]`，用只用标准库 socket 的客户端连上去、
  发一条 `{"type":"run_script","code":"result['up'] = True"}`、收一条 JSON 响应。端口号永远是产品报的那个，判据从不假定某个固定端口是空的。
  偏好开关那一档（`check_control_port_preference_off`）先原样开一次，证明那个号上确实有人在听；再把
  `config/control-port` 写成 `off` 重开一次，断言那一行明说 `listening=0`、点名是那份偏好文件决定的，且
  连那个号真的被拒绝（看得见的失败）。两族都跑包的一份副本：净化环境里没有 `MMDM_DATA_DIR`，数据根跟着
  exe 走，就地跑会在包里写下运行期文件，那是判据改了被它判的东西。

判据里那几条的反证都改坏包，不改判据自己：删包内文档、删/掏空包内那份文案目录、把包里那个 GUI 换成 CLI、
在数据根里预置一份 `control-port = off`。每一条都必须红并点名改坏的是哪一样，复原之后转绿
（`tests/test_16_packaged_acceptance_extended.py` 的 `TheCounterProofSetTest`）。

### README 的「按语言」范围：整份（票 02 起）

包里每种语言一份 README，整份都按语言：菜单名、每一句说明、每一节的标题都从包内那份界面文案目录
（`i18n/catalog.tsv`）的这一种语言那一列取，与窗口里的界面文本同一份来源。散文是翻译过的，不是两份同名
的中文副本。`check_readme_language_scope` 把这件事变成可判的事实：目录里每一条 `readme.*` 在这一种语言下
的句子都要在这一份里出现（少一节 / 少一句则红），另一列的那一句不许出现（两份 README 长得一样正是它要
挡住的病）。缺一列不回落英文，直接打包红（`readme_language_problems()`）：包里一种语言一份，回落就等于
两份形同虚设。
README 那一族 key 与动作清单 / 端口那份契约的双向对死在 `tests/test_82_i18n_catalog.py`。

手工跑一遍：

    <python> tools\pack_portable.py --exe-dir build\portable-build
    <python> tools\check_portable.py --root build\dist\stage\MikuMikuDream-0.1.0-win64-portable

## 窗口路径、界面文案与控制端口也都是打包门槛

`mise run pack` → `tools/pack_portable.py` 在打 zip 之前跑 `tools/check_portable.py` 的全部判据，最后几条
问的是这棵树用得起来吗（都要真的起包里那个 exe）：

1. 菜单接得上：那个二进制自己报的菜单表里，每一行落在一次调用上的，那个算子名必须在同一次构建的
   `--api-json` 里；落在一份脚本上的，那份脚本必须随包（`check_menu_wiring()`）；
2. 窗口路径：净化环境里那个二进制跑一段标准输入的脚本（`MikuMikuDream.exe python - -- <参数...>`，与命令行
   同一句法），走完导入模型 → 导入动作 → 擦洗 → 存工程 → 新建 → 读工程，每一条调用都答 ok，存读之后同一个
   值的内容摘要逐字回来（`check_window_path()`）；
3. 控件树：包里那个 exe 走一段标准输入的脚本读 `capability_table`，每个控件的 `present` 都为真、每条菜单行都
   印得出字，每种语言各读一遍（`check_the_capability_table()`）；
4. 入口名与句法：脚本走的是 `python` 这个入口名，一个写在 `--` 之前的词被点名拒绝
   （`check_window_path_entry_name()`）；
5. 界面文案目录的键齐全：这张菜单表的每一行在包内那份 `i18n/catalog.tsv` 里都有它那一种语言的文本，
   而且没有多出来的键（`check_catalog_keys()`）；
6. README 的那一节：包内每一份语言版的 README 里「怎么把一个模型和一段动作装上（照着做）」与包里那个二进制
   自己用同一种语言报的菜单表逐字一致（`check_portable.check_readmes()` /
   `check_readme_walkthrough()`），以及按语言的范围（`check_readme_language_scope()`，见上一节）；
7. 控制端口：净化环境里默认开、连得上、跑得通一条请求（`check_control_port_in_purified_env()`）；偏好开关
   off 之后连不上是看得见的失败（`check_control_port_preference_off()`）；
8. 命令行那台宿主：净化环境里 `mmdm.exe --session start` 起一台后台宿主、经控制端口跑一段读 `state` 算子的脚本（含把包外
   带进来的一个测试样机装进去：装载前后那块会话读数的差）、`--session stop`（不带端口号）把它收掉，端口
   不再答应、那份端口文件不在了（`check_the_windowless_host_in_a_purified_env()`）。没有窗口也要一个会话
   这条路在包里同样成立，与上面那条窗口路径判的是两台不同的宿主。

所以菜单没接上、或者解压出来连不上，就打不出包（不是「先打出来、再等测试发现」）。单跑这几条：

    <python> tools\check_portable.py --root <包树> --no-dumpbin   # 全部判据（含窗口路径）
    <python> tools\check_portable.py --root <包树> --self-test    # 每条反证都在副本上真的跑一遍

窗口路径的脚本只有一份（`check_portable.window_path_script()`），一条调用一行，参数在 `--` 之后：

    new_project                                     # 空工程
    add_model path=<包外那份 .pmx>
    select_row row=model:0                          # 点名新加进来的那份模型（当前模型是选择站着的那一个）
    open_motion path=<包外那份 .vmd>
    set_frame frame=<末帧的一半>                     # 擦洗（末帧 = 资产清单里那份动作的 key_frames 最大值）
    digest scope=edit_data                          # 存盘之前那个值的内容摘要
    save_project path=<包外的一个 .project.json>
    set_frame frame=0 / set_frame frame=<同一个帧>    # 同一个值的内容摘要必须逐字回来
    new_project / open_project path=<同一个文件>      # 会话真的回到空，再读回来
    state                                           # 那两份输入都在，活末帧 == 动作的末帧
    digest scope=edit_data                          # 读回来的那个值：同一个 64 位

「菜单是死项」这件事再也过不去。反证（`--self-test`）把包里那棵树的 `platforms/qoffscreen.dll` 拿掉，
窗口路径当场红并点名 offscreen；把菜单表里那一行指向一个不存在的算子，菜单那条臂红并点名那一行。

## 包内 README 的「怎么用」那一节是**生成**的

它不是人写的：打包时把一段脚本从标准输入交给包里那个 `MikuMikuDream.exe`（`python -`），读一次
`capability_table`，把菜单表报出来的那一串（稳定名 + 显示文本）读回来。每一项的一句人话从界面文案目录 `i18n/catalog.tsv` 的
`readme.walkthrough.note.<稳定名去掉 mmdm_action_ 后缀>` 取（键是稳定名，不是中文），再拼成那一节。

## 反证

每条反证都由脚本自己造坏输入、真的跑一遍（清单的唯一来源是脚本本身）：

    <python> tools\python_embed.py --self-test
    <python> tools\deploy_qt.py  --self-test
    <python> tools\deploy_crt.py --self-test
    <python> tools\check_portable.py --root <包树> --self-test   # 含窗口路径那棵树 / README 那一节

`tests/test_11_portable_package.py` 的 `TheCounterProofSetTest` 逐条先红后绿（缺 DLL / 开发构建的 exe 混进包 /
改名 / 版本不符 / 同哈希 / 缺 qoffscreen / mtime 推后仍同哈希 / README 那一节删掉一条 / 窗口路径的 exe 起不来 /
把包副本数据根的 `config` 那一格堵住（宿主写不了它那份端口文件），每条都必须红并点名）。明细以该文件为准。
