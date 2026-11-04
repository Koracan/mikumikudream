#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换人之后，每一格读数说的都是新那一份工程，没有一格还答着旧那一份。

一台没有界面层的宿主，两次启动：
一、造两份工程：甲带一份模型、一条动作与一个键（保存点因此落在 1 上），乙是另一份模型、没有键。
二、先打开甲：让装配真的交出过一张画面（viewport_batch 那条摘要），读 state / row_model / appearance。
   再打开乙：这是换人。之后同三条读数再读一次，逐格判：
   - state：项目路径、模型名、帧、选择、脏不脏，全是乙的（甲站的那一帧、甲选中的那根骨、甲的保存点一个都不剩）。
   - row_model：行表是乙的骨架（行数与甲不同）。
   - appearance：手里那一张画面不再是甲装出来的那一批字节（甲那一份缓存跟着它的层走了）。
三、反证从判据这一侧伪造：把乙那一份读数里的一格换成甲的、把行表换回甲的，同一条比较必须变红并点出那一格。

判不了什么：键选择与播放这两格在无界面层的宿主上没有读数（它们在窗口那一侧才读得到），
它们的项目作用域由结构保证 —— 那两格住在层里，换人时随层一起走掉。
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

import swap_support  # noqa: E402
import tmp_root  # noqa: E402
from swap_support import fold, ran, run_plan  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
A_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
A_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
B_MODEL = os.path.join(FIXTURES, "append-chain.pmx")
B_MOTION = os.path.join(FIXTURES, "append-chain.vmd")
TMP = tmp_root.tmp_dir("t404-the-cells-that-go-with-the-project")

#: 甲里选中的那根骨，以及甲换过去之后站的那一帧（两条都与乙不同）。
A_BONE = 1
A_FRAME = 2


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def cells_of(said, tag):
    return ran(said, tag)["data"]


def the_new_project_problems(a_state, b_state, a_rows, b_rows, a_look, b_look):
    """换人之后那三条读数：有几格还答着甲，就点几格。

    只点"这一份工程的身份"那几格：它们在甲与乙上各不相同，于是"还是甲的值"就是一件说得清的事；
    两边碰巧相同的数（脏不脏、撤销深度）各自另有正的判法，不放进这张名单。
    """
    problems = []
    named = (("project_path", B_PROJECT), ("model_name", B_MODEL_NAME), ("model_path", B_MODEL_PATH))
    for cell, wanted in named:
        if b_state.get(cell) != wanted:
            problems.append("the state cell %r reads %r after the swap and the project that is open now answers %r:"
                            " the old project's value may not be answered any more"
                            % (cell, b_state.get(cell), wanted))
    for cell in ("frame", "selected_bone", "model_reference", "motion_path"):
        if b_state.get(cell) == a_state.get(cell):
            problems.append("the state cell %r still reads %r after the swap: that is the old project's value"
                            % (cell, b_state.get(cell)))
    if b_state.get("selected_bone") != -1 or list(b_state.get("selected_bones") or []):
        problems.append("the selection after the swap reads selected_bone=%r selected_bones=%r: the old project's"
                        " selection must not survive it (expected -1 and [])"
                        % (b_state.get("selected_bone"), b_state.get("selected_bones")))
    if b_state.get("dirty") is not False:
        problems.append("the state cell 'dirty' reads %r after the swap: the new project was saved, so its own save"
                        " point is its own edit version" % (b_state.get("dirty"),))
    if b_rows == a_rows:
        problems.append("the row model after the swap is the row model of the old project (%d row(s)): the table is"
                        " rebuilt from the project that is open now" % (len(b_rows.get("rows") or ()),))
    old_batch = a_look.get("upload_batch_sha256")
    if not old_batch:
        problems.append("the premise is not there: before the swap the appearance reading answered no batch at all"
                        " (%r)" % (a_look,))
    elif b_look.get("upload_batch_sha256") == old_batch:
        problems.append("the appearance reading after the swap still answers the picture the old project assembled"
                        " (%s): that picture went with the old layer, so it may not be answered any more"
                        % (old_batch,))
    return problems


A_PROJECT = None
B_PROJECT = None
B_MODEL_NAME = None
B_MODEL_PATH = os.path.abspath(B_MODEL)


class AfterASwapTheReadingsAreTheNewProject(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global A_PROJECT, B_PROJECT, B_MODEL_NAME
        A_PROJECT = work("the-first-project.json")
        B_PROJECT = work("the-second-project.json")
        maker, made = run_plan(MMDM, [
            {"call": "add_model", "params": {"path": A_MODEL}, "say": "a_model"},
            {"call": "open_motion", "params": {"path": A_MOTION}, "say": "a_motion"},
            {"call": "set_frame", "params": {"frame": 1}, "say": "a_frame"},
            {"call": "select_bone", "params": {"index": A_BONE}, "say": "a_bone"},
            {"call": "keypose", "params": {"bone": "None", "frame": 1}, "say": "a_key"},
            {"call": "save_project", "params": {"path": A_PROJECT}, "say": "a_save"},
            {"call": "new_project", "say": "a_new"},
            {"call": "add_model", "params": {"path": B_MODEL}, "say": "b_model"},
            {"call": "open_motion", "params": {"path": B_MOTION}, "say": "b_motion"},
            {"call": "save_project", "params": {"path": B_PROJECT}, "say": "b_save"},
            {"call": "state", "say": "b_state"},
        ], name="t404-make.json")
        if maker.returncode != 0:
            raise AssertionError("the run that writes the two projects failed (rc=%d): %s"
                                 % (maker.returncode, fold(maker.stderr or maker.stdout)))
        for tag in ("a_model", "a_motion", "a_frame", "a_bone", "a_key", "a_save", "a_new",
                    "b_model", "b_motion", "b_save"):
            ran(made, tag)
        B_MODEL_NAME = cells_of(made, "b_state")["model_name"]

        cls.proc, cls.said = run_plan(MMDM, [
            {"call": "open_project", "params": {"path": A_PROJECT}, "say": "open_a"},
            {"call": "digest", "params": {"scope": "viewport_batch", "frame": None, "start_frame": None,
                                          "preview": None}, "say": "digest_a"},
            {"call": "appearance", "say": "look_a"},
            {"call": "row_model", "say": "rows_a"},
            {"call": "set_frame", "params": {"frame": A_FRAME}, "say": "a_stands_on_a_frame"},
            {"call": "select_bone", "params": {"index": A_BONE}, "say": "a_selects_a_bone"},
            {"call": "state", "say": "state_a"},
            {"call": "open_project", "params": {"path": B_PROJECT}, "say": "open_b"},
            {"call": "appearance", "say": "look_b"},
            {"call": "row_model", "say": "rows_b"},
            {"call": "state", "say": "state_b"},
        ], name="t404-swap.json")

    def test_1_the_premise_is_the_old_project_really_open(self):
        if self.proc.returncode != 0:
            self.fail("the run that drives the swap did not finish (rc=%d): %s"
                      % (self.proc.returncode, fold(self.proc.stderr or self.proc.stdout)))
        for tag in ("open_a", "digest_a", "look_a", "rows_a", "a_stands_on_a_frame", "a_selects_a_bone", "state_a",
                    "open_b", "rows_b", "state_b"):
            ran(self.said, tag)
        before = cells_of(self.said, "state_a")
        self.assertEqual(before.get("project_path"), A_PROJECT,
                         "the session stands on %r and the run opened %r" % (before.get("project_path"), A_PROJECT))
        self.assertEqual(before.get("frame"), A_FRAME, "the old project stands on frame %r, the run asked for %d"
                         % (before.get("frame"), A_FRAME))
        self.assertEqual(before.get("selected_bone"), A_BONE, "the old project's selection reads %r, the run selected"
                         " bone %d" % (before.get("selected_bone"), A_BONE))
        self.assertTrue(cells_of(self.said, "look_a").get("upload_batch_sha256"),
                        "the old project assembled no picture at all, so the 'the old picture is not answered' arm"
                        " has nothing to judge")

    def test_2_every_reading_after_the_swap_is_the_new_project(self):
        problems = the_new_project_problems(cells_of(self.said, "state_a"), cells_of(self.said, "state_b"),
                                            cells_of(self.said, "rows_a"), cells_of(self.said, "rows_b"),
                                            cells_of(self.said, "look_a"),
                                            self.said.get("look_b", {}).get("data") or {})
        print("[T404] before the swap: %s"
              % json.dumps({cell: cells_of(self.said, "state_a").get(cell)
                            for cell in ("project_path", "model_name", "frame", "selected_bone", "dirty")},
                           ensure_ascii=False, sort_keys=True))
        print("[T404] after the swap : %s"
              % json.dumps({cell: cells_of(self.said, "state_b").get(cell)
                            for cell in ("project_path", "model_name", "frame", "selected_bone", "dirty")},
                           ensure_ascii=False, sort_keys=True))
        print("[T404] rows before %d, after %d; the old batch %r, the reading after the swap answers %r"
              % (len(cells_of(self.said, "rows_a").get("rows") or ()),
                 len(cells_of(self.said, "rows_b").get("rows") or ()),
                 cells_of(self.said, "look_a").get("upload_batch_sha256"),
                 (self.said.get("look_b", {}).get("data") or {}).get("upload_batch_sha256")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_a_cell_that_still_answers_the_old_project_turns_it_red(self):
        a_state = cells_of(self.said, "state_a")
        b_state = cells_of(self.said, "state_b")
        a_rows = cells_of(self.said, "rows_a")
        b_rows = cells_of(self.said, "rows_b")
        a_look = cells_of(self.said, "look_a")
        b_look = self.said.get("look_b", {}).get("data") or {}
        self.assertEqual(the_new_project_problems(a_state, b_state, a_rows, b_rows, a_look, b_look), [],
                         "the control arm is red to begin with: this comparison spins on nothing")
        forged_state = dict(b_state)
        forged_state["frame"] = a_state["frame"]
        problems = the_new_project_problems(a_state, forged_state, a_rows, b_rows, a_look, b_look)
        self.assertTrue(problems, "a cell still answering the old project is judged as fine")
        self.assertIn("frame", "\n".join(problems),
                      "the criterion went red without naming the cell that still answers the old project: %r"
                      % (problems,))
        forged_look = dict(b_look)
        forged_look["upload_batch_sha256"] = a_look["upload_batch_sha256"]
        problems = the_new_project_problems(a_state, b_state, a_rows, b_rows, a_look, forged_look)
        self.assertTrue(problems, "the old project's picture answered after the swap is judged as fine")
        self.assertIn("appearance", "\n".join(problems),
                      "the criterion went red without naming the picture that still answers the old project: %r"
                      % (problems,))
        problems = the_new_project_problems(a_state, b_state, b_rows, b_rows, a_look, b_look)
        self.assertTrue(problems, "the old row model answered after the swap is judged as fine")
        self.assertIn("row model", "\n".join(problems),
                      "the criterion went red without naming the table that still answers the old project: %r"
                      % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
