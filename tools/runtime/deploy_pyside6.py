#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 PySide6 与 shiboken6 按包内布局收进 python/ 那格 site-packages，并判它带的是不是钉住的那一份。

wheel 自带的 Qt 是另一份 Qt 构建：容器的 Qt 由 tools/runtime/verify_qt.py 钉住，进程起来时那几个 DLL 名字
已经在内存里，wheel 的那一份只会占磁盘，所以剪掉；剪哪一份、为什么，写在 PYSIDE6_DROPPED。
剪掉这一版与退回整份 wheel 的差别，只有真从包里跑一遍才看得见，所以判据里有一条是跑它
（check_portable_window.check_the_bindings）。

用法：
    <python> tools/runtime/deploy_pyside6.py --print-info
    <python> tools/runtime/deploy_pyside6.py --collect-into DIR [--root PREFIX]
    <python> tools/runtime/deploy_pyside6.py --check DIR
"""
import argparse
import fnmatch
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.portable import portable_common as common
from tools.runtime import python_embed
from tools.runtime import verify_pyside6

SITE_REL = python_embed.SITE_PACKAGES_REL
#: 包内那条 site-packages 的路径（Windows 是 python/Lib/…，本平台是 python/lib/pythonX.Y/…）。
SITE_IN_PACKAGE = "%s/%s" % (python_embed.PYTHON_DIR_NAME, SITE_REL)

#: 随包的只有绑定的 Python 侧：模块、它的扩展模块、它要的那两个支撑库，以及元数据。
PYSIDE6_KEPT_WINDOWS = (
    "PySide6/*.py",
    "PySide6/*.pyd",
    "PySide6/pyside6.abi3.dll",
    "PySide6/pyside6qml.abi3.dll",
    "shiboken6/*.py",
    "shiboken6/Shiboken.pyd",
    "shiboken6/shiboken6.abi3.dll",
)

#: 同一份绑定的 POSIX 名字：扩展模块是 *.abi3.so，两个支撑库带 ABI 的主次版本号（libpyside6.abi3.so.6.11）。
PYSIDE6_KEPT_POSIX = (
    "PySide6/*.py",
    "PySide6/*.so",
    "PySide6/*.abi3.so.*",
    "shiboken6/*.py",
    "shiboken6/*.so",
    "shiboken6/*.abi3.so.*",
)

PYSIDE6_KEPT_METADATA = (
    "*-*.dist-info/METADATA",
    "*-*.dist-info/WHEEL",
    "*-*.dist-info/licenses/*",
)

PYSIDE6_KEPT = (PYSIDE6_KEPT_WINDOWS if common.IS_WINDOWS else PYSIDE6_KEPT_POSIX) + PYSIDE6_KEPT_METADATA

#: 每个不随包的条目都要有理由；打包时两向核：表里的每一条都得在 wheel 里命中，
#: wheel 里的每个文件也得被这里或 PYSIDE6_KEPT 认领。这张表收两平台都成立的条目与只说 Windows wheel 的条目，
#: 下面按平台取（manylinux 的 wheel 把同一份 Qt 放在 PySide6/Qt 下，另有一张表说它）。
PYSIDE6_DROPPED_ALL = {
    "PySide6/Qt6*.dll":
        "the wheel carries its own build of Qt: the container's Qt is the pinned install (tools/runtime/verify_qt.py), and "
        "those DLL names are already loaded by the exe before any binding is imported, so the copy next to the .pyd "
        "would never be the one in memory -- shipping it would be a second, different Qt build on disk",
    "PySide6/opengl32sw.dll":
        "Qt's software OpenGL fallback of that other build; the pinned install does not carry it and QT_DROPPED says "
        "why the package does not either",
    "PySide6/plugins/**":
        "the plugins of that other Qt build: the package's plugins come from the pinned install (QT_PLUGIN_WHITELIST)",
    "PySide6/qml/**":
        "the QML modules of that other Qt build: the window imports them from the package's qml/ (QT_QML_MODULES)",
    "PySide6/translations/**":
        "Qt's own translation catalogs: this product does not use qttranslations (the same reason QT_DROPPED gives)",
    "PySide6/resources/**":
        "the ICU data of that other Qt build: the pinned install has no icudtl.dat, so no shipped Qt reads this one",
    "PySide6/*.exe":
        "the helper programs (designer, uic, rcc, the qml tools): they are for building, not for running",
    "PySide6/*.lib":
        "import libraries: they are for building against the binding, and nothing builds inside the package",
    "PySide6/lib/**":
        "CMake package files: they describe how to build against the wheel, and nothing builds inside the package",
    "PySide6/include/**":
        "C++ headers of the binding: they are for building, not for running",
    "PySide6/typesystems/**":
        "the typesystem XML the binding was generated from: build-time input",
    "PySide6/metatypes/**":
        "Qt's metatype JSON: build-time input for the binding generator",
    "PySide6/glue/**":
        "the generated glue sources: build-time input",
    "PySide6/scripts/**":
        "the Python side of the helper programs: those programs are dropped above",
    "PySide6/support/**":
        "the packaging support files of the wheel: they are not part of the installed runtime",
    "PySide6/doc/**":
        "the per-module documentation of the wheel: not needed to run it, and the package ships its own documents",
    "PySide6/*.pyi":
        "type stubs: they are for editors, not for the interpreter that runs the package",
    "PySide6/py.typed":
        "the marker that says the stubs are here: the stubs are dropped above",
    "PySide6/PySide6_Essentials.json":
        "the module/plugin manifest the pyside6-* helper programs read; those programs are dropped above",
    "PySide6/msvcp140*.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root, one copy per name",
    "PySide6/vcruntime140*.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root, one copy per name",
    "PySide6/concrt140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "PySide6/vcamp140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "PySide6/vccorlib140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "PySide6/vcomp140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "shiboken6/include/**":
        "C++ headers of the binding: they are for building, not for running",
    "shiboken6/lib/**":
        "the import library of shiboken6: nothing builds inside the package",
    "shiboken6/*.lib":
        "import libraries: nothing builds inside the package",
    "shiboken6/*.pyi":
        "type stubs: they are for editors, not for the interpreter that runs the package",
    "shiboken6/py.typed":
        "the marker that says the stubs are here: the stubs are dropped above",
    "shiboken6/msvcp140*.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root, one copy per name",
    "shiboken6/vcruntime140*.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root, one copy per name",
    "shiboken6/concrt140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "shiboken6/vcamp140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "shiboken6/vccorlib140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "shiboken6/vcomp140.dll":
        "the VC++ runtime of the wheel build: the package ships the pinned redistributable at its root",
    "*-*.dist-info/RECORD":
        "the wheel's own file list: it names the files the trim dropped, so in the package it would describe a tree "
        "that is not there",
    "*-*.dist-info/top_level.txt":
        "pip's bookkeeping: the package is not a pip installation",
    "*-*.dist-info/entry_points.txt":
        "the console entry points of the helper programs: those programs are dropped from the package",
}

#: 上面那张表里两平台都成立的条目；不在这一串里的，说的都是 Windows wheel 带的东西（Qt 的 DLL 名、VC++ 运行库、
#: 辅助程序、导入库）。manylinux 的 wheel 没有这些形状，所以它们不进那个平台的剪裁表。
PYSIDE6_ENTRIES_BOTH_PLATFORMS = (
    "PySide6/lib/**",
    "PySide6/include/**",
    "PySide6/typesystems/**",
    "PySide6/glue/**",
    "PySide6/scripts/**",
    "PySide6/support/**",
    "PySide6/doc/**",
    "PySide6/*.pyi",
    "PySide6/py.typed",
    "PySide6/PySide6_Essentials.json",
    "shiboken6/include/**",
    "shiboken6/lib/**",
    "shiboken6/*.pyi",
    "shiboken6/py.typed",
    "*-*.dist-info/RECORD",
    "*-*.dist-info/top_level.txt",
    "*-*.dist-info/entry_points.txt",
)

#: manylinux 的 wheel 才有那些形状：它把同一份 Qt 放在 PySide6/Qt 下（共享库、插件、QML、翻译都在里面），
#: 辅助程序是没有扩展名的脚本。理由与 Windows 那几条同一个道理：包里那份 Qt 来自钉住的安装。
PYSIDE6_DROPPED_POSIX = {
    "PySide6/Qt/lib/**":
        "the wheel carries its own build of Qt: the container's Qt is the pinned install (tools/runtime/verify_qt.py), and "
        "those libraries are already loaded by the exe before any binding is imported, so a copy beside the extension "
        "module would never be the one in memory -- shipping it would be a second, different Qt build on disk",
    "PySide6/Qt/libexec/**":
        "the helper programs of that other Qt build: they are for building, not for running",
    "PySide6/Qt/plugins/**":
        "the plugins of that other Qt build: the package's plugins come from the pinned install (QT_PLUGIN_WHITELIST)",
    "PySide6/Qt/qml/**":
        "the QML modules of that other Qt build: the window imports them from the package's qml/ (QT_QML_MODULES)",
    "PySide6/Qt/translations/**":
        "Qt's own translation catalogs: this product does not use qttranslations (the same reason QT_DROPPED gives)",
    "PySide6/Qt/metatypes/**":
        "Qt's metatype JSON of that other build: build-time input for the binding generator",
}

#: manylinux 的 wheel 把辅助程序写成没有扩展名的脚本；Windows 那侧是 PySide6/*.exe 一条。
PYSIDE6_HELPER_PROGRAMS_POSIX = ("assistant", "designer", "linguist", "lrelease", "lupdate",
                                 "qmlformat", "qmllint", "qmlls", "svgtoqml")
for _helper in PYSIDE6_HELPER_PROGRAMS_POSIX:
    PYSIDE6_DROPPED_POSIX["PySide6/" + _helper] = (
        "the helper programs (designer, uic, rcc, the qml tools): they are for building, not for running")
del _helper

if common.IS_WINDOWS:
    PYSIDE6_DROPPED = dict(PYSIDE6_DROPPED_ALL)
else:
    PYSIDE6_DROPPED = {key: reason for key, reason in PYSIDE6_DROPPED_ALL.items()
                       if key in PYSIDE6_ENTRIES_BOTH_PLATFORMS}
    PYSIDE6_DROPPED.update(PYSIDE6_DROPPED_POSIX)

#: 解释器自己写出来的，不是 wheel 的内容：装过的那份前缀里有，刚解开的那份里没有。
PYSIDE6_IGNORED = {
    "*-*.dist-info/INSTALLER":
        "pip's bookkeeping: it only exists where pip did the install, and the package is not a pip installation",
    "*-*.dist-info/REQUESTED":
        "pip's bookkeeping: it only exists where somebody asked for that wheel by name, and the package is not a "
        "pip installation",
    "*/__pycache__/**":
        "compiled bytecode: it keeps the absolute source path of the machine that compiled it, and the interpreter "
        "writes its own on the first run anyway",
}

#: 这几份绑定要的 Qt 模块不在这份 Qt 里：钉住的安装只装 qtbase + qtdeclarative（qtsvg 与 qttools 不在其中），
#: 所以这些扩展模块在包里根本 import 不起来。与其发一份起不来的文件，不如说清为什么没有它。
#: 它们按名字点名，而且比「留下」那几条先判：PySide6/*.so 和 *.pyd 两条正则把整个模块目录都收进来了。
PYSIDE6_BINDINGS_WITHOUT_QT = ("QtDesigner", "QtHelp", "QtSvg", "QtSvgWidgets", "QtUiTools")
PYSIDE6_BINDING_SUFFIX = ".pyd" if common.IS_WINDOWS else ".abi3.so"
PYSIDE6_DROPPED_BY_NAME = {
    "PySide6/" + name + PYSIDE6_BINDING_SUFFIX:
        "the Qt module this binding wraps (Qt6%s) is not in this Qt: the pinned install carries qtbase and "
        "qtdeclarative, so no library for it exists here and the binding could not be imported inside the package"
        % name[len("Qt"):]
    for name in PYSIDE6_BINDINGS_WITHOUT_QT
}
#: wheel 带不带这几份绑定都行（明细按它的平台段定），理由两边都成立，所以「这条没命中」不算表写错了。
PYSIDE6_MAY_BE_ABSENT = tuple(PYSIDE6_DROPPED_BY_NAME)

def matches(rel, pattern):
    """逐段 glob：'*' 不跨 '/'，尾段 '**' 认领整棵子树。"""
    parts, pats = rel.split("/"), pattern.split("/")
    if pats and pats[-1] == "**":
        return len(parts) >= len(pats) and all(fnmatch.fnmatchcase(part, pat) for part, pat in zip(parts, pats[:-1]))
    return len(parts) == len(pats) and all(fnmatch.fnmatchcase(part, pat) for part, pat in zip(parts, pats))


def decision(rel):
    """-> ("keep" | "drop" | "ignore" | "unknown", 理由)。"""
    if rel in PYSIDE6_DROPPED_BY_NAME:
        return "drop", PYSIDE6_DROPPED_BY_NAME[rel]
    if any(matches(rel, pattern) for pattern in PYSIDE6_KEPT):
        return "keep", ""
    for pattern, why in PYSIDE6_DROPPED.items():
        if matches(rel, pattern):
            return "drop", why
    for pattern, why in PYSIDE6_IGNORED.items():
        if matches(rel, pattern):
            return "ignore", why
    return "unknown", ""


def source_roots(site):
    """两份 wheel 自己的目录：site-packages 里还住着别人的东西（pip 等），它们不归这张表管。"""
    roots = []
    for package in verify_pyside6.PACKAGES:
        module_dir = os.path.join(site, package["module"])
        if os.path.isdir(module_dir):
            roots.append((package["module"], module_dir))
        for dist_info in verify_pyside6.dist_info_dirs(site, package["project"]):
            roots.append((os.path.basename(dist_info), dist_info))
    return roots


def source_files(site):
    found = []
    for prefix, root in source_roots(site):
        for rel in common.walk_files(root):
            found.append("%s/%s" % (prefix, rel))
    return sorted(found)


def dropped_table():
    """整张剪裁表（含按名字点名的那几份），给清单与两向核用。"""
    merged = dict(PYSIDE6_DROPPED)
    merged.update(PYSIDE6_DROPPED_BY_NAME)
    return merged


def table_problems(site):
    """两向核这张剪裁表本身：表里每条都得命中，源里的每个文件都得有决定。"""
    files = source_files(site)
    problems = []
    for pattern in dropped_table():
        if pattern in PYSIDE6_MAY_BE_ABSENT:
            continue
        if not any(matches(rel, pattern) for rel in files):
            problems.append("[FAIL] the trim table still lists %s and this wheel no longer carries it: delete the "
                            "entry, or the reason beside it describes a file that is not there" % pattern)
    for rel in files:
        got, _why = decision(rel)
        if got == "unknown":
            problems.append("[FAIL] %s comes with the wheel and the trim table has no decision for it: keep it in "
                            "PYSIDE6_KEPT, or write down why it does not ship" % rel)
    return problems


def required_paths():
    """包里必需的绑定文件（包内相对路径）；打包与判据共用。"""
    site = SITE_IN_PACKAGE
    if not common.IS_WINDOWS:
        release = ".".join(verify_pyside6.PIN.split(".")[:2])
        return (
            "%s/PySide6/QtCore.abi3.so" % site,
            "%s/PySide6/QtGui.abi3.so" % site,
            "%s/PySide6/QtWidgets.abi3.so" % site,
            "%s/PySide6/libpyside6.abi3.so.%s" % (site, release),
            "%s/shiboken6/Shiboken.abi3.so" % site,
            "%s/shiboken6/libshiboken6.abi3.so.%s" % (site, release),
        )
    return (
        "%s/PySide6/QtCore.pyd" % site,
        "%s/PySide6/QtGui.pyd" % site,
        "%s/PySide6/QtWidgets.pyd" % site,
        "%s/PySide6/pyside6.abi3.dll" % site,
        "%s/shiboken6/Shiboken.pyd" % site,
        "%s/shiboken6/shiboken6.abi3.dll" % site,
    )


def packaged_objects(prefix):
    """包里那几份绑定里加载 Qt 的那几个文件（绝对路径）：白名单收的每一份 Qt 都得有人加载，它们也算。"""
    site = site_in(prefix)
    if not site:
        return []
    found = []
    for rel in source_files(site):
        if decision(rel)[0] != "keep" or not rel.endswith((".so", ".pyd", ".dll")):
            continue
        found.append(os.path.join(site, rel.replace("/", os.sep)))
    return found


def site_in(source_root):
    return verify_pyside6.site_packages(source_root)


def collect(package_root, prefix, verbose=True):
    """把前缀里那份钉住的安装收进包；-> (rc, 行, 记录)。"""
    rc, lines = verify_pyside6.check(prefix)
    if rc != 0:
        return 2, lines + ["[FAIL] the installed bindings are not the pinned ones, so nothing is collected: install "
                           "them with mise run fetch_pyside6"], []
    source = site_in(prefix)
    problems = table_problems(source)
    if problems:
        return 2, lines + problems, []
    target = os.path.join(package_root, SITE_IN_PACKAGE.replace("/", os.sep))
    os.makedirs(target, exist_ok=True)
    records, kept, dropped, ignored = [], 0, 0, 0
    for rel in source_files(source):
        got, _why = decision(rel)
        if got == "ignore":
            ignored += 1
            continue
        if got == "drop":
            dropped += 1
            continue
        full = os.path.join(source, rel.replace("/", os.sep))
        out = os.path.join(target, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copyfile(full, out)
        kept += 1
        records.append({"path": "%s/%s" % (SITE_IN_PACKAGE, rel), "source": "<site-packages>/%s" % rel,
                        "sha256": common.sha256_file(out), "size": os.path.getsize(out)})
        if verbose and rel.endswith(".pyd"):
            lines.append("[INFO]   %s <- <site-packages>/%s" % ("%s/%s" % (SITE_IN_PACKAGE, rel), rel))
    lines.append("[OK] the bindings are in the package: %d files under %s (PySide6 %s, the Qt pin) -- %d wheel files "
                 "do not ship (each one has its reason in PYSIDE6_DROPPED), %d interpreter files were skipped"
                 % (kept, SITE_IN_PACKAGE, verify_pyside6.PIN, dropped, ignored))
    return 0, lines, records


def check_package(package_root):
    """判包内那份绑定：版本/ABI、必需文件、剪裁表两向。-> (rc, 行)。"""
    python_dir = os.path.join(package_root, python_embed.PYTHON_DIR_NAME)
    site = os.path.join(python_dir, SITE_REL.replace("/", os.sep))
    lines = []
    rc, more = verify_pyside6.check(python_dir)
    lines += more
    if rc != 0:
        return 2, lines
    missing = [rel for rel in required_paths()
               if not os.path.isfile(os.path.join(package_root, rel.replace("/", os.sep)))]
    for rel in missing:
        lines.append("[FAIL] the package is missing a piece of the bindings: %s" % rel)
    if missing:
        return 2, lines
    bad = []
    for rel in common.walk_files(site):
        got, why = decision(rel)
        if got == "keep":
            continue
        if got == "ignore":
            bad.append("%s is in the package and it is interpreter output" % rel)
            continue
        if got == "drop":
            bad.append("%s is in the package and the trim decision drops it (%s)" % (rel, why))
            continue
        bad.append("%s is in the package and the trim table has no decision for it" % rel)
    if bad:
        return 2, lines + ["[FAIL] " + item for item in bad]
    lines.append("[OK] the packaged bindings are the pinned ones: PySide6 %s / abi3 installed at %s, every file there "
                 "is a kept file of the wheel, and not one dropped file came along"
                 % (verify_pyside6.PIN, SITE_IN_PACKAGE))
    return 0, lines


def print_info(package_root=None, prefix=None):
    found = {}
    source = site_in(prefix) if prefix else ""
    if source and os.path.isdir(source):
        for rel in source_files(source):
            got, _why = decision(rel)
            found[got] = found.get(got, 0) + 1
    print("[INFO] the pinned version: %s (tools/runtime/verify_qt.py QT_VERSION; the criterion is tools/runtime/verify_pyside6.py)"
          % verify_pyside6.PIN)
    print("[INFO] the package layout: %s" % SITE_IN_PACKAGE)
    print("[INFO] kept patterns: %s" % ", ".join(PYSIDE6_KEPT))
    print("[INFO] dropped patterns with a reason: %d; interpreter files: %d"
          % (len(PYSIDE6_DROPPED), len(PYSIDE6_IGNORED)))
    if prefix:
        print("[INFO] the prefix: %s" % prefix)
        print("[INFO] its site-packages: %s" % (source or "(not there)"))
        print("[INFO] decisions over what is there now: %s"
              % (", ".join("%s=%d" % item for item in sorted(found.items())) or "(nothing)"))
    if package_root:
        print("[INFO] the package tree to check: %s" % package_root)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="collecting PySide6 and shiboken6 into the package (%s, abi3)"
                                                 % verify_pyside6.PIN)
    parser.add_argument("--collect-into", default=None, metavar="DIR", help="the package root to collect into")
    parser.add_argument("--root", default=None, help="the CPython prefix to take the bindings from")
    parser.add_argument("--check", default=None, metavar="DIR", help="check an already assembled package root")
    parser.add_argument("--print-info", action="store_true", help="print the trim table and the decisions")
    args = parser.parse_args(argv)

    if args.print_info:
        prefix = args.root or os.environ.get(verify_pyside6.PREFIX_ENV) or ""
        return print_info(args.collect_into or args.check, os.path.abspath(prefix) if prefix else "")
    if args.check:
        rc, lines = check_package(os.path.abspath(args.check))
        for line in lines:
            print(line)
        return rc
    prefix = args.root or os.environ.get(verify_pyside6.PREFIX_ENV) or ""
    if not prefix:
        print("[FAIL] no CPython prefix was given (--root or $%s)" % verify_pyside6.PREFIX_ENV, file=sys.stderr)
        return 3
    rc, lines, _records = collect(os.path.abspath(args.collect_into or "."), os.path.abspath(prefix))
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
