#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包的**共享事实**：包内布局、Qt 白名单、CRT 文件集、许可清单、可复现 zip 的写法。

为什么单独一个文件：这些常量会被**不止一处**用到（打包脚本 pack_portable.py 与判据脚本
check_portable.py，还有测试）。两处各写一份的话，「包里少了什么」与「打包时放了什么」迟早
说的是两件事 —— 于是「缺一个必需文件」这种毛病永远判不出来。

**这个文件里没有可以自己漂的数字**：版本号来自 `tools/verify_python_pin.py` / 顶层 CMakeLists /
`tools/verify_qt.py`，Qt 白名单来自 `windeployqt --list relative` 的**实测**（交叉核对写在
`tools/deploy_qt.py` 里），CRT 文件集来自发布包自己的文档（`docs/build/portable.md` 有出处）。
"""
import io
import json
import os
import re
import subprocess
import sys
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import api_doc       # noqa: E402 —— 包内那份 Python API 文档的渲染与判据（唯一一份形状）
import api_doc_internal  # noqa: E402 —— 包内那份内部算子清单：与那份文档同一个渲染函数，换一个过滤器
import control_port_doc  # noqa: E402 —— 包内那份控制端口文档的渲染与判据（与那两份同一形状）
import dsh_root  # noqa: E402 —— 仓库根（.dsh/ 寻址的唯一实现也认这个）
import skill_doc     # noqa: E402 —— 包内那份 SKILL 的渲染与判据（与那份文档**同一趟**产出）

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节）

REPO_ROOT = dsh_root.REPO_ROOT

# ============================ 包内布局（判据的锚） ============================

#: manifest 的 schema（改结构就改它；判据按 schema 拒绝别的形状）。
MANIFEST_SCHEMA = "mmdm.portable_package/1"
#: 与 zip 同级、**不进包**的构建信息（生成时间这类不参与可复现性的字段只住在这里）。
BUILD_INFO_SCHEMA = "mmdm.portable_build_info/1"

CLI_BUILD_NAME = "mmdm.exe"
GUI_BUILD_NAME = "mmdm_gui.exe"
#: 包内的名字：CLI 保持 mmdm.exe；GUI 改成**一个显而易见的入口** MikuMikuDream.exe（用户故事 2）。
CLI_PACKAGE_NAME = "mmdm.exe"
GUI_PACKAGE_NAME = "MikuMikuDream.exe"
#: (构建目录里的名字, 包里的名字)，顺序 = 复制顺序。
EXE_MAP = ((CLI_BUILD_NAME, CLI_PACKAGE_NAME), (GUI_BUILD_NAME, GUI_PACKAGE_NAME))

PYTHON_DIR = "python"
MANIFEST_NAME = "manifest.json"
README_NAME = "README.txt"
#: 运行期自己会建的数据目录（解压之后的副本里出现它们是**对的**，不算多出来的文件）。
RUNTIME_DIRS = ("config", "projects", "cache")

#: mcp 那个前端随包走的那几份（包装程序 + 两个 shim，票 07/08 放进仓库的那一批）。
#: 它们**不是第三方文件**：Qt 的部署白名单一个字都不动（那不是它管的事），进的是下面那张随包文本表 ——
#: 包内清单与部署白名单的双向对账就是从它长出来的。**bash 那一份的字节就是它的可执行性**，所以是按
#: 字节搬（copy_shipped_text_files），不是渲染（见 mcp/.gitattributes）。
MCP_DIR = "mcp"
MCP_FILES = ("mmdm-mcp.py", "mmdm-mcp", "mmdm-mcp.ps1")

# ============================ Qt 白名单（票 03） ============================

#: 收哪些 Qt 运行库：窗口自己的 Core/Gui/Network/OpenGL，加上窗口 import 的那一条 QML 导入链（dumpbin 在
#: pin 的那份安装上逐枚量过）。别的样式模块（Imagine/Material/Universal/FluentWinUI3）不在里面。
QT_DLL_WHITELIST = (
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Network.dll", "Qt6OpenGL.dll",
    "Qt6Qml.dll", "Qt6QmlMeta.dll", "Qt6QmlModels.dll", "Qt6QmlWorkerScript.dll",
    "Qt6Quick.dll", "Qt6QuickTemplates2.dll",
    "Qt6QuickControls2.dll", "Qt6QuickControls2Impl.dll",
    "Qt6QuickControls2Basic.dll", "Qt6QuickControls2BasicStyleImpl.dll",
    "Qt6QuickControls2Fusion.dll", "Qt6QuickControls2FusionStyleImpl.dll",
    "Qt6QuickLayouts.dll",
    "Qt6QuickDialogs2.dll", "Qt6QuickDialogs2Utils.dll", "Qt6QuickDialogs2QuickImpl.dll",
    "Qt6LabsFolderListModel.dll",
)

#: QML 模块（<Qt 根>/qml 下的目录）：窗口 import 的那几个，一个模块整份收（qmldir、它的 .qml 与它的
#: release 插件 DLL），debug 变体不收。别的样式模块（Imagine/Material/Universal/FluentWinUI3）不收。
QT_QML_MODULES = (
    "QtQml", "QtQml/Models", "QtQml/WorkerScript",
    "QtQuick", "QtQuick/Window", "QtQuick/Templates",
    "QtQuick/Layouts",
    "QtQuick/Controls", "QtQuick/Controls/impl",
    "QtQuick/Controls/Basic", "QtQuick/Controls/Basic/impl",
    "QtQuick/Controls/Fusion", "QtQuick/Controls/Fusion/impl",
    "QtQuick/Dialogs", "QtQuick/Dialogs/quickimpl",
    "Qt/labs/folderlistmodel",
)

#: 模块里还带子目录的那几处：QtQuick.Dialogs 的实现文件住在 quickimpl/qml/ 下（模块的 qmldir 按名字指向
#: 它们），所以那几份 .qml 随模块一起收。别的样式目录（+Imagine/+Material/+Universal）不收 —— 这一扇窗
#: 设的是 Fusion。
QT_QML_MODULE_SUBDIRS = {
    "QtQuick/Dialogs/quickimpl": ("qml", "qml/+Fusion"),
}

#: 收哪些插件（目录 -> 文件名）。**逐条**列，不用通配：多收一个就等于没按白名单收。
QT_PLUGIN_WHITELIST = (
    # 两个平台插件，不是一个 
    #   qwindows.dll   —— 真窗口（用户双击起来的那条路）；
    #   qoffscreen.dll —— **无头**那条路：本仓的 GUI 在 QT_QPA_PLATFORM 为空时**自己**设 offscreen
    #                     （src/gui/main.cpp：票 12 的决定），而票 09 的验收正要在净化环境里无头出图。
    # 实测（净化环境里跑解压副本）：只收 qwindows.dll 时装出来的包**起不来** ——
    #   qt.qpa.plugin: Could not find the Qt platform plugin "offscreen" in ""
    #   Available platform plugins are: windows.
    # 而 windeployqt --list relative **不会列 qoffscreen.dll**（它只列默认平台那一个）
    # ⇒ 这一条就是 QT_EXTRA 里那条"白名单比 windeployqt 多，但写清了理由"的条目。
    ("platforms", ("qwindows.dll", "qoffscreen.dll")),
    ("imageformats", ("qgif.dll", "qico.dll", "qjpeg.dll")),
    ("generic", ("qtuiotouchplugin.dll",)),
    ("tls", ("qcertonlybackend.dll", "qschannelbackend.dll")),
    ("networkinformation", ("qnetworklistmanager.dll",)),
)

#: 白名单里**windeployqt 不会列**的那些（它只列默认平台/默认插件集）。
#: 交叉核对允许白名单比它多，但多出来的每一条都要在这里有理由 —— 否则红。
QT_EXTRA = {
    "platforms/qoffscreen.dll":
        "the headless path needs it: this repository GUI sets offscreen itself when QT_QPA_PLATFORM is empty (src/gui/main.cpp, "
        "the decision of ticket 12), and the sanitized-environment acceptance of ticket 09 is exactly headless rendering. windeployqt only lists qwindows.dll for the default platform. "
        "Measured: without collecting it the package produced this way **will not start** (Could not find the Qt platform plugin \"offscreen\"）。",
    "qml/":
        "the QML modules (QT_QML_MODULES) are what `import QtQuick.Controls` resolves to at run time, and they come from the "
        "pinned Qt install (tools/verify_qt.py pins each module's qmldir and plugin). windeployqt does not list them for the "
        "packaged exe because that QML is compiled into the executable's own resources, so the tool never sees those "
        "imports and the file set comes from the pinned install instead. Measured: the staged package with these files next "
        "to the exe resolves the imports and selects the Fusion style.",
}

#: QML 窗口链接的那一族 bin DLL：windeployqt 只对它看得见的那几条导入列一部分，模块插件导进来那几枚它不列。
#: 一条理由写一次，不逐名复制（判据按前缀认 QT_EXTRA 的目录形态，见 tools/deploy_qt.py）。
QT_QML_RUNTIME_DLLS = (
    "Qt6OpenGL.dll", "Qt6Qml.dll", "Qt6QmlMeta.dll", "Qt6QmlModels.dll", "Qt6QmlWorkerScript.dll",
    "Qt6Quick.dll", "Qt6QuickTemplates2.dll", "Qt6QuickControls2.dll", "Qt6QuickControls2Impl.dll",
    "Qt6QuickControls2Basic.dll", "Qt6QuickControls2BasicStyleImpl.dll",
    "Qt6QuickControls2Fusion.dll", "Qt6QuickControls2FusionStyleImpl.dll",
    "Qt6QuickLayouts.dll",
    "Qt6QuickDialogs2.dll", "Qt6QuickDialogs2Utils.dll", "Qt6QuickDialogs2QuickImpl.dll",
    "Qt6LabsFolderListModel.dll",
)
QT_QML_RUNTIME_REASON = (
    "the QML window's import chain (Qt6Quick's import table is QmlMeta/QmlModels/OpenGL; the Controls2 style plugins "
    "import their own module DLLs). windeployqt lists these only for a program that links Quick, which is what the "
    "package's GUI does. They come from the pinned install (tools/verify_qt.py). Measured: the staged package with these "
    "DLLs starts the QML window in a sanitized environment.")
QT_EXTRA.update({name: QT_QML_RUNTIME_REASON for name in QT_QML_RUNTIME_DLLS})

#: windeployqt 会列出来、我们**明确不收**的东西 —— 每一条都要写清理由（否则下一个读的人只能猜）。
#:
#: 票 15 改过这一份 windeployqt 的候选清单**由它看到的 PATH 决定**（它靠 PATH 解析依赖），
#: 而实测那多出来的 dxcompiler.dll **不是 pin 的那一份 Qt 带出来的**（$QT/bin 里没有它）——
#: 它是 windeployqt 从 PATH 上别的东西里找到的（"D:\Program Files\Video2X Qt6"、Windows SDK 的
#: bin）。所以 "dxcompiler.dll" 这一条**按名字留着**（windeployqt 仍可能在某些环境下列它，那时它
#: 必须有去处，否则打包红），但**判据不再依赖它出现**：tools/deploy_qt.py 的 windeployqt_env()
#: 把 PATH 收成只有 pin 的那一份 Qt 的 bin，于是清单与机器无关。
QT_DROPPED = {
    "dxcompiler.dll":
        "it does **not** come from the pinned Qt (it is not in $QT/bin on this machine; windeployqt found it on the PATH in "
        "another Qt / in the Windows SDK), and it cannot be obtained from the pinned install either; measured, Qt6Gui only imports "
        "d3d11/dxgi/dx12 from the system and there is no standalone RHI plugin. Whether its absence is acceptable is judged by the "
        "**rendering** in the sanitized environment (tickets 03 / 09), not by reasoning. It is kept by name because windeployqt may still list it under some environments -- and at that moment "
        "it has to have a destination, otherwise packaging goes red (it no longer showing up does not matter: the tool PATH is pinned).",
    "sqldrivers/":
        "we do not need Qt SQL: outside the whitelist, the whole directory is not collected (that saves both size and attack surface).",
    "translations/":
        "not collected (outside the whitelist): the Qt install does not even have catalogs.json and windeployqt WARNs about it itself.",
    "qmltooling/":
        "not collected: those are the QML debugger/profiler plugins, and a debugger plugin in a released package is attack surface.",
    "Qt6QuickShapes.dll":
        "windeployqt lists it for a program that links Quick, but nothing in the package loads it: the one QML file among the "
        "collected modules that imports QtQuick.Shapes (QtQuick/Controls/Basic/SelectionRectangle.qml) needs a selection model "
        "this window never sets, the Shapes module itself is not collected (see the qml/ entry), and the only Qt DLL that "
        "imports it is the design-helpers one, which is not collected either. Measured: the staged package starts the QML "
        "window and draws its viewport without it.",
    "qml/":
        "only the modules in QT_QML_MODULES are collected; every other QML module directory stays out (the other styles, "
        "Effects, Layouts, LocalStorage, Particles, Shapes, VectorImage, designer). windeployqt does not list QML files for "
        "the packaged QWidget exe at all.",
}

#: 包里**绝不许**出现的 Qt 文件/目录（白名单之外 + debug 构建的产物）。
QT_FORBIDDEN_DIRS = ("sqldrivers", "translations", "qmltooling", "scenegraph", "assetimporters")
QT_FORBIDDEN_NAMES = ("dxcompiler.dll", "d3dcompiler_47.dll")
# ============================ VC++ 运行库（票 04） ============================

#: app-local 的文件集（按实测依赖集合；出处见 docs/build/portable.md）。
CRT_FILES = ("MSVCP140.dll", "MSVCP140_1.dll", "MSVCP140_2.dll",
             "VCRUNTIME140.dll", "VCRUNTIME140_1.dll")
#: 全包只许有一份的族（同名不同副本不可能都加载 —— 票 04 的坑）。
CRT_SINGLETON_PATTERNS = ("vcruntime*.dll",)

#: Microsoft 的可分发条件（文档里必须带出处）。
REDIST_DOC_URL = "https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files"

# ============================ 许可（票 07） ============================

#: 包内路径 -> 来源。来源写法：repo:<相对路径> / python:<归档里的成员名> / generated:<键>。
LICENSE_ENTRIES = (
    ("licenses/Qt-LGPL-3.0.txt", "repo:licenses/Qt-LGPL-3.0.txt"),
    ("licenses/Qt-GPL-3.0.txt", "repo:licenses/Qt-GPL-3.0.txt"),
    ("licenses/LICENSE", "repo:LICENSE"),
    ("licenses/THIRD_PARTY_NOTICES", "repo:THIRD_PARTY_NOTICES"),
    ("licenses/Python-PSF-LICENSE.txt", "python:LICENSE.txt"),
    ("licenses/Qt-SOURCE-OFFER.txt", "generated:qt-source-offer"),
)

#: 包里出现的**第三方组件**（THIRD_PARTY_NOTICES 里必须逐条有对应条目 —— 票 07 的判据）。
#: 值是「怎么认出它」：包内路径前缀 / 文件名里的片段。
THIRD_PARTY_COMPONENTS = (
    ("Qt", ("Qt6", "platforms/", "styles/", "imageformats/", "generic/", "tls/",
            "networkinformation/")),
    ("CPython", ("python/", "python3", "python314")),
    ("Microsoft Visual C++ runtime", ("MSVCP140", "VCRUNTIME140", "vcruntime140")),
)

# ============================ 可复现 zip（票 08） ============================

#: 钉死的 mtime。zip 格式能表示的最小时间是 1980-01-01 00:00:00 —— 用常量而不是源码提交时间：
#: 后者在**没有 git** 的机器上取不到，于是同一份源码会打出两个不同字节的包（「逐字节可复现」
#: 要的是「任何人重跑都一样」，不是「这台机器上一样」）。
ZIP_MTIME = (1980, 1, 1, 0, 0, 0)
ZIP_COMPRESSION = zipfile.ZIP_DEFLATED
ZIP_COMPRESS_LEVEL = 9
#: 固定压缩级别之后，deflate 的输出只由输入字节决定（无时间戳、无内存地址、无字典外状态）。
ZIP_CREATE_SYSTEM = 0   # MS-DOS：跨平台可复现的那一个取值


# ============================ 小工具 ============================

sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节）


def read_json(path):
    with io.open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


# ============================ 随包文本文件（那张表的读法） ============================

#: 暂存区里**渲染出来的文本**住在哪：打包脚本在自己的暂存根上写一份 .gitattributes（见
#: tools/pack_portable.write_staging_attributes），规则是 text eol=lf —— 判据用 git check-attr
#: text eol -- <那份文件> 核它（谁被记了字节，就给谁一条确定行尾的规则）。
#: **刻意不做仓库根通配**：那份文件不是仓库里的文件，它是被记账的**包内字节**（sha 进
#: manifest.json），规则住在它旁边的那棵树里。
STAGING_ATTRIBUTES_NAME = ".gitattributes"
STAGING_ATTRIBUTES_RULE = "* text eol=lf"

#: 界面文案目录按**用户的区域**选语言。打包器要从包里那个二进制读回菜单名（README 那一节），读回来
#: 的每个字节都会进包 —— 所以「用哪种语言读」必须是每次渲染**显式点名**的，而不是从环境里继承：包里
#: 每一种语言都要各渲染一份（读者按自己的区域选），钉一种语言会把这件事变成摆设。共享的净化环境里
#: **一个语言 / 区域都不许留**（见 render_env）。
I18N_LANGUAGE_ENV = "MMDM_UI_LANG"
I18N_CATALOG_REL = "i18n/catalog.tsv"


def catalog_rows(path=None):
    """界面文案目录 -> {(key, lang): text}（插入顺序 = 文件里的行序）。

    形状的唯一一份读法（窗口那一侧 src/gui/i18n.cpp 读的是同一份形状，tests/test_82 钉的也是它）：
    '#' 注释与空行忽略，数据行是三个 TAB 分隔的字段 key<TAB>lang<TAB>text，值里不许有 TAB / 换行 /
    双引号（目录是逐行的文本）。

    两件**不许悄悄接受**的事，各自点名是哪一行、为什么：
      * 目录不在 ⇒ 抛（点名路径与取法）：包里该有哪几种语言、README 的每一句长什么样，都由它说了算；
      * 有一行不像数据行 ⇒ 抛（点名行号、拿到几个字段、那一行）。把坏目录当成「少几句」，
        就是让打包器悄悄少渲染一份 —— 那正是这条判据要挡住的事。
    """
    path = path or os.path.join(REPO_ROOT, I18N_CATALOG_REL.replace("/", os.sep))
    if not os.path.isfile(path):
        raise ValueError(
            "the language catalog is not there: %s -- it is the only source of the interface text (the window reads it at run time, "
            "the packer renders one README per language out of it) and it cannot be guessed: it is in the repository, "
            "git show master:%s" % (path, I18N_CATALOG_REL))
    with io.open(path, encoding="utf-8", errors="strict") as handle:
        rows = handle.read().split(chr(10))
    table, problems = {}, []
    for number, row in enumerate(rows, 1):
        if not row.strip() or row.startswith("#"):
            continue
        fields = row.split(chr(9))
        if len(fields) != 3:
            problems.append("line %d: got %d TAB separated fields (expected 3: key<TAB>lang<TAB>text), %r"
                            % (number, len(fields), row[:60]))
            continue
        key, language, text = fields[0].strip(), fields[1].strip(), fields[2]
        if not language:
            problems.append("line %d: the language field is empty (expected key<TAB>lang<TAB>text), %r"
                            % (number, row[:60]))
            continue
        table[(key, language)] = text
    if problems:
        raise ValueError("the shape of the language catalog %s does not match what it declares itself: %s"
                         % (path, "; ".join(problems)))
    return table


def catalog_languages(catalog_path=None):
    """包内那份语言目录里声明了哪几种语言 —— **按目录自己声明的形状读**（见 catalog_rows）。

    返回的顺序是**语言在目录里第一次出现的顺序**（目录自己把行排成 en 在 zh 前面），所以
    「哪一种语言的 README 叫 README.txt」也是目录说了算 —— 工具里没有第二份语言名单。

    目录不在 / 有一行不像数据行 ⇒ 抛（catalog_rows 点名路径与行号）。不知道有哪几种语言就不能
    只出一种：那是让打包器悄悄少渲染一份，正是这条判据要挡住的事。
    """
    order = []
    for _key, language in catalog_rows(catalog_path):
        if language not in order:
            order.append(language)
    if not order:
        raise ValueError("the language catalog %s holds not a single data line (it declares the shape but gives no content)"
                         % (catalog_path or os.path.join(REPO_ROOT, I18N_CATALOG_REL.replace("/", os.sep))))
    return tuple(order)


def package_languages():
    """包里要**各渲染一份**的那些语言 —— 唯一的一份来源是那份语言目录。

    目录不在就抛（见 catalog_languages）：「包里每一种语言都要有一份」这句话的主语是目录，工具里
    不许有第二份语言名单，也不许在目录缺了的时候悄悄退化成一种。
    """
    return catalog_languages()


def readme_name(language, languages=None):
    """那一种语言的 README 在包内的路径：第一种语言仍是 README.txt（用户解开包就看到它），
    其余按语言分文件。"""
    languages = tuple(languages or package_languages())
    if languages and language == languages[0]:
        return README_NAME
    return "README.%s.txt" % language


def readme_versions(languages=None):
    """包里应有的 README 版本（每种语言一份）。"""
    languages = tuple(languages or package_languages())
    return tuple(readme_name(language, languages) for language in languages)


def render_env(language, extra=None):
    """**点名一种语言**去读包内二进制时用的环境。

    语言是参数而不是共享默认：不点名就渲染 ⇒ 那份产物会跟着构建机的区域走，而「构建机的区域进了包」
    正是要消灭的那件事（所以这里宁可抛，也不替调用方猜一种）。extra 仍可覆盖（判据要能故意造别的）。
    """
    if not str(language or "").strip():
        raise ValueError("render_env() has to name the language: one render produces one language, and without naming it it follows the build machine region")
    values = {I18N_LANGUAGE_ENV: str(language)}
    values.update(extra or {})
    return purified_env(values)


#: 随包文本文件（渲染出来的那几份 + 将来按字节搬进来的）：包内路径 -> 放法 / 清单组件 / **理由**。
#: 这张表是唯一一份清单 ：摆文件（tools/pack_portable.py 的 place_text_files）、包内清单的组件名
#:   与 text_files 一节、部署白名单的双向核对（tools/check_portable.py 的 check_text_files）、以及判据的
#:   必需项清单，四处都只读它 —— **加一份随包文本只在这张表里加一行**。每一种语言的 README 都在里面
#:   （语言那份名单由 package_languages() 给，不在这里手抄）。
PACKAGE_TEXT_FILES = (
    dict(path=api_doc.API_DOC_PATH, origin="generated:" + api_doc.GENERATED_API_JSON_DOC,
         component="docs",
         why="the Python API document inside the package: the rendered result of the machine-readable exit of the window program in the package"
             "(MikuMikuDream.exe --api-json), which is the copy that reports every layer this version has -- the module"
             " surface (how a call is written, one section per entry, the four refusals and the exit-code semantics), the window program's own module, what"
             " an ordinary answer carries, the two previews, plus **one section per visible operator**. A user can read it"
             " right after unpacking, without going online."),
    #   内部算子清单：与上面那份文档**同一趟、同一个出口**、同一个渲染函数，只换一个过滤器（只留
    #   Internal）。它排在那份文档后面：payload 是这一趟第一次读出口时缓存下来的，place_text_files
    #   不会为它再跑一次 --api-json。它是那另一半的名单，但它明写自己不是承诺。
    dict(path=api_doc_internal.API_INTERNAL_DOC_PATH,
         origin="generated:" + api_doc_internal.GENERATED_API_JSON_INTERNAL_DOC,
         component="docs",
         why="the list of the operators this build registers without listing them, in the same directory and the same shape as the Python API document: the heading, the sentence, the parameter table and one line that says which inputs a call may write, all rendered from the same machine-readable exit of the package's window program, in the same packaging pass as the three documents beside it. It is not a compatibility promise: those names may be renamed or removed without the export's schema number moving, so a script may not lean on it across a version -- a reader who needs a promise reads ./PYTHON-API.md, and a developer who wants this list without packaging it runs mise run api-internal."),
) + (
    # 票 10 SKILL：与上面那份文档**同一趟生成、同一个出口**渲染出来的第二份文档，写的是简介 +
    #   指向那份文档的**行号区间**（一行一节），自己不含表。它排在那份文档后面：place_text_files 在
    #   一趟里先渲染文档，再把**同一串字节**交给它去数行号（两处不会各自数一遍）。
    dict(path=skill_doc.SKILL_DOC_PATH, origin="generated:" + skill_doc.GENERATED_SKILL_DOC,
         component="docs",
         why="the document an agent reads first, next to the Python API document: the name and the description a harness directory shows, an introduction, and the pointers into ./PYTHON-API.md as line ranges (one line per section of it, no table of its own). Both are rendered in the same packaging pass from the same machine-readable exit of the package's window program, so the pointers cannot drift from the document beside them."),
) + (
    # 票 04：第三份包内文档 —— 与上面两份**同一趟、同一个出口**（mmdm --api-json 的 control_port 那一块
    #   ＋并排的散文源 tools/control_port_prose.md）。它排在那两份之后：渲染它只需要 payload，而
    #   payload 是这一趟第一次读出口时就缓存下来的（place_text_files 不会为它再跑一次 --api-json）。
    dict(path=control_port_doc.CONTROL_PORT_DOC_PATH,
         origin="generated:" + control_port_doc.GENERATED_CONTROL_PORT_DOC,
         component="docs",
         why="the control port's own document, in the same directory as the Python API document and the skill: the wire that lets any script on this machine drive the session in front of the user -- how to find the port number, the shape of one conversation, how to write a request, one section per request, what a response looks like, queueing and busy, control-class requests and kill, the exit codes, what a wrong request gets, and the three facts (no authentication, loopback only, not a security boundary). Without it a client author can only read the implementation. It is rendered from the same machine-readable exit of the package's window program, in the same packaging pass as the two documents beside it."),
) + tuple(
    # 票 10 agent 那一面（包装程序 + 两个 shim）随包走：用户只把这一层放进 PATH。按字节搬 ——
    #   这两份 shim 的字节就是"跑得起来"本身（bash 那一份在 CRLF 下第一个换行就断）。
    dict(path="%s/%s" % (MCP_DIR, name), origin="repo:%s/%s" % (MCP_DIR, name), component=MCP_DIR,
         why="the agent front end that ships with the package (the wrapper program or one of its two shims): it is a client of the control port and finds the package it lives in by itself, so the user only has to put this folder on PATH. Copied byte for byte: those bytes are what makes it run, so it is neither rendered nor edited on the way in.")
    for name in MCP_FILES
) + (
    dict(path=I18N_CATALOG_REL, origin="repo:" + I18N_CATALOG_REL, component="app",
         why="the interface text catalog: tr() looks for it at <exe dir>/i18n/catalog.tsv, and the text of every language in the package lives in that one file"
             "(at run time the user region picks from it); without it every menu item in the window becomes a key -- worse than not shipping it."),
) + (
    #   The built-in scripts: a menu row points at one of them by that path under the data root, so the file
    #   itself is the name and the documentation. Copied byte for byte -- a re-rendered copy would no longer
    #   be the script this repository holds. A module that no menu row points at still gets its own line
    #   here when another script imports it: the package carries the directory, not a menu.
    dict(path="python_scripts/save_project.py",
         origin="repo:src/python_scripts/save_project.py", component="app",
         why="the built-in script behind the File menu's save row and the save branch of the close-the-window flow: it reads where the session already writes, asks for a path only when there is none, and then calls the save_project operator. Shipped byte for byte, in the directory the menu row names as a path under the data root."),
    dict(path="python_scripts/close_window.py",
         origin="repo:src/python_scripts/close_window.py", component="app",
         why="the built-in script behind the File menu's quit row: it reads the save point, asks the one question the three answers belong to, runs the save row when the answer is save, and closes the window otherwise. Shipped byte for byte, in the directory the menu row names as a path under the data root."),
    dict(path="python_scripts/timeline_probe.py",
         origin="repo:src/python_scripts/timeline_probe.py", component="app",
         why="the timeline driver an unattended run uses: it walks the cursor over a few frames, starts the playback, lets two beats go by, reads the playback cell and puts the cursor back. Every step is an operator call, so the run prints the same per-call facts as any other script. Shipped byte for byte, in the directory the data root carries."),
    dict(path="python_scripts/gizmo_probe.py",
         origin="repo:src/python_scripts/gizmo_probe.py", component="app",
         why="the gizmo driver an unattended run uses: it selects a bone, reads where that bone lands on the screen, presses there, drags one step, lets go and reads the pixel again. Every step is an operator call. Shipped byte for byte, in the directory the data root carries."),
    dict(path="python_scripts/gizmo_window.py",
         origin="repo:src/python_scripts/gizmo_window.py", component="app",
         why="the same gizmo drive with a flush named after each edit: it is the arm that reads the picture the window hands over after every step. Shipped byte for byte, in the directory the data root carries."),
) + tuple(
    dict(path=readme_name(language), origin="generated:readme", component="app",
         why="the %s language copy of the README: the interface text is split per language and the reader picks the one for their region"
             "(the names in that section come from the menu listing the packaged binary reports itself in that language, so they are verbatim identical)." % language)
    for language in package_languages())

def text_file_top(rel):
    """包内路径的那一层目录（顶层文件返回空串 —— 它们不进白名单的双向核对范围）。"""
    return rel.split("/", 1)[0] if "/" in rel else ""


TEXT_FILE_TOPS = tuple(sorted({text_file_top(entry["path"])
                             for entry in PACKAGE_TEXT_FILES if text_file_top(entry["path"])}))


def text_file_entry(rel):
    """那张表里对应这一条包内路径的条目（没有就是 None）。"""
    for entry in PACKAGE_TEXT_FILES:
        if entry["path"] == rel:
            return entry
    return None


def walk_files(root):
    """树里所有**文件**的相对路径（正斜杠，排序）。空目录不算。"""
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            found.append(os.path.relpath(full, root).replace("\\", "/"))
    return sorted(found)


def write_zip(root, out_path, names):
    """把 root 下的 names（相对路径，正斜杠）按**逐字节可复现**的方式打成 zip。

    四件事全钉死（缺一件就不是可复现的）：文件顺序（排序）、mtime（常量）、压缩级别、zip 元数据
    （create_system / external_attr / 不加 extra field）。**不写目录条目**：目录在解压时会自己出现，
    多写一条就多一个可以漂的字段。
    """
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", ZIP_COMPRESSION, allowZip64=False) as archive:
        for rel in sorted(names):
            full = os.path.join(root, rel.replace("/", os.sep))
            with open(full, "rb") as handle:
                data = handle.read()
            info = zipfile.ZipInfo(rel, date_time=ZIP_MTIME)
            info.compress_type = ZIP_COMPRESSION
            info.create_system = ZIP_CREATE_SYSTEM
            info.external_attr = 0
            info.internal_attr = 0
            archive.writestr(info, data, compress_type=ZIP_COMPRESSION,
                             compresslevel=ZIP_COMPRESS_LEVEL)
    return sha256_file(out_path)


def extract_zip(archive, dest):
    """解压（本仓库的 zip 里没有目录条目）。返回文件相对路径列表。"""
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        names = sorted(handle.namelist())
        for name in names:
            handle.extract(name, dest)
    return names


# ============================ 版本（两处独立读数） ============================

PROJECT_VERSION_RE = re.compile(
    r"^\s*project\s*\(\s*MikuMikuDream\s+VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)", re.M)


def project_version(root=REPO_ROOT):
    """顶层 CMakeLists 的 project(... VERSION x.y.z) —— 构建期烘进 -DMMDM_VERSION 的那一个。"""
    with io.open(os.path.join(root, "CMakeLists.txt"), encoding="utf-8", errors="replace") as handle:
        found = PROJECT_VERSION_RE.search(handle.read())
    return found.group(1) if found else None


EXE_VERSION_RE = re.compile(r"MikuMikuDream\s+([0-9]+\.[0-9]+\.[0-9]+)\s+\(tool version\)")


def exe_version_line(exe, timeout=120):
    """跑一次 CLI 的 --version，返回 (版本 或 None, 原始输出)。"""
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "cannot run %s: %s" % (exe, exc)
    blob = (proc.stdout or "") + (proc.stderr or "")
    found = EXE_VERSION_RE.search(blob)
    return (found.group(1) if found else None), blob


# ============================ 构建机的绝对路径（票 06 的判据） ============================

def machine_path_needles(root=REPO_ROOT, extra=()):
    """「包里不许有构建机绝对路径」要搜的针。

    宁可**具体**也不要宽：只搜这台机器上真实存在的那些前缀（仓库根、它的父目录、CPython 前缀、
    Qt 根、VC 可分发目录、用户目录），正反斜杠两种写法都搜。刻意**不**用「任何盘符路径」这种宽
    口径：那会把 Qt 官方二进制里可能带的构建路径也算成我们的错，判据就没人信了。
    """
    needles = set()

    def add(value):
        if not value:
            return
        value = os.path.normpath(value)
        if len(value) < 6:          # 太短的前缀（例如盘根）会到处命中
            return
        needles.add(value)
        needles.add(value.replace("\\", "/"))

    add(root)
    add(os.path.dirname(root))
    add(os.path.dirname(os.path.dirname(root)))
    add(os.environ.get("MMDM_PYTHON_ROOT"))
    add(os.environ.get("MMDM_QT_ROOT"))
    add(os.environ.get("VCToolsRedistDir"))
    add(os.environ.get("LOCALAPPDATA"))
    # 只到**这台机器**的用户目录，不收到它的父目录（父目录 = 「C 盘的用户根」）
    # 实测：Qt 官方二进制里带的是 Qt 自己构建机的 PDB 路径（RSDS 记录里那条
    # C:/Users/qt/work/qt/...），收父目录会把它们全判成「我们的构建机路径」—— 库自己的
    # 调试路径不是我们的错，那种判据只会训练人忽略红。收到本机用户目录这一级就够：
    # 我们烘进去的那条 home 一定在它下面。
    add(os.environ.get("USERPROFILE"))
    for value in extra:
        add(value)
    return sorted(needles)


def scan_for_machine_paths(tree, needles):
    """扫一棵树里的每个文件，找出含 needles 的那些。-> [{path, needle, offset, context}]

    读**字节**：exe / DLL 不是文本，判据不能只对文本文件生效（那个绝对路径就是烘在 exe 里的）。
    """
    hits = []
    encoded = [(needle, needle.encode("utf-8")) for needle in needles]
    for rel in walk_files(tree):
        full = os.path.join(tree, rel.replace("/", os.sep))
        try:
            with open(full, "rb") as handle:
                data = handle.read()
        except OSError as exc:
            hits.append({"path": rel, "needle": "(unreadable: %s)" % exc, "offset": -1, "context": ""})
            continue
        for needle, pattern in encoded:
            offset = data.find(pattern)
            if offset < 0:
                continue
            start = max(0, offset - 40)
            context = data[start:offset + len(pattern) + 40]
            hits.append({"path": rel, "needle": needle, "offset": offset,
                         "context": context.decode("utf-8", "replace")})
            break
    return hits


# ============================ dumpbin（传递闭包的判据） ============================

DUMPBIN_ENV = "MMDM_DUMPBIN"
#: 系统 DLL / UCRT 那一批：**不**由我们携带，缺了也不是问题（Windows 10+ 自带）。
SYSTEM_PREFIXES = ("api-ms-win-", "ext-ms-")
SYSTEM_DLLS = frozenset(name.lower() for name in (
    "kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "shell32.dll", "ole32.dll",
    "oleaut32.dll", "shlwapi.dll", "ws2_32.dll", "crypt32.dll", "bcrypt.dll", "ncrypt.dll",
    "dwmapi.dll", "uxtheme.dll", "comdlg32.dll", "comctl32.dll", "winmm.dll", "version.dll",
    "imm32.dll", "wtsapi32.dll", "netapi32.dll", "userenv.dll", "dnsapi.dll", "secur32.dll",
    "iphlpapi.dll", "mpr.dll", "authz.dll", "setupapi.dll", "d3d11.dll", "dxgi.dll", "d3d12.dll",
    "d2d1.dll", "dwrite.dll", "dcomp.dll", "opengl32.dll", "glu32.dll", "msvcrt.dll",
    "ucrtbase.dll", "kernelbase.dll", "ntdll.dll", "powrprof.dll", "propsys.dll", "d3d9.dll",
    "winspool.drv", "mswsock.dll", "windows.storage.dll", "twinapi.dll", "twinapi.appcore.dll",
    "d3dcompiler_47.dll", "dbghelp.dll", "cfgmgr32.dll", "gdiplus.dll", "msimg32.dll",
))


def _cache_tool_dir(cache):
    r"""CMakeCache 里那一套 MSVC 工具所在目录。

    先看 link.exe：编译器换成 clang-cl 之后 CMAKE_CXX_COMPILER 指向 PATH 上的 shim，不在 VS 里，
    而链接器仍然是 <VS>\VC\Tools\MSVC\<版本>\bin\Hostx64\x64\link.exe —— dumpbin 就住在它旁边。
    没有它才退回编译器路径（cl 的年月里编译器就在那里）。TYPE 也不固定（:FILEPATH 与 :UNINITIALIZED 都在用）。
    """
    found = {}
    if not os.path.isfile(cache):
        return ""
    with io.open(cache, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            for key in ("CMAKE_LINKER:", "CMAKE_CXX_COMPILER:"):
                if line.startswith(key):
                    found.setdefault(key, line.split("=", 1)[1].strip())
    for key in ("CMAKE_LINKER:", "CMAKE_CXX_COMPILER:"):
        if found.get(key):
            return os.path.dirname(found[key])
    return ""


def dumpbin_candidates(root=REPO_ROOT):
    """dumpbin.exe 的候选（按查找顺序）：$MMDM_DUMPBIN > 构建用的 MSVC 工具链 > 工具链解析 > 装了的 VS。"""
    found = []
    declared = os.environ.get(DUMPBIN_ENV)
    if declared:
        found.append(("$%s (given explicitly)" % DUMPBIN_ENV, declared))
    tool_dir = _cache_tool_dir(os.path.join(root, "build", "CMakeCache.txt"))
    if tool_dir:
        found.append(("the MSVC tool directory build/CMakeCache.txt was built with",
                      os.path.join(tool_dir, "dumpbin.exe")))
    try:
        import cmake_driver  # noqa: F401 —— 这台机器上 VS 装在哪只有那一份实现
        msvc_root = cmake_driver.toolchain().values.get("msvc_root", "")
    except Exception:  # noqa: BLE001 —— 解析不了不是这条判据的事：候选列表照旧往下走
        msvc_root = ""
    if msvc_root:
        found.append(("the MSVC tool directory tools/cmake_driver.py resolved",
                      os.path.join(msvc_root, "bin", "Hostx64", "x64", "dumpbin.exe")))
    base = r"C:\Program Files\Microsoft Visual Studio"
    editions = ("18", "17", "2022", "Community", "Professional", "Enterprise", "BuildTools")
    for edition in editions:
        roots = [os.path.join(base, edition, "VC", "Tools", "MSVC")]
        for instance in editions:
            roots.append(os.path.join(base, edition, instance, "VC", "Tools", "MSVC"))
        for tools in roots:
            if not os.path.isdir(tools):
                continue
            for version in sorted(os.listdir(tools), reverse=True):
                for host in ("Hostx64/x64", "Hostx64/x86", "Hostx86/x64"):
                    candidate = os.path.join(tools, version, "bin", *host.split("/"), "dumpbin.exe")
                    found.append(("VS %s %s" % (edition, version), candidate))
    return found


def find_dumpbin(root=REPO_ROOT):
    """(dumpbin 路径 或 None, 试过的候选)。"""
    tried = []
    for label, path in dumpbin_candidates(root):
        tried.append("%s -> %s" % (label, path))
        if path and os.path.isfile(path):
            return path, tried
    return None, tried


DEPENDENTS_RE = re.compile(r"^\s{4}([^\s]+\.(?:dll|exe|drv|ocx))\s*$", re.M | re.I)


def dumpbin_dependents(dumpbin, path, timeout=180):
    """dumpbin /dependents -> (导入的模块名列表, 原始输出)。跑不动就 ([], blob)。"""
    try:
        proc = subprocess.run([dumpbin, "/nologo", "/dependents", path],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "cannot run dumpbin: %s" % exc
    blob = (proc.stdout or "") + (proc.stderr or "")
    modules = [match.group(1) for match in DEPENDENTS_RE.finditer(blob)]
    return modules, blob


# ============================ 净化环境（票 09；票 06 起判据也用它） ============================
#
# 唯一实现在这里（票 06 之前它在 tests/portable_support.py 里）：验收（tests）与判据
# （tools/check_portable.py 的窗口路径）都要在**同一个**净化环境里跑产品 —— 两处各写一份
# KEEP_ENV 迟早漂，而"净化环境到底是什么"正是这条验收的**前提**：前提漂了，结论就没人信了。

#: 净化环境要保留的变量（Windows 自己需要的那几个）。**MMDM_* 一个都不留。**
KEEP_ENV = ("SystemRoot", "SystemDrive", "windir", "ComSpec", "PATHEXT", "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME", "TEMP", "TMP")


def purified_env(extra=None):
    """票 09 的净化环境 剥掉 PATH 上的 Qt / Python、清空所有 `MMDM_*`。

    extra 是**调用方自己**要加的东西（例如 $MMDM_FILE_DIALOG_ANSWERS 这条测试注入）——
    净化掉的是"机器上碰巧装了什么"，不是"这个测试要注入的东西"。
    """
    env = {name: os.environ[name] for name in KEEP_ENV if name in os.environ}
    # PATH 只留 Windows 自己那两个目录：Qt（.dsh/qt/**/bin）与 CPython 都不在上面。
    env["PATH"] = r"C:\Windows\system32;C:\Windows"
    for name in [name for name in env if name.startswith("MMDM_")]:
        del env[name]
    env["TEMP"] = env.get("TEMP") or os.environ.get("TEMP") or r"C:\Windows\Temp"
    env["TMP"] = env["TEMP"]
    env.update(extra or {})
    return env


def is_inside(path, tree):
    """path 是不是在 tree 里面（或就是它）。两边都 normcase/normpath 比 —— Windows 大小写不敏感。"""
    if not path or not tree:
        return False
    path = os.path.normcase(os.path.abspath(path))
    tree = os.path.normcase(os.path.abspath(tree))
    if path == tree:
        return True
    return path.startswith(tree.rstrip("\\") + os.sep)


def work_dir_outside(*excluded):
    """要一个**不在 excluded 里任何一棵树下面**的临时目录（"仓库外 / 包外"那条纪律的机器版本）。

    顺序：$TEMP > $TMP > tempfile.gettempdir()；每个候选都真的**建一次目录再删掉**（探测"能不能在
    这里做事"，不信属性）。全部候选都落在 excluded 里 ⇒ 返回 (None, 试过的候选) —— 调用方**红**，
    不许把"只能在仓库/包里干活"当成绿。
    """
    import tempfile
    tried = []
    candidates = []
    for name in ("TEMP", "TMP"):
        value = os.environ.get(name)
        if value:
            candidates.append(("%s=%s" % (name, value), value))
    candidates.append(("tempfile.gettempdir()", tempfile.gettempdir()))
    outside = [os.path.abspath(item) for item in excluded if item]
    for label, base in candidates:
        base = os.path.abspath(base)
        inside = [tree for tree in outside if is_inside(base, tree)]
        tried.append("%s -> %s%s" % (label, base, "(inside %s)" % inside[0] if inside else ""))
        if inside or not os.path.isdir(base):
            continue
        try:
            probe = tempfile.mkdtemp(prefix="mmdm-work-probe-", dir=base)
            os.rmdir(probe)
        except OSError as exc:
            tried.append("    creating a directory there and deleting it again: failed (%s)" % exc)
            continue
        return tempfile.mkdtemp(prefix="mmdm-portable-work-", dir=base), tried
    return None, tried


# ============================ 包内 README 的散文（票 02：按语言从目录取） ============================
#
# 为什么这一段是**生成**的，而且两个来源各管一半：
#   * 「怎么用」那一节的**显示文本**从**包内那个 exe** 自己报的菜单表里读（`python -` 读 `capability_table`）
#     —— 用户拿到包的第一件事是点菜单，
#     文档里写的名字与菜单里印的名字是两份的话迟早漂（"菜单是死项"那件事正是从包验收底下走过去的那一个）。
#     判据（tools/check_portable.py 的
#     check_readme_walkthrough）再把这一节与同一份报告**双向**对账：少一条、多一条、顺序不对、
#     哪一条没人话，都红。
#   * **散文本身**（每一节的标题、每一句引导语、每一条的说明）住在界面文案目录 i18n/catalog.tsv ——
#     与窗口里印的菜单名**同一份**来源，而且**按语言取**：README.txt（en）与 README.zh.txt（zh）
#     因此真的是两种语言。键从**稳定名**长出来（mmdm_action_*，不是中文显示文本），所以改一句措辞
#     不用碰代码。缺一列**不回落英文**：包里一种语言一份，回落就等于两份 README 又变成同一份
#     （由 readme_language_problems() 在打包时挡下，由 tests/test_82 在目录那一层挡下）。

#: README 那一族 key 的前缀（窗口那一族是 action. / menu. / …；这一族只有打包器读）。
README_KEY_PREFIX = "readme."
#: 「怎么用」那一节的三句散文。标题按语言取，所以它是 key，不是一个常量。
WALKTHROUGH_HEADING_KEY = "readme.walkthrough.heading"
WALKTHROUGH_LEAD_KEY = "readme.walkthrough.lead"
WALKTHROUGH_ORDER_KEY = "readme.walkthrough.order"
WALKTHROUGH_NOTE_PREFIX = "readme.walkthrough.note."
#: 每一行的形状："  - <显示文本> —— <人话>"。分隔符与行首两列相同：它们是**形状**，不是文案。
README_WALKTHROUGH_PREFIX = "  - "
README_WALKTHROUGH_SEPARATOR = " —— "

def readme_fills():
    """README 那几句里的**具名格子**（%version / %qt / %cpython）填什么 —— 生成与判据读的是同一份。

    这三个事实各自只有**一个**来源（顶层 CMakeLists / tools/verify_qt.py / tools/python_embed.py）。
    """
    import python_embed
    import verify_qt
    return {"version": project_version() or "", "qt": verify_qt.QT_VERSION,
            "cpython": python_embed.SHIPPED_VERSION}


def catalog_text(key, language, path=None):
    """目录里 (key, 语言) 那一句；**没有那一列就是 None**（调用方按"要红"处理）。

    刻意不做英文回落：README 每一种语言都得有那一句，回落只会让两份 README 长得一样。
    具名格子（%version / %qt / %cpython）在这里填上。
    """
    row = catalog_rows(path).get((key, language))
    if row is None:
        return None
    for name, value in readme_fills().items():
        row = row.replace("%" + name, value)
    return row


def readme_keys(path=None):
    """目录里 README 那一族的 key（排序后给出）—— README 的那一份来源就是它。"""
    return tuple(sorted({key for key, _language in catalog_rows(path)
                         if key.startswith(README_KEY_PREFIX)}))


def action_key_suffix(name, prefix="mmdm_action_"):
    """稳定名 -> key 的那一段后缀（`mmdm_action_view_physics` -> `view_physics`）。"""
    return name[len(prefix):] if name.startswith(prefix) else name


def walkthrough_note_key(action_name):
    """那一条的 key：从**稳定名**长出来（中文显示文本会变，稳定名不会）。"""
    return WALKTHROUGH_NOTE_PREFIX + action_key_suffix(action_name)


def readme_language_problems(languages=None, path=None):
    """README 那一族**每一条 key 都要有每一种语言**的那一列。-> [点名的行]（空 = 一致）

    缺一列 ⇒ 那一份 README 会回落成英文（或者印出 key 本身）—— 那是"两份 README 形同虚设"
    这件事换了个样子回来，所以打包时是**红**，不是回落。
    """
    languages = tuple(languages or package_languages())
    table = catalog_rows(path)
    lines = []
    for key in readme_keys(path):
        for language in languages:
            if (key, language) not in table:
                lines.append("[FAIL] %s has no %s row for %s: the %s copy of the README would fall back to English"
                             " (one README per language, every sentence in its own language)"
                             % (I18N_CATALOG_REL, language, key, language))
    return lines


def walkthrough_notes_problems(action_names, languages=None, path=None):
    """目录里那几句人话与动作清单**双向**对账：清单里多一项而没有那一句 ⇒ 红；多一句而没有那一项 ⇒ 也红。"""
    languages = tuple(languages or package_languages())
    lines = []
    asked = {walkthrough_note_key(name) for name in action_names}
    present = {key for key in readme_keys(path) if key.startswith(WALKTHROUGH_NOTE_PREFIX)}
    for key in sorted(asked - present):
        lines.append("[FAIL] that README section has no plain sentence for %s (the menu just gained an entry => "
                     "%s has to follow)" % (key, I18N_CATALOG_REL))
    for key in sorted(present - asked):
        lines.append("[FAIL] %s has %s but the action listing does not (was that entry removed?)"
                     % (I18N_CATALOG_REL, key))
    for key in sorted(asked):
        for language in languages:
            if catalog_text(key, language, path) is None:
                lines.append("[FAIL] %s has no %s row for %s: that README copy would print the key itself"
                             % (I18N_CATALOG_REL, language, key))
    return lines


def walkthrough_bullet(label, note):
    # 这一行里可能有**两个**分隔符（有些人话里也写着「 —— 」），而显示文本来自目录的 key + 按语言
    # 取到的名字：所以拆的时候取**第一个**（稳定名与显示文本里都不会有这个分隔符）。
    return README_WALKTHROUGH_PREFIX + label + README_WALKTHROUGH_SEPARATOR + note


def walkthrough_lines(actions, language, path=None):
    """actions: [(稳定名, 显示文本)] -> 那一节里的每一条（标题与引导语见 walkthrough_section）。"""
    return [walkthrough_bullet(label, catalog_text(walkthrough_note_key(name), language, path))
            for name, label in actions]


def walkthrough_section(actions, language, path=None):
    """那一节的全文（标题 + 引导语 + 每一条）。actions 的顺序就是菜单里的顺序，散文按这一种语言取。"""
    body = "\n".join(walkthrough_lines(actions, language, path))
    return "\n".join([catalog_text(WALKTHROUGH_HEADING_KEY, language, path),
                      catalog_text(WALKTHROUGH_LEAD_KEY, language, path),
                      catalog_text(WALKTHROUGH_ORDER_KEY, language, path),
                      "",
                      body])


# ============================ 控制端口的线协议（票 15 在包验收里用） ============================
#
# 这两格是**判据**这一侧读包内那个 GUI 时认的东西；产品那一份在
# src/gui/control_port.cpp（control_port_loopback_address() / control_port_protocol()）。
# 判据按**字面量**比，不从产品那边解析 —— 判据读的是"包解压出来之后能连上"，不是"源码里写着什么"。

#: 只绑回环（用户故事："别的机器连不上"）。判据拿它比那一行报出来的绑定地址。
LOOPBACK_ADDRESS = "127.0.0.1"
#: 线协议号（端口文件、启动行与机读出口里那一格是同一个号）。/3 那一版把 ok 重锚成「这条请求自己
#: 判定的答案是不是『是』」（两封信封同一个答案）；/4 动的是 status 进控制类；/5 动的是 run /
#: run_script 答案里 logs 那一格的意思；/6 动的是会话状态与按需块；/7 动的是相位账那一块的形状；
#: /8 把整条线收成两条请求 —— 旧的那六条（还随宿主长相再加两条）与它十几格的答案是这一版的上一版，
#: 这一版的答案恒定五格：status / result / stdout / stderr / message。版本随这条线的语义动，旧版本的
#: 意思不许被悄悄改写。
PORT_PROTOCOL = "mmdm.control/8"

# ============================ 包内 README 的"控制端口"那一节（票 02：也从目录取） ============================
#
# 同一个道理：**这一节是生成的**，而它的来源是**目录** —— 不再是二进制 --help 里那一段 notices：
#   端口的那三条事实（没有鉴权 / 只绑回环 / 不是安全边界）住在 i18n/catalog.tsv 的
#   readme.control_port.note.<id> 那几条 key 里。于是「README 说的那几条」与「目录声明的那几条」
#   是**同一个集合**，多一条少一条都红：tests/test_82 把这一族 key 与端口那份契约（tests/test_92
#   的 NOTICE_IDS）双向对死，tests/test_37_control_port_notices_in_the_package 在**包**上判 README 有没有那几条。
#   为什么不再从 --help 读：控制端口**不是 .exe 的调用面**（没人拿 argv 去调它），它的协议 / notice
#   文字印在 --help 里是印给错的人看的；读它的人看的是包里这份 README。

#: README 里每一行的形状："  - <id> —— <人话>"。行首与分隔符两列相同：它们是**形状**，不是文案。
CONTROL_PORT_PREFIX = "  - "
CONTROL_PORT_SEPARATOR = " —— "
CONTROL_PORT_HEADING_KEY = "readme.control_port.heading"
CONTROL_PORT_NOTE_PREFIX = "readme.control_port.note."
#: 这一节里**指路**的那一句（协议本身写在包内那份控制端口文档里，票 06）。
#: 它**不是**那三条事实之一：id 那一族只有 readme.control_port.note.<id>（control_port_note_ids() 只认那个
#: 前缀），所以这一句不进那组 id、也不参与 tests/test_37_control_port_notices_in_the_package 与 tests/test_82 的那组交叉判据（前者读的
#: 是那三条 id 的集合，后者读的是 key 集合 —— 它在那里是一条**固定散文**，两种语言各一列）。
CONTROL_PORT_DOC_KEY = "readme.control_port.doc"

def control_port_note_key(notice_id):
    """那一条 notice 的 key（id 是**稳定名**：它与端口那份契约逐字相同）。"""
    return CONTROL_PORT_NOTE_PREFIX + notice_id


def control_port_note_ids(path=None):
    """README 要写的那几条 notice 的 id —— **目录里那一族 key 自己声明**。

    不再有手抄的 id 名单，也不再有第二份文案：那三条事实的 id 与两种语言的那一句都住在目录里。
    顺序就是 key 的排序（目录的行按 (key, 语言) 排死），所以生成的字节是确定的。
    """
    return tuple(key[len(CONTROL_PORT_NOTE_PREFIX):] for key in readme_keys(path)
                 if key.startswith(CONTROL_PORT_NOTE_PREFIX))


def control_port_lines(ids, language, path=None):
    """[(id, 人话)] -> 那一节里的每一条（id 与人话之间用同一个分隔符，判据按它解析）。"""
    return [CONTROL_PORT_PREFIX + name + CONTROL_PORT_SEPARATOR +
            catalog_text(control_port_note_key(name), language, path)
            for name in ids]


def control_port_section(ids, language, path=None):
    """那一节的全文（标题 + 指路那一句 + 每一条）：每一句按**这一种语言**从目录取。

    前后的空行由 README 那个渲染器摆（这一节只是"几行"）。没有那几条就是空串。
    指路那一句（CONTROL_PORT_DOC_KEY："协议本身写在包内那份文档里"）排在**那几条之前**：它是这一节的
    引言，而这一节的形状是"标题 + 引言 + bullet 那一族事实"（见 readme_control_port_ids）。
    """
    if not ids:
        return ""
    lines = [catalog_text(CONTROL_PORT_HEADING_KEY, language, path)]
    pointer = catalog_text(CONTROL_PORT_DOC_KEY, language, path)
    if pointer:
        lines.append(pointer)
    return "\n".join(lines + control_port_lines(ids, language, path))


def readme_control_port_ids(text, heading):
    """包内 README 那一节 -> [id]（那一节不存在 ⇒ None）。

    标题是按语言从目录取的那一句（同一种语言的那一份 README 里印的就是它），所以由调用方交进来。
    """
    found = None
    for line in text.splitlines():
        if heading and line.strip() == heading:
            found = []
            continue
        if found is None:
            continue
        if not line.startswith(CONTROL_PORT_PREFIX):
            #   标题底下、第一条 bullet **之前**可能还有这一节的引言（指路那一句，CONTROL_PORT_DOC_KEY）：
            #   它属于这一节，但**不是**那几条事实之一 —— 所以在收到第一条 bullet 之前，非 bullet 的非空行
            #   只是被跳过；收到 bullet 之后，非 bullet 的非空行才是"下一节开始了"。
            if line.strip() and found:
                found = None
            continue
        item = line[len(CONTROL_PORT_PREFIX):]
        name, separator, note = item.partition(CONTROL_PORT_SEPARATOR)
        if not separator or not note.strip():
            raise AssertionError("a line of the control-port section of the README is not \"  - <id> -- <plain sentence>\": %r" % line)
        found.append(name)
    return found


def readme_walkthrough(text, heading):
    """把 README 里那一节解析成 [(显示文本, 人话)]；没有那一节 ⇒ None。

    形状的唯一一份定义在这里：生成（walkthrough_lines）与判据（check_portable 的
    check_readme_walkthrough）都走它 —— 两处各写一份的话，"文档漏了一条"永远判不出来。
    那一节的标题也是按语言从目录取的（同一个 catalog_text()），所以由调用方交进来。
    """
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if heading and line.strip() == heading:
            start = index
            break
    if start is None:
        return None
    bullets = []
    for line in lines[start + 1:]:
        if line.startswith(README_WALKTHROUGH_PREFIX):
            item = line[len(README_WALKTHROUGH_PREFIX):]
            # 取**第一个**分隔符：稳定名与显示文本里都不会有它，而「人话」里可能有（那就留在人话里）。
            label, separator, note = item.partition(README_WALKTHROUGH_SEPARATOR)
            bullets.append((label.strip(), note.strip()) if separator else (item.strip(), ""))
            continue
        if line.strip() and not line.startswith("  "):
            break          # 到下一节了
    return bullets
