#!/usr/bin/env python3
import os

HERE = os.path.dirname(os.path.abspath(__file__))


# 一次窗口调用 = 一次 mmdm_gui.exe 的进程启动，worker 在 spawn 那条缝上数真的 launch 次数，超预算即作废该模块结论
WINDOW_COLD_START_BUDGETS = {
    "test_428_the_range_shrinks_and_the_cursor_stays": (1, "the beat after the edit that shrinks the live range:"
        " ONE real-display control port carries the whole string (the three keys written, physics on, the live"
        " preview, one beat, the last key deleted, one beat, the named scrub and the undo) because the beat that"
        " must not print the range sentence is that window's own clock and its own viewport batch, and the batch"
        " it hands over is one session's own history - a second launch would be another clock, another world and"
        " another batch. The host with no window is an mmdm.exe run (--session start), which costs no window at"
        " all and is where the byte products (the pose dump and the rendered picture) live. Every counter-proof is"
        " arithmetic over those two runs' readings doctored in memory and starts no window"),
}

WINDOWLESS_HOST_MODULES = {}

WINDOW_HOST_CLASSES = {
    "window-run": "what it judges is a window, a live widget, pixels, a screenshot, a menu, a modal, geometry or RHI - or the object under test is the window program itself",
}

WINDOW_HOST_REASONS = {
    "test_428_the_range_shrinks_and_the_cursor_stays": "[window-run] what it judges is that window's own beat:"
        " after an edit that shrinks the live range, the batch the beat hands over (its frame, its instance count"
        " and its identity), the picture in hand, and that the window process prints no out-of-range sentence -"
        " beat_viewport and the viewport widget exist only in the program that links the interface layer, so a"
        " host with no window has no beat to judge. The byte products of that same edit are read on a host with"
        " no window (an mmdm.exe run, which costs this row no window). Every counter-proof is arithmetic over"
        " those two runs' readings doctored in memory and starts no window",
}

# 数窗口冷启的钩子按可执行文件名认，不依赖 PATH 与环境变量，任何机器上数的是同一件事
WINDOW_BINARY_NAME = "mmdm_gui.exe"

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
