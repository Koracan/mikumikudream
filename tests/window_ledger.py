#!/usr/bin/env python3
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import package_names  # noqa: E402 —— 入口名的唯一来源在 tools/，先把它所在目录放进搜索路径


# 一次窗口调用 = 一次窗口程序的进程启动，worker 在 spawn 那条缝上数真的 launch 次数，超预算即作废该模块结论
WINDOW_COLD_START_BUDGETS = {
    "test_11_portable_package": (35, "the whole-package acceptance drives the packaged window program"
        " (MikuMikuDream.exe, the package's name for the same program) through five blocks, and every arm starts its"
        " own process: its own data root, its own stdout and its own control port are the evidence, so one process"
        " cannot stand in for another. 35 launches in one run of this module (measured 2026-11-15); the number is the"
        " bound, so an arm that starts another window has to be argued for here instead of added silently"),
    "test_16_packaged_acceptance_extended": (6, "the extended package acceptance starts its own copy of the packaged"
        " window program per arm (the class-level session that the picture and the operator answers come from, the"
        " sanitized control-port arm and the window-path arm), because the sanitized environment's data root sits next"
        " to that process's own exe copy: 6 launches in one run of this module (measured 2026-11-15)"),
    "test_34_packaged_api_doc": (4, "the packaged API document is judged against what the packaged window"
        " program itself prints, so every arm has to ask that program again: the class-level payload plus the arms"
        " that doctor the package and ask again. 4 launches in one run of this module (measured 2026-11-15); the"
        " number is the bound"),
    "test_50_the_range_shrinks_and_the_cursor_stays": (1, "the beat after the edit that shrinks the live range:"
        " ONE real-display control port carries the whole string (the three keys written, physics on, the live"
        " preview, one beat, the last key deleted, one beat, the named scrub and the undo) because the beat that"
        " must not print the range sentence is that window's own clock and its own viewport batch, and the batch"
        " it hands over is one session's own history - a second launch would be another clock, another world and"
        " another batch. The host with no window is an mmdm.exe run (--session start), which costs no window at"
        " all and is where the byte products (the pose dump and the rendered picture) live. Every counter-proof is"
        " arithmetic over those two runs' readings doctored in memory and starts no window"),
    "test_72_run_all_subtree": (1, "the subtree arm starts the real window program exactly once, as the process the"
        " block hands down to the run: that process is what the killed run has to collect, and the criterion reads its"
        " end by identity (its own handle) instead of starting a second window. One launch in one run (measured"
        " 2026-11-15); a second window would mean the criterion judged a process the block never opened"),
}

WINDOWLESS_HOST_MODULES = {}

WINDOW_HOST_CLASSES = {
    "window-run": "what it judges is a window, a live widget, pixels, a screenshot, a menu, a modal, geometry or RHI - or the object under test is the window program itself",
}

WINDOW_HOST_REASONS = {
    "test_11_portable_package": "[window-run] the object under test is the shipped package, and one of the things it"
        " has to show is that the window program inside it really comes up: the window path, the control port in a"
        " sanitized environment and the preference-off arm each need that process's own stdout and its own data root."
        " A host with no window cannot stand in (there is no window program there at all), so this row stays on the"
        " window host and pays for its launches",
    "test_16_packaged_acceptance_extended": "[window-run] it drives the packaged window program as an agent would: the"
        " control port it opens, the window path of the new entry name and the picture that comes back are that"
        " process's own answers. The windowless host serves the byte products, not those answers, so this row stays"
        " on the window host and pays for its launches",
    "test_34_packaged_api_doc": "[window-run] the object it reads is the packaged window program's own payload:"
        " --api-json of that program is the independent source the document is reconciled against, and an arm that"
        " doctors the package has to ask that program again rather than trust the first answer. A host with no"
        " window has no such program to ask, so this row stays on the window host and pays for its launches",
    "test_50_the_range_shrinks_and_the_cursor_stays": "[window-run] what it judges is that window's own beat:"
        " after an edit that shrinks the live range, the batch the beat hands over (its frame, its instance count"
        " and its identity), the picture in hand, and that the window process prints no out-of-range sentence -"
        " beat_viewport and the viewport widget exist only in the program that links the interface layer, so a"
        " host with no window has no beat to judge. The byte products of that same edit are read on a host with"
        " no window (an mmdm.exe run, which costs this row no window). Every counter-proof is arithmetic over"
        " those two runs' readings doctored in memory and starts no window",
    "test_72_run_all_subtree": "[window-run] it needs a real window process to kill: the run it judges has to hand a"
        " process down to a block and then be killed, and the only process whose survival is a defect is the real"
        " window program (it holds build/mmdm_gui.exe open). A stand-in process would prove nothing about the lock"
        " the product's own exe takes",
}

# 数窗口冷启的钩子按可执行文件名认，不依赖 PATH 与环境变量，任何机器上数的是同一件事。
# 构建目录里那个与包里那个是同一个程序的两个入口名；名字取自打包那一侧的唯一来源，两处不再各写一份。
WINDOW_BINARY_NAME = package_names.GUI_BUILD_NAME
WINDOW_PACKAGED_BINARY_NAME = package_names.GUI_PACKAGE_NAME
WINDOW_BINARY_NAMES = (WINDOW_BINARY_NAME, WINDOW_PACKAGED_BINARY_NAME)

COLD_START_COMMAND_SAMPLE = 12

WINDOW_MODULE_MARK = "WINDOW-MODULE:"


def host_distribution_problems(windowless, reasons, budgets):
    problems = []
    for name in sorted(windowless):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        if not str(windowless[name] or "").strip():
            problems.append("%s: the reason is empty (a module that moved to the host with no window has to say why its criteria read the same there)"
                            % name)
        if name in budgets:
            problems.append("%s: it is registered as running on the host with no window **and** as having a window cold-start budget (one module, one host)"
                            % name)
    for name in sorted(reasons):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        reason = str(reasons[name] or "").strip()
        if not reason:
            problems.append("%s: the reason is empty (every module that stays on the host with a window has to name what it needs there and the host with no window does not serve)"
                            % name)
            continue
        tag = reason[1:].split("]", 1)[0] if reason.startswith("[") and "]" in reason else None
        if tag not in WINDOW_HOST_CLASSES:
            problems.append("%s: its reason does not start with one of the known host classes %s (got %r): the migration list has to say which kind of blocker it is"
                            % (name, sorted(WINDOW_HOST_CLASSES), reason[:60]))
        elif not reason.split("]", 1)[1].strip():
            problems.append("%s: its reason is only the class tag [%s] (every entry has to say what that module needs)"
                            % (name, tag))
    used = set()
    for reason in reasons.values():
        text = str(reason or "").strip()
        if text.startswith("[") and "]" in text:
            used.add(text[1:].split("]", 1)[0])
    for name in sorted(set(WINDOW_HOST_CLASSES) - used):
        problems.append("the host class [%s] is defined but no reason uses it (a class with no row is a false"
                        " statement about the world: %d classes are defined, %d of them are in use)"
                        % (name, len(WINDOW_HOST_CLASSES), len(used)))
    for name in sorted(budgets):
        if name not in reasons:
            problems.append("%s: it has a window cold-start budget but the host-distribution table does not say why it stays there"
                            % name)
    for name in sorted(reasons):
        if name not in budgets:
            problems.append("%s: the host-distribution table says it stays on the host with a window, but it has no window cold-start budget"
                            % name)
    return problems


def declared_window_modules(names=None):
    if names is None:
        from run_all_collect import module_names
        names = module_names("test_*.py")
    found = []
    for name in names:
        try:
            with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if WINDOW_MODULE_MARK in text:
            found.append(name)
    return found
