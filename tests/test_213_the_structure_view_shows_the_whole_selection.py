#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里那块结构视图自己画出来的样子（哪几行被标成选中、当前行另带哪一格、
#   一级缩进多少像素），一步都离不开真窗口。
"""结构视图把整组选中都画成选中，主选中另带一格，三级缩进压到 6 像素一级。

一扇窗口走完整串：装载样机与动作 -> 一根骨都没选中时的读数 -> 点一根（单值那一臂）-> 加选两根凑成三根
（跨两个表示枠组）-> 移掉一根 -> 点模型行把集合清空。每一臂都读两块产品自报的格子：结构视图读数
（画成选中的行数 / 那几行的身份 / 主选中那一格落在哪一行 / 一级缩进与每一行真的退了多少像素）与会话状态
那份机读答案（selected_bone 是主选中，selected_bones 是整组）。

期望值来自票面写下的两件事（整组都看得见、一级缩进是旧缺省的 1/4 到 1/3，即 5..7 像素）与会话自己的
另一格（整组的大小、主选中是谁）；行模型那一份读数给出三级的层级，用来判"每一行退的像素是层级的整数倍"。
判不了的：Qt 到底用哪种颜色画选中（那是像素，见视口与截图那几条），这里读的是控件自己的 selection 状态；
鼠标真的点在那一行上（无头那一路没有把鼠标交给结构视图的缝），这里走的是行身份那一条入口。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t213-structure-whole-selection")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")

#: 票面写下的那一格：一级缩进是旧缺省 20 像素的四分之一到三分之一。
INDENTATION_LOW = 5
INDENTATION_HIGH = 7

MARK = "T213 "
TAG = re.compile(r"^" + MARK + r"(?P<tag>[a-z]+) (?P<json>\{.*\})$")

SCRIPT = r'''
import json
import mmdm

MODEL = @MODEL@
MOTION = @MOTION@

VIEW_CELLS = ("rows", "selected_rows", "selected_row_identities", "selected_identities",
              "selected_identity", "main_mark_rows", "main_mark_identity", "indentation",
              "row_indents", "session_selected_identity", "selection_matches_the_session")


def named(name, **params):
    return mmdm.invoke_operator(name, **params)["data"]


def view():
    cells = named("structure_view")
    return {key: cells.get(key) for key in VIEW_CELLS}


def state():
    cells = named("state")
    return {"selected_bone": cells.get("selected_bone"), "selected_bones": cells.get("selected_bones")}


def row(identity, mode=None):
    params = {"row": identity}
    if mode is not None:
        params["mode"] = mode
    try:
        return bool(mmdm.invoke_operator("structure_row", **params).get("ok"))
    except BaseException:
        return False


def say(tag, **cells):
    print("T213 " + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


named("open_model", path=MODEL)
named("open_motion", path=MOTION)
rows = named("row_model").get("rows") or []
say("levels", rows=[{"identity": entry.get("identity"), "kind": entry.get("kind"),
                     "level": entry.get("level")} for entry in rows])
say("opened", view=view(), state=state())
row("bone:2")
say("single", view=view(), state=state())
row("bone:1", "add")
row("bone:4", "add")
say("group", view=view(), state=state())
row("bone:1", "remove")
say("removed", view=view(), state=state())
row("model:0")
say("cleared", view=view(), state=state())
'''


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_window():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "whole-selection.py")
    body = SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM",
                 "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_WINDOW_PANE_STEP"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


_RUN = {}


def the_run():
    if "window" not in _RUN:
        _RUN["window"] = the_window()
    return _RUN["window"]


def readings(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out[match.group("tag")] = json.loads(match.group("json"))
    return out


def arm(proc, tag):
    found = readings(proc).get(tag)
    if found is None:
        raise AssertionError("the script printed no %r arm: %s" % (tag, fold(text_of(proc))))
    return found


def rows_of(proc):
    """行模型自己那一份读数：每一行的身份、种类与层级（三级缩进拿它的层级当尺子）。"""
    return arm(proc, "levels").get("rows") or []


def drawn(reading):
    """控件自己报的那几格：画成选中的行、主选中那一格落在哪、一级缩进与每一行真的退了多少像素。"""
    indents = {}
    for entry in reading.get("row_indents") or []:
        indents[str(entry.get("identity"))] = entry.get("indent")
    return {
        "selected_rows": reading.get("selected_rows"),
        "selected": [str(identity) for identity in (reading.get("selected_row_identities") or [])],
        "session": [str(identity) for identity in (reading.get("selected_identities") or [])],
        "current": reading.get("selected_identity"),
        "mark_rows": reading.get("main_mark_rows"),
        "mark": reading.get("main_mark_identity"),
        "indentation": reading.get("indentation"),
        "indents": indents,
    }


def main_row(session):
    bone = session.get("selected_bone")
    if bone is None:
        return None
    return "bone:%d" % int(bone) if int(bone) >= 0 else "model:0"


def set_problems(reading, session):
    """画成选中的那几行 == 会话那一格身份数组：行数、身份集合两样都要对上。"""
    shown = drawn(reading)
    held = session.get("selected_bones")
    if held is None:
        return ["the session's own answer carries no selected_bones cell at all: %r" % (session,)]
    problems = []
    if shown["selected_rows"] != len(held):
        problems.append("the widget draws %r row(s) as selected while the session holds %d bone(s) in its own set"
                        % (shown["selected_rows"], len(held)))
    if len(shown["selected"]) != len(held):
        problems.append("the widget names %d row(s) as drawn-selected while the session holds %d bone(s): %r"
                        % (len(shown["selected"]), len(held), shown["selected"]))
    if sorted(shown["selected"]) != sorted(shown["session"]):
        problems.append("the rows the widget draws as selected are not the identities the session's set names:"
                        " drawn=%r session=%r" % (shown["selected"], shown["session"]))
    return problems


def mark_problems(reading, session):
    """主选中那一格：整组里恰好一行带着它，那一行就是会话的主选中、也是控件的当前行。"""
    shown = drawn(reading)
    held = session.get("selected_bones") or []
    problems = []
    if not held:
        if shown["mark_rows"] != 0:
            problems.append("the session holds no bone and %r row(s) still carry the main-selection mark: %r"
                            % (shown["mark_rows"], shown["mark"]))
        return problems
    if shown["mark_rows"] != 1:
        problems.append("%r row(s) carry the main-selection mark while one row is the main selection: %r"
                        % (shown["mark_rows"], shown["mark"]))
    wanted = main_row(session)
    if shown["mark"] != wanted:
        problems.append("the main-selection mark sits on %r while the session's main selection is %r"
                        % (shown["mark"], wanted))
    if shown["current"] != shown["mark"]:
        problems.append("the marked row %r is not the widget's current row %r"
                        % (shown["mark"], shown["current"]))
    if shown["mark"] not in shown["selected"]:
        problems.append("the marked row %r is not one of the rows drawn as selected: %r"
                        % (shown["mark"], shown["selected"]))
    return problems


def indent_problems(reading, rows):
    """一级缩进 5..7 像素：同一层级的行退得一样多，每深一层正好多一格，模型行在最左。"""
    shown = drawn(reading)
    indentation = shown["indentation"]
    problems = []
    if not isinstance(indentation, int) or not INDENTATION_LOW <= indentation <= INDENTATION_HIGH:
        problems.append("the widget reports %r pixel(s) of indentation per level while this tree is three levels"
                        " deep and one level is %d..%d pixel(s)"
                        % (indentation, INDENTATION_LOW, INDENTATION_HIGH))
        return problems
    by_level = {}
    for entry in rows:
        level = entry.get("level")
        identity = str(entry.get("identity"))
        if not isinstance(level, int):
            problems.append("the row model's row %r carries no level: %r" % (identity, entry))
            continue
        indent = shown["indents"].get(identity)
        if indent is None:
            problems.append("the structure view's reading names no indent for the row %r: %r"
                            % (identity, shown["indents"]))
            continue
        if indent < 0:
            problems.append("the row %r is on screen (this arm folds nothing) and the reading measured no indent"
                            " for it: %r" % (identity, indent))
            continue
        if level in by_level and by_level[level] != indent:
            problems.append("two rows at level %d sit at %d and %d pixel(s) of indent while one level is %d"
                            " pixel(s): %r" % (level, by_level[level], indent, indentation, shown["indents"]))
            continue
        by_level.setdefault(level, indent)
    for level in (0, 1, 2):
        if level not in by_level:
            problems.append("this model has no row at level %d, so the three levels cannot be compared: %r"
                            % (level, sorted(by_level)))
    levels = sorted(by_level)
    for lower, higher in zip(levels, levels[1:]):
        if by_level[higher] - by_level[lower] != (higher - lower) * indentation:
            problems.append("level %d and level %d are %d pixel(s) apart while one level is %d pixel(s): %r"
                            % (lower, higher, by_level[higher] - by_level[lower], indentation, shown["indents"]))
    if levels:
        measured = [indent for indent in shown["indents"].values() if indent >= 0]
        if measured and by_level[levels[0]] != min(measured):
            problems.append("the top of the tree sits at %d pixel(s) while a deeper row sits at %d: %r"
                            % (by_level[levels[0]], min(measured), shown["indents"]))
    return problems

class TheWholeSelectionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    def test_three_bones_in_two_groups_are_three_rows_drawn_as_selected(self):
        arm_cells = arm(self.proc, "group")
        self.assertEqual(len(arm_cells["state"].get("selected_bones") or []), 3,
                         "this arm is about a group of three bones and the session holds %r: %r"
                         % (arm_cells["state"].get("selected_bones"), arm_cells["state"]))
        self.assertEqual(set_problems(arm_cells["view"], arm_cells["state"]), [],
                         "the whole group is not what the structure view draws as selected: %r"
                         % (arm_cells["view"],))
        self.assertEqual(sorted(drawn(arm_cells["view"])["selected"]), ["bone:1", "bone:2", "bone:4"],
                         "the three rows the session holds are not the three rows the widget draws: %r"
                         % (arm_cells["view"],))

    def test_the_main_selection_is_the_current_row_and_carries_its_own_cell(self):
        arm_cells = arm(self.proc, "group")
        self.assertEqual(mark_problems(arm_cells["view"], arm_cells["state"]), [],
                         "the main selection is not the one row that carries its own mark: %r"
                         % (arm_cells["view"],))
        self.assertEqual(drawn(arm_cells["view"])["mark"], "bone:4",
                         "the last bone of the set is not the row the mark sits on: %r" % (arm_cells["view"],))

    def test_one_bone_alone_is_both_selected_and_the_main_one(self):
        arm_cells = arm(self.proc, "single")
        self.assertEqual(len(arm_cells["state"].get("selected_bones") or []), 1,
                         "this arm is about one bone and the session holds %r: %r"
                         % (arm_cells["state"].get("selected_bones"), arm_cells["state"]))
        self.assertEqual(set_problems(arm_cells["view"], arm_cells["state"]), [], "%r" % (arm_cells["view"],))
        self.assertEqual(mark_problems(arm_cells["view"], arm_cells["state"]), [], "%r" % (arm_cells["view"],))
        shown = drawn(arm_cells["view"])
        self.assertEqual([shown["selected_rows"], shown["selected"], shown["mark"], shown["current"]],
                         [1, ["bone:2"], "bone:2", "bone:2"],
                         "one bone alone is not one selected row that is also the current row: %r"
                         % (arm_cells["view"],))

    def test_a_bone_taken_out_of_the_set_stops_being_drawn_as_selected(self):
        arm_cells = arm(self.proc, "removed")
        self.assertEqual(sorted(drawn(arm_cells["view"])["selected"]), ["bone:2", "bone:4"],
                         "taking one bone out of the set left other rows drawn as selected: %r"
                         % (arm_cells["view"],))
        self.assertEqual(set_problems(arm_cells["view"], arm_cells["state"]), [], "%r" % (arm_cells["view"],))
        self.assertEqual(mark_problems(arm_cells["view"], arm_cells["state"]), [], "%r" % (arm_cells["view"],))

    def test_an_empty_set_draws_no_row_as_selected(self):
        for tag in ("opened", "cleared"):
            arm_cells = arm(self.proc, tag)
            self.assertEqual(arm_cells["state"].get("selected_bones") or [], [],
                             "this arm is about an empty set and the session holds %r: %r"
                             % (arm_cells["state"].get("selected_bones"), arm_cells["state"]))
            self.assertEqual(set_problems(arm_cells["view"], arm_cells["state"]), [],
                             "an empty set still shows rows drawn as selected (%r): %r"
                             % (tag, arm_cells["view"]))
            self.assertEqual(mark_problems(arm_cells["view"], arm_cells["state"]), [],
                             "an empty set still carries a main-selection mark (%r): %r"
                             % (tag, arm_cells["view"]))
            self.assertEqual(drawn(arm_cells["view"])["selected"], [],
                             "an empty set still names rows as drawn-selected (%r): %r"
                             % (tag, arm_cells["view"]))

    def test_one_level_of_the_three_level_tree_is_a_quarter_to_a_third_of_the_old_default(self):
        arm_cells = arm(self.proc, "opened")
        self.assertEqual(indent_problems(arm_cells["view"], rows_of(self.proc)), [],
                         "the three levels are not laid out one indentation per level: %r"
                         % (arm_cells["view"],))
        shown = drawn(arm_cells["view"])
        measured = [indent for indent in shown["indents"].values() if indent >= 0]
        self.assertEqual(shown["indents"].get("model:0"), min(measured),
                         "the model row is the top of the tree and is not the leftmost row of it: %r"
                         % (shown["indents"],))


class TheJudgementItselfTest(unittest.TestCase):
    """每一条判据的反证：把同一份判断喂给它自己的坏读数，红要红在它点名的那一句上。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.group = arm(cls.proc, "group")
        cls.opened = arm(cls.proc, "opened")
        cls.rows = rows_of(cls.proc)

    def doctored(self, arm_cells, **cells):
        view = dict(arm_cells["view"])
        view.update(cells)
        return view

    def test_a_set_larger_than_the_rows_drawn_is_named(self):
        doctored = self.doctored(self.group, selected_row_identities=["bone:1", "bone:2"])
        told = set_problems(doctored, self.group["state"])
        self.assertTrue(told, "two rows drawn for a set of three bones stayed green: %r" % (doctored,))
        self.assertTrue(any("draws 2 row(s)" in line or "names 2 row(s)" in line for line in told),
                        "the red does not name how many rows were drawn: %r" % (told,))

    def test_a_row_drawn_that_the_session_does_not_hold_is_named(self):
        doctored = self.doctored(self.group, selected_row_identities=["bone:1", "bone:2", "bone:3"],
                                 selected_rows=3)
        told = set_problems(doctored, self.group["state"])
        self.assertTrue(told, "a row outside the session's set stayed green: %r" % (doctored,))
        self.assertTrue(any("not the identities" in line for line in told),
                        "the red does not name the identity mismatch: %r" % (told,))

    def test_a_second_row_carrying_the_main_mark_is_named(self):
        doctored = self.doctored(self.group, main_mark_rows=2)
        told = mark_problems(doctored, self.group["state"])
        self.assertTrue(told, "two rows carrying the main-selection mark stayed green: %r" % (doctored,))
        self.assertTrue(any("carry the main-selection mark" in line for line in told),
                        "the red does not name the mark count: %r" % (told,))

    def test_a_mark_on_another_row_than_the_main_selection_is_named(self):
        doctored = self.doctored(self.group, main_mark_identity="bone:1")
        told = mark_problems(doctored, self.group["state"])
        self.assertTrue(told, "the mark moved off the main selection and stayed green: %r" % (doctored,))
        self.assertTrue(any("sits on 'bone:1'" in line for line in told),
                        "the red does not name where the mark sits: %r" % (told,))

    def test_a_mark_on_a_row_outside_the_set_is_named(self):
        doctored = self.doctored(self.group, main_mark_identity="model:0")
        told = mark_problems(doctored, self.group["state"])
        self.assertTrue(told, "the mark left the set and stayed green: %r" % (doctored,))

    def test_the_old_twenty_pixel_indentation_is_named(self):
        indents = dict((entry.get("identity"), entry.get("level") * 20)
                       for entry in self.rows)
        doctored = self.doctored(self.opened, indentation=20,
                                 row_indents=[{"identity": identity, "indent": indent}
                                              for identity, indent in sorted(indents.items())])
        told = indent_problems(doctored, self.rows)
        self.assertTrue(told, "one level of 20 pixel stayed green: %r" % (doctored,))
        self.assertTrue(any("pixel(s) of indentation per level" in line for line in told),
                        "the red does not name the indentation: %r" % (told,))

    def test_a_row_that_does_not_sit_at_its_level_is_named(self):
        indents = dict((entry.get("identity"), entry.get("level") * 6)
                       for entry in self.rows)
        bone = [entry for entry in self.rows if entry.get("kind") == "bone"][0]
        indents[str(bone.get("identity"))] = 3
        doctored = self.doctored(self.opened, indentation=6,
                                 row_indents=[{"identity": identity, "indent": indent}
                                              for identity, indent in sorted(indents.items())])
        told = indent_problems(doctored, self.rows)
        self.assertTrue(told, "a bone row half a level short stayed green: %r" % (doctored,))
        self.assertTrue(any("at level 2" in line for line in told),
                        "the red does not name the level the rows disagree on: %r" % (told,))

    def test_a_row_the_reading_measured_nowhere_is_named(self):
        indents = dict((entry.get("identity"), entry.get("level") * 6)
                       for entry in self.rows)
        bone = [entry for entry in self.rows if entry.get("kind") == "bone"][0]
        indents.pop(str(bone.get("identity")))
        doctored = self.doctored(self.opened, indentation=6,
                                 row_indents=[{"identity": identity, "indent": indent}
                                              for identity, indent in sorted(indents.items())])
        told = indent_problems(doctored, self.rows)
        self.assertTrue(told, "a row with no indent at all stayed green: %r" % (doctored,))

    def test_an_empty_set_with_one_row_drawn_is_named(self):
        doctored = self.doctored(self.opened, selected_rows=1, selected_row_identities=["model:0"])
        told = set_problems(doctored, self.opened["state"])
        self.assertTrue(told, "an empty set with one row drawn stayed green: %r" % (doctored,))

    def test_an_empty_set_with_a_main_mark_is_named(self):
        doctored = self.doctored(self.opened, main_mark_rows=1, main_mark_identity="model:0")
        told = mark_problems(doctored, self.opened["state"])
        self.assertTrue(told, "an empty set with a main-selection mark stayed green: %r" % (doctored,))

    def test_a_reading_without_the_cells_at_all_is_named(self):
        bare = {"rows": 0, "selected_identities": [], "selected_identity": ""}
        told = set_problems(bare, self.group["state"])
        self.assertTrue(told, "a reading that carries no drawn-selection cell at all stayed green: %r" % (bare,))
        told = indent_problems(bare, self.rows)
        self.assertTrue(told, "a reading that carries no indentation at all stayed green: %r" % (bare,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
