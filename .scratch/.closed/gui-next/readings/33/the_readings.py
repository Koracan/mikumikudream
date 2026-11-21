"""Ticket 33's readings: the gesture answers, and a script decides.

  1. time_gesture answers the gesture's own facts and nothing else: where the press landed (ruler / grid / name column),
     which cell that is, whether the cell holds a key, whether the pixel is on a diamond and where that diamond's centre
     is, and, while the pointer is held, the rectangle the two cells cover and whether it has passed the four-pixel
     threshold. The press, the drag and the let-go each answer on their own;
  2. it writes nothing: the frame, the key set, the anchor, the undo depth, the edit digest and the row model are the
     same before and after a run of gesture answers, including one taken while the pointer is held;
  3. the chain it feeds decides what the rules say: a solid diamond picks its key and moves no frame; ctrl toggles;
     shift lays the block from the anchor; a blank cell and a hollow diamond clear the set (and the anchor with it); the
     ruler moves the frame on a click and follows every step of a drag; the name column does nothing; a rectangle
     replaces the set with every key that exists inside it and moves no frame; the threshold decides between a click
     and a rectangle;
  4. clear_key_selection empties the set and the anchor in one call, moves neither the frame nor the row marks nor the
     undo depth, is not an edit, and no undo brings the keys back;
  5. the table: the schema moved with the shape, time_cell is gone, and clear_key_selection and time_gesture are in it
     (the count before and after, from the two binaries).

Every gesture step is one real pointer event through window_pointer (the window's own item tree), and every reading is
an operator call through the control port; there is no other input. The fixture is the rich model with keys on frames
10, 20 and 30 for three bones.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/33/the_readings.py build/mmdm_gui.exe build/readings/33 build/readings/33/data [a build made before this ticket]
"""

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted, the_qt_root  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
BONES = (7, 8, 9)
FRAMES = (10, 20, 30)
STANDING = 5

LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16
THRESHOLD = 4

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


def the_triple(shown):
    return [shown.get("selected_key_present"), shown.get("selected_key_row"), shown.get("selected_key_frame")]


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


class TheGrid:
    def __init__(self, window):
        self.box = a_widget(call(window, "widgets", "'widgets'"), "mmdm_time_view_grid")
        self.zoom = None
        self.scroll = None
        self.drawn = None

    def note_the_view(self, shown):
        self.zoom = shown["zoom"]
        self.scroll = shown["scroll"]
        self.drawn = shown["drawn"]

    def row_of(self, identity):
        return self.drawn.index(identity)

    def frame_x(self, frame):
        return self.box["x"] + LABEL_WIDTH + (frame - self.scroll) * self.zoom

    def row_y(self, row):
        return self.box["y"] + RULER_HEIGHT + row * ROW_HEIGHT + ROW_HEIGHT // 2

    def at(self, identity, frame):
        return (self.frame_x(frame), self.row_y(self.row_of(identity)))

    def a_blank_cell(self, identity, frame):
        return (self.frame_x(frame), self.row_y(self.row_of(identity)))

    def the_ruler(self, frame):
        return (self.frame_x(frame), self.box["y"] + RULER_HEIGHT // 2)

    def under_the_rows(self, frame):
        return (self.frame_x(frame), self.box["y"] + RULER_HEIGHT + len(self.drawn) * ROW_HEIGHT + 4)

    def in_the_name_column(self, identity):
        return (self.box["x"] + 40, self.row_y(self.row_of(identity)))

    def the_band(self, a, b):
        first_row, last_row = sorted((self.row_of(a[0]), self.row_of(b[0])))
        first_frame, last_frame = sorted((a[1], b[1]))
        return {"band_x": LABEL_WIDTH + (first_frame - self.scroll) * self.zoom,
                "band_y": RULER_HEIGHT + (first_row - 0) * ROW_HEIGHT,
                "band_width": (last_frame - first_frame + 1) * self.zoom,
                "band_height": (last_row - first_row + 1) * ROW_HEIGHT}


def the_cells(gesture):
    return [gesture.get("from_row"), gesture.get("from_frame"), gesture.get("to_row"), gesture.get("to_frame")]


def the_operator_table(exe):
    env = dict(os.environ)
    env["PATH"] = os.path.join(the_qt_root(), "bin") + os.pathsep + env.get("PATH", "")
    done = subprocess.run([os.path.abspath(exe), "--api-json"], env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    if done.returncode != 0:
        raise SystemExit("'%s --api-json' answered %d: %s"
                         % (exe, done.returncode, done.stderr.decode("utf-8", "replace")[:400]))
    return json.loads(done.stdout.decode("utf-8-sig"))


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
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        for bone in BONES:
            call(window, "select_bone_%d" % bone, "'select_bone', index=%d" % bone)
            for frame in FRAMES:
                call(window, "keypose_%d_%d" % (bone, frame), "'keypose', bone=None, frame=%d" % frame)
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_%d" % STANDING, "'set_frame', frame=%d" % STANDING)
        grid = TheGrid(window)
        shown = the_time_view(window, "time_view_before_any_gesture")
        grid.note_the_view(shown)
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d; zoom %(zoom)d, first frame %(scroll)d"
              % dict(grid.box, zoom=grid.zoom, scroll=grid.scroll))
        judge("the row model draws the aggregate rows and the three keyed bones",
              shown["drawn"], ["model:0", "group:ungrouped", "bone:7", "bone:8", "bone:9"])
        judge("no key is selected and no rectangle is drawn to begin with",
              [shown.get("selected_key_present"), shown.get("band_active")], [False, False])
        judge("the gesture has not happened yet: no phase, no region", [shown.get("frame"), the_gesture(
            window, "gesture_before_any_gesture").get("phase")], [STANDING, "none"])
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "zoom": grid.zoom,
                   "scroll": grid.scroll, "drawn": shown["drawn"]}

        print("== one: the answer of each branch of the gesture")
        centre = grid.at("bone:7", 10)
        pointer(window, "on_the_diamond_press", centre, "press")
        on_the_diamond = the_gesture(window, "gesture_on_the_diamond")
        print("  a press on the diamond of bone:7@10: %s" % json.dumps(on_the_diamond))
        judge("the press is a grid press on bone:7's cell at frame 10",
              [on_the_diamond.get("phase"), on_the_diamond.get("region"), on_the_diamond.get("pointer"),
               the_cells(on_the_diamond)],
              ["press", "grid", "grid", ["bone:7", 10, "bone:7", 10]])
        judge("the cell holds a key, and the pixel is on that diamond",
              [on_the_diamond.get("has_key"), on_the_diamond.get("key_frame"), on_the_diamond.get("aggregate")],
              [True, 10, False])
        judge("the diamond's centre is the cell's column at the row's middle",
              [on_the_diamond.get("key_x"), on_the_diamond.get("key_y")],
              [LABEL_WIDTH + (10 - grid.scroll) * grid.zoom, RULER_HEIGHT + grid.row_of("bone:7") * ROW_HEIGHT + 8])
        judge("a press with no movement is no rectangle yet", [on_the_diamond.get("band"), on_the_diamond.get("ctrl"),
                                                               on_the_diamond.get("shift")], [False, False, False])
        pointer(window, "on_the_diamond_release", centre, "release")
        numbers["on_the_diamond"] = on_the_diamond
        numbers["the_halves"] = {}
        for where, offset in (("left_half", -3), ("right_half", 3), ("past_it", 6)):
            at = (centre[0] + offset, centre[1])
            pointer(window, "%s_press" % where, at, "press")
            answer = the_gesture(window, "gesture_on_the_%s" % where)
            pointer(window, "%s_release" % where, at, "release")
            print("  %d pixel(s) off the centre (%s): %s" % (offset, where, json.dumps(answer)))
            numbers["the_halves"][where] = {"at": list(at), "has_key": answer.get("has_key"),
                                            "key_frame": answer.get("key_frame"),
                                            "from_frame": answer.get("from_frame")}
            if where != "past_it":
                judge("the %s of the diamond is the same key" % where.replace("_", " "), answer.get("key_frame"), 10)
        judge("a pixel inside the cell but off the diamond names the cell and no key",
              [numbers["the_halves"]["past_it"]["has_key"], numbers["the_halves"]["past_it"]["key_frame"],
               numbers["the_halves"]["past_it"]["from_frame"]], [True, None, 10])

        blank = grid.at("bone:7", 15)
        pointer(window, "the_blank_cell_press", blank, "press")
        answer = the_gesture(window, "gesture_on_the_blank_cell")
        pointer(window, "the_blank_cell_release", blank, "release")
        print("  a press on the blank cell of bone:7 at frame 15: %s" % json.dumps(answer))
        judge("a blank cell holds no key and the pixel is on no diamond",
              [answer.get("has_key"), answer.get("key_frame"), answer.get("from_frame")], [False, None, 15])
        judge("the blank press is still a grid press", [answer.get("region"), answer.get("aggregate")], ["grid", False])
        numbers["blank"] = answer

        hollow = grid.at("model:0", 20)
        pointer(window, "the_hollow_press", hollow, "press")
        answer = the_gesture(window, "gesture_on_the_hollow_diamond")
        pointer(window, "the_hollow_release", hollow, "release")
        print("  a press on the model row's diamond at frame 20: %s" % json.dumps(answer))
        judge("the model row folds the rows under it, so its mark is hollow",
              [answer.get("aggregate"), answer.get("key_frame")], [True, None])
        judge("the frame it folds does hold keys, and they are not its own",
              [answer.get("has_key"), answer.get("from_row"), answer.get("from_frame")], [True, "model:0", 20])
        numbers["hollow"] = answer

        under = grid.under_the_rows(12)
        pointer(window, "the_room_press", under, "press")
        answer = the_gesture(window, "gesture_under_the_last_row")
        pointer(window, "the_room_release", under, "release")
        print("  a press under the last row at %s: %s" % (json.dumps(list(under)), json.dumps(answer)))
        judge("the room under the last row is the grid with no row",
              [answer.get("region"), answer.get("from_row"), answer.get("from_frame")], ["grid", None, 12])
        numbers["under_the_rows"] = answer

        name_cell = grid.in_the_name_column("bone:7")
        pointer(window, "the_name_press", name_cell, "press")
        answer = the_gesture(window, "gesture_in_the_name_column")
        pointer(window, "the_name_release", name_cell, "release")
        print("  a press in the name column at %s: %s" % (json.dumps(list(name_cell)), json.dumps(answer)))
        judge("a press in the name column is the name column and names no row",
              [answer.get("region"), answer.get("from_row"), answer.get("has_key")], ["names", None, False])
        numbers["name_column"] = answer

        ruler = grid.the_ruler(12)
        pointer(window, "the_ruler_press", ruler, "press")
        answer = the_gesture(window, "gesture_on_the_ruler")
        pointer(window, "the_ruler_release", ruler, "release")
        print("  a press on the ruler at frame 12: %s" % json.dumps(answer))
        judge("a press on the ruler names the frame column and no row",
              [answer.get("region"), answer.get("from_row"), answer.get("from_frame")], ["ruler", None, 12])
        judge("the ruler names no key and no hollow mark",
              [answer.get("has_key"), answer.get("key_frame"), answer.get("aggregate")], [False, None, False])
        numbers["ruler"] = answer

        print("== two: the drag answers the rectangle and the threshold")
        a = grid.at("bone:7", 10)
        d = grid.at("bone:8", 20)
        pointer(window, "the_drag_press", a, "press")
        pointer(window, "the_drag_move", d, "move", held=True)
        during = the_gesture(window, "gesture_during_the_drag")
        shown_during = the_time_view(window, "time_view_during_the_drag")
        print("  a drag from bone:7@10 to bone:8@20: %s" % json.dumps(during))
        judge("the drag answers both cells it covers",
              [during.get("phase"), the_cells(during)], ["drag", ["bone:7", 10, "bone:8", 20]])
        judge("the rectangle is the two cells' pixels",
              {k: during.get(k) for k in ("band_x", "band_y", "band_width", "band_height")},
              grid.the_band(("bone:7", 10), ("bone:8", 20)))
        judge("the drag has passed the four-pixel threshold", during.get("band"), True)
        judge("the drag itself writes no selection and draws the rectangle",
              [held_of(shown_during), shown_during.get("band_active")], [[], True])
        pointer(window, "the_drag_release", d, "release")
        numbers["the_drag"] = {"answer": during, "time_view": {k: shown_during.get(k) for k in (
            "band_active", "band_x", "band_y", "band_width", "band_height")}}

        pointer(window, "the_wobble_press", a, "press")
        pointer(window, "the_wobble_move", (a[0] + 2, a[1] + 1), "move", held=True)
        wobble = the_gesture(window, "gesture_after_a_two_pixel_move")
        pointer(window, "the_wobble_release", (a[0] + 2, a[1] + 1), "release")
        print("  a two-pixel move: band %s, rectangle %s" % (json.dumps(wobble.get("band")),
                                                             json.dumps([wobble.get("band_width"),
                                                                         wobble.get("band_height")])))
        judge("a move inside the threshold is still no rectangle", wobble.get("band"), False)
        pointer(window, "the_round_press", a, "press")
        pointer(window, "the_round_away", d, "move", held=True)
        pointer(window, "the_round_back", a, "move", held=True)
        came_back = the_gesture(window, "gesture_back_on_its_own_cell")
        pointer(window, "the_round_release", a, "release")
        print("  a drag that came back to its own cell: cells %s, band %s"
              % (json.dumps(the_cells(came_back)), json.dumps(came_back.get("band"))))
        judge("a drag that crossed the threshold and came back is still a rectangle",
              [came_back.get("band"), the_cells(came_back)], [True, ["bone:7", 10, "bone:7", 10]])
        numbers["the_threshold"] = {"wobble": wobble, "came_back": came_back}

        print("== three: the answer writes nothing")
        before_the_answers = {"time_view": the_time_view(window, "time_view_before_the_answers"),
                              "state": call(window, "state_before_the_answers", "'state'").get("data")}
        pointer(window, "the_still_press", centre, "press")
        answers = [the_gesture(window, "gesture_still_%d" % at) for at in range(3)]
        pointer(window, "the_still_release", centre, "release")
        after_the_answers = {"time_view": the_time_view(window, "time_view_after_the_answers"),
                             "state": call(window, "state_after_the_answers", "'state'").get("data")}
        the_same = ["frame", "selected_keys", "selected_key_anchor_row", "selected_key_anchor_frame",
                    "band_active"]
        print("  five answers between a press and its let-go: %s"
              % json.dumps([[one.get("phase"), one.get("region")] for one in answers]))
        judge("the frame, the key set, the anchor and the rectangle are the same",
              [[after_the_answers["time_view"].get(k) for k in the_same],
               [before_the_answers["time_view"].get(k) for k in the_same]],
              [[before_the_answers["time_view"].get(k) for k in the_same]] * 2)
        judge("the undo depth, its cursor and the dirty flag are the same",
              [[after_the_answers["state"].get("undo_depth"), after_the_answers["state"].get("undo_cursor"),
                after_the_answers["state"].get("dirty")]],
              [[before_the_answers["state"].get("undo_depth"), before_the_answers["state"].get("undo_cursor"),
                before_the_answers["state"].get("dirty")]])
        NUMBERS["writes_nothing"] = {"before": {k: before_the_answers["time_view"].get(k) for k in the_same},
                                     "after": {k: after_the_answers["time_view"].get(k) for k in the_same},
                                     "state_before": before_the_answers["state"],
                                     "state_after": after_the_answers["state"], "answers": answers}

        print("== four: the chain the answer feeds decides what the rules say")
        standing = the_time_view(window, "time_view_before_the_rules")["frame"]
        a_click(window, "pick_bone_7_at_10", grid.at("bone:7", 10))
        picked = the_time_view(window, "time_view_after_the_pick")
        judge("a press on a solid diamond picks that key and moves no frame",
              [held_of(picked), picked["frame"]], [[["bone:7", 10]], standing])
        a_click(window, "pick_bone_8_at_20", grid.at("bone:8", 20))
        replaced = the_time_view(window, "time_view_after_the_second_pick")
        judge("a plain press replaces the set", [held_of(replaced), replaced["frame"]],
              [[["bone:8", 20]], standing])
        a_click(window, "add_bone_9_at_30", grid.at("bone:9", 30), ctrl=True)
        added = the_time_view(window, "time_view_after_the_ctrl_press")
        judge("ctrl adds the key under the pointer", [held_of(added), added["frame"]],
              [[["bone:8", 20], ["bone:9", 30]], standing])
        a_click(window, "remove_bone_9_at_30", grid.at("bone:9", 30), ctrl=True)
        removed = the_time_view(window, "time_view_after_the_second_ctrl_press")
        judge("a second ctrl press takes it out again", [held_of(removed), removed["frame"]],
              [[["bone:8", 20]], standing])
        a_click(window, "shift_bone_7_at_10", grid.at("bone:7", 10), shift=True)
        the_block = the_time_view(window, "time_view_after_the_shift_press")
        judge("shift lays the block from the anchor, adds every key in it, and the key pressed is the last",
              held_of(the_block),
              [["bone:7", 20], ["bone:7", 30], ["bone:8", 10], ["bone:8", 20], ["bone:8", 30], ["bone:9", 10],
               ["bone:9", 20], ["bone:9", 30], ["bone:7", 10]])
        judge("the key under the shift press is the main one, and the anchor", [the_triple(the_block),
              [the_block.get("selected_key_anchor_row"), the_block.get("selected_key_anchor_frame")]],
              [[True, "bone:7", 10], ["bone:7", 10]])
        a_click(window, "blank_after_the_block", grid.at("bone:8", 15))
        cleared = the_time_view(window, "time_view_after_the_blank_press")
        judge("a blank cell clears the set and the anchor, and moves no frame",
              [held_of(cleared), the_triple(cleared), cleared["frame"]], [[], [False, "", -1], standing])
        a_click(window, "hollow_after_the_blank", grid.at("model:0", 20))
        hollowed = the_time_view(window, "time_view_after_the_hollow_press")
        judge("a hollow diamond is the blank click", [held_of(hollowed), the_triple(hollowed), hollowed["frame"]],
              [[], [False, "", -1], standing])
        a_click(window, "the_ruler_at_20", grid.the_ruler(20))
        ruler_click = the_time_view(window, "time_view_after_the_ruler_click")
        judge("a ruler click lands the frame under it and leaves the key set alone",
              [ruler_click["frame"], held_of(ruler_click)], [20, []])
        a_click(window, "pick_bone_7_at_20_again", grid.at("bone:7", 20))
        held_before_the_scrub = held_of(the_time_view(window, "held_before_the_scrub"))
        pointer(window, "the_scrub_press", grid.the_ruler(5), "press")
        steps = []
        for frame in (15, 25):
            pointer(window, "the_scrub_to_%d" % frame, grid.the_ruler(frame), "move", held=True)
            steps.append(the_time_view(window, "time_view_on_the_way_to_%d" % frame)["frame"])
        pointer(window, "the_scrub_release", grid.the_ruler(25), "release")
        after_the_scrub = the_time_view(window, "time_view_after_the_scrub")
        print("  the ruler drag walked %s and left the key set %s" % (json.dumps(steps),
                                                                     json.dumps(held_of(after_the_scrub))))
        judge("the ruler drag follows every step", steps, [15, 25])
        judge("the ruler drag leaves the key set alone", held_of(after_the_scrub), held_before_the_scrub)
        before_the_name = the_time_view(window, "time_view_before_the_name_press")
        a_click(window, "the_name_column", grid.in_the_name_column("bone:7"))
        after_the_name = the_time_view(window, "time_view_after_the_name_press")
        judge("a press in the name column changes nothing",
              [held_of(after_the_name), after_the_name["frame"]],
              [held_of(before_the_name), before_the_name["frame"]])
        before_the_band = the_time_view(window, "time_view_before_the_band")
        pointer(window, "the_band_press", grid.at("bone:7", 10), "press")
        pointer(window, "the_band_move", grid.at("bone:9", 30), "move", held=True)
        pointer(window, "the_band_release", grid.at("bone:9", 30), "release")
        banded = the_time_view(window, "time_view_after_the_band")
        judge("the rectangle replaces the set with every key that exists inside it",
              held_of(banded),
              [["bone:7", 10], ["bone:7", 20], ["bone:7", 30], ["bone:8", 10], ["bone:8", 20], ["bone:8", 30],
               ["bone:9", 10], ["bone:9", 20], ["bone:9", 30]])
        judge("the rectangle moves no frame, and the cell it let go on is the anchor",
              [banded["frame"], before_the_band["frame"],
               [banded.get("selected_key_anchor_row"), banded.get("selected_key_anchor_frame")],
               banded.get("selected_key_frame")],
              [before_the_band["frame"]] * 2 + [["bone:9", 30], 30])
        pointer(window, "the_click_press", grid.at("bone:7", 10), "press")
        just_pressed = the_time_view(window, "time_view_just_pressed")
        pointer(window, "the_click_release", grid.at("bone:7", 10), "release")
        clicked = the_time_view(window, "time_view_after_the_click")
        judge("a press alone draws no rectangle and writes no selection",
              [just_pressed.get("band_active"), held_of(just_pressed)], [False, held_of(banded)])
        judge("a press and a let-go on one pixel is the click, and it moves no frame either",
              [held_of(clicked), clicked["frame"]], [[["bone:7", 10]], before_the_band["frame"]])
        NUMBERS["the_chain"] = {"pick": held_of(picked), "ctrl": held_of(added), "shift": held_of(the_block),
                                "blank": held_of(cleared), "ruler": ruler_click["frame"],
                                "scrub": steps, "band": held_of(banded), "click": held_of(clicked),
                                "click_frame": clicked["frame"]}

        print("== five: clear_key_selection empties the set and the anchor in one call")
        a_click(window, "clear_pick_7_10", grid.at("bone:7", 10))
        a_click(window, "clear_add_8_20", grid.at("bone:8", 20), ctrl=True)
        a_click(window, "clear_add_9_30", grid.at("bone:9", 30), ctrl=True)
        call(window, "set_frame_%d_for_the_clear" % STANDING, "'set_frame', frame=%d" % STANDING)
        held_before = the_time_view(window, "time_view_before_the_clear")
        state_before = call(window, "state_before_the_clear", "'state'").get("data")
        marked_before = (call(window, "structure_before_the_clear", "'structure_view'").get("data") or {}).get("marked")
        the_clear = call(window, "clear_the_key_selection", "'clear_key_selection'")
        held_after = the_time_view(window, "time_view_after_the_clear")
        state_after = call(window, "state_after_the_clear", "'state'").get("data")
        marked_after = (call(window, "structure_after_the_clear", "'structure_view'").get("data") or {}).get("marked")
        print("  three keys %s -> one call -> %s; frame %s -> %s; undo depth %s -> %s; marked %s -> %s"
              % (json.dumps(held_of(held_before)), json.dumps(held_of(held_after)),
                 held_before["frame"], held_after["frame"], state_before.get("undo_depth"),
                 state_after.get("undo_depth"), json.dumps(marked_before), json.dumps(marked_after)))
        judge("one call empties the key set and the anchor",
              [held_of(held_after), the_triple(held_after)], [[], [False, "", -1]])
        judge("it moves neither the frame nor the row marks",
              [held_after["frame"], marked_after], [held_before["frame"], marked_before])
        judge("it is not an edit: the undo depth and the edit digest do not move",
              [state_after.get("undo_depth"), state_after.get("edit_digest")],
              [state_before.get("undo_depth"), state_before.get("edit_digest")])
        call(window, "undo_after_the_clear", "'undo'")
        after_the_undo = the_time_view(window, "time_view_after_the_undo")
        judge("one undo does not bring the keys back", [held_of(after_the_undo), after_the_undo["frame"]],
              [[], held_before["frame"]])
        NUMBERS["clear_key_selection"] = {"before": held_of(held_before), "after": held_of(held_after),
                                          "frame_before": held_before["frame"], "frame_after": held_after["frame"],
                                          "undo_depth": [state_before.get("undo_depth"), state_after.get("undo_depth")],
                                          "marked": [len(marked_before or []), len(marked_after or [])],
                                          "said": the_clear.get("log")}

        print("== six: the table the shape is promised by")
        table = the_operator_table(exe)
        names = [one["name"] for one in table["operators"]]
        print("  schema %s, %d operators" % (table["schema"], len(names)))
        judge("time_cell is gone from the table", "time_cell" in names, False)
        judge("clear_key_selection is in the table", "clear_key_selection" in names, True)
        judge("time_gesture is in the table", "time_gesture" in names, True)
        judge("the schema moved with the shape", table["schema"], "mmdm.api/6")
        numbers["the_table"] = {"schema": table["schema"], "operators": len(names)}
        if before:
            was = the_operator_table(before)
            was_names = [one["name"] for one in was["operators"]]
            print("  before this ticket: schema %s, %d operators; only after: %s"
                  % (was["schema"], len(was_names), json.dumps([n for n in names if n not in was_names])))
            judge("the count grew by the two new names less the one that went",
                  [len(was_names), len(names)], [115, 116])
            judge("the build before this ticket still had time_cell and neither of the two",
                  [n in was_names for n in ("time_cell", "clear_key_selection", "time_gesture")],
                  [True, False, False])
            numbers["the_table"]["before"] = {"schema": was["schema"], "operators": len(was_names)}
        NUMBERS["numbers"] = numbers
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
