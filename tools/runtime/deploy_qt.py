#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按包内白名单收集 Qt 运行库与插件。

windeployqt 只作交叉核对：它列出的每个名字都要在白名单或 QT_DROPPED 里，
白名单里的每项也要被列出或有写明理由。Qt 的 pin 由 verify_qt.py 判，这里不重写。
显式给的根是权威，错了就红；Linux 上还要核导入表闭包与 $ORIGIN RUNPATH。

用法：
    <python> tools/runtime/deploy_qt.py --print-info
    <python> tools/runtime/deploy_qt.py --list-candidates --exe EXE
    <python> tools/runtime/deploy_qt.py --collect-into DIR --exe EXE
    <python> tools/runtime/deploy_qt.py --self-test --exe EXE
"""
import argparse
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.portable import portable_common as common
from tools.runtime import verify_qt

QT_ROOT_ENV = "MMDM_QT_ROOT"
FETCH_COMMAND = "mise run fetch_qt"


class QtUnavailable(Exception):
    """Qt 找不到 / 不完整是响亮跳过，不是静默略过。"""


def qt_root_candidates(anchor=common.REPO_ROOT):
    return verify_qt.qt_candidates(anchor=anchor)


def resolve_qt_root(explicit=None, anchor=common.REPO_ROOT):
    """(Qt 根 或 None, 为什么, 候选表)；显式给的根是权威。"""
    declared = explicit or os.environ.get(QT_ROOT_ENV)
    cands = qt_root_candidates(anchor)
    if declared:
        path = os.path.abspath(declared)
        if os.path.isdir(path):
            return path, None, cands
        return None, ("$%s points at a directory that does not exist: %s (an explicit value is authoritative and never falls back to an automatic candidate)"
                      % (QT_ROOT_ENV, path)), cands
    auto, why = verify_qt.qt_root_auto(anchor=anchor)
    if auto:
        return auto, None, cands
    return None, why or "no installed Qt among the automatic candidates", cands


def render_candidates(cands):
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if os.path.isdir(path) else "(missing)")
                     for label, path in cands)


def skip_message(why, cands, extra=""):
    return ("[SKIP] the Qt toolchain is not on this machine (packaging needs it to collect the Qt runtime and plugins) -- it is a (b)-class toolchain item, "
            "a clean clone is supposed to be green.\n  reason: %s\n  candidates searched (in lookup order): %s\n  fetch back with: %s\n"
            "  the Qt pin and install-record criteria: tools/runtime/verify_qt.py (version %s) %s"
            % (why, render_candidates(cands), FETCH_COMMAND, verify_qt.QT_VERSION, extra))


def require_qt(explicit=None, anchor=common.REPO_ROOT):
    """显式给错就红；否则找不到是响亮跳过。"""
    root, why, cands = resolve_qt_root(explicit, anchor)
    if root is not None:
        marker = os.path.join(root, verify_qt.QT_PROBE_FILE.replace("/", os.sep))
        if not os.path.isfile(marker):
            message = ("the directory is on disk but %s is missing -- this does not look like an installed Qt root" % marker)
            if explicit or os.environ.get(QT_ROOT_ENV):
                raise AssertionError("[FAIL] " + message + "\n  " + render_candidates(cands))
            raise QtUnavailable(skip_message(message, cands))
        return root
    if explicit or os.environ.get(QT_ROOT_ENV):
        raise AssertionError("[FAIL] Qt: %s\n  candidates searched: %s\n  fetch back with: %s"
                             % (why, render_candidates(cands), FETCH_COMMAND))
    raise QtUnavailable(skip_message(why, cands))


def qt_pin_check(qt_root, timeout=600):
    """调用 verify_qt.py（rc=0 通过），-> (rc, 输出)，不重写那份判据。"""
    try:
        proc = subprocess.run([sys.executable, os.path.join(_HERE, "verify_qt.py"),
                               "--root", qt_root],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, "cannot run verify_qt.py: %s" % exc
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def windeployqt_path(qt_root):
    return os.path.join(qt_root, "bin", "windeployqt.exe")


def windeployqt_env(qt_root, base=None):
    """起 windeployqt 的 PATH 只留 pin 那份 Qt 的 bin；继承调用者的 PATH 会改变候选。"""
    env = dict(os.environ if base is None else base)
    env["PATH"] = os.path.abspath(os.path.join(qt_root, "bin"))
    return env


def windeployqt_candidates(qt_root, exe, timeout=600, base=None):
    """-> (候选名列表, 原始输出)；stdout 前置的进度点要先剥掉。"""
    tool = windeployqt_path(qt_root)
    if not os.path.isfile(tool):
        return [], "windeployqt not found: %s" % tool
    try:
        proc = subprocess.run([tool, "--dry-run", "--list", "relative", exe],
                              env=windeployqt_env(qt_root, base=base),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "cannot run windeployqt: %s" % exc
    blob = (proc.stdout or "") + (proc.stderr or "")
    names = []
    for line in (proc.stdout or "").splitlines():
        name = line.strip().lstrip(".")
        if name.lower().endswith(".dll") or "/" in name or "\\" in name:
            names.append(name.replace("\\", "/"))
    return names, blob


def qml_files_under(directory, prefix):
    """List a module directory's qmldir, .qml files and release plugin; debug dlls are skipped."""
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return []
    found = []
    released = set()
    if common.IS_WINDOWS:
        released = {name[:-5] + ".dll" for name in names if name.endswith("d.dll")}
    for name in names:
        if not os.path.isfile(os.path.join(directory, name)):
            continue
        if name.endswith(common.QML_PLUGIN_SUFFIX):
            if common.IS_WINDOWS and name not in released:
                continue
        elif not (name.endswith(".qml") or name == "qmldir"):
            continue
        found.append("%s/%s" % (prefix, name))
    return found


def qml_module_files(qt_root):
    found = []
    for module in common.QT_QML_MODULES:
        root = os.path.join(qt_root, "qml", module.replace("/", os.sep))
        found.extend(qml_files_under(root, "qml/" + module))
        for sub in common.QT_QML_MODULE_SUBDIRS.get(module, ()):
            found.extend(qml_files_under(os.path.join(root, sub.replace("/", os.sep)),
                                        "qml/%s/%s" % (module, sub)))
    return found


def whitelist_paths(qt_root=None):
    """白名单转包内路径；给了 Qt 根就按那份安装展开 QML 模块。"""
    found = list(common.QT_LIBRARY_WHITELIST)
    for directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            found.append("%s/%s" % (directory, name))
    if qt_root:
        found.extend(qml_module_files(qt_root))
    return found


#: 包内属于 Qt 插件的那些路径：它们落在 lib/ 的子目录里，来源是安装的 plugins/。
QT_PLUGIN_PATHS = frozenset("%s/%s" % (directory, name)
                            for directory, names in common.QT_PLUGIN_WHITELIST for name in names)
QT_PLUGIN_SOURCE_DIR = "plugins"


def candidate_names(qt_root=None):
    """白名单在 windeployqt 与 QT_EXTRA 里的说法：剥掉包内落点（lib/）之后的包根相对路径。"""
    if not common.IS_WINDOWS:
        return whitelist_paths(qt_root)
    prefix = common.QT_LIBRARY_DIR + "/"
    names = []
    for rel in whitelist_paths(qt_root):
        names.append(rel[len(prefix):] if rel.startswith(prefix) else rel)
    return names


def source_path(qt_root, rel):
    """包内相对路径 -> Qt 安装树里的绝对来源路径。"""
    if rel.startswith("qml/"):
        return os.path.join(qt_root, rel.replace("/", os.sep))
    if rel in QT_PLUGIN_PATHS:
        plugin_subtree = rel.split("/", 1)[1]
        return os.path.join(qt_root, QT_PLUGIN_SOURCE_DIR, plugin_subtree.replace("/", os.sep))
    if common.IS_WINDOWS:
        # 库在包里是 lib/，在 Qt 安装里是 bin/。
        if rel.startswith(common.QT_LIBRARY_DIR + "/"):
            return os.path.join(qt_root, "bin", rel.split("/", 1)[1])
        return os.path.join(qt_root, "bin", rel)
    return os.path.join(qt_root, rel.replace("/", os.sep))




def extra_key(name):
    """The QT_EXTRA key that covers an unlisted whitelist entry, or None; a "/" key covers its subtree."""
    if common.QT_EXTRA.get(name):
        return name
    for key, why in common.QT_EXTRA.items():
        if why and key.endswith("/") and name.startswith(key):
            return key
    return None


def extra_reason(name):
    """Reason for an unlisted whitelist entry, or None; a "/" entry covers its subtree."""
    key = extra_key(name)
    return common.QT_EXTRA[key] if key else None


def extra_lines(unlisted):
    """One line per distinct reason in QT_EXTRA, naming the unlisted entries it covers."""
    by_reason = {}
    for name in unlisted:
        key = extra_key(name)
        if key:
            by_reason.setdefault(common.QT_EXTRA[key], []).append((key, name))
    lines = []
    for reason, covered in sorted(by_reason.items(), key=lambda item: item[1][0][1]):
        keys = sorted({key for key, _name in covered})
        prefix = keys[0] if len(keys) == 1 and keys[0].endswith("/") else None
        scope = ("under %s" % prefix) if prefix else ", ".join(name for _key, name in covered)
        lines.append("[INFO] QT_EXTRA explains the %d whitelist %s windeployqt does not list (%s): %s"
                     % (len(covered), "entry" if len(covered) == 1 else "entries", scope, reason))
    return lines


def dropped_key(name):
    """The QT_DROPPED key that covers a candidate windeployqt listed, or None; a "/" key covers its subtree."""
    if name in common.QT_DROPPED:
        return name
    for key in common.QT_DROPPED:
        if key.endswith("/") and name.startswith(key):
            return key
    return None


def dropped_lines(accounted):
    """One line per QT_DROPPED entry, naming the candidates it keeps out of the package."""
    by_key = {}
    for name in accounted:
        by_key.setdefault(dropped_key(name), []).append(name)
    lines = []
    for key, names in sorted(by_key.items(), key=lambda item: item[1][0]):
        if key.endswith("/"):
            scope = ", ".join(name[len(key):] for name in names)
            lines.append("[INFO] not collecting the %d files of %s (%s): %s"
                         % (len(names), key, scope, common.QT_DROPPED[key]))
        else:
            lines.append("[INFO] not collecting %s: %s" % (key, common.QT_DROPPED[key]))
    return lines


def _dependency_tool():
    tool, tried = common.find_dependency_tool()
    if tool is None:
        raise AssertionError("[FAIL] no tool that reads import tables was found (%s): %s"
                             % ("dumpbin" if common.IS_WINDOWS else common.DEPENDENCY_TOOL_LINUX,
                                "; ".join(tried)))
    return tool


def _elf_closure(tool, starts, roots):
    """从 starts 出发读导入表，走完能在 roots 里解析到的名字；-> (resolved, unresolved)。"""
    resolved, unresolved, queue, seen = {}, set(), list(starts), set()
    while queue:
        path = queue.pop()
        key = os.path.abspath(path)
        if key in seen:
            continue
        seen.add(key)
        names, _blob = common.dependency_names(tool, path)
        for name in names:
            if name in resolved or name in unresolved:
                continue
            found = ""
            for root in roots:
                candidate = os.path.join(root, name)
                if os.path.isfile(candidate):
                    found = candidate
                    break
            if not found:
                unresolved.add(name)
                continue
            resolved[name] = found
            queue.append(found)
    return resolved, unresolved


def _qt_owned(name, roots):
    """是不是 Qt 的东西：名字是 Qt 的就认 Qt（含 Qt 没装的那些模块），其余按安装里有没有同名文件判。"""
    if name.startswith(("libQt6", "libQt5", "Qt6", "Qt5")):
        return True
    if roots:
        return any(os.path.isfile(os.path.join(root, name)) for root in roots)
    return False


def closure_crosscheck(qt_root, exe, extra_starts=()):
    """导入表闭包与白名单的双向核对。-> (rc, 行)。"""
    tool = _dependency_tool()
    roots = [os.path.join(qt_root, "lib")]
    wanted = [rel for rel in whitelist_paths(qt_root)]
    libs = {os.path.basename(rel): rel for rel in common.QT_LIBRARY_WHITELIST}
    starts = [exe] + [path for path in extra_starts if os.path.isfile(path)]
    starts += [source_path(qt_root, rel) for rel in wanted
               if rel in QT_PLUGIN_PATHS and rel.endswith(common.QML_PLUGIN_SUFFIX)]
    starts += [source_path(qt_root, rel) for rel in wanted
               if rel.startswith("qml/") and rel.endswith(common.QML_PLUGIN_SUFFIX)]
    resolved, _unresolved = _elf_closure(tool, [path for path in starts if os.path.isfile(path)], roots)
    lines = ["[INFO] the import tables were read with %s (%s): %d .so files from the window program, the plugins and "
             "the %d files of the packaged bindings, %d names resolved inside %s"
             % (tool[0], tool[1], len(starts), len([path for path in extra_starts if os.path.isfile(path)]),
                len(resolved), roots[0])]
    needed = {name for name in resolved if _qt_owned(name, roots)}
    missing = sorted(needed - set(libs))
    for name in missing:
        lines.append("[FAIL] %s needs %s and the whitelist does not collect it -- Qt changed what it needs and somebody "
                     "has to make the call (collect it, or write down why not)" % (os.path.basename(exe), name))
    unused = sorted(set(libs) - needed)
    for name in unused:
        lines.append("[FAIL] the whitelist collects %s and not one program in the package loads it -- either the name is "
                     "wrong, or that library is not needed at all" % name)
    if missing or unused:
        return 2, lines
    lines.append("[OK] the two-way reconciliation holds: the window program, the %d plugins and the %d files of the packaged bindings "
                 "resolve %d Qt libraries, which is exactly the whitelist (every one of them is loaded)"
                 % (len([rel for rel in wanted if rel in QT_PLUGIN_PATHS]),
                    len([path for path in extra_starts if os.path.isfile(path)]), len(needed)))
    return 0, lines


def crosscheck(qt_root, exe, base=None, extra_starts=()):
    """白名单与 windeployqt 的双向核对。-> (rc, 行)。"""
    if not common.IS_WINDOWS:
        return closure_crosscheck(qt_root, exe, extra_starts=extra_starts)
    listed, blob = windeployqt_candidates(qt_root, exe, base=base)
    lines = ["[INFO] windeployqt listed %d candidates (%s)" % (len(listed), windeployqt_path(qt_root))]
    if not listed:
        return 2, lines + ["[FAIL] windeployqt listed not a single candidate: %s"
                           % (blob.strip().splitlines()[-1] if blob.strip() else "(no output)")]
    listed_set = set(listed)
    wanted = set(candidate_names(qt_root))
    unlisted = sorted(wanted - listed_set)
    explained = [name for name in unlisted if extra_reason(name)]
        # 早退条件必须扣掉 QT_EXTRA，否则有理由的那条会 rc=2 却一行 FAIL 都没有。
    missing_in_list = [name for name in unlisted if not extra_reason(name)]
    accounted = [name for name in sorted(listed_set - wanted) if dropped_key(name)]
    unaccounted = [name for name in sorted(listed_set - wanted) if not dropped_key(name)]
    lines += extra_lines(explained)
    for name in missing_in_list:
        lines.append("[FAIL] the whitelist entry %s was not listed by windeployqt and QT_EXTRA has no reason either -- "
                     " either the name is wrong, or this Qt simply does not have it, or you owe it a reason" % name)
    for name in unaccounted:
        lines.append("[FAIL] windeployqt listed %s and it is neither in the whitelist nor in QT_DROPPED -- "
                     " Qt changed what it needs and somebody has to make the call (collect it, or write down why not)" % name)
    if missing_in_list or unaccounted:
        return 2, lines
    lines.append("[OK] the two-way reconciliation holds: %d whitelist entries (%d of them explained by QT_EXTRA as to why windeployqt"
                 " does not list them); the remaining %d candidates all have a reason in QT_DROPPED"
                 % (len(wanted), len(explained), len(accounted)))
    lines += dropped_lines(accounted)
    return 0, lines


def cli_is_qt_free(cli_exe, qt_root, base=None):
    """CLI 必须不链 Qt；问 windeployqt 而不是看 CMakeLists。"""
    if not common.IS_WINDOWS:
        tool = _dependency_tool()
        names, blob = common.dependency_names(tool, cli_exe)
        if not names and "Dynamic section" not in blob:
            return 2, ["[FAIL] cannot read the import table of the CLI (%s): %s"
                       % (cli_exe, blob.strip().splitlines()[-1] if blob.strip() else "(no output)")]
        links_qt = sorted(name for name in names if name.startswith(("libQt6", "libQt5")))
        if links_qt:
            return 2, ["[FAIL] the CLI (%s) links Qt: it imports %s -- the CLI not linking Qt is one of the reasons the "
                       "two exes are kept apart (the headless scenario)" % (cli_exe, ", ".join(links_qt))]
        return 0, ["[OK] the CLI does not link Qt: %s imports %d names and not one of them is a Qt library (the reason for "
                   "keeping the two exes apart holds)" % (os.path.basename(cli_exe), len(names))]
    listed, blob = windeployqt_candidates(qt_root, cli_exe, base=base)
    if listed:
        return 2, ["[FAIL] the CLI (%s) links Qt: windeployqt listed %s -- the CLI not linking Qt is one of the reasons the two exes are kept apart"
                   "(the headless scenario)" % (cli_exe, ", ".join(listed))]
    if "does not seem to be a Qt executable" not in blob:
        return 2, ["[FAIL] cannot tell whether the CLI (%s) is a Qt program: windeployqt listed no candidate and did not say it is not"
                   " a Qt program either. %s" % (cli_exe, blob.strip().splitlines()[-1] if blob.strip() else "(没有输出)")]
    return 0, ["[OK] the CLI does not link Qt: windeployqt says outright that %s is not a Qt program (the reason for keeping the two exes apart holds)"
               % os.path.basename(cli_exe)]


def generated_paths():
    """由本文件生成（不是从安装里搬）的包内文件。"""
    return tuple(rel for rel, _text, _why in generated_files())


def qt_conf_text():
    return common.QT_CONF_TEXT


def assembly_manifest_rel():
    """lib/ 里那份私有程序集清单的包内路径。"""
    return common.assembly_manifest_rel(common.QT_LIBRARY_DIR)


def assembly_members():
    """清单要列出的名字：白名单里落进 lib/ 的那些。"""
    prefix = common.QT_LIBRARY_DIR + "/"
    return sorted(rel[len(prefix):] for rel in common.QT_LIBRARY_WHITELIST if rel.startswith(prefix))


def generated_files():
    """<(包内路径, 内容, 一句话为什么)>：本平台由这个文件生成、不是从安装里搬的那几个。"""
    files = [(common.QT_CONF_NAME, qt_conf_text(),
              "it tells Qt where this package keeps lib/ (the libraries, and one directory per plugin under it) "
              "and qml/")]
    if common.IS_WINDOWS:
        files.append((assembly_manifest_rel(),
                      common.assembly_manifest_text(common.QT_LIBRARY_DIR, assembly_members()),
                      "it names the files the loader may resolve out of %s/ (the exe's manifest declares the"
                      " dependency on that assembly)" % common.QT_LIBRARY_DIR))
    return files


def collect(package_root, qt_root):
    """按白名单收 Qt 文件；-> (rc, 行)。"""
    lines = []
    libraries, plugins, qml = 0, 0, 0
    for rel in whitelist_paths(qt_root):
        source = source_path(qt_root, rel)
        if not os.path.isfile(source):
            return 2, lines + ["[FAIL] the Qt whitelist entry %s is not in %s (is the Qt install incomplete?)"
                               % (rel, source)]
        target = os.path.join(package_root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        if rel.startswith("qml/"):
            qml += 1
        elif rel in QT_PLUGIN_PATHS:
            plugins += 1
        else:
            libraries += 1
    lines.append("[INFO] the whitelist collected %d Qt files from <Qt install root>: %d libraries, %d plugins and %d QML files"
                 % (libraries + plugins + qml, libraries, plugins, qml))
    for rel, text, why in generated_files():
        target = os.path.join(package_root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target) or package_root, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        lines.append("[INFO]   %s <- generated (%s)" % (rel, why))
    return 0, lines


def _is_elf(path):
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == b"\x7fELF"
    except OSError:
        return False


def dependency_closure(package_root, tool, extra_roots=()):
    """从包里每个 exe 出发传递闭包，非系统依赖必须在包里；-> (rc, 行)。"""
    present = set()
    for rel in common.walk_files(package_root):
        present.add(os.path.basename(rel).lower())
    if not common.IS_WINDOWS:
        return elf_dependency_closure(package_root, tool, extra_roots)
    lines = ["[INFO] the transitive closure: %d files in the package, dumpbin = %s" % (len(present), tool[1])]
    missing = []
    queue = [rel for rel in common.walk_files(package_root) if rel.lower().endswith(".exe")]
    queue = [os.path.join(package_root, rel.replace("/", os.sep)) for rel in queue]
    seen = set()
    while queue:
        path = queue.pop()
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        modules, blob = common.dependency_names(tool, path)
        if not modules:
            return 2, lines + ["[FAIL] dumpbin cannot read the import table of %s: %s"
                               % (path, blob.strip().splitlines()[-1] if blob.strip() else "(没有输出)")]
        for module in modules:
            low = module.lower()
            if low.startswith(common.SYSTEM_PREFIXES) or low in common.SYSTEM_DLLS:
                continue
            if low in present:
                continue
            missing.append((os.path.relpath(path, package_root).replace("\\", "/"), module))
    if missing:
        for owner, module in sorted(set(missing)):
            lines.append("[FAIL] %s needs %s and the package does not have it (and it is not a system DLL)" % (owner, module))
        return 2, lines
    lines.append("[OK] the transitive closure is clean: every non-system dependency reached is in the package (%d files had their import table read)" % len(seen))
    return 0, lines


def elf_dependency_closure(package_root, tool, extra_roots=()):
    """ELF 传递闭包：导入项要么在包里、要么是发行版的；入口还要用 $ORIGIN RUNPATH。"""
    files = common.walk_files(package_root)
    present = {os.path.basename(rel).lower() for rel in files}
    roots = [root for root in extra_roots if root]
    if not roots:
        resolved, _why, _cands = resolve_qt_root()
        if resolved:
            roots = [os.path.join(resolved, "lib")]
    lines = ["[INFO] the transitive closure: %d files in the package, the import tables are read with %s (%s)"
             % (len(files), tool[0], tool[1])]
    checked, missing = 0, []
    for rel in files:
        full = os.path.join(package_root, rel.replace("/", os.sep))
        if not _is_elf(full):
            continue
        checked += 1
        names, blob = common.dependency_names(tool, full)
        if not names and "Dynamic section" not in blob:
        # 没有导入项的 ELF（例如只有数据的库）是正常的，读不出来才不是。
            return 2, lines + ["[FAIL] cannot read the import table of %s: %s"
                               % (rel, blob.strip().splitlines()[-1] if blob.strip() else "(no output)")]
        for name in names:
            if name.lower() in present:
                continue
            if _qt_owned(name, roots):
                missing.append((rel, name))
    if missing:
        for rel, name in sorted(set(missing)):
            lines.append("[FAIL] %s needs %s and the package does not have it (it belongs to the Qt install, not to the "
                         "distribution)" % (rel, name))
        return 2, lines
    for rel in (common.CLI_PACKAGE_NAME, common.GUI_PACKAGE_NAME):
        full = os.path.join(package_root, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            continue
        runpath = common.elf_runpath(tool, full)
        absolute = [item for item in runpath.split(":") if item and not item.startswith("$ORIGIN")]
        if not runpath:
            return 2, lines + ["[FAIL] %s carries no RUNPATH: it would only find its libraries on a machine that happens to "
                               "have the same Qt and CPython installed as the build machine" % rel]
        if absolute:
            return 2, lines + ["[FAIL] the RUNPATH of %s holds an absolute path: %s -- the package has to find its own "
                               "libraries ($ORIGIN)" % (rel, ", ".join(absolute))]
    lines.append("[OK] the transitive closure is clean: %d ELF files had their import table read, every non-distribution "
                 "dependency is in the package, and both entry points find their libraries through $ORIGIN" % checked)
    return 0, lines


def self_test(exe, explicit=None):
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    qt_root = require_qt(explicit)
    rc, blob = qt_pin_check(qt_root)
    note(rc == 0, "positive control: tools/runtime/verify_qt.py considers this Qt the pinned one (rc=%d)" % rc,
         blob.strip().splitlines()[-1] if blob.strip() else "")
    rc, lines = crosscheck(qt_root, exe)
    note(rc == 0, "positive control: the whitelist and windeployqt reconcile both ways (rc=%d)" % rc, " | ".join(lines[-3:]))
    saved = tuple(common.QT_LIBRARY_WHITELIST)
    bogus = "%s/Qt6Bogus.dll" % common.QT_LIBRARY_DIR if common.IS_WINDOWS else "lib/libQt6Bogus.so.6"
    try:
        common.QT_LIBRARY_WHITELIST = saved + (bogus,)
        rc, lines = crosscheck(qt_root, exe)
        note(rc == 2 and any("Qt6Bogus" in line for line in lines),
             "counter-evidence 1: one extra thing that does not exist in the whitelist => red and named (rc=%d)" % rc)
    finally:
        common.QT_LIBRARY_WHITELIST = saved
    #   windeployqt's own list varies with the environment, so the proof brings its own candidate.
    saved_candidates = globals()["windeployqt_candidates"]

    def one_more_candidate(*args, **kwargs):
        listed, blob = saved_candidates(*args, **kwargs)
        return listed + ["Qt6NoHome.dll"], blob

    try:
        globals()["windeployqt_candidates"] = one_more_candidate
        rc, lines = crosscheck(qt_root, exe)
        note(rc == 2 and any("Qt6NoHome.dll" in line for line in lines),
             "counter-evidence 2: a candidate that is neither in the whitelist nor in QT_DROPPED => red and named (rc=%d)" % rc)
    finally:
        globals()["windeployqt_candidates"] = saved_candidates
    rc, lines = crosscheck(qt_root, exe)
    note(rc == 0, "it has to turn green once restored (rc=%d)" % rc)
    if failures:
        print("[FAIL] %d self-proofs do not hold: %s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] self-proof: the positive control and both counter-evidence cases hold")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="the Qt deployment whitelist (ticket 03)")
    parser.add_argument("--qt-root", default=None, help="the Qt install root (default $MMDM_QT_ROOT, otherwise the automatic location)")
    parser.add_argument("--exe", default=None, help="which exe to ask windeployqt about (the GUI that was just built)")
    parser.add_argument("--print-info", action="store_true", help="the candidate table and the verdict (never goes red)")
    parser.add_argument("--list-candidates", action="store_true", help="print the windeployqt candidates")
    parser.add_argument("--collect-into", default=None, metavar="DIR", help="collect into this staging directory following the whitelist")
    parser.add_argument("--self-test", action="store_true", help="positive control plus every counter-evidence case")
    args = parser.parse_args(argv)

    if args.print_info:
        print("[INFO] the Qt version (the criterion lives in tools/runtime/verify_qt.py): %s" % verify_qt.QT_VERSION)
        print("[INFO] fetch command: %s" % FETCH_COMMAND)
        root, why, cands = resolve_qt_root(args.qt_root)
        for label, candidate in cands:
            print("[%s] %s -> %s" % ("OK" if os.path.isdir(candidate) else "  ", label, candidate))
        print("[INFO] verdict: %s" % (root or why))
        print("[INFO] the whitelist (%d entries): %s" % (len(whitelist_paths()), ", ".join(whitelist_paths())))
        return 0
    if args.self_test:
        return self_test(args.exe, args.qt_root)
    try:
        qt_root = require_qt(args.qt_root)
    except QtUnavailable as exc:
        print(str(exc))
        return 4
    if args.list_candidates:
        listed, blob = windeployqt_candidates(qt_root, args.exe)
        for name in listed:
            print(name)
        print("[INFO] %d in total" % len(listed))
        return 0 if listed else 2
    if args.collect_into:
        rc, lines = collect(args.collect_into, qt_root)
        for line in lines:
            print(line)
        count = len(whitelist_paths(qt_root)) + len(generated_files())
        print("[OK] collected %d Qt files" % count if rc == 0 else "[FAIL] the collection failed")
        return rc
    rc, lines = crosscheck(qt_root, args.exe)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
