#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""校验钉死的 Qt 安装：版本、archives 与文件必须与 pin 一致。

安装时写下的记录与 pin 逐项比对；安装目录自己报告的版本独立核对，不读那份记录。
每个必需文件都要在盘上且哈希与记录一致，发布包要附的两份许可正文也要匹配。
这份脚本只决定「接受什么」，与取回任务决定「装什么」各自独立，不一致就红。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  <python> tools/runtime/verify_qt.py --root DIR
  <python> tools/runtime/verify_qt.py --root DIR --write-stamp --archives qtbase,qtdeclarative,qtshadertools \
      --aqt-commit 7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4
  <python> tools/runtime/verify_qt.py --self-test
  <python> tools/runtime/verify_qt.py --print-auto-root

显式给的根错了要当场红；没给就 rc=3 并列出全部候选。

退出码：0 = 通过；2 = 校验未通过；3 = 用法错误或自动候选里没有 Qt。
"""
import argparse
import json
import os
import re
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.common import local_root

from tools.common import hashing


QT_VERSION = "6.11.2"
#: aqtinstall 的 arch 名与落盘目录名不是同一个字符串。
QT_ARCH = "win64_msvc2022_64" if os.name == "nt" else "linux_gcc_64"
#: 落盘目录名不等于 QT_ARCH，须分开写。
QT_DIR_NAME = "msvc2022_64" if os.name == "nt" else "gcc_64"
#: 显式给的 Qt 根错了必须当场红。
QT_PROBE_FILE = "bin/Qt6Core.dll" if os.name == "nt" else "lib/libQt6Core.so.6"
#: Linux 这份 Qt 链 ICU 73，发行版的 soname 更高，必须随附。
QT_ARCHIVES = ["qtbase", "qtdeclarative"] if os.name == "nt" else ["icu", "qtbase", "qtdeclarative"]
#: 附加模块走 aqt 的 --modules：qtshadertools 不在 qtbase 的档案清单里，写进 --archives 会被静默丢掉。
#: 它装的是 qsb：构建期把 GLSL 烘成 .qsb，运行期不需要它。
QT_MODULES = ["qtshadertools"]

#: 钉的是 commit 而不是 PyPI 版本：3.3.0 装不了 Qt 6.11.2。
AQTINSTALL_COMMIT = "7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4"
AQTINSTALL_TARBALL = "https://github.com/miurahr/aqtinstall/archive/%s.tar.gz" % AQTINSTALL_COMMIT
AQTINSTALL_TARBALL_SHA256 = "aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57"
#: 归档里没有 .git，setuptools_scm 推不出版本，要显式喂值。
AQTINSTALL_VERSION = "3.3.1.dev79"

STAMP_NAME = "mmdm_qt_stamp.json"

#: 必需文件是最小充分集，QML 只钉模块签名，不逐个钉 .qml。
_REQUIRED_FILES_WINDOWS = [
    "bin/Qt6Core.dll",
    "bin/Qt6Gui.dll",
    "bin/Qt6Widgets.dll",
    "bin/Qt6Network.dll",
    "bin/Qt6OpenGL.dll",
    "bin/Qt6Qml.dll",
    "bin/Qt6QmlMeta.dll",
    "bin/Qt6QmlModels.dll",
    "bin/Qt6QmlWorkerScript.dll",
    "bin/Qt6Quick.dll",
    "bin/Qt6QuickTemplates2.dll",
    "bin/Qt6QuickControls2.dll",
    "bin/Qt6QuickControls2Impl.dll",
    "bin/Qt6QuickControls2Basic.dll",
    "bin/Qt6QuickControls2BasicStyleImpl.dll",
    "bin/Qt6QuickControls2Fusion.dll",
    "bin/Qt6QuickControls2FusionStyleImpl.dll",
    "bin/Qt6ShaderTools.dll",
    "bin/qsb.exe",
    "lib/Qt6Core.lib",
    "lib/Qt6Gui.lib",
    "lib/Qt6Widgets.lib",
    "lib/Qt6Qml.lib",
    "lib/Qt6Quick.lib",
    "lib/Qt6QuickControls2.lib",
    "lib/Qt6ShaderTools.lib",
    "lib/cmake/Qt6/Qt6Config.cmake",
    "lib/cmake/Qt6/Qt6ConfigVersion.cmake",
    "lib/cmake/Qt6Core/Qt6CoreConfig.cmake",
    "lib/cmake/Qt6Core/Qt6CoreConfigVersion.cmake",
    "lib/cmake/Qt6Gui/Qt6GuiConfig.cmake",
    "lib/cmake/Qt6Widgets/Qt6WidgetsConfig.cmake",
    "lib/cmake/Qt6Qml/Qt6QmlConfig.cmake",
    "lib/cmake/Qt6Quick/Qt6QuickConfig.cmake",
    "lib/cmake/Qt6QuickControls2/Qt6QuickControls2Config.cmake",
    "lib/cmake/Qt6ShaderTools/Qt6ShaderToolsConfig.cmake",
    "lib/cmake/Qt6ShaderTools/Qt6ShaderToolsConfigVersion.cmake",
    "plugins/platforms/qoffscreen.dll",
    "qml/QtQml/qmldir",
    "qml/QtQml/qmlplugin.dll",
    "qml/QtQml/Models/qmldir",
    "qml/QtQml/Models/modelsplugin.dll",
    "qml/QtQml/WorkerScript/qmldir",
    "qml/QtQml/WorkerScript/workerscriptplugin.dll",
    "qml/QtQuick/qmldir",
    "qml/QtQuick/qtquick2plugin.dll",
    "qml/QtQuick/Window/qmldir",
    "qml/QtQuick/Window/quickwindowplugin.dll",
    "qml/QtQuick/Templates/qmldir",
    "qml/QtQuick/Templates/qtquicktemplates2plugin.dll",
    "qml/QtQuick/Controls/qmldir",
    "qml/QtQuick/Controls/qtquickcontrols2plugin.dll",
    "qml/QtQuick/Controls/impl/qmldir",
    "qml/QtQuick/Controls/impl/qtquickcontrols2implplugin.dll",
    "qml/QtQuick/Controls/Basic/qmldir",
    "qml/QtQuick/Controls/Basic/qtquickcontrols2basicstyleplugin.dll",
    "qml/QtQuick/Controls/Basic/impl/qmldir",
    "qml/QtQuick/Controls/Basic/impl/qtquickcontrols2basicstyleimplplugin.dll",
    "qml/QtQuick/Controls/Fusion/qmldir",
    "qml/QtQuick/Controls/Fusion/qtquickcontrols2fusionstyleplugin.dll",
    "qml/QtQuick/Controls/Fusion/impl/qmldir",
    "qml/QtQuick/Controls/Fusion/impl/qtquickcontrols2fusionstyleimplplugin.dll",
]

_REQUIRED_FILES_LINUX = [
    "lib/libQt6Core.so.6",
    "lib/libQt6Gui.so.6",
    "lib/libQt6Widgets.so.6",
    "lib/libQt6Network.so.6",
    "lib/libQt6OpenGL.so.6",
    "lib/libQt6Qml.so.6",
    "lib/libQt6QmlMeta.so.6",
    "lib/libQt6QmlModels.so.6",
    "lib/libQt6QmlWorkerScript.so.6",
    "lib/libQt6Quick.so.6",
    "lib/libQt6QuickTemplates2.so.6",
    "lib/libQt6QuickControls2.so.6",
    "lib/libQt6QuickControls2Impl.so.6",
    "lib/libQt6QuickControls2Basic.so.6",
    "lib/libQt6QuickControls2BasicStyleImpl.so.6",
    "lib/libQt6QuickControls2Fusion.so.6",
    "lib/libQt6QuickControls2FusionStyleImpl.so.6",
    "lib/libQt6ShaderTools.so.6",
    "lib/libicui18n.so.73",
    "lib/libicuuc.so.73",
    "lib/libicudata.so.73",
    "lib/libQt6Core.so",
    "lib/libQt6Gui.so",
    "lib/libQt6Widgets.so",
    "lib/libQt6Qml.so",
    "lib/libQt6Quick.so",
    "lib/libQt6QuickControls2.so",
    "lib/libQt6ShaderTools.so",
    "lib/cmake/Qt6/Qt6Config.cmake",
    "lib/cmake/Qt6/Qt6ConfigVersion.cmake",
    "lib/cmake/Qt6Core/Qt6CoreConfig.cmake",
    "lib/cmake/Qt6Core/Qt6CoreConfigVersion.cmake",
    "lib/cmake/Qt6Gui/Qt6GuiConfig.cmake",
    "lib/cmake/Qt6Widgets/Qt6WidgetsConfig.cmake",
    "lib/cmake/Qt6Qml/Qt6QmlConfig.cmake",
    "lib/cmake/Qt6Quick/Qt6QuickConfig.cmake",
    "lib/cmake/Qt6QuickControls2/Qt6QuickControls2Config.cmake",
    "lib/cmake/Qt6ShaderTools/Qt6ShaderToolsConfig.cmake",
    "lib/cmake/Qt6ShaderTools/Qt6ShaderToolsConfigVersion.cmake",
    "plugins/platforms/libqoffscreen.so",
    "plugins/platforms/libqxcb.so",
    "qml/QtQml/qmldir",
    "qml/QtQml/libqmlplugin.so",
    "qml/QtQml/Models/qmldir",
    "qml/QtQml/Models/libmodelsplugin.so",
    "qml/QtQml/WorkerScript/qmldir",
    "qml/QtQml/WorkerScript/libworkerscriptplugin.so",
    "qml/QtQuick/qmldir",
    "qml/QtQuick/libqtquick2plugin.so",
    "qml/QtQuick/Window/qmldir",
    "qml/QtQuick/Window/libquickwindowplugin.so",
    "qml/QtQuick/Templates/qmldir",
    "qml/QtQuick/Templates/libqtquicktemplates2plugin.so",
    "qml/QtQuick/Controls/qmldir",
    "qml/QtQuick/Controls/libqtquickcontrols2plugin.so",
    "qml/QtQuick/Controls/impl/qmldir",
    "qml/QtQuick/Controls/impl/libqtquickcontrols2implplugin.so",
    "qml/QtQuick/Controls/Basic/qmldir",
    "qml/QtQuick/Controls/Basic/libqtquickcontrols2basicstyleplugin.so",
    "qml/QtQuick/Controls/Basic/impl/qmldir",
    "qml/QtQuick/Controls/Basic/impl/libqtquickcontrols2basicstyleimplplugin.so",
    "qml/QtQuick/Controls/Fusion/qmldir",
    "qml/QtQuick/Controls/Fusion/libqtquickcontrols2fusionstyleplugin.so",
    "qml/QtQuick/Controls/Fusion/impl/qmldir",
    "qml/QtQuick/Controls/Fusion/impl/libqtquickcontrols2fusionstyleimplplugin.so",
]

REQUIRED_FILES = _REQUIRED_FILES_WINDOWS if os.name == "nt" else _REQUIRED_FILES_LINUX

#: 哈希针对提交里的 blob 字节，不是归一化后的文本。
REPO_LICENSE_FILES = {
    "licenses/Qt-LGPL-3.0.txt": "da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768",
    "licenses/Qt-GPL-3.0.txt": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
}

MAX_SHA_ECHO = 12

_PACKAGE_VERSION_RE = re.compile(r'set\(\s*PACKAGE_VERSION\s+"([^"]+)"\s*\)')


QT_SUB = ("qt", QT_VERSION, QT_DIR_NAME)
REPO_ROOT = os.path.dirname(os.path.dirname(_HERE))


def qt_candidates(anchor=None):
    """按查找顺序给出候选安装根；显式覆盖是权威。"""
    return local_root.candidates(QT_SUB, repo=anchor or REPO_ROOT)


def qt_root_auto(anchor=None):
    """只找自动候选里第一个存在的根；刻意不读环境变量。"""
    anchor = os.path.abspath(anchor or REPO_ROOT)
    def has_bin(path):
        return os.path.isfile(os.path.join(path, QT_PROBE_FILE.replace("/", os.sep)))
    for label, path in qt_candidates(anchor):
        if has_bin(path):
            return path, label
    return None, ""


ENV_QT_ROOT = "MMDM_QT_ROOT"

QT_EXIT_OK = 0
QT_EXIT_NO_QT = 3
QT_EXIT_QT_BROKEN = 4


def qt_root(anchor=None, say=None):
    """(根 或 None, 退出码)；显式给错要响亮。"""
    say = say or (lambda text: print(text, file=sys.stderr))
    explicit = os.environ.get(ENV_QT_ROOT, "")
    if explicit:
        if not os.path.isfile(os.path.join(explicit, QT_PROBE_FILE.replace("/", os.sep))):
            say('[FAIL] %s is set but "%s" has no %s' % (ENV_QT_ROOT, explicit, QT_PROBE_FILE))
            say("[FAIL] an explicitly given path that is wrong must be loud, never a silent fallback")
            return None, QT_EXIT_QT_BROKEN
        return explicit, QT_EXIT_OK
    for _label, path in qt_candidates(anchor):
        if os.path.isfile(os.path.join(path, QT_PROBE_FILE.replace("/", os.sep))):
            return path, QT_EXIT_OK
    say("[FAIL] Qt %s / %s not found. Candidates tried, in this order:" % (QT_VERSION, QT_ARCH))
    say("[FAIL]  1) $%s -- not set here" % ENV_QT_ROOT)
    say("[FAIL]  %s" % local_root.render(qt_candidates(anchor)))
    say("[FAIL]  fetch it with: mise run fetch_qt, then point %s at that prefix" % ENV_QT_ROOT)
    return None, QT_EXIT_NO_QT


def print_auto_root(anchor=None):
    """stdout 只打一行路径，诊断一律走 stderr。"""
    auto, _label = qt_root_auto(anchor)
    if auto:
        print(_norm(auto))
        return 0
    # rc=3 只表示没找到，由调用方决定是红还是跳过。
    print("[INFO] no Qt install root among the automatic candidates (this step does not read $MMDM_QT_ROOT: an explicit value is the caller own priority)",
          file=sys.stderr)
    print("[INFO] candidates searched (in lookup order): %s"
          % local_root.render(qt_candidates(anchor)), file=sys.stderr)
    print("[INFO] how to install it: mise run fetch_qt; once installed this command finds it on its own.",
          file=sys.stderr)
    return 3


def _norm(path):
    return path.replace("\\", "/")


sha256_file = hashing.sha256_file


def read_install_versions(root):
    """只从安装自身的 ConfigVersion.cmake 读版本，不读 stamp；返回 {相对路径: 版本}。"""
    found = {}
    cmake_dir = os.path.join(root, "lib", "cmake")
    for dirpath, _dirnames, filenames in os.walk(cmake_dir):
        for name in filenames:
            if not name.endswith("ConfigVersion.cmake"):
                continue
            path = os.path.join(dirpath, name)
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            match = _PACKAGE_VERSION_RE.search(text)
            if match:
                found[_norm(os.path.relpath(path, root))] = match.group(1)
    return found


class StampError(Exception):
    pass


def build_stamp(root, archives, modules, aqt_commit, aqt_version=AQTINSTALL_VERSION, pin_version=QT_VERSION):
    """把安装时的事实写成 stamp；缺文件或版本不符就抛 StampError，绝不写半份。"""
    missing = [rel for rel in REQUIRED_FILES
               if not os.path.isfile(os.path.join(root, rel.replace("/", os.sep)))]
    if missing:
        raise StampError("the installed Qt lacks these files, so no stamp can be written: %s" % ", ".join(missing))
    versions = read_install_versions(root)
    distinct = sorted(set(versions.values()))
    if distinct != [pin_version]:
        raise StampError("the version the install directory reports itself is %s while the pinned value is %s (%s)"
                         % (distinct, pin_version, ", ".join(sorted(versions)[:4])))
    stamp = {
        "qt_version": pin_version,
        "qt_arch": QT_ARCH,
        "qt_dir_name": QT_DIR_NAME,
        "archives": list(archives),
        "modules": list(modules),
        "aqtinstall_commit": aqt_commit,
        "aqtinstall_version": aqt_version,
        "install_root": _norm(os.path.abspath(root)),
        "files": {rel: sha256_file(os.path.join(root, rel.replace("/", os.sep)))
                  for rel in REQUIRED_FILES},
    }
    out = os.path.join(root, STAMP_NAME)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(stamp, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    return out


def verify(root, pin_version=QT_VERSION, pin_archives=None, pin_modules=None, pin_arch=QT_ARCH,
           pin_aqt_commit=AQTINSTALL_COMMIT, pin_aqt_version=AQTINSTALL_VERSION,
           required=None, repo_root=None, license_hashes=None):
    """返回 [FAIL] 行（空 = 通过）；参数供自证覆盖以证明每条断言会红。"""
    pin_archives = list(QT_ARCHIVES if pin_archives is None else pin_archives)
    pin_modules = list(QT_MODULES if pin_modules is None else pin_modules)
    required = list(REQUIRED_FILES if required is None else required)
    license_hashes = dict(REPO_LICENSE_FILES if license_hashes is None else license_hashes)
    if repo_root is None:
        repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    if not root:
        return ["[FAIL] no Qt install root given (--root and MMDM_QT_ROOT are both empty)"]
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return ["[FAIL] the Qt install root does not exist: %s" % _norm(root)]

    stamp_path = os.path.join(root, STAMP_NAME)
    if not os.path.isfile(stamp_path):
        return ["[FAIL] the install record %s is missing\n        this Qt was not installed with mise run fetch_qt using the pinned recipe"
                " (without that record the --archives set and the version cannot be proven), so it is refused for the build." % _norm(stamp_path)]
    try:
        stamp = json.load(open(stamp_path, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ["[FAIL] the install record is unreadable (%s): %s" % (_norm(stamp_path), exc)]
    if not isinstance(stamp, dict):
        return ["[FAIL] the install record is not a JSON object: %s" % _norm(stamp_path)]

    failures = []

    if stamp.get("qt_version") != pin_version:
        failures.append("[FAIL] the stamp qt_version=%r does not match the pinned value %r"
                        % (stamp.get("qt_version"), pin_version))
    if stamp.get("qt_arch") != pin_arch:
        failures.append("[FAIL] the stamp qt_arch=%r does not match the pinned value %r" % (stamp.get("qt_arch"), pin_arch))
    got_archives = stamp.get("archives")
    if (not isinstance(got_archives, list) or sorted(got_archives) != sorted(pin_archives)
            or len(got_archives) != len(pin_archives)):
        failures.append("[FAIL] the stamp archives=%r does not match the pinned value %r (installing more or less is not this recipe)"
                        % (got_archives, pin_archives))
    got_modules = stamp.get("modules")
    if (not isinstance(got_modules, list) or sorted(got_modules) != sorted(pin_modules)
            or len(got_modules) != len(pin_modules)):
        failures.append("[FAIL] the stamp modules=%r does not match the pinned value %r (a Qt module installed or dropped outside this recipe)"
                        % (got_modules, pin_modules))
    if stamp.get("aqtinstall_commit") != pin_aqt_commit:
        failures.append("[FAIL] the stamp aqtinstall_commit=%r does not match the pinned value %r"
                        % (stamp.get("aqtinstall_commit"), pin_aqt_commit))
    if stamp.get("aqtinstall_version") != pin_aqt_version:
        failures.append("[FAIL] the stamp aqtinstall_version=%r does not match the pinned value %r"
                        % (stamp.get("aqtinstall_version"), pin_aqt_version))

    versions = read_install_versions(root)
    if not versions:
        failures.append("[FAIL] the install directory holds not a single *ConfigVersion.cmake (lib/cmake/Qt6*): "
                        "so the version of this Qt on disk cannot be confirmed independently")
    else:
        distinct = sorted(set(versions.values()))
        if distinct != [pin_version]:
            failures.append("[FAIL] the Qt version the install directory reports itself is %s while the pinned value is %s (source: %s)"
                            % (distinct, pin_version,
                               ", ".join("%s set(PACKAGE_VERSION)" % p for p in sorted(versions)[:4])))

    stamp_files = stamp.get("files")
    if not isinstance(stamp_files, dict):
        failures.append("[FAIL] the stamp has no files mapping: the Qt files cannot be compared byte for byte")
        stamp_files = {}
    else:
        for rel in sorted(set(stamp_files) - set(required)):
            failures.append("[FAIL] the stamp holds files outside the required modules: %s" % rel)
    for rel in required:
        disk = os.path.join(root, rel.replace("/", os.sep))
        if rel not in stamp_files:
            failures.append("[FAIL] the stamp is missing a required module: %s (on disk it is %s)"
                            % (rel, "there" if os.path.isfile(disk) else "not there either"))
            continue
        if not os.path.isfile(disk):
            failures.append("[FAIL] a required file is missing: %s (the stamp holds its sha256)" % rel)
            continue
        disk_sha = sha256_file(disk)
        if disk_sha != stamp_files[rel]:
            failures.append("[FAIL] a required file disagrees with the stamp (the sha256 changed, was the Qt modified?): %s\n"
                            "        stamp=%s disk=%s"
                            % (rel, str(stamp_files[rel])[:MAX_SHA_ECHO], disk_sha[:MAX_SHA_ECHO]))

    for rel, want in sorted(license_hashes.items()):
        path = os.path.join(repo_root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            failures.append("[FAIL] a license text is missing: %s (a released package has to ship the full text, see THIRD_PARTY_NOTICES section 10)" % rel)
            continue
        got = sha256_file(path)
        if got != want:
            failures.append("[FAIL] a license text sha256 does not match: %s\n        pinned=%s on disk=%s"
                            % (rel, want[:MAX_SHA_ECHO], got[:MAX_SHA_ECHO]))
    return failures


def ok_line(root, pin_version=QT_VERSION, pin_archives=None, pin_modules=None, pin_arch=QT_ARCH,
            pin_aqt_commit=AQTINSTALL_COMMIT, pin_aqt_version=AQTINSTALL_VERSION,
            required=None, license_hashes=None):
    pin_archives = list(QT_ARCHIVES if pin_archives is None else pin_archives)
    pin_modules = list(QT_MODULES if pin_modules is None else pin_modules)
    required = list(REQUIRED_FILES if required is None else required)
    license_hashes = dict(REPO_LICENSE_FILES if license_hashes is None else license_hashes)
    return ("[OK] the Qt check passed: %s (Qt %s / %s / archives=%s / modules=%s / aqtinstall git+%s (=%s) / "
            "%d files identical byte for byte / %d license texts with matching sha256)"
            % (_norm(os.path.abspath(root)), pin_version, pin_arch, pin_archives, pin_modules,
               pin_aqt_commit[:12], pin_aqt_version, len(required), len(license_hashes)))


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, bytes):
        with open(path, "wb") as fh:
            fh.write(data)
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(data)


def _make_fake_root(base, version=QT_VERSION, name="fake-qt"):
    root = os.path.join(base, name)
    shutil.rmtree(root, ignore_errors=True)
    for rel in REQUIRED_FILES:
        path = os.path.join(root, rel.replace("/", os.sep))
        if rel.endswith("ConfigVersion.cmake"):
            _write(path, 'set(PACKAGE_VERSION "%s")\n' % version)
        elif rel.endswith(".cmake"):
            _write(path, "# fake cmake package\n")
        else:
            _write(path, ("fake qt binary " + rel + "\n").encode("utf-8"))
    return root


def _fake_repo(base, lgpl=None, gpl=None):
    repo = os.path.join(base, "fake-repo")
    shutil.rmtree(repo, ignore_errors=True)
    _write(os.path.join(repo, "licenses", "Qt-LGPL-3.0.txt"), lgpl or ("LGPL text\n" * 3))
    _write(os.path.join(repo, "licenses", "Qt-GPL-3.0.txt"), gpl or ("GPL text\n" * 3))
    return repo


def self_test(base):
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    repo = _fake_repo(base)
    fake_licenses = {rel: sha256_file(os.path.join(repo, rel.replace("/", os.sep)))
                     for rel in REPO_LICENSE_FILES}

    ok_root = _make_fake_root(base, name="ok")
    build_stamp(ok_root, list(QT_ARCHIVES), list(QT_MODULES), AQTINSTALL_COMMIT)
    missing_root = os.path.join(base, "does-not-exist")
    no_stamp_root = _make_fake_root(base, name="no-stamp")
    dropped = "lib/cmake/Qt6Widgets/Qt6WidgetsConfig.cmake"

    def clone(name):
        dst = os.path.join(base, name)
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(ok_root, dst)
        stamp_path = os.path.join(dst, STAMP_NAME)
        return dst, json.load(open(stamp_path, encoding="utf-8")), stamp_path

    def dump(stamp, path):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(stamp, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")

    ver_root, ver_stamp, ver_path = clone("tamper-version")
    ver_stamp["qt_version"] = "6.11.1"
    dump(ver_stamp, ver_path)

    arch_root, arch_stamp, arch_path = clone("tamper-archives")
    arch_stamp["archives"] = []
    dump(arch_stamp, arch_path)

    modules_root, modules_stamp, modules_path = clone("tamper-modules")
    modules_stamp["modules"] = []
    dump(modules_stamp, modules_path)

    aqt_root, aqt_stamp, aqt_path = clone("tamper-aqtinstall")
    aqt_stamp["aqtinstall_commit"] = "0" * 40
    dump(aqt_stamp, aqt_path)

    mod_root, mod_stamp, mod_path = clone("tamper-module")
    del mod_stamp["files"][dropped]
    dump(mod_stamp, mod_path)

    del_root, _d, _dp = clone("tamper-deleted-file")
    os.remove(os.path.join(del_root, dropped.replace("/", os.sep)))

    byte_root, _b, _bp = clone("tamper-byte")
    with open(os.path.join(byte_root, QT_PROBE_FILE.replace("/", os.sep)), "ab") as fh:
        fh.write(b"X")

    inst_root, inst_stamp, inst_path = clone("tamper-install-version")
    rel = "lib/cmake/Qt6/Qt6ConfigVersion.cmake"
    _write(os.path.join(inst_root, rel.replace("/", os.sep)), 'set(PACKAGE_VERSION "6.11.1")\n')
    inst_stamp["files"][rel] = sha256_file(os.path.join(inst_root, rel.replace("/", os.sep)))
    dump(inst_stamp, inst_path)

    cases = [
        # (说明, root, verify 的参数覆盖, 失败信息里必须出现的子串；None = 期望无失败)
        ("positive control: a complete fake install plus the real license texts", ok_root, {"license_hashes": fake_licenses}, None),
        ("the root does not exist", missing_root, {"license_hashes": fake_licenses}, "does not exist"),
        ("no stamp (not installed by mise run fetch_qt)", no_stamp_root, {"license_hashes": fake_licenses}, "stamp"),
        ("the stamp qt_version was changed to 6.11.1", ver_root, {"license_hashes": fake_licenses}, "qt_version"),
        ("the stamp archives were changed to []", arch_root, {"license_hashes": fake_licenses}, "archives"),
        ("the stamp modules were changed to []", modules_root, {"license_hashes": fake_licenses}, "modules"),
        ("the stamp aqtinstall_commit was changed", aqt_root, {"license_hashes": fake_licenses},
         "aqtinstall_commit"),
        ("a required module was deleted from the stamp", mod_root, {"license_hashes": fake_licenses}, "is missing a required module"),
        ("a required file was deleted on disk", del_root, {"license_hashes": fake_licenses}, "missing"),
        ("one file on disk had one byte changed", byte_root, {"license_hashes": fake_licenses}, "sha256"),
        ("the pinned version was changed to 6.11.1", ok_root,
         {"license_hashes": fake_licenses, "pin_version": "6.11.1"}, "6.11.1"),
        ("the pinned archives ask for one more, qtimageformats", ok_root,
         {"license_hashes": fake_licenses,
          "pin_archives": list(QT_ARCHIVES) + ["qtimageformats"]}, "archives"),
        ("the pinned modules ask for one more, qtimageformats", ok_root,
         {"license_hashes": fake_licenses,
          "pin_modules": list(QT_MODULES) + ["qtimageformats"]}, "modules"),
        ("the install own version file was changed to 6.11.1 (the stamp hashes were updated in step)", inst_root,
         {"license_hashes": fake_licenses}, "PACKAGE_VERSION"),
        ("one license text had one byte changed", ok_root,
         {"license_hashes": dict(fake_licenses, **{"licenses/Qt-GPL-3.0.txt": "0" * 64})}, "license text"),
        ("the whole directory of the license texts is not there", ok_root,
         {"license_hashes": fake_licenses, "repo_root": os.path.join(base, "no-repo")}, "license text"),
    ]
    bad = 0
    for i, (name, root, overrides, expect) in enumerate(cases, 1):
        kwargs = dict(overrides)
        kwargs.setdefault("repo_root", repo)
        failures = verify(root, **kwargs)
        if expect is None:
            if failures:
                bad += 1
                print("[FAIL] self-test %d/%d %s: it should have passed, yet it reported %d" % (i, len(cases), name, len(failures)))
                for line in failures[:4]:
                    print("       " + line.replace("\n", "\n       "))
            else:
                print("[OK]   self-test %d/%d %s" % (i, len(cases), name))
        elif not failures:
            bad += 1
            print("[FAIL] self-test %d/%d %s: it should have gone red, yet it passed (this assertion has no failure path)"
                  % (i, len(cases), name))
        else:
            hit = [line for line in failures if expect in line]
            if not hit:
                bad += 1
                print("[FAIL] self-test %d/%d %s: it went red but did not hit the keyword %r" % (i, len(cases), name, expect))
                for line in failures[:4]:
                    print("       " + line.replace("\n", "\n       "))
            else:
                print("[OK]   self-test %d/%d %s -> %s" % (i, len(cases), name, hit[0].splitlines()[0]))
    print("[%s] self-test: %d/%d behaved as expected" % ("OK" if not bad else "FAIL", len(cases) - bad, len(cases)))
    return 0 if not bad else 2


def test_tmp_root():
    """延迟导入临时目录辅助模块：本脚本也会在没有该模块的树里运行。"""
    tests_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tests")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    import tmp_root
    return tmp_root.TEST_TMP


def main(argv):
    parser = argparse.ArgumentParser(description="the pinned Qt install check (ticket 12)")
    parser.add_argument("--root", default=os.environ.get("MMDM_QT_ROOT", ""),
                        help="the Qt install root (default: the MMDM_QT_ROOT environment variable)")
    parser.add_argument("--repo-root", default=None, help="the repository root (default: derived from the location of this script)")
    parser.add_argument("--write-stamp", action="store_true",
                        help="write <root>/mmdm_qt_stamp.json once the check passes (used by mise run fetch_qt)")
    parser.add_argument("--archives", default=None,
                        help="the --archives set used at install time (comma separated; for --write-stamp, it has to equal the pin)")
    parser.add_argument("--modules", default=None,
                        help="the --modules set used at install time (comma separated; for --write-stamp, it has to equal the pin)")
    parser.add_argument("--aqt-commit", default=AQTINSTALL_COMMIT,
                        help="the aqtinstall commit used at install time (for --write-stamp, it has to equal the pin)")
    parser.add_argument("--aqt-version", default=AQTINSTALL_VERSION,
                        help="the version of that commit (for --write-stamp, it has to equal the pin)")
    parser.add_argument("--self-test", action="store_true", help="run the self-verification of the positive control plus every counter-evidence case")
    parser.add_argument("--print-auto-root", action="store_true", dest="print_auto_root",
                        help="print the first existing Qt install root among the automatic candidates on stdout (for the build entry points that declare find-it-yourself; "
                             "it does not read $MMDM_QT_ROOT and does not check anything)")
    args = parser.parse_args(argv[1:])

    if args.self_test:
        base = os.path.join(test_tmp_root(), "qt-verify-selftest")
        return self_test(base)

    if args.print_auto_root:
        return print_auto_root()

    if not args.root:
        print("[FAIL] no Qt install root given: either --root or MMDM_QT_ROOT"
              "(this script does **not** adopt the candidates below on its own: the build only takes an explicit value, "
              "a wrong path has to be visible on the spot)", file=sys.stderr)
        auto, label = qt_root_auto()
        if auto:
            print("[INFO] one was found among the automatic candidates: %s (%s) -- point --root at it"
                  % (_norm(auto), label), file=sys.stderr)
        print("[INFO] the Qt candidates (in lookup order): %s"
              % local_root.render(qt_candidates()), file=sys.stderr)
        print("[INFO] how to install it: mise run fetch_qt, then point MMDM_QT_ROOT at that root.",
              file=sys.stderr)
        return 3

    if args.write_stamp:
        archives = [a for a in (args.archives or "").split(",") if a]
        modules = [m for m in (args.modules or "").split(",") if m]
        try:
            build_stamp(args.root, archives, modules, args.aqt_commit, args.aqt_version)
        except (StampError, OSError) as exc:
            print("[FAIL] writing the install record failed: %s" % exc, file=sys.stderr)
            return 2

    failures = verify(args.root, repo_root=args.repo_root)
    for line in failures:
        print(line, file=sys.stderr)
    if failures:
        print("[FAIL] the Qt install check did not pass: %s (%d entries; the pinned value is Qt %s / %s / archives=%s / "
              "modules=%s / aqtinstall git+%s)"
              % (_norm(os.path.abspath(args.root)), len(failures), QT_VERSION, QT_ARCH,
                 QT_ARCHIVES, QT_MODULES, AQTINSTALL_COMMIT[:12]), file=sys.stderr)
        return 2
    print(ok_line(args.root))
    if args.write_stamp:
        print("[INFO] the install record was written: %s" % _norm(os.path.join(os.path.abspath(args.root), STAMP_NAME)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
