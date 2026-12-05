# 便携包

## 0. 一条命令

    set MMDM_QT_ROOT=<Qt 安装根>      # Linux 上 mise run fetch_qt 之后就找得到，不用设
    mise run pack

三件事缺一步都不产出归档：校验嵌入 CPython 的 pin（`tools/runtime/verify_python_pin.py`）与绑定的 pin（`tools/runtime/verify_pyside6.py`）；建一次便携构建到 `build\portable-build\`（`MMDM_BUILD_DIR` + `MMDM_PORTABLE_BUILD=ON`）；组装、判、打归档（判据 `tools/portable/check_portable.py`，打包 `tools/portable/pack_portable.py`）。只建不打包：`mise run portable-build`。

产物（Windows 是 `-win64-portable.zip`，Linux 是 `-linux-x64-portable.tar.gz`）：

    build\dist\MikuMikuDream-<版本>-win64-portable.zip              发布物
    build\dist\MikuMikuDream-<版本>-win64-portable.build-info.json  生成时间等（不进包）
    build\dist\stage\MikuMikuDream-<版本>-win64-portable\           暂存（解开的包树）

`build/**` 被 `.gitignore` 覆盖。包本身是产品：包里多一份文件就是改了已有产物的语义，每加一份都要同步改下面那张布局表与部署白名单（两个方向都判）。

## 1. 包内布局（必需项，Windows）

    MikuMikuDream.exe           GUI（用户双击的入口）
    mmdm.exe                    CLI，不链 Qt
    python314.dll python3.dll
    python314._pth              python/python.exe 读的是它加载到的 DLL 旁边那份，DLL 在包根 => 这一份
    Qt6Core/Gui/Widgets/Network/OpenGL.dll
    Qt6Qml/QmlMeta/QmlModels/QmlWorkerScript.dll
    Qt6Quick/QuickTemplates2/QuickControls2*.dll
    qml/QtQml/ qml/QtQuick/ ...         窗口 import 的 QML 模块（整份目录：qmldir + .qml + 插件）
    platforms/qwindows.dll qoffscreen.dll   真窗口与无头，两个都要
    styles/qmodernwindowsstyle.dll imageformats/ generic/ tls/ networkinformation/   白名单里的插件
    MSVCP140*.dll VCRUNTIME140*.dll     app-local 的 VC++ 运行库（全包只一份）
    python/                     python314.zip、python.exe、同一串搜索路径的 ._pth、*.pyd、自带第三方 DLL 与 LICENSE.txt
    python/sitecustomize.py     site 阶段把包根加进 DLL 目录：stub 的 app 目录是 python/，包根在上一级
    python/Lib/site-packages/   PySide6 与 shiboken6（._pth 里那一行指这里；wheel 自带的 Qt 副本剪掉）
    python_scripts/             内建脚本：mmdm 库（i18n/dialogs/ui）与按家族分的入口脚本（._pth 倒数第二行指这里，包内解释器 import 得到）
    plugins/                    随包的应用插件：一个插件一个目录，目录名就是它的包名，宿主启动时按名字导入（与 Qt 的 platforms/ 等目录并列）
    licenses/ manifest.json     manifest 记每个文件的相对路径 + 大小 + sha256 + 组件
    README.txt                  面向用户；其余每种语言一份 README.<lang>.txt
    i18n/catalog.tsv            按字节搬，落在 <exe 目录>/i18n/
    docs/PYTHON-API.md PYTHON-API-INTERNAL.md SKILL.md CONTROL-PORT.md   打包时生成

随包的应用插件与 Qt 的插件目录在同一个 `plugins/` 下并列：插件目录名与 Qt 的插件目录名（`platforms`、`styles`、`imageformats`、`generic`、`tls`、`networkinformation`）重名时打包红并点名，因为两棵目录在包里会合并成一份。

## 2. 包内布局（必需项，Linux）

    MikuMikuDream               GUI（同一个入口名，没有扩展名）
    mmdm                        CLI，导入表里没有任何 libQt6*
    lib/libQt6*.so.6  libicudata|icui18n|icuuc.so.73
    plugins/platforms/libqxcb.so  libqoffscreen.so
    plugins/xcbglintegrations/ imageformats/ generic/ tls/
    qml/QtQml/ qml/QtQuick/ ...         窗口 import 的 QML 模块
    python/lib/libpython3.14.so.1.0
    python/lib/python3.14/              标准库（<exe 目录>/python 就是 home）
    python/lib/python3.14/site-packages/  PySide6 与 shiboken6（同一份 wheel、同一张剪裁表；wheel 自带的 Qt 副本剪掉）
    qt.conf                             告诉 Qt 这个包的 plugins/ 与 qml/ 在哪
    plugins/mmd_pmm/                    随包的应用插件：与 Qt 的 plugins/platforms/ 等目录并列
    licenses/ manifest.json README*.txt i18n/ docs/ mcp/ python_scripts/

这一份里没有 VC++ 运行库：那个平台的 C/C++ 运行库属于发行版，包里再塞一份是更坏的承诺。PySide6 与 shiboken6 随包，落在这份前缀本来的位置（`python/lib/python3.14/site-packages/`）：同一份 wheel、同一张剪裁表、同一套判据（第 9 节），只有文件名的形状按平台（`*.abi3.so` 与 `libpyside6.abi3.so.6.11`）。它要求发行版底线 —— Ubuntu 24.04 / Debian 13 一档：libc、libstdc++、libxcb-*、libxkbcommon-x11-0、libxcb-cursor0、fontconfig/freetype、libGL，以及 ICU 74（nanoem 用系统那份；Qt 自带 ICU 73 随包走，两条 ABI 互不相干）。

运行时是构建链自己那个 CPython 前缀（`$MMDM_PYTHON_ROOT`）：`tools/runtime/python_embed.py` 只收标准库与共享库，跳过 `__pycache__`、site-packages、ensurepip、idlelib、tkinter、lib-dynload、sysconfigdata（每条的理由在 `STDLIB_DROPPED`）。

两个入口的 RUNPATH 是 `$ORIGIN:$ORIGIN/lib:$ORIGIN/python/lib`，包在哪台机器解开就从自己旁边找库：在构建目录里跑它们要 `LD_LIBRARY_PATH`，包里一格环境变量都不要。Qt 白名单的双向核对在这个平台读导入表（`readelf -d`）：闭包里出现的每个 Qt 库都必须在白名单里，白名单里的每个运行库也必须被走到 —— 包里的绑定（`PySide6/*.abi3.so`）也算走它的程序，它们链的那几个 Qt 模块就在白名单里。

## 3. 包里那四份文档是生成的

四份都是打包时从刚构建出来的窗口程序 `--api-json` 渲染，同一趟、同一个出口；SKILL 的行号是对同一趟渲染出来的那份 `PYTHON-API.md` 数的。散文源与渲染器并排：`tools/package_docs/api_doc_prose.md`、`tools/package_docs/api_doc_internal_prose.md`、`tools/package_docs/control_port_prose.md` —— 名字、数字、表都由出口注入，散文里没有一行表：正文里的数字只能是出口报的那些，示例代码围栏里的数字是例子，不是契约。散文还有长度上限（`api_doc.API_DOC_PROSE_MAX_LINES`）：它是人一次读完的那一半，一条算子自己的事住在渲染出来的那一节里。

渲染与判据共用一份形状：少一节、多一节、少一个参数、少一条 entry 的用法介绍都红并点名是哪一条。不打包也想读内部那份清单：`mise run api-internal`。

内容逐字节可复现：没有生成时间、没有绝对路径、行尾恒 LF。放法、清单组件与白名单条目都读 `tools/portable/portable_common.py` 的 `PACKAGE_TEXT_FILES`，加一份随包文本只在那张表里加一行。行尾规则住在暂存根那份 `.gitattributes`（`* text eol=lf`，不做仓库根通配），判据用 `git check-attr` 核。

## 4. 逐字节可复现

`tools/portable/portable_common.py` 的 `write_zip` 钉死四件事：文件顺序 = 按路径排序；mtime = 1980-01-01 00:00:00；deflate 9；zip 元数据归零（`create_system = 0`、`external_attr = 0`、不加 extra field、不写目录条目）。生成时间只在包外的 `build-info.json` 里。

exe 的字节在链接期就定下来：链接器默认把构建时刻写进 PE 头，我们自己的可执行 target 全带 MSVC 的 `/Brepro`（`cmake/mmdm_common.cmake`），所以删掉 exe 再链一次必须逐字节相同。判据分两半：快档读构建系统那张图（每条 link.exe 的链接行都要带那个开关），全量档在探针构建目录里真链两次比字节。

## 5. 每种语言一份 README

散文按语言放在 `i18n/readme_prose.txt` 与 `i18n/readme_prose.<lang>.txt`（第一种语言没有后缀，与 `README.txt` / `README.zh.txt` 同一条命名规则）。它是一份纯文本模板：第一行是标题（渲染器在它下面写一条等宽的 `=`），其余每一行照原样落进 README。`{{action:<名字>}}` 注入这一种语言读到的那个菜单名（名字对应 `i18n/catalog.tsv` 的 `action.<名字>`），`{{notice:<id>}}` 注入控制端口那三条契约的名字，`%version` / `%qt` / `%cpython` / `%platform` / `%gui` / `%cli` 由打包器填。散文源不进包：README 在打包时按语言渲染一次，包里只有渲染结果。

语言集合只有一个来源：包内那份 `i18n/catalog.tsv`（`key<TAB>lang<TAB>text`，第 2 个字段是语言，第一次出现的顺序决定哪种语言叫 `README.txt`，也就决定哪一份散文没有后缀）。语言是每次渲染的显式参数：不点名就渲染，字节会跟着构建机的区域走。缺一份散文源、多一份、某个 `{{action:…}}` 在目录里没有对应那一列、某个 `{{notice:…}}` 不是那三条契约之一、标题不写 `%version` 或正文把可执行文件名与版本号写死，都直接打包红并点名；不回落英文，回落就是两份 README 又变成同一份。判据两向：语言集合少一种、多一种都红并点名那种语言；每一份与它那一份散文源的渲染结果逐字节相同；两份散文源不许是同一份字节。

渲染器与判据在 `tools/package_docs/readme_doc.py`；包内那几份 README 的离线复核在 `tools/portable/check_portable_readme.py`（`check_readme_language_scope`）。

## 6. 净化环境验收

    <python> tests/run_all.py --tier full --pattern "test_11_portable_package.py|test_16_packaged_acceptance_extended.py" --mmdm build\mmdm.exe

那批用例把 zip 解到仓库外、剥掉 `PATH` 上的 Qt / Python、清空所有 `MMDM_*`、cwd 定在包外，然后：

- CLI：`--version`、`--python-info`（必须说 `python home source: portable`）、`--data-dir`（数据根 = 解压位置）。
- GUI：脚本从标准输入进去，读一次 `capability_table`：每个控件 `present`。
- 绑定：包内解释器 `import PySide6`（判据见第 9 节），报两个版本与 `qVersion()` 等于 Qt 的 pin，`QLibraryInfo` 的前缀在包内，导入的模块来自包内的 site-packages（Windows 是 `python/Lib/site-packages/`，本平台是 `python/lib/python3.14/site-packages/`）。
- stub 解释器：`python/python.exe`（净化环境、PATH 只多包根、cwd 在包外）import 得到标准库、PySide6（QtCore 与对话框用的 QtWidgets）、shiboken6 与 `mmdm.i18n`，它报出来的搜索路径整个落在包内。同一趟里判据还自己造一个用户站（临时的 `APPDATA` 里放一个标记模块）：它必须 import 不到那个标记，`site.ENABLE_USER_SITE` 必须是关的 —— 机器上装了什么 Python 3.14 包都不许进来，不管那台机器有没有用户站。
- 窗口路径：`MikuMikuDream.exe python - -- <参数…>` 走完导入模型 → 导入动作 → 擦洗 → 存工程 → 新建 → 读工程，判三条：每条调用都答 ok；会话里有模型有动作且活末帧 == 动作末帧；存盘前与读回后同一个帧的内容摘要逐字相同。
- 控制端口：不带任何 flag 起包里的 GUI（新装就是没有偏好文件，默认开），读 stdout 的 `[PORT]` 行连上去跑一条请求；偏好写成 `off` 再开一次，那一行明说 `listening=0`，那个号上真的拒绝连接。
- 无窗口宿主：`mmdm.exe --session start` 起一台后台宿主、经控制端口跑一段读 `state` 的脚本，`--session stop` 收掉，端口不再答应、端口文件不在了。

反证改坏包、不改判据：删包内文档、删 / 掏空文案目录、把包里那个 GUI 换成 CLI、在数据根里预置一份 `control-port = off`，每条都必须红并点名改坏的是哪一样。

## 7. 打包门槛

`mise run pack` 在打 zip 之前跑 `tools/portable/check_portable.py` 的全部判据，所以解压出来连不上、或脚本入口不对，就打不出包。其中一条只在这里跑：脚本走 `python` 这个入口名，写在 `--` 之前的词被点名拒绝。

## 8. 便携数据落在哪

- 解到可写的位置，数据就在 exe 旁：`config/` `projects/` `cache/` `packages/`（最后一格是用户自己装的 CPython 发行版，解释器从它 import；包里没有这一格，运行期才建）。
- 解到不可写的位置（Program Files、只读介质）自动落到 `%LOCALAPPDATA%\MikuMikuDream`，打一条可见的 `[WARN]`，rc 仍是 0。
- `mmdm.exe --data-dir` 打印模式 / 数据根 / 四个子目录 / 为什么，并真的把目录建出来。逃生口：`$MMDM_DATA_DIR`（直接指定数据根）、`$MMDM_DATA_MODE=portable|user`（强制某一条路）。
- `config/` 里还住着控制端口那两份：`control-port`（偏好开关，一行 `on` / `off`，不在 = 默认开）与 `control-port.json`（GUI 起来时写的端口号、绑定地址、pid、三条限额；窗口正常关掉时删掉，崩了会留下）。

## 9. 依赖清单

- Qt 6.11.2（qtbase 与 qtdeclarative）：白名单在 `tools/portable/portable_common.py` 的 `QT_DLL_WHITELIST` / `QT_PLUGIN_WHITELIST` / `QT_QML_MODULES`。候选用 `windeployqt --dry-run --list relative`，环境由 `tools/runtime/deploy_qt.py` 自己造：`PATH` 只留 pin 的那一份 Qt 的 `bin` —— 吃调用者的 `PATH`，候选清单会随机器变。然后双向核对：白名单里每一条要么在候选里、要么在 `QT_EXTRA` 里有理由；它列的每一条要么在白名单里、要么在 `QT_DROPPED` 里有理由，多一条就红。不收 `sqldrivers/`、`translations/`、`qmltooling/`、`dxcompiler.dll`、`d3dcompiler_47.dll`、一切 Qt debug DLL。`platforms/qoffscreen.dll` 必须在白名单里并写明理由：GUI 在 `QT_QPA_PLATFORM` 为空时自己设 offscreen。
- CPython：兼容性 pin 是系列 `3.14`，唯一来源 `tools/runtime/verify_python_pin.py` 的 `PIN_SERIES`；同系列换 patch 放行。
- 随附的那一份：官方 embeddable `python-3.14.6-embed-amd64.zip`，身份是它自己的 sha256（`tools/runtime/python_embed.py` 的 `SHIPPED_VERSION` / `PUBLISHED_SHA256`），取回 `mise run fetch_python_embed`。
- 包内的解释器有两份：exe 里嵌的那一份（home = `<exe 目录>/python`），与外面的 agent exec 的那一份 `python/python.exe`。后者按 CPython 的规矩读它**加载到的 `python314.dll` 旁边**那份 `._pth`，而包里那两个 DLL 在包根 —— 所以包根有一份 `python314._pth` 给 stub 读，`python/` 那份是归档里的原样文件；两份都从 `tools/runtime/python_embed.py` 的 `package_search_path()` 渲染（标准库 zip、`python/`、`python/Lib/site-packages`、`python_scripts`），手写第二份就是第二个来源，所以没有手写的那份。两份的读者不是同一个程序：包根那份由库自带的 CPython 读，`python/` 那份由产品自己读（它把每行抄进 `module_search_paths`，遇到 `import` 行就拒），所以 `import site` 只写在包根那份。少了包根那份，搜索路径就按 landmark 猜：`python/Lib` 会压过 zip，连 encodings 都 import 不到。路径之外还有一件：`python.exe` 的加载器只在自己的 app 目录（`python/`）与进程的 DLL 目录里找依赖，而包根的 `Qt6Core.dll`、`MSVCP140.dll` 在上一级 —— 绑定里的 `add_dll_directory`（PySide6 自己会调）一旦发生，PATH 就不在搜索里了 —— 所以包根那份 `._pth` 带一行 `import site`，由 `python/sitecustomize.py` 把包根加进本进程的 DLL 目录。`tools/portable/check_portable_stub.py` 在净化环境里（PATH 只多包根）把 stub 真跑一次，判它 import 得到标准库、PySide6（QtCore 与 QtWidgets）、shiboken6 与库里的 `mmdm.i18n`，并判它报出来的搜索路径整个落在包内。`import site` 的代价是 site 会把用户自己的 site-packages 放上搜索路径、跑它的 `.pth` 行、再跑 `usercustomize`；`python/sitecustomize.py` 在 site 之后那一格把 `site.ENABLE_USER_SITE` 关掉（`usercustomize` 因此不跑）、把 `sys.path` 收成只剩包内的目录，于是机器上装了什么都不会被这个解释器 import 到。
- PySide6-Essentials 与 shiboken6：版本就是 Qt 的 pin（`tools/runtime/verify_qt.py` 的 `QT_VERSION`），ABI 必须 abi3。判据只有 `tools/runtime/verify_pyside6.py` 一份，读两处（wheel 装出来的 `METADATA` 与包自己写的 `__version__`），只改一处逃不掉；configure 期由 `cmake/mmdm_python.cmake` 的 `mmdm_assert_pyside6_pin` 调它，非 0 即红，打包期 `tools/runtime/deploy_pyside6.py` 再判一次。装什么在 `tools/runtime/pyside6_wheels.py`：wheel 文件名带版本（与 pin 对账）、sha256 与大小记在那里，取回 `mise run fetch_pyside6` 把两份 wheel 原样解进 `$MMDM_PYTHON_ROOT` 的 site-packages（不经 pip，同一份 wheel 解出同样的字节），离线机器把 wheel 放进 `$MMDM_PYSIDE6_WHEEL_DIR`（默认 `.local/pyside6`）。包里只收绑定的 Python 侧（模块、`.pyd`、`pyside6.abi3.dll` 与 `shiboken6.abi3.dll`、`METADATA`/`WHEEL`/`licenses`），wheel 自带的 Qt（DLL、插件、QML、翻译、ICU 数据）剪掉：那几个 DLL 名字在 exe 起来时已经在内存里，wheel 的那一份永远不会是内存里的那一份，逐条理由在 `tools/runtime/deploy_pyside6.py` 的 `PYSIDE6_DROPPED`，打包时两向核（表里每条都在 wheel 里命中、wheel 里每个文件都有决定）。这一版由 `tools/portable/check_portable.py` 真跑一遍判：包内 `import PySide6` 报 `qVersion()` 等于 pin、`QLibraryInfo` 的前缀落在包内、导入的模块来自包内的 site-packages；跑不通就退回整份 wheel。许可 LGPL-3.0-only：正文 `licenses/Qt-LGPL-3.0.txt`，源码获取途径写进包内 `licenses/Qt-SOURCE-OFFER.txt`。Windows 的 wheel 自带 `LicenseRef-Qt-Commercial.txt`，各随包一份；manylinux 的 wheel 不带任何许可文件（实测 0 个），那边改出一份记录 `licenses/PySide6-LICENSE.txt` 与 `licenses/shiboken6-LICENSE.txt`，正文是那份 wheel 自己的 `METADATA` 里写的许可表达式加上「全文在哪、这份 wheel 的 sha256 是多少」。要的 Qt 模块不在这份 Qt 里的那几份绑定（`qtsvg`、`qttools`：钉住的安装只有 qtbase 与 qtdeclarative）不随包，逐条理由在 `PYSIDE6_DROPPED_BY_NAME`。
- VC++ 运行库：取自 `[VS]\VC\Redist\MSVC\<工具集>\x64\Microsoft.VC*CRT\`。版本规则：不旧于工具集（主版本相同、次版本不低于），全包每个名字恰好一份；来源写进 `manifest.json` 的 crt 一节，用相对形态，构建机的绝对路径不进包。可分发只限 `[VS]\VC\redist` 下那一份、不许修改、不许带 `debug_nonredist`；app-local 部署在这条规则内是允许的。没有安装器，所以这些 DLL 的维护与安全更新由发布者承担：换工具链就重新取一份、重跑打包与净化验收。若将来许可收紧，如实改成「要求用户安装 VC++ Redistributable」并写进包内说明与本文件。

## 10. 手工跑

    mise run pack
    <python> tools\pack_portable.py --exe-dir build\portable-build
    <python> tools\check_portable.py --root build\dist\stage\MikuMikuDream-<版本>-win64-portable
    <python> tools\check_portable.py --root <包树> --self-test      # 每条反证在副本上真跑一遍

## 11. 发布

`release` 工作流只有手动触发这一条路：输入发布号 `v<版本>`，它必须等于顶层 `CMakeLists.txt` 里 `project(... VERSION ...)` 的那个值，不等就在第一步红。Windows 与 Linux 各自 `mise run pack` 出包、跑 `full` 与 `self-test` 两档；两边都绿才把两个归档挂到同名 GitHub Release 上。发什么号由仓库所有者定，工作流不推它。

Linux 那一半跑在 `ubuntu-24.04` 上（不是 `ubuntu-latest`）：归档承诺的发行版底线就是那一档的 glibc 与 ICU，换更新的镜像等于悄悄抬高底线。镜像上缺的 OpenGL / xkbcommon / ICU 开发文件由工作流自己 apt 装。
