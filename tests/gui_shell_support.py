#!/usr/bin/env python3
"""窗口程序与其所需 Qt bin 目录的查找次序；调用方只拿一份窗口环境。"""
import os
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from tools.common import local_root  # noqa: E402
from tools.package_docs import package_names  # noqa: E402
from tools.runtime import verify_qt  # noqa: E402


EXE_ENV = "MMDM_GUI_EXE"
QT_ENV = "MMDM_QT_ROOT"

#: 判据要一扇真窗口时点名的平台插件：名字跟着平台走，这条规则只在这里写一次。
DISPLAY_PLATFORM = "windows" if os.name == "nt" else "xcb"


def machine_has_a_display():
    """这台机器有没有一扇真窗口可以开：Windows 的进程总站在一个窗口站上，别处由两个环境变量说。"""
    if os.name == "nt":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


ENV_PREFIX = ("set MMDM_QT_ROOT=<Qt install root> && " if os.name == "nt"
              else "MMDM_QT_ROOT=<Qt install root> ")
FETCH_QT = 'mise run fetch_qt'
BUILD_QT = ENV_PREFIX + 'mise run build'
TEST_QT = ENV_PREFIX + 'mise run test'


def qt_sub():
    return verify_qt.QT_SUB


def exe_candidates():
    candidates = []
    explicit = os.environ.get(EXE_ENV)
    if explicit:
        if not os.path.isabs(explicit):
            explicit = os.path.join(ROOT, explicit)
        candidates.append((explicit, "$%s (given explicitly)" % EXE_ENV, True))
    candidates.append((os.path.join(ROOT, "build", package_names.GUI_BUILD_NAME),
                       "<tree root>/build/%s (the product of mise run build)"
                       % package_names.GUI_BUILD_NAME, False))
    return candidates


def qt_candidates():
    explicit = os.environ.get(QT_ENV)
    candidates = []
    for label, path in local_root.candidates(qt_sub(), repo=ROOT):
        is_explicit = bool(explicit) and os.path.abspath(explicit) == path
        candidates.append((path, label, is_explicit))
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
        "passed the pinned verification of tools/runtime/verify_qt.py and has been built -- on a clean clone / a\n"
        "machine without Qt it is not supposed to be there.\n"
        "%s\n"
        "%s\n"
        "     how to fix it:\n"
        "       1) %s        (installs the pinned Qt %s / %s; <repo>%s.local is gitignored and does not go into git)\n"
        "       2) %s\n"
        "       3) %s\n"
        % (os.path.join(ROOT, "build", package_names.GUI_BUILD_NAME),
           _render_candidates("<tree root>/build/%s" % package_names.GUI_BUILD_NAME, exes, os.path.isfile),
           _render_candidates("<Qt install root>", qts, qt_bin_ok),
           FETCH_QT, verify_qt.QT_VERSION, verify_qt.QT_ARCH, os.sep, BUILD_QT, TEST_QT))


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
                % (EXE_ENV, path, _render_candidates("<tree root>/build/%s" % package_names.GUI_BUILD_NAME, exes,
                                                     os.path.isfile)))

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
