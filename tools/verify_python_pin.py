#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""嵌入的 CPython 的 **pin**：显式钉到 patch 号，不符就红 —— pin 的唯一来源。

## 为什么要有这个文件（票 02 的债务）

三条链路以前各写一份「钉死到某台机器的绝对路径」，而**没有一处**检查那个路径上到底装的是哪个版本：

  * `tools/build.bat` 的 `MMDM_PYTHON_ROOT` 默认值；
  * `tools/test.bat` 的 `PY`；
  * `src/cli/CMakeLists.txt` 把 `MMDM_PYTHON_ROOT` 编译期写死进 `MMDM_PYTHON_HOME`。

换机器 / 换版本全凭运气，而且「默认到某台机器的绝对路径而不检查」正是 spec 点名的债务。
现在 pin 只有这里一份，三条链路都在**用之前**过这里，并且在 **configure 阶段**变成硬红：

  * `tools/build.bat` / `tools/test.bat`：先跑本脚本，rc≠0 就 `[FAIL]` 并停（不 configure、不跑测试）；
  * `cmake/mmdm_python.cmake`（由 `cmake/mmdm_common.cmake` 在 configure 阶段接入，调用者是顶层
    `CMakeLists.txt` 的 `include(mmdm_common)`）：同样的 rc 语义 -> `FATAL_ERROR`，
    消息里点名「找到的版本 vs pin 的期望版本 vs 从哪个路径来的」；
  * `tests/test_02_python_pin.py`：断言「在跑的那份解释器 == pin」，并用 `mmdm -b --python` 证明
    **编译期写死的那条 home 在运行期真的是 pin 的解释器**（不是"路径看着对"）。

## 为什么 pin 到 patch 号，而不是「由环境决定」

嵌入的 CPython 决定了三样东西，全都不该由运行机器决定：

  1. ABI（`libs/python314.lib`、`include/Python.h`）—— 换 minor 版本就链接不上；
  2. 运行期的 `sys.prefix`（模块搜索路径）—— 我们的 CLI 靠它 `import json` 之类的标准库；
  3. 「同一个二进制在任何机器上行为一致」这个前提。

「显式声明由环境决定」只对**非嵌入**的工具链成立；嵌入的解释器我们就得钉住。所以这里是
`PIN_VERSION = "3.14.6"`（本机实测），版本不符 = 构建红。

## 用法

    <python.exe> tools/verify_python_pin.py [--root <CPython 前缀>] [--exe <python.exe>]
                                            [--expect X.Y.Z] [--print-pin] [--quiet]

`--expect` 只给**反证**用（把 pin 改错时应该红）；正常链路一律用 `PIN_VERSION`。
退出码：0 = 版本相符；1 = 不符 / 跑不起来 / 缺要校验的前缀（消息里带路径与两个版本）。
"""
import argparse
import glob
import os
import subprocess
import sys

# ---- pin（**唯一**来源）----
# 本机实测 3.14.6；换机器/升级必须改这里，改完 configure 会重新校验三条链路。
PIN_VERSION = "3.14.6"

# 查询解释器版本用的探针：一次调用同时拿版本、sys.prefix 与真实可执行文件路径
# （只用 stdlib，且不写 %TEMP% —— 运行期环境是空的，plan §4）。
PROBE = ("import sys;"
         "print('%d.%d.%d' % sys.version_info[:3]);"
         "print(sys.prefix);"
         "print(sys.executable)")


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
    if not os.path.isfile(os.path.join(root, "include", "Python.h")):
        missing.append("include/Python.h")
    if not glob.glob(os.path.join(root, "libs", "python3*.lib")):
        missing.append("libs/python3*.lib")
    if not (glob.glob(os.path.join(root, "python3*.dll"))
            or glob.glob(os.path.join(root, "DLLs", "python3*.dll"))):
        missing.append("python3*.dll")
    return missing


def check(root=None, exe=None, expect=PIN_VERSION, quiet=False):
    """-> (rc, [要打印的行])。rc=0 只表示**版本相符**。"""
    lines = []
    if exe is None:
        if not root:
            root = os.environ.get("MMDM_PYTHON_ROOT")
        if not root:
            return 1, ["[FAIL] 没有可校验的 CPython 前缀：请给 --root <前缀>（或设 MMDM_PYTHON_ROOT）；"
                       "pin 的期望版本 = %s。过去这里会静默地默认到某台机器的绝对路径，"
                       "现在不许了（tools/build.bat 会传这个变量）。" % expect]
        exe = os.path.join(root, "python.exe")
    exe = os.path.abspath(exe)
    if not os.path.isfile(exe):
        return 1, ["[FAIL] 找不到要校验的解释器：%s（pin 的期望版本 = %s；"
                   "MMDM_PYTHON_ROOT=%s）" % (exe, expect, root or "(未设)")]
    found = query(exe)
    if found is None:
        return 1, ["[FAIL] 这个解释器跑不起来，无法核对 pin：%s（pin 的期望版本 = %s；"
                   "MMDM_PYTHON_ROOT=%s）" % (exe, expect, root or "(未设)")]
    version, sys_prefix, sys_exe = found
    where = "来自 %s（sys.prefix=%s，MMDM_PYTHON_ROOT=%s）" % (exe, sys_prefix, root or "(未设)")
    if version != expect:
        return 1, ["[FAIL] 嵌入的 CPython 版本不符：找到 %s，pin 的期望版本是 %s —— %s"
                   % (version, expect, where),
                   "[FAIL] 不是同一套 ABI / 标准库，构建与测试都不许继续（改 pin 或换解释器，"
                   "别把不一致留给运行期）"]
    if not quiet:
        lines.append("[OK] embedded CPython pin OK：%s == pin %s —— %s" % (version, expect, where))
        if root and _norm(sys_prefix) != _norm(root):
            lines.append("[WARN] sys.prefix 与 MMDM_PYTHON_ROOT 不是同一个目录（%s vs %s）："
                         "两者不一致时运行期的模块搜索路径可能不在这棵前缀里"
                         % (sys_prefix, root))
        missing = embeddable_bits(root)
        if missing:
            lines.append("[WARN] %s 里缺这几样可嵌入的部件：%s（版本对但可能链接/加载不上）"
                         % (root, ", ".join(missing)))
        if _norm(sys_exe) != _norm(exe):
            lines.append("[INFO] 解释器报告的真实路径是 %s" % sys_exe)
    return 0, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="校验嵌入的 CPython 是否等于 pin 的版本")
    ap.add_argument("--root", default=None, help="要校验的 CPython 前缀（默认 $MMDM_PYTHON_ROOT）")
    ap.add_argument("--exe", default=None, help="直接用这个解释器（默认 <root>/python.exe）")
    ap.add_argument("--expect", default=PIN_VERSION, help="期望版本 X.Y.Z（只给反证用）")
    ap.add_argument("--print-pin", action="store_true", help="只打印 pin 的版本并退出")
    ap.add_argument("--quiet", action="store_true", help="只出错时才说话")
    args = ap.parse_args(argv)

    if args.print_pin:
        print(PIN_VERSION)
        return 0
    rc, lines = check(root=args.root, exe=args.exe, expect=args.expect, quiet=args.quiet)
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
