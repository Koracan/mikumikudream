#!/usr/bin/env python3
"""Where the window program is: the exe and the <Qt root>/bin it needs, in the order they are looked for.

The search order, the candidates it reports and the skip sentence all live here; a reader of this module
gets one GuiEnvironment and names no path of its own.
"""
import os
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import dsh_root  # noqa: E402


EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"
QT_VERSION = "6.11.2"
QT_ARCH = "msvc2022_64"


FETCH_QT = 'mise run fetch_qt'
BUILD_QT = 'set MMDM_QT_ROOT=<Qt install root> && mise run build'
TEST_QT = 'set MMDM_QT_ROOT=<Qt install root> && mise run test'


def qt_sub():
    return ("qt", QT_VERSION, QT_ARCH)


def exe_candidates():
    candidates = []
    explicit = os.environ.get(EXE_ENV)
    if explicit:
        candidates.append((explicit, "$%s (given explicitly)" % EXE_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm_gui.exe"),
                       "<tree root>/build/mmdm_gui.exe (the product of mise run build)", False))
    return candidates


def qt_candidates():
    explicit = os.environ.get(QT_ENV)
    candidates = []
    for label, path in dsh_root.candidates(qt_sub(), anchor=ROOT):
        is_explicit = bool(explicit) and os.path.abspath(explicit) == path
        candidates.append((path, label, is_explicit))
    if dsh_root.main_checkout(ROOT)[0] is None:
        candidates.append((None, "<main checkout>/.dsh/qt/%s/%s (cannot be reached: %s)"
                           % (QT_VERSION, QT_ARCH, dsh_root.main_checkout(ROOT)[1]), False))
    return candidates


def _render_candidates(label, candidates, ok):
    lines = ["     candidate paths for %s (looked up in this order):" % label]
    for index, (path, note, _explicit) in enumerate(candidates):
        if path is None:
            lines.append("       %d) %s -> unavailable" % (index + 1, note))
        else:
            lines.append("       %d) %s -> %s (%s)"
                         % (index + 1, path, "present" if ok(path) else "absent", note))
    return "\n".join(lines)


def skip_reason(exes, qts):
    qt_bin_ok = lambda path: os.path.isdir(os.path.join(path, "bin"))  # noqa: E731
    return (
        "%s is missing (or the <Qt>/bin it needs to run): the GUI target only exists once MMDM_QT_ROOT has\n"
        "passed the pinned verification of tools/verify_qt.py and has been built -- on a clean clone / a\n"
        "machine without Qt it is not supposed to be there.\n"
        "%s\n"
        "%s\n"
        "     how to fix it:\n"
        "       1) %s        (installs the pinned Qt %s / win64_%s; <repo>\\.dsh is gitignored and does not go into git)\n"
        "       2) %s\n"
        "       3) %s\n"
        % (os.path.join(ROOT, "build", "mmdm_gui.exe"),
           _render_candidates("<tree root>/build/mmdm_gui.exe", exes, os.path.isfile),
           _render_candidates("<Qt install root>", qts, qt_bin_ok),
           FETCH_QT, QT_VERSION, QT_ARCH, BUILD_QT, TEST_QT))


class GuiEnvironment(object):
    __slots__ = ("exe", "qt_root", "qt_bin", "exe_note", "qt_note")

    def __init__(self, exe, qt_root, qt_bin, exe_note, qt_note):
        self.exe = exe
        self.qt_root = qt_root
        self.qt_bin = qt_bin
        self.exe_note = exe_note
        self.qt_note = qt_note


def resolve_gui_environment():
    exes = exe_candidates()
    chosen_exe = None
    for path, note, explicit in exes:
        if os.path.isfile(path):
            chosen_exe = (path, note, explicit)
            break
        if explicit:
            raise AssertionError(
                "$%s was given explicitly but it is not a file: %s\n"
                "**explicitly given yet pointing nowhere = red** (not a skip): either change it to a real path\n"
                "or unset it.\n%s"
                % (EXE_ENV, path, _render_candidates("build/mmdm_gui.exe", exes, os.path.isfile)))

    qts = qt_candidates()
    qt_bin_ok = lambda path: os.path.isdir(os.path.join(path, "bin"))  # noqa: E731
    chosen_qt = None
    for path, note, explicit in qts:
        if path is not None and qt_bin_ok(path):
            chosen_qt = (path, note, explicit)
            break
        if explicit:
            raise AssertionError(
                "$%s was given explicitly but there is no bin/ under it: %s\n"
                "**explicitly given yet pointing nowhere = red** (not a skip): a wrong path after a machine\n"
                "change has to be visible right there.\n%s"
                % (QT_ENV, path, _render_candidates("<Qt install root>", qts, qt_bin_ok)))

    if chosen_exe is None or chosen_qt is None:
        raise unittest.SkipTest(skip_reason(exes, qts))
    return GuiEnvironment(chosen_exe[0], chosen_qt[0], os.path.join(chosen_qt[0], "bin"),
                          chosen_exe[1], chosen_qt[1])


_ENVIRONMENT = None


def gui_environment():
    global _ENVIRONMENT
    if _ENVIRONMENT is None:
        _ENVIRONMENT = resolve_gui_environment()
    return _ENVIRONMENT
