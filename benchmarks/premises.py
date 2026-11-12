#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次跑的**机器前提**：这台机器当时是什么状态、被量的二进制是哪一份。

它们是读数的前提而不是读数：**一格都缺不得**。缺一格的那一跑**拒绝开始**（判词点名缺的是哪一格、
该给什么），不进读数、不写结果文件 —— 前提缺了的数没人敢用，而"没跑"与"缺前提的读数"必须长得不一样。
所以每一格都交回三样东西：

    ok     量没量到（True / False）
    value  量到的是什么（写进文件头的就是它）
    need   量不到时**该给什么**（拒绝那一句里点名它）

调用方一次收集（collect），再自己决定"拒绝跑"还是"写进文件头"——两件事看的是同一份数据
（missing / header）。**判不在本文件里**：这里只回答"这一格当时是什么"。

每一格都**真的去量**（不猜、不读别人的数）：

* 平台：platform.platform() + CPU 型号（Windows 上从注册表读）；
* 核数：os.cpu_count()；
* CPU 频率与电源策略：频率取注册表里那个标称值（~MHz，本机不提供别的真读数），
  电源策略问 powercfg /getactivescheme（它的 GUID + 名字）；
* 机器醒着：一次**真实**的探针 —— 隔一小段同时读墙钟与单调钟，两者之差就是「这一小段里
  系统睡过去 / 时钟被调过」的量；差值在容差内才算醒着，并把两个数与容差一并写下来；
* 标定：**这一次跑自己量的一条读数** —— 一段固定的纯算术（不读文件、不起进程、不睡）连量几轮，
  取最快的那一轮：同一份工作量在这台机器上花多少毫秒。它**只记不判**（绝对读数随机器变），
  是给读的人的尺 —— 同一次跑别的读数可以摆在它旁边看，而「这台机器当时忙不忙」不必由人声明；
* 被量二进制：**两份**。exe / exe-sha256 是命令行那一份（--mmdm 给的那一个，缺省是入口
  建出来的开发版），window-exe / window-exe-sha256 是**窗口那一族真正被量的那一份**
  （tests/gui_shell_support.py 的 gui_environment()：benchmarks/read_only_session_actions.py
  起的就是那种进程）。一份 sha 说不清"这些数是谁产的"：窗口待测项的墙钟来自窗口进程，而 --mmdm
  缺省点的是命令行那一份。两份都记、两份都判 —— 少了哪一份都拒绝跑。
"""
import os
import platform
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402 —— 全仓唯一一份 sha256 实现（tools/hashing.py）

#: 「机器醒着」的那一次探针：隔多久、容差多少。两个数都写进文件，读的人自己判。
AWAKE_PROBE_SECONDS = 0.25
AWAKE_PROBE_TOLERANCE_SECONDS = 0.05

#: 标定那一段**固定**的纯算术：多少步、连量几轮。两个数都写进文件头，读的人自己掂量。
#: 它是一把尺而不是判决：绝对值随机器变，所以**只记不判**（判它就等于把那台机器有多快判进结论）。
CALIBRATION_STEPS = 200000
CALIBRATION_ROUNDS = 5

#: 窗口那一族二进制的解析结果只算一次（一次跑一个答案；失败也记住，免得反复去问 git 与磁盘）。
_WINDOW = None


def _cell(key, produced):
    """一格前提：键 + 生产它的那个函数交回的 (ok, value, need)。-> {"key", "value", "ok", "need"}"""
    ok, value, need = produced
    return {"key": key, "value": value, "ok": bool(ok), "need": need}


def _one_line(text):
    """长长的判词压成一行（它要落进拒绝那一句里，而拒绝那一句是一行）。"""
    return " | ".join(part.strip() for part in str(text).splitlines() if part.strip())


# ==================================== 一格一格量 ====================================

def platform_cell():
    return True, "%s (%s)" % (platform.platform(), platform.machine()), ""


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


def cpu_model_cell():
    """CPU 型号：**不是**门（它只帮读的人认机器），量不到就如实说量不到。"""
    return True, registry_cpu_name() or "not read (no ProcessorNameString in the registry)", ""


def cpu_count_cell():
    count = os.cpu_count()
    if not count:
        return (False, "cannot be read (os.cpu_count() answered %r)" % (count,),
                "measure on a machine where os.cpu_count() answers: a wall-clock reading cannot be"
                " compared with another machine's without the core count it ran on")
    return True, "%d (os.cpu_count)" % count, ""


def registry_frequency_mhz():
    """注册表里那个标称频率（~MHz）。本机不一路提供别的真读数，所以它是什么就写什么。"""
    if os.name != "nt":
        return None
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        return int(winreg.QueryValueEx(key, "~MHz")[0])
    except (OSError, ImportError, ValueError):
        return None


def cpu_frequency_cell():
    frequency = registry_frequency_mhz()
    if frequency:
        return True, "%d MHz (the nominal value this machine declares in the registry)" % frequency, ""
    if os.name != "nt":
        #   非 Windows 上「这一格本机没有」是一句**陈述**，不是缺：别的平台不声明频率，
        #   写"没有"与写"量不到"在那里是同一件事，所以它照旧进文件头。
        return True, "not judged on this platform (only Windows declares ~MHz in the registry)", ""
    return (False,
            "cannot be read (no ~MHz under HKLM\\HARDWARE\\DESCRIPTION\\System\\"
            "CentralProcessor\\0)",
            "measure on a machine that declares ~MHz there, or state the frequency some other way:"
            " the CPU frequency is a premise of every wall-clock reading")


def power_policy_cell():
    """powercfg /getactivescheme 的原话（GUID + 名字）。拿不到就说清拿不到 —— 但在 Windows 上
    那是**缺**（电源策略会把墙钟拉走），不是一句无关紧要的话。"""
    if os.name != "nt":
        return True, "not judged on this platform (only Windows reports a power policy here)", ""
    try:
        proc = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return (False, "cannot be read (%s: %s)" % (type(exc).__name__, exc),
                "make powercfg runnable (it ships with Windows): powercfg /getactivescheme")
    if proc.returncode != 0:
        return (False, "cannot be read (powercfg /getactivescheme exited %s)" % proc.returncode,
                "make powercfg /getactivescheme answer (it ships with Windows)")
    #   powercfg answers in the language of this machine's UI (Chinese here). That sentence is
    #   **it** talking, not a literal this repository wrote, so it is kept verbatim and the
    #   source is named first -- otherwise a reader would think bench picked a language.
    return True, "powercfg /getactivescheme: " + " ".join((proc.stdout or "").split()), ""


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


def awake_cell():
    ok, note = awake()
    if ok:
        return True, note, ""
    return (False, note,
            "measure on a machine that stays awake for the whole run: a sleep invents wall clock"
            " out of nothing, so the note above is this run's own account of why its reading is"
            " not usable")


def calibration_work(steps):
    """标定那一份**固定**的纯算术：不读文件、不起进程、不睡，只把那个整数序列推下去。

    交回最后那个值（有人用，它就不是死代码），但读数本身是**外面**掐的那两下。
    """
    value = 12345
    for _index in range(steps):
        value = (value * 1103515245 + 12345) & 0x7FFFFFFF
    return value


def calibration_rounds():
    """同一份工作量在本机上的几轮读数（毫秒，perf_counter）。-> [float, ...]"""
    readings = []
    for _round in range(CALIBRATION_ROUNDS):
        began = time.perf_counter()
        calibration_work(CALIBRATION_STEPS)
        readings.append((time.perf_counter() - began) * 1000.0)
    return readings


def calibration_cell():
    """标定那一格：**这一次跑自己**量的读数（取最快的一轮 —— 最少被别的活碰到的那一轮）。

    它是一把尺而不是判决：同一份工作量在这台机器上花多少毫秒，读的人拿它把同一次跑的别的读数
    摆到旁边看。绝对读数随机器与当时有多忙而变，所以**只记不判**（这里没有门槛、没有上界）。
    """
    readings = calibration_rounds()
    return (True,
            "%.3f ms fastest of %d runs of a fixed %d-step integer loop (perf_counter);"
            " rounds: %s ms -- this run's own calibration, recorded so a reader can place every"
            " other reading of this run beside it (a reading, never a verdict)"
            % (min(readings), len(readings), CALIBRATION_STEPS,
               ", ".join("%.3f" % value for value in readings)), "")


def exe_cell(exe):
    if not os.path.isfile(exe):
        return (False, "%s is not on disk" % exe,
                "build it first (mise run build), or name the binary you want measured with --mmdm")
    return True, os.path.abspath(exe), ""


def exe_sha_cell(exe):
    """被量二进制（命令行那一份）的 sha256。"""
    if not os.path.isfile(exe):
        return (False, "cannot be read (%s is not on disk)" % exe,
                "build it first (mise run build), or name the binary you want measured with --mmdm")
    return True, hashing.sha256_file(exe), ""


def _resolve_window_exe():
    """窗口那一族真被量的那一份二进制：**既有那一份解析**（tests/gui_shell_support.py 的
    gui_environment）—— bench 不自己造第二份「窗口二进制在哪」。

    缺了就把那一族自己的判词原文转交（它逐条列出找过的每一个候选路径与怎么补）。
    -> (ok, 路径, 该给什么)
    """
    try:
        from gui_shell_support import gui_environment
    except Exception as exc:  # noqa: BLE001 —— 取不到解析器也是结论（点名它，不抛给上层）
        return (False, "cannot be resolved (%s: %s)" % (type(exc).__name__, exc),
                "run bench in a tree where tests/gui_shell_support.py can be imported: it is the"
                " one implementation of where the window binary lives")
    try:
        environment = gui_environment()
    except unittest.SkipTest as exc:
        return (False, "cannot be resolved (%s)" % _one_line(exc),
                "give the window binary (set $MMDM_GUI_EXE, or run mise run fetch_qt and then"
                " mise run build): the reason above lists every candidate path that was looked"
                " for and how to fix it")
    except Exception as exc:  # noqa: BLE001 —— 显式给了却指不到 = 那一族的红，如实转交
        return (False, "cannot be resolved (%s: %s)" % (type(exc).__name__, _one_line(exc)),
                "fix $MMDM_GUI_EXE / $MMDM_QT_ROOT (the reason above says what it points at)")
    return True, os.path.abspath(environment.exe), ""


def window_exe():
    """窗口那一族的二进制（一次跑只解析一次）。-> (ok, 路径, 该给什么)"""
    global _WINDOW
    if _WINDOW is None:
        _WINDOW = _resolve_window_exe()
    return _WINDOW


def window_exe_cell():
    ok, path, need = window_exe()
    return ok, path, need


def window_exe_sha_cell():
    ok, path, need = window_exe()
    if not ok:
        return False, "cannot be read (%s)" % _one_line(path), need
    return True, hashing.sha256_file(path), ""


# ==================================== 一次收集 ====================================

def collect(exe):
    """这一次跑的全部前提，一格一项（顺序 = 文件头里的顺序）。-> [{"key", "value", "ok", "need"}]"""
    return [
        _cell("platform", platform_cell()),
        _cell("cpu-model", cpu_model_cell()),
        _cell("cpu-count", cpu_count_cell()),
        _cell("cpu-frequency", cpu_frequency_cell()),
        _cell("power-policy", power_policy_cell()),
        _cell("machine-awake", awake_cell()),
        _cell("calibration", calibration_cell()),
        _cell("exe", exe_cell(exe)),
        _cell("exe-sha256", exe_sha_cell(exe)),
        _cell("window-exe", window_exe_cell()),
        _cell("window-exe-sha256", window_exe_sha_cell()),
    ]


def missing(rows):
    """量不出来的那几格 -> [(键, 该给什么)]。空 = 前提齐了，这一跑可以开始。"""
    return [(row["key"], row["need"]) for row in rows if not row["ok"]]


def header(rows):
    """文件头里那几格 -> [(键, 值)]。前提缺了的跑根本走不到这里（它被拒绝了）。"""
    return [(row["key"], row["value"]) for row in rows]
