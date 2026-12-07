#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A baked key collapses back to the pose the export preview stands on, on three fixtures.

One session bakes a window and reads the export preview at one frame of it; a second session imports the
product with the physics cell off and reads the same frame; a third read is the same frame of the source
motion with the physics off. The product and the preview must agree, and when they do not the answer says
which side moved and what each side holds.
"""
import copy
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                        # noqa: E402
from control_port_support import run_code, wait_for_the_export          # noqa: E402
from tools.common.hashing import sha256_bytes                                        # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow             # noqa: E402

TMP = tmp_root.tmp_dir("t88-one-driver-a-slice")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PIVOT = "\u652f\u70b9"
#: 合成手臂链的名字，也是它目标的控制器轨道名：目标值是这条轨道上的一条骨键。
ARM_CHAIN = "left_arm_ik"
MARK = "[T088] "
TOLERANCE = 1e-5

#: Four fixtures and one frame each. The first one's left bound sits inside the largest keyed frame: the product
#: is cut at frame 50 while the motion carries keys up to 100, so the frame the two sides are compared on is a
#: frame the bake had to walk and collapse, not one it copied. The last one is driven by two controller keys and
#: the frame it is read on carries neither of them, so what is compared there is the chain the half solved
#: between two goals.
CASES = (
    {"name": "a-pendulum-that-swings", "model": "single-joint-pendulum", "motion": "single-joint-pendulum",
     "push": [("motion_set_key", {"bone": PIVOT, "frame": 100, "translation": [0.3, 0.0, 0.0]})],
     "first": 50, "last": 100, "frame": 60},
    {"name": "a-chain-that-hangs", "model": "chain-hang", "motion": "chain-hang",
     "push": None, "first": 0, "last": 60, "frame": 30},
    {"name": "an-append-host-under-physics", "model": "append-physics-host", "motion": "append-physics-host",
     "push": None, "first": 0, "last": 30, "frame": 20},
    {"name": "an-arm-a-controller-drives", "model": "arms-without-ik", "motion": "arms-without-ik",
     "push": [("ik_key", {"chain": ARM_CHAIN, "frame": 0, "driven": True}),
              ("motion_set_key", {"name": ARM_CHAIN, "frame": 0, "translation": [2.4, 7.4, 0.5]}),
              ("motion_set_key", {"name": ARM_CHAIN, "frame": 20, "translation": [0.8, 7.6, -0.6]})],
     "first": 0, "last": 30, "frame": 15},
)

CALLS = """
import json
import mmdm


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}
"""

PREVIEW = CALLS + """
out = {}
out["session"] = call("new_project")
# 每一格自己带一份物理档：上一格的读数把这一跑的物理档留成 none，那与这一格要看的那个世界无关。
out["profile"] = call("set_profile", profile="stable")
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
out["motion"] = call("open_motion", path=__MOTION__)
out["push"] = []
__PUSH__
out["timeline"] = call("timeline")
out["frame"] = call("set_frame", frame=__FRAME__)
out["dump"] = call("dump_bones", output=__PREVIEW__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

BAKE = CALLS + """
out = {"answer": call("export_baked_vmd", paths=[__PRODUCT__], first_frame=__FIRST__, last_frame=__LAST__)}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

READBACK = CALLS + """
def readback(motion, output):
    call("new_project")
    session = call("new_project")
    session["profile"] = call("set_profile", profile="none")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    at_zero = call("set_frame", frame=0)
    opened = call("open_motion", path=motion)
    before = call("set_frame", frame=__BEFORE__)
    placed = call("set_frame", frame=__FRAME__)
    written = call("dump_bones", output=output)
    return {"session": session["ok"], "zero": at_zero["ok"], "open": opened["ok"], "before": before["ok"],
            "frame": placed["ok"], "dump": written["ok"], "problem": opened.get("error") or written.get("error")}


out = {"source": readback(__SOURCE_MOTION__, __SOURCE_OUT__), "baked": readback(__PRODUCT__, __BAKED_OUT__)}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def script_of(text, **values):
    body = text.replace("__MARK__", repr(MARK))
    #: 那几笔是按算子名与参数写出来的语句，不是值：它要按原样落进脚本里才会被执行。
    body = body.replace("__PUSH__", values.pop("PUSH", ""))
    for name, value in values.items():
        body = body.replace("__%s__" % name, repr(value))
    return body


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


def poses_of(path):
    rows = {}
    if not os.path.isfile(path):
        return rows
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows[row["bone"]] = [float(value) for value in row["m"]]
    return rows


def gap(one, two):
    if one is None or two is None:
        return None
    return max(abs(a - b) for a, b in zip(one, two))


def digest_of(poses):
    text = "\n".join("%s|%s" % (name, ",".join("%.9g" % value for value in poses[name])) for name in sorted(poses))
    return sha256_bytes(text.encode("utf-8"))


def place(matrix):
    return [round(matrix[3], 6), round(matrix[7], 6), round(matrix[11], 6)]


def the_arm():
    os.makedirs(TMP, exist_ok=True)
    read = {"cases": {}}
    host = PortOnAHostWithNoWindow(label="t88-arm")
    try:
        for case in CASES:
            name = case["name"]
            home = os.path.join(TMP, name)
            os.makedirs(home, exist_ok=True)
            model = os.path.join(FIXTURES, case["model"] + ".pmx")
            motion = os.path.join(FIXTURES, case["motion"] + ".vmd")
            product = os.path.join(home, "baked.vmd")
            preview_out = os.path.join(home, "preview.jsonl")
            source_out = os.path.join(home, "source.jsonl")
            baked_out = os.path.join(home, "baked.jsonl")
            for stale in (product, preview_out, source_out, baked_out):
                if os.path.isfile(stale):
                    os.remove(stale)
            push = "\n".join('out["push"].append(call(%r, **%r))' % (op, params)
                              for op, params in case["push"] or ())
            prepared = ran(host, script_of(PREVIEW, MODEL=model, MOTION=motion, PUSH=push, FRAME=case["frame"],
                                           PREVIEW=preview_out),
                           "the %s session" % name)
            started = ran(host, script_of(BAKE, PRODUCT=product, FIRST=case["first"], LAST=case["last"]),
                          "the %s bake" % name)
            progress = wait_for_the_export(host.port)
            readback = ran(host, script_of(READBACK, MODEL=model, SOURCE_MOTION=motion, PRODUCT=product,
                                           FRAME=case["frame"], BEFORE=case["frame"] - 1,
                                           SOURCE_OUT=source_out, BAKED_OUT=baked_out),
                           "the %s read back" % name)
            read["cases"][name] = {
                "case": case,
                "prepare": prepared,
                "started": started,
                "progress": progress,
                "readback": readback,
                "preview": poses_of(preview_out),
                "source": poses_of(source_out),
                "baked": poses_of(baked_out),
            }
    finally:
        host.close()
    return read


_ARMS = {}


def the_read():
    if "run" not in _ARMS:
        _ARMS["run"] = the_arm()
    return _ARMS["run"]


def import_problems(arm):
    problems = []
    name = arm["case"]["name"]
    for side in ("source", "baked"):
        arm_side = arm["readback"].get(side) or {}
        for key in ("session", "zero", "open", "before", "frame", "dump"):
            if arm_side.get(key) is not True:
                problems.append("%s: the %s read could not %s: %s"
                                % (name, side, key, fold(str(arm_side.get("problem")))))
    if not arm["baked"]:
        problems.append("%s: the product was imported, yet reading a frame of it produced no bone at all"
                        % name)
    if not arm["source"]:
        problems.append("%s: the source motion produced no bone at all, so there is nothing to compare with"
                        % name)
    return problems


def slice_problems(arm):
    problems = import_problems(arm)
    if problems:
        return problems
    name = arm["case"]["name"]
    frame = arm["case"]["frame"]
    preview = arm["preview"]
    baked = arm["baked"]
    source = arm["source"]
    if sorted(preview) != sorted(baked):
        problems.append("%s: the product and the export preview name different bones at frame %d: %r vs %r"
                        % (name, frame, sorted(baked), sorted(preview)))
    moved = 0
    for bone in sorted(set(preview) & set(baked)):
        where = gap(preview[bone], baked[bone])
        from_animation = gap(source.get(bone), preview[bone])
        if from_animation is None or from_animation > TOLERANCE:
            moved += 1
        if where is None or where <= TOLERANCE:
            continue
        baked_kept_the_animation = gap(source.get(bone), baked[bone]) is not None and \
            gap(source.get(bone), baked[bone]) <= TOLERANCE
        preview_kept_the_animation = from_animation is not None and from_animation <= TOLERANCE
        if baked_kept_the_animation and not preview_kept_the_animation:
            side = "the bake side holds the animation pose, so the collapse or the bake's own walk is the one" \
                   " that is off"
        elif preview_kept_the_animation and not baked_kept_the_animation:
            side = "the export preview side holds the animation pose, so its own walk is the one that is off"
        else:
            side = "neither side holds the animation pose, so both moved and one of the two walks is the one" \
                   " that is off"
        animation = place(source[bone]) if bone in source else "not read"
        problems.append("%s frame %d bone %r: the baked key collapses back to %r while the export preview stands" \
                        " on %r (widest cell gap %.9g); the animation pose of that frame is %r -- %s"
                        % (name, frame, bone, place(baked[bone]), place(preview[bone]), where, animation, side))
    if moved == 0:
        problems.append("%s frame %d: the physics moved no bone of the export preview (the widest gap to the" \
                        " animation pose is 0), so this fixture cannot tell the two walks apart" % (name, frame))
    if problems:
        problems.insert(0, "%s frame %d: the bake's pose digest is %s, the preview's pose digest is %s"
                        % (name, frame, digest_of(baked), digest_of(preview)))
    return problems


def progress_problems(arm):
    problems = []
    name = arm["case"]["name"]
    case = arm["case"]
    walked = case["last"] - 0 + 1
    answer = (arm["started"] or {}).get("answer") or {}
    data = answer.get("data") or {}
    if answer.get("ok") is not True:
        problems.append("%s: the export was refused: %s" % (name, fold(str(answer.get("text") or answer.get("error")))))
        return problems
    if data.get("running") is not True or data.get("finished") is not False:
        problems.append("%s: the call answered with running=%r finished=%r, while the bake it started walks %d"
                        " frames: an export answers before its own end" % (name, data.get("running"),
                                                                          data.get("finished"), walked))
    report = arm["progress"] or {}
    if report.get("finished") is not True or report.get("ok") is not True:
        problems.append("%s: the bake never landed a product: %s" % (name, fold(str(report.get("problem")))))
        return problems
    for key, wanted in (("frames", walked), ("frame_first", 1), ("frame_last", walked), ("frame_total", walked)):
        if report.get(key) != wanted:
            problems.append("%s: the progress reading reports %s=%r, while the walk runs %d frames from the seed"
                            " at frame 0" % (name, key, report.get(key), walked))
    if report.get("per_frame") is not True or report.get("monotone") is not True:
        problems.append("%s: the progress reading reports per_frame=%r monotone=%r: every frame of the walk is"
                        " reported once, in order" % (name, report.get("per_frame"), report.get("monotone")))
    return problems


class TheSliceHoldsOnThreeFixturesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_the_baked_key_collapses_back_to_the_export_preview_on_every_fixture(self):
        problems = []
        for case in CASES:
            problems += slice_problems(self.read["cases"][case["name"]])
        self.assertEqual(problems, [], "\n".join(problems))
        for case in CASES:
            arm = self.read["cases"][case["name"]]
            widest = max(gap(arm["preview"][bone], arm["baked"][bone]) or 0.0 for bone in arm["baked"])
            print("[T088] %s: frame=%d window=%d..%d bones=%d widest gap=%.9g preview=%s baked=%s"
                  % (case["name"], case["frame"], case["first"], case["last"], len(arm["baked"]), widest,
                     digest_of(arm["preview"])[:16], digest_of(arm["baked"])[:16]))

    def test_the_product_imports_back_into_a_session_and_plays(self):
        problems = []
        for case in CASES:
            problems += import_problems(self.read["cases"][case["name"]])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T088] imported and read: %s"
              % json.dumps({case["name"]: {"bones": len(self.read["cases"][case["name"]]["baked"]),
                                           "open": (self.read["cases"][case["name"]]["readback"]["baked"] or {})
                                           .get("open")} for case in CASES}, ensure_ascii=False))

    def test_the_export_answers_at_once_and_reports_every_frame_it_walks(self):
        problems = []
        for case in CASES:
            problems += progress_problems(self.read["cases"][case["name"]])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T088] one flight per bake: %s"
              % json.dumps({case["name"]: {key: (self.read["cases"][case["name"]]["progress"] or {}).get(key)
                                            for key in ("frames", "frame_first", "frame_last", "frame_total")}
                            for case in CASES}, ensure_ascii=False))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """Counter-proof: moving one side alone must turn the criterion red and name that side."""

    def doctored(self, change):
        read = copy.deepcopy(the_read())
        change(read)
        return read

    def test_a_bake_that_kept_the_animation_pose_is_red_and_names_the_bake_side(self):
        case = CASES[0]
        arm = self.doctored(lambda read: None)["cases"][case["name"]]
        arm["baked"] = copy.deepcopy(arm["source"])
        problems = slice_problems(arm)
        self.assertTrue(problems, "the bake side kept the animation pose and the criterion stayed green")
        self.assertIn("the bake side", " ".join(problems))
        print("[T088] counter-proof (the bake kept the animation pose): %s" % problems[0][:220])

    def test_a_preview_that_kept_the_animation_pose_is_red_and_names_the_preview_side(self):
        case = CASES[0]
        arm = self.doctored(lambda read: None)["cases"][case["name"]]
        arm["preview"] = copy.deepcopy(arm["source"])
        problems = slice_problems(arm)
        self.assertTrue(problems, "the preview side kept the animation pose and the criterion stayed green")
        self.assertIn("the export preview side", " ".join(problems))
        print("[T088] counter-proof (the preview kept the animation pose): %s" % problems[0][:220])

    def test_a_product_that_does_not_import_is_red(self):
        case = CASES[0]
        arm = self.doctored(lambda read: None)["cases"][case["name"]]
        arm["readback"]["baked"]["open"] = False
        arm["readback"]["baked"]["problem"] = "the product is not a motion this session can open"
        problems = slice_problems(arm)
        self.assertTrue(problems, "a product that could not be imported was accepted")
        self.assertIn("open", " ".join(problems))
        print("[T088] counter-proof (a product that does not import): %s" % problems[0][:220])

    def test_a_progress_that_skips_a_frame_is_red(self):
        case = CASES[0]
        arm = self.doctored(lambda read: None)["cases"][case["name"]]
        arm["progress"]["per_frame"] = False
        problems = progress_problems(arm)
        self.assertTrue(problems, "a progress that skips a frame was accepted")
        self.assertIn("per_frame", " ".join(problems))
        print("[T088] counter-proof (a progress that skips a frame): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
