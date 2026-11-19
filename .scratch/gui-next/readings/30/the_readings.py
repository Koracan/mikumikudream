"""Ticket 30's readings in one real window: a key does not move the playhead, the ruler does.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself.

  1. a pointer press on a solid diamond selects that key and leaves the playhead where it stood;
  2. the key call the press lands on (select_key) leaves the same set, and a control press adds a key;
  3. the ruler moves the playhead to the frame under it and leaves the key set alone;
  4. the drag across the rows is the box, and it is the one press on the rows that still lands the playhead.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/30/the_readings.py build/mmdm_gui.exe build/readings/30 build/readings/30/data
"""

import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
MOTION = os.path.join(REPO, "assets", "fixtures", "append-keys.vmd")

LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16

READING = []
CHECKS = []
NUMBERS = {}


def call(window, name, expression):
    answer = window.call(expression)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got)))
    return ok


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


def pointer(window, name, at, phase, ctrl=False, shift=False, held=False):
    extra = ""
    if ctrl:
        extra += ", ctrl='on'"
    if shift:
        extra += ", shift='on'"
    if held:
        extra += ", held='on'"
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'%s" % (at[0], at[1], phase, extra))


def a_click(window, name, at, ctrl=False, shift=False):
    pointer(window, name + "_press", at, "press", ctrl=ctrl, shift=shift)
    return pointer(window, name + "_release", at, "release", ctrl=ctrl, shift=shift)


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def pairs_of(shown):
    return [[one.get("row"), one.get("frame")] for one in (shown.get("selected_keys") or [])]


def the_pairs(window, name):
    return pairs_of(the_time_view(window, name))


class TheGrid:
    """Where the grid stands in the window, and how a row and a frame land inside it."""

    def __init__(self, window):
        self.box = a_widget(call(window, "widgets", "'widgets'"), "mmdm_time_view_grid")
        self.width = call(window, "window_for_the_ratio", "'window'")["data"]["width"]

    def note_the_picture(self, picture, shown):
        from PIL import Image
        self.ratio = Image.open(picture).size[0] // self.width
        self.zoom = shown["zoom"]

    def x_of_frame(self, frame, shown):
        return self.box["x"] + LABEL_WIDTH + (frame - shown["scroll"]) * self.zoom

    def y_of_row(self, row):
        return self.box["y"] + RULER_HEIGHT + row * ROW_HEIGHT + ROW_HEIGHT // 2

    def row_of(self, shown, identity):
        return shown["drawn"].index(identity)

    def at(self, shown, identity, frame):
        return (self.x_of_frame(frame, shown), self.y_of_row(self.row_of(shown, identity)))

    def the_ruler(self, shown, frame):
        return (self.x_of_frame(frame, shown), self.box["y"] + RULER_HEIGHT // 2)


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        print("== the window: one model, two keyed bones, keys on frames 10, 20 and 30")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        for bone in (7, 8):
            call(window, "select_bone_%d" % bone, "'select_bone', index=%d" % bone)
            for frame in (10, 20, 30):
                call(window, "keypose_%d_%d" % (bone, frame), "'keypose', bone=None, frame=%d" % frame)
        call(window, "select_bone_7_again", "'select_bone', index=7")
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_5", "'set_frame', frame=5")
        grid = TheGrid(window)
        shot = os.path.join(shots, "the_grid_before_any_click.png")
        call(window, "screenshot_before", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot, the_time_view(window, "time_view_before_any_click"))
        shown = the_time_view(window, "time_view_before_any_click")
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        judge("the playhead stands on 5 to begin with", shown["frame"], 5)
        judge("no key is selected to begin with", the_pairs(window, "held_before_any_click"), [])

        print("== one: a press on a solid diamond selects the key and leaves the playhead")
        a_click(window, "the_key_of_bone_7_at_10", grid.at(shown, "bone:7", 10))
        after = the_time_view(window, "time_view_after_the_key_of_bone_7_at_10")
        print("  the diamond of bone:7 at frame 10: key set %s, playhead %s"
              % (json.dumps(the_pairs(window, "held_after_the_key")), after["frame"]))
        judge("the press on the diamond holds that key", the_pairs(window, "held_after_the_key"), [["bone:7", 10]])
        judge("the press on the diamond leaves the playhead on 5", after["frame"], 5)
        judge("the cell the press names is the key's", [after.get("selected_key_present"),
                                                       after.get("selected_key_row"), after.get("selected_key_frame")],
              [True, "bone:7", 10])
        a_click(window, "the_key_of_bone_7_at_20", grid.at(shown, "bone:7", 20))
        after = the_time_view(window, "time_view_after_the_key_of_bone_7_at_20")
        judge("a press on another frame's key leaves the playhead on 5 as well", after["frame"], 5)
        judge("the selection moved to that other key", the_pairs(window, "held_after_the_other_key"), [["bone:7", 20]])
        shot = os.path.join(shots, "after_the_key_click.png")
        call(window, "screenshot_after_the_key", "'screenshot', path=" + a_quoted(shot))
        NUMBERS["key_click"] = {"at": list(grid.at(shown, "bone:7", 20)), "frame": after["frame"],
                                "held": the_pairs(window, "held_after_the_other_key")}

        print("== two: the press and the key call it lands on leave the same key set and the same playhead")
        call(window, "set_frame_5_again", "'set_frame', frame=5")
        call(window, "the_key_of_bone_8_at_20", "'select_key', row='bone:8', frame=20")
        plain = the_time_view(window, "time_view_after_the_call")
        a_click(window, "the_key_of_bone_8_at_20_by_the_pointer", grid.at(shown, "bone:8", 20))
        pressed = the_time_view(window, "time_view_after_the_pointer")
        a_click(window, "the_key_of_bone_8_at_30_by_the_pointer", grid.at(shown, "bone:8", 30), ctrl=True)
        added = the_time_view(window, "time_view_after_the_ctrl_click")
        print("  select_key bone:8@20 -> held %s, playhead %s; the pointer -> held %s; ctrl -> held %s, playhead %s"
              % (json.dumps(pairs_of(plain)), plain["frame"], json.dumps(pairs_of(pressed)),
                 json.dumps(pairs_of(added)), added["frame"]))
        judge("the plain call holds the key and leaves the playhead", [pairs_of(plain),
                                                                       plain["frame"]], [[["bone:8", 20]], 5])
        judge("the press on that diamond leaves the same set and the same playhead",
              [pairs_of(pressed), pressed["frame"]], [pairs_of(plain), plain["frame"]])
        judge("the control click adds a key and still leaves the playhead",
              [pairs_of(added), added["frame"]],
              [[["bone:8", 20], ["bone:8", 30]], 5])
        NUMBERS["calls"] = {"plain": {"frame": plain["frame"], "held": pairs_of(plain)},
                            "pressed": {"frame": pressed["frame"], "held": pairs_of(pressed)},
                            "ctrl": {"frame": added["frame"], "held": pairs_of(added)}}

        print("== three: the ruler moves the playhead and leaves the key set alone")
        held_before = the_pairs(window, "held_before_the_ruler")
        ruler = grid.the_ruler(shown, 30)
        a_click(window, "the_ruler_at_30", ruler)
        after = the_time_view(window, "time_view_after_the_ruler")
        print("  the ruler at frame 30 (%s): playhead %s, key set %s"
              % (json.dumps(list(ruler)), after["frame"], json.dumps(the_pairs(window, "held_after_the_ruler"))))
        judge("the ruler click puts the playhead on 30", after["frame"], 30)
        judge("the ruler click leaves the key set alone", the_pairs(window, "held_after_the_ruler"), held_before)
        a_click(window, "the_ruler_at_12", grid.the_ruler(shown, 12))
        second = the_time_view(window, "time_view_after_the_second_ruler_click")
        judge("a second ruler click moves the playhead again, to 12", second["frame"], 12)
        judge("the second ruler click leaves the key set alone", the_pairs(window, "held_after_the_second_ruler"),
              held_before)
        shot = os.path.join(shots, "after_the_ruler_click.png")
        call(window, "screenshot_after_the_ruler", "'screenshot', path=" + a_quoted(shot))
        NUMBERS["ruler"] = {"click": [list(ruler), 30, list(grid.the_ruler(shown, 12)), 12],
                            "held": held_before}
        call(window, "set_frame_5_once_more", "'set_frame', frame=5")

        print("== four: the drag across the rows is the box, and it still lands the playhead")
        start = grid.at(shown, "bone:7", 10)
        end = grid.at(shown, "bone:8", 20)
        pointer(window, "the_box_press", start, "press")
        pointer(window, "the_box_drag", end, "move", held=True)
        pointer(window, "the_box_release", end, "release")
        after = the_time_view(window, "time_view_after_the_box")
        print("  the box from bone:7@10 to bone:8@20: playhead %s, held %s"
              % (after["frame"], json.dumps(the_pairs(window, "held_after_the_box"))))
        judge("the box lands the playhead on the frame it let go on", after["frame"], 20)
        judge("the box holds the keys of the block it covers", the_pairs(window, "held_after_the_box"),
              [["bone:7", 10], ["bone:7", 20], ["bone:8", 10], ["bone:8", 20]])
        NUMBERS["box"] = {"frame": after["frame"], "held": the_pairs(window, "held_after_the_box")}
        NUMBERS["grid"] = {k: grid.box[k] for k in ("x", "y", "width", "height")}
        NUMBERS["ratio"] = grid.ratio
        NUMBERS["zoom"] = shown["zoom"]
        NUMBERS["scroll"] = shown["scroll"]
    finally:
        rc = window.close()
    log_path = os.path.join(window.data_root, "gui.log")
    lines = []
    if os.path.isfile(log_path):
        with open(log_path, "rb") as handle:
            lines = handle.read().decode("utf-8", "replace").splitlines()
        if os.path.abspath(log_path) != os.path.abspath(os.path.join(shots, "gui.log")):
            shutil.copyfile(log_path, os.path.join(shots, "gui.log"))
    fail = [line for line in lines if line.startswith("[FAIL]")]
    print("== the log, %d lines, %d failure(s)" % (len(lines), len(fail)))
    for line in fail[:6]:
        print("    %s" % line[:200])
    NUMBERS["log"] = {"lines": len(lines), "fail": fail}
    with open(os.path.join(shots, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "numbers": NUMBERS, "checks": CHECKS, "calls": READING}, handle,
                  indent=1, ensure_ascii=False)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"]), json.dumps(one["want"])))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
