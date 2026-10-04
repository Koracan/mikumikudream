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
        return None, ("$%s 指了一个不存在的目录：%s（显式指定是权威，不回落到自动候选）"
                      % (QT_ROOT_ENV, path)), cands
    auto, why = verify_qt.qt_root_auto(anchor=anchor)
    if auto:
        return auto, None, cands
    return None, why or "自动候选里没有装好的 Qt", cands


def render_candidates(cands):
    return "; ".join("%s -> %s%s" % (label, path, "(存在)" if os.path.isdir(path) else "(不存在)")
                     for label, path in cands)


def skip_message(why, cands, extra=""):
    return ("[SKIP] Qt 工具链不在本机（打包需要它来收 Qt 的运行库与插件）—— 它是 (b) 类工具链，"
            "干净克隆本来就该绿。\n  原因：%s\n  找过的全部候选（按查找顺序）：%s\n  取回：%s\n"
            "  Qt 的 pin 与安装记录判据：tools/verify_qt.py（版本 %s）%s"
            % (why, render_candidates(cands), FETCH_COMMAND, verify_qt.QT_VERSION, extra))


def require_qt(explicit=None, anchor=common.REPO_ROOT):
    """拿到可用的 Qt 安装根；拿不到就抛 QtUnavailable（**响亮 skip**），显式指定错就是红。"""
    root, why, cands = resolve_qt_root(explicit, anchor)
    if root is not None:
        marker = os.path.join(root, "bin", "Qt6Core.dll")
        if not os.path.isfile(marker):
            message = ("目录在盘上，但 %s 不在 —— 这一份不像装好的 Qt 安装根" % marker)
            if explicit or os.environ.get(QT_ROOT_ENV):
                raise AssertionError("[FAIL] " + message + "\n  " + render_candidates(cands))
            raise QtUnavailable(skip_message(message, cands))
        return root
    if explicit or os.environ.get(QT_ROOT_ENV):
        raise AssertionError("[FAIL] Qt：%s\n  找过的全部候选：%s\n  取回：%s"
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
        return 2, "跑不动 verify_qt.py：%s" % exc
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

    反向的那条纪律见 tests/test_03_qt_whitelist.py 与 tests/test_15_packaged_acceptance_extended.py：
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
    传净化环境 + 一个会被忽略的 PATH，见 tests/test_03_qt_whitelist.py）。
    """
    tool = windeployqt_path(qt_root)
    if not os.path.isfile(tool):
        return [], "找不到 windeployqt：%s" % tool
    try:
        proc = subprocess.run([tool, "--dry-run", "--list", "relative", exe],
                              env=windeployqt_env(qt_root, base=base),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], "跑不动 windeployqt：%s" % exc
    blob = (proc.stdout or "") + (proc.stderr or "")
    names = []
    for line in (proc.stdout or "").splitlines():
        name = line.strip().lstrip(".")
        if name.lower().endswith(".dll") or "/" in name or "\\" in name:
            names.append(name.replace("\\", "/"))
    return names, blob


def whitelist_paths():
    """白名单 -> 包内相对路径列表（唯一来源：portable_common）。"""
    found = list(common.QT_DLL_WHITELIST)
    for directory, names in common.QT_PLUGIN_WHITELIST:
        for name in names:
            found.append("%s/%s" % (directory, name))
    return found


def source_path(qt_root, rel):
    """包内相对路径 -> Qt 安装树里的绝对来源路径。

    Qt 的布局是：**运行库**在 <Qt 根>/bin/，**插件**在 <Qt 根>/plugins/<目录>/。
    写成一处：收的时候与诊断的时候用的是同一个答案（写两处迟早有一处去 bin/ 里找插件）。
    """
    if "/" in rel:
        return os.path.join(qt_root, "plugins", rel.replace("/", os.sep))
    return os.path.join(qt_root, "bin", rel)


def source_label(rel):
    """来源的相对形态（**不许**出现构建机的绝对路径 —— 票 06 的用户故事 13）。"""
    if "/" in rel:
        return "<Qt 安装根>/plugins/%s" % rel
    return "<Qt 安装根>/bin/%s" % rel


def crosscheck(qt_root, exe, base=None):
    """白名单 vs windeployqt 的**双向**核对。-> (rc, [行])。

    会失败的路径（两条都有）：
      * 白名单里多一个 windeployqt 没列的东西 ⇒ 红（我们收了一个 Qt 不认为需要的文件）；
      * windeployqt 列了一个既不在白名单、也不在 QT_DROPPED 的东西 ⇒ 红（Qt 的需求变了，人要来做决定）。

    base 是"调用者的其余变量"（默认 = 真实环境）；判据要证明自己在**没有 Qt 的 PATH** 里也成立时
    传净化环境 —— 见 tests/test_03_qt_whitelist.py 的那条常规读数（票 15 Comments 的处置）。
    """
    listed, blob = windeployqt_candidates(qt_root, exe, base=base)
    lines = ["[INFO] windeployqt 列出 %d 个候选（%s）" % (len(listed), windeployqt_path(qt_root))]
    if not listed:
        return 2, lines + ["[FAIL] windeployqt 一个候选都没列出来：%s"
                           % (blob.strip().splitlines()[-1] if blob.strip() else "(没有输出)")]
    listed_set = set(listed)
    wanted = set(whitelist_paths())
    extra = {name for name in wanted if name in common.QT_EXTRA}
    # ★ 早退条件里必须**扣掉** QT_EXTRA ★ 实测：不扣的话 qoffscreen（有理由的那一条）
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
            lines.append("[INFO] 白名单里的 %s 不在 windeployqt 的候选里，但 QT_EXTRA 里有理由：%s"
                         % (name, common.QT_EXTRA[name]))
            continue
        lines.append("[FAIL] 白名单里的 %s 没被 windeployqt 列出来，而且 QT_EXTRA 里也没有理由 ——"
                     " 要么名字写错了，要么这一份 Qt 里根本没有它，要么你该给它写一条理由" % name)
    for name in unaccounted:
        lines.append("[FAIL] windeployqt 列了 %s，而它既不在白名单、也不在 QT_DROPPED 里 ——"
                     " Qt 的需求变了，需要有人做一次决定（收，还是写清为什么不收）" % name)
    if missing_in_list or unaccounted:
        return 2, lines
    lines.append("[OK] 双向核对通过：白名单 %d 条（其中 %d 条由 QT_EXTRA 说明为什么 windeployqt"
                 " 不列它）；候选里其余 %d 条都在 QT_DROPPED 里有理由"
                 % (len(wanted), len(extra), len(listed_set - wanted)))
    for name in sorted(listed_set - wanted):
        lines.append("[INFO]   不收 %s：%s" % (name, common.QT_DROPPED.get(name, "(见 QT_DROPPED 的目录前缀)")))
    return 0, lines


def cli_is_qt_free(cli_exe, qt_root, base=None):
    """CLI **必须不链 Qt**（spec 明说保留两个 exe 的好处就是这个）。-> (rc, [行])。

    判据不是"看一眼 CMakeLists"，而是问 windeployqt：它读导入表，不是 Qt 程序时会直说
    「does not seem to be a Qt executable.」。真的链了 Qt 就会列出候选 —— 那时这条红并点名。
    """
    listed, blob = windeployqt_candidates(qt_root, cli_exe, base=base)
    if listed:
        return 2, ["[FAIL] CLI（%s）链了 Qt：windeployqt 列出了 %s —— CLI 不链 Qt 是两个 exe"
                   "分开留着的全部理由（无头场景）" % (cli_exe, ", ".join(listed))]
    if "does not seem to be a Qt executable" not in blob:
        return 2, ["[FAIL] 判不出 CLI（%s）是不是 Qt 程序：windeployqt 既没列候选、也没说它不是"
                   " Qt 程序。%s" % (cli_exe, blob.strip().splitlines()[-1] if blob.strip() else "(没有输出)")]
    return 0, ["[OK] CLI 不链 Qt：windeployqt 明说 %s 不是 Qt 程序（两个 exe 分开留着的理由成立）"
               % os.path.basename(cli_exe)]


def collect(package_root, qt_root, verbose=True):
    """按白名单把 Qt 的文件收进暂存目录。-> (rc, [行], [记录])。

    记录里**没有**构建机的绝对路径：来源写成 `<Qt 安装根>/bin/...` 这样的**相对**形态（票 04 的同一条
    纪律：来源要进清单，但机器路径不许进包）。
    """
    lines, records = [], []
    for rel in whitelist_paths():
        source = source_path(qt_root, rel)
        if not os.path.isfile(source):
            return 2, lines + ["[FAIL] Qt 白名单里的 %s 不在 %s（Qt 安装不完整？）"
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
    return 0, lines, records


def dependency_closure(package_root, dumpbin, extra_roots=()):
    """传递闭包：从包里的**每个** exe 出发，走过的每个非系统依赖都必须在包里。-> (rc, [行, ...])

    会失败的路径：把 `platforms/qwindows.dll` 从白名单里删掉 ⇒ 它不在包里，而 Qt6Gui 会
    （在运行期）需要它 —— 不过那一条**静态**看不出（插件是按名字加载的，不是导入表里的），所以
    缺插件那条反证由**净化环境的出图**来判（票 09/10）。这里判的是**导入表**那条：
    任何一个 elf/dll 的导入项既不在包里、也不是系统 DLL ⇒ 红并点名。
    """
    present = set()
    for rel in common.walk_files(package_root):
        present.add(os.path.basename(rel).lower())
    lines = ["[INFO] 传递闭包：包里 %d 个文件，dumpbin = %s" % (len(present), dumpbin)]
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
        modules, blob = common.dumpbin_dependents(dumpbin, path)
        if not modules:
            return 2, lines + ["[FAIL] dumpbin 读不出 %s 的导入表：%s"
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
            lines.append("[FAIL] %s 需要 %s，而包里没有它（也不是系统 DLL）" % (owner, module))
        return 2, lines
    lines.append("[OK] 传递闭包干净：走过的每个非系统依赖都在包里（%d 个文件查过导入表）" % len(seen))
    return 0, lines


def self_test(exe, explicit=None):
    """正控 + 每条反证。返回 rc。"""
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, ("：" + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    qt_root = require_qt(explicit)
    rc, blob = qt_pin_check(qt_root)
    note(rc == 0, "正控：tools/verify_qt.py 认为这份 Qt 是 pin 的那一份（rc=%d）" % rc,
         blob.strip().splitlines()[-1] if blob.strip() else "")
    rc, lines = crosscheck(qt_root, exe)
    note(rc == 0, "正控：白名单与 windeployqt 双向核对通过（rc=%d）" % rc, " | ".join(lines[-3:]))
    # 反证①：白名单里加一个 windeployqt 不会列的东西 ⇒ 必须红
    saved = list(common.QT_DLL_WHITELIST)
    try:
        common.QT_DLL_WHITELIST = tuple(saved) + ("Qt6Bogus.dll",)
        rc, lines = crosscheck(qt_root, exe)
        note(rc == 2 and any("Qt6Bogus.dll" in line for line in lines),
             "反证①：白名单里多一个不存在的东西 ⇒ 红且点名（rc=%d）" % rc)
    finally:
        common.QT_DLL_WHITELIST = tuple(saved)
    # 反证②：windeployqt 列了一个没处去的名字 ⇒ 必须红（模拟：把一条 DROPPED 拿掉，再看 dxcompiler）
    saved_dropped = dict(common.QT_DROPPED)
    try:
        common.QT_DROPPED.pop("dxcompiler.dll", None)
        rc, lines = crosscheck(qt_root, exe)
        note(rc == 2 and any("dxcompiler.dll" in line for line in lines),
             "反证②：候选里出现一个没处去的名字 ⇒ 红且点名（rc=%d）" % rc)
    finally:
        common.QT_DROPPED.clear()
        common.QT_DROPPED.update(saved_dropped)
    rc, lines = crosscheck(qt_root, exe)
    note(rc == 0, "复原之后必须转绿（rc=%d）" % rc)
    if failures:
        print("[FAIL] 自证有 %d 条不成立：%s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] 自证：正控与 2 条反证全部成立")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Qt 部署白名单（票 03）")
    parser.add_argument("--qt-root", default=None, help="Qt 安装根（默认 $MMDM_QT_ROOT > 自动候选）")
    parser.add_argument("--exe", default=None, help="拿哪个 exe 去问 windeployqt（要刚才构建出来的 GUI）")
    parser.add_argument("--print-info", action="store_true", help="候选表与结论（不判红）")
    parser.add_argument("--list-candidates", action="store_true", help="打印 windeployqt 的候选")
    parser.add_argument("--collect-into", default=None, metavar="DIR", help="按白名单收进这个暂存目录")
    parser.add_argument("--self-test", action="store_true", help="正控 + 每条反证")
    args = parser.parse_args(argv)

    if args.print_info:
        print("[INFO] Qt 版本（判据在 tools/verify_qt.py）：%s" % verify_qt.QT_VERSION)
        print("[INFO] 取回命令：%s" % FETCH_COMMAND)
        root, why, cands = resolve_qt_root(args.qt_root)
        for label, candidate in cands:
            print("[%s] %s -> %s" % ("OK" if os.path.isdir(candidate) else "  ", label, candidate))
        print("[INFO] 结论：%s" % (root or why))
        print("[INFO] 白名单（%d 条）：%s" % (len(whitelist_paths()), ", ".join(whitelist_paths())))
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
        print("[INFO] 共 %d 条" % len(listed))
        return 0 if listed else 2
    if args.collect_into:
        rc, lines, records = collect(args.collect_into, qt_root)
        for line in lines:
            print(line)
        print("[OK] 收进 %d 个 Qt 文件" % len(records) if rc == 0 else "[FAIL] 收失败")
        return rc
    rc, lines = crosscheck(qt_root, args.exe)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
