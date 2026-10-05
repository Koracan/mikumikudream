#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建目录的 GUI 开关比对：这次 configure 会不会把上一次开着的 GUI **悄悄**关掉。

构建入口（mise-tasks/build.py）每次都把 `MMDM_QT_ROOT`（未设时是空串）透传成 `-DMMDM_QT_ROOT=...`，
而 CMake 侧只认这一个开关（`cmake/mmdm_qt.cmake`）。所以「这次忘了带 Qt」不是无操作：
它把一个本来带 GUI 的构建目录重配成**没有 mmdm_gui 这个 target**，而上一枚 mmdm_gui.exe
会留在原地 —— 谁跑那枚 exe，判的就是树外的代码。这个脚本只做一件事：在 configure **之前**
把「缓存里 GUI 是开的」与「这次没有 Qt」这两件事撞在一起，并当场拒绝。

缓存里「GUI 是开的」的记号（实测：空串 `-D` 只把第一条清成空，第二条留着）：
  * `MMDM_QT_ROOT:PATH=<非空>` —— 上一次 configure 真的把 Qt 交给了 mmdm_setup_qt()；
  * `Qt6*_DIR:PATH=<非空>` —— 上一次 configure 跑过 find_package(Qt6)，而那只在开关非空时才跑，
    所以它也是证据，而且在开关被清空之后**仍然在**。

退出码：0 = 按事实继续；3 = 拒绝（点名；缓存一个字节都不动 —— 调用者要停在 configure 之前）；
2 = 用法错（argparse）。
"""
import argparse
import io
import os
import sys

#: CMake 侧认的那个开关（cmake/mmdm_qt.cmake 的 CACHE PATH）。
KNOB = "MMDM_QT_ROOT"
#: find_package(Qt6) 在缓存里留下的目录变量（Qt6_DIR、Qt6Core_DIR、Qt6Widgets_DIR …）。
QT_DIR_PREFIX = "Qt6"
QT_DIR_SUFFIX = "_DIR"
CACHE_NAME = "CMakeCache.txt"
#: 调用者（mise-tasks/build.py）按这个码走「拒绝并点名」那条路，而不是「校验器自己坏了」那条路。
REFUSED = 3


def gui_markers(cache_path):
    """缓存里「上次 configure 是带 GUI 的」的记号 -> [(键, 值)]（按文件顺序）。"""
    markers = []
    with io.open(cache_path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            # 注释行（// 前面那种）与空行不是缓存条目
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
        # 从没配过：没有 GUI 的构建是合法的（docs/build/qt-gui.md），这里没有可比的东西。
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
        return 0, ["[INFO] the build directory has the GUI on: %s; this run carries MMDM_QT_ROOT=%s => carry on" % (where, qt_root)]
    if declared == "1":
        return 0, ["[INFO] the build directory has the GUI on: %s; this run declares it off explicitly (MMDM_GUI_OFF=1) => carry on as declared"
                   % where]
    lines = ["[FAIL] this build directory has the GUI on: %s" % where,
             "[FAIL] and this environment has no MMDM_QT_ROOT: this configure will turn the GUI off -- mmdm_gui stops being "
             "a target of this build graph, while the previous mmdm_gui.exe is still lying around (running it means judging code from outside the tree)."]
    if declared and declared != "0":   # "0" 是调用者的默认值 = 没声明，不是写错
        lines.append("[FAIL] MMDM_GUI_OFF=%s is not a recognized declaration (only 1 is): to turn it off write set MMDM_GUI_OFF=1"
                     % declared)
    lines.append("[FAIL] two ways out: 1) give MMDM_QT_ROOT=<Qt install root>; "
                 "2) declare that this run really is a build without a GUI: set MMDM_GUI_OFF=1")
    lines.append("[FAIL] not a single byte was changed here: configure has not run, %s stays as it was." % CACHE_NAME)
    return REFUSED, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="compares the build directory cache with the GUI switch of this configure")
    ap.add_argument("--build-dir", required=True, help="the build directory (it holds CMakeCache.txt)")
    ap.add_argument("--qt-root", default="", help="the MMDM_QT_ROOT to hand to CMake this time (empty = not given)")
    ap.add_argument("--gui-off", default="0", help="whether this run declares the GUI off explicitly (1 = declared)")
    args = ap.parse_args(argv)

    rc, lines = check(args.build_dir, args.qt_root, args.gui_off)
    for line in lines:
        print(line, file=sys.stdout if rc == 0 else sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
