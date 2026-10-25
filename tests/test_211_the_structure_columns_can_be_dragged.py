#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里那块结构视图自己的行为（三栏宽度、被省略名字的悬停提示、横向滚动条），
#   一步都离不开真窗口，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""结构视图的三栏宽度、被省略名字的悬停提示与横向滚动条。

一扇窗口走完整串：装载样机与动作 -> 默认宽度 150 / 100 / 60 -> 结构视图的列宽算子设成 200 / 120 / 80
（读数里那三个数跟着变）-> 两次存盘之间只改了列宽，工程文件的字节不许变，而一次真的编辑必须让它变
-> 选中另一根骨让行模型再刷新一次，列宽不被冲掉 -> 越界与非法值各自点名拒绝且一格都没改 -> 名字那一栏
缩到 40 像素后每一行被省略的名字都带着完整名字 -> 三栏之和装得下时横向滚动条无处可滚、超出时它出现且
第一栏仍在左端从 0 开始。第二扇窗口（谁都没碰过）报回默认的三个数。

期望值来自票面写下的三个默认宽度，其余全部来自产品自报的读数（结构视图读数、会话状态、工程文件字节、
那台窗口程序的机读算子表），不读 src/ 下的任何文本。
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
import account_declaration_support  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t211-structure-columns")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
PROJECT_BEFORE = os.path.join(TMP, "before.project.json")
PROJECT_AFTER_DISPLAY = os.path.join(TMP, "after-display.project.json")
PROJECT_EDITED = os.path.join(TMP, "edited.project.json")

#: 票面写下的三个默认宽度：对象 / 类型 / 键。
DEFAULT_COLUMNS = {"object": 150, "kind": 100, "keys": 60}

#: 一条按名字点过去的列宽算子。
COLUMNS_OPERATOR = "structure_display"

SCRIPT = '''
import json
import mmdm


def say(tag, name, payload):
    print("[T211] " + tag + " " + name + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def said(tag, name, operator, **params):
    try:
        answer = mmdm.invoke_operator(operator, **params)
    except BaseException as exc:
        say(tag, name, {"ok": False, "refused": True,
                        "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")})
        return
    say(tag, name, {"ok": bool(answer.get("ok")), "data": answer.get("data")})


def view(tag, name):
    say(tag, name, mmdm.invoke_operator("structure_view")["data"])


def cell(tag, name):
    say(tag, name, mmdm.invoke_operator("state")["data"])


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
mmdm.invoke_operator("select_bone", index=1)

view("VIEW", "loaded")
cell("STATE", "loaded")
said("SAID", "savebefore", "save_project", path=@PROJECT_BEFORE@)

said("SAID", "set", "structure_display", object=200, kind=120, keys=80)
view("VIEW", "set")
cell("STATE", "set")
said("SAID", "saveafter", "save_project", path=@PROJECT_AFTER_DISPLAY@)

# 这一臂是那条字节比较的正控：一次真的编辑必须让两份工程文件不同，否则相等的两臂判不出任何东西。
said("SAID", "edit", "edit_pose", component="pz", value=2)
said("SAID", "saveedited", "save_project", path=@PROJECT_EDITED@)
said("SAID", "undo", "undo")

said("SAID", "row", "structure_row", row="bone:0")
view("VIEW", "refreshed")
cell("STATE", "refreshed")

said("SAID", "zero", "structure_display", object=0, kind=120, keys=80)
said("SAID", "negative", "structure_display", object=200, kind=120, keys=-40)
said("SAID", "text", "structure_display", object="wide", kind=120, keys=80)
view("VIEW", "afterrefusals")
cell("STATE", "afterrefusals")

said("SAID", "fits", "structure_display", object=100, kind=80, keys=60)
view("VIEW", "fits")
said("SAID", "tiny", "structure_display", object=40, kind=80, keys=60)
view("VIEW", "tiny")
said("SAID", "wide", "structure_display", object=1200, kind=800, keys=600)
view("VIEW", "wide")
'''

UNTOUCHED_SCRIPT = '''
import json
import mmdm

print("[T211] VIEW untouched " +
      json.dumps(mmdm.invoke_operator("structure_view")["data"], ensure_ascii=False, sort_keys=True))
'''

TAG = re.compile(r"^\[T211\] (?P<tag>[A-Z]+) (?P<name>\S+) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def run_window(body, stem):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, stem + ".py")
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


_RUNS = {}


def the_run(stem="columns"):
    """整支模块共用一扇窗口：这一跑就是整串动作，每个用例只读它自己那几行读数。"""
    if stem not in _RUNS:
        body = (SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
                .replace("@PROJECT_BEFORE@", repr(PROJECT_BEFORE))
                .replace("@PROJECT_AFTER_DISPLAY@", repr(PROJECT_AFTER_DISPLAY))
                .replace("@PROJECT_EDITED@", repr(PROJECT_EDITED)))
        _RUNS[stem] = run_window(body, stem)
    return _RUNS[stem]


def the_untouched_window():
    if "untouched" not in _RUNS:
        _RUNS["untouched"] = run_window(UNTOUCHED_SCRIPT, "untouched")
    return _RUNS["untouched"]


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def payload(proc, tag, name):
    for found_tag, found_name, data in readings(proc):
        if found_tag == tag and found_name == name:
            return data
    raise AssertionError("the script printed no %r reading for %r: %s" % (tag, name, fold(text_of(proc))))


def view(proc, name):
    return payload(proc, "VIEW", name)


def state(proc, name):
    return payload(proc, "STATE", name)


def said(proc, name):
    return payload(proc, "SAID", name)


def columns_of(reading):
    return dict((cell, int(value)) for cell, value in (reading.get("columns") or {}).items())


class TheWindowItselfTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    def test_a_window_nobody_touched_holds_the_three_default_widths(self):
        first = view(self.proc, "loaded")
        self.assertEqual(columns_of(first), DEFAULT_COLUMNS,
                         "the window reports the columns %r with a session open while the defaults are %r: %r"
                         % (columns_of(first), DEFAULT_COLUMNS, first))
        untouched = the_untouched_window()
        self.assertEqual(untouched.returncode, 0, fold(text_of(untouched)))
        other = payload(untouched, "VIEW", "untouched")
        self.assertEqual(columns_of(other), DEFAULT_COLUMNS,
                         "a second window (nobody touched it) reports the columns %r while the defaults are %r: %r"
                         % (columns_of(other), DEFAULT_COLUMNS, other))

    def test_the_operator_sets_the_three_numbers_and_the_reading_follows(self):
        answer = said(self.proc, "set")
        self.assertIs(answer.get("ok"), True, fold(text_of(self.proc)))
        wanted = {"object": 200, "kind": 120, "keys": 80}
        self.assertEqual(columns_of(answer.get("data") or {}), wanted,
                         "the answer of the width operator does not carry the three widths it just set")
        for name in ("set", "refreshed", "afterrefusals"):
            shown = view(self.proc, name)
            if name == "afterrefusals":
                self.assertEqual(columns_of(shown), wanted,
                                 "a refused call moved the columns: %r" % (shown,))
                continue
            self.assertEqual(columns_of(shown), wanted,
                             "the live structure view reports the columns %r after they were set to %r: %r"
                             % (columns_of(shown), wanted, shown))


class TheTruncatedNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_a_name_that_does_not_fit_its_column_carries_its_full_name(self):
        tiny = view(self.proc, "tiny")
        self.assertEqual(columns_of(tiny).get("object"), 40, "%r" % (tiny,))
        elided = tiny.get("elided_names") or []
        self.assertGreater(len(elided), 0,
                           "not one row name is wider than the 40 pixel object column of this model: %r"
                           % (tiny.get("identities"),))
        short = [entry for entry in elided if entry.get("tooltip") != entry.get("name")]
        self.assertEqual(short, [],
                         "these rows are too wide for their column and do not carry their whole name as their"
                         " hover text: %r" % (short,))

    def test_a_name_that_fits_its_column_is_not_listed(self):
        wide = view(self.proc, "loaded")
        self.assertEqual(columns_of(wide), DEFAULT_COLUMNS, "%r" % (wide,))
        elided = wide.get("elided_names") or []
        self.assertEqual(elided, [],
                         "the object column is %d pixel wide and these rows are reported as too wide for it: %r"
                         % (int(DEFAULT_COLUMNS["object"]), elided))


class TheHorizontalScrollbarTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_columns_that_fit_need_no_horizontal_travel(self):
        shown = view(self.proc, "fits")
        total = int(shown["columns_total"])
        panel = int(shown["panel_width"])
        self.assertGreater(panel, 0, "the panel reports no width at all: %r" % (shown,))
        self.assertLessEqual(total, panel,
                             "this arm is about columns that fit the panel, and %d px of columns stand in a %d px"
                             " panel: %r" % (total, panel, shown))
        bar = shown["hscroll"]
        self.assertEqual(int(bar["maximum"]), int(bar["minimum"]),
                         "the three columns fit the panel (%d of %d px) and the header can still travel %r"
                         % (total, panel, bar))

    def test_columns_wider_than_the_panel_scroll_and_the_first_column_stays_reachable(self):
        shown = view(self.proc, "wide")
        total = int(shown["columns_total"])
        panel = int(shown["panel_width"])
        self.assertGreater(total, panel,
                           "this arm is about columns wider than the panel, and %d px of columns stand in a %d px"
                           " panel: %r" % (total, panel, shown))
        bar = shown["hscroll"]
        self.assertEqual(int(bar["minimum"]), 0,
                         "the horizontal scrollbar does not start at 0, so the first column cannot be reached by"
                         " scrolling to its left end: %r" % (bar,))
        self.assertGreater(int(bar["maximum"]), int(bar["minimum"]),
                           "the columns are %d px wide in a %d px panel and the header does not scroll: %r"
                           % (total, panel, bar))
        self.assertEqual(int(bar["value"]), 0, "the header stands scrolled away from its left end: %r" % (bar,))
        self.assertEqual(int(shown["first_column_x"]), 0,
                         "the left end of the header does not put the object column at the viewport's left edge:"
                         " %r" % (shown,))


class TheWidthsAreTheWindowSOwnTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_the_widths_are_not_an_edit(self):
        before = state(self.proc, "loaded")
        after = state(self.proc, "set")
        for cell in ("undo_depth", "undo_cursor", "dirty"):
            self.assertEqual(after[cell], before[cell],
                             "setting the column widths moved %r from %r to %r: these three are this window's own"
                             % (cell, before[cell], after[cell]))

    def test_the_widths_do_not_travel_with_the_project_file(self):
        self.assertIs(said(self.proc, "savebefore").get("ok"), True, fold(text_of(self.proc)))
        self.assertIs(said(self.proc, "saveafter").get("ok"), True, fold(text_of(self.proc)))
        self.assertIs(said(self.proc, "saveedited").get("ok"), True, fold(text_of(self.proc)))
        with open(PROJECT_BEFORE, "rb") as handle:
            plain = handle.read()
        with open(PROJECT_AFTER_DISPLAY, "rb") as handle:
            after = handle.read()
        with open(PROJECT_EDITED, "rb") as handle:
            edited = handle.read()
        self.assertGreater(len(plain), 0, "the first save wrote no bytes at all")
        self.assertEqual(said(self.proc, "savebefore")["data"]["frame"],
                         said(self.proc, "saveafter")["data"]["frame"],
                         "the two saves were taken on two different frames, so their bytes are not comparable")
        self.assertNotEqual(edited, plain,
                            "a real edit left the project file byte for byte as it was: this comparison can never"
                            " go red")
        self.assertEqual(after, plain,
                         "the project file changed although the only thing that happened between the two saves was"
                         " the three column widths: they are this window's own, not the project's")

    def test_a_refresh_of_the_rows_keeps_the_columns(self):
        self.assertIs(said(self.proc, "row").get("ok"), True, fold(text_of(self.proc)))
        before = view(self.proc, "set")
        refreshed = view(self.proc, "refreshed")
        self.assertEqual(refreshed.get("selected_identity"), "bone:0",
                         "the row that was clicked did not become the selected row, so the rows were not rebuilt:"
                         " %r" % (refreshed,))
        self.assertGreater(int(refreshed["rows"]), 0, "the structure view holds no row at all: %r" % (refreshed,))
        self.assertEqual(columns_of(refreshed), columns_of(before),
                         "the columns were reset by a refresh of the rows: %r -> %r"
                         % (columns_of(before), columns_of(refreshed)))


class TheRefusalsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.wanted = {"object": 200, "kind": 120, "keys": 80}

    def refused(self, name, parameter, value):
        answer = said(self.proc, name)
        self.assertIs(answer.get("refused"), True, "'%s' was taken: %r" % (name, answer))
        told = str(answer.get("said") or "")
        self.assertIn(parameter, told, "the refusal of %r does not name the column it refused: %r" % (name, told))
        self.assertIn(str(value), told, "the refusal of %r does not quote the value it refused: %r" % (name, told))

    def test_a_width_out_of_range_is_refused_by_name(self):
        self.refused("zero", "object", 0)
        self.refused("negative", "keys", -40)

    def test_a_width_that_is_not_a_whole_number_is_refused_by_name(self):
        self.refused("text", "object", "wide")

    def test_a_refused_width_changes_nothing(self):
        self.assertEqual(columns_of(view(self.proc, "afterrefusals")), self.wanted,
                         "the refused calls left other widths behind than the last accepted set")
        before = state(self.proc, "refreshed")
        after = state(self.proc, "afterrefusals")
        self.assertEqual(after["undo_depth"], before["undo_depth"],
                         "a refused width landed an undo entry: %r -> %r" % (before, after))


class TheOperatorFaceTest(unittest.TestCase):

    def test_the_width_operator_is_a_declared_product_face(self):
        face = account_declaration_support.the_operator_face()
        entry = face.get(COLUMNS_OPERATOR)
        self.assertIsNotNone(entry,
                             "the window program declares no operator named %r: it has %r"
                             % (COLUMNS_OPERATOR, sorted(face)))
        params = dict((param.get("name"), param) for param in (entry.get("params") or []))
        self.assertEqual(sorted(params), ["keys", "kind", "object"],
                         "%r declares the parameters %r" % (COLUMNS_OPERATOR, sorted(params)))
        for name in ("object", "kind", "keys"):
            self.assertEqual(params[name].get("type"), "integer",
                             "%r's --%s is declared as %r and not as an integer"
                             % (COLUMNS_OPERATOR, name, params[name].get("type")))
            self.assertIs(params[name].get("required"), True,
                          "%r's --%s is optional: a call that names two of the three widths would be taken and the"
                          " third left silently behind" % (COLUMNS_OPERATOR, name))
            self.assertTrue(str(params[name].get("help") or "").strip(),
                            "%r's --%s carries no help text on the program's own declaration"
                            % (COLUMNS_OPERATOR, name))
        self.assertIs(entry.get("a_reading"), False,
                      "%r is declared as a reading, so calling it would write no accounting line"
                      % (COLUMNS_OPERATOR,))
        self.assertIn("window", entry.get("context_requirements") or [],
                      "%r does not declare that it needs a window" % (COLUMNS_OPERATOR,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
