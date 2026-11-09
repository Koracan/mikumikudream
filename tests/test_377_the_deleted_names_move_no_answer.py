#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（那个程序的 python 入口，离屏平台），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""产品不再读那几条注入：把它们的名字放进环境里，一扇窗口的答案一格都不动。

一条窗口进程，五个调用（set_frame / add_model / open_motion / set_frame / select_bone），每一条之后点名一张
画面（探针不踢拍：要画面的人在脚本里点名 beat_viewport），启动时环境里带着五条已经删掉的名字（同步那一半、0x0
视口、控件像素、没有模型时的空名字、关窗那一问）。判两件事：

一、那几条名字在这一跑里什么都没动：每一步之后 [PROPS] / [TIME-VIEW] / [PIXELS] 那三格 matched 都是 1
   （控件那一侧与状态那一侧是同一个答案、装配是按控件自己那一对像素装出来的），0 份模型那一块属性面板的
   状态格里每一行都是本语言目录里 prop.state.* 的某一行填上取值 —— 没有一行把取值留空。产品也不为这些
   名字打一行字：那一跑的输出里不出现其中任何一个名字。
二、反证：把同一条读数的某一格改坏（matched 由 1 改成 0；0 份模型那一格换成目录自己那一行少了 %1 的样子），
   判读必须红并点名那一格。坏法由这一跑自己的真读数拼出来，产品里没有把答案写坏的那条分支。

不读 src/ 下的任何文本，不取钟、不 sleep、不轮询；期望值写在子判据那边的目录里（属性面板那几行由
tests/test_286_a_session_with_no_model_reads_the_same.py 的同一套判读拿来，两处不各写一份）。
"""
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
from test_286_a_session_with_no_model_reads_the_same import (  # noqa: E402
    blocks_of, cell_problems, emptied_the_first_value, read_catalog, state_lines, state_rows)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t377-the-deleted-names-move-no-answer")

LANGUAGE = "zh"
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
SELECTED_BONE = 1
FAR_FRAME = 5

#: 这一批从产品里删掉的那五条名字，与它们当初被设成什么（判据原先就是这样起那两个窗口的）。
DELETED_NAMES = {
    "MMDM_WINDOW_SYNC_HALF": "off",
    "MMDM_WINDOW_ZERO_VIEWPORT": "1",
    "MMDM_VIEWPORT_IGNORE_GEOMETRY": "1",
    "MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME": "1",
    "MMDM_QUIT_PROMPT": "off",
}

THE_FLUSH = "mmdm.invoke_operator('beat_viewport')"

#   这一跑的五条调用，与每一条之后点名的那一张画面：探针不踢拍，要画面的人在脚本里点名 beat_viewport，于是
#   "这一步之后画面是这一步的样子"是一条写调用加一次 beat_viewport 之后的事。版式在那一次 beat_viewport 里头还会再排
#   一轮：选骨把属性面板那一块换掉，控件那一对像素就在这一次 beat_viewport 里变宽，而这一次装配是照变宽之前那一
#   对装的（matched=0 说的是这件事，不是控件与状态给了两个答案）。所以那一处点名两次：第一次排的是版式
#   （AT["settle"]），第二次装的才是控件此刻那一对；判据只判第二次起的每一步。
THE_CALLS = (
    ("frame", "mmdm.invoke_operator('set_frame', frame=0)"),
    ("add_model", "mmdm.invoke_operator('add_model', path=%r)" % MODEL),
    ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)" % MOTION),
    ("far_frame", "mmdm.invoke_operator('set_frame', frame=%d)" % FAR_FRAME),
    ("select_bone", "mmdm.invoke_operator('select_bone', index=%d)" % SELECTED_BONE),
)
LAYOUT_SHIFTS = ("select_bone",)

#   第一条 beat_viewport 点名的是开场那一张（空工程自己那一帧）：在那之前手里一张画面都还没有。
SCRIPT_LINES = [THE_FLUSH]
AT = {}
for _name, _call in THE_CALLS:
    AT[_name] = len(SCRIPT_LINES)
    SCRIPT_LINES.append(_call)
    if _name in LAYOUT_SHIFTS:
        AT["settle"] = len(SCRIPT_LINES)
        SCRIPT_LINES.append(THE_FLUSH)
    AT[_name + "_picture"] = len(SCRIPT_LINES)
    SCRIPT_LINES.append(THE_FLUSH)
SETTLE = AT["settle"]
SCRIPT = "import mmdm\n" + "".join(line + "\n" for line in SCRIPT_LINES)

PROPS = re.compile(r"^\[PROPS\] window op (?P<index>\d+) bone=-?\d+ name='.*?' frame=-?\d+ has_bone=[01]"
                   r" fields=\d+ matched=(?P<matched>[01]) ")
TIME_VIEW = re.compile(r"^\[TIME-VIEW\] window op (?P<index>\d+) cursor=-?\d+ frame=-?\d+"
                       r" session_frame=-?\d+ matched=(?P<matched>[01]) ")
PIXELS = re.compile(r"^\[PIXELS\] window op (?P<index>\d+) widget=(?P<w>\d+)x(?P<h>\d+)"
                    r" assembly=(?P<aw>\d+)x(?P<ah>\d+) matched=(?P<matched>[01]) ")


def write_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "t377-script.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    return path


def run_probe():
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_UI_LANG"] = LANGUAGE
    for name in ("MMDM_I18N_CATALOG", "MMDM_UI_LANG_CLICKS", "MMDM_FILE_DIALOG_ANSWERS"):
        variables.pop(name, None)
    for name, value in DELETED_NAMES.items():
        variables[name] = value
    argv = [environment.exe, "python", "--profile", "none", "--script", write_script()]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=variables, cwd=ROOT)


def matched_cells(text):
    """那三族读数各自的 matched 那一格 -> [(行名, 序号, 那一格)]。"""
    cells = []
    for line in (text or "").splitlines():
        for name, pattern in (("PROPS", PROPS), ("TIME-VIEW", TIME_VIEW), ("PIXELS", PIXELS)):
            match = pattern.match(line.strip())
            if match is not None:
                cells.append((name, int(match.group("index")), match.group("matched")))
    return cells


def matched_problems(cells):
    """每一格 matched 都得是 1 -> [点名的行]。"""
    problems = []
    if not cells:
        return ["that run printed no [PROPS] / [TIME-VIEW] / [PIXELS] row at all: this criterion would spin on"
                " nothing"]
    for name, index, matched in cells:
        if matched != "1":
            problems.append("[%s] window op %d reports matched=%s: the widget side and the state side are two"
                            " different answers there (the cursor, the pose fields or the pixel pair the"
                            " assembly was built for is not the session's own)" % (name, index, matched))
    return problems


def named_problems(text):
    """产品不许为那几条名字打一行字 -> [点名的行]。"""
    problems = []
    for line in (text or "").splitlines():
        for name in DELETED_NAMES:
            if name in line:
                problems.append("this run names %s: %s" % (name, line.strip()[:200]))
    return problems


def the_two_worlds(blocks):
    return [("0-model", (blocks.get("window i18n") or {}).get("properties_state")),
            ("with a model", (blocks.get("window i18n after-ops") or {}).get("properties_state"))]


def left_behind(cells):
    """把 [TIME-VIEW] 那一族最后一格由 1 改成 0：那一格本来就是"控件停在旧读数上"的样子。"""
    doctored = list(cells)
    for position in range(len(doctored) - 1, -1, -1):
        name, index, _matched = doctored[position]
        if name == "TIME-VIEW":
            doctored[position] = (name, index, "0")
            return doctored
    return doctored


class TheDeletedNamesMoveNoAnswerTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe()
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        if cls.proc.returncode != 0:
            raise AssertionError("the probe has to be green with those names in its environment: rc=%d\n%s"
                                 % (cls.proc.returncode, cls.blob[-4000:]))
        cls.blocks = blocks_of(cls.proc)
        cls.rows = state_rows(read_catalog())
        cls.cells = matched_cells(cls.proc.stdout)
        cls.worlds = the_two_worlds(cls.blocks)

    def judged(self):
        """判的是每一步那三格，去掉排版式的那一次 beat_viewport：那一格 matched 说的是"版式在 beat_viewport 里头又排了一
        轮"，不是控件与状态给了两个答案（见 THE_CALLS 上面那一段）。"""
        return [cell for cell in self.cells if cell[1] != SETTLE]

    def test_every_matched_cell_and_every_properties_cell_says_the_session(self):
        problems = matched_problems(self.judged()) + cell_problems(self.worlds, self.rows)
        self.assertEqual(problems, [], "\n".join(problems))
        steps = sorted(set(index for _name, index, _matched in self.cells))
        self.assertEqual(steps, list(range(len(SCRIPT.splitlines()) - 1)),
                         "this run read %d step(s) %r and its script has %d calls: every call has to be read"
                         % (len(steps), steps, len(SCRIPT.splitlines()) - 1))
        for name in ("PROPS", "TIME-VIEW", "PIXELS"):
            read = sorted(index for kind, index, _matched in self.cells if kind == name)
            self.assertEqual(len(read), len(steps), "[%s] was not read after every call (%r / %r)"
                             % (name, read, steps))
        settle = [cell for cell in self.cells if cell[1] == SETTLE]
        print("[T377] %d matched cell(s) judged, %d left to the layout round (op %d: %r), %d properties cell(s)"
              " over %d call(s) with %r set"
              % (len(self.judged()), len(self.cells) - len(self.judged()), SETTLE, settle,
                 sum(len(state_lines(text)) for _label, text in self.worlds), len(steps), sorted(DELETED_NAMES)))
        self.assertEqual(named_problems(self.blob), [],
                         "the product still names one of those switches:\n%s" % "\n".join(named_problems(self.blob)))

    def test_an_answer_left_behind_goes_red_and_names_the_cell(self):
        self.assertEqual(matched_problems(self.judged()), [], "the arm this counter-proof doctors is red to begin"
                                                              " with")
        doctored = left_behind(self.judged())
        self.assertNotEqual(doctored, self.judged(), "the doctored reading is the very same reading: nothing was"
                                                     " filled wrong")
        problems = matched_problems(doctored)
        self.assertTrue(problems, "a widget side left on the step before went green: %r" % (doctored,))
        named = "\n".join(problems)
        self.assertIn("TIME-VIEW", named, "the red has to name the reading it found: %s" % named[:800])
        print("[T377] counter-proof arm (one matched cell left behind): red as it must be -- %s" % named[:700])
        #   另一半：0 份模型那一格里取值被抽掉（那一行还是目录自己的句子），属性面板那条判读必须点名它。
        empty = state_lines(self.worlds[0][1])
        emptied, key = emptied_the_first_value(empty, self.rows)
        self.assertIsNotNone(emptied, "not one cell of the 0-model panel carries a value this counter-proof can"
                                      " empty: %r" % (empty,))
        cell_red = cell_problems([(self.worlds[0][0], "|".join(emptied)), self.worlds[1]], self.rows)
        self.assertTrue(cell_red, "the value of %r is gone and the properties criterion is still green" % key)
        self.assertIn("left empty", "\n".join(cell_red),
                      "the red has to name the cell it read as empty: %s" % "\n".join(cell_red)[:800])


if __name__ == "__main__":
    unittest.main(verbosity=2)
