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
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import api_doc       # noqa: E402
import api_doc_internal  # noqa: E402
import control_port_doc  # noqa: E402
import dsh_root  # noqa: E402
import skill_doc     # noqa: E402

import package_names  # noqa: E402
import python_embed  # noqa: E402
import hashing  # noqa: E402

REPO_ROOT = dsh_root.REPO_ROOT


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

QT_SO_WHITELIST = (
    "lib/libQt6Core.so.6", "lib/libQt6DBus.so.6", "lib/libQt6Gui.so.6", "lib/libQt6Widgets.so.6",
    "lib/libQt6Network.so.6", "lib/libQt6OpenGL.so.6",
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

QT_EXTRA = {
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
        "pinned Qt install (tools/verify_qt.py pins each module's qmldir and plugin). windeployqt does not list them for the "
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
    "package's GUI does. They come from the pinned install (tools/verify_qt.py). Measured: the staged package with these "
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


#: 来源写法：repo:<相对路径> / python:<归档成员名> / generated:<键>。
LICENSE_ENTRIES = (
    ("licenses/Qt-LGPL-3.0.txt", "repo:licenses/Qt-LGPL-3.0.txt"),
    ("licenses/Qt-GPL-3.0.txt", "repo:licenses/Qt-GPL-3.0.txt"),
    ("licenses/LICENSE", "repo:LICENSE"),
    ("licenses/THIRD_PARTY_NOTICES", "repo:THIRD_PARTY_NOTICES"),
    ("licenses/Python-PSF-LICENSE.txt", "python:LICENSE.txt"),
    ("licenses/Qt-SOURCE-OFFER.txt", "generated:qt-source-offer"),
    ("licenses/PySide6-LicenseRef-Qt-Commercial.txt", "site:PySide6-Essentials/licenses/LicenseRef-Qt-Commercial.txt"),
    ("licenses/shiboken6-LicenseRef-Qt-Commercial.txt", "site:shiboken6/licenses/LicenseRef-Qt-Commercial.txt"),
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

#   The scripts are the directory: a script written tomorrow ships without anyone listing it here. Only the reason is
#   written by name, because a reason cannot be derived; a name this table does not know still gets one, which says what
#   the directory as a whole is for.
SCRIPT_REASONS = {
    "save_project.py": "the built-in script behind the File menu's save row and the save branch of the close-the-window flow: it reads where the session already writes, asks for a path only when there is none, and then calls the save_project operator",
    "close_window.py": "the built-in script behind the File menu's quit row: it reads the save point, asks the one question the three answers belong to, runs the save row when the answer is save, and closes the window otherwise",
    "time_view_gesture.py": "the built-in script behind the time view's pointer: the window answers the gesture the pointer makes and hands that answer to this script, which decides what the gesture means -- a release on the ruler moves the cursor, a release on the grid takes the block between the pointer's row and the anchor or the one key it stands on (a plain click replaces the set, control adds that key or takes it out again, shift takes the block), and a band takes every key the rectangle covers",
    "import_model.py": "the built-in script behind the File menu's import-model row: it asks for a model path through the one dialog and, when the person cancelled, prints that nothing was imported and calls no operator at all; otherwise it calls add_model",
    "import_motion.py": "the built-in script behind the File menu's import-VMD row: it asks for a VMD path through the one dialog and, when the person cancelled, prints that nothing was imported and calls no operator at all; otherwise it calls open_camera when the scene camera is selected and open_motion for a model",
    "open_project.py": "the built-in script behind the File menu's open-project row: it asks for a project path through the one dialog and, when the person cancelled, prints that nothing was opened and calls no operator at all; otherwise it calls open_project",
    "export_baked_vmd.py": "the built-in script behind the File menu's export row: it asks where to write through the one dialog and, when the person cancelled, prints that nothing was exported and calls no operator at all; otherwise it calls export_baked_vmd",
    "timeline_probe.py": "the timeline driver an unattended run uses: it walks the cursor over a few frames, starts the playback, steps two frames on, reads the playback cell and puts the cursor back",
    "gizmo_probe.py": "the gizmo driver an unattended run uses: it selects a bone, reads where that bone lands on the screen, presses there, drags one step, lets go and reads the pixel again",
    "gizmo_window.py": "the same gizmo drive with a flush named after each edit: it is the arm that reads the picture the window hands over after every step",
}

SCRIPT_REASON = ("a built-in script of this tree: the window runs it or a menu row names it as a path under the data"
                 " root, and it decides what to do entirely out of operator calls, so a run prints the same per-call"
                 " facts as any other script")


def built_in_scripts():
    root = os.path.join(REPO_ROOT, SCRIPT_DIR)
    return sorted(name for name in os.listdir(root) if name.endswith(".py"))


PLUGIN_DIR = "plugins"

#   A plugin is a directory: the entry and the modules it imports by ordinary import. Only the reason is written by
#   name; a file this table does not know still gets the reason of the directory as a whole.
PLUGIN_REASONS = {
    "mmd_pmm/plugin.py":
        "the entry of the first plugin that ships: its register(host) adds the File menu's Import MMD Project… row"
        " (after the import-motion row, behind a separator) and hands the host the catalog beside it; the row runs"
        " the importer in the window's own command scope",
    "mmd_pmm/catalog.tsv":
        "the plugin's own text catalog, in the shape of i18n/catalog.tsv: the row's label, the dialog's caption and"
        " filter and the three answers to the question the import asks, one sentence per language",
    "mmd_pmm/importer.py":
        "the plugin's conversion route: it walks the parsed project through the session (new_project, add_model,"
        " set_model_transform, the per-model VMD and open_motion, open_camera, switch_physics) and writes the line"
        " that says what it left out",
    "mmd_pmm/pmm.py":
        "the .pmm reader: the project's signature and version, the model paths with their placement, the motion"
        " tracks, the camera track and the physics switch, decoded out of the bytes the person picked",
    "mmd_pmm/tracks.py":
        "the bone, morph and camera tracks the importer hands to the VMD writer: it is where a key's VMD name,"
        " interpolation block and the model's centre bone land",
    "mmd_pmm/vmd.py":
        "the VMD writer the plugin bakes with: the header, the bone, morph, camera and IK sections, so the motion"
        " lands with the curves the project carried instead of linear keys",
}

PLUGIN_REASON = ("a module of a plugin that ships with this tree: the window loads every directory under plugins/ that"
                 " holds plugin.py at start-up and puts that directory on sys.path, so the plugin's sibling modules"
                 " travel with it and are imported by ordinary import")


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


PACKAGE_TEXT_FILES = (
    dict(path=api_doc.API_DOC_PATH, origin="generated:" + api_doc.GENERATED_API_JSON_DOC,
         component="docs",
         why="the Python API document inside the package: the rendered result of the machine-readable exit of the window program in the package"
             "(MikuMikuDream.exe --api-json), which is the copy that reports every layer this version has -- the module"
             " surface (how a call is written, one section per entry, the four refusals and the exit-code semantics), the window program's own module, what"
             " an ordinary answer carries, the two previews, plus **one section per visible operator**. A user can read it"
             " right after unpacking, without going online."),
    dict(path=api_doc_internal.API_INTERNAL_DOC_PATH,
         origin="generated:" + api_doc_internal.GENERATED_API_JSON_INTERNAL_DOC,
         component="docs",
         why="the list of the operators this build registers without listing them, in the same directory and the same shape as the Python API document: the heading, the sentence, the parameter table and one line that says which inputs a call may write, all rendered from the same machine-readable exit of the package's window program, in the same packaging pass as the three documents beside it. It is not a compatibility promise: those names may be renamed or removed without the export's schema number moving, so a script may not lean on it across a version -- a reader who needs a promise reads ./PYTHON-API.md, and a developer who wants this list without packaging it runs mise run api-internal."),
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
         why=SCRIPT_REASONS.get(name, SCRIPT_REASON))
    for name in built_in_scripts()
) + tuple(
    dict(path="%s/%s" % (PLUGIN_DIR, name), origin="repo:%s/%s" % (PLUGIN_DIR, name),
         component="app",
         why=PLUGIN_REASONS.get(name, PLUGIN_REASON))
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
        import cmake_driver  # noqa: F401
        msvc_root = cmake_driver.toolchain().values.get("msvc_root", "")
    except Exception:  # noqa: BLE001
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


README_KEY_PREFIX = "readme."
WALKTHROUGH_HEADING_KEY = "readme.walkthrough.heading"
WALKTHROUGH_LEAD_KEY = "readme.walkthrough.lead"
WALKTHROUGH_ORDER_KEY = "readme.walkthrough.order"
WALKTHROUGH_NOTE_PREFIX = "readme.walkthrough.note."
README_WALKTHROUGH_PREFIX = "  - "
README_WALKTHROUGH_SEPARATOR = " —— "

def readme_fills():
    import python_embed
    import verify_qt
    return {"version": project_version() or "", "qt": verify_qt.QT_VERSION,
            "cpython": python_embed.SHIPPED_VERSION,
            "platform": "Windows x64" if IS_WINDOWS else "Linux x64",
            "gui": GUI_PACKAGE_NAME, "cli": CLI_PACKAGE_NAME}


def catalog_text(key, language, path=None):
    """返回 (key, 语言) 那一句，缺那一列就是 None；不回落英文。"""
    row = catalog_rows(path).get((key, language))
    if row is None:
        return None
    for name, value in readme_fills().items():
        row = row.replace("%" + name, value)
    return row


def readme_keys(path=None):
    return tuple(sorted({key for key, _language in catalog_rows(path)
                         if key.startswith(README_KEY_PREFIX)}))


def action_key_suffix(name, prefix="mmdm_action_"):
    return name[len(prefix):] if name.startswith(prefix) else name


def walkthrough_note_key(action_name):
    return WALKTHROUGH_NOTE_PREFIX + action_key_suffix(action_name)


def walkthrough_ids(path=None):
    """那一节列的行：目录里每条 readme.walkthrough.note.* 的名字，按目录里的先后。-> (名字, ...)"""
    ids = []
    for key, _language in catalog_rows(path):
        if not key.startswith(WALKTHROUGH_NOTE_PREFIX):
            continue
        name = key[len(WALKTHROUGH_NOTE_PREFIX):]
        if name not in ids:
            ids.append(name)
    return tuple(ids)


def readme_language_problems(languages=None, path=None):
    """返回每条缺 (key, 语言) 那一列的点名消息；空列表表示一致。"""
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


def walkthrough_problems(languages=None, path=None):
    """那几行自己没有名字或没有一句人话：目录里只有 note，没有 action.<名字> 时那一行只能印出一个 key。"""
    languages = tuple(languages or package_languages())
    lines = []
    ids = walkthrough_ids(path)
    if not ids:
        return ["[FAIL] %s declares no %s key at all: the README's walkthrough section would be an empty list"
                % (I18N_CATALOG_REL, WALKTHROUGH_NOTE_PREFIX)]
    for name in ids:
        for language in languages:
            if catalog_text("action." + name, language, path) is None:
                lines.append("[FAIL] %s has no action.%s row for %s: that README copy would print the key itself"
                             % (I18N_CATALOG_REL, name, language))
    return lines


def walkthrough_bullet(label, note):
    return README_WALKTHROUGH_PREFIX + label + README_WALKTHROUGH_SEPARATOR + note


def walkthrough_lines(language, path=None):
    return [walkthrough_bullet(catalog_text("action." + name, language, path),
                               catalog_text(walkthrough_note_key("mmdm_action_" + name), language, path))
            for name in walkthrough_ids(path)]


def walkthrough_section(language, path=None):
    body = "\n".join(walkthrough_lines(language, path))
    return "\n".join([catalog_text(WALKTHROUGH_HEADING_KEY, language, path),
                      catalog_text(WALKTHROUGH_LEAD_KEY, language, path),
                      catalog_text(WALKTHROUGH_ORDER_KEY, language, path),
                      "",
                      body])


LOOPBACK_ADDRESS = "127.0.0.1"


CONTROL_PORT_PREFIX = "  - "
CONTROL_PORT_SEPARATOR = " —— "
CONTROL_PORT_HEADING_KEY = "readme.control_port.heading"
CONTROL_PORT_NOTE_PREFIX = "readme.control_port.note."
CONTROL_PORT_DOC_KEY = "readme.control_port.doc"

def control_port_note_key(notice_id):
    return CONTROL_PORT_NOTE_PREFIX + notice_id


def control_port_note_ids(path=None):
    return tuple(key[len(CONTROL_PORT_NOTE_PREFIX):] for key in readme_keys(path)
                 if key.startswith(CONTROL_PORT_NOTE_PREFIX))


def control_port_lines(ids, language, path=None):
    return [CONTROL_PORT_PREFIX + name + CONTROL_PORT_SEPARATOR +
            catalog_text(control_port_note_key(name), language, path)
            for name in ids]


def control_port_section(ids, language, path=None):
    if not ids:
        return ""
    lines = [catalog_text(CONTROL_PORT_HEADING_KEY, language, path)]
    pointer = catalog_text(CONTROL_PORT_DOC_KEY, language, path)
    if pointer:
        lines.append(pointer)
    return "\n".join(lines + control_port_lines(ids, language, path))


def readme_control_port_ids(text, heading):
    """返回 README 那一节里的 id；没有那一节就是 None。"""
    found = None
    for line in text.splitlines():
        if heading and line.strip() == heading:
            found = []
            continue
        if found is None:
            continue
        if not line.startswith(CONTROL_PORT_PREFIX):
            if line.strip() and found:
                found = None
            continue
        item = line[len(CONTROL_PORT_PREFIX):]
        name, separator, note = item.partition(CONTROL_PORT_SEPARATOR)
        if not separator or not note.strip():
            raise AssertionError("a line of the control-port section of the README is not \"  - <id> -- <plain sentence>\": %r" % line)
        found.append(name)
    return found
