#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包的共享事实：包内布局、Qt 白名单、CRT 文件集、许可清单与可复现归档。

这些常量被打包器与判据共同读取，所以只在这里定义一份；版本号来自构建文件，不写在这里。
"""
import io
import gzip
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.package_docs import api_doc
from tools.package_docs import api_doc_internal
from tools.package_docs import control_port_doc
from tools.common import local_root
from tools.package_docs import skill_doc

from tools.package_docs import package_names
from tools.runtime import python_embed
from tools.common import hashing

REPO_ROOT = local_root.REPO_ROOT


IS_WINDOWS = os.name == "nt"
PACKAGE_PLATFORM = "win64" if IS_WINDOWS else "linux-x64"
MANIFEST_PLATFORM = "windows-x64" if IS_WINDOWS else "linux-x64"
ARCHIVE_SUFFIX = ".zip" if IS_WINDOWS else ".tar.gz"

EXE_SUFFIX = package_names.EXE_SUFFIX
CLI_BUILD_NAME = package_names.CLI_BUILD_NAME
GUI_BUILD_NAME = package_names.GUI_BUILD_NAME
CLI_PACKAGE_NAME = package_names.CLI_PACKAGE_NAME
GUI_PACKAGE_NAME = package_names.GUI_PACKAGE_NAME
EXE_MAP = package_names.EXE_MAP

PYTHON_DIR = "python"
MANIFEST_NAME = "manifest.json"
README_NAME = "README.txt"
#: 解压副本里会有这些目录，它们是程序运行时自己建的，不算多出来的文件。
RUNTIME_DIRS = ("config", "projects", "cache")

#: 按字节搬：bash 那份 shim 的行尾一改就跑不起来。
MCP_DIR = "mcp"
MCP_FILES = ("mmdm-mcp.py", "mmdm-mcp", "mmdm-mcp.ps1")


QT_DLL_WHITELIST = (
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll", "Qt6OpenGL.dll",
    "Qt6Concurrent.dll", "Qt6OpenGLWidgets.dll", "Qt6PrintSupport.dll", "Qt6QuickTest.dll",
    "Qt6QuickWidgets.dll", "Qt6Sql.dll", "Qt6Test.dll", "Qt6Xml.dll",
    "Qt6Qml.dll", "Qt6QmlMeta.dll", "Qt6QmlModels.dll", "Qt6QmlWorkerScript.dll",
    "Qt6Quick.dll", "Qt6QuickTemplates2.dll",
    "Qt6QuickControls2.dll", "Qt6QuickControls2Impl.dll",
    "Qt6QuickControls2Basic.dll", "Qt6QuickControls2BasicStyleImpl.dll",
    "Qt6QuickControls2Fusion.dll", "Qt6QuickControls2FusionStyleImpl.dll",
    "Qt6QuickLayouts.dll",
    "Qt6QuickDialogs2.dll", "Qt6QuickDialogs2Utils.dll", "Qt6QuickDialogs2QuickImpl.dll",
    "Qt6LabsFolderListModel.dll",
)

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

QT_QML_MODULE_SUBDIRS = {
    "QtQuick/Dialogs/quickimpl": ("qml", "qml/+Fusion"),
}

QT_PLUGIN_WHITELIST_WINDOWS = (
    ("platforms", ("qwindows.dll", "qoffscreen.dll")),
    ("styles", ("qmodernwindowsstyle.dll",)),
    ("imageformats", ("qgif.dll", "qico.dll", "qjpeg.dll")),
    ("generic", ("qtuiotouchplugin.dll",)),
    ("tls", ("qcertonlybackend.dll", "qschannelbackend.dll")),
    ("networkinformation", ("qnetworklistmanager.dll",)),
)

QT_PLUGIN_WHITELIST_LINUX = (
    ("plugins/platforms", ("libqxcb.so", "libqoffscreen.so")),
    ("plugins/xcbglintegrations", ("libqxcb-glx-integration.so", "libqxcb-egl-integration.so")),
    ("plugins/imageformats", ("libqgif.so", "libqico.so", "libqjpeg.so")),
    ("plugins/generic", ("libqtuiotouchplugin.so",)),
    ("plugins/tls", ("libqcertonlybackend.so", "libqopensslbackend.so")),
)
QT_PLUGIN_WHITELIST = QT_PLUGIN_WHITELIST_WINDOWS if IS_WINDOWS else QT_PLUGIN_WHITELIST_LINUX

#: 除了程序自己链的那几个，这里还收绑定的扩展模块链的那几个：PySide6 把每个 Qt 模块包成一个 .so，包里的
#: PySide6 要能 import，它链的那份 Qt 就得在包里（钉住的 Qt 含 qtbase + qtdeclarative，这些都在其中）。
QT_SO_WHITELIST = (
    "lib/libQt6Core.so.6", "lib/libQt6DBus.so.6", "lib/libQt6Gui.so.6", "lib/libQt6Widgets.so.6",
    "lib/libQt6Network.so.6", "lib/libQt6OpenGL.so.6",
    "lib/libQt6Concurrent.so.6", "lib/libQt6OpenGLWidgets.so.6", "lib/libQt6PrintSupport.so.6",
    "lib/libQt6QuickTest.so.6", "lib/libQt6QuickWidgets.so.6", "lib/libQt6Sql.so.6",
    "lib/libQt6Test.so.6", "lib/libQt6Xml.so.6",
    "lib/libQt6Qml.so.6", "lib/libQt6QmlMeta.so.6", "lib/libQt6QmlModels.so.6",
    "lib/libQt6QmlWorkerScript.so.6", "lib/libQt6Quick.so.6", "lib/libQt6QuickTemplates2.so.6",
    "lib/libQt6QuickControls2.so.6", "lib/libQt6QuickControls2Impl.so.6",
    "lib/libQt6QuickControls2Basic.so.6", "lib/libQt6QuickControls2BasicStyleImpl.so.6",
    "lib/libQt6QuickControls2Fusion.so.6", "lib/libQt6QuickControls2FusionStyleImpl.so.6",
    "lib/libQt6QuickLayouts.so.6",
    "lib/libQt6QuickDialogs2.so.6", "lib/libQt6QuickDialogs2Utils.so.6",
    "lib/libQt6QuickDialogs2QuickImpl.so.6",
    "lib/libQt6LabsFolderListModel.so.6", "lib/libQt6XcbQpa.so.6",
    "lib/libicuuc.so.73", "lib/libicui18n.so.73", "lib/libicudata.so.73",
)

QT_LIBRARY_WHITELIST = QT_DLL_WHITELIST if IS_WINDOWS else QT_SO_WHITELIST

QML_PLUGIN_PREFIX = "" if IS_WINDOWS else "lib"
QML_PLUGIN_SUFFIX = ".dll" if IS_WINDOWS else ".so"

#: 那几条路径前缀相对配置文件所在目录解析，也就是 exe 所在目录。
QT_CONF_NAME = "qt.conf"
QT_CONF_TEXT = ("[Paths]\n"
                "Prefix = .\n"
                "Libraries = lib\n"
                "Plugins = plugins\n"
                "Qml2Imports = qml\n")

#: 这几个 Qt 模块程序自己不链，链它们的是包里那份 PySide6 的扩展模块。windeployqt 只按 exe 的导入表列候选，
#: 所以它不会列它们；包里既然带了那份绑定，就得带它 import 的那份 Qt。
BINDINGS_QT_REASON = (
    "the packaged PySide6 extension module that wraps this Qt module imports it, and the wheel's own copy of Qt "
    "does not ship (PYSIDE6_DROPPED): without this library importing that module inside the package fails. "
    "windeployqt lists candidates for the exe's own import table only, and this exe does not link this module")

QT_EXTRA = {
    "Qt6Concurrent.dll": BINDINGS_QT_REASON,
    "Qt6OpenGLWidgets.dll": BINDINGS_QT_REASON,
    "Qt6PrintSupport.dll": BINDINGS_QT_REASON,
    "Qt6QuickTest.dll": BINDINGS_QT_REASON,
    "Qt6QuickWidgets.dll": BINDINGS_QT_REASON,
    "Qt6Sql.dll": BINDINGS_QT_REASON,
    "Qt6Test.dll": BINDINGS_QT_REASON,
    "Qt6Xml.dll": BINDINGS_QT_REASON,
    "Qt6Widgets.dll":
        "the window host is a QApplication and the Python-side dialogs are native QWidgets (QFileDialog, "
        "QInputDialog, QMessageBox): the GUI imports this module, and windeployqt lists it for a program that links "
        "Qt6::Widgets. The entry arrived with that change and stays written down because a binary built before it "
        "does not list this file either.",
    "styles/qmodernwindowsstyle.dll":
        "the widget style a QApplication draws its controls with, the native dialogs' buttons included; windeployqt "
        "lists it for a program that links Qt6Widgets, and without it every widget falls back to the Fusion style. "
        "It is a plugin, so it goes next to the exe under styles/ and Qt finds it through the default plugin path.",
    "platforms/qoffscreen.dll":
        "the headless path needs it: this repository GUI sets offscreen itself when QT_QPA_PLATFORM is empty (src/gui/main.cpp, "
        "the decision of ticket 12), and the sanitized-environment acceptance of ticket 09 is exactly headless rendering. windeployqt only lists qwindows.dll for the default platform. "
        "Measured: without collecting it the package produced this way **will not start** (Could not find the Qt platform plugin \"offscreen\"）。",
    "qml/":
        "the QML modules (QT_QML_MODULES) are what `import QtQuick.Controls` resolves to at run time, and they come from the "
        "pinned Qt install (tools/runtime/verify_qt.py pins each module's qmldir and plugin). windeployqt does not list them for the "
        "packaged exe because that QML is compiled into the executable's own resources, so the tool never sees those "
        "imports and the file set comes from the pinned install instead. Measured: the staged package with these files next "
        "to the exe resolves the imports and selects the Fusion style.",
}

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
    "package's GUI does. They come from the pinned install (tools/runtime/verify_qt.py). Measured: the staged package with these "
    "DLLs starts the QML window in a sanitized environment.")
QT_EXTRA.update({name: QT_QML_RUNTIME_REASON for name in QT_QML_RUNTIME_DLLS})
if not IS_WINDOWS:
    QT_EXTRA = {}
    QT_DROPPED = {}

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

QT_FORBIDDEN_DIRS = ("sqldrivers", "translations", "qmltooling", "scenegraph", "assetimporters")
QT_FORBIDDEN_NAMES = ("dxcompiler.dll", "d3dcompiler_47.dll") if IS_WINDOWS else ()

CRT_FILES = ("MSVCP140.dll", "MSVCP140_1.dll", "MSVCP140_2.dll",
             "VCRUNTIME140.dll", "VCRUNTIME140_1.dll") if IS_WINDOWS else ()
CRT_SINGLETON_PATTERNS = ("vcruntime*.dll",) if IS_WINDOWS else ()

REDIST_DOC_URL = "https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files"


#: 来源写法：repo:<相对路径> / python:<归档成员名> / site:<项目>/<dist-info 相对路径> / generated:<键>。
#: 绑定那两份按平台取：Windows 的 wheel 自带 LicenseRef-Qt-Commercial.txt，manylinux 的 wheel 不带任何许可文件
#: （实测 0 个），所以那边出一份记录，正文取自 wheel 自己的 METADATA（见 pack_portable.binding_license_text）。
BINDING_LICENSE_ENTRIES = (
    (("licenses/PySide6-LicenseRef-Qt-Commercial.txt",
      "site:PySide6-Essentials/licenses/LicenseRef-Qt-Commercial.txt"),
     ("licenses/shiboken6-LicenseRef-Qt-Commercial.txt",
      "site:shiboken6/licenses/LicenseRef-Qt-Commercial.txt")) if IS_WINDOWS else
    (("licenses/PySide6-LICENSE.txt", "generated:pyside6-license"),
     ("licenses/shiboken6-LICENSE.txt", "generated:shiboken6-license"))
)

LICENSE_ENTRIES = (
    ("licenses/Qt-LGPL-3.0.txt", "repo:licenses/Qt-LGPL-3.0.txt"),
    ("licenses/Qt-GPL-3.0.txt", "repo:licenses/Qt-GPL-3.0.txt"),
    ("licenses/LICENSE", "repo:LICENSE"),
    ("licenses/THIRD_PARTY_NOTICES", "repo:THIRD_PARTY_NOTICES"),
    ("licenses/Python-PSF-LICENSE.txt", "python:LICENSE.txt"),
    ("licenses/Qt-SOURCE-OFFER.txt", "generated:qt-source-offer"),
    *BINDING_LICENSE_ENTRIES,
    ("licenses/Apache-2.0.txt", "repo:third_party/vulkan-headers/LICENSES/Apache-2.0.txt"),
    ("licenses/Vulkan-Headers-MIT.txt", "repo:third_party/vulkan-headers/LICENSES/MIT.txt"),
)

THIRD_PARTY_COMPONENTS = (
    ("Qt", ("Qt6", "platforms/", "styles/", "imageformats/", "generic/", "tls/",
            "networkinformation/")),
    ("CPython", ("python/", "python3", "python314")),
    ("PySide6", ("PySide6/",)),
    ("shiboken6", ("shiboken6/",)),
) + ((
    ("Microsoft Visual C++ runtime", ("MSVCP140", "VCRUNTIME140", "vcruntime140")),
) if IS_WINDOWS else ())


#: 钉死为各格式能表示的最早时间；用源码时间会在没有 git 的机器上打出不同的字节。
ZIP_MTIME = (1980, 1, 1, 0, 0, 0)
ZIP_COMPRESSION = zipfile.ZIP_DEFLATED
ZIP_COMPRESS_LEVEL = 9
ZIP_CREATE_SYSTEM = 0

TAR_MTIME = 0
TAR_MODE_FILE = 0o644
TAR_MODE_EXEC = 0o755


sha256_file = hashing.sha256_file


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


STAGING_ATTRIBUTES_NAME = ".gitattributes"
STAGING_ATTRIBUTES_RULE = "* text eol=lf"

I18N_LANGUAGE_ENV = "MMDM_UI_LANG"
I18N_CATALOG_REL = "i18n/catalog.tsv"


def catalog_rows(path=None):
    """文案目录 -> {(key, lang): text}，插入顺序就是行序；每行三个 TAB 分隔的字段。

    目录缺失或数据行不合法时抛异常。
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
    """语言按目录里首次出现的顺序返回；目录缺失或不合法时抛异常。"""
    order = []
    for _key, language in catalog_rows(catalog_path):
        if language not in order:
            order.append(language)
    if not order:
        raise ValueError("the language catalog %s holds not a single data line (it declares the shape but gives no content)"
                         % (catalog_path or os.path.join(REPO_ROOT, I18N_CATALOG_REL.replace("/", os.sep))))
    return tuple(order)


def package_languages():
    return catalog_languages()


def readme_name(language, languages=None):
    languages = tuple(languages or package_languages())
    if languages and language == languages[0]:
        return README_NAME
    return "README.%s.txt" % language


def readme_versions(languages=None):
    languages = tuple(languages or package_languages())
    return tuple(readme_name(language, languages) for language in languages)


def render_env(language, extra=None):
    """必须显式点名语言，否则渲染结果会跟着构建机的区域走。"""
    if not str(language or "").strip():
        raise ValueError("render_env() has to name the language: one render produces one language, and without naming it it follows the build machine region")
    values = {I18N_LANGUAGE_ENV: str(language)}
    values.update(extra or {})
    return purified_env(values)


SCRIPT_DIR = "src/python_scripts"

SCRIPT_REASON = ("a built-in script of this tree: the window runs it by module name or a menu row names it, and it"
                 " decides what to do entirely out of operator calls, so a run prints the same per-call facts as any"
                 " other script")


def built_in_scripts():
    """python_scripts/ 下随包的每个脚本，按它在那个目录里的相对路径（posix 分隔符）：脚本按组住在子目录里。"""
    base = os.path.join(REPO_ROOT, SCRIPT_DIR)
    found = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [name for name in dirnames if name != "__pycache__"]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            found.append(os.path.relpath(os.path.join(dirpath, name), base).replace(os.sep, "/"))
    return sorted(found)


PLUGIN_DIR = "plugins"

PLUGIN_REASON = ("a module of a plugin that ships with this tree: plugins/ is on the search path and a plugin's"
                 " directory name is its package name, so the window imports <name>.plugin at start-up and the plugin's"
                 " own modules travel with it as <name>.<module>")


def shipped_plugin_files(root=REPO_ROOT):
    """plugins/ 下随包的那批文件：宿主会跳过的东西（点开头、__pycache__、.pyc）不随包。"""
    base = os.path.join(root, PLUGIN_DIR)
    found = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [name for name in dirnames
                       if not name.startswith(".") and name != "__pycache__"]
        for name in filenames:
            if name.startswith(".") or name.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, name)
            found.append(os.path.relpath(full, base).replace("\\", "/"))
    return sorted(found)


def shipped_plugin_directories(root=REPO_ROOT):
    return tuple(sorted({name.split("/", 1)[0] for name in shipped_plugin_files(root)}))


def qt_plugin_directory_names():
    """Qt 在包内用的插件目录名（Windows 在包根，Linux 在 plugins/ 下）。"""
    return frozenset(entry.rsplit("/", 1)[-1] for entry, _names in QT_PLUGIN_WHITELIST)


def plugin_directory_problems(root=REPO_ROOT):
    """插件目录与 Qt 的插件目录同名就会在包里合并；打包拒绝它，改个名就行。"""
    taken = qt_plugin_directory_names()
    return ["the plugin directory '%s' is also a Qt plugin directory (%s): in the package the two would merge into one"
            " directory, so the plugin would be partly Qt's -- rename the plugin directory"
            % (name, name)
            for name in shipped_plugin_directories(root) if name in taken]


#  The stub of mmdm.ops that ships beside the scripts: printed by the program itself (--python-stub), so the file an
#  editor reads comes from the same generator that built the module at start-up.
OPS_STUB_DIR = "%s/mmdm" % python_embed.SCRIPTS_DIR_NAME
OPS_STUB_PATH = OPS_STUB_DIR + "/ops.pyi"
OPS_STUB_WHY = ("the editor's and type checker's view of mmdm.ops: one annotated signature per operator this build"
                " registers, printed by the same generator the program builds the module from (--python-stub), so a"
                " script can be completed and read while the program is not running")
PY_TYPED_PATH = OPS_STUB_DIR + "/py.typed"
PY_TYPED_WHY = ("the PEP 561 marker in the directory the stub lives in: an empty file that tells a type checker the"
                " signatures beside it are to be believed, so a user who installs the package keeps them instead of"
                " having them silently ignored")


def stub_definitions(text):
    """stub 里 `def` 的行数：一个算子一条，读出来只为了报数。"""
    return len([line for line in str(text).splitlines() if line.startswith("def ")])


PACKAGE_TEXT_FILES = (
    dict(path=api_doc.API_DOC_PATH, origin="generated:" + api_doc.GENERATED_API_JSON_DOC,
         component="docs",
         why="the Python API document inside the package: the rendered result of the machine-readable exit of the window program in the package"
             "(MikuMikuDream.exe --api-json), which is the copy that reports every layer this version has -- the module"
             " surface (how a call is written, the three entries and the one refusal), the window program's own module,"
             " the two previews, plus one section per visible operator: its sentence, its parameter table, what it"
             " writes and the shape of its answer. A user can read it right after unpacking, without going online."),
    dict(path=api_doc_internal.API_INTERNAL_DOC_PATH,
         origin="generated:" + api_doc_internal.GENERATED_API_JSON_INTERNAL_DOC,
         component="docs",
         why="the list of the operators this build registers without listing them, in the same directory and the same shape as the Python API document: the heading, the sentence, the parameter table, the sentence saying what it writes and the shape of its answer, all rendered from the same machine-readable exit of the package's window program, in the same packaging pass as the three documents beside it. It is not a compatibility promise: those names may be renamed or removed without the export's schema number moving, so a script may not lean on it across a version -- a reader who needs a promise reads ./PYTHON-API.md, and a developer who wants this list without packaging it runs mise run api-internal."),
) + (
    dict(path=skill_doc.SKILL_DOC_PATH, origin="generated:" + skill_doc.GENERATED_SKILL_DOC,
         component="docs",
         why="the document an agent reads first, next to the Python API document: the name and the description a harness directory shows, an introduction, and the pointers into ./PYTHON-API.md as line ranges (one line per section of it, no table of its own). Both are rendered in the same packaging pass from the same machine-readable exit of the package's window program, so the pointers cannot drift from the document beside them."),
) + (
    dict(path=control_port_doc.CONTROL_PORT_DOC_PATH,
         origin="generated:" + control_port_doc.GENERATED_CONTROL_PORT_DOC,
         component="docs",
         why="the control port's own document, in the same directory as the Python API document and the skill: the wire that lets any script on this machine drive the session in front of the user -- how to find the port number, the shape of one conversation, how to write a request, one section per request, what a response looks like, queueing and busy, control-class requests and kill, the exit codes, what a wrong request gets, and the three facts (no authentication, loopback only, not a security boundary). Without it a client author can only read the implementation. It is rendered from the same machine-readable exit of the package's window program, in the same packaging pass as the two documents beside it."),
) + tuple(
    dict(path="%s/%s" % (MCP_DIR, name), origin="repo:%s/%s" % (MCP_DIR, name), component=MCP_DIR,
         why="the agent front end that ships with the package (the wrapper program or one of its two shims): it is a client of the control port and finds the package it lives in by itself, so the user only has to put this folder on PATH. Copied byte for byte: those bytes are what makes it run, so it is neither rendered nor edited on the way in.")
    for name in MCP_FILES
) + (
    dict(path=I18N_CATALOG_REL, origin="repo:" + I18N_CATALOG_REL, component="app",
         why="the interface text catalog: tr() looks for it at <exe dir>/i18n/catalog.tsv, and the text of every language in the package lives in that one file"
             "(at run time the user region picks from it); without it every menu item in the window becomes a key -- worse than not shipping it."),
) + tuple(
    dict(path=python_embed.SCRIPTS_DIR_NAME + "/" + name, origin="repo:%s/%s" % (SCRIPT_DIR, name),
         component="app",
         why=SCRIPT_REASON)
    for name in built_in_scripts()
) + tuple(
    dict(path="%s/%s" % (PLUGIN_DIR, name), origin="repo:%s/%s" % (PLUGIN_DIR, name),
         component="app",
         why=PLUGIN_REASON)
    for name in shipped_plugin_files()
) + tuple(
    dict(path=readme_name(language), origin="generated:readme", component="app",
         why="the %s language copy of the README: the interface text is split per language and the reader picks the one for their region"
             "(the names in that section come from the menu listing the packaged binary reports itself in that language, so they are verbatim identical)." % language)
    for language in package_languages())

def text_file_top(rel):
    return rel.split("/", 1)[0] if "/" in rel else ""


TEXT_FILE_TOPS = tuple(sorted({text_file_top(entry["path"])
                             for entry in PACKAGE_TEXT_FILES if text_file_top(entry["path"])}))


def text_file_entry(rel):
    for entry in PACKAGE_TEXT_FILES:
        if entry["path"] == rel:
            return entry
    return None


def walk_files(root):
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            found.append(os.path.relpath(full, root).replace("\\", "/"))
    return sorted(found)


def write_archive(root, out_path, names):
    if IS_WINDOWS:
        return write_zip(root, out_path, names)
    return write_tar_gz(root, out_path, names)


def write_tar_gz(root, out_path, names):
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=ZIP_COMPRESS_LEVEL,
                           mtime=0, filename="") as packed:
            with tarfile.open(fileobj=packed, mode="w|", format=tarfile.PAX_FORMAT) as archive:
                for rel in sorted(names):
                    full = os.path.join(root, rel.replace("/", os.sep))
                    info = tarfile.TarInfo(rel)
                    info.size = os.path.getsize(full)
                    info.mtime = TAR_MTIME
                    info.uid = 0
                    info.gid = 0
                    info.uname = ""
                    info.gname = ""
                    info.mode = TAR_MODE_EXEC if os.stat(full).st_mode & 0o111 else TAR_MODE_FILE
                    with open(full, "rb") as handle:
                        archive.addfile(info, handle)
    return sha256_file(out_path)


def write_zip(root, out_path, names):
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


def archive_names(archive):
    """归档里的成员名（不解开），与 write_archive 认得的那两种格式对应。"""
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as handle:
            return sorted(handle.namelist())
    with tarfile.open(archive, "r:gz") as handle:
        return sorted(member.name for member in handle.getmembers() if member.isfile())


def extract_archive(archive, dest):
    os.makedirs(dest, exist_ok=True)
    if archive.endswith(".zip"):
        return extract_zip(archive, dest)
    with tarfile.open(archive, "r:gz") as handle:
        names = [member.name for member in handle.getmembers() if member.isfile()]
        handle.extractall(dest)
    return sorted(names)


def extract_zip(archive, dest):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        names = sorted(handle.namelist())
        for name in names:
            handle.extract(name, dest)
    return names


PROJECT_VERSION_RE = re.compile(
    r"^\s*project\s*\(\s*MikuMikuDream\s+VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)", re.M)


def project_version(root=REPO_ROOT):
    with io.open(os.path.join(root, "CMakeLists.txt"), encoding="utf-8", errors="replace") as handle:
        found = PROJECT_VERSION_RE.search(handle.read())
    return found.group(1) if found else None


EXE_VERSION_RE = re.compile(r"MikuMikuDream\s+([0-9]+\.[0-9]+\.[0-9]+)\s+\(tool version\)")


def exe_version_line(exe, timeout=120, env=None):
    """跑一次 --version，返回 (版本或 None, 原始输出)。"""
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, text=True, env=env,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "cannot run %s: %s" % (exe, exc)
    blob = (proc.stdout or "") + (proc.stderr or "")
    found = EXE_VERSION_RE.search(blob)
    return (found.group(1) if found else None), blob


def machine_path_needles(root=REPO_ROOT, extra=()):
    needles = set()

    def add(value):
        if not value:
            return
        value = os.path.normpath(value)
        if len(value) < 6:          # 太短的前缀会到处命中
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
    add(os.environ.get("HOME"))
    # 只到本机用户目录这一级：再上一级会连官方二进制自带的构建路径一起命中。
    add(os.environ.get("USERPROFILE"))
    for value in extra:
        add(value)
    return sorted(needles)


def scan_for_machine_paths(tree, needles, skip_dirs=()):
    """-> [{path, needle, offset, context}]。

    按字节读文件：那个绝对路径可能烘在 exe / DLL 里，不一定在文本文件中。
    skip_dirs 里的目录名整段跳过（解释器自己写出来的东西，见 SKIPPED 的计数）。
    """
    hits = []
    encoded = [(needle, needle.encode("utf-8")) for needle in needles]
    for rel in walk_files(tree):
        if any(part in skip_dirs for part in rel.split("/")):
            continue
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


DUMPBIN_ENV = "MMDM_DUMPBIN"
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
    """优先看 CMAKE_LINKER：clang-cl 下编译器可能只是 PATH 上的 shim，dumpbin 却在 link.exe 旁边。"""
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
    found = []
    declared = os.environ.get(DUMPBIN_ENV)
    if declared:
        found.append(("$%s (given explicitly)" % DUMPBIN_ENV, declared))
    tool_dir = _cache_tool_dir(os.path.join(root, "build", "CMakeCache.txt"))
    if tool_dir:
        found.append(("the MSVC tool directory build/CMakeCache.txt was built with",
                      os.path.join(tool_dir, "dumpbin.exe")))
    try:
        from tools.toolchain import cmake_driver
        msvc_root = cmake_driver.toolchain().values.get("msvc_root", "")
    except Exception:  # noqa: BLE001
        msvc_root = ""
    if msvc_root:
        found.append(("the MSVC tool directory tools/toolchain/cmake_driver.py resolved",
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
    tried = []
    for label, path in dumpbin_candidates(root):
        tried.append("%s -> %s" % (label, path))
        if path and os.path.isfile(path):
            return path, tried
    return None, tried


DEPENDENCY_TOOL_LINUX = "readelf"
ELF_NEEDED_RE = re.compile(r"\(NEEDED\)\s+Shared library: \[([^\]]+)\]")
ELF_RUNPATH_RE = re.compile(r"\((?:RUNPATH|RPATH)\)\s+Library (?:runpath|rpath): \[([^\]]*)\]")


def find_dependency_tool(root=REPO_ROOT):
    """返回 (工具名, 路径) 或 (None, 试过的候选)。"""
    if IS_WINDOWS:
        path, tried = find_dumpbin(root)
        return (("dumpbin", path) if path else (None, tried)), tried
    import shutil as _shutil
    tried = []
    for label, path in (("$PATH", _shutil.which(DEPENDENCY_TOOL_LINUX)),
                        ("/usr/bin", os.path.join("/usr/bin", DEPENDENCY_TOOL_LINUX))):
        tried.append("%s -> %s" % (label, path or "(missing)"))
        if path and os.path.isfile(path):
            return (DEPENDENCY_TOOL_LINUX, path), tried
    return None, tried


def dependency_names(tool, path, timeout=180):
    kind, exe = tool
    if kind == "dumpbin":
        return dumpbin_dependents(exe, path, timeout=timeout)
    try:
        proc = subprocess.run([exe, "-d", path], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "cannot run %s: %s" % (exe, exc)
    blob = (proc.stdout or "") + (proc.stderr or "")
    return [match.group(1) for match in ELF_NEEDED_RE.finditer(blob)], blob


def elf_runpath(tool, path, timeout=180):
    kind, exe = tool
    if kind != DEPENDENCY_TOOL_LINUX:
        return ""
    try:
        proc = subprocess.run([exe, "-d", path], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    found = ELF_RUNPATH_RE.search(proc.stdout or "")
    return found.group(1) if found else ""


DEPENDENTS_RE = re.compile(r"^\s{4}([^\s]+\.(?:dll|exe|drv|ocx))\s*$", re.M | re.I)


def dumpbin_dependents(dumpbin, path, timeout=180):
    """返回 (导入的模块名列表, 原始输出)；跑不动时返回 ([], 输出)。"""
    try:
        proc = subprocess.run([dumpbin, "/nologo", "/dependents", path],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "cannot run dumpbin: %s" % exc
    blob = (proc.stdout or "") + (proc.stderr or "")
    modules = [match.group(1) for match in DEPENDENTS_RE.finditer(blob)]
    return modules, blob


KEEP_ENV = ("SystemRoot", "SystemDrive", "windir", "ComSpec", "PATHEXT", "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME", "TEMP", "TMP")


PURIFIED_PATH = "/usr/bin:/bin"

_purified_home = []


def purified_home():
    if not _purified_home:
        import tempfile
        home = os.path.join(tempfile.gettempdir(), "mmdm-purified-home")
        os.makedirs(home, exist_ok=True)
        _purified_home.append(home)
    return _purified_home[0]


def purified_env(extra=None):
    if not IS_WINDOWS:
        #   HOME 与 TMPDIR 指向临时位置，产品的写入落在包外。
        #   PYTHONDONTWRITEBYTECODE 让解释器不要把 __pycache__ 写进包里。
        env = {"PATH": PURIFIED_PATH, "HOME": purified_home(),
               "TMPDIR": os.environ.get("TMPDIR") or "/tmp",
               "PYTHONDONTWRITEBYTECODE": "1"}
        env.update(extra or {})
        return env
    env = {name: os.environ[name] for name in KEEP_ENV if name in os.environ}
    env["PATH"] = r"C:\Windows\system32;C:\Windows"
    #   解释器第一次 import 会把 __pycache__ 写进它读的目录，也就是包里；判据不该由它改包。
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in [name for name in env if name.startswith("MMDM_")]:
        del env[name]
    env["TEMP"] = env.get("TEMP") or os.environ.get("TEMP") or r"C:\Windows\Temp"
    env["TMP"] = env["TEMP"]
    env.update(extra or {})
    return env


def is_inside(path, tree):
    if not path or not tree:
        return False
    path = os.path.normcase(os.path.abspath(path))
    tree = os.path.normcase(os.path.abspath(tree))
    if path == tree:
        return True
    return path.startswith(tree.rstrip("\\") + os.sep)


def work_dir_outside(*excluded):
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


def catalog_text(key, language, path=None):
    """返回 (key, 语言) 那一句，缺那一列就是 None；不回落英文。"""
    return catalog_rows(path).get((key, language))


LOOPBACK_ADDRESS = "127.0.0.1"
