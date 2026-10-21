#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""一拍到窗口的两半各占一格：交接一格、上传+画一格。

射程：这一族判两样东西 —— 相位读数的**形状**（哪一格被记了几次）与相位账的**名单**（产品自己声明的那
一串名字）。它不判墙钟：一格的毫秒只进读数，不进断言（ADR-0037 / ADR-0043）。它不读 src/ 下的任何文本。

两条臂，各顶一个方向：
  * 离屏臂：那个平台插件没有 RhiBasedRendering ⇒ 视口拿不到 RHI ⇒ 一次上传也没有、一次画也没有（产品
    自己这么讲：会话对上传账的那句拒绝写着 NOT ONE upload happens）。于是那一拍照样把这一批交到窗口
    （交接那一格记着每一拍），而"上传+画"那一格记着 0 —— 那一格不装交接。
  * 真显示臂：视口真的画了（"上传+画"那一格动了），而交接那一格仍然是一拍一次 —— 交接那一格没有把画的
    那一笔吞进去；反过来"上传+画"那一格也不超过一拍一次 —— 它没有把交接吞进去。
两臂合起来：两格各装一样东西，谁也不是另一格。

名单那一半：产品自己声明的相位名（mmdm --api-json 的 control_port.phase_fields）与四份 Python 侧的相位名
表逐字同一组（两个方向都判）：一份子集可以，但子集要写清为什么它不是整份。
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

from control_port_support import Port, run_cli   # noqa: E402

HAND_OVER_PHASE = "viewport_beat_hand_over"
UPLOAD_AND_DRAW_PHASE = "viewport_beat_upload_and_draw"
RESIDENT_PHASE = "real_time_world_advance"
ASSEMBLY_PHASE = "viewport_assembly"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

PHASES_OP = "phases"
WIDGETS_OP = "widgets"
CALLS_KEY = "calls"
MS_KEY = "ms"
DECLARED_PHASE_TABLE = "phase_fields"

#   判据不掐表：等的是产品自报的拍数（拍数够了就走，等不到由 runner 的停滞检测收走）。门槛是"至少这么
#   多拍可判"：少于这个数，"一拍一次"就无从说起。
MIN_BEATS = 5
#   相位账从八格变成九格。
PHASE_CELLS = 9

OFFSCREEN = "offscreen"
DISPLAY = "windows"

OPEN_MODEL = "mmdm.invoke_operator('open_model', path=%r)['data']" % PENDULUM_MODEL
OPEN_MOTION = "mmdm.invoke_operator('open_motion', path=%r)['data']" % PENDULUM_MOTION
SET_REAL_TIME = "mmdm.invoke_operator('set_preview', name='real-time')['data']"


def calls_of(block, name):
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return -1
    value = reading.get(CALLS_KEY)
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def handovers_of(widgets):
    value = widgets.get("handovers") if isinstance(widgets, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def declared_phase_names():
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json answered rc=%s: %s" % (proc.returncode, proc.stderr))
    payload = json.loads(proc.stdout)
    table = ((payload.get("control_port") or {}).get(DECLARED_PHASE_TABLE)) or []
    if not isinstance(table, list):
        raise AssertionError("the control port's %s is not a table of field declarations (%r)"
                             % (DECLARED_PHASE_TABLE, table))
    return [str(row.get("name") or "") for row in table if isinstance(row, dict)]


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
    if upload > beats:
        problems.append("%s: the upload-and-draw cell (%s) recorded %d call(s) while the beat ran %d time(s):"
                        " that cell holds the upload and the drawing, never the hand-over (with the hand-overs"
                        " in it, it would be charged more often than there are beats)"
                        % (label, UPLOAD_AND_DRAW_PHASE, upload, beats))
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


def phase_name_list_problems(label, names, declared, reason):
    """一份 Python 侧的相位名表与产品自己声明的那一串名字对账（两个方向都判）。"""
    problems = []
    extra = sorted(set(names) - set(declared))
    if extra:
        problems.append("%s: it names phases the declaration does not have: %s (the declaration has %s)"
                        % (label, extra, sorted(declared)))
    missing = sorted(set(declared) - set(names))
    if not missing:
        return problems
    if not str(reason or "").strip():
        problems.append("%s: it is a strict subset of the declaration (%s missing) and it does not say why it is"
                        " not the whole list" % (label, missing))
    return problems


def the_phase_name_lists():
    """四份 Python 侧的相位名表：读的是它们自己那份常量（活的，不是抄一遍的）。"""
    import test_102_command_phases
    import test_109_the_cost_stops_growing_with_the_project_size
    import test_133_the_first_windowless_host
    import session_action_cost
    return [
        ("tests/test_102_command_phases.py", test_102_command_phases.PHASE_NAMES, ""),
        ("tests/test_109_the_cost_stops_growing_with_the_project_size.py",
         test_109_the_cost_stops_growing_with_the_project_size.PHASE_NAMES, ""),
        ("benchmarks/session_action_cost.py", session_action_cost.PHASE_NAMES, ""),
        ("tests/test_133_the_first_windowless_host.py", test_133_the_first_windowless_host.WINDOW_ONLY_PHASES,
         "these are the two phases only the window thread advances; the rest of the ledger is the session's own"
         " and that host judges it there"),
    ]


class BeatWindow(object):
    """一个窗口宿主：那一拍真的在走，于是相位账里那一拍的几格都在动。"""

    def __init__(self, label, platform):
        self.platform = platform
        self.port = Port(label=label, env={"QT_QPA_PLATFORM": platform})
        if self.port.port is None:
            raise AssertionError("the %s window opened no control port at all" % platform)

    def run(self, code):
        return self.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    def open_the_session(self):
        for label, code in (("open_model", OPEN_MODEL), ("open_motion", OPEN_MOTION),
                            ("set_preview", SET_REAL_TIME)):
            answer = self.run(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run on the %s window: %s"
                                     % (label, self.platform, json.dumps(answer)))

    def phases(self):
        block = self.port.ask_json({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    def widgets(self):
        block = self.port.ask_json({"op": WIDGETS_OP}).get(WIDGETS_OP)
        return block if isinstance(block, dict) else {}

    def wait_for_beats(self, wanted):
        #   等的是产品自报的拍数，不是钟：拍数够了就走；"那个数一直不来"由 runner 的停滞检测收走。
        while calls_of(self.phases(), RESIDENT_PHASE) < wanted:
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
            window.wait_for_beats(MIN_BEATS)
        cls.offscreen_phases = cls.offscreen.phases()
        cls.display_phases = cls.display.phases()
        cls.offscreen_widgets = cls.offscreen.widgets()
        cls.display_widgets = cls.display.widgets()
        for label, block in (("the offscreen window", cls.offscreen_phases),
                              ("the display window", cls.display_phases)):
            print("[T172] %s: %s" % (label, json.dumps(
                {name: calls_of(block, name) for name in sorted(block)}, sort_keys=True)))

    @classmethod
    def tearDownClass(cls):
        for window in (getattr(cls, "offscreen", None), getattr(cls, "display", None)):
            if window is not None:
                window.close()

    def test_the_ledger_carries_nine_cells_and_the_two_halves_are_reachable_by_name(self):
        for label, block in (("the offscreen window", self.offscreen_phases),
                             ("the display window", self.display_phases)):
            self.assertEqual(len(block), PHASE_CELLS,
                             "%s: the phase ledger carries %d cell(s), not %d: %s"
                             % (label, len(block), PHASE_CELLS, sorted(block)))
            for name in (HAND_OVER_PHASE, UPLOAD_AND_DRAW_PHASE):
                self.assertIn(name, block, "%s: the ledger carries no %r cell: %s"
                              % (label, name, sorted(block)))
                reading = block[name]
                self.assertIsInstance(reading, dict, "%s: %s is not one reading: %r"
                                      % (label, name, reading))
                for key in (CALLS_KEY, MS_KEY):
                    value = reading.get(key)
                    self.assertIsInstance(value, (int, float), "%s: %s.%s is not a number: %r"
                                          % (label, name, key, value))
                    self.assertIsNot(value, True, "%s: %s.%s is a boolean: %r"
                                     % (label, name, key, value))
        declared = declared_phase_names()
        self.assertEqual(sorted(declared), sorted(self.display_phases),
                         "the declaration and the reading name different phases: %s vs %s"
                         % (sorted(declared), sorted(self.display_phases)))
        print("[T172] the declaration names these phases: %s" % json.dumps(sorted(declared)))

    def test_the_two_cells_hold_one_thing_each(self):
        problems = two_cells_problems("the display window", self.display_phases, True)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = two_cells_problems("the offscreen window", self.offscreen_phases, False)
        self.assertEqual(problems, [], "\n".join(problems))
        for label, block, widgets in (("the display window", self.display_phases, self.display_widgets),
                                      ("the offscreen window", self.offscreen_phases, self.offscreen_widgets)):
            beats = calls_of(block, RESIDENT_PHASE)
            handovers = handovers_of(widgets)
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

    def test_the_phase_name_lists_move_with_the_declaration(self):
        declared = declared_phase_names()
        problems = []
        for label, names, reason in the_phase_name_lists():
            problems += phase_name_list_problems(label, names, declared, reason)
            missing = sorted(set(declared) - set(names))
            if missing:
                print("[T172] %s is a strict subset of the declaration (%s missing): %s"
                      % (label, missing, reason))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_list_with_a_name_the_declaration_does_not_have_turns_that_criterion_red(self):
        declared = declared_phase_names()
        control = phase_name_list_problems("the whole list", declared, declared, "")
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = list(declared) + ["viewport_beat_present"]
        problems = phase_name_list_problems("a list with a name the declaration does not have",
                                            broken, declared, "")
        self.assertTrue(problems, "a list that names a phase the declaration does not have is judged as fine")
        self.assertIn("viewport_beat_present", "\n".join(problems),
                      "when it goes red it has to name the name it judged: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
