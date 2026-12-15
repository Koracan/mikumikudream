#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""configure 前比对构建目录缓存与这次的 GUI 开关，防止悄悄关掉 GUI。

这次没带 Qt 而缓存里显示 GUI 开着时拒绝：重配会去掉 mmdm_gui target，旧的 exe 还留在原地，
跑它判的就是树外的代码。拒绝时缓存一个字节都不动。

退出码：0 按事实继续 / 3 拒绝 / 2 用法错。
"""
import argparse
import io
import os
import sys

KNOB = "MMDM_QT_ROOT"
#: find_package(Qt6) 留在缓存里的目录变量前缀。
QT_DIR_PREFIX = "Qt6"
QT_DIR_SUFFIX = "_DIR"
CACHE_NAME = "CMakeCache.txt"
#: 这个码表示拒绝并点名，不是校验器自己坏了。
REFUSED = 3


def gui_markers(cache_path):
    """缓存里「上次 configure 是带 GUI 的」的记号 -> [(键, 值)]（按文件顺序）。"""
    markers = []
    with io.open(cache_path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if not line or line.startswith("//") or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            if not sep:
                continue
            key = key.split(":", 1)[0]
            value = value.strip()
            if not value:
                continue
            if key == KNOB or (key.startswith(QT_DIR_PREFIX) and key.endswith(QT_DIR_SUFFIX)):
                markers.append((key, value))
    return markers


def describe(markers, limit=2):
    text = ", ".join("%s=%s" % (key, value) for key, value in markers[:limit])
    if len(markers) > limit:
        text += " (and %d more)" % len(markers)
    return text


def check(build_dir, qt_root="", gui_off="0"):
    """-> (rc, [要打印的行])。rc=0 只表示「这次 configure 不会把 GUI 悄悄关掉」。"""
    cache = os.path.join(build_dir or ".", CACHE_NAME)
    if not os.path.isfile(cache):
        return 0, []
    markers = gui_markers(cache)
    qt_root = (qt_root or "").strip()
    declared = (gui_off or "").strip()
    if not markers:
        return 0, ["[INFO] there is no trace of a GUI in %s (%s is empty and there is no %s*%s): "
                   "this run really is a build without a GUI => carry on"
                   % (cache, KNOB, QT_DIR_PREFIX, QT_DIR_SUFFIX)]
    where = "%s (%s)" % (cache, describe(markers))
    if qt_root:
        return 0, ["[INFO] the build directory has the GUI on: %s; this run hands CMake the Qt root %s => carry on" % (where, qt_root)]
    if declared == "1":
        return 0, ["[INFO] the build directory has the GUI on: %s; this run declares it off explicitly (MMDM_GUI_OFF=1) => carry on as declared"
                   % where]
    lines = ["[FAIL] this build directory has the GUI on: %s" % where,
             "[FAIL] and this run has no Qt root (no MMDM_QT_ROOT and no automatic install): this configure will turn the GUI off -- mmdm_gui stops being "
             "a target of this build graph, while the previous mmdm_gui.exe is still lying around (running it means judging code from outside the tree)."]
    if declared and declared != "0":   # "0" 是没声明，不是写错
        lines.append("[FAIL] MMDM_GUI_OFF=%s is not a recognized declaration (only 1 is): to turn it off write set MMDM_GUI_OFF=1"
                     % declared)
    lines.append("[FAIL] two ways out: 1) give MMDM_QT_ROOT=<Qt install root>, or install it with mise run fetch_qt; "
                 "2) declare that this run really is a build without a GUI: set MMDM_GUI_OFF=1")
    lines.append("[FAIL] not a single byte was changed here: configure has not run, %s stays as it was." % CACHE_NAME)
    return REFUSED, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="compares the build directory cache with the GUI switch of this configure")
    ap.add_argument("--build-dir", required=True, help="the build directory (it holds CMakeCache.txt)")
    ap.add_argument("--qt-root", default="", help="the Qt root to hand to CMake this time (empty = none)")
    ap.add_argument("--gui-off", default="0", help="whether this run declares the GUI off explicitly (1 = declared)")
    args = ap.parse_args(argv)

    rc, lines = check(args.build_dir, args.qt_root, args.gui_off)
    for line in lines:
        print(line, file=sys.stdout if rc == 0 else sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
