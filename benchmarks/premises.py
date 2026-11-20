#!/usr/bin/env python3
"""Machine premises: every cell is read, and a cell that cannot be read is "-"; none refuses a run."""
import os
import platform
import subprocess
import sys

GOVERNOR_PATH = "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"


def _text(value):
    if value is None:
        return "-"
    text = " ".join(str(value).split())
    return text or "-"


def _read(read):
    try:
        return _text(read())
    except Exception:
        return "-"


def _platform():
    return "%s (%s)" % (platform.platform(), platform.machine())


def _registry_cpu_name():
    if os.name != "nt":
        return None
    import winreg
    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                         r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
    return winreg.QueryValueEx(key, "ProcessorNameString")[0]


def _cpu_model():
    name = _registry_cpu_name()
    if name:
        return name
    if sys.platform.startswith("linux"):
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1]
    return platform.processor()


def _power_policy():
    if os.name == "nt":
        proc = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=30)
        if proc.returncode != 0:
            raise RuntimeError("powercfg /getactivescheme exited %s" % proc.returncode)
        return "powercfg /getactivescheme: " + proc.stdout
    if sys.platform.startswith("linux"):
        with open(GOVERNOR_PATH, "r", encoding="utf-8", errors="replace") as handle:
            return "scaling_governor: " + handle.read()
    return None


def collect(cpu, cpu_gui):
    return [
        ("platform", _read(_platform)),
        ("cpu-model", _read(_cpu_model)),
        ("cpu-count", _read(os.cpu_count)),
        ("power-policy", _read(_power_policy)),
        ("cpu", str(cpu)),
        ("cpu-gui", str(cpu_gui)),
    ]
