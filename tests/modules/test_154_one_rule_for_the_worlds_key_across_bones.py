#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给根骨写键与给任意一根非根骨写键，走世界失效的同一条规则。

同一个夹具、同一帧、同一份动作，只换键落在哪根骨上：世界读得到的骨（刚体挂在它上面）写一条键，世界就按它的键
重建一次；两根骨各一个臂，重建次数相等。第三臂给一根世界够不到的骨写同样的键，世界一次也不重建——规则是世界的
键，不是"写了一条键"。比的是世界构建次数，不是姿态。
"""
import copy
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes                                # noqa: E402
import tmp_root                                     # noqa: E402
from control_port_support import run_code           # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t154-one-rule-for-the-world-s-key")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "append-physics-host.pmx")
MARK = "[T154] "
FRAME = 0
WRITTEN_AT = [0.75, 0.0, 0.0]
#: 这个夹具里世界读得到的两根骨与世界够不到的那一根，由下面的断言对着资产的字节核过。
ROOT_BONE = "root"
NON_ROOT_BONE = "host"
OUT_OF_REACH_BONE = "move_child"

ARM = """
import json

import mmdm

MODEL = __MODEL__
BONE = __BONE__


def call(_operator, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(_operator, **params).get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


out = {"new": call("new_project"), "add": call("add_model", path=MODEL),
       "physics": call("switch_physics", on=True), "row": call("select_row", row="model:0")}
out["first"] = call("set_frame", frame=__FRAME__)
out["before"] = call("world_diagnostics")
out["write"] = call("motion_set_key", name=BONE, frame=__FRAME__, translation=__AT__)
out["after_read"] = call("set_frame", frame=__FRAME__)
out["after"] = call("world_diagnostics")
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

VALUES = {"__FRAME__": FRAME, "__AT__": WRITTEN_AT}


def a_script(bone, **values):
    body = ARM.replace("__MARK__", repr(MARK))
    for name, value in VALUES.items():
        body = body.replace(name, repr(value))
    body = body.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(bone))
    for name, value in values.items():
        body = body.replace("__%s__" % name, repr(value))
    return body


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def run_arm(bone, label):
    host = PortOnAHostWithNoWindow(label=label)
    try:
        answer = run_code(host.port, a_script(bone))
        if answer.get("status") != "ok":
            raise AssertionError("the arm on bone %r did not run: %s" % (bone, fold(json.dumps(answer))))
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                return json.loads(line[len(MARK):])
        raise AssertionError("the arm on bone %r printed no reading: %s" % (bone, fold(json.dumps(answer))))
    finally:
        host.close()


def the_fixture():
    """资产自己说的那三根骨：父索引为负一的根、刚体挂在上面的非根，与世界够不到的那一根。"""
    parsed = fixture_bytes.pmx(fixture_bytes.read_bytes(MODEL))
    bones = dict((bone["name"], bone) for bone in parsed["bones"])
    hosting = set(bone["bone"] for bone in parsed["rigid_bodies"] if bone["bone"] >= 0)
    parents = dict((number, bone["parent"]) for number, bone in enumerate(parsed["bones"]))
    read = set()
    for index in hosting:
        walk = index
        while 0 <= walk < len(parsed["bones"]):
            read.add(walk)
            walk = parents[walk]
    problems = []
    if ROOT_BONE not in bones or bones[ROOT_BONE]["parent"] >= 0:
        problems.append("%r is not a root bone of %s" % (ROOT_BONE, os.path.basename(MODEL)))
    if NON_ROOT_BONE not in bones or bones[NON_ROOT_BONE]["parent"] < 0:
        problems.append("%r is not a non-root bone of %s" % (NON_ROOT_BONE, os.path.basename(MODEL)))
    if bones.get(NON_ROOT_BONE, {}).get("index", -1) not in hosting:
        problems.append("no rigid body of %s sits on %r, so the world does not read it"
                        % (os.path.basename(MODEL), NON_ROOT_BONE))
    if bones.get(OUT_OF_REACH_BONE, {}).get("index", -2) in read:
        problems.append("%r is a bone the world reads: a key on it is not out of its reach" % OUT_OF_REACH_BONE)
    if problems:
        raise AssertionError("; ".join(problems))
    return {"root": bones[ROOT_BONE]["index"], "non_root": bones[NON_ROOT_BONE]["index"],
            "out_of_reach": bones[OUT_OF_REACH_BONE]["index"], "reads": len(read)}


def the_arm():
    the_fixture()
    arm = {"written_at": list(WRITTEN_AT), "frame": FRAME}
    arm["root"] = run_arm(ROOT_BONE, "t154-the-root-bone-arm")
    arm["non_root"] = run_arm(NON_ROOT_BONE, "t154-a-non-root-bone-arm")
    arm["out_of_reach"] = run_arm(OUT_OF_REACH_BONE, "t154-a-bone-the-world-cannot-reach-arm")
    return arm


_ARM = {}


def the_read():
    if "arm" not in _ARM:
        _ARM["arm"] = the_arm()
    return _ARM["arm"]


def refused(reading, *keys):
    held = reading
    for key in keys:
        if not isinstance(held, dict) or key not in held:
            return "%s is missing" % ".".join(keys)
        held = held[key]
    if isinstance(held, dict) and held.get("ok") is False:
        return "%s refused: %s" % (".".join(keys), held.get("error") or held.get("text"))
    return None


def rebuilds(arm, side):
    reading = arm[side]
    before = (reading.get("before") or {}).get("data") or {}
    after = (reading.get("after") or {}).get("data") or {}
    return after.get("world_builds", 0) - before.get("world_builds", 0)


def one_rule_problems(arm):
    problems = []
    for side in ("root", "non_root", "out_of_reach"):
        for key in ("new", "add", "physics", "row", "first"):
            if refused(arm[side], key):
                problems.append("the %s arm: %s" % (side, refused(arm[side], key)))
        written = arm[side].get("write") or {}
        if written.get("ok") is not True:
            problems.append("the %s arm could not write a key at all: %s"
                            % (side, written.get("error") or written.get("text")))
        elif (written.get("data") or {}).get("translation") != list(WRITTEN_AT):
            problems.append("the %s arm wrote %r where this arm writes %r"
                            % (side, (written.get("data") or {}).get("translation"), WRITTEN_AT))
        if refused(arm[side], "after_read"):
            problems.append("the %s arm: %s" % (side, refused(arm[side], "after_read")))
    if problems:
        return problems
    root = rebuilds(arm, "root")
    non_root = rebuilds(arm, "non_root")
    out_of_reach = rebuilds(arm, "out_of_reach")
    if root <= 0:
        problems.append("a key on the root bone %r left the world standing (%d rebuild(s)): the world does not read"
                        " where the model stands" % (ROOT_BONE, root))
    if non_root <= 0:
        problems.append("a key on the bone %r, which a rigid body sits on, left the world standing (%d rebuild(s)):"
                        " a key the world reads does not invalidate it" % (NON_ROOT_BONE, non_root))
    if root != non_root:
        problems.append("a key on the root bone rebuilt the world %d time(s) and the same key on %r rebuilt it %d"
                        " time(s): the two bones do not follow one rule"
                        % (root, NON_ROOT_BONE, non_root))
    if out_of_reach != 0:
        problems.append("a key on %r, a bone the world cannot reach, rebuilt the world %d time(s): a write the world"
                        " does not read is invalidating it" % (OUT_OF_REACH_BONE, out_of_reach))
    return problems


class OneRuleForTheWorldsKeyAcrossBonesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_read()

    def test_a_root_bone_and_a_non_root_bone_invalidate_the_world_alike(self):
        problems = one_rule_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "the same key %r at frame %d on %r rebuilt the world %d time(s), on %r %d time(s) and on %r, a"
              " bone the world cannot reach, %d time(s)"
              % (WRITTEN_AT, FRAME, ROOT_BONE, rebuilds(self.arm, "root"), NON_ROOT_BONE,
                 rebuilds(self.arm, "non_root"), OUT_OF_REACH_BONE, rebuilds(self.arm, "out_of_reach")))

    def test_the_fixture_carries_the_three_bones_this_criterion_names(self):
        fixture = the_fixture()
        self.assertIn(NON_ROOT_BONE, (ROOT_BONE, NON_ROOT_BONE, OUT_OF_REACH_BONE))
        print(MARK + "%s: root %r is bone %d, %r is bone %d with a rigid body on it, %r is bone %d and no body of this"
              " model reaches it; the world reads %d bone(s)"
              % (os.path.basename(MODEL), ROOT_BONE, fixture["root"], NON_ROOT_BONE, fixture["non_root"],
                 OUT_OF_REACH_BONE, fixture["out_of_reach"], fixture["reads"]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数：两根骨的重建次数不等、或者够不到的那一根也重建了，这两条都要红。"""

    def setUp(self):
        self.arm = copy.deepcopy(the_read())
        self.assertEqual(one_rule_problems(self.arm), [], "the control arm is not green")

    def test_two_bones_that_invalidate_differently_are_red(self):
        self.arm["non_root"]["after"]["data"]["world_builds"] += 1
        problems = one_rule_problems(self.arm)
        self.assertTrue(problems, "两根骨按两条规则失效，这条被接受了")
        self.assertIn("one rule", " ".join(problems))
        print(MARK + "counter-proof (two rules): %s" % problems[0][:220])

    def test_a_write_the_world_does_not_read_that_invalidated_it_is_red(self):
        self.arm["out_of_reach"]["after"]["data"]["world_builds"] = \
            self.arm["out_of_reach"]["before"]["data"]["world_builds"] + 1
        problems = one_rule_problems(self.arm)
        self.assertTrue(problems, "世界里没人读的一条键也让它重建，这条被接受了")
        self.assertIn("cannot reach", " ".join(problems))
        print(MARK + "counter-proof (a write the world does not read): %s" % problems[0][:220])

    def test_a_root_bone_that_left_the_world_standing_is_red(self):
        self.arm["root"]["after"]["data"]["world_builds"] = self.arm["root"]["before"]["data"]["world_builds"]
        problems = one_rule_problems(self.arm)
        self.assertTrue(problems, "根骨写键之后世界还站着，这条被接受了")
        self.assertIn("the world does not read where the model stands", " ".join(problems))
        print(MARK + "counter-proof (the world stood still): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
