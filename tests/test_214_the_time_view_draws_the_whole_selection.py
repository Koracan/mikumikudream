#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里时间视图那个格子自己画出来的样子（哪几行被标成选中、主选中那一行另
#   带哪一格），一步都离不开真窗口。
"""时间视图把整组选中都画成选中，主选中那一行另带一格，行集合与行序不动。

一扇窗口走完整串：装载样机与动作 -> 一根骨都没选中时的读数 -> 点一根（单值那一臂）-> 加选两根凑成三根
（跨两个表示枠组）-> 行过滤切到"看全部行"（格子上的行一下子多出一大截，画成选中的仍是那三行）->
切到"看有键的行" -> 切回默认档 -> 移掉一根 -> 点模型行把集合清空。每一臂都读产品自报的两块格子：时间视图
读数（画成选中的行数 / 那几行的身份 / 主选中那一格落在哪一行 / 格子这一档持有的行）与会话状态那份机读答案
（selected_bone 是主选中，selected_bones 是整组）。

期望值来自会话自己的那一格（整组是哪几根，按名字给）与行模型那一份读数（名字到身份的那条对应），不是把
时间视图读数抄一遍；"屏上的"那一份由产品自己报出来的行身份数组算，于是"集合里有一根不在这一档里"时这一
条判的是交集，不是集合大小。判不了的：Qt 到底用哪种颜色画选中（那是像素，见截图与视口那几条），这里读的是
控件自己那一格标记；鼠标真的点在哪一行上判不了（无头那一路没有把鼠标交给格子的缝），这里走的是行身份那一条
入口。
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

from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t214-time-whole-selection")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")

#: 三根骨落在两个表示枠组里，其中一根没有键：于是"有键的"那一档里它只能靠"被选中"进来。
TARGETS = ("bone:2", "bone:4", "bone:5")

MARK = "T214 "
TAG = re.compile(r"^" + MARK + r"(?P<tag>[a-z]+) (?P<json>\{.*\})$")

SCRIPT = r'''
import json
import mmdm

MODEL = @MODEL@
MOTION = @MOTION@

VIEW_CELLS = ("rows", "filter", "rows_on_screen", "identities", "selected_rows",
              "selected_row_identities", "selected_identities", "selected_row",
              "main_mark_rows", "main_mark_identity")


def named(name, **params):
    return mmdm.invoke_operator(name, **params)["data"]


def view():
    cells = named("time_view")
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


def level(name):
    try:
        return bool(mmdm.invoke_operator("time_display", filter=name).get("ok"))
    except BaseException:
        return False


def say(tag, **cells):
    print("T214 " + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


@DOOR@
rows = named("row_model").get("rows") or []
say("rows", rows=[{"identity": entry.get("identity"), "name": entry.get("name"), "kind": entry.get("kind")}
                  for entry in rows])
say("nothing", view=view(), state=state())
say("said", bone=row(@FIRST@))
say("single", view=view(), state=state())
row(@SECOND@, "add")
row(@THIRD@, "add")
say("group", view=view(), state=state())
say("said", all=level("all"))
say("all", view=view(), state=state())
say("said", keys=level("with_keys"))
say("keys", view=view(), state=state())
say("said", back=level("selected"))
row(@SECOND@, "remove")
say("removed", view=view(), state=state())
row("model:0")
say("cleared", view=view(), state=state())
'''


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_window():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "whole-selection.py")
    body = (SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION))
            .replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
            .replace("@FIRST@", repr(TARGETS[0])).replace("@SECOND@", repr(TARGETS[1]))
            .replace("@THIRD@", repr(TARGETS[2])))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


_RUN = {}


def the_run():
    """整支模块共用一扇窗口：这一跑就是整串动作，每个用例只读它自己那几行读数。"""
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
    """行模型自己那一份读数：每一行的身份、名字与种类（名字到身份的那条对应拿它来算）。"""
    return arm(proc, "rows").get("rows") or []


def drawn(reading):
    """控件自己报的那几格：格子这一档持有的行、画成选中的行、主选中那一格落在哪一行。"""
    return {
        "rows": [str(identity) for identity in (reading.get("identities") or [])],
        "selected_rows": reading.get("selected_rows"),
        "selected": [str(identity) for identity in (reading.get("selected_row_identities") or [])],
        "session": [str(identity) for identity in (reading.get("selected_identities") or [])],
        "mark_rows": reading.get("main_mark_rows"),
        "mark": reading.get("main_mark_identity"),
        "main": reading.get("selected_row"),
    }


def held(state_cells, rows):
    """会话那一格身份数组说的是哪几根骨：按名字给，名字到身份由行模型那一份读数翻。"""
    names = [str(name) for name in (state_cells.get("selected_bones") or [])]
    by_name = {}
    for entry in rows:
        if entry.get("kind") != "bone":
            continue
        by_name.setdefault(str(entry.get("name")), []).append(str(entry.get("identity")))
    problems, identities = [], []
    for name in names:
        found = by_name.get(name) or []
        if len(found) != 1:
            problems.append("the session names the bone %r and the row model holds %d bone row(s) of that name:"
                            " %r" % (name, len(found), sorted(by_name.get(name) or [])))
            continue
        identities.append(found[0])
    return identities, problems


def main_row(state_cells):
    bone = state_cells.get("selected_bone")
    if bone is None:
        return None
    return "bone:%d" % int(bone) if int(bone) >= 0 else "model:0"


def set_problems(reading, expected):
    """画成选中的那几行 == 格子这一档持有的行里属于那份集合的那几行：行数、身份两样都要对上。"""
    shown = drawn(reading)
    wanted = [identity for identity in shown["rows"] if identity in set(expected)]
    problems = []
    if shown["selected_rows"] != len(wanted):
        problems.append("the grid draws %r row(s) as selected while %d row(s) of its own row set are in the"
                        " session's set (of %d bone(s)): rows=%r"
                        % (shown["selected_rows"], len(wanted), len(expected), shown["rows"]))
    if sorted(shown["selected"]) != sorted(wanted):
        problems.append("the rows the grid names as drawn-selected are not the rows of its own row set that are in"
                        " the session's set: drawn=%r wanted=%r" % (sorted(shown["selected"]), sorted(wanted)))
    outside = [identity for identity in shown["selected"] if identity not in shown["rows"]]
    if outside:
        problems.append("the grid names rows as drawn-selected that its own row set does not hold: %r" % (outside,))
    if sorted(shown["session"]) != sorted(expected):
        problems.append("the reading's own copy of the session's set is not what the session holds:"
                        " reading=%r session=%r" % (sorted(shown["session"]), sorted(expected)))
    return problems


def mark_problems(reading, expected, main_identity):
    """主选中那一格：整组里恰好一行带着它，那一行就是会话的主选中。集合空的时候这一格一次都不出现。"""
    shown = drawn(reading)
    problems = []
    if not expected:
        if shown["mark_rows"] != 0:
            problems.append("the session holds no bone and %r row(s) still carry the main-selection mark: %r"
                            % (shown["mark_rows"], shown["mark"]))
            return problems
        if shown["mark"] not in (None, ""):
            problems.append("the session holds no bone and the main-selection mark still names the row %r"
                            % (shown["mark"],))
        return problems
    if shown["mark_rows"] != 1:
        problems.append("%r row(s) carry the main-selection mark while one row is the main selection: %r"
                        % (shown["mark_rows"], shown["mark"]))
    if shown["mark"] != main_identity:
        problems.append("the main-selection mark sits on %r while the session's main selection is %r"
                        % (shown["mark"], main_identity))
    if shown["mark"] != shown["main"]:
        problems.append("the marked row %r is not the row the reading calls the session's main selection %r"
                        % (shown["mark"], shown["main"]))
    if shown["mark"] not in shown["selected"]:
        problems.append("the marked row %r is not one of the rows drawn as selected: %r"
                        % (shown["mark"], shown["selected"]))
    return problems


class TheWholeSelectionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))
        cls.rows = rows_of(cls.proc)

    def held_of(self, tag):
        arm_cells = arm(self.proc, tag)
        identities, problems = held(arm_cells["state"], self.rows)
        self.assertEqual(problems, [], "this arm's expected set cannot be read off the session: %r"
                                      % (arm_cells["state"],))
        return arm_cells, identities

    def test_three_bones_in_two_groups_are_three_rows_drawn_as_selected(self):
        arm_cells, expected = self.held_of("group")
        self.assertEqual(len(expected), 3,
                         "this arm is about a group of three bones and the session holds %r: %r"
                         % (expected, arm_cells["state"]))
        self.assertEqual(sorted(expected), sorted(TARGETS),
                         "the session's set is not the three bones this arm clicked: %r" % (expected,))
        self.assertEqual(set_problems(arm_cells["view"], expected), [],
                         "the whole group is not what the time view draws as selected: %r" % (arm_cells["view"],))
        self.assertEqual(sorted(drawn(arm_cells["view"])["selected"]), sorted(TARGETS),
                         "the three rows the session holds are not the three rows the grid draws: %r"
                         % (arm_cells["view"],))

    def test_the_main_selection_is_the_row_that_carries_its_own_mark(self):
        arm_cells, expected = self.held_of("group")
        self.assertEqual(mark_problems(arm_cells["view"], expected, main_row(arm_cells["state"])), [],
                         "the main selection is not the one row that carries its own mark: %r"
                         % (arm_cells["view"],))
        self.assertEqual(drawn(arm_cells["view"])["mark"], TARGETS[2],
                         "the last bone of the set is not the row the mark sits on: %r" % (arm_cells["view"],))

    def test_one_bone_alone_is_both_selected_and_the_main_one(self):
        arm_cells, expected = self.held_of("single")
        self.assertEqual(expected, [TARGETS[0]],
                         "this arm is about one bone and the session holds %r: %r"
                         % (expected, arm_cells["state"]))
        self.assertEqual(set_problems(arm_cells["view"], expected), [], "%r" % (arm_cells["view"],))
        self.assertEqual(mark_problems(arm_cells["view"], expected, main_row(arm_cells["state"])), [],
                         "%r" % (arm_cells["view"],))
        shown = drawn(arm_cells["view"])
        self.assertEqual([shown["selected_rows"], shown["selected"], shown["mark"], shown["main"]],
                         [1, [TARGETS[0]], TARGETS[0], TARGETS[0]],
                         "one bone alone is not one selected row that is also the main selection: %r"
                         % (arm_cells["view"],))

    def test_the_widest_level_marks_only_the_rows_of_the_set(self):
        arm_cells, expected = self.held_of("all")
        shown = drawn(arm_cells["view"])
        self.assertGreater(len(shown["rows"]), len(expected),
                           "the widest level holds %d row(s) while the session holds %d bone(s): this arm cannot"
                           " tell 'the whole set' apart from 'the whole grid'" % (len(shown["rows"]), len(expected)))
        self.assertEqual(set_problems(arm_cells["view"], expected), [],
                         "the widest level does not mark the session's rows and only them: %r" % (arm_cells["view"],))
        self.assertEqual(mark_problems(arm_cells["view"], expected, main_row(arm_cells["state"])), [],
                         "%r" % (arm_cells["view"],))

    def test_the_rows_with_keys_level_marks_the_same_rows(self):
        arm_cells, expected = self.held_of("keys")
        self.assertEqual(arm_cells["view"].get("filter"), "with_keys", "%r" % (arm_cells["view"],))
        self.assertEqual(set_problems(arm_cells["view"], expected), [], "%r" % (arm_cells["view"],))
        self.assertEqual(sorted(drawn(arm_cells["view"])["selected"]), sorted(expected),
                         "the rows-with-keys level marks something other than the session's rows: %r"
                         % (arm_cells["view"],))

    def test_a_bone_taken_out_of_the_set_stops_being_drawn_as_selected(self):
        arm_cells, expected = self.held_of("removed")
        self.assertEqual(sorted(expected), [TARGETS[0], TARGETS[2]],
                         "taking one bone out of the set left the session holding %r: %r"
                         % (expected, arm_cells["state"]))
        self.assertEqual(sorted(drawn(arm_cells["view"])["selected"]), sorted(expected),
                         "taking one bone out of the set left other rows drawn as selected: %r"
                         % (arm_cells["view"],))
        self.assertEqual(set_problems(arm_cells["view"], expected), [], "%r" % (arm_cells["view"],))
        self.assertEqual(mark_problems(arm_cells["view"], expected, main_row(arm_cells["state"])), [],
                         "%r" % (arm_cells["view"],))

    def test_an_empty_set_draws_no_row_as_selected(self):
        for tag in ("nothing", "cleared"):
            arm_cells, expected = self.held_of(tag)
            self.assertEqual(expected, [],
                             "this arm is about an empty set and the session holds %r: %r"
                             % (expected, arm_cells["state"]))
            self.assertEqual(set_problems(arm_cells["view"], expected), [],
                             "an empty set still shows rows drawn as selected (%r): %r" % (tag, arm_cells["view"]))
            self.assertEqual(mark_problems(arm_cells["view"], expected, main_row(arm_cells["state"])), [],
                             "an empty set still carries a main-selection mark (%r): %r" % (tag, arm_cells["view"]))
            self.assertEqual(drawn(arm_cells["view"])["selected"], [],
                             "an empty set still names rows as drawn-selected (%r): %r" % (tag, arm_cells["view"]))


class TheJudgementItselfTest(unittest.TestCase):
    """每一条判据的反证：把同一份判断喂给它自己的坏读数，红要红在它点名的那一句上。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.group = arm(cls.proc, "group")
        cls.nothing = arm(cls.proc, "nothing")
        cls.rows = rows_of(cls.proc)
        cls.expected, problems = held(cls.group["state"], cls.rows)
        if problems or len(cls.expected) != 3:
            raise AssertionError("this arm cannot read the session's set off the row model: %r / %r"
                                 % (cls.expected, cls.group["state"]))

    def doctored(self, arm_cells, **cells):
        view = dict(arm_cells["view"])
        view.update(cells)
        return view

    def test_a_set_larger_than_the_rows_drawn_is_named(self):
        doctored = self.doctored(self.group, selected_row_identities=[TARGETS[0], TARGETS[1]], selected_rows=2)
        told = set_problems(doctored, self.expected)
        self.assertTrue(told, "two rows drawn for a set of three bones stayed green: %r" % (doctored,))
        self.assertTrue(any("draws 2 row(s)" in line for line in told),
                        "the red does not name how many rows were drawn: %r" % (told,))

    def test_a_row_drawn_that_the_session_does_not_hold_is_named(self):
        doctored = self.doctored(self.group,
                                 selected_row_identities=[TARGETS[0], TARGETS[1], "bone:1"], selected_rows=3)
        told = set_problems(doctored, self.expected)
        self.assertTrue(told, "a row outside the session's set stayed green: %r" % (doctored,))
        self.assertTrue(any("not the rows of its own row set" in line for line in told),
                        "the red does not name the identity mismatch: %r" % (told,))

    def test_a_row_drawn_that_the_grid_does_not_hold_is_named(self):
        doctored = self.doctored(self.group, identities=[TARGETS[0], TARGETS[1]])
        told = set_problems(doctored, self.expected)
        self.assertTrue(told, "a drawn row that the grid's own row set does not hold stayed green: %r" % (doctored,))
        self.assertTrue(any("does not hold" in line for line in told),
                        "the red does not name the row the grid does not hold: %r" % (told,))

    def test_a_session_set_the_reading_does_not_copy_is_named(self):
        doctored = self.doctored(self.group, selected_identities=[TARGETS[0]])
        told = set_problems(doctored, self.expected)
        self.assertTrue(told, "a reading whose copy of the session's set is short stayed green: %r" % (doctored,))
        self.assertTrue(any("own copy of the session's set" in line for line in told),
                        "the red does not name the copy of the set: %r" % (told,))

    def test_a_second_row_carrying_the_main_mark_is_named(self):
        doctored = self.doctored(self.group, main_mark_rows=2)
        told = mark_problems(doctored, self.expected, main_row(self.group["state"]))
        self.assertTrue(told, "two rows carrying the main-selection mark stayed green: %r" % (doctored,))
        self.assertTrue(any("carry the main-selection mark" in line for line in told),
                        "the red does not name the mark count: %r" % (told,))

    def test_a_mark_on_another_row_than_the_main_selection_is_named(self):
        doctored = self.doctored(self.group, main_mark_identity=TARGETS[0])
        told = mark_problems(doctored, self.expected, main_row(self.group["state"]))
        self.assertTrue(told, "the mark moved off the main selection and stayed green: %r" % (doctored,))
        self.assertTrue(any("sits on " in line for line in told),
                        "the red does not name where the mark sits: %r" % (told,))

    def test_a_mark_on_a_row_outside_the_set_is_named(self):
        doctored = self.doctored(self.group, main_mark_identity="model:0")
        told = mark_problems(doctored, self.expected, main_row(self.group["state"]))
        self.assertTrue(told, "the mark left the set and stayed green: %r" % (doctored,))

    def test_an_empty_set_with_one_row_drawn_is_named(self):
        doctored = self.doctored(self.nothing, selected_rows=1, selected_row_identities=["model:0"])
        told = set_problems(doctored, [])
        self.assertTrue(told, "an empty set with one row drawn stayed green: %r" % (doctored,))

    def test_an_empty_set_with_a_main_mark_is_named(self):
        doctored = self.doctored(self.nothing, main_mark_rows=1, main_mark_identity="model:0")
        told = mark_problems(doctored, [], main_row(self.nothing["state"]))
        self.assertTrue(told, "an empty set with a main-selection mark stayed green: %r" % (doctored,))

    def test_a_reading_without_the_cells_at_all_is_named(self):
        bare = {"rows": 0, "identities": [], "selected_identities": []}
        told = set_problems(bare, self.expected)
        self.assertTrue(told, "a reading that carries no drawn-selection cell at all stayed green: %r" % (bare,))
        told = mark_problems(bare, self.expected, main_row(self.group["state"]))
        self.assertTrue(told, "a reading that carries no main-mark cell at all stayed green: %r" % (bare,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
