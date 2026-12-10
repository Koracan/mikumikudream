#!/usr/bin/env python3
"""Drive one real menu row of the window program with one dialog function replaced.

A criterion that needs an answer a person would give replaces one of the dialog functions in sys.modules (the
four mmdm.dialogs answers for a path, a number or a question, and the export row's own dialog) and triggers the
row that asks for it; the row's script calls the function by its qualified name, so the fake answers. Every
operator the row calls is recorded, which is what lets a criterion say that a dismissed dialog called no
operator at all.

The row itself is the scene's own: a row the scene writes as an Action is found by its object name and
triggered, exactly as a click does. The driver is a file outside the app's python_scripts directory, run by the
program's own python entry, so it also shows that mmdm.dialogs and mmdm.i18n are importable from anywhere.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("menu-row-dialogs")
MARK = "[ROW] "
#: 每一个可以被假答复顶掉的弹窗函数，以及它住在哪个模块：前四个是那个共用的弹窗助手，导出行的那台与物理配置那台各自住。
DIALOGS = {"open_path": ("mmdm.dialogs", "open_path"), "save_path": ("mmdm.dialogs", "save_path"),
           "integer": ("mmdm.dialogs", "integer"), "choice": ("mmdm.dialogs", "choice"),
           "ask": ("mmdm_file.export_dialog", "ask"),
           "physics_ask": ("mmdm_edit.physics_config_dialog", "ask")}

DRIVER = operator_call_support.prelude() + '''import json

from mmdm import dialogs
from mmdm import i18n
from mmdm_edit import physics_config_dialog
from mmdm_file import export_dialog
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

ACTION = __ACTION__
FUNCTION = __FUNCTION__
MODULE = __MODULE__
ANSWER = json.loads(__ANSWER__)
MARK = __MARK__
DIALOGS = __DIALOGS__
MODULES = {'mmdm.dialogs': dialogs, 'mmdm_file.export_dialog': export_dialog,
           'mmdm_edit.physics_config_dialog': physics_config_dialog}

called = []
_invoke = operator_call_support.observe(lambda recorded: called.append(recorded['name']))

asked = []


def answered(*args, **kwargs):
    asked.append({'args': json.loads(json.dumps(args)), 'kwargs': json.loads(json.dumps(kwargs))})
    return ANSWER


def unexpected(*args, **kwargs):
    asked.append({'asked_instead': FUNCTION, 'args': json.loads(json.dumps(args)),
                  'kwargs': json.loads(json.dumps(kwargs))})
    raise RuntimeError('the row asked for a dialog this case did not answer')


if FUNCTION is not None:
    for module_name, attribute in DIALOGS.values():
        setattr(MODULES[module_name], attribute, unexpected)
    setattr(MODULES[MODULE], FUNCTION, answered)

win = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
row = win.findChild(QObject, ACTION)


def trigger_the_row():
    row.trigger(None)


__BEFORE__
out = {'asked': asked, 'called': called, 'modules': [dialogs.__file__, i18n.__file__],
       'row_found': row is not None,
       'row_text': None if row is None else row.property('text'),
       'row_enabled': None if row is None else row.property('enabled'),
       'window_visible_before': win.isVisible()}
before = _invoke('state')['data']
try:
    trigger_the_row()
except BaseException as exc:
    out['row_error'] = str(exc)[:400]
after = _invoke('state')['data']
out['window_visible_after'] = win.isVisible()
__PROBE__
print(MARK + json.dumps(out, sort_keys=True, ensure_ascii=False))
'''


class RowRun(object):
    __slots__ = ("action", "dialog", "answer", "exit_code", "stdout", "stderr", "reading", "driver",
                 "command", "environment")

    def __init__(self, action, dialog, answer, exit_code, stdout, stderr, reading, driver, command,
                 environment):
        self.action = action
        self.dialog = dialog
        self.answer = answer
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.reading = reading
        self.driver = driver
        self.command = command
        self.environment = environment

    @property
    def text(self):
        return (self.stdout or "") + (self.stderr or "")

    def the_reading(self):
        if self.reading is None:
            raise AssertionError("the row printed no %s line (exit %r): %s"
                                 % (MARK.strip(), self.exit_code, _fold(self.text)))
        return self.reading

    def sentence_lines(self):
        return [line.strip() for line in (self.stdout or "").splitlines() if line.strip()]


def _fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_COUNT = [0]


def _driver_source(action, dialog, answer, probe="", before=""):
    module, attribute = DIALOGS.get(dialog, ("", dialog))
    source = DRIVER
    source = source.replace("__ACTION__", repr(action))
    source = source.replace("__FUNCTION__", repr(attribute))
    source = source.replace("__MODULE__", repr(module))
    source = source.replace("__DIALOGS__", repr(dict(DIALOGS)))
    source = source.replace("__ANSWER__", repr(json.dumps(answer, ensure_ascii=False)))
    source = source.replace("__MARK__", repr(MARK))
    source = source.replace("__BEFORE__", before or "")
    source = source.replace("__PROBE__", probe or "")
    return source


def _write_driver(source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    _COUNT[0] += 1
    path = os.path.join(TMP, "row-%d-%d.py" % (os.getpid(), _COUNT[0]))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def _reading_of(stdout):
    for line in (stdout or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


def run_row(action, dialog=None, answer=None, probe="", before=""):
    """Trigger one menu row of a real window (the offscreen platform) and read what it did.

    action: the menu row's name, e.g. 'mmdm_action_edit_start_frame'.
    dialog: one of DIALOGS, the function replaced by a fake that answers 'answer'; None lets the product's
            own dialogs answer (the offscreen guard, in a criterion that has no display).
    answer: what the fake returns; None is the person dismissing the dialog.
    probe: Python source that runs after the row in the driver's own namespace, where 'out', 'before',
           'after', 'asked', 'called', 'row', 'win' and 'trigger_the_row' are in reach; what it puts in 'out' is
           in the reading.
    before: Python source that runs before the row is triggered, in the same namespace.
    """
    if dialog is not None and dialog not in DIALOGS:
        raise AssertionError("no dialog function is named %r (the helper has %s)" % (dialog, ", ".join(DIALOGS)))
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    path = _write_driver(_driver_source(action, dialog, answer, probe, before))
    environ = window_environment()
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["MMDM_DATA_DIR"] = exe_dir
    command = [environment.exe, "python", path]
    proc = subprocess.run(command, cwd=ROOT, env=environ, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return RowRun(action, dialog, answer, proc.returncode, proc.stdout, proc.stderr,
                  _reading_of(proc.stdout), path, command, environ)
