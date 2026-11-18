#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""嵌入的 CPython 的 **pin**：钉到**系列**（major.minor），不符就红 —— pin 的唯一来源。

## 为什么要有这个文件（票 02 的债务）

三条链路以前各写一份「钉死到某台机器的绝对路径」，而**没有一处**检查那个路径上到底装的是哪个版本：

  * `mise run build` 的 `MMDM_PYTHON_ROOT` 默认值；
  * `mise run test` 的 `PY`；
  * `src/cli/CMakeLists.txt` 把 `MMDM_PYTHON_ROOT` 编译期写死进 `MMDM_PYTHON_HOME`。

换机器 / 换版本全凭运气，而且「默认到某台机器的绝对路径而不检查」正是 spec 点名的债务。
现在 pin 只有这里一份，三条链路都在**用之前**过这里，并且在 **configure 阶段**变成硬红：

  * `mise run build` / `mise run test`：先跑本脚本，rc≠0 就 `[FAIL]` 并停（不 configure、不跑测试）；
  * `cmake/mmdm_python.cmake`（由 `cmake/mmdm_common.cmake` 在 configure 阶段接入，调用者是顶层
    `CMakeLists.txt` 的 `include(mmdm_common)`）：同样的 rc 语义 -> `FATAL_ERROR`，
    消息里点名「**找到的完整版本** vs **pin 的期望系列** vs 从哪个路径来的」；
  * `tests/test_06_python_pin.py`：断言「在跑的那份解释器的**系列** == pin 的系列」，并用
    `mmdm -b --python` 证明**编译期写死的那条 home 在运行期跑的是同一个系列的**解释器。

## 为什么 pin 到**系列**（major.minor），而不是某个 patch 号

嵌入的 CPython 决定了三样东西，全都不该由运行机器决定：

  1. ABI（`libs/python314.lib`、`include/Python.h`）—— 换 minor 版本就链接不上；
  2. 运行期的 `sys.prefix`（模块搜索路径）—— 我们的 CLI 靠它 `import json` 之类的标准库；
  3. 「同一个二进制在任何机器上行为一致」这个前提。

这三样都只由 **major.minor** 决定：同一个系列里换 patch 不换 ABI、也不换标准库的形状。patch 号是
**事实**（这台机器上装的是哪一份、我们**随附**的是哪一份），不是判据 —— 把它写进判据的代价是
「换一台机器 / 换个 patch 的解释器」变成一次构建红，而小版本本来就不该有破坏性更新（用户裁决：
*只钉 3.14，不钉 3.14.6；小版本不应有破坏性更新，钉上只是麻烦*）。所以这里是
`PIN_SERIES = "3.14"`：**系列不符 = 构建红；系列相同 = 放行**，而解释器实际是哪个 patch
照原样打在报告里（那是事实，不是判据）。

我们**随附**的那一份是另一件事，同样是**事实**不是 pin：官方 embeddable 归档
`python-3.14.6-embed-amd64.zip`，它的身份是它自己的 sha256（见 `tools/python_embed.py` 的
`SHIPPED_VERSION` / `PUBLISHED_SHA256`）。pin 只负责「要哪一套 ABI / 哪个系列」。

## 用法

    <解释器> tools/verify_python_pin.py [--root <CPython 前缀>] [--exe <解释器>]
                                            [--expect X.Y[.Z]] [--print-pin] [--quiet]

`--expect` 只给**反证**用（把它写成别的系列时应该红）；正常链路一律用 `PIN_SERIES`。
退出码：0 = 系列相符；1 = 不符 / 跑不起来 / 缺要校验的前缀
（消息里带**从哪个路径来的**、**找到的完整版本**与**期望的系列**）。
"""
import argparse
import glob
import os
import subprocess
import sys

import pinned_python  # 前缀里解释器叫什么只有一份实现

# ---- pin（**唯一**来源）----
# 只钉 major.minor：同一系列里换 patch 不换 ABI、也不换标准库的形状（本机实测：3.14.6 与 3.14.7 都过）。
PIN_SERIES = "3.14"

# 查询解释器版本用的探针：一次调用同时拿版本、sys.prefix 与真实可执行文件路径
# （只用 stdlib，且不写 %TEMP% —— 运行期环境是空的，plan §4）。
PROBE = ("import sys;"
         "print('%d.%d.%d' % sys.version_info[:3]);"
         "print(sys.prefix);"
         "print(sys.executable)")


def series_of(version):
    """`3.14.6` / `3.14` -> `3.14`：判据只比前两段（patch 是事实，不是判据）。"""
    parts = [part for part in str(version).split(".") if part != ""]
    return ".".join(parts[:2]) if len(parts) >= 2 else str(version)


def _norm(path):
    """Windows 路径归一化：大小写 + 分隔符（只用来比对，不返回真路径）。"""
    return os.path.normcase(os.path.abspath(path)) if path else path


def query(exe):
    """跑一次探针，返回 (version, sys_prefix, sys_executable)；跑不起来返回 None。"""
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
    """能当**嵌入**前缀用的几样东西（软检查，只 WARN，不进 rc）。"""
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
    """-> (rc, [要打印的行])。rc=0 只表示**系列相符**；patch 是事实，不进判据。"""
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
