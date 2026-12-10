#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 盒子与菜单行都住在窗口进程里，只有从窗口那一头开才判得出一次调用与一台盒子。
"""物理配置那台弹窗：四个量各一次算子调用、拖拽走候选、这一次预滚的读数，以及菜单行只开一台。

三臂：纯函数在命令行上驱动（不开窗口），盒子在有会话的窗口进程里按它自己的手势走一遍，菜单行经那一行触发。
"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import menu_row_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import run_cli, window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402

TMP = tmp_root.tmp_dir("t168-the-physics-configuration-box")
MARK = "[T168] "
ROW = "mmdm_action_physics_config"
MODELS = [os.path.join(ROOT, "assets", "fixtures", stem + ".pmx") for stem in ("collision-pair",
                                                                               "collision-pair.b")]
MOTION = os.path.join(ROOT, "assets", "fixtures", "collision-pair.vmd")
ALREADY_OPEN = "a physics configuration box is already open"
NOBODY = "nobody could answer it"

PLAN_DRIVER = """
import json

from mmdm_edit import physics_config_dialog

MARK = __MARK__
READING = {'preroll_seed': 'stance', 'preroll_blend_steps': 120, 'preroll_hold_steps': 30,
           'preroll_curve': [53, 0, 74, 127], 'preroll_source': 'document',
           'models': [{'position': 0, 'identity': '#1', 'name': 'Miku', 'master_bone': 'center'}]}
PROFILE = dict(READING, preroll_source='profile')
DRAFT = {'seed': 'stance', 'blend_steps': 120, 'hold_steps': 30, 'curve': [53, 0, 74, 127]}
WORLD = {'preroll': {'recorded': True, 'steps': 150, 'dynamic_bodies': 12,
                     'max_linear_velocity': 0.0042, 'max_angular_velocity': 0.11,
                     'max_step_displacement': 1.5e-05}}


def asked(reading, draft, action=physics_config_dialog.WRITE):
    call, problem = physics_config_dialog.plan(reading, draft, action)
    return {'call': None if call is None else [call[0], call[1]],
            'problem': None if problem is None else [problem[0], list(problem[1])]}


out = {'unchanged': asked(READING, DRAFT),
       'a_length_moved': asked(READING, dict(DRAFT, blend_steps=200)),
       'a_curve_moved': asked(READING, dict(DRAFT, curve=[20, 20, 107, 107])),
       'a_seed_taken': asked(READING, dict(DRAFT, seed='rest')),
       'an_unswept_length_is_no_change': asked(dict(READING, preroll_seed='start_frame_pose',
                                                    preroll_blend_steps=0),
                                              dict(DRAFT, seed='start_frame_pose', blend_steps=120)),
       'a_seed_that_is_not_one': asked(READING, dict(DRAFT, seed='standing')),
       'a_length_below_zero': asked(READING, dict(DRAFT, hold_steps=-1)),
       'a_length_that_is_no_number': asked(READING, dict(DRAFT, blend_steps='120')),
       'a_curve_out_of_range': asked(READING, dict(DRAFT, curve=[53, 0, 74, 200])),
       'a_curve_of_three': asked(READING, dict(DRAFT, curve=[53, 0, 74])),
       'reset_of_a_document': asked(READING, DRAFT, physics_config_dialog.RESET),
       'reset_of_a_profile': asked(PROFILE, DRAFT, physics_config_dialog.RESET),
       'hold': asked(READING, dict(DRAFT, curve=[20, 20, 107, 107]), physics_config_dialog.HOLD),
       'drop': asked(READING, DRAFT, physics_config_dialog.DROP),
       'readout': [list(row) for row in physics_config_dialog.readout(READING, WORLD)],
       'readout_without_a_world': [list(row) for row in physics_config_dialog.readout(
           READING, {'preroll': {'recorded': False}})]}
print(MARK + json.dumps(out, ensure_ascii=False))
"""

BOX_DRIVER = face_prelude() + """
import json
import os

import mmdm
from mmdm_edit import physics_config_dialog as dialog
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox

MARK = __MARK__
MODELS = __MODELS__
MOTION = __MOTION__
out = {}
called = []
_invoke = mmdm.invoke_operator


def invoke(name, **params):
    called.append({'name': name, 'params': json.loads(json.dumps(params))})
    return _invoke(name, **params)


mmdm.invoke_operator = invoke


def _beat():
    from mmdm import window
    width, height = window.viewport_canvas()
    _invoke('beat', width=width, height=height)


def names(entries):
    return [one['name'] for one in entries]


def the_cells():
    state = _invoke('state')['data']
    return [state['preroll_seed'], state['preroll_blend_steps'], state['preroll_hold_steps'],
            state['preroll_curve'], state['preroll_source']]


def the_world():
    _beat()
    return _invoke('world_diagnostics')['data']


def history():
    state = _invoke('state')['data']
    return [state['undo_depth'], state['undo_cursor']]


def a_handle(curve):
    answer = _invoke('curve_plot', curve=curve, extent=(240, 240))['data']
    return answer['point1']['x'], answer['point1']['y']


mmdm.invoke_operator('new_project')
for path in MODELS:
    mmdm.invoke_operator('add_model', path=path)
mmdm.invoke_operator('select_row', row='model:0')
mmdm.invoke_operator('open_motion', path=MOTION)
mmdm.invoke_operator('set_frame', frame=7)

opened = _invoke('state')['data']
world_at_open = the_world()
box = dialog.PhysicsConfigDialog(opened, world_at_open)
out['opened'] = {'caption': box.windowTitle(),
                 'seeds': [box._seed.itemData(at) for at in range(box._seed.count())],
                 'seed': box._seed.currentData(),
                 'lengths': [box._blend.value(), box._hold.value()],
                 'curve': box._curve.curve(),
                 'numbers': box._numbers.text(),
                 'cells': the_cells(),
                 'reset_enabled': box._reset.isEnabled(),
                 'rows': [list(row) for row in dialog.readout(opened, world_at_open)],
                 'items': box._readout.count(),
                 'models': [[one['identity'], one['master_bone']] for one in opened['models']],
                 'steps': world_at_open['preroll']['steps'],
                 'residuals': [world_at_open['preroll'][name] for name in
                               ('max_linear_velocity', 'max_angular_velocity', 'max_step_displacement')]}

del called[:]
box._blend.setValue(box._blend.value() + 40)
box._blend.editingFinished.emit()
out['a_length'] = {'called': called[:], 'cells': the_cells(), 'history': history()}
out['a_length']['checkpoint'] = _invoke('push_checkpoint', label='a length')['data']
mmdm.invoke_operator('undo')
out['a_length']['undone'] = the_cells()

again = dialog.PhysicsConfigDialog(_invoke('state')['data'], the_world())
out['again'] = {'seed': again._seed.currentData(), 'lengths': [again._blend.value(), again._hold.value()],
                'curve': again._curve.curve()}
again.deleteLater()

curve_at_open = the_cells()[3]
builds = the_world()['world_builds']
x, y = a_handle(curve_at_open)
del called[:]
box._curve.press_at(x, y)
box._curve.drag_at(x + 10, y - 20)
out['a_drag'] = {'called': called[:], 'cells': the_cells(), 'widget': box._curve.curve(),
                 'builds': [builds, the_world()['world_builds']]}
del called[:]
box._curve.drag_at(x + 18, y - 30)
box._curve.release_at(x + 18, y - 30)
out['a_land'] = {'called': called[:], 'cells': the_cells(), 'widget': box._curve.curve(),
                 'numbers': box._numbers.text(), 'history': history()}
out['a_land']['checkpoint'] = _invoke('push_checkpoint', label='a drag')['data']

landed = the_cells()[3]
before_a_cancel = the_cells()
x, y = a_handle(landed)
del called[:]
box._curve.press_at(x, y)
box._curve.drag_at(x - 10, y + 20)
out['a_cancel'] = {'during': called[:], 'held': box._curve.curve()}
box.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
out['a_cancel']['dropped'] = called[len(out['a_cancel']['during']):]
out['a_cancel']['cells'] = the_cells()
out['a_cancel']['widget'] = box._curve.curve()
out['a_cancel']['same'] = the_cells() == before_a_cancel

box.show()
QApplication.processEvents()


def focus_slot():
    one = QApplication.focusWidget()
    for name, widget in (('blend', box._blend), ('hold', box._hold), ('seed', box._seed),
                         ('reset', box._reset), ('readout', box._readout), ('curve', box._curve)):
        if one is widget:
            return name
    return None if one is None else type(one).__name__


the_close = box.findChildren(QDialogButtonBox)[0].button(QDialogButtonBox.Close)
out['the_buttons'] = {'reset_auto_default': box._reset.autoDefault(),
                      'reset_is_default': box._reset.isDefault(),
                      'close_auto_default': the_close.autoDefault(), 'close_is_default': the_close.isDefault()}


def a_return_on(widget):
    del called[:]
    before = the_cells()
    QTest.keyClick(widget, Qt.Key_Return)
    return {'called': names(called), 'same': the_cells() == before, 'cells': the_cells(),
            'open': box.isVisible(), 'reason': box._reason.text(), 'focus': focus_slot()}


out['enter_elsewhere'] = {
    'arms': dict((name, a_return_on(widget)) for name, widget in
                 (('dialog', box), ('readout', box._readout), ('curve', box._curve), ('seed', box._seed))),
    'source': the_cells()[4], 'reset_enabled': box._reset.isEnabled(), 'open': box.isVisible()}

del called[:]
box._blend.setFocus()
out['enter_in_a_length'] = {'focused_before': focus_slot(), 'typed': box._blend.value() + 40}
box._blend.setValue(out['enter_in_a_length']['typed'])
QTest.keyClick(box._blend, Qt.Key_Return)
out['enter_in_a_length'].update({'called': names(called), 'cells': the_cells(), 'reason': box._reason.text(),
                                 'blend_has_focus': box._blend.hasFocus(), 'focus': focus_slot(),
                                 'open': box.isVisible()})

del called[:]
box._reset.click()
out['a_reset'] = {'called': called[:], 'cells': the_cells(), 'enabled': box._reset.isEnabled(),
                  'lengths': [box._blend.value(), box._hold.value()], 'curve': box._curve.curve()}

shown = {}
words = {}
for language in ('zh', 'en'):
    face.data('set_language', language=language)
    os.reload_environ()
    a_box = dialog.PhysicsConfigDialog(_invoke('state')['data'], the_world())
    shown[language] = {'caption': a_box.windowTitle(), 'source': a_box._source.text(),
                       'seeds': [a_box._seed.itemText(at) for at in range(a_box._seed.count())],
                       'labels': [a_box._blend.parentWidget().layout().itemAtPosition(row, 0).widget().text()
                                  for row in (1, 2)],
                       'rows': [a_box._readout.item(at).text() for at in range(a_box._readout.count())]}
    words[language] = dialog.words()
    a_box.deleteLater()
out['shown'] = shown
out['words'] = words
print(MARK + json.dumps(out, ensure_ascii=False))
"""

_READINGS = {}


def _a_driver(name, source, **cells):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".py")
    text = source.replace("__MARK__", repr(MARK))
    for key, value in cells.items():
        text = text.replace("__%s__" % key.upper(), repr(value))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def _the_line(text):
    for line in (text or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


def the_plan_arm():
    if "plan" not in _READINGS:
        proc = run_cli("python", _a_driver("the-plan", PLAN_DRIVER), env=dict(os.environ))
        reading = _the_line(proc.stdout)
        if reading is None:
            raise AssertionError("the plan driver ended on %r: %s"
                                 % (proc.returncode, ((proc.stderr or "") + (proc.stdout or ""))[-1600:]))
        _READINGS["plan"] = reading
    return _READINGS["plan"]


def the_box_arm():
    if "box" not in _READINGS:
        environment = gui_environment()
        driver = _a_driver("the-box", BOX_DRIVER, models=MODELS, motion=MOTION)
        environ = window_environment()
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["MMDM_DATA_DIR"] = os.path.dirname(os.path.abspath(environment.exe))
        proc = subprocess.run([environment.exe, "python", driver], cwd=ROOT, env=environ,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        reading = _the_line(proc.stdout)
        if reading is None:
            raise AssertionError("the box driver ended on %r: %s"
                                 % (proc.returncode, ((proc.stderr or "") + (proc.stdout or ""))[-1600:]))
        _READINGS["box"] = reading
    return _READINGS["box"]


def a_row(dialog=None, answer=None, probe="", before=""):
    return menu_row_support.run_row(ROW, dialog, answer, probe, before)


_OPEN_BOX = """
from mmdm_edit import physics_config_dialog
from mmdm import window

_beat_width, _beat_height = window.viewport_canvas()
_invoke('beat', width=_beat_width, height=_beat_height)
the_open_box = physics_config_dialog.PhysicsConfigDialog(_invoke('state')['data'],
                                                        _invoke('world_diagnostics')['data'])
the_open_box.show()
del called[:]
"""

_THE_BOX_IS_UP = """
from mmdm_edit import physics_config_dialog
out['a_box_is_up'] = physics_config_dialog.open_box() is the_open_box
"""

_ROWS = {}


def _an_arm(name, *arguments):
    if name not in _ROWS:
        _ROWS[name] = a_row(*arguments)
    return _ROWS[name]


def the_asked_arm():
    return _an_arm("asked", "physics_ask", True)


def the_second_click_arm():
    return _an_arm("second", None, None, _THE_BOX_IS_UP, _OPEN_BOX)


def the_offscreen_arm():
    return _an_arm("offscreen", None, None)

class ThePlanTest(unittest.TestCase):
    """那条纯函数：一格会话读数加四格草稿，答的是要发的那一次调用或一条拒绝的理由键。"""

    def test_the_plan_is_the_one_call_a_change_asks_for(self):
        reading = the_plan_arm()
        self.assertEqual(reading["unchanged"], {"call": None, "problem": ["problem.unchanged", []]},
                         "a box opened and confirmed without a change asked for %r" % (reading["unchanged"],))
        self.assertEqual(reading["a_length_moved"],
                         {"call": ["set_preroll", {"seed": "stance", "blend_steps": 200, "hold_steps": 30,
                                                   "curve": [53, 0, 74, 127]}], "problem": None},
                         "a moved length did not become one set_preroll of all four cells: %r"
                         % (reading["a_length_moved"],))
        self.assertEqual(reading["a_curve_moved"]["call"],
                         ["set_preroll", {"seed": "stance", "blend_steps": 120, "hold_steps": 30,
                                          "curve": [20, 20, 107, 107]}],
                         "a moved curve did not become one set_preroll of all four cells: %r"
                         % (reading["a_curve_moved"],))
        self.assertEqual(reading["a_seed_taken"]["call"][1]["seed"], "rest",
                         "the chosen start did not reach the call: %r" % (reading["a_seed_taken"],))
        self.assertEqual(reading["an_unswept_length_is_no_change"],
                         {"call": None, "problem": ["problem.unchanged", []]},
                         "a length the unswept start never runs was sent as a change: %r"
                         % (reading["an_unswept_length_is_no_change"],))
        self.assertEqual(reading["reset_of_a_document"], {"call": ["reset_preroll", {}], "problem": None},
                         "a document that declares a pre-roll was not reset by one call: %r"
                         % (reading["reset_of_a_document"],))
        self.assertEqual(reading["hold"]["call"],
                         ["hold_preroll_curve", {"phase": "hold", "curve": [20, 20, 107, 107]}],
                         "a drag mid-air is not the one candidate call: %r" % (reading["hold"],))
        self.assertEqual(reading["drop"], {"call": ["hold_preroll_curve", {"phase": "drop"}], "problem": None},
                         "letting go of a candidate is not the one drop call: %r" % (reading["drop"],))
        print("%s one call per change: %r" % (MARK, {key: reading[key]["call"] for key in
                                                    ("a_length_moved", "a_seed_taken", "reset_of_a_document",
                                                     "hold", "drop")}))

    def test_a_call_the_box_knows_will_be_refused_is_named_before_it_is_made(self):
        reading = the_plan_arm()
        self.assertEqual(reading["a_seed_that_is_not_one"], {"call": None, "problem": ["problem.seed",
                                                                                      ["standing"]]},
                         "a start outside the three was accepted: %r" % (reading["a_seed_that_is_not_one"],))
        self.assertEqual(reading["a_length_below_zero"],
                         {"call": None, "problem": ["problem.steps", ["hold_steps", -1]]},
                         "a length below zero was accepted: %r" % (reading["a_length_below_zero"],))
        self.assertEqual(reading["a_length_that_is_no_number"],
                         {"call": None, "problem": ["problem.steps", ["blend_steps", "120"]]},
                         "a length that is no number was accepted: %r"
                         % (reading["a_length_that_is_no_number"],))
        self.assertEqual([reading["a_curve_out_of_range"]["problem"],
                          reading["a_curve_of_three"]["problem"]],
                         [["problem.curve", ["53, 0, 74, 200"]], ["problem.curve", ["53, 0, 74"]]],
                         "a curve outside 0..127 or of three numbers was accepted: %r / %r"
                         % (reading["a_curve_out_of_range"], reading["a_curve_of_three"]))
        self.assertEqual(reading["reset_of_a_profile"], {"call": None, "problem": ["problem.profile", []]},
                         "a document that reads the profile already was reset again: %r"
                         % (reading["reset_of_a_profile"],))
        print("%s refused before the call: %r" % (MARK, {key: reading[key]["problem"] for key in
                                                        ("a_seed_that_is_not_one", "a_length_below_zero",
                                                         "a_length_that_is_no_number", "a_curve_out_of_range",
                                                         "a_curve_of_three", "reset_of_a_profile")}))

    def test_the_readings_rows_are_the_steps_the_three_residuals_and_one_per_model(self):
        reading = the_plan_arm()
        self.assertEqual([row[0] for row in reading["readout"]],
                         ["reading.steps", "reading.max-linear-velocity", "reading.max-angular-velocity",
                          "reading.max-step-displacement", "reading.master-bone"],
                         "the reading area's rows are %r" % ([row[0] for row in reading["readout"]],))
        self.assertEqual(reading["readout"][-1], ["reading.master-bone", ["#1 Miku", "center"]],
                         "the model's row does not name it and its master bone: %r" % (reading["readout"][-1],))
        self.assertEqual([row[0] for row in reading["readout_without_a_world"]],
                         ["reading.none", "reading.master-bone"],
                         "a session whose world never ran the pre-roll says %r"
                         % ([row[0] for row in reading["readout_without_a_world"]],))


class TheBoxTest(unittest.TestCase):
    """盒子在窗口进程里的那一半：一次改动一次调用，拖拽走候选，松手落一格撤销，关掉什么都不留。"""

    def test_the_box_opens_on_the_sessions_cells_and_keeps_none_of_its_own(self):
        opened = the_box_arm()["opened"]
        cells = opened["cells"]
        self.assertEqual(opened["seeds"], ["rest", "stance", "start_frame_pose"],
                         "the start offers %r" % (opened["seeds"],))
        self.assertEqual([opened["seed"], opened["lengths"][0], opened["lengths"][1], opened["curve"]],
                         [cells[0], cells[1], cells[2], cells[3]],
                         "the box opened on %r where the session says %r"
                         % ([opened["seed"], opened["lengths"], opened["curve"]], cells))
        self.assertEqual(opened["reset_enabled"], cells[4] == "document",
                         "the reset row is %r while the four cells come from %r"
                         % (opened["reset_enabled"], cells[4]))
        self.assertEqual(len(opened["rows"]), opened["items"],
                         "the box drew %r rows of the %r the reading answers" % (opened["items"],
                                                                                 len(opened["rows"])))
        print("%s opened on %r" % (MARK, [opened["seed"], opened["lengths"], opened["curve"], cells[4]]))

    def test_a_length_lands_one_call_and_one_step_and_undo_puts_it_back(self):
        arm = the_box_arm()
        opened = arm["opened"]
        length = arm["a_length"]
        self.assertEqual([one["name"] for one in length["called"]].count("set_preroll"), 1,
                         "a length change made %r" % ([one["name"] for one in length["called"]],))
        self.assertEqual(length["cells"][1], opened["lengths"][0] + 40,
                         "the session's blend steps are %r after the box asked for %r"
                         % (length["cells"][1], opened["lengths"][0] + 40))
        self.assertEqual(length["cells"][4], "document",
                         "the four cells still come from %r after the write" % (length["cells"][4],))
        self.assertEqual(length["checkpoint"]["undo_cursor"], length["history"][1] + 1,
                         "one length change made %r steps of the history: %r"
                         % (length["checkpoint"]["undo_cursor"] - length["history"][1],
                            length["checkpoint"]))
        self.assertEqual(length["undone"], opened["cells"],
                         "one undo left the cells at %r where they stood at %r"
                         % (length["undone"], opened["cells"]))
        self.assertEqual([arm["again"]["seed"], arm["again"]["lengths"][0], arm["again"]["curve"]],
                         [opened["cells"][0], opened["cells"][1], opened["cells"][3]],
                         "a box opened again reads %r where the session says %r"
                         % (arm["again"], opened["cells"]))
        print("%s a length: %r -> %r, one step, undone to %r" % (MARK, opened["cells"][1],
                                                                length["cells"][1], length["undone"][1]))

    def test_a_return_in_a_steps_cell_confirms_once_and_leaves_it_and_nowhere_else_acts(self):
        arm = the_box_arm()
        enter = arm["enter_in_a_length"]
        elsewhere = arm["enter_elsewhere"]
        self.assertEqual(enter["focused_before"], "blend",
                         "this arm cannot judge the return: the steps cell never held the focus")
        self.assertEqual(enter["called"].count("set_preroll"), 1,
                         "a return in a steps cell asked for %r" % (enter["called"],))
        self.assertNotIn("reset_preroll", enter["called"],
                         "a return in a steps cell put the document back on the profile: %r" % (enter["called"],))
        self.assertEqual(enter["reason"], "",
                         "the box wrote a second time after the cell lost the focus: %r" % (enter["reason"],))
        self.assertFalse(enter["blend_has_focus"],
                         "the steps cell still holds the focus after its return: %r" % (enter["focus"],))
        self.assertNotEqual(enter["focus"], "blend",
                            "the focus is back on the steps cell after its return: %r" % (enter["focus"],))
        self.assertEqual(enter["cells"][1], enter["typed"],
                         "the session's blend steps are %r after the return confirmed %r"
                         % (enter["cells"][1], enter["typed"]))
        for name, one in elsewhere["arms"].items():
            self.assertEqual(one["called"], [],
                             "a return on the %s asked for %r" % (name, one["called"]))
            self.assertTrue(one["same"], "a return on the %s moved the cells to %r" % (name, one["cells"]))
            self.assertTrue(one["open"], "a return on the %s closed the box" % (name,))
        self.assertEqual(elsewhere["source"], "document",
                         "a return somewhere else put the document on the %r profile" % (elsewhere["source"],))
        self.assertTrue(elsewhere["reset_enabled"],
                        "a return somewhere else already spent the reset row")
        print("%s a return: in a steps cell %r, focus %r -> %r; elsewhere %r; the box %r"
              % (MARK, enter["called"], enter["focused_before"], enter["focus"],
                 dict((name, one["called"]) for name, one in elsewhere["arms"].items()),
                 arm["the_buttons"]))

    def test_the_picture_follows_the_drag_and_the_release_lands_one_write(self):
        arm = the_box_arm()
        opened = arm["opened"]
        drag = arm["a_drag"]
        self.assertIn("hold_preroll_curve", [one["name"] for one in drag["called"]],
                      "a drag move asked for %r" % ([one["name"] for one in drag["called"]],))
        self.assertNotIn("set_preroll", [one["name"] for one in drag["called"]],
                         "a drag move wrote the document: %r" % ([one["name"] for one in drag["called"]],))
        self.assertEqual(drag["cells"], opened["cells"],
                         "the four cells moved while the drag was in the air: %r" % (drag["cells"],))
        self.assertGreater(drag["builds"][1], drag["builds"][0],
                           "the world was not built again for the candidate: %r" % (drag["builds"],))
        land = arm["a_land"]
        self.assertEqual([one["name"] for one in land["called"]].count("set_preroll"), 1,
                         "the release asked for %r" % ([one["name"] for one in land["called"]],))
        self.assertEqual(land["cells"][3], land["widget"],
                         "the session's curve is %r where the box drafted %r"
                         % (land["cells"][3], land["widget"]))
        self.assertEqual(land["numbers"], ", ".join(str(one) for one in land["widget"]),
                         "the numbers under the plot read %r" % (land["numbers"],))
        self.assertEqual(land["checkpoint"]["undo_cursor"], land["history"][1] + 1,
                         "one drag made %r steps of the history: %r"
                         % (land["checkpoint"]["undo_cursor"] - land["history"][1], land["checkpoint"]))
        print("%s a drag: %r -> %r, one step, builds %r" % (MARK, opened["cells"][3], land["cells"][3],
                                                           drag["builds"]))

    def test_a_cancelled_drag_leaves_the_four_cells_where_they_stood(self):
        arm = the_box_arm()
        cancel = arm["a_cancel"]
        during = [one["name"] for one in cancel["during"]]
        after = [one["name"] for one in cancel["dropped"]]
        self.assertIn("hold_preroll_curve", during, "the drag in the air asked for %r" % (during,))
        self.assertNotIn("set_preroll", during + after,
                         "a cancelled drag wrote the document: %r" % (during + after,))
        self.assertEqual([one["params"].get("phase") for one in cancel["dropped"]], ["drop"],
                         "dropping the candidate asked for %r" % (cancel["dropped"],))
        self.assertTrue(cancel["same"], "a cancelled drag left the cells at %r" % (cancel["cells"],))
        self.assertEqual(cancel["widget"], cancel["cells"][3],
                         "the box kept the cancelled numbers %r where the session says %r"
                         % (cancel["widget"], cancel["cells"][3]))
        print("%s a cancel: during %r, after %r, cells %r" % (MARK, during, after, cancel["cells"]))

    def test_the_reset_puts_the_document_back_on_the_profile(self):
        arm = the_box_arm()
        reset = arm["a_reset"]
        self.assertEqual([one["name"] for one in reset["called"]].count("reset_preroll"), 1,
                         "the reset row asked for %r" % ([one["name"] for one in reset["called"]],))
        self.assertEqual(reset["cells"], arm["opened"]["cells"],
                         "the reset left the cells at %r where the profile says %r"
                         % (reset["cells"], arm["opened"]["cells"]))
        self.assertEqual(reset["cells"][4], "profile",
                         "the four cells come from %r after the reset" % (reset["cells"][4],))
        self.assertFalse(reset["enabled"],
                         "the reset row is still on with the document already on the profile")
        self.assertEqual(reset["curve"], arm["opened"]["curve"],
                         "the plot still shows %r after the reset where the profile says %r"
                         % (reset["curve"], arm["opened"]["curve"]))
        print("%s the reset: %r, from %r" % (MARK, reset["cells"],
                                             [one["name"] for one in reset["called"]]))

    def test_the_reading_area_carries_this_runs_steps_residuals_and_models(self):
        opened = the_box_arm()["opened"]
        rows = opened["rows"]
        self.assertEqual(rows[0], ["reading.steps", [opened["steps"]]],
                         "the steps row reads %r where the world reports %r" % (rows[0], opened["steps"]))
        residuals = rows[1:4]
        self.assertEqual([row[0] for row in residuals],
                         ["reading.max-linear-velocity", "reading.max-angular-velocity",
                          "reading.max-step-displacement"],
                         "the three residual rows are %r" % ([row[0] for row in residuals],))
        for row, value in zip(residuals, opened["residuals"]):
            self.assertLessEqual(abs(float(row[1][0]) - value), abs(value) * 1e-5,
                                 "%s reads %r where the world settled to %r" % (row[0], row[1][0], value))
        self.assertEqual(len(rows[4:]), len(opened["models"]),
                         "the area carries %r rows of the %r models of this scene"
                         % (len(rows[4:]), len(opened["models"])))
        self.assertEqual([row[1][1] for row in rows[4:]], [one[1] for one in opened["models"]],
                         "the master bones the area names are %r where the session says %r"
                         % ([row[1][1] for row in rows[4:]], [one[1] for one in opened["models"]]))
        for row, model in zip(rows[4:], opened["models"]):
            self.assertIn(model[0], row[1][0],
                          "the row that names %r carries %r" % (model[1], row[1][0]))
        print("%s the reading: steps %r, residuals %r, master bones %r"
              % (MARK, rows[0][1], [row[1][0] for row in residuals], [row[1][1] for row in rows[4:]]))

    def test_the_box_says_the_catalogs_words_and_a_switch_moves_them(self):
        arm = the_box_arm()
        words, shown = arm["words"], arm["shown"]
        for language in ("zh", "en"):
            slots = words[language]
            missing = sorted(slot for slot, text in slots.items() if text == "dialog.physics-config." + slot)
            self.assertEqual(missing, [], "the catalog has no %s row for %r" % (language, missing))
            self.assertEqual(shown[language]["caption"], slots["caption"],
                             "the caption reads %r in %s where the catalog says %r"
                             % (shown[language]["caption"], language, slots["caption"]))
            self.assertEqual(shown[language]["seeds"], [slots["seed.rest"], slots["seed.stance"],
                                                        slots["seed.start_frame_pose"]],
                             "the starts read %r in %s" % (shown[language]["seeds"], language))
            self.assertTrue(shown[language]["source"].startswith(slots["source"].split("%s")[0]),
                            "the line over the four cells reads %r in %s" % (shown[language]["source"],
                                                                             language))
        self.assertNotEqual(words["zh"], words["en"],
                            "both languages answered the same words, so this sample cannot tell them apart")
        self.assertNotEqual(shown["zh"], shown["en"],
                            "the same box read the same words in both languages")
        print("%s words zh %r / en %r" % (MARK, words["zh"]["caption"], words["en"]["caption"]))


class TheRowTest(unittest.TestCase):
    """菜单行：一行开一台，台上已经有一台时再点不开第二台。"""

    def test_the_row_asks_the_box_and_only_the_box(self):
        run = the_asked_arm()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertTrue(reading["row_found"], "the Edit menu carries no row named %r" % (ROW,))
        self.assertTrue(reading["row_enabled"], "the row is greyed while the data root is there")
        self.assertEqual(reading["asked"], [{"args": [], "kwargs": {}}],
                         "the row asked for %r, not one physics configuration box" % (reading["asked"],))
        self.assertEqual(reading["called"], [],
                         "a box that nobody answered asked an operator for %r" % (reading["called"],))
        print("%s the row asked once: %r" % (MARK, reading["row_text"]))

    def test_a_click_while_a_box_is_up_makes_no_second_one(self):
        run = the_second_click_arm()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertTrue(reading["a_box_is_up"], "this arm could not put a box up, so it judges nothing")
        self.assertEqual(reading["asked"], [],
                         "the row asked for a second box: %r" % (reading["asked"],))
        self.assertEqual(reading["called"], [], "the second click asked an operator for %r" % (reading["called"],))
        self.assertIn(ALREADY_OPEN, run.stdout,
                      "the row said nothing about the box already up: %r" % (run.sentence_lines(),))
        print("%s one box at a time: %r" % (MARK, [line for line in run.sentence_lines()
                                                   if ALREADY_OPEN in line]))

    def test_the_offscreen_row_says_nobody_can_answer_it(self):
        run = the_offscreen_arm()
        self.assertEqual(run.exit_code, 0, "a run with no display is not a failure: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], [],
                         "a box was asked for on the offscreen platform, where nobody can answer one: %r"
                         % (reading["asked"],))
        self.assertEqual(reading["called"], [], "the offscreen row asked an operator for %r" % (reading["called"],))
        self.assertIn(NOBODY, run.stdout,
                      "the helper did not say that nobody could answer: %r" % (run.sentence_lines(),))
        print("%s offscreen: %r" % (MARK, [line for line in run.sentence_lines() if NOBODY in line]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
