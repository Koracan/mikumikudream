#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""嵌入 CPython 的 pin：按系列（major.minor）判定，不符就红。

ABI 与标准库的形状只随系列变化，所以 patch 是要报告的事实，不是判据。
把 patch 写进判据会让换机器变成一次构建红，而小版本本不该有破坏性更新。
本文件是 pin 的唯一来源，构建、测试与配置前都要先过这里。

用法：
  <interpreter> tools/runtime/verify_python_pin.py [--root PREFIX] [--exe INTERPRETER]
                                            [--expect X.Y[.Z]] [--print-pin] [--quiet]

--expect 只给反证用，正常链路用 PIN_SERIES。
退出码：0 = 系列相符；1 = 不符 / 解释器起不来 / 没有可校验的前缀。
"""
import argparse
import glob
import os
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.runtime import pinned_python

PIN_SERIES = "3.14"

# 探针一次拿版本、prefix 与真实可执行文件；只用 stdlib，不写临时文件。
PROBE = ("import sys;"
         "print('%d.%d.%d' % sys.version_info[:3]);"
         "print(sys.prefix);"
         "print(sys.executable)")


def series_of(version):
    """只取 major.minor；patch 是事实，不是判据。"""
    parts = [part for part in str(version).split(".") if part != ""]
    return ".".join(parts[:2]) if len(parts) >= 2 else str(version)


def _norm(path):
    """Windows 路径归一化只用于比对，不返回真实路径。"""
    return os.path.normcase(os.path.abspath(path)) if path else path


def query(exe):
    """跑一次探针，返回 (版本, sys.prefix, sys.executable)；跑不起来返回 None。"""
    try:
        proc = subprocess.run([exe, "-c", PROBE], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    if len(lines) < 3:
        return None
    return lines[0], lines[1], lines[2]


def embeddable_bits(root):
    """能当嵌入前缀用的缺件（只 WARN，不进 rc）。"""
    if not root:
        return []
    missing = []
    if os.name == "nt":
        if not os.path.isfile(os.path.join(root, "include", "Python.h")):
            missing.append("include/Python.h")
        if not glob.glob(os.path.join(root, "libs", "python3*.lib")):
            missing.append("libs/python3*.lib")
        if not (glob.glob(os.path.join(root, "python3*.dll"))
                or glob.glob(os.path.join(root, "DLLs", "python3*.dll"))):
            missing.append("python3*.dll")
    else:
        if not glob.glob(os.path.join(root, "include", "python3*", "Python.h")):
            missing.append("include/python3*/Python.h")
        if not glob.glob(os.path.join(root, "lib", "libpython3*.so*")):
            missing.append("lib/libpython3*.so")
    return missing


def check(root=None, exe=None, expect=PIN_SERIES, quiet=False):
    """-> (rc, 行)；rc=0 只表示系列相符。"""
    lines = []
    expect_series = series_of(expect)
    if exe is None:
        if not root:
            root = os.environ.get("MMDM_PYTHON_ROOT")
        if not root:
            return 1, ["[FAIL] there is no CPython prefix to check: pass --root <prefix> (or set MMDM_PYTHON_ROOT); "
                       "the series the pin expects = %s. This used to fall back silently to one "
                       "particular machine's absolute path; that is not allowed any more (mise run build "
                       "passes that variable)." % expect_series]
        exe = pinned_python.python_exe(root)
    exe = os.path.abspath(exe)
    if not os.path.isfile(exe):
        return 1, ["[FAIL] the interpreter to check was not found: %s (the series the pin expects = %s; "
                   "MMDM_PYTHON_ROOT=%s)" % (exe, expect_series, root or "(unset)")]
    found = query(exe)
    if found is None:
        return 1, ["[FAIL] this interpreter does not start, so the pin cannot be checked: %s (the series "
                   "the pin expects = %s; MMDM_PYTHON_ROOT=%s)" % (exe, expect_series, root or "(unset)")]
    version, sys_prefix, sys_exe = found
    found_series = series_of(version)
    where = "from %s (sys.prefix=%s, MMDM_PYTHON_ROOT=%s)" % (exe, sys_prefix, root or "(unset)")
    if found_series != expect_series:
        return 1, ["[FAIL] the embedded CPython does not match the pinned series: found %s (series %s), "
                   "the pin expects %s (series %s) -- %s"
                   % (version, found_series, expect, expect_series, where),
                    "[FAIL] a different series = not the same ABI / standard library, so building and "
                    "testing may not go on (change the pin or the interpreter, do not leave the "
                    "disagreement to runtime); changing the patch inside one series is allowed "
                    "(that is a fact, not a criterion)"]
    if not quiet:
        lines.append("[OK] embedded CPython pin OK: found %s (series %s) == the pinned series %s -- %s"
                     % (version, found_series, expect_series, where))
        if root and _norm(sys_prefix) != _norm(root):
            lines.append("[WARN] sys.prefix and MMDM_PYTHON_ROOT are not the same directory (%s vs %s): "
                         "when the two disagree the module search path at runtime may not be "
                         "inside this prefix"
                         % (sys_prefix, root))
        missing = embeddable_bits(root)
        if missing:
            lines.append("[WARN] %s is missing these embeddable pieces: %s (the series is right but it "
                         "may not link/load)"
                         % (root, ", ".join(missing)))
        if _norm(sys_exe) != _norm(exe):
            lines.append("[INFO] the real path the interpreter reports is %s" % sys_exe)
    return 0, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="check that the embedded CPython belongs to the series "
                                         "the pin names (major.minor)")
    ap.add_argument("--root", default=None, help="the CPython prefix to check (default $MMDM_PYTHON_ROOT)")
    ap.add_argument("--exe", default=None,
                    help="use this interpreter directly (default <root>/python.exe on Windows, "
                         "<root>/bin/python3 elsewhere)")
    ap.add_argument("--expect", default=PIN_SERIES,
                    help="the expected series X.Y (X.Y.Z is accepted too, the criterion only compares "
                         "the first two segments); for the counter-evidence only")
    ap.add_argument("--print-pin", action="store_true", help="only print the pinned series (X.Y) and exit")
    ap.add_argument("--quiet", action="store_true", help="only speak up when something is wrong")
    args = ap.parse_args(argv)

    if args.print_pin:
        print(PIN_SERIES)
        return 0
    rc, lines = check(root=args.root, exe=args.exe, expect=args.expect, quiet=args.quiet)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
