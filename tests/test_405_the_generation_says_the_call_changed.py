#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代次住在层里之后，一次调用前后比一比仍然答得出"这一次改动了会话"。

一支器械 exe（tests/test_405_the_generation_says_the_call_changed.cpp）拿产品自己的会话与算子调用口，
报两行：一次只读的调用（代次不该动）与一次 new_project（代次该动）。每行两个来源：口在调用两头读到的
那个号，与器械自己直接问会话拿到的号 —— 两个都得动，才算"这一次改动了会话"。

反证从判据这一侧伪造：把换人那一行的后一个号改成前一个（读数说"没变"），同一条判决必须红并点名那个号。

判不了什么：代次不是任何一条 Python 读数的格（它只在口的事件与会话的接口上），所以这一条要一支器械；
换人之后那个号从几开始不重要 —— 判决只问"前后不同"，不问它连不连续。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402
import swap_support  # noqa: E402
import tmp_root  # noqa: E402
from swap_support import fold, ran, run_plan  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "project_generation_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is project_generation_test, declared in"
             " src/registration/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t405-the-generation-says-the-call-changed")

MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "content-rich.vmd")
READING = "a-reading"
SWAP = "new-project"


def the_call_changed_problems(reading_row, swap_row):
    """一次只读的调用不动这个号，一次换人的调用动它（两个来源各判一次）。"""
    problems = []
    if reading_row is None or swap_row is None:
        return ["the instrument reported no %s / %s row (it reported %r)"
                % (READING, SWAP, [row.get("name") for row in (reading_row, swap_row) if row])]
    if reading_row["generation_before"] != reading_row["generation_after"]:
        problems.append("a call that only read the session moved the generation the door read (%d -> %d): this"
                        " number says 'the session was changed', and reading it is not a change"
                        % (reading_row["generation_before"], reading_row["generation_after"]))
    if reading_row["session_before"] != reading_row["session_after"]:
        problems.append("a call that only read the session moved the generation the session itself reads (%d -> %d)"
                        % (reading_row["session_before"], reading_row["session_after"]))
    if swap_row["generation_before"] == swap_row["generation_after"]:
        problems.append("comparing the generation across the call that swapped the project says the session was NOT"
                        " changed (%d -> %d): this call changed the session, and the two ends of the call have to say"
                        " so" % (swap_row["generation_before"], swap_row["generation_after"]))
    if swap_row["session_before"] == swap_row["session_after"]:
        problems.append("the session itself reads the same generation before and after the call that swapped the"
                        " project (%d -> %d): one operator call has to be able to tell that this call changed it"
                        % (swap_row["session_before"], swap_row["session_after"]))
    if swap_row.get("project_after") != "-":
        problems.append("the call the instrument reported as the swap left the project path at %r: the premise is a"
                        " new project, which has no path" % (swap_row.get("project_after"),))
    return problems


class TheGenerationSaysTheCallChanged(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.project = os.path.join(TMP, "the-project.json")
        if os.path.isfile(cls.project):
            os.remove(cls.project)
        maker, made = run_plan(MMDM, [
            {"call": "add_model", "params": {"path": MODEL}, "say": "add_model"},
            {"call": "open_motion", "params": {"path": MOTION}, "say": "open_motion"},
            {"call": "save_project", "params": {"path": cls.project}, "say": "save_project"},
        ], name="t405-make.json")
        if maker.returncode != 0:
            raise AssertionError("the run that writes the project failed (rc=%d): %s"
                                 % (maker.returncode, fold(maker.stderr or maker.stdout)))
        for tag in ("add_model", "open_motion", "save_project"):
            ran(made, tag)
        cls.reading = instrument.read(UNIT, cwd=ROOT, args=("--project", cls.project), hint=UNIT_HINT)
        cls.rows = {row["name"]: row for row in cls.reading.projects()}

    def test_1_the_two_rows_are_there(self):
        self.assertEqual(self.reading.stderr, "",
                         "the instrument wrote to stderr: %s" % (fold(self.reading.stderr),))
        self.assertEqual(sorted(self.rows), sorted((READING, SWAP)),
                         "the instrument reported the rows %r, not %r"
                         % (sorted(self.rows), sorted((READING, SWAP))))

    def test_2_comparing_the_generation_across_a_call_still_says_it_changed(self):
        problems = the_call_changed_problems(self.rows.get(READING), self.rows.get(SWAP))
        for name in (READING, SWAP):
            row = self.rows.get(name) or {}
            print("[T405] %s: door %s -> %s, the session itself %s -> %s, project after %r"
                  % (name, row.get("generation_before"), row.get("generation_after"),
                     row.get("session_before"), row.get("session_after"), row.get("project_after")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_a_swap_whose_two_ends_read_the_same_number_turns_it_red(self):
        reading_row = dict(self.rows[READING])
        swap_row = dict(self.rows[SWAP])
        self.assertEqual(the_call_changed_problems(reading_row, swap_row), [],
                         "the control arm is red to begin with: this comparison spins on nothing")
        forged = dict(swap_row)
        forged["generation_after"] = forged["generation_before"]
        forged["session_after"] = forged["session_before"]
        problems = the_call_changed_problems(reading_row, forged)
        self.assertTrue(problems, "a swap whose two ends read the same generation is judged as fine")
        self.assertIn("generation", "\n".join(problems),
                      "the criterion went red without naming the generation: %r" % (problems,))
        forged_reading = dict(reading_row)
        forged_reading["generation_after"] = forged_reading["generation_before"] + 1
        problems = the_call_changed_problems(forged_reading, swap_row)
        self.assertTrue(problems, "a read that moved the generation is judged as fine")
        self.assertIn("only read", "\n".join(problems),
                      "the criterion went red without naming the call that only read: %r" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
