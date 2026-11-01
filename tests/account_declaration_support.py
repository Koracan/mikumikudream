#!/usr/bin/env python3
"""窗口程序自己那份算子声明面。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import json  # noqa: E402
import subprocess  # noqa: E402

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("account-declaration-support")
_FACE = {}


def the_operator_face():
    """窗口程序自己那份机读出口：界面层那几条算子只在这个程序里（链接期的事实）。"""
    if "face" in _FACE:
        return _FACE["face"]
    environment = gui_environment()
    environ = dict(os.environ)
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["QT_QPA_PLATFORM"] = "offscreen"
    environ["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    os.makedirs(environ["MMDM_DATA_DIR"], exist_ok=True)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=environ)
    if proc.returncode != 0:
        raise AssertionError("%s --api-json answered rc=%s: %s"
                             % (environment.exe, proc.returncode, (proc.stderr or "")[:400]))
    operators = json.loads(proc.stdout or "{}").get("operators")
    if not isinstance(operators, list) or not operators:
        raise AssertionError("that exit reports %r under 'operators': not one operator means this"
                             " criterion spins on nothing" % type(operators).__name__)
    _FACE["face"] = dict((str(entry.get("name")), entry) for entry in operators)
    return _FACE["face"]
