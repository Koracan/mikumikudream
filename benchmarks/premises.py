#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次跑的**机器前提**：这台机器当时是什么状态、被量的是哪一份二进制。

它们与产品无关（不是读数，是读数的前提），一次跑写一次、写全，缺一项这一跑的数就没人敢用。
本票把它们**完整地写下来**，不拿它们卡门（下一票才「缺一项就拒绝跑」）—— 先让形状定下来，
免得形状改两遍。

每一格都**真的去量**（不猜、不读别人的数）：

* 平台：`platform.platform()` + CPU 型号（Windows 上从注册表读）；
* 核数：`os.cpu_count()`；
* CPU 频率与电源策略：频率取注册表里那个标称值（`~MHz`，本机不提供别的真读数），
  电源策略问 `powercfg /getactivescheme`（它的 GUID + 名字）；
* 机器醒着：一次**真实**的探针 —— 隔一小段同时读墙钟与单调钟，两者之差就是「这一小段里
  系统睡过去 / 时钟被调过」的量；差值在容差内才算醒着，并把两个数与容差一并写下来；
* `load=`：**复用既有的那一个变量名**（`tests/run_all_collect.py` 的 `LOAD_ENV`）与它的
  那一句判词（`tests/run_all_report.py` 的 `load_premise()`）——  bench 与 test 的结果文件
  因此说着同一句话，「当时有没有别的活」由跑的人当面声明，不由 runner 自己猜；
* 被量二进制的 sha256：`tools/hashing.py`（全仓唯一一份实现）。
"""
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402 —— 全仓唯一一份 sha256 实现（tools/hashing.py）

#: 「机器醒着」的那一次探针：隔多久、容差多少。两个数都写进文件，读的人自己判。
AWAKE_PROBE_SECONDS = 0.25
AWAKE_PROBE_TOLERANCE_SECONDS = 0.05


def load_premise():
    """`load=` 那一格：**既有的那一份**实现与既有的那一个变量名（tests/run_all_report.py）。"""
    from run_all_report import load_premise as existing
    return existing()


def registry_frequency_mhz():
    """注册表里那个标称频率（`~MHz`）。本机不一路提供别的真读数，所以它是什么就写什么。"""
    if os.name != "nt":
        return None
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        value = winreg.QueryValueEx(key, "~MHz")[0]
        return int(value)
    except (OSError, ImportError, ValueError):
        return None


def registry_cpu_name():
    if os.name != "nt":
        return None
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip() or None
    except (OSError, ImportError, ValueError):
        return None


def power_policy():
    """`powercfg /getactivescheme` 的原话（GUID + 名字）。拿不到就说清拿不到。"""
    if os.name != "nt":
        return "not judged on this platform (only Windows reports a power policy here)"
    try:
        proc = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return "cannot be read (%s: %s)" % (type(exc).__name__, exc)
    if proc.returncode != 0:
        return "cannot be read (powercfg /getactivescheme exited %s)" % proc.returncode
    #   powercfg answers in the language of this machine's UI (Chinese here). That sentence is
    #   **it** talking, not a literal this repository wrote, so it is kept verbatim and the
    #   source is named first -- otherwise a reader would think bench picked a language.
    return "powercfg /getactivescheme: " + " ".join((proc.stdout or "").split())


def awake():
    """机器醒着吗：隔一小段同时读墙钟与单调钟，两个滑动量的差就是「睡过去」的量。-> (是/否, 判词)。"""
    wall0, mono0 = time.time(), time.monotonic()
    time.sleep(AWAKE_PROBE_SECONDS)
    wall1, mono1 = time.time(), time.monotonic()
    gap = abs((wall1 - wall0) - (mono1 - mono0))
    verdict = "yes" if gap <= AWAKE_PROBE_TOLERANCE_SECONDS else "no"
    note = ("%s (over a %gs probe the wall clock moved %.6fs and the monotonic clock moved %.6fs:"
            " the %.6fs between them is sleep / a clock adjustment, tolerance %gs)"
            % (verdict, AWAKE_PROBE_SECONDS, wall1 - wall0, mono1 - mono0, gap,
               AWAKE_PROBE_TOLERANCE_SECONDS))
    return verdict == "yes", note


def exe_premise(exe):
    """被量二进制的 sha256（+ 它不在盘上时的判词）。-> (是/否, 值)。"""
    if not os.path.isfile(exe):
        return False, ("%s is not on disk (the sha256 of the measured binary is a premise: run mise"
                       " run build first, or name the one you want measured with --mmdm)" % exe)
    return True, hashing.sha256_file(exe)


def collect(exe):
    """这一次跑的全部机器前提，一次写全。-> [(键, 值)]。"""
    frequency = registry_frequency_mhz()
    frequency_text = (("%d MHz (the nominal value this machine declares in the registry)"
                       % frequency) if frequency
                      else "cannot be read (no ~MHz under HKLM\\HARDWARE\\DESCRIPTION\\System\\"
                           "CentralProcessor\\0)")
    awake_ok, awake_note = awake()
    return [
        ("platform", "%s (%s)" % (platform.platform(), platform.machine())),
        ("cpu-model", registry_cpu_name() or "not read (no ProcessorNameString in the registry)"),
        ("cpu-count", "%d (os.cpu_count)" % (os.cpu_count() or 1)),
        ("cpu-frequency", frequency_text),
        ("power-policy", power_policy()),
        ("machine-awake", awake_note),
        ("load", load_premise()),
    ]
