#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""0 份模型时那几块面板说的是同一套格子。

一个窗口跑三个调用：set_frame（场景里 0 份模型）、add_model（装上那一份）、再 set_frame（同一条命令，
场景里有一份模型）。窗口自己按调用编号报回来的读数就是那两边：同一条命令在"0 份模型"与"带模型"两个场景里
各一遍，值当然不同，格子必须一样。

一、属性面板：两边的状态格行数相同，每一行都是本语言目录里 prop.state.* 的某一行填上取值，并且没有一行把
   取值留空（留空的那一格什么都没说）；
二、时间视图：0 份模型的那一边照样挂着会话（has_session=1 / no_session=0），范围、时刻、数据三格都有字，
   范围是 start..end 且 start <= end；
三、结构视图：两边树里的行数与行模型的行数相同、身份逐行对得上，并且 0 份模型时那一棵树不是空的；
四、姿势那一格：0 份模型时它说的是"没有模型"，不是"没有选中骨" —— 同一个场景里缺的东西不同，两句话就不能
   是同一句（这一条判的是两句读数不同这件事，不是它的措辞）；
五、反证：把"空名字"塞回属性面板（$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME=1），第一条必红并
   点名那一格把取值留空了。

判不了什么：话怎么说（"没有模型 / 没有 / —"）不是产品面，判据不读它，所以"yet 那口气"这一半没有任何一格
看着它；骨数那一格在 0 份模型时说"没有"还是"0"同理判不了 —— 两种写法的取值都不是空的。英文那一列的两行
由目录那一族判据（tests/test_82_i18n_catalog.py）对账，这里只跑本机这一种语言。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root

CATALOG = os.path.join(ROOT, "i18n", "catalog.tsv")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
LANGUAGE = "zh"

#: 把"没有模型时那一格印空名字"塞回属性面板的反证开关。
EMPTY_NAME_INJECTION = "MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME"

#: 那三个调用：同一条命令、同一个帧，只隔一次装模型。
SET_FRAME = 'mmdm.invoke_operator("set_frame", frame=0)'
ADD_MODEL = 'mmdm.invoke_operator("add_model", path=%r)' % MODEL
SCRIPT = (SET_FRAME, ADD_MODEL, SET_FRAME)

TMP = tmp_root.tmp_dir("t286-a-session-with-no-model-reads-the-same")

I18N_TITLES = re.compile(r'^\[I18N\] (?P<tag>.+?) titles: window_title=".*?" .*panels=(?P<panels>.+)$')
PANEL_FIELD = re.compile(r'(?P<key>[a-z_]+)="(?P<value>[^"]*)"')
STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) .*? state=(?P<state>.*?) upload_error=")
PROPS = re.compile(
    r"^\[PROPS\] window op (?P<index>\d+) bone=-?\d+ name='.*?' frame=-?\d+ has_bone=[01] fields=\d+ "
    r"matched=[01] live=\[.*?\] conclusion=\[.*?\] pose_line=(?P<pose_line>.*)$")
STRUCTURE = re.compile(
    r"^\[STRUCTURE\] window op (?P<index>\d+) rows=(?P<rows>\d+) row_model_rows=(?P<row_model_rows>\d+) "
    r"identities_match=(?P<identities_match>[01]) ")
TIME_VIEW = re.compile(
    r"^\[TIME-VIEW\] window op (?P<index>\d+) cursor=-?\d+ frame=-?\d+ session_frame=-?\d+ matched=[01] "
    r"start=-?\d+ end=-?\d+ load_end=-?\d+ playing=[01] has_session=(?P<has_session>[01]) rows=\d+ "
    r"zoom=\d+ scroll=-?\d+ filter_all=[01] line_x=-?\d+ cache=\S+ error=(?P<error>.*)$")
TIME_VIEW_LIVE = re.compile(
    r"^\[TIME-VIEW-LIVE\] window op (?P<index>\d+) no_session=(?P<no_session>[01]) "
    r"range_label=(?P<range_label>.*?) time_label=(?P<time_label>.*?) data_label=(?P<data_label>.*?) "
    r"cursor=-?\d+ range=(?P<range_start>-?\d+)[.][.](?P<range_end>-?\d+)$")


def read_catalog(path=CATALOG):
    table = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle.read().split("\n"):
            fields = line.split("\t")
            if len(fields) < 3 or line.startswith("#"):
                continue
            table[(fields[0], fields[1])] = fields[2]
    return table


def state_rows(table, code=LANGUAGE):
    return {key: text for (key, lang), text in table.items() if lang == code and key.startswith("prop.state.")}


def row_pattern(row):
    """目录那一行是一句带 %1..%3 的句子：把占位符换成任意一段值，剩下的字面必须一字不差。"""
    return re.compile("^" + ".*?".join(re.escape(part) for part in re.split(r"%\d", row)) + "$")


def emptied(row):
    """同一行，取值一个不留：这一格什么都还没说时的样子。"""
    return re.sub(r"%\d", "", row)


def cells_of_panels(panels):
    return {match.group("key"): match.group("value") for match in PANEL_FIELD.finditer(panels)}


def state_lines(text):
    """状态格的那些行：标签自带的那一个行尾不是一格，丢掉它。"""
    lines = (text or "").split("|")
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def write_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "t286-probe.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(call + "\n" for call in SCRIPT))
    return path


def run_probe(env=None):
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_UI_LANG"] = LANGUAGE
    for name in ("MMDM_I18N_CATALOG", "MMDM_UI_LANG_CLICKS", EMPTY_NAME_INJECTION):
        variables.pop(name, None)
    variables.update(env or {})
    argv = [environment.exe, "python", "--profile", "none", "--script", write_script()]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=variables, cwd=ROOT)


def blocks_of(proc):
    """按块名分组的 i18n 面板读数：启动那一块（0 份模型）与脚本跑完那一块（一份模型）。"""
    blocks = {}
    for line in (proc.stdout or "").splitlines():
        match = I18N_TITLES.match(line.strip())
        if match:
            blocks[match.group("tag")] = cells_of_panels(match.group("panels"))
    return blocks


def op_lines(proc, pattern):
    found = {}
    for line in (proc.stdout or "").splitlines():
        match = pattern.match(line.strip())
        if match:
            found[int(match.group("index"))] = match.groupdict()
    return found


def state_cells(text):
    cells = {}
    for pair in (text or "").split(" "):
        key, _, value = pair.partition("=")
        if key:
            cells[key] = value
    return cells


class ASessionWithNoModelReadsTheSame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe()
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        if cls.proc.returncode != 0:
            raise AssertionError("the probe has to be green (its own three calls are the two worlds): rc=%d\n%s"
                                 % (cls.proc.returncode, cls.blob[-4000:]))
        cls.table = read_catalog()
        cls.blocks = blocks_of(cls.proc)
        cls.steps = op_lines(cls.proc, STEP)
        cls.pose = op_lines(cls.proc, PROPS)
        cls.structure = op_lines(cls.proc, STRUCTURE)
        cls.time_view = op_lines(cls.proc, TIME_VIEW)
        cls.time_live = op_lines(cls.proc, TIME_VIEW_LIVE)

    def block(self, tag):
        self.assertIn(tag, self.blocks,
                      "the probe printed no [I18N] %r block: the panel cells of that world have to be the"
                      " product's own reading (%r)" % (tag, sorted(self.blocks)))
        return self.blocks[tag]

    def test_1_the_two_worlds_are_what_they_claim(self):
        self.assertIn(0, self.steps, "the probe printed no [STEP] row for the first call: %s" % self.blob[-3000:])
        self.assertIn(2, self.steps, "the probe printed no [STEP] row for the third call: %s" % self.blob[-3000:])
        first = state_cells(self.steps[0]["state"])
        last = state_cells(self.steps[2]["state"])
        self.assertEqual([first.get("has_session"), first.get("has_model"), first.get("instances")],
                         ["1", "0", "0"],
                         "the first call did not run on a session that holds no model: %r" % (first,))
        self.assertEqual([last.get("has_session"), last.get("has_model"), last.get("instances")],
                         ["1", "1", "1"],
                         "the third call did not run on a session that holds one model: %r" % (last,))
        self.assertEqual(first.get("frame"), last.get("frame"),
                         "the two readings are not the same frame (%r / %r): the two calls have to be the same"
                         " command" % (first.get("frame"), last.get("frame")))

    def test_2_the_properties_panel_has_the_same_cells_in_both_worlds(self):
        empty = state_lines(self.block("window i18n").get("properties_state"))
        one = state_lines(self.block("window i18n after-ops").get("properties_state"))
        problems = []
        if len(empty) != len(one):
            problems.append("the 0-model panel holds %d cell(s) %r and the panel with a model holds %d %r: the"
                            " cells say something about this session, so neither may have a cell the other lacks"
                            % (len(empty), empty, len(one), one))
        rows = state_rows(self.table)
        for label, lines in (("0-model", empty), ("with a model", one)):
            for index, line in enumerate(lines):
                matched = sorted(key for key, row in rows.items() if row_pattern(row).match(line))
                if not matched:
                    problems.append("the %s properties cell #%d reads %r and no prop.state.* row of the %s"
                                    " catalog renders that (rows: %r): a cell whose key has no row shows a"
                                    " dot-path instead of a sentence" % (label, index, line, LANGUAGE,
                                                                         sorted(rows.values())))
                    continue
                blank = [key for key in matched if line == emptied(rows[key])]
                if blank:
                    problems.append("the %s properties cell #%d reads %r, which is the row %r with its value"
                                    " left empty: that cell says nothing about the thing it names (with a model"
                                    " it has to name the model, without one it has to say there is none)"
                                    % (label, index, line, blank[0]))
        self.assertEqual([], problems, "\n".join(problems))

    def test_3_the_time_view_is_attached_with_a_frame_and_a_range(self):
        problems = []
        for index, label in ((0, "0-model"), (2, "with a model")):
            view = self.time_view.get(index)
            live = self.time_live.get(index)
            if view is None or live is None:
                problems.append("the %s call printed no [TIME-VIEW] / [TIME-VIEW-LIVE] reading: the time view"
                                " shows the frame and the range of the session it is attached to" % label)
                continue
            if view["has_session"] != "1":
                problems.append("the %s time view says has_session=%s: the panel is attached to the session the"
                                " scene is in, whether or not the scene holds a model"
                                % (label, view["has_session"]))
            if live["no_session"] != "0":
                problems.append("the %s time view says no_session=%s while the session is there" % (label, live["no_session"]))
            for cell in ("range_label", "time_label", "data_label"):
                if not live[cell].strip() or live[cell].strip() == "-":
                    problems.append("the %s time view's %s cell is %r: a frame is a frame even when nothing is"
                                    " in it" % (label, cell, live[cell]))
            if int(live["range_start"]) > int(live["range_end"]):
                problems.append("the %s time view reports the range %s..%s" % (label, live["range_start"],
                                                                              live["range_end"]))
            if view["error"] not in ("-", ""):
                problems.append("the %s time view reports the error %r" % (label, view["error"]))
        self.assertEqual([], problems, "\n".join(problems))

    def test_4_the_structure_view_shows_the_row_model(self):
        problems = []
        for index, label in ((0, "0-model"), (2, "with a model")):
            rows = self.structure.get(index)
            if rows is None:
                problems.append("the %s call printed no [STRUCTURE] reading" % label)
                continue
            if rows["identities_match"] != "1":
                problems.append("the %s structure view holds %s row(s) and the row model holds %s: the tree is"
                                " the row model, not a picture of its own" % (label, rows["rows"],
                                                                              rows["row_model_rows"]))
            if int(rows["rows"]) < 1:
                problems.append("the %s structure view holds no row at all: the scene's own rows (the project"
                                " root and the camera lane) are there whether or not it holds a model" % label)
        self.assertEqual([], problems, "\n".join(problems))

    def test_5_the_pose_cell_names_the_model_and_not_the_selection(self):
        self.assertIn(0, self.pose, "the 0-model call printed no [PROPS] reading: %s" % self.blob[-3000:])
        self.assertIn(2, self.pose, "the call with a model printed no [PROPS] reading: %s" % self.blob[-3000:])
        empty = self.pose[0]["pose_line"].strip()
        one = self.pose[2]["pose_line"].strip()
        self.assertTrue(empty, "the 0-model pose cell is empty: it has to say what is missing")
        self.assertTrue(one, "the pose cell of the scene with a model is empty: with a model and no bone"
                             " selected it says which selection is missing")
        self.assertNotEqual(empty, one,
                            "the pose cell reads %r in both worlds: the scene with no model and the scene whose"
                            " selection is empty are missing two different things, so the same sentence cannot"
                            " be the answer to both" % (empty,))

    def test_6_putting_the_empty_name_back_makes_it_red(self):
        injected = run_probe({EMPTY_NAME_INJECTION: "1"})
        self.assertEqual(injected.returncode, 0,
                         "the injected run has to stay green (the injection is a product switch, not a"
                         " crash): rc=%d\n%s" % (injected.returncode,
                                                 ((injected.stdout or "") + (injected.stderr or ""))[-3000:]))
        blocks = blocks_of(injected)
        if "window i18n" not in blocks:
            self.fail("the injected run printed no [I18N] block for the world without a model: %s"
                      % ((injected.stdout or "")[-3000:],))
        empty = state_lines(blocks["window i18n"].get("properties_state"))
        one = state_lines(self.block("window i18n after-ops").get("properties_state"))
        rows = state_rows(self.table)
        problems = []
        for index, line in enumerate(empty):
            matched = sorted(key for key, row in rows.items() if row_pattern(row).match(line))
            blank = [key for key in matched if line == emptied(rows[key])]
            if blank:
                problems.append("the 0-model properties cell #%d reads %r, which is the row %r with its value"
                                " left empty" % (index, line, blank[0]))
        self.assertTrue(problems,
                        "the empty name is back in the 0-model properties panel %r and the cell criterion is still"
                        " green: it spins on nothing (with a model it reads %r)" % (empty, one))
        self.assertIn("left empty", "\n".join(problems),
                      "the criterion went red without naming the cell it read as empty: %r" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
