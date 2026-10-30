#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 上传账只有真窗口才有（没有 RHI 就没有上传），所以本模块起一次真窗口。
"""票 05：上传账多出叠加层那三格，并被一个真窗口读出来。

叠加层换成"静态模板 + 每骨一份记录"之后，它的账挂在 upload ledger 那条读数上：这一跑重建了几次
（bone_overlay_rebuilds）、最后一次重建展开写了几个顶点（bone_overlay_expanded_vertices）、它手上那块动态
顶点缓冲有多大（bone_overlay_capacity_bytes）。另有一格 bone_overlay_beats 是这三格的读者要的前提：那几拍
真的各画了一次。

三条判据（都读同一次窗口跑里那条账的答案）：

一、什么都不动的两拍：beats 涨、rebuilds 与 expanded_vertices 不涨、capacity 不涨。
二、镜头动了一拍：rebuilds 涨，而展开的顶点数不超过 c 乘骨数（c = 3：一枚标记的记录 + 骨线两条边）。
三、三格都是整数且 capacity 大于 0 —— 格在那里，且不是一排零。
反证（改答案里的值）：把"不动那一拍"的 rebuilds 改成涨过的样子，第一条必红。

期望值从哪来：骨数是这一条判据自己写下的那份骨架的四根（同一份形状资产，一个刚体都没有，于是静置的
那几拍里没有东西会动）；"这一拍真的画了"由 beats 那一格自己说。
判不了什么：不判时长；不判 GPU 侧实例绘制的代价；不判 capacity 的精确字节数（那会把这一版两块缓冲的
布局抄成判据）；也不判另一条注入臂（那条读的是 render_frame 的答案，住在 tests/test_337）；不判物理
驱动的那几拍（那几拍里骨真的在动，重建是对的）。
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

import bone_overlay_models as models  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t338-the-ledger-carries-the-overlay")
#: 一条四根骨的链，一个刚体都没有：静置的那几拍里没有东西会动，于是"重建了几次"读的是镜头有没有动。
#: 形状那几档读的是同一份模板，它们住在 tests/test_270 与 tests/test_221 里。
SKELETON = ({"name": "root", "flags": models.PLAIN, "pos": (0.0, 0.0, 0.0), "parent": -1},
            {"name": "one", "flags": models.STILL, "pos": (-9.0, 6.0, 0.0), "parent": 0},
            {"name": "two", "flags": models.PLAIN, "pos": (-3.0, 10.0, 0.0), "parent": 1},
            {"name": "three", "flags": models.STILL, "pos": (3.0, 12.0, 0.0), "parent": 2})
RECORDS_PER_BONE = 3
INJECTIONS = ("MMDM_OVERLAY_SKIP_CROSSES", "MMDM_OVERLAY_EXPAND_EVERY_DRAW", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_RHI_BACKEND")
MARK = "T338 "
TAG = re.compile(r"^" + MARK + r"(?P<tag>[A-Z-]+) (?P<name>\S+) (?P<json>\{.*\})$")
CELLS = ("bone_overlay_beats", "bone_overlay_rebuilds", "bone_overlay_expanded_vertices",
         "bone_overlay_capacity_bytes")

SCRIPT = r"""
import json
import mmdm


def say(tag, name, payload):
    print(@MARK@ + tag + " " + name + " " + json.dumps(payload, sort_keys=True))


def call(the_operator, **params):
    return mmdm.invoke_operator(the_operator, **params)


def opened():
    call('new_project')
    answer = call('add_model', path=@MODEL@)
    return {"ok": bool(answer.get('ok')), "message": " ".join(answer.get('log') or [])[:200]}


def beat(name):
    answer = call('flush')
    cells = dict(answer.get('data') or {})
    cells['ok'] = bool(answer.get('ok'))
    say('BEAT', name, cells)


def ledger(name):
    answer = call('viewport_ledger')
    cells = dict(answer.get('data') or {})
    cells['ok'] = bool(answer.get('ok'))
    if not cells['ok']:
        cells['refused'] = " / ".join(answer.get('log') or [])[:300]
    say('LEDGER', name, cells)


say('SAID', 'opened', opened())
call('render_display', bones='on', grid='off', axes='off', gizmo='off')
call('set_frame', frame=0)
beat('first')
ledger('first')
beat('again')
ledger('again')
call('move_camera', gesture='orbit', dx=30, dy=0)
beat('moved')
ledger('moved')
"""


def fold(text, limit=1800):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_skeleton():
    os.makedirs(TMP, exist_ok=True)
    return models.write(os.path.join(TMP, "skeleton.pmx"), list(SKELETON))


def bones_of():
    return len(SKELETON)


def write_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-ledger-carries-the-overlay.py")
    body = (SCRIPT.replace("@MARK@", repr(MARK)).replace("@MODEL@", repr(the_skeleton())))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


_RUN = []


def the_run():
    if _RUN:
        return _RUN[0]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data")
    for name in INJECTIONS:
        env.pop(name, None)
    proc = subprocess.run([environment.exe, "python", "--script", write_script()], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    readings = {}
    for line in (proc.stdout or "").splitlines():
        found = TAG.match(line.strip())
        if found is not None:
            readings[(found.group("tag"), found.group("name"))] = json.loads(found.group("json"))
    _RUN.append({"proc": proc, "readings": readings})
    return _RUN[0]


def the_run_text(limit=2400):
    proc = the_run()["proc"]
    return fold((proc.stdout or "") + (proc.stderr or ""), limit)


def payload(tag, name):
    found = the_run()["readings"].get((tag, name))
    if found is None:
        raise AssertionError("the window script printed no %r reading for %r: %s"
                             % (tag, name, the_run_text()))
    return found


def ledger(name):
    reading = payload("LEDGER", name)
    if not reading.get("ok"):
        raise AssertionError("the %r beat's upload ledger was refused (%s): %s"
                             % (name, reading.get("refused"), the_run_text()))
    cells = {}
    for key in CELLS:
        value = reading.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            raise AssertionError("the %r beat's ledger carries no whole number in %r (it reads %r): those three cells"
                                 " are what this criterion is about: %s"
                                 % (name, key, value, fold(str(reading), 600)))
        cells[key] = value
    return cells


def beat(name):
    reading = payload("BEAT", name)
    if not reading.get("ok"):
        raise AssertionError("the %r beat's flush was refused (%s): %s"
                             % (name, fold(str(reading), 300), the_run_text()))
    return reading


def premise_problems():
    problems = []
    if not payload("SAID", "opened").get("ok"):
        problems.append("the opening of this run was refused (%s): the skeleton under the layer never arrived"
                        % fold(payload("SAID", "opened").get("message"), 300))
    return problems


def still_problems(first=None, again=None):
    """一：什么都不动的两拍不重建。"""
    problems = []
    first = first or ledger("first")
    again = again or ledger("again")
    if again["bone_overlay_beats"] <= first["bone_overlay_beats"]:
        problems.append("the beats cell did not grow across the second still beat (%d -> %d): that beat drew nothing,"
                        " so 'it rebuilt nothing' would be judged on a beat that never happened"
                        % (first["bone_overlay_beats"], again["bone_overlay_beats"]))
    if again["bone_overlay_rebuilds"] != first["bone_overlay_rebuilds"]:
        problems.append("nothing changed between the two still beats and the layer rebuilt its stream %d time(s) more"
                        " (bone_overlay_rebuilds %d -> %d, bone_overlay_expanded_vertices %d -> %d): a beat whose inputs"
                        " are the ones the layer already holds rebuilds nothing"
                        % (again["bone_overlay_rebuilds"] - first["bone_overlay_rebuilds"],
                           first["bone_overlay_rebuilds"], again["bone_overlay_rebuilds"],
                           first["bone_overlay_expanded_vertices"], again["bone_overlay_expanded_vertices"]))
    if again["bone_overlay_expanded_vertices"] != first["bone_overlay_expanded_vertices"]:
        problems.append("nothing changed between the two still beats and the vertices the CPU expanded grew from %d"
                        " to %d" % (first["bone_overlay_expanded_vertices"], again["bone_overlay_expanded_vertices"]))
    if again["bone_overlay_capacity_bytes"] != first["bone_overlay_capacity_bytes"]:
        problems.append("nothing changed between the two still beats and the buffer's capacity moved %d -> %d bytes"
                        % (first["bone_overlay_capacity_bytes"], again["bone_overlay_capacity_bytes"]))
    return problems


def moved_problems(again=None, moved=None):
    """二：镜头动了一拍，重建涨，展开的顶点数不超过 c 乘骨数。"""
    problems = []
    again = again or ledger("again")
    moved = moved or ledger("moved")
    bones = bones_of()
    if moved["bone_overlay_beats"] <= again["bone_overlay_beats"]:
        problems.append("the camera move drew nothing (beats %d -> %d): that beat is not a reading"
                        % (again["bone_overlay_beats"], moved["bone_overlay_beats"]))
    if moved["bone_overlay_rebuilds"] <= again["bone_overlay_rebuilds"]:
        problems.append("the camera moved and the layer rebuilt nothing (rebuilds %d -> %d): the stream it holds is"
                        " the previous camera's" % (again["bone_overlay_rebuilds"], moved["bone_overlay_rebuilds"]))
    limit = RECORDS_PER_BONE * bones
    if moved["bone_overlay_expanded_vertices"] > limit:
        problems.append("the camera moved and that beat expanded %d vertex/vertices for %d bone(s), expected at most"
                        " %d (%d per bone: a marker's one record and the two edges of a bone line)"
                        % (moved["bone_overlay_expanded_vertices"], bones, limit, RECORDS_PER_BONE))
    return problems


class TheLedgerCarriesTheOverlayCellsTest(unittest.TestCase):
    """一、二、三：账上有那三格，不动不涨、动了才涨。"""

    @classmethod
    def setUpClass(cls):
        problems = premise_problems()
        if problems:
            raise AssertionError("\n".join(problems))
        for key in CELLS:
            if ledger("first")[key] < 0:
                raise AssertionError("the ledger reads a negative cell %r" % key)

    def test_the_three_cells_are_there_and_the_capacity_is_a_real_buffer(self):
        first = ledger("first")
        problems = []
        if first["bone_overlay_capacity_bytes"] <= 0:
            problems.append("the ledger reads bone_overlay_capacity_bytes=0: the layer drew from no dynamic vertex"
                            " buffer at all, so that cell is not a capacity")
        if first["bone_overlay_rebuilds"] <= 0:
            problems.append("the ledger reads bone_overlay_rebuilds=0 after the first beat drew: an overlay that was"
                            " never built cannot have been drawn")
        if first["bone_overlay_expanded_vertices"] <= 0:
            problems.append("the ledger reads bone_overlay_expanded_vertices=0 for a non-empty skeleton: nothing to"
                            " expand and 'it did not expand again' read the same")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T338] A: %r" % (dict((key, first[key]) for key in CELLS)))

    def test_a_still_beat_rebuilds_nothing(self):
        problems = still_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        first = ledger("first")
        again = ledger("again")
        print("[T338] B: still beats %d -> %d, rebuilds %d -> %d, expanded %d -> %d, capacity %d"
              % (first["bone_overlay_beats"], again["bone_overlay_beats"], first["bone_overlay_rebuilds"],
                 again["bone_overlay_rebuilds"], first["bone_overlay_expanded_vertices"],
                 again["bone_overlay_expanded_vertices"], again["bone_overlay_capacity_bytes"]))

    def test_a_camera_move_rebuilds_within_the_per_bone_budget(self):
        problems = moved_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        moved = ledger("moved")
        print("[T338] C: the moved beat rebuilt %d -> %d time(s) and expanded %d vertex/vertices for %d bone(s)"
              " (budget %d)"
              % (ledger("again")["bone_overlay_rebuilds"], moved["bone_overlay_rebuilds"],
                 moved["bone_overlay_expanded_vertices"], bones_of(), RECORDS_PER_BONE * bones_of()))


class ADoctoredLedgerGoesRedTest(unittest.TestCase):
    """反证：把"不动那一拍"的 rebuilds 改成涨过的样子，第一条必红。"""

    def test_a_doctored_rebuild_count_is_red(self):
        good = ledger("again")
        if still_problems(ledger("first"), good) != []:
            raise AssertionError("the control arm is not green: the counter-proof would spin on nothing")
        doctored = dict(good)
        doctored["bone_overlay_rebuilds"] = good["bone_overlay_rebuilds"] + 1
        doctored["bone_overlay_expanded_vertices"] = good["bone_overlay_expanded_vertices"] + RECORDS_PER_BONE
        red = still_problems(ledger("first"), doctored)
        self.assertTrue(red, "a reading that says the still beat rebuilt its stream is still judged as 'rebuilt"
                             " nothing'")
        self.assertIn("bone_overlay_rebuilds", " ".join(red))
        print("[T338] D: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
