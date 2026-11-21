#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那个 python/python.exe：净化环境里真的跑一次，标准库、绑定与内建脚本都要 import 到。

它是 exe 之外的第二份解释器（mcp/mmdm-mcp 就是 exec 它），路径配置读的是它加载到的
python3XX.dll 旁边那份 ._pth —— 那两个 DLL 在包根，所以这一条判的是包根那份 ._pth
写对了没有，而不是 python/ 里有没有文件。三件事（encodings / PySide6+shiboken6 /
mmdm_i18n）各自只在一处成立：前两件由包内的 zip 与 site-packages 给，第三件由包根的
python_scripts/ 给。
"""
import os
import shutil
import subprocess
import tempfile

import portable_common as common
import python_embed
import verify_pyside6

STUB_EXE_NAME = "python.exe"
STUB_LINE_PREFIX = "[STUB] "
STUB_TIMEOUT = 300
STUB_FACTS = ("python", "prefix", "path", "qversion", "shiboken6", "widgets", "mmdm_i18n")

STUB_PROBE = ("import sys\n"
              "import encodings\n"
              "import mmdm_i18n\n"
              "import shiboken6\n"
              "from PySide6 import QtCore, QtWidgets\n"
              "print('[STUB] python ' + sys.version.split()[0])\n"
              "print('[STUB] prefix ' + sys.prefix)\n"
              "print('[STUB] path ' + ';'.join(sys.path))\n"
              "print('[STUB] qversion ' + QtCore.qVersion())\n"
              "print('[STUB] shiboken6 ' + shiboken6.__version__)\n"
              "print('[STUB] widgets ' + QtWidgets.QLabel.__name__)\n"
              "print('[STUB] mmdm_i18n ' + mmdm_i18n.__file__)\n")


def stub_path(package_root):
    return os.path.join(package_root, python_embed.PYTHON_DIR_NAME, STUB_EXE_NAME)


def stub_env(package_root):
    """PATH 上只多包根：python3XX.dll 在那里，python.exe 的导入表不会去子目录里找它。"""
    env = common.purified_env()
    env["PATH"] = os.path.abspath(package_root) + os.pathsep + env["PATH"]
    return env


def stub_facts(blob):
    """-> ({格子: 值}, [缺的格子])；一行一个 "<格子> <值>"，第一个词是格子名。"""
    facts = {}
    for line in str(blob).splitlines():
        if not line.startswith(STUB_LINE_PREFIX):
            continue
        key, _, value = line[len(STUB_LINE_PREFIX):].partition(" ")
        facts[key] = value.strip()
    return facts, [key for key in STUB_FACTS if not facts.get(key)]


def one_line(text, limit=400):
    flat = " | ".join(line.strip() for line in str(text).splitlines() if line.strip())
    return flat[:limit]


def check_the_stub_interpreter(package_root, timeout=STUB_TIMEOUT):
    """-> (rc, 行)。跑的是包内那个解释器本身，不是 exe 里嵌的那一份。"""
    root = os.path.abspath(package_root)
    rel = "%s/%s" % (python_embed.PYTHON_DIR_NAME, STUB_EXE_NAME)
    if not common.IS_WINDOWS:
        return 0, ["[INFO] this platform ships no stub interpreter: the package's runtime is the prefix under %s/, "
                   "and nothing outside execs it" % python_embed.PYTHON_DIR_NAME]
    stub = stub_path(root)
    if not os.path.isfile(stub):
        return 2, ["[FAIL] the package has no %s: an outside agent drives the package's Python through that file "
                   "(mcp/mmdm-mcp execs exactly it), so without it the front door is closed" % rel]
    work = tempfile.mkdtemp(prefix="mmdm-stub-interpreter-")
    try:
        proc = subprocess.run([stub, "-c", STUB_PROBE], cwd=work, env=stub_env(root), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, ["[FAIL] the packaged stub interpreter could not be run (%s): %s" % (rel, exc)]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    blob = (proc.stdout or "") + (proc.stderr or "")
    facts, missing = stub_facts(blob)
    if proc.returncode != 0 or missing:
        return 2, ["[FAIL] the packaged stub interpreter (%s) cannot import what the package ships (rc=%d, missing "
                   "reading(s): %s): %s" % (rel, proc.returncode, ", ".join(missing) or "none", one_line(blob))]
    lines = []
    if python_embed.series_of(facts["python"]) != python_embed.SERIES:
        lines.append("[FAIL] the packaged stub interpreter is Python %s and the package ships the %s series: the "
                     "python/ folder is not the copy the rest of the package was built against"
                     % (facts["python"], python_embed.SERIES))
    if facts["qversion"] != verify_pyside6.PIN:
        lines.append("[FAIL] the bindings inside the stub interpreter answer Qt %s and the pin is %s: the wheel that "
                     "was shipped is not the pinned one" % (facts["qversion"], verify_pyside6.PIN))
    if facts["shiboken6"] != verify_pyside6.PIN:
        lines.append("[FAIL] the stub interpreter imports shiboken6 %s and the pin is %s"
                     % (facts["shiboken6"], verify_pyside6.PIN))
    for key in ("prefix", "mmdm_i18n"):
        if not common.is_inside(facts[key], root):
            lines.append("[FAIL] what the stub interpreter reports as its %s is %s, which is not inside the package %s: "
                         "something outside the package answered" % (key, facts[key], root))
    stray = [entry for entry in facts["path"].split(";") if entry and not common.is_inside(entry, root)]
    if stray:
        lines.append("[FAIL] the stub interpreter's search path names things outside the package (%s): the package would "
                     "work here only because this machine has that path" % ", ".join(stray))
    if lines:
        return 2, lines
    lines.append("[OK] the packaged stub interpreter runs in the purified environment: Python %s imports encodings, "
                 "PySide6 %s (QtCore and the QtWidgets the dialogs draw with), shiboken6 %s and mmdm_i18n, and its "
                 "whole search path is inside the package (%s)"
                 % (facts["python"], facts["qversion"], facts["shiboken6"], facts["path"]))
    return 0, lines
