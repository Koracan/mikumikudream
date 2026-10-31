#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里那块结构视图自己画出来的东西（展开符号那一格与文字的几何、每一行被画成什么、
#   连点读数），三件事都只在真窗口里成立，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""选中只有两档底色、一个地方画完：符号格与文字不相交，每一行画成什么数得出来，连点三次就是三次切换。

一扇真窗口走完整串：装载样机与动作 -> 点根行（模型行）让选中落在它上面，读结构视图读数里的 indent_px 与那两格
矩形（indicator_rect 是展开符号那一格、text_rect 是文字的左沿与宽）-> 点一根骨、再加选两根凑成三根，读每一行
被画成什么（row_paints 里的 main / member / none）与那一行的字加不加粗 -> 光标不动，对同一个组行的符号连按三次，
每按一次读一次读数（indicator_presses / indicator_toggles 与 folded）。

判四件事：

一、那一行上符号那一格与文字不相交；符号那一格在 indent_px 处结束，两格都落在同一行的高度里。
二、恰好一行是 main（会话的当前行），集合其余成员是 member，不在集合里的是 none。
三、字重跟着底色走：main 那一行加粗，别的一行都不加粗。
四、连按三次符号是三次切换：indicator_presses 与 indicator_toggles 各为 3，folded 那一格依次收起、展开、收起。

反证在 test_371：从判据这一侧把这份读数改坏（两行同时写成 main、成员写成 main、main 写成不加粗、toggles 写成 1、
文字往左长到符号那一格上），这一支的判定函数必红并点名。

判不了什么：
- 不判像素颜色：两个蓝的深浅、白字压在上面清不清楚，一格读数都没有。
- 不判字形：row_paints 里的 bold 与画家是同一个判定给的，它证明"规则只有一份"，不证明真的画成了粗体。
- 不判 Qt 有没有把同一行再画一遍：产品那一半靠"控件自己的选中表留空 + 只有一个画家"，读数里的 row_paints
  是画家自己的判定，判据没有一格看得见 Qt 的手。
- 不判手感与像素宽窄，也不判双击整行。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t370-the-two-blues-and-the-indicator")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
#: 几何那一臂落在哪一行：这一片森林的根行（这份样机的第一号模型），它自己带展开符号与名字。
ROOT_ROW = "model:0"
#: 那一组三根骨：一根点上去、两根加选，跨两个表示枠组。
SET_ROWS = (("bone:2", ""), ("bone:1", "add"), ("bone:4", "add"))
BONES = ("bone:1", "bone:2", "bone:4")
#: 集合里当家的那一行：最后点上去的那一根。
MAIN_ROW = "bone:4"
#: 被连点三次的那一行：一个有子项的组行，符号那一格点得到。
PRESSED_ROW = "group:1"
PRESSES = 3
RECT_CELLS = ("indicator_rect", "text_rect")
EDGES = ("x", "y", "width", "height")
PAINTS = ("main", "member", "none")

SCRIPT = """
import json
import mmdm


def say(tag, payload):
    print("[T370] " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def view():
    return mmdm.invoke_operator("structure_view")["data"]


def press(row, mode=""):
    params = {"row": row}
    if mode:
        params["mode"] = mode
    return mmdm.invoke_operator("structure_row", **params)["data"]


@DOOR@
root = press(@ROOT@)
say("ROOT root", {"landed": root.get("landed"), "view": view()})
for row, mode in @SET@:
    press(row, mode)
say("PAINT painted", {"view": view()})
for step in range(@PRESSES@):
    answer = press(@PRESSED@)
    say("PRESS press", {"step": step, "landed": answer.get("landed"), "view": view()})
"""

TAG = re.compile(r"^\[T370\] (?P<tag>[A-Z]+) (?P<name>\S+) (?P<json>\{.*\})$")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is not None:
            out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def steps(proc, tag):
    return [payload for found, _name, payload in readings(proc) if found == tag]


def the_rect(reading, cell, where):
    """读数里那一格矩形：四个整数边，缺一格就说缺了哪一格。"""
    rect = reading.get(cell)
    if not isinstance(rect, dict):
        return None, ["%s: the reading carries no %s cell (%r): the row the selection stands on carries both"
                      " boxes this criterion measures" % (where, cell, rect)]
    problems = []
    box = {}
    for edge in EDGES:
        value = rect.get(edge)
        if isinstance(value, bool) or not isinstance(value, int):
            problems.append("%s: %s.%s is %r and every edge of a box is a whole number"
                            % (where, cell, edge, value))
        else:
            box[edge] = value
    return (box if not problems else None), problems


def meets(left, right):
    """两个矩形有没有共用一个像素：半开区间，一个像素只属于一个矩形。"""
    return (left["x"] < right["x"] + right["width"] and right["x"] < left["x"] + left["width"]
            and left["y"] < right["y"] + right["height"] and right["y"] < left["y"] + left["height"])


def box_text(box):
    return "(x=%d, y=%d, %dx%d)" % (box["x"], box["y"], box["width"], box["height"])


PAIRS = (("indicator_rect", "text_rect", "the expander's cell", "the name"),)


def boxes_of(reading, where):
    boxes = {}
    problems = []
    for cell in RECT_CELLS:
        box, found = the_rect(reading, cell, where)
        problems.extend(found)
        boxes[cell] = box
    return boxes, problems


def row_problems(boxes, reading, where):
    """两格说的是同一行：符号那一格在 indent_px 处结束，两格都在同一行的高度里。"""
    problems = []
    for cell in RECT_CELLS:
        if boxes[cell]["width"] <= 0 or boxes[cell]["height"] <= 0:
            problems.append("%s: %s is %s and the row the selection stands on carries both of them: an empty box"
                            " measures nothing (expected a box with pixels in it, got %s)"
                            % (where, cell, box_text(boxes[cell]), box_text(boxes[cell])))
    indent = reading.get("indent_px")
    if isinstance(indent, bool) or not isinstance(indent, int):
        problems.append("%s: indent_px is %r and the row's own indent is a whole number of pixels"
                        % (where, indent))
    else:
        cell_edge = boxes["indicator_rect"]["x"] + boxes["indicator_rect"]["width"]
        if cell_edge != indent:
            problems.append("%s: the expander's cell ends at x=%d and the row's content starts at indent_px=%d"
                            " (expected %d, got %d): the two cells are one row's own layout"
                            % (where, cell_edge, indent, cell_edge, indent))
    top = boxes["indicator_rect"]["y"]
    bottom = top + boxes["indicator_rect"]["height"]
    for cell in RECT_CELLS:
        box = boxes[cell]
        if box["y"] < top or box["y"] + box["height"] > bottom:
            problems.append("%s: %s is %s and it leaves the row the other box is on (y %d..%d)"
                            % (where, cell, box_text(box), top, bottom))
    return problems


def apart_problems(reading, where):
    """符号那一格与文字互不相交：共用像素就点名这两个矩形，连两个框一起报出来。"""
    boxes, problems = boxes_of(reading, where)
    if problems:
        return problems
    problems.extend(row_problems(boxes, reading, where))
    for left, right, left_name, right_name in PAIRS:
        if meets(boxes[left], boxes[right]):
            problems.append("%s: %s %s and %s %s share pixels (expected them apart, got an overlap): the row the"
                            " selection stands on cannot have the expander and the name on top of one another"
                            % (where, left_name, box_text(boxes[left]), right_name, box_text(boxes[right])))
    return problems


def the_paints(reading, where):
    """读数里那一格：每一行的身份 -> 它被画成什么、它的字加不加粗。缺一格就说缺了哪一格。"""
    rows = reading.get("row_paints")
    if not isinstance(rows, list) or not rows:
        return None, None, ["%s: the reading carries no row_paints cell (%r) and this criterion judges which rows"
                            " the widget paints and how" % (where, rows)]
    paint = {}
    bold = {}
    problems = []
    for entry in rows:
        identity = entry.get("identity") if isinstance(entry, dict) else None
        if not isinstance(identity, str) or not identity:
            problems.append("%s: a row_paints entry names no row (%r)" % (where, entry))
            continue
        kind = entry.get("paint")
        thick = entry.get("bold")
        if kind not in PAINTS:
            problems.append("%s: the row %r is painted %r and a row is one of %s"
                            % (where, identity, kind, ", ".join(PAINTS)))
            continue
        if not isinstance(thick, bool):
            problems.append("%s: the row %r carries bold=%r and the weight of a row's text is a yes or a no"
                            % (where, identity, thick))
            continue
        paint[identity] = kind
        bold[identity] = thick
    if problems:
        return None, None, problems
    named = sorted(paint)
    every = sorted(str(one) for one in (reading.get("identities") or []))
    if named != every:
        problems.append("%s: the reading paints %d row(s) (%r) and the tree's own row list has %d (%r): every row"
                        " of the tree is painted one of the three ways" % (where, len(named), named, len(every), every))
    return paint, bold, problems


def paint_problems(reading, members, main_row, where):
    """恰好一行 main、集合其余成员 member、其余 none：三样各自点名，错在哪一行就说哪一行。"""
    paint, _bold, problems = the_paints(reading, where)
    if problems:
        return problems
    mains = sorted(identity for identity, kind in paint.items() if kind == "main")
    if mains != [main_row]:
        problems.append("%s: the rows painted as the main selection are %r while one row is the main selection %r"
                        " (expected exactly one, got %d)" % (where, mains, main_row, len(mains)))
    for identity in sorted(members):
        if identity == main_row:
            continue
        kind = paint.get(identity)
        if kind != "member":
            problems.append("%s: the row %r is one of the session's selected rows and it is painted %r (expected"
                            " 'member', got %r): a row of the set that is not the main selection is a member"
                            % (where, identity, kind, kind))
    for identity in sorted(paint):
        if identity in members:
            continue
        if paint[identity] != "none":
            problems.append("%s: the row %r is not one of the session's selected rows and it is painted %r"
                            " (expected 'none', got %r): only the set carries a colour"
                            % (where, identity, paint[identity], paint[identity]))
    return problems


def weight_problems(reading, members, main_row, where):
    """字重跟着底色走：main 那一行加粗，别的一行都不加粗。"""
    _paint, bold, problems = the_paints(reading, where)
    if problems:
        return problems
    if bold.get(main_row) is not True:
        problems.append("%s: the main selection's row %r carries bold=%r and that row's text is the one that is"
                        " bold (expected True, got %r)" % (where, main_row, bold.get(main_row), bold.get(main_row)))
    for identity in sorted(bold):
        if identity == main_row:
            continue
        if bold[identity]:
            problems.append("%s: the row %r is not the main selection and its text is bold (expected only %r to be"
                            " bold, got %r bold as well)" % (where, identity, main_row, identity))
    return problems


def press_problems(seen, pressed, where):
    """连按三次符号：每一次都数到一次按下、一次切换，folded 那一格依次收起、展开、收起。"""
    problems = []
    if len(seen) != PRESSES + 1:
        return ["%s: the window reports %d reading(s) around %d press(es) and this bracket reads the row before the"
                " first press and after each of them (expected %d, got %d)"
                % (where, len(seen), PRESSES, PRESSES + 1, len(seen))]
    first = seen[0]
    for index in range(1, len(seen)):
        before, after = seen[index - 1], seen[index]
        presses = after.get("indicator_presses")
        toggles = after.get("indicator_toggles")
        if isinstance(presses, bool) or not isinstance(presses, int):
            problems.append("%s: press %d: the reading carries indicator_presses=%r and a count is a whole number"
                            % (where, index, presses))
            continue
        if presses != index:
            problems.append("%s: press %d: indicator_presses=%d and this is press %d of the walk on the expander's"
                            " cell (expected %d, got %d)"
                            % (where, index, presses, index, index, presses))
        if isinstance(toggles, bool) or not isinstance(toggles, int):
            problems.append("%s: press %d: the reading carries indicator_toggles=%r and a count is a whole number"
                            % (where, index, toggles))
            continue
        if toggles != index:
            problems.append("%s: press %d: indicator_toggles=%d and %d press(es) on the expander's cell have landed"
                            " (expected %d, got %d): a press that lands and flips nothing is the click that does not"
                            " work" % (where, index, toggles, index, index, toggles))
        was_folded = pressed in (before.get("folded") or [])
        now_folded = pressed in (after.get("folded") or [])
        if was_folded == now_folded:
            problems.append("%s: press %d: %r is %s on both sides of the press (expected it to flip, got %r)"
                            % (where, index, pressed, "folded" if was_folded else "expanded",
                               after.get("folded") or []))
    last = seen[-1]
    if last.get("indicator_presses") != PRESSES:
        problems.append("%s: after %d presses on the expander's cell, indicator_presses=%r (expected %d, got %r)"
                        % (where, PRESSES, last.get("indicator_presses"), PRESSES, last.get("indicator_presses")))
    if last.get("indicator_toggles") != PRESSES:
        problems.append("%s: after %d presses on the expander's cell, indicator_toggles=%r (expected %d, got %r)"
                        % (where, PRESSES, last.get("indicator_toggles"), PRESSES, last.get("indicator_toggles")))
    if first.get("indicator_presses") not in (0, None):
        problems.append("%s: the first reading of this bracket already counts %r press(es) on the expander's cell"
                        " and the bracket presses nothing before it (expected 0, got %r)"
                        % (where, first.get("indicator_presses"), first.get("indicator_presses")))
    return problems


def the_window(label):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, label + ".py")
    body = (SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION))
            .replace("@ROOT@", repr(ROOT_ROW))
            .replace("@SET@", repr(SET_ROWS))
            .replace("@PRESSED@", repr(PRESSED_ROW))
            .replace("@PRESSES@", str(PRESSES)))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    #   这两格矩形与每一行的底色都是那块真控件画出来的：离屏的空壳没有样式与几何
    env["QT_QPA_PLATFORM"] = "windows"
    for name in ("MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


_RUNS = {}


def the_run(label="plain"):
    """整支模块共用一扇窗口：这一跑就是整串动作，几条判据各读它自己那几步。"""
    if label not in _RUNS:
        proc = the_window("the-two-blues-and-the-indicator-" + label)
        if proc.returncode != 0:
            raise AssertionError("the window run this module reads ended rc=%d: %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _RUNS[label] = proc
    return _RUNS[label]


def the_root_reading(label="plain"):
    found = steps(the_run(label), "ROOT")
    if not found:
        raise AssertionError("the window script printed no root step: %s"
                             % fold((the_run(label).stdout or "") + (the_run(label).stderr or "")))
    return found[0]["view"]


def the_painted_reading(label="plain"):
    found = steps(the_run(label), "PAINT")
    if not found:
        raise AssertionError("the window script printed no painted step: %s"
                             % fold((the_run(label).stdout or "") + (the_run(label).stderr or "")))
    return found[0]


def the_press_walk(label="plain"):
    return [the_painted_reading(label)["view"]] + [step["view"] for step in steps(the_run(label), "PRESS")]


class TheTwoBluesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root = the_root_reading()
        cls.painted = the_painted_reading()
        cls.walk = the_press_walk()

    def test_1_the_expander_and_the_name_share_no_pixel(self):
        print("[T370] A: the row the selection stands on reports indent_px=%r, the expander's cell %r, the name %r"
              % (self.root.get("indent_px"), self.root.get("indicator_rect"), self.root.get("text_rect")))
        problems = apart_problems(self.root, "the root row")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_2_exactly_one_row_is_main_and_the_rest_of_the_set_is_a_member(self):
        held = self.painted["view"]
        print("[T370] B: the session holds %r with %r as its main selection, and the rows are painted %r"
              % (held.get("selected_identities"), held.get("session_selected_identity"),
                 sorted((one.get("identity"), one.get("paint"), one.get("bold"))
                        for one in (held.get("row_paints") or []))))
        self.assertEqual(sorted(held.get("selected_identities") or []), sorted(BONES),
                         "this arm stands on three bones and the session holds %r: %r"
                         % (held.get("selected_identities"), held))
        self.assertEqual(held.get("session_selected_identity"), MAIN_ROW,
                         "the last bone of the set is not the session's main selection: %r" % (held,))
        problems = paint_problems(held, BONES, MAIN_ROW, "the rows of the three-bone set")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_3_the_main_row_is_bold_and_no_other_row_is(self):
        problems = weight_problems(self.painted["view"], BONES, MAIN_ROW, "the rows of the three-bone set")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_4_three_presses_on_the_indicator_flip_the_group_three_times(self):
        print("[T370] C: %d presses on %r: presses %r, toggles %r, folded %r"
              % (PRESSES, PRESSED_ROW, [one.get("indicator_presses") for one in self.walk],
                 [one.get("indicator_toggles") for one in self.walk],
                 [one.get("folded") for one in self.walk]))
        problems = press_problems(self.walk, PRESSED_ROW, "the cursor stands still on %r" % (PRESSED_ROW,))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
