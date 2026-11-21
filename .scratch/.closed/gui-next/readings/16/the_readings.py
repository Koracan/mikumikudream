"""Ticket 16's readings in one real window: the pointer goes through the door.

Every step is an operator call through the control port. The pointer door finds the controls itself by moving over
the panel (a move presses nothing), so no coordinate in this script is copied out of the QML; every press names the
item it landed on, and the cell is read back through the widgets call.

  - one click on the left arrow of the position X cell moves it one notch down, one click on the right arrow one notch
    up (the arrows of ticket 15 carry -1 and +1);
  - a press inside the cell and 32 logical pixels to the right (4 pixels a notch) moves the number 8 notches;
  - a press that moves less than one notch is a click: no step, and the keyboard goes into the cell;
  - a press on the panel's blank space takes the keyboard out of the cell and the unconfirmed number is confirmed.

Run it from the repository root:

    python .scratch/gui-next/readings/16/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/16
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
MOTION = os.path.join(REPO, "assets", "fixtures", "append-keys.vmd")

READING = []
CHECKS = []


def call(window, name, expression):
    answer = window.call(expression)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got)))


def a_cell(answer, component):
    for row in answer.get("data", {}).get("properties", {}).get("values", []):
        if row.get("component") == component:
            return row
    return {}


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


def pointer(window, name, at, phase, held=False):
    expression = "'window_pointer', at='%s', phase='%s'" % ("%g,%g" % at, phase)
    if held:
        expression += ", held='on'"
    return call(window, name, expression)


def the_item(answer):
    return (answer.get("data") or {}).get("item")


def the_focus(answer):
    return (answer.get("data") or {}).get("focus")


def the_focus_of_the_window(window, name):
    return call(window, name, "'window'")["data"]["focus"]


def find_an_item(window, name, ats):
    """The first pixel of the list whose move the door answers with the item named, and that pixel."""
    for at in ats:
        answer = pointer(window, name + "_probe", at, "move")
        if the_item(answer) == name:
            return at
    return None


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")
    try:
        print("== the window, one model, one bone, one frame")
        answer = call(window, "window", "'window'")
        print("  window %sx%s focus=%s" % (answer["data"]["width"], answer["data"]["height"], answer["data"]["focus"]))
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=1")
        call(window, "set_frame", "'set_frame', frame=12")
        answer = call(window, "widgets_start", "'widgets'")
        body = a_widget(answer, "mmdm_properties_body")
        dock = a_widget(answer, "mmdm_dock_properties")
        print("  the properties dock stands at %s,%s and is %sx%s; its body at %s,%s is %sx%s"
              % (dock["x"], dock["y"], dock["width"], dock["height"],
                 body["x"], body["y"], body["width"], body["height"]))
        print("  the position X cell before anything: %s" % json.dumps(a_cell(answer, "px")))

        print("== zero: the door finds the cell's arrows by moving over the panel (a move presses nothing)")
        the_column = body["x"] + 10
        arrow = find_an_item(window, "mmdm_prop_px_left",
                             [(the_column, y) for y in range(body["y"] + 2, body["y"] + body["height"] - 2, 4)])
        right = None
        if arrow is not None:
            right = find_an_item(window, "mmdm_prop_px_right",
                                 [(x, arrow[1]) for x in range(body["x"] + 20, body["x"] + body["width"], 6)])
        judge("the door found the left arrow of the position X cell", arrow is not None, True)
        judge("the door found the right arrow of the position X cell", right is not None, True)
        if arrow is None or right is None:
            return 1
        print("  the left arrow is the item the door names at %g,%g; the right one at %g,%g"
              % (arrow[0], arrow[1], right[0], right[1]))

        print("== one: a click on the left arrow is one notch down")
        answer = pointer(window, "left_arrow_press", arrow, "press")
        judge("the press landed on the left arrow", the_item(answer), "mmdm_prop_px_left")
        answer = pointer(window, "left_arrow_release", arrow, "release")
        judge("the release landed on the left arrow", the_item(answer), "mmdm_prop_px_left")
        answer = call(window, "widgets_one_down", "'widgets'")
        print("  the position X cell: %s" % json.dumps(a_cell(answer, "px")))
        judge("one click on the left arrow is one notch", a_cell(answer, "px").get("value"), -0.01)
        answer = pointer(window, "right_arrow_press", right, "press")
        judge("the press landed on the right arrow", the_item(answer), "mmdm_prop_px_right")
        pointer(window, "right_arrow_release", right, "release")
        answer = call(window, "widgets_one_up", "'widgets'")
        print("  the position X cell after the right arrow: %s" % json.dumps(a_cell(answer, "px")))
        judge("one click on the right arrow is one notch back", a_cell(answer, "px").get("value"), 0)
        call(window, "screenshot_arrow", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "the_arrow_moved_the_number.png")))

        print("== two: a press inside the cell and 32 pixels right is eight notches")
        inside = (body["x"] + body["width"] // 2, arrow[1])
        answer = pointer(window, "drag_press", inside, "press")
        judge("the press landed on the cell's number", the_item(answer), "mmdm_prop_px_number")
        for step in range(1, 5):
            call(window, "drag_move_%d" % (step * 8),
                 "'window_pointer', at='%g,%g', phase='move', held='on'" % (inside[0] + step * 8, inside[1]))
        answer = call(window, "widgets_eight_notches", "'widgets'")
        print("  the position X cell after 32 pixels: %s" % json.dumps(a_cell(answer, "px")))
        judge("32 pixels of drag is eight notches", a_cell(answer, "px").get("value"), 0.08)
        release = pointer(window, "drag_release", (inside[0] + 32, inside[1]), "release")
        judge("the release landed on the cell's number", the_item(release), "mmdm_prop_px_number")
        answer = call(window, "widgets_after_the_drag", "'widgets'")
        print("  the position X cell after the release: %s" % json.dumps(a_cell(answer, "px")))
        judge("the drag kept the keyboard out of the cell", the_focus(release), "ApplicationWindow")
        call(window, "screenshot_drag", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "the_drag_moved_the_number.png")))

        print("== two b: a press that moves less than one notch is a click, not a drag")
        answer = pointer(window, "click_press", inside, "press")
        judge("the press landed on the cell's number", the_item(answer), "mmdm_prop_px_number")
        pointer(window, "click_move", (inside[0] + 2, inside[1]), "move", held=True)
        answer = pointer(window, "click_release", (inside[0] + 2, inside[1]), "release")
        judge("the click put the keyboard into the cell", the_focus(answer), "mmdm_prop_px")
        answer = call(window, "widgets_after_the_click", "'widgets'")
        print("  the position X cell after the click: %s" % json.dumps(a_cell(answer, "px")))
        judge("a move under one notch moved no notch", a_cell(answer, "px").get("value"), 0.08)

        print("== three: a press on the panel's blank space takes the keyboard out of the cell")
        call(window, "focus_px", "'window_focus', widget='mmdm_prop_px'")
        for key in ("0", "period", "2", "5"):
            call(window, "type_" + key, "'window_key', key='%s'" % key)
        answer = call(window, "widgets_typed", "'widgets'")
        print("  the position X cell while it holds the keyboard: %s" % json.dumps(a_cell(answer, "px")))
        judge("the cell shows the typed number unconfirmed", a_cell(answer, "px").get("text"), "0.25")
        judge("window.focus while the cell holds the keyboard",
              the_focus_of_the_window(window, "window_typed"), "mmdm_prop_px")
        blank = (body["x"] + body["width"] // 2, body["y"] + body["height"] - 12)
        answer = pointer(window, "blank_press", blank, "press")
        judge("the blank press landed on the panel's blank space", the_item(answer), "mmdm_properties_body")
        pointer(window, "blank_release", blank, "release")
        after = the_focus_of_the_window(window, "window_blank")
        print("  window.focus after the blank press: %s" % after)
        judge("the blank press took the keyboard out of the cell", after == "mmdm_prop_px", False)
        answer = call(window, "widgets_blank", "'widgets'")
        print("  the position X cell after the blank press: %s" % json.dumps(a_cell(answer, "px")))
        judge("the keyboard leaving the cell confirmed the number", a_cell(answer, "px").get("text"), "0.250000")
        call(window, "screenshot_blank", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "the_blank_press_left_the_cell.png")))

        print("== four: the door refuses what is not a pixel, a phase or a button")
        for name, expression in (
                ("refuse_a_point", "'window_pointer', at='somewhere', phase='press'"),
                ("refuse_a_phase", "'window_pointer', at='10,10', phase='hover'"),
                ("refuse_a_button", "'window_pointer', at='10,10', phase='press', button='thumb'")):
            answer = call(window, name, expression)
            print("  ok=%s %s" % (answer.get("ok"), (answer.get("message") or "").split(": [FAIL] ")[-1][:120]))
            judge(name, answer.get("ok"), None)
    finally:
        rc = window.close()
    with open(os.path.join(shots, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "calls": READING, "checks": CHECKS}, handle, indent=1,
                  ensure_ascii=False)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"]), json.dumps(one["want"])))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
