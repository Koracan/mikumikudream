#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""见证：同一次状态上，整趟求值与物理写回之后那一趟走出来的两格 digest 相等。

那条内部算子（physics_fast_path_probe）在**同一次状态**上（同一份输入、同一份编辑数据、同一帧，
物理刚刚走过一拍）走两臂：

  - 快臂：只走物理写回之后那一趟（求值器常驻的那份状态，不再采样动作、不再跑 FK）；
  - 整趟臂：整趟求值（重新采样动作、重新跑 FK、再走物理写回之后那一趟）。

这条判据判的东西只有一件：这两臂走出来的两格 digest 相等。算子自己报不相等时它就红，并且红的那句
话点名是哪一格 digest 不等。

它另外判两件与"这一条对用户不可见"同形的事：这条算子不进用户面的入口清单（mmdm --help 的清单里没
有它），但它在帮助文本里（mmdm --help physics_fast_path_probe 印得出它），注册表也把它记成 internal。

它不读 src/ 下的任何文本：它跑的是产品自己的 exe，读的是产品自己打出来的那几行。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#   Two states, because they carry different physics: the first one has a body that keeps falling (the beat
#   moves the bones), the second one has bodies that only rotate (the write-back captures the local the FK
#   pass produced, and a fast path that captures another one drifts away from the whole trip).
STATES = (("deform-after-physics", "30"), ("chain-mode2-hang", "20"))
FRAME = "30"
OPERATOR = "physics_fast_path_probe"
EXE_HINT = ("build first (or set MMDM_BUILD): the target is mmdm.exe, declared in the build of this"
            " repository")

DIGESTS = re.compile(r"whole=([0-9a-f]{64}) fast=([0-9a-f]{64}) equal=(yes|no)")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def fold(text, limit=2000):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def answer_problems(text):
    """The scope of this criterion: the two digests the witness answered for one state are equal.

    The answer has to name both digests (two sha256 values) and the operator's own verdict; when the two
    are not the same value the criterion says which one differs.
    """
    found = DIGESTS.search(text or "")
    if found is None:
        return ["the witness named no pair of digests: %s" % fold(text)]
    whole, fast, equal = found.groups()
    problems = []
    if not HEX64.match(whole) or not HEX64.match(fast):
        problems.append("the witness answered something that is not a sha256 value (%r / %r)" % (whole, fast))
    if whole != fast:
        problems.append("the two arms of the witness are not equal on that state: the whole evaluation's digest"
                        " is %s and the trip after the physics write-back's digest is %s (the fast arm's digest"
                        " differs from the whole evaluation's digest)" % (whole, fast))
    if equal != "yes":
        problems.append("the witness itself says equal=%s: the two digests it answered are %s and %s"
                        % (equal, whole, fast))
    return problems


class TheTwoArmsOfOneStateAgreeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for name, frame in STATES:
            model = os.path.join(FIXTURES, "%s.pmx" % name)
            motion = os.path.join(FIXTURES, "%s.vmd" % name)
            proc = run_mmdm(OPERATOR, "--model", model, "--motion", motion, "--frame", frame)
            cls.runs[name] = (proc, text_of(proc))

    def test_the_witness_ran_and_answered(self):
        self.assertTrue(os.path.isfile(MMDM), "%s was not built (%s)" % (MMDM, EXE_HINT))
        for name, (_proc, text) in self.runs.items():
            with self.subTest(state=name):
                self.assertNotIn("[FAIL]", text, text)

    def test_the_two_digests_of_that_one_state_are_equal(self):
        for name, (proc, text) in self.runs.items():
            with self.subTest(state=name):
                self.assertEqual(proc.returncode, 0,
                                 "the witness did not conclude (rc=%d):\n%s" % (proc.returncode, text))
                problems = answer_problems(text)
                self.assertEqual(problems, [], " | ".join(problems))

    def test_the_answer_names_both_digests(self):
        for name, (_proc, text) in self.runs.items():
            with self.subTest(state=name):
                found = DIGESTS.search(text)
                self.assertIsNotNone(found, "the answer names no pair of digests:\n%s" % text)
                whole, fast, _equal = found.groups()
                self.assertRegex(whole, HEX64, "the whole trip's digest is not a sha256 value: %r" % whole)
                self.assertRegex(fast, HEX64, "the fast arm's digest is not a sha256 value: %r" % fast)

    def test_a_witness_that_answered_two_different_digests_turns_this_criterion_red(self):
        text = self.runs[STATES[0][0]][1]
        control = answer_problems(text)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        found = DIGESTS.search(text)
        self.assertIsNotNone(found, "the answer names no pair of digests:\n%s" % text)
        _whole, fast, _equal = found.groups()
        moved = text.replace(fast, "0" * 64, 1).replace("equal=yes", "equal=no", 1)
        self.assertNotEqual(moved, text, "the answer does not carry the pair of digests this criterion reads")
        problems = answer_problems(moved)
        self.assertTrue(problems, "an answer whose two digests differ is still judged as fine => this criterion"
                                  " spins on nothing")
        self.assertIn("differs", " ".join(problems))
        self.assertIn("equal=no", " ".join(problems))

    def test_a_witness_that_answered_no_digest_turns_this_criterion_red(self):
        problems = answer_problems("[OK] %s: nothing to compare" % OPERATOR)
        self.assertTrue(problems, "an answer with no digest at all is still judged as fine => this criterion spins"
                              " on nothing")
        self.assertIn("no pair of digests", " ".join(problems))


class TheWitnessIsInternalButInTheHelpTextTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help = run_mmdm("--help")
        cls.entry_help = run_mmdm("--help", OPERATOR)
        cls.api = run_mmdm("--api-json")

    def test_the_user_facing_list_of_entries_does_not_name_it(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        self.assertNotIn(OPERATOR, self.help.stdout,
                         "the witness is in the user-facing list of entries: it is an internal instrument, so it"
                         " must not take the user's attention:\n%s" % text_of(self.help))

    def test_the_help_text_of_the_entry_names_it(self):
        self.assertEqual(self.entry_help.returncode, 0, text_of(self.entry_help))
        self.assertIn(OPERATOR, self.entry_help.stdout,
                      "the help text of that entry does not name it:\n%s" % text_of(self.entry_help))
        self.assertIn("usage:", self.entry_help.stdout, text_of(self.entry_help))
        for param in ("--model", "--motion", "--frame"):
            self.assertIn(param, self.entry_help.stdout,
                          "the help text of that entry does not carry %s:\n%s" % (param, text_of(self.entry_help)))

    def test_the_registry_calls_it_internal(self):
        self.assertEqual(self.api.returncode, 0, text_of(self.api))
        rows = json.loads(self.api.stdout).get("operators") or []
        found = [row for row in rows if row.get("name") == OPERATOR]
        self.assertEqual(len(found), 1, "the registry does not carry that entry exactly once: %s"
                         % [row.get("name") for row in rows])
        self.assertFalse(found[0].get("visible"),
                         "the registry calls that entry visible: it is an internal instrument:\n%s" % found[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
