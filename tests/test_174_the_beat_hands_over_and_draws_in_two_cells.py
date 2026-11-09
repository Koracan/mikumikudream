#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""一拍到窗口的两半各占一格：交接一格、上传+画一格。

射程：这一族判两样东西 —— 相位读数的形状（哪一格被记了几次），以及那个宿主到底画了没有（drew）。
它不判墙钟：一格的毫秒只进读数，不进断言（/）。它不读 src 下的任何文本。

两条臂，各顶一个方向：
  * 离屏臂：那个平台插件没有 RhiBasedRendering ⇒ 视口拿不到 RHI ⇒ 一次上传也没有、一次画也没有（产品
    自己这么讲：会话对上传账的那句拒绝写着 NOT ONE upload happens）。于是那一拍照样把这一批交到窗口
    （交接那一格记着每一拍），而"上传+画"那一格记着 0 —— 那一格不装交接。
  * 真显示臂：视口真的画了（"上传+画"那一格动了），而交接那一格仍然是一拍一次 —— 交接那一格没有把画的
    那一笔吞进去。
两臂合起来：两格各装一样东西，谁也不是另一格。

判的是"点名之后那一段"：读数两头相减（起点是点名外观那一刻）。原来判的是从进程起来到读过的那一整段累计
—— 那一段把"打开夹具"也算进去了，而那时候这扇窗口手里还没有一批可交；产品改成"没人点名外观就不装配、不交、
被驱动那一侧也不推世界"之后，那一段里两格本来就是 0，累计判法会把 0 与拍数之比读成"这一拍没交"。起点之后
那一段判的仍然是同一件事（一拍一次交接、一拍一次装配），它不是弱化：起点由产品自己的读数给（点名的读数），
不是掐表，也不是把门槛放松。

"上传+画"那一格不判上限（从前判"一拍最多记一次"）：这一格的记账落在这一拍之后的那次画里（交下去只是排队
重画），所以读的那一刻它可能还差最后一拍没画完；而上限判的是一个随"读落在哪一刻"变的总数 —— 那不是产品的
事实。留下的是它两头的定向：一个像素都没画的宿主上必须是 0（那说明它没装交接），真画了的宿主上至少记过一次。
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools"), os.path.join(ROOT, "benchmarks")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code   # noqa: E402
from door_support import door_script   # noqa: E402

HAND_OVER_PHASE = "viewport_beat_hand_over"
UPLOAD_AND_DRAW_PHASE = "viewport_beat_upload_and_draw"
RESIDENT_PHASE = "real_time_world_advance"
ASSEMBLY_PHASE = "viewport_assembly"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

PHASES_READ = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']\n"
#   窗口自己数的交接住在画面那一侧：beat_viewport 的答案答它（控件那一侧一格都没有）。
FLUSH_READ = "import mmdm\nresult = mmdm.invoke_operator('beat_viewport')['data']\n"
CALLS_KEY = "calls"
MS_KEY = "ms"

#   判据不掐表：等的是产品自报的拍数（拍数够了就走，等不到由 runner 的停滞检测收走）。门槛是"至少这么
#   多拍可判"：少于这个数，"一拍一次"就无从说起。
MIN_BEATS = 5

OFFSCREEN = "offscreen"
DISPLAY = "windows"

DOOR = door_script(PENDULUM_MODEL, PENDULUM_MOTION)
#   这一拍推的是物理世界：离屏那一臂出生的档位是 none（宿主形状推出来的），所以它自己把物理开起来。
SWITCH_PHYSICS_ON = "mmdm.invoke_operator('switch_physics', on='on')['data']"
SET_REAL_TIME = "mmdm.invoke_operator('set_preview', name='real-time')['data']"
#   这一拍的两格只有在这扇窗口手里有一批之后才有得可记：点名外观是那一步（打开夹具不是）。
#   所以"一拍一次"在点名之后那一段上判（读数两头相减），与"这一拍真的在走"是同一段。
NAME_THE_APPEARANCE = "mmdm.invoke_operator('appearance')['data']"

PHASE_CELLS = (RESIDENT_PHASE, ASSEMBLY_PHASE, HAND_OVER_PHASE, UPLOAD_AND_DRAW_PHASE)


def ran(answer):
    return answer.get("status") == "ok"


def calls_of(block, name):
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return -1
    value = reading.get(CALLS_KEY)
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def beat_handovers_of(widgets):
    value = widgets.get("beat_handovers") if isinstance(widgets, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def phase_delta(base, after):
    """把"点名之后那一段"取出来：读数是累计的，先点名外观再起表，减掉点名那一刻的那一份。"""
    delta = {}
    for name in PHASE_CELLS:
        before = calls_of(base, name)
        now = calls_of(after, name)
        #   一头读不到就整格读不到：拿 0 顶上去会把这个格判成"动了 0 次"。
        delta[name] = {CALLS_KEY: (now - before) if (before >= 0 and now >= 0) else -1, MS_KEY: 0.0}
    return delta


def two_cells_problems(label, phases, drew):
    """一拍到窗口的两格：交接一格、上传+画一格。

    phases: 那一段里相位账的读数（按名字取的格）。
    drew:   这个宿主上视口真的画了（真显示那一臂为真、离屏那一臂为假）。
    """
    problems = []
    for name in (RESIDENT_PHASE, ASSEMBLY_PHASE, HAND_OVER_PHASE, UPLOAD_AND_DRAW_PHASE):
        if not isinstance(phases.get(name), dict):
            problems.append("%s: the ledger carries no %s cell at all (it carries %s): the readings are taken"
                            " by name, so a name that is not there is a reading that is not there"
                            % (label, name, sorted(phases)))
    if problems:
        return problems
    beats = calls_of(phases, RESIDENT_PHASE)
    assembly = calls_of(phases, ASSEMBLY_PHASE)
    hand_over = calls_of(phases, HAND_OVER_PHASE)
    upload = calls_of(phases, UPLOAD_AND_DRAW_PHASE)
    if beats < MIN_BEATS:
        problems.append("%s: the beat (%s) ran %d time(s): this criterion judges 'one charge per beat', so it"
                        " needs at least %d beats to judge anything" % (label, RESIDENT_PHASE, beats, MIN_BEATS))
    if assembly != beats:
        problems.append("%s: the assembly (%s) ran %d time(s) while the beat (%s) ran %d time(s): one beat is"
                        " exactly one assembly" % (label, ASSEMBLY_PHASE, assembly, RESIDENT_PHASE, beats))
    if hand_over != beats:
        problems.append("%s: the hand-over cell (%s) recorded %d call(s) while the beat ran %d time(s): that"
                        " cell is charged once per beat and holds the hand-over and nothing else (a cell that"
                        " also held the upload-and-draw would be charged more than once per beat whenever the"
                        " batch really was drawn)" % (label, HAND_OVER_PHASE, hand_over, beats))
    if drew and upload < 1:
        problems.append("%s: the upload-and-draw cell (%s) recorded not one call although this window really"
                        " drew: the exclusion between the two cells cannot be judged here"
                        % (label, UPLOAD_AND_DRAW_PHASE))
    if not drew and upload != 0:
        problems.append("%s: the upload-and-draw cell (%s) recorded %d call(s) although this host's viewport"
                        " never drew a pixel (the offscreen platform gets no RHI, so no upload and no draw"
                        " happen): that cell must be empty here"
                        % (label, UPLOAD_AND_DRAW_PHASE, upload))
    return problems


class BeatWindow(object):
    """一个窗口宿主：那一拍真的在走，于是相位账里那一拍的几格都在动。"""

    def __init__(self, label, platform):
        self.platform = platform
        self.port = Port(label=label, env={"QT_QPA_PLATFORM": platform})
        if self.port.port is None:
            raise AssertionError("the %s window opened no control port at all" % platform)

    def run(self, code):
        return run_code(self.port.port, "import mmdm\n" + code)

    def open_the_session(self):
        for label, code in (("the door", DOOR), ("switch_physics on", SWITCH_PHYSICS_ON),
                            ("set_preview", SET_REAL_TIME), ("the appearance", NAME_THE_APPEARANCE)):
            answer = self.run(code)
            if not ran(answer):
                raise AssertionError("%s did not run on the %s window: %s"
                                     % (label, self.platform, json.dumps(answer)))

    def phases(self):
        block = run_code(self.port.port, PHASES_READ).get("result")
        return block if isinstance(block, dict) else {}

    def picture(self):
        block = run_code(self.port.port, FLUSH_READ).get("result")
        return block if isinstance(block, dict) else {}

    def wait_for_beats(self, wanted, from_beats=0):
        #   等的是产品自报的拍数，不是钟：拍数够了就走；"那个数一直不来"由 runner 的停滞检测收走。
        while calls_of(self.phases(), RESIDENT_PHASE) - from_beats < wanted:
            pass

    def close(self):
        self.port.close()


class TheBeatHandsOverAndDrawsInTwoCellsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.offscreen = BeatWindow("t172-offscreen", OFFSCREEN)
        cls.display = BeatWindow("t172-display", DISPLAY)
        for window in (cls.offscreen, cls.display):
            window.open_the_session()
        #   两头的读数：点名外观那一刻是起点（此前这扇窗口手里一批都没有，这一拍不推世界也不装配，所以
        #   那一段里两格都是 0），"一拍一次"在起点之后那一段上判。
        #   画面那一份先读：它自己泵一拍，所以两头各读一次，两头的读数落在同一把尺上。
        cls.offscreen_base_widgets = cls.offscreen.picture()
        cls.display_base_widgets = cls.display.picture()
        cls.offscreen_base_phases = cls.offscreen.phases()
        cls.display_base_phases = cls.display.phases()
        for window, base_phases in ((cls.offscreen, cls.offscreen_base_phases),
                                    (cls.display, cls.display_base_phases)):
            window.wait_for_beats(MIN_BEATS, calls_of(base_phases, RESIDENT_PHASE))
        cls.offscreen_phases = phase_delta(cls.offscreen_base_phases, cls.offscreen.phases())
        cls.display_phases = phase_delta(cls.display_base_phases, cls.display.phases())
        cls.offscreen_widgets = cls.offscreen.picture()
        cls.display_widgets = cls.display.picture()
        for label, block in (("the offscreen window", cls.offscreen_phases),
                              ("the display window", cls.display_phases)):
            print("[T172] %s: %s" % (label, json.dumps(
                {name: calls_of(block, name) for name in sorted(block)}, sort_keys=True)))

    @classmethod
    def tearDownClass(cls):
        for window in (getattr(cls, "offscreen", None), getattr(cls, "display", None)):
            if window is not None:
                window.close()

    def test_the_two_cells_hold_one_thing_each(self):
        problems = two_cells_problems("the display window", self.display_phases, True)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = two_cells_problems("the offscreen window", self.offscreen_phases, False)
        self.assertEqual(problems, [], "\n".join(problems))
        for label, block, widgets, base_widgets in (
                ("the display window", self.display_phases, self.display_widgets, self.display_base_widgets),
                ("the offscreen window", self.offscreen_phases, self.offscreen_widgets,
                 self.offscreen_base_widgets)):
            beats = calls_of(block, RESIDENT_PHASE)
            handed = beat_handovers_of(widgets)
            started = beat_handovers_of(base_widgets)
            handovers = (handed - started) if (handed >= 0 and started >= 0) else -1
            self.assertGreaterEqual(handovers, beats,
                                    "%s: the window was handed the world %d time(s) while the beat ran %d"
                                    " time(s): the hand-over cell is charged once per beat, so the window's"
                                    " own hand-over count cannot be smaller than the number of beats"
                                    % (label, handovers, beats))

    def test_a_ledger_with_the_two_cells_merged_turns_that_criterion_red(self):
        control = two_cells_problems("the display window", self.display_phases, True)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        beats = calls_of(self.display_phases, RESIDENT_PHASE)
        merged = dict(self.display_phases)
        merged[HAND_OVER_PHASE] = {CALLS_KEY: 2 * beats, MS_KEY: 0.0}
        merged.pop(UPLOAD_AND_DRAW_PHASE, None)
        problems = two_cells_problems("a ledger whose two cells are one", merged, True)
        self.assertTrue(problems, "a ledger where the two cells are merged into one is judged as fine")
        self.assertIn(UPLOAD_AND_DRAW_PHASE, "\n".join(problems),
                      "when it goes red it has to name the cell that is missing: %s" % problems)
        doubled = dict(self.display_phases)
        doubled[HAND_OVER_PHASE] = {CALLS_KEY: 2 * beats, MS_KEY: 0.0}
        problems = two_cells_problems("a ledger whose hand-over cell swallowed the drawing", doubled, True)
        self.assertTrue(problems, "a hand-over cell charged twice per beat is judged as fine")
        self.assertIn(HAND_OVER_PHASE, "\n".join(problems),
                      "when it goes red it has to name the cell it judged: %s" % problems)
        print("[T172] counter-proof arm: red as it must be -- %s" % "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
