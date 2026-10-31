#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里那块结构视图自己的几何（展开符号那一格、文字、选中那条线）与连点读数，
#   这两件事都只在真窗口的画面上存在，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 02：三对矩形互不相交，连点三次符号就是三次切换。

一扇真窗口走完整串：装载样机与动作 -> 点根行（模型行）让选中落在它上面 -> 读结构视图读数里那三格矩形
（indicator_rect 是展开符号那一格、text_rect 是文字的左沿与宽、selection_rect 是选中那条线）与 indent_px
-> 光标不动、对同一个组行的符号连按三次，每按一次读一次读数，读两个计数器（indicator_presses /
indicator_toggles）与 folded 那一格。

判两件事：

一、那一行上三对矩形互不相交；并且三格说的是同一行：符号那一格在 indent_px 处结束，选中那条线从那里开始，
   三格都落在同一行的竖直范围内（否则"不相交"只在三个不同的地方各自成立，不说明这条线不压字）。
二、连按三次符号是三次切换：indicator_presses 与 indicator_toggles 各为 3，folded 那一格依次收起、展开、收起
   （也就是"展开、收起、再展开"三步都真的落下了）。

反证在 test_371：从判据这一侧把这几格读数改坏（线挪到符号那一格上、字往左长到线上、计数器写成 1），
这一支的两条判定函数必红并点名。

判不了什么：
- 不判手感与像素宽窄：只判这三格矩形的位置关系与三次切换都落下了。
- 不判颜色与主题：线的颜色、底色的深浅不进任何一格读数。
- 不判"点符号不改选中"：那是本来就成立的语义（test_191 判它），这里不为它写判据。
- 不判双击整行：那是控件的默认手势（射程之外）。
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

TMP = tmp_root.tmp_dir("t370-indicator-and-the-line")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
#: 选中落在哪一行：这一片森林的根行（这份样机的第一号模型），它自己带展开符号与名字。
ROOT_ROW = "model:0"
#: 被连点三次的那一行：一个有子项的组行，符号那一格点得到。
PRESSED_ROW = "group:1"
PRESSES = 3
RECT_CELLS = ("indicator_rect", "text_rect", "selection_rect")
EDGES = ("x", "y", "width", "height")

SCRIPT = """
import json
import mmdm


def say(tag, payload):
    print("[T370] " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def view():
    return mmdm.invoke_operator("structure_view")["data"]


def press(row):
    return mmdm.invoke_operator("structure_row", row=row)["data"]


@DOOR@
root = press(@ROOT@)
say("STEP root", {"landed": root.get("landed"), "view": view()})
for step in range(@PRESSES@):
    answer = press(@PRESSED@)
    say("STEP press", {"step": step, "landed": answer.get("landed"), "view": view()})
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


def payload_of(proc, tag):
    found = steps(proc, tag)
    if not found:
        raise AssertionError("the window script printed no %r step: %s" % (tag, fold((proc.stdout or "")
                                                                                   + (proc.stderr or ""))))
    return found


def the_rect(reading, cell, where):
    """读数里那一格矩形：四个整数边，缺一格就说缺了哪一格。"""
    rect = reading.get(cell)
    if not isinstance(rect, dict):
        return None, ["%s: the reading carries no %s cell (%r): the three boxes of the row the selection stands on"
                      " are what this criterion measures" % (where, cell, rect)]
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


PAIRS = (("indicator_rect", "text_rect", "the expander's cell", "the name"),
         ("selection_rect", "text_rect", "the selection's line", "the name"),
         ("selection_rect", "indicator_rect", "the selection's line", "the expander's cell"))


def boxes_of(reading, where):
    boxes = {}
    problems = []
    for cell in RECT_CELLS:
        box, found = the_rect(reading, cell, where)
        problems.extend(found)
        boxes[cell] = box
    return boxes, problems


def row_problems(boxes, reading, where):
    """这一行上三格说的是同一行：符号那一格在 indent_px 处结束，那条线从那里开始，三格都在同一行的高度里。"""
    problems = []
    for cell in RECT_CELLS:
        if boxes[cell]["width"] <= 0 or boxes[cell]["height"] <= 0:
            problems.append("%s: %s is %s and the row the selection stands on carries all three of them: an empty"
                            " box measures nothing (expected a box with pixels in it, got %s)"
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
        if boxes["selection_rect"]["x"] != indent:
            problems.append("%s: the selection's line starts at x=%d and the row's content starts at indent_px=%d"
                            " (expected %d, got %d): the line stands at the left of the row's own content"
                            % (where, boxes["selection_rect"]["x"], indent, indent, boxes["selection_rect"]["x"]))
    top = boxes["indicator_rect"]["y"]
    bottom = top + boxes["indicator_rect"]["height"]
    for cell in RECT_CELLS:
        box = boxes[cell]
        if box["y"] < top or box["y"] + box["height"] > bottom:
            problems.append("%s: %s is %s and it leaves the row the other boxes are on (y %d..%d)"
                            % (where, cell, box_text(box), top, bottom))
    return problems


def apart_problems(reading, where):
    """三对矩形互不相交：哪一对共用像素就点名哪一对，连两个矩形一起报出来。"""
    boxes, problems = boxes_of(reading, where)
    if problems:
        return problems
    problems.extend(row_problems(boxes, reading, where))
    for left, right, left_name, right_name in PAIRS:
        if meets(boxes[left], boxes[right]):
            problems.append("%s: %s %s and %s %s share pixels (expected them apart, got an overlap): the row the"
                            " selection stands on cannot have the line, the expander and the name on top of one"
                            " another" % (where, left_name, box_text(boxes[left]), right_name,
                                          box_text(boxes[right])))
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
            .replace("@PRESSED@", repr(PRESSED_ROW))
            .replace("@PRESSES@", str(PRESSES)))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    #   这几格矩形与那条线都是那块真控件画出来的：离屏的空壳没有样式与几何
    env["QT_QPA_PLATFORM"] = "windows"
    for name in ("MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


_RUNS = {}


def the_run(label="plain"):
    """整支模块共用一扇窗口：这一跑就是整串动作，两条判据各读它自己那几步。"""
    if label not in _RUNS:
        proc = the_window("the-line-and-the-indicator-" + label)
        if proc.returncode != 0:
            raise AssertionError("the window run this module reads ended rc=%d: %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _RUNS[label] = proc
    return _RUNS[label]


def the_root_reading(label="plain"):
    root = steps(the_run(label), "STEP")[0]
    return root["view"]


def the_press_walk(label="plain"):
    return [step["view"] for step in steps(the_run(label), "STEP")]


class TheIndicatorAndTheLine(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root = the_root_reading()
        cls.walk = the_press_walk()

    def test_1_the_line_the_name_and_the_expander_share_no_pixel(self):
        print("[T370] A: the row the selection stands on reports indent_px=%r, the expander's cell %r, the name %r,"
              " the line %r" % (self.root.get("indent_px"), self.root.get("indicator_rect"),
                                self.root.get("text_rect"), self.root.get("selection_rect")))
        problems = apart_problems(self.root, "the root row")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_2_three_presses_on_the_indicator_flip_the_group_three_times(self):
        print("[T370] B: %d presses on %r: presses %r, toggles %r, folded %r"
              % (PRESSES, PRESSED_ROW, [one.get("indicator_presses") for one in self.walk],
                 [one.get("indicator_toggles") for one in self.walk],
                 [one.get("folded") for one in self.walk]))
        problems = press_problems(self.walk, PRESSED_ROW, "the cursor stands still on %r" % (PRESSED_ROW,))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
