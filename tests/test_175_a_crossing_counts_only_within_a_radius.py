#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次交叉只在半径内算数：刚好在内的一帧读到它自己的深度，刚好在外的那一帧读零，而不是读成别的数。

一份样机、四帧，判据成对：第 0 帧小面在外侧，静置读零；第 5 帧真实深度 1.5，在半径（2.0）之内，三档是
4 / 1.5 / 9.0；第 7 帧真实深度 2.5、第 10 帧 4.0，都在半径之外，两帧全零、worst 为 null。第 7 帧是这条判据
的价值所在：它只超出 0.5，所以「半径之外不计数」与「压到某个数」在这里给出不同的答案，用例把未半径化时会
读到的 4 / 2.5 / 25.0 显式断言为不成立。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t175-a-crossing-counts-only-within-a-radius")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MARK = "[T175] "
TIERS = ("hard_to_hard", "hard_to_soft", "soft_to_soft")
ZEROS = (0, 0.0, 0.0)
#: 每一帧应读到的三个数：帧 5 在半径之内，帧 7 与 10 在半径之外。两片四边形的顶点都是硬的（没有刚体，所以
#: 没有一根骨由解算器驱动），所以每个顶点都落在 hard_to_hard 这一档，另外两档空着。
FRAMES = {0: ZEROS, 5: (4, 1.5, 9.0), 7: ZEROS, 10: ZEROS}
#: 同一个候选在半径拿掉以后会读到的数（量到的，不是算出来的：第 7 帧的键间插值不是严格线性，所以它是
#: 2.499985933303833 而不是 2.5）。判据拿它做反证，票里也记着它：半径之外丢掉的是这些。
WITHOUT_RADIUS = {7: (4, 2.499985933303833, 24.999718666868148), 10: (4, 4.0, 64.0)}
#: 最深那一次落在小面的第 4 个顶点上：a 是它自己所在材质的名字，b 是它穿进去的那片的名字。
WORST = ("押す面", "受ける面")
WORST_VERTEX = 4

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, MARK, FRAMES = sys.argv[1], sys.argv[2], sys.argv[3], [int(one) for one in sys.argv[4].split(",")]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data")}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


report = {}
call("new_project")
report["add_model"] = call("add_model", path=MODEL)
call("select_row", row="model:0")
report["open_motion"] = call("open_motion", path=MOTION)
call("set_start_frame", frame=0)
call("set_preview", name="export")
for frame in FRAMES:
    call("set_frame", frame=frame)
    report["frame_%d" % frame] = call("try_poses", frame=frame)
print(MARK + json.dumps(report, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_RUN = {}


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-depth-at-four-frames.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    model = os.path.join(ROOT, "assets", "fixtures", "depth-within-a-radius.pmx")
    motion = os.path.join(ROOT, "assets", "fixtures", "depth-within-a-radius.vmd")
    frames = ",".join(str(one) for one in sorted(FRAMES))
    done = subprocess.run([MMDM, "python", path, "--", model, motion, MARK, frames], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("depth-within-a-radius did not run (rc=%d): %s"
                             % (done.returncode, fold(done.stderr or done.stdout)))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("depth-within-a-radius printed no reading line: %s" % fold(done.stderr or done.stdout))
    _RUN["run"] = report
    return report


def the_candidate(data):
    return (data.get("candidates") or [{}])[0]


def numbers_of(data, tier):
    held = (the_candidate(data).get("tiers") or {}).get(tier) or {}
    return (held.get("vertices"), held.get("deepest"), held.get("depth_squared_sum"))


def the_frame(frame):
    held = the_run()["frame_%d" % frame]
    if held.get("ok") is not True:
        raise AssertionError("frame %d was refused: %s" % (frame, fold(str(held.get("error") or held.get("text")), 300)))
    return held.get("data") or {}


def a_frame_holds_its_numbers(frame, wanted):
    """这一帧六个格：硬对硬是 wanted，另外两档是零。"""
    problems = []
    data = the_frame(frame)
    for tier in TIERS:
        expected = wanted if tier == "hard_to_hard" else ZEROS
        got = numbers_of(data, tier)
        if got != expected:
            problems.append("frame %d %s reads %r, not %r" % (frame, tier, got, expected))
    return problems


def the_radius_cases():
    problems = []
    for frame in sorted(FRAMES):
        problems += a_frame_holds_its_numbers(frame, FRAMES[frame])
        worst = the_candidate(the_frame(frame)).get("worst")
        if frame == 0 or FRAMES[frame] == ZEROS:
            if worst is not None:
                problems.append("frame %d names a worst crossing outside the radius: %r" % (frame, worst))
            continue
        if (worst.get("a"), worst.get("b")) != WORST:
            problems.append("frame %d names the worst crossing %r, not %r"
                            % (frame, (worst.get("a"), worst.get("b")), WORST))
        if worst.get("vertex") != WORST_VERTEX:
            problems.append("frame %d puts the worst crossing on vertex %r, not %d"
                            % (frame, worst.get("vertex"), WORST_VERTEX))
        if worst.get("depth") != FRAMES[frame][1]:
            problems.append("frame %d reads the worst depth %r, not %r" % (frame, worst.get("depth"), FRAMES[frame][1]))
    return problems


def the_frames_outside_the_radius():
    problems = []
    for frame in sorted(WITHOUT_RADIUS):
        got = numbers_of(the_frame(frame), "hard_to_hard")
        if got != ZEROS:
            problems.append("frame %d %s reads %r, and this frame is outside the radius" % (frame, "hard_to_hard", got))
        if got == WITHOUT_RADIUS[frame]:
            problems.append("frame %d reads the numbers of a judgement with no radius: %r" % (frame, got))
    return problems


class ACrossingCountsOnlyWithinARadiusTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.run_report = the_run()

    def test_the_sample_is_in_the_repository(self):
        for suffix in (".pmx", ".vmd"):
            path = os.path.join(ROOT, "assets", "fixtures", "depth-within-a-radius" + suffix)
            self.assertTrue(os.path.isfile(path), "the sample is missing: " + path)

    def test_the_frame_inside_the_radius_reads_its_true_depth(self):
        self.assertEqual([], a_frame_holds_its_numbers(5, (4, 1.5, 9.0)))

    def test_every_frame_outside_the_radius_reads_nothing_at_all(self):
        self.assertEqual([], the_frames_outside_the_radius())

    def test_the_rest_pose_is_still_zero(self):
        self.assertEqual([], a_frame_holds_its_numbers(0, ZEROS))

    def test_every_frame_of_the_sample_reads_what_the_radius_says(self):
        self.assertEqual([], the_radius_cases())
