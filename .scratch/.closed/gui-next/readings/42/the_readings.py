"""Ticket 42's readings: the four gesture rules the user named.

Every step is one operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only pictures are the ones the window writes about itself.

  1. the leftmost column's diamond is painted on the column's own left edge, so its left half stands over the names
     column: a press there takes the same key as the centre and the right half, and one pixel further left (inside the
     names column, off the diamond) takes nothing;
  2. a rectangle leaves the frame where it stood, with no modifier and with each of them;
  3. a control press on a blank cell, a hollow diamond or the room under the last row writes nothing at all, and a
     press with no modifier on the same blank still clears the set;
  4. a control rectangle adds the keys it covers to the set that is already there, and a plain one replaces it.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/42/the_readings.py build/mmdm_gui.exe build/readings/42 build/readings/42/data \
        [the build before this ticket]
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
BONES = (7, 8, 9)
FRAMES = (10, 20, 30)
STANDING = 5
LEFTMOST = 10
WIDE_ZOOM = 48

LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16

LINK = [153, 235, 255]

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


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def the_gesture(window, name):
    return call(window, name, "'time_gesture'").get("data") or {}


def held_of(shown):
    return [[one.get("row"), one.get("frame")] for one in (shown.get("selected_keys") or [])]


def the_anchor_of(shown):
    return [shown.get("selected_key_anchor_row"), shown.get("selected_key_anchor_frame")]


def pointer(window, name, at, phase, held=False, ctrl=False, shift=False):
    extra = ""
    if held:
        extra += ", held='on'"
    if ctrl:
        extra += ", ctrl='on'"
    if shift:
        extra += ", shift='on'"
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'%s" % (at[0], at[1], phase, extra))


def a_click(window, name, at, ctrl=False, shift=False):
    pointer(window, name + "_press", at, "press", ctrl=ctrl, shift=shift)
    return pointer(window, name + "_release", at, "release")


def a_drag(window, name, start, end, ctrl=False, shift=False):
    pointer(window, name + "_press", start, "press", ctrl=ctrl, shift=shift)
    pointer(window, name + "_move", end, "move", held=True, ctrl=ctrl, shift=shift)
    return pointer(window, name + "_release", end, "release", ctrl=ctrl, shift=shift)


class TheGrid:
    """Where the grid stands in the window and how a row and a frame land inside it."""

    def __init__(self, window):
        self.box = a_widget(call(window, "widgets", "'widgets'"), "mmdm_time_view_grid")
        self.window_width = (call(window, "window_for_the_ratio", "'window'").get("data") or {}).get("width") or 1
        self.ratio = 1

    def note_the_picture(self, shot):
        from PIL import Image
        self.ratio = max(1, Image.open(shot).size[0] // max(1, self.window_width))

    def x_of_frame(self, shown, frame):
        return self.box["x"] + LABEL_WIDTH + (frame - shown["scroll"]) * shown["zoom"]

    def y_of_row(self, shown, identity):
        return self.box["y"] + RULER_HEIGHT + shown["drawn"].index(identity) * ROW_HEIGHT + ROW_HEIGHT // 2

    def at(self, shown, identity, frame):
        return (self.x_of_frame(shown, frame), self.y_of_row(shown, identity))

    def the_left_edge(self, shown):
        return self.box["x"] + LABEL_WIDTH

    def under_the_rows(self, shown, frame):
        return (self.x_of_frame(shown, frame),
                self.box["y"] + RULER_HEIGHT + len(shown["drawn"]) * ROW_HEIGHT + 4)


def the_paint_left_of_the_edge(path, edge_x, y, ratio):
    """The painted columns of the names column on one line, in device pixels, and the colour they are painted in."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    x = int(round(edge_x * ratio))
    y_device = int(round(y * ratio))
    ground = list(im.getpixel((max(0, x - 40 * ratio), y_device)))
    painted = []
    for step in range(1, 20 * ratio + 1):
        if x - step < 0:
            break
        rgb = list(im.getpixel((x - step, y_device)))
        if sum(abs(a - b) for a, b in zip(rgb, LINK)) >= sum(abs(a - b) for a, b in zip(rgb, ground)):
            break
        painted.append(x - step)
    return {"device": len(painted), "logical": round(len(painted) / float(ratio), 2),
            "leftmost_device": min(painted) if painted else None, "ground": ground,
            "colour": list(im.getpixel((min(painted), y_device))) if painted else None}


def the_stage(window):
    call(window, "window", "'window'")
    call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
    for bone in BONES:
        call(window, "select_bone_%d" % bone, "'select_bone', index=%d" % bone)
        for frame in FRAMES:
            call(window, "keypose_%d_%d" % (bone, frame), "'keypose', bone=None, frame=%d" % frame)
    call(window, "the_keyed_rows", "'time_display', filter='with_keys'")
    call(window, "the_playhead_away", "'set_frame', frame=%d" % STANDING)


def the_leftmost_column(window, grid, shots, tag="", prefix=""):
    """The three pixel groups across the leftmost column's mark, and the one pixel past it, each a press of its own."""
    call(window, "the_wide_zoom_%s" % (tag or "now"), "'time_display', zoom=%d, scroll=%d, scroll_row=0"
         % (WIDE_ZOOM, LEFTMOST))
    shown = the_time_view(window, "time_view_%s" % (tag or "leftmost"))
    shot = os.path.join(shots, "%sthe_leftmost_column.png" % prefix)
    call(window, "screenshot_%s" % (tag or "leftmost"), "'screenshot', path=" + a_quoted(shot))
    grid.note_the_picture(shot)
    edge = grid.the_left_edge(shown)
    row = grid.y_of_row(shown, "bone:7")
    paint = the_paint_left_of_the_edge(shot, edge, row, grid.ratio)
    print("  zoom %d, first frame %d: the grid's left edge is x=%.1f and the mark of bone:7@%d is painted %s px"
          " left of it (%s device px of %s)" % (shown["zoom"], shown["scroll"], edge, LEFTMOST, paint["logical"],
                                                paint["device"], json.dumps(paint["colour"])))
    probes = {}
    for name, offset in (("the left half", -3), ("the centre", 0), ("the right half", 3),
                         ("one pixel past the paint", -6)):
        at = (edge + offset, row)
        call(window, "clear_for_%s_%s" % (name.replace(" ", "_"), tag or "now"), "'clear_key_selection'")
        pointer(window, "%s_%s_press" % (name.replace(" ", "_"), tag or "now"), at, "press")
        answer = the_gesture(window, "%s_%s_gesture" % (name.replace(" ", "_"), tag or "now"))
        pointer(window, "%s_%s_release" % (name.replace(" ", "_"), tag or "now"), at, "release")
        held = held_of(the_time_view(window, "held_after_%s_%s" % (name.replace(" ", "_"), tag or "now")))
        probes[name] = {"offset": offset, "at": [at[0], at[1]], "region": answer.get("region"),
                        "from_row": answer.get("from_row"), "from_frame": answer.get("from_frame"),
                        "has_key": answer.get("has_key"), "key_frame": answer.get("key_frame"), "held": held}
        print("  %-25s at %6.1f,%4.1f -> region %-6s from_row %-8s from_frame %-4s key_frame %-4s held %s"
              % (name, at[0], at[1], answer.get("region"), json.dumps(answer.get("from_row")),
                 answer.get("from_frame"), json.dumps(answer.get("key_frame")), json.dumps(held)))
    return {"edge": edge, "row": row, "zoom": shown["zoom"], "scroll": shown["scroll"],
            "paint": paint, "probes": probes, "shot": shot, "drawn": shown["drawn"], "frame": shown["frame"]}


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    before = argv[3] if len(argv) > 3 else None
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        print("== the window: one model, three keyed bones, keys on frames 10, 20 and 30")
        the_stage(window)
        grid = TheGrid(window)
        shown = the_time_view(window, "time_view_the_stage")
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d; zoom %(zoom)d, first frame %(scroll)d"
              % dict(grid.box, zoom=shown["zoom"], scroll=shown["scroll"]))
        judge("the row model draws the three keyed bones under their aggregate rows",
              shown["drawn"], ["model:0", "group:ungrouped", "bone:7", "bone:8", "bone:9"])
        judge("nothing is selected and the playhead stands on 5", [held_of(shown), shown["frame"]], [[], STANDING])

        print("== one: the left half of the leftmost column's diamond takes its key too")
        leftmost = the_leftmost_column(window, grid, shots)
        NUMBERS["the_leftmost_column"] = leftmost
        probes = leftmost["probes"]
        judge("the mark is painted into the names column, so its left half is there to press",
              leftmost["paint"]["device"] > 0, True)
        judge("the left half, the centre and the right half all take the same key",
              [probes["the left half"]["held"], probes["the centre"]["held"], probes["the right half"]["held"]],
              [[["bone:7", 10]]] * 3)
        judge("and each of the three is a press on the grid which names the key under it",
              [[probes[one]["region"], probes[one]["from_row"], probes[one]["key_frame"], probes[one]["has_key"]]
               for one in ("the left half", "the centre", "the right half")],
              [["grid", "bone:7", 10, True]] * 3)
        judge("the half in the names column names the leftmost column's cell",
              [probes["the left half"]["from_frame"], probes["the centre"]["from_frame"]],
              [LEFTMOST, LEFTMOST])
        judge("one pixel past the paint, inside the names column, takes nothing and names no row",
              [probes["one pixel past the paint"]["held"], probes["one pixel past the paint"]["region"],
               probes["one pixel past the paint"]["from_row"], probes["one pixel past the paint"]["has_key"],
               probes["one pixel past the paint"]["key_frame"]],
              [[], "names", None, False, None])
        judge("a press in the names column away from the mark still does nothing either",
              [probes["one pixel past the paint"]["held"], probes["one pixel past the paint"]["from_row"]],
              [[], None])

        print("== two: a rectangle leaves the frame where it stood")
        call(window, "the_default_display_again", "'time_display', zoom=8, scroll=0, scroll_row=0")
        shown = the_time_view(window, "time_view_the_default_display_again")
        judge("the display is back to the default zoom and the first frame, for the bands and the clicks",
              [shown["zoom"], shown["scroll"]], [8, 0])
        bands = {}
        for name, ctrl, shift in (("plain", False, False), ("ctrl", True, False), ("shift", False, True)):
            call(window, "standing_before_the_%s_band" % name, "'set_frame', frame=%d" % STANDING)
            before_the_band = the_time_view(window, "time_view_before_the_%s_band" % name)
            a_drag(window, "the_%s_band" % name, grid.at(before_the_band, "bone:7", 10),
                   grid.at(before_the_band, "bone:9", 30), ctrl=ctrl, shift=shift)
            after_the_band = the_time_view(window, "time_view_after_the_%s_band" % name)
            bands[name] = {"frame_before": before_the_band["frame"], "frame_after": after_the_band["frame"],
                           "held": held_of(after_the_band), "anchor": the_anchor_of(after_the_band)}
            print("  the %-5s rectangle: frame %s -> %s, held %s"
                  % (name, before_the_band["frame"], after_the_band["frame"], json.dumps(held_of(after_the_band))))
        NUMBERS["the_frame_of_a_rectangle"] = bands
        judge("the plain rectangle leaves the frame on 5", bands["plain"]["frame_after"], STANDING)
        judge("and so does the ctrl rectangle", bands["ctrl"]["frame_after"], STANDING)
        judge("and so does the shift rectangle", bands["shift"]["frame_after"], STANDING)
        judge("the plain rectangle still holds every key it covers", bands["plain"]["held"],
              [["bone:7", 10], ["bone:7", 20], ["bone:7", 30], ["bone:8", 10], ["bone:8", 20], ["bone:8", 30],
               ["bone:9", 10], ["bone:9", 20], ["bone:9", 30]])

        print("== three: ctrl on a blank does nothing, and no modifier on the same blank clears")
        call(window, "clear_before_the_blanks", "'clear_key_selection'")
        a_click(window, "pick_bone_7_at_10", grid.at(shown, "bone:7", 10))
        a_click(window, "add_bone_8_at_20", grid.at(shown, "bone:8", 20), ctrl=True)
        held_two = the_time_view(window, "time_view_before_the_blanks")
        print("  the set before the blanks: %s, anchor %s, frame %s"
              % (json.dumps(held_of(held_two)), json.dumps(the_anchor_of(held_two)), held_two["frame"]))
        blanks = {}
        for name, at, note in (
                ("a blank cell", grid.at(shown, "bone:7", 15), "the row of bone:7, frame 15"),
                ("a hollow diamond", grid.at(shown, "model:0", 20), "the model row's mark at frame 20"),
                ("the room under the last row", grid.under_the_rows(shown, 12), "no cell at all")):
            a_click(window, "ctrl_%s" % name.replace(" ", "_"), at, ctrl=True)
            after = the_time_view(window, "time_view_after_ctrl_%s" % name.replace(" ", "_"))
            blanks[name] = {"at": [at[0], at[1]], "held": held_of(after), "anchor": the_anchor_of(after),
                            "frame": after["frame"], "note": note}
            print("  ctrl on %-28s (%s): held %s, anchor %s, frame %s"
                  % (name, note, json.dumps(held_of(after)), json.dumps(the_anchor_of(after)), after["frame"]))
        NUMBERS["ctrl_on_a_blank"] = {"before": {"held": held_of(held_two), "anchor": the_anchor_of(held_two),
                                                 "frame": held_two["frame"]}, "after": blanks}
        judge("a ctrl press on a blank cell leaves the set, the anchor and the frame alone",
              [blanks["a blank cell"]["held"], blanks["a blank cell"]["anchor"], blanks["a blank cell"]["frame"]],
              [held_of(held_two), the_anchor_of(held_two), held_two["frame"]])
        judge("a ctrl press on a hollow diamond leaves them alone too",
              [blanks["a hollow diamond"]["held"], blanks["a hollow diamond"]["anchor"]],
              [held_of(held_two), the_anchor_of(held_two)])
        judge("and so does a ctrl press under the last row",
              [blanks["the room under the last row"]["held"], blanks["the room under the last row"]["anchor"]],
              [held_of(held_two), the_anchor_of(held_two)])
        a_click(window, "plain_blank_cell", grid.at(shown, "bone:7", 15))
        cleared = the_time_view(window, "time_view_after_the_plain_blank")
        print("  no modifier on the same blank cell: held %s, anchor %s, frame %s"
              % (json.dumps(held_of(cleared)), json.dumps(the_anchor_of(cleared)), cleared["frame"]))
        judge("the same blank with no modifier still clears the set and the anchor",
              [held_of(cleared), the_anchor_of(cleared)], [[], ["", -1]])
        judge("and the clear still leaves the frame alone", cleared["frame"], held_two["frame"])
        NUMBERS["the_plain_blank"] = {"held": held_of(cleared), "anchor": the_anchor_of(cleared),
                                      "frame": cleared["frame"]}

        print("== four: a ctrl rectangle adds to the set, a plain one replaces it")
        call(window, "clear_before_the_adds", "'clear_key_selection'")
        call(window, "standing_before_the_adds", "'set_frame', frame=%d" % STANDING)
        a_click(window, "add_pick_bone_7_at_10", grid.at(shown, "bone:7", 10))
        a_click(window, "add_pick_bone_8_at_20", grid.at(shown, "bone:8", 20), ctrl=True)
        held_before_the_add = the_time_view(window, "time_view_before_the_add")
        print("  the set before the ctrl rectangle: %s, anchor %s"
              % (json.dumps(held_of(held_before_the_add)), json.dumps(the_anchor_of(held_before_the_add))))
        a_drag(window, "the_ctrl_rectangle_of_two_new_keys", grid.at(shown, "bone:9", 20),
               grid.at(shown, "bone:9", 30), ctrl=True)
        added = the_time_view(window, "time_view_after_the_ctrl_rectangle")
        print("  a ctrl rectangle over bone:9@20..30 (two keys, neither held): %s"
              % json.dumps(held_of(added)))
        judge("the ctrl rectangle has the two keys it held and the two it covered, originals first",
              held_of(added), [["bone:7", 10], ["bone:8", 20], ["bone:9", 20], ["bone:9", 30]])
        judge("two held keys plus two covered keys are four keys, with no duplicate",
              [len(held_of(held_before_the_add)), len(held_of(added)), len(set(map(tuple, held_of(added))))],
              [2, 4, 4])
        judge("the ctrl rectangle leaves the frame on 5", added["frame"], STANDING)
        a_drag(window, "the_ctrl_rectangle_over_a_held_key", grid.at(shown, "bone:8", 20),
               grid.at(shown, "bone:9", 30), ctrl=True)
        overlapping = the_time_view(window, "time_view_after_the_overlapping_ctrl_rectangle")
        print("  a ctrl rectangle over bone:8@20..bone:9@30 (one of its keys already held): %s"
              % json.dumps(held_of(overlapping)))
        judge("a key the rectangle covers and the set already holds stays where it was, once",
              held_of(overlapping),
              [["bone:7", 10], ["bone:8", 20], ["bone:9", 20], ["bone:9", 30], ["bone:8", 30]])
        call(window, "clear_before_the_plain_rectangle", "'clear_key_selection'")
        a_click(window, "plain_pick_bone_7_at_10", grid.at(shown, "bone:7", 10))
        a_drag(window, "the_plain_rectangle", grid.at(shown, "bone:9", 20), grid.at(shown, "bone:9", 30))
        replaced = the_time_view(window, "time_view_after_the_plain_rectangle")
        print("  a plain rectangle over the same two keys: %s" % json.dumps(held_of(replaced)))
        judge("the plain rectangle replaces the set with the two keys of the box",
              held_of(replaced), [["bone:9", 20], ["bone:9", 30]])
        NUMBERS["the_rectangle_rules"] = {
            "before": held_of(held_before_the_add), "ctrl": held_of(added), "ctrl_overlapping": held_of(overlapping),
            "plain": held_of(replaced), "frame_after_the_ctrl_rectangle": added["frame"]}

        print("== five: the rules live in the one script, and the band path writes no frame")
        script = os.path.join(REPO, "src", "python_scripts", "time_view_gesture.py")
        with open(script, encoding="utf-8") as handle:
            source = handle.read()
        rectangle = source[source.index("def a_rectangle("):source.index("def the_ruler(")]
        click = source[source.index("def a_click("):source.index("def a_rectangle(")]
        print("  the rectangle branch: %s" % json.dumps([line.strip() for line in rectangle.splitlines()
                                                          if "frame" in line or "clear" in line]))
        judged = {"rectangle_names_no_frame": "set_frame" not in rectangle,
                  "both_branches_still_clear": "clear_key_selection" in rectangle and "clear_key_selection" in click,
                  "the_click_clears_only_without_a_modifier": "not gesture['ctrl'] and not gesture['shift']" in click,
                  "the_rectangle_adds_only_what_is_not_held": "if key not in held" in rectangle}
        NUMBERS["the_script"] = judged
        for what, ok in judged.items():
            judge(what.replace("_", " "), ok, True)

        print("== the log")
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
    for line in fail[:8]:
        print("    %s" % line[:240])
    judge("the window's log carries no failure line", fail, [])
    judge("the window closed with no error", rc, 0)
    NUMBERS["log"] = {"lines": len(lines), "fail": fail}

    if before:
        print("== the build before this ticket: the left half of the leftmost mark")
        window = TheWindow(before, platform="windows",
                           data_root=((data_root or os.path.join(shots, "data")) + "-before"))
        try:
            the_stage(window)
            old_grid = TheGrid(window)
            was = the_leftmost_column(window, old_grid, shots, tag="before", prefix="before_")
            NUMBERS["before"] = was
            judge("before this ticket the left half was the names column and selected nothing",
                  [was["probes"]["the left half"]["region"], was["probes"]["the left half"]["held"],
                   was["probes"]["the left half"]["key_frame"]], ["names", [], None])
            judge("before this ticket the centre and the right half did take the key",
                  [was["probes"]["the centre"]["held"], was["probes"]["the right half"]["held"]],
                  [[["bone:7", 10]]] * 2)
            judge("so the left half is the one pixel group this ticket moved",
                  [was["probes"]["the left half"]["held"], leftmost["probes"]["the left half"]["held"],
                   leftmost["probes"]["the centre"]["held"]],
                  [[], [["bone:7", 10]], [["bone:7", 10]]])
        finally:
            rc_before = window.close()
        judge("the window of the build before this ticket closed with no error", rc_before, 0)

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
