#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                   # noqa: E402
from api_json_support import operator_face        # noqa: E402 —— 机读出口那个取数口只有那一处
# 那三格读数与那张 PNG 的解码器只有一份（tests/test_152），这一条读同一份。
from test_152_one_command_one_png import (        # noqa: E402
    FLOOR_BAND, MIN_AXIS_PIXELS, MIN_GRID_PIXELS, MODEL, MOTION, FRAME,
    colours_of, fixture, floor_grey, hue_counts, png_pixels, run_cli,
)
import hashing                                    # noqa: E402 —— sha256 那一份实现（全仓只有这一份）
import test_135_the_windowless_host_edits as windowless   # noqa: E402 —— 那台没有界面层的宿主只有一个客户端

TMP = tmp_root.tmp_dir("t154-display-switches")

OVERLAY_MODEL = "single-joint-pendulum"
OVERLAY_MOTION = "single-joint-pendulum"

SWITCHES = ("gizmo", "grid", "axes")

DEFAULT_ARM = "default"
GRID_OFF = "grid-off"
AXES_OFF = "axes-off"
BOTH_OFF = "both-off"
GIZMO_OFF = "gizmo-off"
NO_PIXEL_EXPECTATION = ""

ON_THE_SESSION_WAY = ["invoke"]
ON_THE_HEADLESS_WAY = ["execute"]


def fold(text, limit=600):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def fresh_dir(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        for leftover in os.listdir(path):
            os.remove(os.path.join(path, leftover))
    os.makedirs(path, exist_ok=True)
    return path


def sha256_of(path):
    return hashing.sha256_file(path)


SWITCH_READING = re.compile(r"(?:^|[\s(|])(gizmo|grid|axes)=(on|off)(?=$|[\s|,)])")


EXPECTED_FACES = {
    "render_display": {
        "ways": ["invoke"],
        "context": ["window", "session"],
        "exact_params": True,
        "params": (("gizmo", "switch", False, ON_THE_SESSION_WAY),
                   ("grid", "switch", False, ON_THE_SESSION_WAY),
                   ("axes", "switch", False, ON_THE_SESSION_WAY)),
    },
    "render_frame": {
        "ways": ["execute", "invoke"],
        "exact_params": False,
        "params": (("gizmo", "switch", False, ON_THE_HEADLESS_WAY),
                   ("grid", "switch", False, ON_THE_HEADLESS_WAY),
                   ("axes", "switch", False, ON_THE_HEADLESS_WAY)),
    },
}


def params_by_name(entry):
    return dict((str(param.get("name")), param) for param in (entry.get("params") or []))


def face_problems(faces, family, expected=None):
    expected = EXPECTED_FACES if expected is None else expected
    if not isinstance(faces, dict) or not faces:
        return ["the operator face is EMPTY: %s would be judged against nothing" % family]
    if family not in expected:
        return ["%s: this criterion carries no expectation for that operator, so nothing was judged"
                % family]
    want = expected[family]
    row = faces.get(family)
    if row is None:
        return ["%s: the machine-readable exit does not report that operator at all" % family]
    problems = []
    if list(row.get("ways") or []) != list(want["ways"]):
        problems.append("%s: it reports the ways %r (expected %r)"
                        % (family, row.get("ways"), want["ways"]))
    if "context" in want and list(row.get("context_requirements") or []) != list(want["context"]):
        problems.append("%s: it reports the context requirements %r (expected %r)"
                        % (family, row.get("context_requirements"), want["context"]))
    if row.get("writes_edit_data") is not False:
        problems.append("%s: it reports writes_edit_data=%r - a display switch is not an edit"
                        % (family, row.get("writes_edit_data")))
    got = params_by_name(row)
    wanted = [item[0] for item in want["params"]]
    if want.get("exact_params", True) and sorted(got) != sorted(wanted):
        problems.append("%s: it reports the parameters %r (expected exactly %r)"
                        % (family, sorted(got), sorted(wanted)))
    for name in wanted:
        if name not in got:
            problems.append("%s: it reports no %s parameter at all (expected the three switches %r)"
                            % (family, name, wanted))
    for name, kind, required, ways in want["params"]:
        param = got.get(name)
        if param is None:
            continue
        if str(param.get("type")) != kind:
            problems.append("%s.%s: it reports the type %r (expected %r)"
                            % (family, name, param.get("type"), kind))
        if bool(param.get("required")) != required:
            problems.append("%s.%s: it reports required=%r (expected %r)"
                            % (family, name, param.get("required"), required))
        if list(param.get("ways") or []) != list(ways):
            problems.append("%s.%s: it reports the ways %r (expected %r)"
                            % (family, name, param.get("ways"), ways))
        if list(param.get("values") or []) != []:
            problems.append("%s.%s: it reports the closed set %r - a switch carries the type's"
                            " own spellings, not a closed set of names"
                            % (family, name, param.get("values")))
    return problems


def overlay_readings(picture):
    red, green, blue = hue_counts(colours_of(picture))
    return {"red": red, "green": green, "blue": blue, "grey": floor_grey(picture)}


# 0 是硬事实（只有网格画得出那片灰、只有三根轴画得出那三个色）；"还在"取地板不取相等：网格线与
# 轴线互相遮挡，两臂差几个像素是几何的事实。
def overlay_problems(readings, arm, limits=None):
    limits = limits or {"grey": MIN_GRID_PIXELS, "hue": MIN_AXIS_PIXELS}
    if readings is None:
        return ["%s: this arm produced no picture to read at all" % arm]
    problems = []
    grey = readings.get("grey")
    hues = {name: readings.get(name) for name in ("red", "green", "blue")}
    for name, value in sorted(hues.items()):
        if value is None:
            problems.append("%s: the reading carries no %s cell" % (arm, name))
    if grey is None:
        problems.append("%s: the reading carries no grey cell" % arm)
    if problems:
        return problems
    if arm == DEFAULT_ARM:
        if grey < limits["grey"]:
            problems.append("%s arm: the bottom %d rows hold %d grey pixel(s) - the grid is on by"
                            " default and it is the only thing that paints grey there"
                            % (DEFAULT_ARM, FLOOR_BAND, grey))
        for name, value in sorted(hues.items()):
            if value < limits["hue"]:
                problems.append("%s arm: the %s axis reaches the picture with %d pixel(s) - all three"
                                " axes are on by default" % (DEFAULT_ARM, name, value))
    elif arm == GRID_OFF:
        if grey != 0:
            problems.append("%s arm: the bottom %d rows still hold %d grey pixel(s) with the grid"
                            " switched off - the grey cell has to drop to 0" % (GRID_OFF, FLOOR_BAND, grey))
        for name, value in sorted(hues.items()):
            if value < limits["hue"]:
                problems.append("%s arm: the %s axis reaches the picture with %d pixel(s) - switching"
                                " the grid off may not take an axis with it" % (GRID_OFF, name, value))
    elif arm == AXES_OFF:
        for name, value in sorted(hues.items()):
            if value != 0:
                problems.append("%s arm: the %s cell still holds %d pixel(s) with the axes switched"
                                " off - it has to drop to 0" % (AXES_OFF, name, value))
        if grey < limits["grey"]:
            problems.append("%s arm: the bottom %d rows hold %d grey pixel(s) - switching the axes off"
                            " may not take the grid with it" % (AXES_OFF, FLOOR_BAND, grey))
    elif arm == BOTH_OFF:
        for name, value in sorted(list(hues.items()) + [("grey", grey)]):
            if value != 0:
                problems.append("%s arm: the %s cell still holds %d pixel(s) with both switches off"
                                % (BOTH_OFF, name, value))
    elif arm == NO_PIXEL_EXPECTATION:
        problems.append("%s: this arm carries no pixel expectation, so nothing was judged here" % arm)
    return problems


def reading_line(arm, readings):
    return ("[T154-display] %s: red-dominant=%d green-dominant=%d blue-dominant=%d"
            % (arm, readings["red"], readings["green"], readings["blue"]))


def grey_line(arm, readings):
    return ("[T154-display] %s: grey pixel(s) in the bottom %d rows: %d"
            % (arm, FLOOR_BAND, readings["grey"]))


def switch_reading(answer):
    text = answer.get("text") or answer.get("refusal") or ""
    found = {}
    for name, value in SWITCH_READING.findall(text):
        found[name] = value
    return found


def reading_problems(answer, arm, expected):
    if answer.get("exit_code") != 0:
        return ["%s: it was refused (rc=%r): %s" % (arm, answer.get("exit_code"),
                                                    fold(answer.get("refusal") or ""))]
    found = switch_reading(answer)
    problems = []
    missing = [name for name in SWITCHES if name not in found]
    if missing:
        problems.append("%s: the answer reports no %s cell - a switch that was set has to be readable"
                        " back" % (arm, " / ".join(missing)))
    for name in SWITCHES:
        if name in found and found[name] != expected[name]:
            problems.append("%s: the %s switch reads back %r and this arm put it at %r"
                            % (arm, name, found[name], expected[name]))
    return problems


def refusal_problems(answer, arm, wanted_names):
    if not isinstance(answer, dict):
        return ["%s: the path answered nothing at all" % arm]
    problems = []
    if answer.get("exit_code") != 2:
        problems.append("%s: it answered rc=%r (a refusal is exit code 2): %s"
                        % (arm, answer.get("exit_code"), fold(answer.get("text") or "")))
    if answer.get("refused") is not True:
        problems.append("%s: it is not marked as a refusal: %s" % (arm, fold(json.dumps(answer))))
    sentence = (answer.get("refusal") or "") + " " + (answer.get("text") or "")
    for name in wanted_names:
        if name not in sentence:
            problems.append("%s: the refusal does not name %r: %s" % (arm, name, fold(sentence)))
    return problems


def state_of(answer):
    return answer.get("state") or {}


# 起 / 问 / 收只有那一份客户端，这里只把 scratch 换到本模块自己的根上。
class Host(windowless.WindowlessHost):

    def __init__(self, label):
        windowless.WindowlessHost.__init__(self, label)
        self.data = os.path.join(TMP, label)
        os.makedirs(self.data, exist_ok=True)


class TheTwoParameterTablesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.faces = operator_face()
        print("[T154-face] the exit reports %d operator(s)" % len(cls.faces))

    def test_the_exit_reports_both_names(self):
        for name in ("render_display", "render_frame"):
            with self.subTest(operator=name):
                self.assertIn(name, self.faces,
                              "the machine-readable exit does not report %s at all" % name)

    def test_the_display_table_is_the_one_this_ticket_promises(self):
        problems = face_problems(self.faces, "render_display")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_headless_pins_are_the_same_three_names(self):
        problems = face_problems(self.faces, "render_frame")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_dropped_or_retyped_switch_is_red_and_named(self):
        self.assertEqual(face_problems(self.faces, "render_display"), [],
                         "the control arm is red to begin with")
        dropped = json.loads(json.dumps(self.faces))
        dropped["render_display"]["params"] = [item for item in dropped["render_display"]["params"]
                                                if item.get("name") != "axes"]
        problems = face_problems(dropped, "render_display")
        self.assertTrue(problems, "a dropped switch went green")
        self.assertIn("axes", "\n".join(problems))

        retyped = json.loads(json.dumps(self.faces))
        for item in retyped["render_display"]["params"]:
            if item.get("name") == "grid":
                item["type"] = "text"
        problems = face_problems(retyped, "render_display")
        self.assertTrue(problems, "a switch that changed its type went green")
        self.assertIn("grid", "\n".join(problems))

        wrong_way = json.loads(json.dumps(self.faces))
        for item in wrong_way["render_frame"]["params"]:
            if item.get("name") == "gizmo":
                item["ways"] = ["invoke"]
        problems = face_problems(wrong_way, "render_frame")
        self.assertTrue(problems, "a pin that moved onto the session way went green")
        self.assertIn("gizmo", "\n".join(problems))

    def test_a_face_that_is_empty_or_off_the_table_is_red(self):
        self.assertTrue(face_problems({}, "render_display"), "an empty operator face went green")
        self.assertTrue(face_problems(self.faces, "no_such_operator"),
                        "an operator this criterion carries no expectation for went green")


class TheSwitchesOnTheSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.before_file = os.path.join(fresh_dir("project"), "before.project.json")
        cls.after_file = os.path.join(fresh_dir("project-after"), "after.project.json")
        cls.host = Host("host").start()
        cls.loaded = cls.host.action("open_model", {"path": cls.model_path()})
        cls.saved = cls.host.action("save_project", {"path": cls.before_file})
        cls.state_before = state_of(cls.host.action("state"))
        cls.presses = {}
        for arm, params, expected in (
                ("gizmo off", {"gizmo": "off"}, {"gizmo": "off", "grid": "on", "axes": "on"}),
                ("grid off", {"grid": "off"}, {"gizmo": "off", "grid": "off", "axes": "on"}),
                ("axes off", {"axes": "off"}, {"gizmo": "off", "grid": "off", "axes": "off"}),
                ("all on", {"gizmo": "on", "grid": "on", "axes": "on"},
                 {"gizmo": "on", "grid": "on", "axes": "on"}),
        ):
            cls.presses[arm] = (cls.host.action("render_display", params), expected)
        cls.refusals = {
            "nothing named": (cls.host.action("render_display", {}),
                              ("--gizmo", "--grid", "--axes")),
            "not a switch": (cls.host.action("render_display", {"grid": "maybe"}), ("grid",)),
        }
        cls.state_after = state_of(cls.host.action("state"))
        cls.saved_again = cls.host.action("save_project", {"path": cls.after_file})
        cls.host.stop()
        for arm, (answer, _expected) in sorted(cls.presses.items()):
            print("[T154-session] %s -> rc=%r %s"
                  % (arm, answer.get("exit_code"), fold(answer.get("text") or "", 160)))
        for arm, (answer, _names) in sorted(cls.refusals.items()):
            print("[T154-session] %s -> rc=%r %s"
                  % (arm, answer.get("exit_code"), fold(answer.get("refusal") or "", 200)))

    @classmethod
    def model_path(cls):
        return fixture(MODEL)

    def test_the_session_was_really_there(self):
        self.assertIs(self.state_before.get("has_model"), True,
                      "the fixture model never got loaded, so every press below spins on nothing: %s"
                      % fold(json.dumps(self.state_before)))
        self.assertFalse(self.state_before.get("dirty"),
                         "the session is dirty right after a save: %s" % fold(json.dumps(self.state_before)))

    def test_each_switch_moves_and_is_read_back(self):
        for arm, (answer, expected) in sorted(self.presses.items()):
            with self.subTest(arm=arm):
                problems = reading_problems(answer, arm, expected)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_three_readings_really_changed_between_presses(self):
        first = switch_reading(self.presses["gizmo off"][0])
        last = switch_reading(self.presses["all on"][0])
        self.assertEqual(first.get("gizmo"), "off", fold(json.dumps(first)))
        self.assertEqual(last, {"gizmo": "on", "grid": "on", "axes": "on"}, fold(json.dumps(last)))

    def test_the_two_refusals_are_named(self):
        for arm, (answer, names) in sorted(self.refusals.items()):
            with self.subTest(arm=arm):
                problems = refusal_problems(answer, arm, names)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_neither_the_undo_stack_nor_the_save_point_nor_the_frame_moved(self):
        for cell in ("undo_depth", "undo_cursor", "dirty", "frame", "has_model", "project_path"):
            with self.subTest(cell=cell):
                self.assertEqual(self.state_after.get(cell), self.state_before.get(cell),
                                 "the cell %s moved from %r to %r: a display switch is not an edit"
                                 % (cell, self.state_before.get(cell), self.state_after.get(cell)))
        self.assertEqual(self.state_after.get("undo_depth"), 0,
                         "the undo stack holds %r entry/entries after four presses: %s"
                         % (self.state_after.get("undo_depth"), fold(json.dumps(self.state_after))))

    def test_the_project_file_is_byte_identical_before_and_after(self):
        self.assertTrue(os.path.isfile(self.before_file), fold(json.dumps(self.loaded)))
        self.assertTrue(os.path.isfile(self.after_file), fold(json.dumps(self.saved_again)))
        self.assertEqual(sha256_of(self.before_file), sha256_of(self.after_file),
                         "the project file written after four presses is not the same one: a display"
                         " switch got into the project file")

    def test_the_session_account_gained_one_line_per_press(self):
        presses = [answer for answer, _expected in self.presses.values() if answer.get("exit_code") == 0]
        before = self.state_before.get("account_lines")
        after = self.state_after.get("account_lines")
        self.assertIsInstance(before, int, fold(json.dumps(self.state_before)))
        self.assertIsInstance(after, int, fold(json.dumps(self.state_after)))
        self.assertEqual(after - before, len(presses),
                         "the session account went from %r to %r over %d press(es): every press writes"
                         " exactly one line, and the two refusals write none"
                         % (before, after, len(presses)))

    def test_a_reading_that_lost_a_switch_or_a_refusal_that_names_nothing_is_red(self):
        answer, expected = self.presses["grid off"]
        control = reading_problems(answer, "grid off", expected)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % "\n".join(control))
        lost = dict(answer)
        lost["text"] = "render_display: display: grid=off"
        problems = reading_problems(lost, "grid off", expected)
        self.assertTrue(problems, "an answer that reports one switch of three went green")
        self.assertIn("gizmo", "\n".join(problems))
        moved = dict(answer)
        moved["text"] = "render_display: display: gizmo=on grid=on axes=on"
        problems = reading_problems(moved, "grid off", expected)
        self.assertTrue(problems, "an answer whose grid cell reads back on went green")
        self.assertIn("grid", "\n".join(problems))

        refusal, names = self.refusals["nothing named"]
        for broken, why in ((dict(refusal, exit_code=0), "a refusal reported as success"),
                            ({"exit_code": 2, "refused": True, "refusal": "refused"}, "a refusal that names"
                             " nothing")):
            problems = refusal_problems(broken, "nothing named", names)
            self.assertTrue(problems, "%s went green" % why)
        self.assertTrue(reading_problems({}, "grid off", {"gizmo": "on", "grid": "off", "axes": "on"}),
                        "an empty answer went green")


class TheTwoArmsOfOneHeadlessCommandTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = {
            DEFAULT_ARM: {},
            "explicit-on": {"gizmo": "on", "grid": "on", "axes": "on"},
            GRID_OFF: {"grid": "off"},
            AXES_OFF: {"axes": "off"},
            BOTH_OFF: {"grid": "off", "axes": "off"},
            GIZMO_OFF: {"gizmo": "off"},
        }
        cls.files = {}
        cls.procs = {}
        cls.readings = {}
        for arm, pins in sorted(cls.arms.items()):
            target = os.path.join(fresh_dir(arm), "frame.png")
            argv = ["render_frame", "--model", fixture(OVERLAY_MODEL),
                    "--motion", fixture(OVERLAY_MOTION, ".vmd"), "--frame", str(FRAME),
                    "--output", target]
            argv += ["--%s=%s" % (name, value) for name, value in sorted(pins.items())]
            cls.files[arm] = target
            cls.procs[arm] = run_cli(*argv)
            cls.readings[arm] = None
            if cls.procs[arm].returncode == 0 and os.path.isfile(target):
                cls.readings[arm] = overlay_readings(png_pixels(target))
                print(reading_line(arm, cls.readings[arm]))
                print(grey_line(arm, cls.readings[arm]))

    def test_every_arm_wrote_its_picture(self):
        for arm in sorted(self.arms):
            with self.subTest(arm=arm):
                proc = self.procs[arm]
                self.assertEqual(proc.returncode, 0,
                                 "the %s arm did not run:\n%s%s"
                                 % (arm, proc.stdout or "", proc.stderr or ""))
                self.assertTrue(os.path.isfile(self.files[arm]),
                                "the %s arm wrote no picture:\n%s%s"
                                % (arm, self.files[arm], proc.stderr or ""))

    def test_each_arm_reads_the_way_its_switches_say(self):
        expected = {DEFAULT_ARM: DEFAULT_ARM,
                    "explicit-on": DEFAULT_ARM,
                    GRID_OFF: GRID_OFF,
                    AXES_OFF: AXES_OFF,
                    BOTH_OFF: BOTH_OFF}
        for arm, judged in sorted(expected.items()):
            with self.subTest(arm=arm):
                problems = overlay_problems(self.readings.get(arm), judged)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_naming_nothing_and_naming_all_three_ons_write_the_same_bytes(self):
        default = self.files[DEFAULT_ARM]
        explicit = self.files["explicit-on"]
        self.assertTrue(os.path.isfile(default) and os.path.isfile(explicit),
                        "one of the two arms wrote nothing")
        self.assertEqual(sha256_of(default), sha256_of(explicit),
                         "an arm that names all three switches on and an arm that names none of them"
                         " wrote two different files: not naming a switch does not mean the"
                         " declaration's own default")
        self.assertEqual(png_pixels(default), png_pixels(explicit),
                         "the two arms decoded to different pixels, so byte equality would be buying"
                         " determinism of nothing")

    # 手柄的像素臂欠票 07（这一版 cpu 渲染器没有手柄几何）：这里只判面，不断言"关掉手柄图不变"
    # —— 那条断言在票 07 加上手柄几何之后会假红。
    def test_the_handle_switch_is_accepted_and_its_pixels_are_left_to_its_own_ticket(self):
        self.assertEqual(self.procs[GIZMO_OFF].returncode, 0,
                         "the gizmo pin was refused:\n%s%s"
                         % (self.procs[GIZMO_OFF].stdout or "", self.procs[GIZMO_OFF].stderr or ""))
        self.assertIsNotNone(self.readings[GIZMO_OFF],
                             "the gizmo arm wrote no picture of its own")

    def test_a_grid_that_stayed_on_the_picture_is_red_and_names_that_cell(self):
        problems = overlay_problems(self.readings[DEFAULT_ARM], GRID_OFF)
        self.assertTrue(problems, "an arm whose grid stayed on the picture went green")
        self.assertIn("grey", "\n".join(problems))
        problems = overlay_problems(self.readings[DEFAULT_ARM], AXES_OFF)
        self.assertTrue(problems, "an arm whose axes stayed on the picture went green")
        self.assertIn("red", "\n".join(problems))
        problems = overlay_problems(self.readings[DEFAULT_ARM], BOTH_OFF)
        self.assertTrue(problems, "an arm with both switches on the picture went green")
        self.assertIn("grey", "\n".join(problems))

    def test_an_arm_with_no_picture_or_no_expectation_is_red(self):
        self.assertTrue(overlay_problems(None, GRID_OFF), "an arm with no reading went green")
        self.assertTrue(overlay_problems(self.readings[DEFAULT_ARM], NO_PIXEL_EXPECTATION),
                        "an arm with no pixel expectation went green")
        self.assertTrue(overlay_problems({"red": 5}, GRID_OFF),
                        "a reading missing its cells went green")


if __name__ == "__main__":
    unittest.main(verbosity=2)
