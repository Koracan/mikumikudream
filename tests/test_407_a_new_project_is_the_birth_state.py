#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新建项目之后，会话逐格回到它出生时的样子，而"看的方式"一格都不动。

一台没有界面层的宿主，一趟脚本：
一、出生：读一次 state —— 这就是这台宿主上"刚启动"的那份工程。
二、把它挪开：装一份模型与动作、选中一根骨、写一个键、存一份工程（路径与保存点）、把物理开起来、
    把预览换成实时、把视图附着上。
三、new_project。之后同一条读数再读一次，逐格判：
   - 会话那一半（物理、档位与档位来源、渲染设备、预览、撤销深度与游标、选择、帧、工程路径、脏不脏、
     模型那几格）与出生时逐格相同 —— 新建项目走的就是程序启动那一条路。
   - 看的方式那一半（视图附着）与新建之前相同 —— 它是这台机器的偏好，不随项目走。
四、同一条路再看一次换人：附着之后打开一份工程，附着仍然在（换项目不翻这一格）。
五、反证从判据这一侧伪造：把新建后读数里的几格换成新建前的，同一条比较必须变红并点出那几格。

判不了什么：面板、叠加层与四个显示开关没有无窗口读数（它们在窗口那一侧才读得到），新建项目那条路
一格都不写它们，所以它们由结构保证 —— 伪造不出反证的那一条不留判据。键选择也没有无窗口读数，它住在
层里、换人时随层一起走掉（test_404 的话同样适用）。工程的三个注记只在打开工程的答案里出现，新建之后
没有读数能读到它们，同样由结构保证。档位名"新建前打开的那一个不许出现在新建后的任何一格"由 test_403
判，这里不复制第二条。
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
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "content-rich.vmd")
TMP = tmp_root.tmp_dir("t407-a-new-project-is-the-birth-state")
PROJECT = os.path.join(TMP, "the-project.json")
THE_PROJECT = PROJECT
#: 新建之前打开的那个档位：物理开关把它开起来就是它（test_403 判它不出现在新建后的任何一格）。
OPENED_PROFILE = "stable"
#: 这一格数的是"这份状态算过几次"，不是工程里的任何一格：换一份缓存它从头数。
COMPUTATION_COUNTER = "changes"
#: 看的方式：不随项目走，所以它与"新建之前"比，不与出生比。
WAY_OF_LOOKING = ("view_attached",)


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def cells_of(said, tag):
    return ran(said, tag)["data"]


def birth_problems(label, birth, after, before):
    """新建之后的读数是不是"出生那一份"：逐格比，看的方式那一格与新建之前比 -> [问题]。"""
    problems = []
    for cell in sorted(set(birth) | set(after)):
        if cell == COMPUTATION_COUNTER:
            continue
        if cell in WAY_OF_LOOKING:
            if after.get(cell) != before.get(cell):
                problems.append("%s: the way-of-looking cell %r reads %r after the new project and %r before it:"
                                " a way of looking is this machine's preference, so it does not move across a"
                                " project" % (label, cell, after.get(cell), before.get(cell)))
            continue
        if cell not in birth:
            problems.append("%s: the state after the new project carries the cell %r (%r) and the project at birth"
                            " has no such cell: a new project is the project the program starts on, cell by cell"
                            % (label, cell, after.get(cell)))
            continue
        if after.get(cell) != birth.get(cell):
            problems.append("%s: the state cell %r reads %r after the new project and %r at birth: a new project"
                            " is the project the program starts on, cell by cell"
                            % (label, cell, after.get(cell), birth.get(cell)))
    return problems


def strings_in(reading, where=""):
    out = []
    if isinstance(reading, dict):
        for key in sorted(reading):
            out.extend(strings_in(reading[key], (where + "." + key) if where else key))
    elif isinstance(reading, list):
        for item in reading:
            out.extend(strings_in(item, where))
    elif isinstance(reading, str):
        out.append((where, reading))
    return out


def profile_trace_problems(label, reading, name):
    """新建之后这一份读数里不许再出现那个档位名 -> [问题]（点名是哪一格还带着它）。"""
    found = [(cell, value) for cell, value in strings_in(reading) if name in value]
    if not found:
        return []
    return ["%s: the profile %r that was open before the new project is still carried by %r: a new project derives"
            " its run mode from the host's shape, so nothing of the previous one survives it"
            % (label, name, found)]


class ANewProjectIsTheBirthState(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        project = work("the-project.json")
        assert project == PROJECT, project
        cls.proc, cls.said = run_plan(MMDM, [
            {"call": "state", "say": "birth"},
            {"call": "add_model", "params": {"path": MODEL}, "say": "a_model"},
            {"call": "open_motion", "params": {"path": MOTION}, "say": "a_motion"},
            {"call": "select_bone", "params": {"index": 1}, "say": "a_bone"},
            {"call": "keypose", "params": {"bone": "None", "frame": 1}, "say": "a_key"},
            {"call": "save_project", "params": {"path": project}, "say": "a_save"},
            {"call": "switch_physics", "params": {"on": "on"}, "say": "a_physics"},
            {"call": "set_preview", "params": {"name": "real-time"}, "say": "a_preview"},
            {"call": "attach_view", "say": "a_attach"},
            #   这一段计划整段是一条脚本作用域：要"新建之前已经有撤销史"这个前提成立，就在这里按名推一次检查点。
            {"call": "push_checkpoint", "say": "a_step"},
            {"call": "state", "say": "before"},
            {"call": "new_project", "say": "a_new"},
            {"call": "state", "say": "after"},
            {"call": "open_project", "params": {"path": project}, "say": "b_open"},
            {"call": "state", "say": "after_an_open"},
        ], name="t407-birth.json")

    def test_1_the_premise_is_a_project_moved_away_from_its_birth(self):
        if self.proc.returncode != 0:
            self.fail("the run that drives the new project did not finish (rc=%d): %s"
                      % (self.proc.returncode, fold(self.proc.stderr or self.proc.stdout)))
        for tag in ("birth", "a_model", "a_motion", "a_bone", "a_key", "a_save", "a_physics", "a_preview",
                    "a_attach", "before", "a_new", "after", "b_open", "after_an_open"):
            ran(self.said, tag)
        birth = cells_of(self.said, "birth")
        before = cells_of(self.said, "before")
        print("[T407] at birth: %s"
              % json.dumps({cell: birth.get(cell) for cell in ("has_model", "undo_depth", "profile", "preview",
                                                               "physics", "render_device", "project_path",
                                                               "view_attached", "dirty")}, sort_keys=True))
        print("[T407] before the new project: %s"
              % json.dumps({cell: before.get(cell) for cell in ("has_model", "undo_depth", "profile", "preview",
                                                                "physics", "render_device", "project_path",
                                                                "view_attached", "dirty")}, sort_keys=True))
        self.assertFalse(birth.get("has_model"), "the project at birth carries a model already: %r" % (birth,))
        self.assertEqual(birth.get("undo_depth"), 0, "the project at birth has an undo stack: %r" % (birth,))
        self.assertTrue(before.get("has_model"), "the run never loaded a model, so nothing was moved away: %r"
                        % (before,))
        self.assertGreater(before.get("undo_depth") or 0, 0,
                           "the run never wrote an undo step, so the undo depth cannot judge a reset: %r" % (before,))
        self.assertEqual(before.get("project_path"), THE_PROJECT,
                         "the run saved the project to %r and the state answers %r"
                         % (THE_PROJECT, before.get("project_path")))
        self.assertEqual(before.get("profile"), OPENED_PROFILE,
                         "the run turned physics on and the profile cell answers %r" % (before.get("profile"),))
        self.assertIs(before.get("view_attached"), True,
                      "the run attached the view and the state answers view_attached=%r"
                      % (before.get("view_attached"),))

    def test_2_the_state_after_the_new_project_is_the_state_at_birth(self):
        after = cells_of(self.said, "after")
        print("[T407] after the new project: %s"
              % json.dumps({cell: after.get(cell) for cell in ("has_model", "undo_depth", "profile", "preview",
                                                               "physics", "render_device", "project_path",
                                                               "view_attached", "dirty")}, sort_keys=True))
        problems = birth_problems("the new project", cells_of(self.said, "birth"), after,
                                  cells_of(self.said, "before"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_a_way_of_looking_does_not_move_across_a_project(self):
        after = cells_of(self.said, "after")
        self.assertIs(after.get("view_attached"), True,
                      "the view was attached before the new project and the state answers view_attached=%r after it"
                      % (after.get("view_attached"),))
        after_an_open = cells_of(self.said, "after_an_open")
        self.assertIs(after_an_open.get("view_attached"), True,
                      "the view was attached before an opened project and the state answers view_attached=%r after"
                      " it: the view attachment is this machine's preference, not the project's cell"
                      % (after_an_open.get("view_attached"),))
        self.assertTrue(after_an_open.get("has_model"),
                        "the opened project carries no model, so this arm judges nothing: %r" % (after_an_open,))

    def test_4_the_profile_that_was_open_before_the_new_project_is_in_no_cell(self):
        problems = profile_trace_problems("the new project", cells_of(self.said, "after"), OPENED_PROFILE)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_5_a_cell_that_stayed_at_the_old_project_turns_it_red(self):
        birth = cells_of(self.said, "birth")
        before = cells_of(self.said, "before")
        after = cells_of(self.said, "after")
        self.assertEqual(birth_problems("the control arm", birth, after, before), [],
                         "the control arm is red to begin with: this comparison spins on nothing")
        #   渲染设备在这一台宿主上出生与新建之后都是 cpu（离屏那一形），伪造它一格都动不了；窗口那一形由
        #   test_403 判。这里只用"新建前后真的不同"的那几格做反证。
        for cell in ("undo_depth", "project_path", "profile", "preview", "physics", "selected_bone"):
            forged = dict(after)
            forged[cell] = before[cell]
            problems = birth_problems("the new project", birth, forged, before)
            print("[T407] a reading whose %r cell stayed at the old project: %s" % (cell, " | ".join(problems)))
            self.assertTrue(problems, "the cell %r staying at the old project is judged as fine" % (cell,))
            self.assertIn(cell, "\n".join(problems),
                          "the criterion went red without naming the %r cell: %r" % (cell, problems))
        forged = dict(after)
        forged["view_attached"] = False
        problems = birth_problems("the new project", birth, forged, before)
        self.assertTrue(problems, "a new project that dropped the view attachment is judged as fine")
        self.assertIn("view_attached", "\n".join(problems), problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
