#!/usr/bin/env python3
"""一条调用该落几行账：读产品自己那条算子的声明，不抄一张动词名单。"""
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


def the_command_of(step):
    return str(step.get("command") or "")


def declared_a_reading(name, face=None):
    """这一条算子声明成"读"了吗（读不落账）；名字不在声明面上返回 None（那不是算子调用）。"""
    face = the_operator_face() if face is None else face
    entry = face.get(name)
    if entry is None:
        return None
    return bool(entry.get("a_reading"))


def capped(names, cap=8):
    names = list(names)
    return ", ".join(names[:cap]) + (" ..." if len(names) > cap else "")


def accounting_line_problems(step, face=None, label=""):
    """这一次调用落了几行账，对着它那条算子的声明判 -> [点名那条算子的行]（空 = 判得住）。

    读一次一行账都不写；做一次恰好一行。被框架在算子跑起来之前就拒掉的那一次仍会留一行（那是拒绝记
    在窗口那一侧，不是这次调用落的账），所以"读"只在它真的跑成了的那一次要求 0。
    """
    name = the_command_of(step)
    where = ("%s: " % label) if label else ""
    if not name:
        return ["%sthe [STEP] line names no command, so there is nothing to read a declaration off: %s"
                % (where, capped_of(step))]
    reading = declared_a_reading(name, face)
    account = int(step.get("account_delta") or 0)
    record = int(step.get("record_delta") or 0)
    landed = account + record
    ran = str(step.get("ok")) == "1"
    if reading is None:
        #   名字不在声明面上：这不是一次算子调用，是窗口自己那条记录（note_*）落的一行 —— 会话账一格都
        #   不该动，前台记录恰好一行。
        if account != 0 or record != 1:
            return ["%s%r is not an operator of this program, so it can only be the window's own record: that"
                    " one takes exactly one line in the FRONT-END RECORD and none in the SESSION ACCOUNT, and this call"
                    " wrote %d line(s) in the SESSION ACCOUNT and %d in the FRONT-END RECORD: %s"
                    % (where, name, account, record, capped_of(step))]
        return []
    if reading:
        #   读数唯一还能留下一行的场合，是产品自己那条判词把这次调用拒了（"does not say it ran"）：那是拒绝
        #   记在窗口那一侧，不是这次调用落的账。别的一行都不许有。
        if account != 0:
            return ["%soperator %r is declared a reading (it hands back what is there and writes not one"
                    " accounting line), and this call wrote %d line(s) to the SESSION ACCOUNT (the front-end"
                    " record took %d): %s" % (where, name, account, record, capped_of(step))]
        if ran and landed != 0:
            return ["%soperator %r is declared a reading (it hands back what is there and writes not one"
                    " accounting line), and this call really ran but landed %d line(s) (%d in the SESSION"
                    " ACCOUNT, %d in the FRONT-END RECORD): %s"
                    % (where, name, landed, account, record, capped_of(step))]
        if not ran and landed not in (0, 1):
            #   没跑成的那一次唯一还能留下一行的场合，是框架在算子跑起来之前就把这次调用拒了（那是拒绝记
            #   在窗口那一侧，不是这次调用落的账）。
            return ["%soperator %r is declared a reading and this call did not run, so the only line it may"
                    " leave is the framework's own refusal (0 or 1) and it landed %d: %s"
                    % (where, name, landed, capped_of(step))]
        return []
    if landed != 1:
        return ["%soperator %r is declared a doing (it changes something and writes exactly one accounting"
                " line), and this call landed %d line(s) (%d in the SESSION ACCOUNT, %d in the FRONT-END"
                " RECORD): %s" % (where, name, landed, account, record, capped_of(step))]
    return []


def capped_of(step, limit=400):
    raw = str(step.get("raw") or "")
    return raw[:limit]


def the_two_faces_that_must_differ(face, name):
    """反证用：把一条算子翻成对面那一面（读<->做），别的一字不动。"""
    flipped = dict((key, dict(value)) for key, value in face.items())
    if name not in flipped:
        raise AssertionError("the face carries no operator named %r" % (name,))
    flipped[name]["a_reading"] = not flipped[name].get("a_reading")
    return flipped

def record_only_problems(step, family, face=None):
    """这一族的调用只该动窗口自己那条记录：会话账一格都不许动 -> [点名那一格的行]。"""
    account = int(step.get("account_delta") or 0)
    if account == 0:
        return []
    return ["%s: this call is %s and it wrote %d line(s) to the SESSION ACCOUNT (the session account is what"
            " the session records about itself; this family does not act on the session, so its line belongs"
            " to the FRONT-END RECORD and the SESSION ACCOUNT stays at 0): %s"
            % (str(step.get("op") or step.get("command") or "?"), family, account, capped_of(step))]
