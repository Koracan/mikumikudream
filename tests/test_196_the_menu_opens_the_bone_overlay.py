#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: the menu row and the key that lands on it are one live widget's cells, and each state of
#   that switch needs its own run because the menu block the probe prints after the ops is one per process:
#   four launches, one per state (untouched / one click / one press of C / two presses).
"""The View menu's row opens the bone overlay: the row is ticked from the session, and the layer appears.

The criterion reads two things the product reports about itself. The probe's rows: the menu row's landing
(it has to be the render_display operator, on the bones argument, checkable and enabled) and the check
mark before and after the ops, next to render_display's own sentence (overlay=on / overlay=off). And the
pixels: every arm renders one frame through the session's gpu renderer and the picture's four colour
families are counted by their exact colours (the offscreen frame is device pixels at dpr = 1).

One. The row sits in the View menu, lands on render_display with the bones argument, and is not ticked
     while the session's own cell says the overlay is off.
Two. One click turns the cell on, and the same frame the arm renders holds the layer's pixels.
Three. C is the same action: the cell goes on, the picture holds the layer's pixels, and it is the same
     picture the menu row's own arm produced.
Four. A second press of C puts it back: the cell says off and not one pixel of the layer is painted.

Out of scope: what the layer looks like (its sizes, shapes, colours and bone line are judged by the
criteria next to this one on their own pictures), the menu's wording (the catalog holds that), and the
window's own screenshot: the overlay is read on the renderer's offscreen frame, because a window
screenshot is resampled to the widget's logical pixels and is a second ruler.
"""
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

import bone_overlay_pixels as overlay  # noqa: E402
from door_support import door  # noqa: E402
from control_port_support import window_environment  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from png_reading_support import fixture  # noqa: E402
from test_161_the_menu_turns_the_display_switches import menu_rows, step_at  # noqa: E402
from test_59_window_wiring import action_lines  # noqa: E402
from test_70_atomic_bake_products import one_call, script_path, script_source  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t196-bones-menu")

ROW = "mmdm_action_view_bones"
VIEW_MENU = "mmdm_menu_view"
COMMAND = "render_display"

#   The sample is the white-material model: a coloured pixel can only come from the layer under test.
MODEL = "content-rich"
SELECTED_BONE = 2

#   How often each arm moves that row or that key: the untouched arm not at all (the switch starts off),
#   the menu arm once, the key arm once and the last arm twice.
CLICK = one_call("trigger_action", action=ROW)
PRESS = one_call("window_key", key="c")
ARMS = (("off", ()), ("on", (CLICK,)), ("key-on", (PRESS,)), ("on-then-off", (PRESS, PRESS)))
#   The six calls every arm makes before its own: open an empty project and put the model and its motion in
#   it, pick the frame, select a bone, and switch the two other line layers off so nothing else paints over
#   the viewport.
SETUP_CALLS = 6

DISPLAY_BONES = re.compile(r"\boverlay=(on|off)\b")

#   The four signals of the layer, by the exact colour each is declared with.
FAMILIES = (("plain", overlay.PLAIN), ("selected", overlay.SELECTED),
            ("stroke", overlay.SELECTED_LINE), ("ik", overlay.IK))
#   The layer on this sample is hundreds of pixels; what each arm owes is the layer, not a composition.
MIN_LAYER_PIXELS = 200


def shot_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name + ".png")


def the_script(name, clicks):
    """Open the sample, stand on frame 0, select one bone, switch the two other layers off, then the arm's
    own calls, then render this session's frame through the gpu renderer."""
    calls = list(door(fixture(MODEL), fixture(MODEL, ".vmd"))) + [
        one_call("set_frame", frame=0),
        one_call("select_bone", index=SELECTED_BONE),
        one_call("render_display", gizmo="off", grid="off", axes="off"),
        *clicks,
        one_call("render_frame", output=shot_path(name), device="gpu")]
    return script_source(tuple(calls))


def run_the_window(name, source):
    environment = gui_environment()
    env = window_environment()
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for variable in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                     "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX"):
        env.pop(variable, None)
    env["QT_QPA_PLATFORM"] = "windows"
    target = shot_path(name)
    if os.path.isfile(target):
        os.remove(target)
    proc = subprocess.run([environment.exe, "python", "--script", script_path(source)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    return proc, target


def bones_of(step):
    """The cell render_display's own sentence carries: "on" / "off", None when it does not report it."""
    match = DISPLAY_BONES.search((step or {}).get("message") or "")
    return match.group(1) if match else None


def counts_of(picture):
    """How many pixels of each family the picture holds, by the exact colour each is declared with."""
    return dict((name, len(overlay.mask(picture, (colour,)))) for name, colour in FAMILIES)


def drawn_problems(label, counts):
    problems = []
    total = sum(counts.values())
    if total < MIN_LAYER_PIXELS:
        problems.append("%s: the picture holds %d painted pixel(s) of the layer and its four signals are"
                        " what a layer of this sample is made of (at least %d)"
                        % (label, total, MIN_LAYER_PIXELS))
    for name, _colour in FAMILIES:
        if counts[name] < 1:
            problems.append("%s: the %s signal holds not one pixel, so the layer this criterion found is"
                            " not the one the declaration composes" % (label, name))
    return problems


def taken_out_problems(label, counts):
    problems = []
    for name, _colour in FAMILIES:
        if counts[name]:
            problems.append("%s: the %s family still holds %d pixel(s) with the overlay switched off"
                            " (turning it off has to take every one of them out)" % (label, name, counts[name]))
    return problems


def row_problems(label, row):
    problems = []
    if row is None:
        return ["%s: the menu table has no row for %s" % (label, ROW)]
    if row["landing"] != "operator":
        problems.append("%s: it does not land on an operator (landing=%s)" % (label, row["landing"]))
    if row["target"] != COMMAND:
        problems.append("%s: it lands on %s instead of %s" % (label, row["target"], COMMAND))
    if row["args"] != "overlay":
        problems.append("%s: it names the argument %s instead of overlay" % (label, row["args"]))
    if not row["checkable"]:
        problems.append("%s: it is not checkable, so the menu cannot show which way the overlay stands"
                        % label)
    if not row["enabled"]:
        problems.append("%s: it is disabled" % label)
    return problems


class TheMenuOpensTheBoneOverlayTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = {}
        for name, clicks in ARMS:
            proc, target = run_the_window(name, the_script(name, clicks))
            arm = {"proc": proc, "target": target, "picture": None, "blob": text_of(proc)}
            if proc.returncode == 0 and os.path.isfile(target):
                arm["picture"] = overlay.read_png(target)
            with open(os.path.join(TMP, name + ".steps"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write("\n".join(line for line in arm["blob"].splitlines()
                                       if line.startswith("[STEP]") or "[MENU]" in line))
            cls.arms[name] = arm

    def arm(self, name):
        arm = self.arms[name]
        self.assertEqual(arm["proc"].returncode, 0,
                         "the %s arm of the window run has to be green before its readings are read:\n%s"
                         % (name, arm["blob"]))
        self.assertIsNotNone(arm["picture"],
                             "the %s arm wrote no readable frame of the viewport:\n%s"
                             % (name, arm["blob"]))
        return arm

    def test_the_row_is_in_the_view_menu_and_the_check_mark_follows_the_session(self):
        problems = []
        checked = {}
        for name, _clicks in ARMS:
            arm = self.arm(name)
            blob = arm["blob"]
            before = menu_rows(blob)
            after = menu_rows(blob, after=True)
            problems.extend(row_problems("the menu row before the ops (%s)" % name, before.get(ROW)))
            problems.extend(row_problems("the menu row after the ops (%s)" % name, after.get(ROW)))
            if before.get(ROW) is not None and before[ROW]["checked"]:
                problems.append("%s: the row is ticked before anything was clicked, and this session has"
                                " the overlay switched off" % name)
            if after.get(ROW) is not None:
                checked[name] = after[ROW]["checked"]
            action = action_lines(arm["proc"]).get(ROW)
            if action is None:
                problems.append("%s: the window reports no action named %s" % (name, ROW))
                continue
            if action["objectName"] != ROW:
                problems.append("%s: its objectName is %s, not the stable name" % (name, action["objectName"]))
            if action["menu"] != VIEW_MENU:
                problems.append("%s: it sits in the menu %s instead of %s"
                                % (name, action["menu"], VIEW_MENU))
            if action["command"] != COMMAND:
                problems.append("%s: it runs %s instead of %s" % (name, action["command"], COMMAND))
        print("[T196-checked] the row's check mark after the ops: %s" % checked)
        wanted = {"off": False, "on": True, "key-on": True, "on-then-off": False}
        for name in sorted(wanted):
            if name in checked and checked[name] != wanted[name]:
                problems.append("%s: the row's check mark is %s while the session's own cell says the"
                                " overlay is %s"
                                % (name, "on" if checked[name] else "off",
                                   "on" if wanted[name] else "off"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_click_turns_the_switch_on_and_the_layer_appears(self):
        off = self.arm("off")
        on = self.arm("on")
        problems = []
        setup = step_at(off["blob"], SETUP_CALLS - 1)
        if bones_of(setup) != "off":
            problems.append("this session does not start with the overlay switched off (its own line says"
                            " %r): %s" % (bones_of(setup), (setup or {}).get("message")))
        problems.extend(taken_out_problems("the overlay with the menu row untouched", counts_of(off["picture"])))
        click = step_at(on["blob"], SETUP_CALLS)
        if click is None:
            problems.append("the click on %s left no reading behind" % ROW)
        else:
            if click["action"] != ROW:
                problems.append("the click reports the conclusion of %r instead of %s: %s"
                                % (click["action"], ROW, click["message"]))
            if click["command"] != COMMAND:
                problems.append("the click ran %s instead of %s: %s"
                                % (click["command"], COMMAND, click["message"]))
            if (click["ok"], click["status"]) != ("1", "ok"):
                problems.append("the click was refused: %s" % click["message"])
            if bones_of(click) != "on":
                problems.append("after one click the session's own line says %r instead of overlay=on: %s"
                                % (bones_of(click), click["message"]))
        print("[T196-pixels] off: %s; on: %s" % (counts_of(off["picture"]), counts_of(on["picture"])))
        problems.extend(drawn_problems("the overlay one click opened", counts_of(on["picture"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_c_key_turns_the_layer_on_and_the_picture_follows(self):
        pressed = self.arm("key-on")
        clicked = self.arm("on")
        step = step_at(pressed["blob"], SETUP_CALLS)
        problems = []
        if step is None:
            problems.append("the press on c left no reading behind")
        else:
            if (step["ok"], step["status"]) != ("1", "ok"):
                problems.append("the press on c was refused: %s" % step["message"])
            if bones_of(step) != "on":
                problems.append("the press on c says %r where the session's own cell has to read overlay=on: %s"
                                % (bones_of(step), step["message"]))
        pressed_counts = counts_of(pressed["picture"])
        clicked_counts = counts_of(clicked["picture"])
        print("[T196-pixels] after one press of c: %s (the menu row's own arm: %s)"
              % (pressed_counts, clicked_counts))
        problems.extend(drawn_problems("the overlay the c key opened", pressed_counts))
        if pressed_counts != clicked_counts:
            problems.append("the key's arm painted %r and the menu row's arm painted %r: both land on"
                            " the same action of the same session, so the layer they open is one picture"
                            % (pressed_counts, clicked_counts))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_second_press_of_c_puts_it_back_to_zero(self):
        arm = self.arm("on-then-off")
        problems = []
        first = step_at(arm["blob"], SETUP_CALLS)
        second = step_at(arm["blob"], SETUP_CALLS + 1)
        for label, step, wanted in (("the first press of c", first, "on"),
                                    ("the second press of c", second, "off")):
            if step is None:
                problems.append("%s left no reading behind" % label)
                continue
            if (step["ok"], step["status"]) != ("1", "ok"):
                problems.append("%s was refused: %s" % (label, step["message"]))
            if bones_of(step) != wanted:
                problems.append("%s says %r where the session's own cell has to read overlay=%s: %s"
                                % (label, bones_of(step), wanted, step["message"]))
        print("[T196-pixels] after two presses of c: %s" % counts_of(arm["picture"]))
        problems.extend(taken_out_problems("the overlay after the second press of c", counts_of(arm["picture"])))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
