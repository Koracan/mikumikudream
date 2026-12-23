#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""物理配置那台弹窗：四个量各一次算子调用、拖拽走候选、这一次预滚的读数，以及菜单行只开一台。

两臂：盒子在有会话的窗口进程里按它自己的手势走一遍，菜单行经那一行触发。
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

import operator_call_support  # noqa: E402
import menu_row_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t168-the-physics-configuration-box")
MARK = "[T168] "
ROW = "mmdm_action_physics_config"
MODELS = [os.path.join(ROOT, "assets", "fixtures", stem + ".pmx") for stem in ("collision-pair",
                                                                               "collision-pair.b")]
MOTION = os.path.join(ROOT, "assets", "fixtures", "collision-pair.vmd")

BOX_DRIVER = operator_call_support.prelude() + """
import json

import mmdm
from mmdm_edit import physics_config_dialog as dialog
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

MARK = __MARK__
MODELS = __MODELS__
MOTION = __MOTION__
out = {}
called = []
_invoke = operator_call_support.observe(
    lambda one: called.append({'name': one['name'], 'params': json.loads(json.dumps(one['params']))}))


def _beat():
    from mmdm import window
    width, height = window.viewport_canvas()
    _invoke('beat', width=width, height=height)


def names(entries):
    return [one['name'] for one in entries]


def the_cells():
    configuration = _invoke('config')['data']
    return [configuration['preroll_seed'], configuration['preroll_blend_steps'],
            configuration['preroll_hold_steps'], configuration['preroll_curve'],
            configuration['preroll_source']]


def the_world():
    _beat()
    return _invoke('_world_diagnostics')['data']


def history():
    found = _invoke('history')['data']
    return [found['depth'], found['cursor']]


def a_handle(curve):
    answer = _invoke('curve_plot', curve=curve, extent=(240, 240))['data']
    return answer['point1']['x'], answer['point1']['y']


_invoke('new_project')
for path in MODELS:
    _invoke('add_model', path=path)
_invoke('select_row', row='model:0')
_invoke('open_motion', path=MOTION)
_invoke('set_frame', frame=7)

opened = _invoke('state')['data']
configuration = _invoke('config')['data']
world_at_open = the_world()
box = dialog.PhysicsConfigDialog(opened, configuration, world_at_open)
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
_invoke('push_checkpoint', label='a length')
out['a_length']['checkpoint'] = history()
_invoke('undo')
out['a_length']['undone'] = the_cells()

again = dialog.PhysicsConfigDialog(_invoke('state')['data'], _invoke('config')['data'], the_world())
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
_invoke('push_checkpoint', label='a drag')
out['a_land']['checkpoint'] = history()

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


def a_return_on(widget):
    del called[:]
    before = the_cells()
    QTest.keyClick(widget, Qt.Key_Return)
    return {'called': names(called), 'same': the_cells() == before, 'cells': the_cells(),
            'open': box.isVisible(), 'reason': box._reason.text()}


out['enter_elsewhere'] = {
    'arms': dict((name, a_return_on(widget)) for name, widget in
                 (('dialog', box), ('readout', box._readout), ('curve', box._curve), ('seed', box._seed))),
    'source': the_cells()[4], 'reset_enabled': box._reset.isEnabled(), 'open': box.isVisible()}

del called[:]
box._blend.setFocus()
out['enter_in_a_length'] = {'typed': box._blend.value() + 40}
box._blend.setValue(out['enter_in_a_length']['typed'])
QTest.keyClick(box._blend, Qt.Key_Return)
out['enter_in_a_length'].update({'called': names(called), 'cells': the_cells(), 'reason': box._reason.text(),
                                 'open': box.isVisible()})

del called[:]
box._reset.click()
out['a_reset'] = {'called': called[:], 'cells': the_cells(), 'enabled': box._reset.isEnabled(),
                  'lengths': [box._blend.value(), box._hold.value()], 'curve': box._curve.curve()}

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
                                                        _invoke('config')['data'],
                                                        _invoke('_world_diagnostics')['data'])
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
        self.assertEqual(length["checkpoint"][1], length["history"][1] + 1,
                         "one length change made %r steps of the history: %r"
                         % (length["checkpoint"][1] - length["history"][1], length["checkpoint"]))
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
        self.assertEqual(enter["called"].count("set_preroll"), 1,
                         "a return in a steps cell asked for %r" % (enter["called"],))
        self.assertNotIn("reset_preroll", enter["called"],
                         "a return in a steps cell put the document back on the profile: %r" % (enter["called"],))
        self.assertEqual(enter["reason"], "",
                         "the box wrote a second time after the cell lost the focus: %r" % (enter["reason"],))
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

    def test_the_picture_follows_the_drag_and_the_release_lands_one_write(self):
        arm = the_box_arm()
        opened = arm["opened"]
        drag = arm["a_drag"]
        self.assertIn("_hold_preroll_curve", [one["name"] for one in drag["called"]],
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
        self.assertEqual(land["checkpoint"][1], land["history"][1] + 1,
                         "one drag made %r steps of the history: %r"
                         % (land["checkpoint"][1] - land["history"][1], land["checkpoint"]))
        print("%s a drag: %r -> %r, one step, builds %r" % (MARK, opened["cells"][3], land["cells"][3],
                                                           drag["builds"]))

    def test_a_cancelled_drag_leaves_the_four_cells_where_they_stood(self):
        arm = the_box_arm()
        cancel = arm["a_cancel"]
        during = [one["name"] for one in cancel["during"]]
        after = [one["name"] for one in cancel["dropped"]]
        self.assertIn("_hold_preroll_curve", during, "the drag in the air asked for %r" % (during,))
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

class TheRowTest(unittest.TestCase):
    """菜单行：一行开一台，台上已经有一台时再点不开第二台。"""

    def test_the_row_asks_the_box_and_only_the_box(self):
        run = the_asked_arm()
        self.assertEqual(run.exit_code, 0, run.text)
        reading = run.the_reading()
        self.assertTrue(reading["row_found"], "the Edit menu carries no row named %r" % (ROW,))
        self.assertTrue(reading["row_enabled"], "the row is greyed while the data root is there")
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

    def test_the_offscreen_row_says_nobody_can_answer_it(self):
        run = the_offscreen_arm()
        self.assertEqual(run.exit_code, 0, "a run with no display is not a failure: %s" % run.text)
        reading = run.the_reading()
        self.assertEqual(reading["asked"], [],
                         "a box was asked for on the offscreen platform, where nobody can answer one: %r"
                         % (reading["asked"],))
        self.assertEqual(reading["called"], [], "the offscreen row asked an operator for %r" % (reading["called"],))


if __name__ == "__main__":
    unittest.main(verbosity=2)
