#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：物理只碰宿主骨。

这一条判什么：

一、两模型、其中一个没有刚体的工程上，探针每一帧的"碰到的骨数"等于带刚体那个模型的**宿主骨数**（挂着
   刚体的那几根骨，去重），而不再是它的全部骨数。宿主骨数由产品自己的读数算出：刚体行每一条都报它挂在哪根
   骨上（rigid_bodies[].bone），去重就是索引。前提也来自产品：同一份模型单独跑一遍，它的骨行数就是它的骨数，
   而宿主骨数必须严格小于它，否则这一格读不出"只碰宿主"与"碰全部"的区别。
二、跳过的模型数是 1（那份没有刚体的模型）。
三、写回那一格（每一行最后那一格 physics_driven）只在宿主骨上为真：非宿主骨与那份没有刚体的模型的骨，
   每一帧都是 0；同一条口径不变，这一条把它按名读出来。
四、反证（产品级注入 $MMDM_PHYSICS_ALL_BONES=1，产品自己打一行 TEST INJECTION）：索引退回"每个模型的每根骨"，
   前两条必红（碰到的骨数变成全部骨行、跳过的模型变成 0），且注入臂与干净臂的帧字节（刚体行与骨行）逐位相同。

不判什么：不判索引构建本身的那一次装配成本（没有判据）；不判快照（本票不动它，票 318 单独判它仍覆盖全部骨）；
不判"被跳过的模型确实没有刚体"之外的物理正确性（那是 06 之前的装配判据）；不读源码文本，不取钟。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

from physics_invariants_support import run_cli  # noqa: E402

TMP = tmp_root.tmp_dir("t317-physics-touches-the-hosts")

#: 带两份刚体的那一份（骨 4 根，刚体挂在其中 2 根上）与一份没有刚体的模型（骨 5 根）。
HOLDS_BODIES = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
NO_BODIES = os.path.join(ROOT, "assets", "fixtures", "append-keys.pmx")

FRAMES = 4
SUBSTEPS = 2
NO_PREROLL = "0,0"
ALL_BONES_ENV = "MMDM_PHYSICS_ALL_BONES"
#: 探针每一行骨的最后那一格：这一帧物理有没有写回它。
WRITE_BACK_CELL = 7


def probe(name, argv, env=None):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", *argv, "--output", path, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def two_models(name, env=None):
    return probe(name, ["--model", HOLDS_BODIES, "--model2", NO_BODIES, "--frames", str(FRAMES),
                        "--substeps", str(SUBSTEPS), "--preroll", NO_PREROLL], env)


def one_model():
    return probe("one-model", ["--model", HOLDS_BODIES, "--frames", str(FRAMES),
                               "--substeps", str(SUBSTEPS), "--preroll", NO_PREROLL])


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s: physics_probe failed (rc=%d):\n%s\n%s"
                             % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s: physics_probe wrote no --output document:\n%s" % (where, proc.stdout))


def frames_of(data, where):
    frames = (data or {}).get("frames")
    if not isinstance(frames, list) or not frames:
        raise AssertionError("%s: the reading carries no frames section (it reads %r)" % (where, frames))
    return frames


def host_bones_of(data):
    """这一份读数里挂着刚体的那几根骨（去重）：刚体行自己报它挂在哪根骨上。"""
    return sorted({body["bone"] for body in (data or {}).get("rigid_bodies") or []
                   if body.get("model") == 0 and body.get("bone", -1) >= 0})


def bone_count_of_the_model_with_bodies(one):
    rows = frames_of(one, "the single-model arm")[0].get("bones")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("the single-model arm reads no bone rows (%r): the bone count this criterion compares"
                             " against would be a number this module made up" % (rows,))
    return len(rows)


def cell(frame, name, where, frame_index):
    if name not in frame:
        raise AssertionError("%s: frame %d carries no %r cell (it reads %r)"
                             % (where, frame_index, name, frame))
    return frame[name]


def host_problems(data, one, where):
    """一、二：碰到的骨数是宿主骨数，跳过的是那 1 份。"""
    problems = []
    hosts = host_bones_of(data)
    bones = bone_count_of_the_model_with_bodies(one)
    if not hosts:
        problems.append("%s: the rigid body rows name no host bone, so the count below would be about nothing" % where)
        return problems
    if len(hosts) >= bones:
        problems.append("%s: the model that holds the rigid bodies has %d bone(s) and %d of them carry a rigid body:"
                        " this project cannot tell 'physics touched only its host bones' from 'physics touched every"
                        " bone'" % (where, bones, len(hosts)))
    for at, frame in enumerate(frames_of(data, where)):
        touched = cell(frame, "bones_touched", where, at)
        if touched != len(hosts):
            problems.append("%s: frame %d reads bones_touched=%r, expected %d (the bones of the model that holds the"
                            " rigid bodies that carry one of those bodies: the host bones): got %r"
                            % (where, at, touched, len(hosts), touched))
        skipped = cell(frame, "models_skipped", where, at)
        if skipped != 1:
            problems.append("%s: frame %d reads models_skipped=%r, expected 1 (one of the two models declares no"
                            " rigid body): got %r" % (where, at, skipped, skipped))
    return problems


def writeback_problems(data, one, where):
    """三：写回那一格只在宿主骨上为真。"""
    problems = []
    hosts = set(host_bones_of(data))
    bones = bone_count_of_the_model_with_bodies(one)
    driven = 0
    for at, frame in enumerate(frames_of(data, where)):
        rows = frame.get("bones") or []
        if len(rows) <= bones:
            problems.append("%s: frame %d carries %d bone row(s) and the model with the rigid bodies alone has %d:"
                            " the model without a rigid body is not in this document, so its rows cannot be judged"
                            % (where, at, len(rows), bones))
            continue
        for index, row in enumerate(rows):
            if not row[WRITE_BACK_CELL]:
                continue
            driven += 1
            if index >= bones:
                problems.append("%s: frame %d row %d (a bone of the model that declares no rigid body) says physics"
                                " wrote it back" % (where, at, index))
            elif index not in hosts:
                problems.append("%s: frame %d bone %d says physics wrote it back and carries no rigid body: only the"
                                " host bones can be written back" % (where, at, index))
    if driven == 0:
        problems.append("%s: no row of any frame says physics wrote anything back: the three cells above are about a"
                        " pass that did nothing" % where)
    return problems


def frame_bytes(data, where):
    return [(frame.get("frame"), frame.get("bodies"), frame.get("bones")) for frame in frames_of(data, where)]


class ThePhysicsTouchesOnlyItsHostBones(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.one_proc, cls.one = one_model()
        cls.two_proc, cls.two = two_models("two-models")
        for tag, proc, data in (("single-model", cls.one_proc, cls.one), ("two-model", cls.two_proc, cls.two)):
            premise(proc, data, tag)

    def test_the_touched_bones_are_the_host_bones(self):
        problems = host_problems(self.two, self.one, "the two-model run")
        problems += writeback_problems(self.two, self.one, "the two-model run")
        self.assertEqual(problems, [], "\n".join(problems))
        hosts = host_bones_of(self.two)
        print("[T317] A: bones_touched=%r models_skipped=%r (host bones %r of %d bone(s), %d row(s) over both"
              " models)" % (frames_of(self.two, "A")[0].get("bones_touched"),
                            frames_of(self.two, "A")[0].get("models_skipped"), hosts,
                            bone_count_of_the_model_with_bodies(self.one),
                            len(frames_of(self.two, "A")[0].get("bones") or [])))


class TheAllBonesIndexIsRed(unittest.TestCase):
    """四、反证：索引退回"每个模型的每根骨"，前两条必红，帧字节一格不动。"""

    @classmethod
    def setUpClass(cls):
        cls.one_proc, cls.one = one_model()
        cls.free_proc, cls.free = two_models("free")
        cls.injected_proc, cls.injected = two_models("all-bones", env={ALL_BONES_ENV: "1"})
        premise(cls.one_proc, cls.one, "single-model arm")
        premise(cls.free_proc, cls.free, "the arm without the injection")
        premise(cls.injected_proc, cls.injected, "the injected arm")

    def test_the_injected_run_turns_the_first_two_items_red(self):
        problems = host_problems(self.injected, self.one, "the injected run")
        self.assertTrue(problems, "the injected run rolled the index back to every bone and the criterion stayed"
                                  " green:\n%s" % (self.injected_proc.stdout,))
        joined = "\n".join(problems)
        self.assertIn("bones_touched", joined, "the red does not name the first cell it is about:\n%s" % joined)
        self.assertIn("models_skipped", joined, "the red does not name the second cell it is about:\n%s" % joined)
        self.assertIn("expected", joined, "the red does not name what was expected:\n%s" % joined)
        hosts = host_bones_of(self.free)
        rows = len(frames_of(self.free, "free")[0]["bones"])
        print("[T317] B: injected -> bones_touched=%r models_skipped=%r (clean: %d and 1); the red names: %s"
              % (frames_of(self.injected, "B")[0].get("bones_touched"),
                 frames_of(self.injected, "B")[0].get("models_skipped"), len(hosts), problems[0][:240]))
        self.assertLess(len(hosts), rows)

    def test_the_injection_moves_no_frame_byte(self):
        self.assertEqual(frame_bytes(self.free, "free"), frame_bytes(self.injected, "injected"),
                         "the injected run's frames carry other rigid body / bone bytes than the clean arm's:"
                         " rolling the index back must not change what the frames say")
        frames = frames_of(self.free, "free")
        print("[T317] C: %d frame(s) of %d rigid body row(s) and %d bone row(s) each, byte for byte the same in the"
              " two arms" % (len(frames), len(frames[0].get("bodies") or []), len(frames[0].get("bones") or [])))

    def test_the_injection_says_out_loud_that_it_is_one(self):
        text = self.injected_proc.stdout or ""
        self.assertIn(ALL_BONES_ENV, text, "the injected run does not name the switch it was given:\n%s" % text)
        self.assertIn("[WARN]", text, "the injected run prints no warning line at all:\n%s" % text)
        self.assertIn("TEST INJECTION", text,
                      "the warning does not say it is a test injection (a reading that cannot tell an injected run"
                      " from a real one is not a reading):\n%s" % text)
        self.assertNotIn("TEST INJECTION", self.free_proc.stdout or "",
                         "the clean arm claims a test injection: %r" % (self.free_proc.stdout,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
