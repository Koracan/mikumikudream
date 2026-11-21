"""Ticket 15's readings in one real window: the cell's margins, the keyboard leaving it, and a step.

One window, every step an operator call through the control port, and every picture the window's own screenshot
operator. The pointer itself is not scriptable in this window (no operator sends a press to a panel widget), so the
three things a press does are read at the doors they take:

  - the margins are measured off the two pictures,
  - the keyboard leaving a cell is one real focus move through window_focus (the press on the panel's blank space asks
    the panel for the keyboard, which is the same move),
  - a notch is the properties call's step phase, which is what an arrow and one notch of a drag hand it.

Run it from the repository root:

    python .scratch/gui-next/readings/15/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/15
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


def call(window, name, expression):
    answer = window.call(expression)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def a_cell(answer, component):
    for row in answer.get("data", {}).get("properties", {}).get("values", []):
        if row.get("component") == component:
            return row
    return {}


def the_cells(answer, components):
    return [a_cell(answer, one) for one in components]


def the_status(answer):
    return answer.get("data", {}).get("status", "")


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")
    try:
        print("== the window, one model, one bone, one frame")
        answer = call(window, "window", "'window'")
        print("  window %sx%s focus=%s" % (answer["data"]["width"], answer["data"]["height"],
                                           answer["data"]["focus"]))
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=1")
        call(window, "set_frame", "'set_frame', frame=12")

        print("== one: the keyboard goes into a cell and a key is typed into it")
        answer = call(window, "focus_px", "'window_focus', widget='mmdm_prop_px'")
        print("  focus %s" % answer["data"]["focus"])
        answer = call(window, "type_5", "'window_key', key='5'")
        print("  the press landed on %s (accepted %s), focus stays %s"
              % (answer["data"]["landed"], answer["data"]["accepted"], answer["data"]["focus_after"]))
        answer = call(window, "widgets_typed", "'widgets'")
        print("  px cell while typed: %s" % json.dumps(a_cell(answer, "px")))
        call(window, "screenshot_typed", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "the_cell_holds_the_keyboard.png")))

        print("== two: the keyboard leaves the cell (what a press on the panel's blank space does)")
        answer = call(window, "focus_viewport", "'window_focus', widget='mmdm_viewport'")
        print("  focus %s" % answer["data"]["focus"])
        answer = call(window, "window_after", "'window'")
        print("  the window's focus now reads %s" % answer["data"]["focus"])
        answer = call(window, "widgets_blurred", "'widgets'")
        print("  px cell after the keyboard left: %s" % json.dumps(a_cell(answer, "px")))
        print("  the four rotation cells: %s" % json.dumps(the_cells(answer, ("rx", "ry", "rz", "rw"))))
        answer = call(window, "status_blurred", "'refresh_widgets'")
        print("  status: %s" % the_status(answer))
        answer = call(window, "phase_blur", "'properties_field', component='px', phase='blur', text='5'")
        print("  the phase that road uses: %s, value %s, held %s"
              % (answer["data"]["phase"], answer["data"]["value"], answer["data"]["held"]))
        call(window, "screenshot_blurred", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "after_the_keyboard_left.png")))

        print("== two b: the confirm that cannot land is cancelled instead")
        call(window, "focus_rx", "'window_focus', widget='mmdm_prop_rx'")
        call(window, "rx_zero", "'window_key', key='0'")
        call(window, "focus_rw", "'window_focus', widget='mmdm_prop_rw'")
        answer = call(window, "rw_zero", "'window_key', key='0'")
        print("  the last key landed on %s" % answer["data"]["landed"])
        answer = call(window, "widgets_zeroed", "'widgets'")
        print("  the four rotation cells while they hold zero: %s"
              % json.dumps(the_cells(answer, ("rx", "ry", "rz", "rw"))))
        answer = call(window, "status_zeroed", "'refresh_widgets'")
        print("  status while they hold zero: %s" % the_status(answer))
        call(window, "focus_viewport_again", "'window_focus', widget='mmdm_viewport'")
        answer = call(window, "widgets_refused", "'widgets'")
        print("  the problem line: %s" % json.dumps(
            answer["data"]["properties"]["problem"], ensure_ascii=False))
        print("  the four rotation cells after the refusal: %s"
              % json.dumps(the_cells(answer, ("rx", "ry", "rz", "rw"))))
        answer = call(window, "status_refused", "'refresh_widgets'")
        print("  status after the refusal: %s" % the_status(answer))
        call(window, "screenshot_cancelled", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "the_cancelled_blur.png")))

        print("== three: one notch, eight notches, and nine notches back")
        call(window, "focus_px_again", "'window_focus', widget='mmdm_prop_px'")
        call(window, "return", "'window_key', key='return'")
        answer = call(window, "before_stepping", "'properties_field', component='px', phase='blur', text='0.5'")
        print("  px before: %s" % answer["data"]["value"])
        answer = call(window, "one_notch", "'properties_field', component='px', phase='step', text='1'")
        print("  one notch up: phase %s value %s" % (answer["data"]["phase"], answer["data"]["value"]))
        print("  px cell: %s" % json.dumps(a_cell(call(window, "widgets_one", "'widgets'"), "px")))
        answer = call(window, "eight_notches", "'properties_field', component='px', phase='step', text='8'")
        print("  eight notches up (32 px at 4 px a notch): value %s" % answer["data"]["value"])
        print("  px cell: %s" % json.dumps(a_cell(call(window, "widgets_eight", "'widgets'"), "px")))
        answer = call(window, "nine_down", "'properties_field', component='px', phase='step', text='-9'")
        print("  nine notches down: value %s" % answer["data"]["value"])
        print("  px cell: %s" % json.dumps(a_cell(call(window, "widgets_nine", "'widgets'"), "px")))
        call(window, "screenshot_steps", "'screenshot', path=" + a_quoted(
            os.path.join(shots, "after_the_steps.png")))

        print("== three b: the pose door does not hold a framing number, so it refuses that step")
        answer = call(window, "camera_step_refused", "'properties_field', component='camera_fov', phase='step', text='1'")
        print("  ok=%s refusal=%s" % (answer.get("ok"), (answer.get("message") or "").split(": [FAIL] ")[-1]))
        answer = call(window, "widgets_camera", "'widgets'")
        print("  the camera's fov cell: %s" % json.dumps(
            [row for row in answer["data"]["properties"]["camera"]["values"] if row["component"] == "camera_fov"]))
    finally:
        rc = window.close()
    with open(os.path.join(shots, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "calls": READING}, handle, indent=1, ensure_ascii=False)
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
