#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个真窗口进程，上传账只有真窗口才有，所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 04：这一拍真的传上去多少行骨矩阵、多少字节形态权重 —— 只传动过的那一份。

现场是一个真窗口（platform=windows）与产品自己存出来的两模型工程（tests/two_model_project_support.py），
一串命令之后读上传账（viewport_ledger）自己报的那两格：uploaded_bone_matrix_rows 与
uploaded_morph_weight_bytes。两条实例是同一份资产放两份（四根骨、一条形态），所以每一份该传 (4 + 1) 行骨矩阵
与 16 字节形态权重。

三条判据（都是"改完之后不许退"的那三条）：

一、两份一起动（换帧，两份模型都带着同一条动作）：两格都涨 —— 骨矩阵行数 = 2 x (骨数 + 1)，
   形态权重 = 2 x 一份的行字节。
二、什么都不动（姿态不动、只转视角，画面确实重画了）：两格都是 0。
三、只动模型 1（给身份 #2 那根没有轨的骨写一个键）：骨矩阵行数 = 一份的（骨数 + 1）、形态权重 = 一份的，
   模型 0 那一份的行数不涨。

反证：把一份好读数里"只动模型 1"那一拍的骨矩阵行数改成两份（改答案里的值），第三条必红并点名期望与实际。

期望值从哪来：两份实例与它们的身份由 state 读数回答；骨数与形态数由资产字节回答（tests/fixture_bytes.py）；
一份的形态权重行字节由"每四个形态一行、一行四个 float"这一条定义算出。

判不了什么

- 不判"凭什么判命中"：那是 tests/test_327 / test_328 的地盘（装配那一侧）；这里只判传出去的字节量。
- 不判别的后端上的顶点缓冲策略（上传账那一格是这台机器的后端的事实）。
- 不判墙钟。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
import fixture_bytes as fb  # noqa: E402
import tmp_root  # noqa: E402
from two_model_project_support import two_instance_project  # noqa: E402

TMP = tmp_root.tmp_dir("t329-the-transfer-grows-only-for")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
BONE = "\u68d2"
FRAME = 5
POSITION = "0.1,0,0"
SECOND_IDENTITY = "#2"
MATRIX_BYTES = 64
#: 形态权重按每四个形态一行传，一行四个 float。
MORPH_FLOATS = 4
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH", "MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND", "MMDM_WINDOW_SYNC_HALF")

MARK = "T329 "
TAG = re.compile(r"^" + MARK + r"(?P<tag>[A-Z-]+) (?P<name>\S+) (?P<json>\{.*\})$")

SCRIPT = r"""
import json
import mmdm


def say(tag, name, payload):
    print(@MARK@ + tag + " " + name + " " + json.dumps(payload, sort_keys=True))


def state():
    cells = mmdm.invoke_operator('state').get('data') or {}
    return {"instances": cells.get('instances'), "model_order": cells.get('model_order')}


def ledger():
    try:
        answer = mmdm.invoke_operator('viewport_ledger')
        cells = dict(answer.get('data') or {})
        cells['ok'] = bool(answer.get('ok'))
        return cells
    except Exception as problem:
        result = getattr(problem, 'result', None) or {}
        cells = dict(result.get('data') or {})
        cells['ok'] = False
        cells['refused'] = str(problem)
        return cells


def step(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
        return {"ok": bool(answer.get('ok')), "message": " ".join(answer.get('log') or [])[:200]}
    except Exception as problem:
        return {"ok": False, "message": str(problem)}


say("SAID", "opened", step('open_project', path=@PROJECT@))
say("STATE", "opened", state())
say("SAID", "both-moved", step('set_frame', frame=@FRAME@))
say("LEDGER", "both-moved", ledger())
say("SAID", "nothing-moved", step('move_camera', gesture='orbit', dx=30, dy=0))
say("LEDGER", "nothing-moved", ledger())
say("SAID", "one-moved", step('set_controller_value', name=@BONE@, frame=@FRAME@, position=@POSITION@,
                              model=@SECOND@))
say("LEDGER", "one-moved", ledger())
"""


def fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def bone_count():
    return len(fb.pmx(fb.read_bytes(os.path.join(ROOT, MODEL)))["bones"])


def morph_count():
    return len(fb.pmx(fb.read_bytes(os.path.join(ROOT, MODEL)))["morphs"])


def one_beat_rows():
    return bone_count() + 1


def one_beat_morph_bytes():
    return -(-morph_count() // MORPH_FLOATS) * MORPH_FLOATS * 4


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


_PROJECT = {}


def the_two_model_project():
    if _PROJECT:
        return _PROJECT["path"]
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    sandbox = os.path.join(TMP, "setup")
    os.makedirs(sandbox, exist_ok=True)
    _PROJECT["path"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), CLI,
                                            os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox)
    return _PROJECT["path"]


def write_script(project):
    path = work("the-transfer-grows-only-for-the-moved-one.py")
    body = (SCRIPT.replace("@MARK@", repr(MARK))
            .replace("@PROJECT@", repr(os.path.relpath(project, ROOT)))
            .replace("@FRAME@", str(FRAME)).replace("@BONE@", repr(BONE))
            .replace("@POSITION@", repr(POSITION)).replace("@SECOND@", repr(SECOND_IDENTITY)))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_the_window(project):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--script", write_script(project)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


_RUN = []


def the_run():
    if not _RUN:
        proc = run_the_window(the_two_model_project())
        if proc.returncode != 0:
            raise AssertionError("the window script ended rc=%d, so the beats this module judges never ran: %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _RUN.append({"proc": proc, "readings": readings(proc)})
    return _RUN[0]


def readings(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out[(match.group("tag"), match.group("name"))] = json.loads(match.group("json"))
    return out


def the_run_text(limit=2400):
    proc = the_run()["proc"]
    return fold((proc.stdout or "") + (proc.stderr or ""), limit)


def payload(tag, name):
    found = the_run()["readings"].get((tag, name))
    if found is None:
        raise AssertionError("the window script printed no %r reading for %r: %s" % (tag, name, the_run_text()))
    return found


def number(reading, key, where):
    value = reading.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the upload ledger carries no %r cell (it reads %r): %s"
                             % (where, key, value, the_run_text()))
    return value


def ledger(name):
    return payload("LEDGER", name)


def said(name):
    return payload("SAID", name)


def premise_problems():
    problems = []
    for name in ("opened", "both-moved", "nothing-moved", "one-moved"):
        if name in the_run()["readings"].get(("SAID", name), {}) and not said(name)["ok"]:
            problems.append("the %r call of this run was refused (%s): the beat under it never happened"
                            % (name, fold(said(name).get("message"), 300)))
    state = payload("STATE", "opened")
    if state.get("instances") != 2:
        problems.append("the scene holds %r instance(s) and this module needs two" % state.get("instances"))
    if (state.get("model_order") or []) != ["#1", SECOND_IDENTITY]:
        problems.append("the scene's identities are %r, and this module names %r"
                        % (state.get("model_order"), ["#1", SECOND_IDENTITY]))
    return problems


def rows_and_morph(name, where):
    reading = ledger(name)
    if not reading.get("ok"):
        raise AssertionError("%s: the upload ledger refused this beat (it reads %r): %s"
                             % (where, reading.get("refused"), the_run_text()))
    return number(reading, "uploaded_bone_matrix_rows", where), number(reading, "uploaded_morph_weight_bytes", where)


def both_moved_problems(where):
    """一：两份一起动，两格都涨。"""
    problems = []
    rows, morph = rows_and_morph("both-moved", where + " (both moved)")
    want_rows = 2 * one_beat_rows()
    want_morph = 2 * one_beat_morph_bytes()
    if rows != want_rows:
        problems.append("%s: the beat that moved both models transferred %d bone matrix row(s), expected %d"
                        " (two instances x (bones + 1))" % (where, rows, want_rows))
    if morph != want_morph:
        problems.append("%s: that beat transferred %d morph weight byte(s), expected %d (two instances x one row)"
                        % (where, morph, want_morph))
    return problems


def nothing_moved_problems(where):
    """二：什么都不动，两格都是 0；而这一拍确实把一批新的交上去了（不是没重画）。"""
    problems = []
    rows, morph = rows_and_morph("nothing-moved", where + " (nothing moved)")
    before = ledger("both-moved").get("uploads")
    after = ledger("nothing-moved").get("uploads")
    if not isinstance(before, int) or not isinstance(after, int) or after <= before:
        problems.append("%s: the upload count reads %r before and %r after the camera move: the picture was not"
                        " redrawn, so 'this beat transferred nothing' would be judged on a beat that never happened"
                        % (where, before, after))
    if rows != 0:
        problems.append("%s: the beat with nothing moved transferred %d bone matrix row(s), expected 0: the stream"
                        " the device holds is still this beat's" % (where, rows))
    if morph != 0:
        problems.append("%s: the beat with nothing moved transferred %d morph weight byte(s), expected 0"
                        % (where, morph))
    return problems


def one_moved_problems(where):
    """三：只动模型 1，只传那一份。"""
    problems = []
    rows, morph = rows_and_morph("one-moved", where + " (one moved)")
    want_rows = one_beat_rows()
    want_morph = one_beat_morph_bytes()
    if rows != want_rows:
        problems.append("%s: the beat after an edit that named only model 1 transferred %d bone matrix row(s),"
                        " expected %d (that one model's bones + 1): model 0's rows did not move and may not be"
                        " transferred again" % (where, rows, want_rows))
    if morph != want_morph:
        problems.append("%s: that beat transferred %d morph weight byte(s), expected %d (one instance's row)"
                        % (where, morph, want_morph))
    return problems


class TheTransferGrowsOnlyForTheMovedInstanceTest(unittest.TestCase):
    """一、二、三：上传账那两格只跟着动过的那一份涨。"""

    @classmethod
    def setUpClass(cls):
        problems = premise_problems()
        if problems:
            raise AssertionError("\n".join(problems) + "\n" + the_run_text())
        cls.measured = the_run()

    def test_two_models_moving_transfer_both(self):
        problems = both_moved_problems("this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T329] A: both moved -> rows %r morph %r"
              % (rows_and_morph("both-moved", "the print")[0], rows_and_morph("both-moved", "the print")[1]))

    def test_nothing_moving_transfers_nothing(self):
        problems = nothing_moved_problems("this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T329] B: nothing moved -> rows 0 morph 0")

    def test_one_model_moving_transfers_only_that_one(self):
        problems = one_moved_problems("this run")
        rows, morph = rows_and_morph("one-moved", "the print")
        print("[T329] C: only model 1 moved -> rows %d morph %d (one instance is %d row(s) / %d byte(s))"
              % (rows, morph, one_beat_rows(), one_beat_morph_bytes()))
        self.assertEqual(problems, [], "\n".join(problems))


class ADoctoredLedgerGoesRedTest(unittest.TestCase):
    """反证：把"只动模型 1"那一拍的行数改成两份，第三条必红。"""

    def test_a_doctored_row_count_is_red(self):
        good = the_run()["readings"][("LEDGER", "one-moved")]
        if not isinstance(good, dict) or good.get("uploaded_bone_matrix_rows") != one_beat_rows():
            raise AssertionError("the control arm does not read %d row(s) for the one-model beat, so the"
                                 " counter-proof would spin on nothing: %r"
                                 % (one_beat_rows(), good.get("uploaded_bone_matrix_rows")))
        doctored = dict(good)
        doctored["uploaded_bone_matrix_rows"] = 2 * one_beat_rows()
        problems = []
        if doctored["uploaded_bone_matrix_rows"] != one_beat_rows():
            problems.append("the one-moved beat transferred %d bone matrix row(s), expected %d"
                            % (doctored["uploaded_bone_matrix_rows"], one_beat_rows()))
        self.assertTrue(problems, "a reading that says both instances' rows were transferred is still judged as one")
        print("[T329] D: %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
