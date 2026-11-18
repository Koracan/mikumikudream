#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Qt 部署白名单（票 03）：只收**真正需要**的 Qt 运行库与插件，并把 windeployqt 当**交叉核对**用。

## 为什么不是"把 windeployqt 装上就算了"

windeployqt 装的东西比我们需要的多（它会带 sqldrivers、translations，还会列一个取不到的
dxcompiler.dll）。"装完能跑"证明不了"装的是该装的那些" —— 于是本文件的做法是：

  * **白名单**（`tools/portable_common.py` 里那一份，唯一来源）决定**收什么**；
  * `windeployqt --dry-run --list relative` 决定**核对什么**：它列出的每一个候选都要有去处 ——
    要么在白名单里（收），要么在 QT_DROPPED 里（不收，且写清理由）。出现一个两者都不在的名字 ⇒ **红**，
    因为那说明"Qt 需要的东西变了，而我们的白名单没跟上"（这正是这条交叉核对存在的理由）；
  * 反方向也判：白名单里每一个文件都必须在 windeployqt 的候选里出现过，否则我们收了一个
    "Qt 自己都不认为需要"的东西（多半是名字写错了）。

## Qt 版本

Qt 的 pin 与"装了什么"的唯一判据是 `tools/verify_qt.py`（它读 `mmdm_qt_stamp.json` 并核
每个必需文件的 sha256）。本文件**不重写**那份判据，只是在打包时**调用**它：rc≠0 ⇒ 打包红。

## 用法

    <python> tools/deploy_qt.py --print-info
    <python> tools/deploy_qt.py --list-candidates --exe <mmdm_gui.exe>
    <python> tools/deploy_qt.py --collect-into <暂存目录> --exe <mmdm_gui.exe>
    <python> tools/deploy_qt.py --self-test --exe <mmdm_gui.exe>
"""
import argparse
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import portable_common as common  # noqa: E402
import verify_qt                    # noqa: E402 —— Qt 的 pin 与安装记录（唯一判据，不另写一份）

QT_ROOT_ENV = "MMDM_QT_ROOT"
FETCH_COMMAND = "mise run fetch_qt"


class QtUnavailable(Exception):
    """Qt 找不着 / 不完整 ⇒ **响亮 skip**（原因 + 全部候选 + 取回命令）。

    按 `docs/agents/dsh-layout.md` 的 §0.1，`.dsh/qt/**` 是 (b) 类的**工具链**：干净克隆 /
    没装 Qt 的机器**本来就该绿**（能判的都判了，剩下的是**响亮**的"这次没判"）。
    """


def qt_root_candidates(anchor=common.REPO_ROOT):
    """找过的**全部**候选（顺序 = `tools/dsh_root.py` 的契约，不在这里另拼一套）。"""
    return verify_qt.qt_candidates(anchor=anchor)


def resolve_qt_root(explicit=None, anchor=common.REPO_ROOT):
    """(Qt 安装根 或 None, 为什么, 候选表)。

    显式（`--qt-root` / `$MMDM_QT_ROOT`）是**权威**：指定了就不回落到自动候选。
    没显式指定时用 `verify_qt.qt_root_auto()`（主检出 > anchor > 祖先链）。
    """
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
            "  the Qt pin and install-record criteria: tools/verify_qt.py (version %s) %s"
            % (why, render_candidates(cands), FETCH_COMMAND, verify_qt.QT_VERSION, extra))


def require_qt(explicit=None, anchor=common.REPO_ROOT):
    """拿到可用的 Qt 安装根；拿不到就抛 QtUnavailable（**响亮 skip**），显式指定错就是红。"""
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
    """调 tools/verify_qt.py（rc=0 通过）。-> (rc, blob)。**不重写**那份判据。"""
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
    """起 windeployqt 用的环境：**PATH 只留 pin 的那一份 Qt 的 bin**（票 15 Comments 的实测）。

    为什么必须**完全自己给**、而不是继承调用者的 PATH —— 两件事都会改掉候选清单（本机实测）：

      ① windeployqt 靠 PATH 解析它自己的依赖。调用者（判据 / 打包脚本）的 PATH 上没有 Qt 时它
         仍然能跑，但它列出来的候选从 14 个掉到 13 个 —— 于是「把 dxcompiler.dll 从 QT_DROPPED
         里拿掉 ⇒ 必须 rc=2」这一条**根本没发生**（那个名字压根没被列出来），交叉核对于是报
         「双向核对通过」并返回 rc=0：判据红，而它本该抓住的正是「自己被环境吃了」这件事。
      ② 更隐蔽的一层（本机实测）：候选清单里那个 dxcompiler.dll **不是我们 pin 的那一份 Qt 带
         的**（$QT/bin 里没有它），它是 windeployqt 从 PATH 上的**别的东西**里找到的 ——
         本机是 \"D:\\Program Files\\Video2X Qt6\" 与 Windows SDK 的 bin。于是「PATH 上恰好
         装了另一份 Qt」也会改掉清单，而它与我们要打包的那一份毫无关系。

    所以 PATH 只给 pin 的那一份 Qt 的 bin（windeployqt 与它要用的 Qt6Core.dll 等都在那儿），
    **不继承**调用者的 PATH；其余环境变量照常继承（base 给什么就是什么）。候选清单于是只由
    「pin 的那一份 Qt + 我们那个 exe」决定，与跑它那台机器无关。

    反向的那条纪律见 tests/test_08_qt_whitelist.py 与 tests/test_16_packaged_acceptance_extended.py：
    「PATH 里没有 Qt 时那条臂仍然绿」+「弹掉一个真被用到的 dll 必须红」。
    """
    env = dict(os.environ if base is None else base)
    env["PATH"] = os.path.abspath(os.path.join(qt_root, "bin"))
    return env


def windeployqt_candidates(qt_root, exe, timeout=600, base=None):
    """跑 `windeployqt --dry-run --list relative <exe>`。-> (候选名列表, 原始输出)。

    windeployqt 会往 stdout 前面打一个进度点（实测：第一行是 `.Qt6Core.dll`），所以逐行
    `lstrip(".")` 之后再判 —— 不这么做的话白名单里第一条永远"没被列出来"，交叉核对就假红。

    PATH 由 windeployqt_env() 自己给（**只有** pin 的那一份 Qt 的 bin）：windeployqt 靠 PATH
    解析依赖，吃调用者的 PATH 会让候选清单随机器变（本机实测 13 / 14 / 15 三种，见 windeployqt_env
    的注释）。base 传进来的只是「其余环境变量」（判据要证明自己在没有 Qt 的 PATH 里也成立时，
    传净化环境 + 一个会被忽略的 PATH，见 tests/test_08_qt_whitelist.py）。
    """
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
    """One directory of a module: its qmldir, its .qml files and its release plugin. -> package paths.

    The .dll files in those directories come in release/debug pairs; only the release one is collected (the
    debug name is the release name with a d before the suffix).
    """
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
                continue      # 那一对里的 debug 变体
        elif not (name.endswith(".qml") or name == "qmldir"):
            continue
        found.append("%s/%s" % (prefix, name))
    return found


def qml_module_files(qt_root):
    """The files of the QML modules the window imports, as package-relative paths.

    A module ships whole: its qmldir, its .qml files and its release plugin, plus the subdirectories named in
    common.QT_QML_MODULE_SUBDIRS (the ones a module's own qmldir points into).
    """
    found = []
    for module in common.QT_QML_MODULES:
        root = os.path.join(qt_root, "qml", module.replace("/", os.sep))
        found.extend(qml_files_under(root, "qml/" + module))
        for sub in common.QT_QML_MODULE_SUBDIRS.get(module, ()):
            found.extend(qml_files_under(os.path.join(root, sub.replace("/", os.sep)),
                                        "qml/%s/%s" % (module, sub)))
    return found


def whitelist_paths(qt_root=None):
    """白名单 -> 包内相对路径列表（唯一来源：portable_common）。

    qt_root given: the QML modules are expanded against that install, because which files a module holds is
    the install's business, not a second hand-written list. Without it only the entries whose names are
    literal (libraries, plugins, module signatures) come back - the package checks that need nothing from a
    Qt install read that form.
    """
    found = list(common.QT_LIBRARY_WHITELIST)
    for directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            found.append("%s/%s" % (directory, name))
    if qt_root:
        found.extend(qml_module_files(qt_root))
    return found


def source_path(qt_root, rel):
    """包内相对路径 -> Qt 安装树里的绝对来源路径。

    Qt 的布局是：**运行库**在 <Qt 根>/bin/，**插件**在 <Qt 根>/plugins/<目录>/，**QML 模块**在
    <Qt 根>/qml/<模块>/。写成一处：收的时候与诊断的时候用的是同一个答案。
    """
    if rel.startswith("qml/"):
        return os.path.join(qt_root, rel.replace("/", os.sep))
    if common.IS_WINDOWS:
        if "/" in rel:
            return os.path.join(qt_root, "plugins", rel.replace("/", os.sep))
        return os.path.join(qt_root, "bin", rel)
    #   Linux：运行库在 <Qt 根>/lib，插件在 <Qt 根>/plugins —— 包内路径与那一层的名字一致。
    return os.path.join(qt_root, rel.replace("/", os.sep))


def source_label(rel):
    """来源的相对形态（**不许**出现构建机的绝对路径 —— 票 06 的用户故事 13）。"""
    if rel.startswith("qml/"):
        return "<Qt install root>/%s" % rel
    if common.IS_WINDOWS:
        if "/" in rel:
            return "<Qt install root>/plugins/%s" % rel
        return "<Qt install root>/bin/%s" % rel
    return "<Qt install root>/%s" % rel


def extra_reason(name):
    """The written reason for a whitelist entry windeployqt does not list, or None.

    An entry is either one exact name or a directory form ending in "/" (the QML modules are one such
    directory): every file under it shares that single reason.
    """
    reason = common.QT_EXTRA.get(name)
    if reason:
        return reason
    for key, why in common.QT_EXTRA.items():
        if key.endswith("/") and name.startswith(key):
            return why
    return None


def _dependency_tool():
    tool, tried = common.find_dependency_tool()
    if tool is None:
        raise AssertionError("[FAIL] no tool that reads import tables was found (%s): %s"
                             % ("dumpbin" if common.IS_WINDOWS else common.DEPENDENCY_TOOL_LINUX,
                                "; ".join(tried)))
    return tool


def _elf_closure(tool, starts, roots):
    """从 starts 出发读导入表，把能在 roots 里解析到的名字逐层走完。-> (resolved {名字: 路径}, unresolved set)。"""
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
    """这个名字是不是**这一份 Qt** 的东西。

    判据是**那份安装里真有一个同名文件**（roots 给的就是它的 lib 目录）：名字像不像 Qt 不算数 ——
    这个包同时链着 Qt 自带的 ICU 73（随包走）与发行版的 ICU 74（nanoem 那一侧，属于系统）。
    没有 Qt 安装可问的时候（判据在别人的机器上跑，那一份可能不在）只剩名字这一条，那时只认 libQt*：
    ICU 是发行版真的会给的东西，按名字收进来就会把"系统库"判成"我们漏了"。
    """
    if roots:
        return any(os.path.isfile(os.path.join(root, name)) for root in roots)
    return name.startswith(("libQt6", "libQt5"))


def closure_crosscheck(qt_root, exe):
    """这个平台上的**双向**核对：导入表闭包 vs 白名单。-> (rc, [行])。

    那边的 windeployqt 回答的是"Qt 认为这个程序需要什么"；这里同一件事由**导入表**回答：
      * 从包内那个窗口程序出发，连同每一个白名单插件（它们是按名字加载的，所以从它们各自出发），
        把能在 <Qt 根>/lib 里解析到的依赖走完；
      * 走出来的每一个名字都得在白名单里 ⇒ 否则"Qt 需要的东西变了，白名单没跟上"；
      * 白名单里的每一个运行库都得被走到 ⇒ 否则收了一个没有任何东西加载的文件。
    插件与 QML 模块是**按名字加载**的，静态上看不出"谁需要它们"——它们由白名单逐个点名（与 Windows 那份
    同一个做法），所以这一条只核运行库那一半。
    """
    tool = _dependency_tool()
    roots = [os.path.join(qt_root, "lib")]
    wanted = [rel for rel in whitelist_paths(qt_root)]
    libs = {os.path.basename(rel): rel for rel in common.QT_LIBRARY_WHITELIST}
    starts = [exe] + [source_path(qt_root, rel) for rel in wanted
                      if rel.startswith("plugins/") and rel.endswith(common.QML_PLUGIN_SUFFIX)]
    starts += [source_path(qt_root, rel) for rel in wanted
               if rel.startswith("qml/") and rel.endswith(common.QML_PLUGIN_SUFFIX)]
    resolved, _unresolved = _elf_closure(tool, [path for path in starts if os.path.isfile(path)], roots)
    lines = ["[INFO] the import tables were read with %s (%s): %d .so files from the window program and the plugins, "
             "%d names resolved inside %s" % (tool[0], tool[1], len(starts), len(resolved), roots[0])]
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
    lines.append("[OK] the two-way reconciliation holds: the window program and the %d plugins resolve %d Qt libraries, "
                 "which is exactly the whitelist (every one of them is loaded)"
                 % (len([rel for rel in wanted if rel.startswith("plugins/")]), len(needed)))
    return 0, lines


def crosscheck(qt_root, exe, base=None):
    """白名单 vs windeployqt 的**双向**核对。-> (rc, [行])。

    会失败的路径（两条都有）：
      * 白名单里多一个 windeployqt 没列的东西 ⇒ 红（我们收了一个 Qt 不认为需要的文件）；
      * windeployqt 列了一个既不在白名单、也不在 QT_DROPPED 的东西 ⇒ 红（Qt 的需求变了，人要来做决定）。

    base 是"调用者的其余变量"（默认 = 真实环境）；判据要证明自己在**没有 Qt 的 PATH** 里也成立时
    传净化环境 —— 见 tests/test_08_qt_whitelist.py 的那条常规读数（票 15 Comments 的处置）。
    """
    if not common.IS_WINDOWS:
        return closure_crosscheck(qt_root, exe)
    listed, blob = windeployqt_candidates(qt_root, exe, base=base)
    lines = ["[INFO] windeployqt listed %d candidates (%s)" % (len(listed), windeployqt_path(qt_root))]
    if not listed:
        return 2, lines + ["[FAIL] windeployqt listed not a single candidate: %s"
                           % (blob.strip().splitlines()[-1] if blob.strip() else "(no output)")]
    listed_set = set(listed)
    wanted = set(whitelist_paths(qt_root))
    extra = {name for name in wanted if extra_reason(name)}
    # 早退条件里必须**扣掉** QT_EXTRA 实测：不扣的话 qoffscreen（有理由的那一条）
    # 会让 missing_in_list 非空 ⇒ 返回 rc=2 却一行 [FAIL] 都没有 —— 最难查的那种红。
    missing_in_list = sorted((wanted - listed_set) - extra)
    unaccounted = []
    for name in sorted(listed_set - wanted):
        if name in common.QT_DROPPED:
            continue
        if any(name.startswith(prefix) for prefix in common.QT_DROPPED if prefix.endswith("/")):
            continue
        unaccounted.append(name)
    for name in sorted(wanted):
        if name in listed_set:
            continue
        if name in extra:
            lines.append("[INFO] the whitelist entry %s is not among the windeployqt candidates, but QT_EXTRA has a reason for it: %s"
                         % (name, extra_reason(name)))
            continue
        lines.append("[FAIL] the whitelist entry %s was not listed by windeployqt and QT_EXTRA has no reason either -- "
                     " either the name is wrong, or this Qt simply does not have it, or you owe it a reason" % name)
    for name in unaccounted:
        lines.append("[FAIL] windeployqt listed %s and it is neither in the whitelist nor in QT_DROPPED -- "
                     " Qt changed what it needs and somebody has to make the call (collect it, or write down why not)" % name)
    if missing_in_list or unaccounted:
        return 2, lines
    lines.append("[OK] the two-way reconciliation holds: %d whitelist entries (%d of them explained by QT_EXTRA as to why windeployqt"
                 " does not list them); the remaining %d candidates all have a reason in QT_DROPPED"
                 % (len(wanted), len(extra), len(listed_set - wanted)))
    for name in sorted(listed_set - wanted):
        lines.append("[INFO]   not collecting %s: %s" % (name, common.QT_DROPPED.get(name, "(see the directory prefixes in QT_DROPPED)")))
    return 0, lines


def cli_is_qt_free(cli_exe, qt_root, base=None):
    """CLI **必须不链 Qt**（spec 明说保留两个 exe 的好处就是这个）。-> (rc, [行])。

    判据不是"看一眼 CMakeLists"，而是问 windeployqt：它读导入表，不是 Qt 程序时会直说
    「does not seem to be a Qt executable.」。真的链了 Qt 就会列出候选 —— 那时这条红并点名。
    """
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
    """由这个文件**生成**（不是从 Qt 安装里搬）的包内文件：这个平台上要一份 qt.conf。

    Windows 不需要它：那边 Qt 在 exe 自己的目录里找插件，而 DLL 就在 exe 旁边。这个平台的布局是
    lib/ + plugins/ + qml/，Qt 只有读了 qt.conf 才知道它们在哪（否则它去问**编译进去**的那个前缀）。
    """
    return () if common.IS_WINDOWS else (common.QT_CONF_NAME,)


def qt_conf_text():
    return common.QT_CONF_TEXT


def collect(package_root, qt_root, verbose=True):
    """按白名单把 Qt 的文件收进暂存目录。-> (rc, [行], [记录])。

    记录里**没有**构建机的绝对路径：来源写成 `<Qt 安装根>/bin/...` 这样的**相对**形态（票 04 的同一条
    纪律：来源要进清单，但机器路径不许进包）。
    """
    lines, records = [], []
    for rel in whitelist_paths(qt_root):
        source = source_path(qt_root, rel)
        if not os.path.isfile(source):
            return 2, lines + ["[FAIL] the Qt whitelist entry %s is not in %s (is the Qt install incomplete?)"
                               % (rel, source)], records
        target = os.path.join(package_root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        records.append({"path": rel,
                        "source": source_label(rel),
                        "sha256": common.sha256_file(target),
                        "size": os.path.getsize(target)})
        if verbose:
            lines.append("[INFO]   %s <- %s" % (rel, source_label(rel)))
    for rel in generated_paths():
        target = os.path.join(package_root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target) or package_root, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(qt_conf_text())
        records.append({"path": rel, "source": "generated:<the package layout>",
                        "sha256": common.sha256_file(target), "size": os.path.getsize(target)})
        if verbose:
            lines.append("[INFO]   %s <- generated (it tells Qt where this package keeps plugins/ and qml/)" % rel)
    return 0, lines, records


def _is_elf(path):
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == b"\x7fELF"
    except OSError:
        return False


def dependency_closure(package_root, tool, extra_roots=()):
    """传递闭包：从包里的**每个** exe 出发，走过的每个非系统依赖都必须在包里。-> (rc, [行, ...])

    会失败的路径：把 `platforms/qwindows.dll` 从白名单里删掉 ⇒ 它不在包里，而 Qt6Gui 会
    （在运行期）需要它 —— 不过那一条**静态**看不出（插件是按名字加载的，不是导入表里的），所以
    缺插件那条反证由**净化环境的出图**来判（票 09/10）。这里判的是**导入表**那条：
    任何一个 elf/dll 的导入项既不在包里、也不是系统 DLL ⇒ 红并点名。
    """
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
    """这个平台上的传递闭包：包里的每个 ELF 的导入项，要么在包里，要么是发行版的。-> (rc, [行])。

    与 Windows 那一条的差别只有"什么算系统的东西"：那里是一张 DLL 名单，这里是**否定式**的
    —— 只有"这一份 Qt 的东西"（ICU 也算）必须随包走，其余（libc / libstdc++ / libX11 …）属于发行版。
    另外核一条 Windows 上不存在的事：两个入口的 RUNPATH 必须是 $ORIGIN 相对的那一种，否则包只在
    装了同一份 Qt / CPython 的机器上跑得起来。
    """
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
            #   一份**没有导入项**的 ELF（例如 libicudata：它只有数据）是正常的，读不出来才不是。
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
    """正控 + 每条反证。返回 rc。"""
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    qt_root = require_qt(explicit)
    rc, blob = qt_pin_check(qt_root)
    note(rc == 0, "positive control: tools/verify_qt.py considers this Qt the pinned one (rc=%d)" % rc,
         blob.strip().splitlines()[-1] if blob.strip() else "")
    rc, lines = crosscheck(qt_root, exe)
    note(rc == 0, "positive control: the whitelist and windeployqt reconcile both ways (rc=%d)" % rc, " | ".join(lines[-3:]))
    # 反证①：白名单里加一个 windeployqt 不会列的东西 ⇒ 必须红
    saved = list(common.QT_DLL_WHITELIST)
    try:
        common.QT_DLL_WHITELIST = tuple(saved) + ("Qt6Bogus.dll",)
        rc, lines = crosscheck(qt_root, exe)
        note(rc == 2 and any("Qt6Bogus.dll" in line for line in lines),
             "counter-evidence 1: one extra thing that does not exist in the whitelist => red and named (rc=%d)" % rc)
    finally:
        common.QT_DLL_WHITELIST = tuple(saved)
    # 反证②：windeployqt 列了一个没处去的名字 ⇒ 必须红（模拟：把一条 DROPPED 拿掉，再看 dxcompiler）
    saved_dropped = dict(common.QT_DROPPED)
    try:
        common.QT_DROPPED.pop("dxcompiler.dll", None)
        rc, lines = crosscheck(qt_root, exe)
        note(rc == 2 and any("dxcompiler.dll" in line for line in lines),
             "counter-evidence 2: a name among the candidates that has nowhere to go => red and named (rc=%d)" % rc)
    finally:
        common.QT_DROPPED.clear()
        common.QT_DROPPED.update(saved_dropped)
    rc, lines = crosscheck(qt_root, exe)
    note(rc == 0, "it has to turn green once restored (rc=%d)" % rc)
    if failures:
        print("[FAIL] %d self-proofs do not hold: %s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] self-proof: the positive control and both counter-evidence cases hold")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="the Qt deployment whitelist (ticket 03)")
    parser.add_argument("--qt-root", default=None, help="the Qt install root (default $MMDM_QT_ROOT, then the automatic candidates)")
    parser.add_argument("--exe", default=None, help="which exe to ask windeployqt about (the GUI that was just built)")
    parser.add_argument("--print-info", action="store_true", help="the candidate table and the verdict (never goes red)")
    parser.add_argument("--list-candidates", action="store_true", help="print the windeployqt candidates")
    parser.add_argument("--collect-into", default=None, metavar="DIR", help="collect into this staging directory following the whitelist")
    parser.add_argument("--self-test", action="store_true", help="positive control plus every counter-evidence case")
    args = parser.parse_args(argv)

    if args.print_info:
        print("[INFO] the Qt version (the criterion lives in tools/verify_qt.py): %s" % verify_qt.QT_VERSION)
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
        rc, lines, records = collect(args.collect_into, qt_root)
        for line in lines:
            print(line)
        print("[OK] collected %d Qt files" % len(records) if rc == 0 else "[FAIL] the collection failed")
        return rc
    rc, lines = crosscheck(qt_root, args.exe)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
