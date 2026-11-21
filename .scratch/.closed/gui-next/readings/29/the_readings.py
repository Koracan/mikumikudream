"""Ticket 29's readings in one real window: the diamond is the target, a blank cell clears, a derived mark is hollow.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself.

  1. four points of the same diamond - centre, left half, right half, one pixel above - all select that key's frame;
     the left half lands on the frame before the key when the frame is read by floor, which is the defect this
     ticket removes (that is what the before run of this same script shows);
  2. a pixel outside the diamond but inside the same cell's rectangle selects no key: the press clears the key set
     (and the anchor with it, because the key set is one cell) and leaves the playhead where it stood;
  3. a blank cell of a drawn row clears a set of three keys, moves no playhead, and leaves the row marks alone;
  4. an aggregate row's diamond is hollow: its centre is the row's ground and its outline is the key colour, while a
     key's diamond is solid;
  5. a press on that hollow diamond is the blank click: the key set goes and the playhead does not move;
  6. the ruler is where the frame moves: a click lands one frame and a drag follows every step;
  7. the name column does nothing.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/29/the_readings.py build/mmdm_gui.exe build/readings/29 build/readings/29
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

LINK = [153, 235, 255]
SELECTED = [224, 32, 64]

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


def the_held(window, name):
    return the_time_view(window, name).get("selected_keys") or []


def the_triple(shown):
    return [shown.get("selected_key_present"), shown.get("selected_key_row"), shown.get("selected_key_frame")]


def the_marked(window, name):
    return (call(window, name, "'structure_view'").get("data") or {}).get("marked")


def the_row_keys(window, name):
    data = call(window, name, "'row_model'").get("data") or {}
    return {row.get("identity"): row.get("key_frames") or [] for row in data.get("rows", [])}


def the_pixel(picture, at):
    from PIL import Image
    return list(Image.open(picture).convert("RGB").getpixel((int(at[0]), int(at[1]))))


def a_crop(picture, box, out, scale=1):
    from PIL import Image
    im = Image.open(picture).convert("RGB")
    shot = im.crop((int(box[0]), int(box[1]), int(box[2]), int(box[3])))
    if scale != 1:
        shot = shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST)
    shot.save(out)
    return out


def the_closest(picture, box, colour):
    """The pixel of a box that stands closest to a colour, and how far it stands."""
    from PIL import Image
    im = Image.open(picture).convert("RGB")
    best = None
    distance = None
    for y in range(int(box[1]), int(box[3])):
        for x in range(int(box[0]), int(box[2])):
            rgb = list(im.getpixel((x, y)))
            here = sum(abs(a - b) for a, b in zip(rgb, colour))
            if distance is None or here < distance:
                distance = here
                best = [x, y, rgb]
    return {"at": best[:2], "rgb": best[2], "distance": distance}


class TheGrid:
    """Where the grid stands in the window, and how a row and a frame land inside it."""

    def __init__(self, window):
        widgets = call(window, "widgets", "'widgets'")
        self.box = a_widget(widgets, "mmdm_time_view_grid")
        self.width = call(window, "window_for_the_ratio", "'window'")["data"]["width"]
        self.ratio = None
        self.zoom = None
        self.half = None
        self.paint = None

    def note_the_picture(self, picture):
        from PIL import Image
        self.ratio = Image.open(picture).size[0] // self.width

    def note_the_zoom(self, shown):
        self.zoom = shown["zoom"]
        #   The half a press takes is the column's; the ink of the mark is the row's, and it is measured off the
        #   picture below rather than worked out here a second time.
        self.half = max(2, min(4, self.zoom // 2))

    def x_of_frame(self, frame, shown):
        return self.box["x"] + LABEL_WIDTH + (frame - shown["scroll"]) * self.zoom

    def y_of_row(self, row):
        return self.box["y"] + RULER_HEIGHT + row * ROW_HEIGHT + ROW_HEIGHT // 2

    def row_of(self, shown, identity):
        return shown["drawn"].index(identity)

    def at(self, shown, identity, frame):
        return (self.x_of_frame(frame, shown), self.y_of_row(self.row_of(shown, identity)))

    def a_name_cell(self, row):
        return (self.box["x"] + LABEL_WIDTH // 2, self.y_of_row(row))

    def the_ruler(self, shown, frame):
        return (self.x_of_frame(frame, shown), self.box["y"] + RULER_HEIGHT // 2)

    def note_the_paint(self, picture, shown, identity, frame):
        """How far the painted mark reaches, read off its own ink: half the height of the key's diamond, in pixels."""
        from PIL import Image
        im = Image.open(picture).convert("RGB")
        x = int(self.x_of_frame(frame, shown) * self.ratio)
        y = int(self.y_of_row(self.row_of(shown, identity)) * self.ratio)
        ground = list(im.getpixel((max(0, x - 20 * self.ratio), y)))

        def mine(rgb):
            return (sum(abs(a - b) for a, b in zip(rgb, LINK)) <
                    sum(abs(a - b) for a, b in zip(rgb, ground)))

        down = [one for one in range(max(0, y - ROW_HEIGHT), y + ROW_HEIGHT) if mine(im.getpixel((x, one)))]
        self.paint = int(round((max(down) - min(down) + 1) / (2.0 * self.ratio))) if down else self.half

    def diamond_box(self, centre):
        r = self.ratio
        h = self.paint
        return ((centre[0] - h) * r, (centre[1] - h) * r, (centre[0] + h) * r, (centre[1] + h) * r)

    def the_pixel_of(self, picture, at):
        return the_pixel(picture, (at[0] * self.ratio, at[1] * self.ratio))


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
        call(window, "select_bone_8_again", "'select_bone', index=8")
        call(window, "keypose_8_9", "'keypose', bone=None, frame=9")
        call(window, "select_bone_7_again", "'select_bone', index=7")
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_10", "'set_frame', frame=10")
        grid = TheGrid(window)
        shot = os.path.join(shots, "the_grid_before_any_click.png")
        call(window, "screenshot_before", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot)
        shown = the_time_view(window, "time_view_before_any_click")
        grid.note_the_zoom(shown)
        grid.note_the_paint(shot, shown, "bone:7", 10)
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        judge("the row model draws the two aggregate rows and the two keyed bones",
              shown["drawn"], ["model:0", "group:ungrouped", "bone:7", "bone:8"])
        judge("no key is selected to begin with", shown.get("selected_key_present"), False)
        rows = the_row_keys(window, "row_model_before")
        judge("bone:7 carries frames 10, 20 and 30, and bone:8 also carries frame 9 beside frame 10",
              [10 in rows.get("bone:7", []), 20 in rows.get("bone:7", []), 30 in rows.get("bone:7", []),
               9 in rows.get("bone:8", []), 10 in rows.get("bone:8", []), 20 in rows.get("bone:8", []),
               30 in rows.get("bone:8", [])],
              [True] * 7)
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "ratio": grid.ratio,
                   "zoom": shown["zoom"], "scroll": shown["scroll"], "half": grid.half, "paint": grid.paint,
                   "drawn": shown["drawn"]}

        print("== one: four points of the diamond of bone:7 on frame 10 all select that key")
        centre = grid.at(shown, "bone:7", 10)
        points = [("centre", (centre[0], centre[1])),
                  ("left_half", (centre[0] - (grid.half - 1), centre[1])),
                  ("right_half", (centre[0] + (grid.half - 1), centre[1])),
                  ("one_above", (centre[0], centre[1] - 2))]
        hits = []
        for name, at in points:
            #   A key on another row and frame is the state before each point, so a point that hits nothing cannot pass
            #   by leaving the last answer standing.
            a_click(window, "the_reset_before_" + name, grid.at(shown, "bone:8", 30))
            a_click(window, "the_" + name, at)
            after = the_time_view(window, "time_view_after_" + name)
            hit = {"point": name, "at": [at[0], at[1]], "triple": the_triple(after), "frame": after["frame"]}
            hits.append(hit)
            print("  %-10s at %s -> selected key %s, playhead %s"
                  % (name, json.dumps(hit["at"]), json.dumps(hit["triple"]), after["frame"]))
            judge("the %s of the diamond selects bone:7 at frame 10" % name, hit["triple"], [True, "bone:7", 10])
        numbers["hits"] = hits
        #   The left half of a frame sits on the frame before it when a frame is read by floor; bone:8 has a key on
        #   frame 9 beside its key on frame 10, so the before run names frame 9 here.
        a_click(window, "the_reset_before_the_left_half_of_ten", grid.at(shown, "bone:8", 30))
        adjacent = grid.at(shown, "bone:8", 10)
        a_click(window, "the_left_half_of_bone_8_at_10", (adjacent[0] - (grid.half - 1), adjacent[1]))
        after = the_time_view(window, "time_view_after_the_left_half_of_ten")
        print("  the left half of bone:8 at frame 10 (%d,%d) selects %s"
              % (adjacent[0] - (grid.half - 1), adjacent[1], json.dumps(the_triple(after))))
        judge("the left half of frame 10 selects frame 10, not the frame before it", the_triple(after),
              [True, "bone:8", 10])
        numbers["left_of_ten"] = {"at": [adjacent[0] - (grid.half - 1), adjacent[1]], "triple": the_triple(after)}
        a_click(window, "the_reset_before_the_solid_picture", grid.at(shown, "bone:7", 10))
        shot = os.path.join(shots, "the_key_selected.png")
        call(window, "screenshot_key_selected", "'screenshot', path=" + a_quoted(shot))
        judge("the solid diamond of the key just pressed is the selected red", grid.the_pixel_of(shot, centre),
              SELECTED)
        a_crop(shot, grid.diamond_box(centre), os.path.join(shots, "the_key_selected_at_4x.png"), 4)
        numbers["solid"] = {"centre": [centre[0], centre[1]], "rgb": grid.the_pixel_of(shot, centre)}

        print("== two: a pixel outside the diamond but inside the same cell's rectangle selects no key")
        a_click(window, "the_key_of_bone_7_again", centre)
        call(window, "set_frame_5", "'set_frame', frame=5")
        outside = (centre[0] + grid.half + 3, centre[1])
        a_click(window, "the_pixel_outside_the_diamond", outside)
        after = the_time_view(window, "time_view_after_the_pixel_outside")
        print("  (%d,%d) is %s of the diamond and %d pixel(s) inside the cell's rectangle: key set %s, playhead %s"
              % (outside[0], outside[1], "outside", grid.half + 3, json.dumps(the_held(window, "held_after_outside")),
                 after["frame"]))
        judge("a press outside the diamond selects no key, even inside the cell's rectangle",
              the_held(window, "held_after_outside"), [])
        judge("a press outside the diamond leaves the playhead where it stood", after["frame"], 5)
        judge("the empty set leaves no anchor either: the key set and the anchor it extends from go together",
              the_triple(after), [False, "", -1])

        print("== three: a blank cell clears a set of three keys and moves no playhead")
        a_click(window, "the_key_of_bone_7_at_10", grid.at(shown, "bone:7", 10))
        a_click(window, "the_key_of_bone_8_at_10", grid.at(shown, "bone:8", 10), ctrl=True)
        a_click(window, "the_key_of_bone_7_at_20", grid.at(shown, "bone:7", 20), ctrl=True)
        picked = the_held(window, "held_before_the_blank")
        judge("three keys are held before the blank press",
              [[one.get("row"), one.get("frame")] for one in picked],
              [["bone:7", 10], ["bone:8", 10], ["bone:7", 20]])
        call(window, "set_frame_5_again", "'set_frame', frame=5")
        marked_before = the_marked(window, "marked_before_the_blank")
        blank = grid.at(shown, "bone:8", 5)
        shot = os.path.join(shots, "the_blank_cell.png")
        call(window, "screenshot_blank", "'screenshot', path=" + a_quoted(shot))
        ground = grid.the_pixel_of(shot, (grid.x_of_frame(2, shown), blank[1]))
        a_click(window, "the_blank_cell", blank)
        after = the_time_view(window, "time_view_after_the_blank")
        marked_after = the_marked(window, "marked_after_the_blank")
        print("  the blank cell at %s (ground %s): key set %s, playhead %s, marked %s -> %s"
              % (json.dumps(blank), ground, json.dumps(the_held(window, "held_after_the_blank")), after["frame"],
                 marked_before, marked_after))
        judge("the blank press leaves no key in the set", the_held(window, "held_after_the_blank"), [])
        judge("the blank press leaves the playhead where it stood", after["frame"], 5)
        judge("the blank press leaves the row marks alone", marked_after, marked_before)
        judge("the blank press leaves no anchor behind it", the_triple(after), [False, "", -1])
        numbers["blank"] = {"at": list(blank), "ground": ground, "triple": the_triple(after),
                            "frame": after["frame"], "marked": marked_after}

        print("== three b: the room under the last row is blank as well")
        a_click(window, "the_key_again_7_10", grid.at(shown, "bone:7", 10))
        a_click(window, "the_key_again_8_10", grid.at(shown, "bone:8", 10), ctrl=True)
        a_click(window, "the_key_again_7_20", grid.at(shown, "bone:7", 20), ctrl=True)
        judge("three keys are held before the press under the rows", len(the_held(window, "held_before_under")), 3)
        call(window, "set_frame_5_before_under", "'set_frame', frame=5")
        under = (grid.x_of_frame(12, shown), grid.y_of_row(4))
        a_click(window, "the_room_under_the_last_row", under)
        after = the_time_view(window, "time_view_after_the_room_under")
        print("  a press at %s under the last row: key set %s, playhead %s, anchor %s"
              % (json.dumps(list(under)), json.dumps(the_held(window, "held_after_under")), after["frame"],
                 json.dumps(the_triple(after))))
        judge("the room under the last row clears the key set", the_held(window, "held_after_under"), [])
        judge("the room under the last row moves no playhead", after["frame"], 5)
        judge("the room under the last row names no row and leaves no anchor", the_triple(after), [False, "", -1])
        numbers["under_the_rows"] = {"at": list(under), "triple": the_triple(after), "frame": after["frame"]}

        print("== four: an aggregate row's diamond is hollow, a key's diamond is solid")
        model = grid.at(shown, "model:0", 20)
        solid = grid.at(shown, "bone:7", 20)
        shot = os.path.join(shots, "the_hollow_and_the_solid.png")
        call(window, "screenshot_hollow", "'screenshot', path=" + a_quoted(shot))
        row_ground = grid.the_pixel_of(shot, (grid.x_of_frame(2, shown), model[1]))
        hollow_centre = grid.the_pixel_of(shot, model)
        solid_centre = grid.the_pixel_of(shot, solid)
        outline = the_closest(shot, grid.diamond_box(model), LINK)
        solid_outline = the_closest(shot, grid.diamond_box(solid), LINK)
        print("  model row at %s: centre %s, row ground %s, closest outline %s (distance %d)"
              % (json.dumps(list(model)), hollow_centre, row_ground, outline["rgb"], outline["distance"]))
        print("  bone:7 at %s: centre %s; closest pixel to the key colour %s (distance %d)"
              % (json.dumps(list(solid)), solid_centre, solid_outline["rgb"], solid_outline["distance"]))
        judge("the hollow diamond's centre is the row's ground", hollow_centre, row_ground)
        judge("the hollow diamond's outline is the key colour within a rounding step",
              outline["distance"] <= 3, True)
        judge("the solid diamond's centre is the key colour", solid_centre, LINK)
        judge("the solid diamond's fill is the key colour", solid_outline["distance"] <= 1, True)
        a_crop(shot, grid.diamond_box(model), os.path.join(shots, "the_hollow_at_4x.png"), 4)
        a_crop(shot, grid.diamond_box(solid), os.path.join(shots, "the_solid_at_4x.png"), 4)
        numbers["hollow"] = {"at": list(model), "centre": hollow_centre, "ground": row_ground,
                             "outline": outline, "solid": {"at": list(solid), "centre": solid_centre,
                                                           "closest": solid_outline}}

        print("== five: a press on the hollow diamond is the blank click")
        a_click(window, "the_key_of_bone_7_at_10_again", grid.at(shown, "bone:7", 10))
        a_click(window, "the_key_of_bone_8_at_10_again", grid.at(shown, "bone:8", 10), ctrl=True)
        a_click(window, "the_key_of_bone_7_at_20_again", grid.at(shown, "bone:7", 20), ctrl=True)
        judge("three keys are held before the hollow press", len(the_held(window, "held_before_the_hollow")), 3)
        call(window, "set_frame_5_once_more", "'set_frame', frame=5")
        marked_before = the_marked(window, "marked_before_the_hollow")
        a_click(window, "the_hollow_diamond", model)
        after = the_time_view(window, "time_view_after_the_hollow")
        marked_after = the_marked(window, "marked_after_the_hollow")
        print("  the hollow diamond at %s: key set %s, playhead %s, marked %s -> %s"
              % (json.dumps(list(model)), json.dumps(the_held(window, "held_after_the_hollow")), after["frame"],
                 marked_before, marked_after))
        judge("the hollow press leaves no key in the set", the_held(window, "held_after_the_hollow"), [])
        judge("the hollow press leaves the playhead where it stood", after["frame"], 5)
        judge("the hollow press leaves the row marks alone", marked_after, marked_before)
        judge("the hollow diamond names no key and leaves no anchor either", the_triple(after), [False, "", -1])
        numbers["hollow_click"] = {"at": list(model), "triple": the_triple(after), "frame": after["frame"],
                                   "marked": marked_after}

        print("== six: the ruler moves the frame, and a drag on it follows every step")
        ruler = grid.the_ruler(shown, 30)
        a_click(window, "the_ruler_at_30", ruler)
        after = the_time_view(window, "time_view_after_the_ruler_click")
        print("  the ruler at frame 30 (%s) put the playhead on %s" % (json.dumps(list(ruler)), after["frame"]))
        judge("a ruler click lands the frame under it", after["frame"], 30)
        a_click(window, "the_key_of_bone_7_at_10_once_more", grid.at(shown, "bone:7", 10))
        held_before_drag = the_held(window, "held_before_the_ruler_drag")
        start = grid.the_ruler(shown, 5)
        pointer(window, "the_ruler_drag_press", start, "press")
        steps = []
        for frame in (15, 25):
            at = grid.the_ruler(shown, frame)
            pointer(window, "the_ruler_drag_to_%d" % frame, at, "move", held=True)
            seen = the_time_view(window, "time_view_on_the_way_to_%d" % frame)
            steps.append({"frame": frame, "playhead": seen["frame"]})
            judge("the drag follows to frame %d" % frame, seen["frame"], frame)
        pointer(window, "the_ruler_drag_release", grid.the_ruler(shown, 25), "release")
        after = the_time_view(window, "time_view_after_the_ruler_drag")
        print("  the drag walked %s and left key set %s" % (json.dumps(steps),
                                                            json.dumps(the_held(window, "held_after_drag"))))
        judge("the ruler drag leaves the key set alone", the_held(window, "held_after_drag"), held_before_drag)
        shot = os.path.join(shots, "the_ruler_drag.png")
        call(window, "screenshot_ruler", "'screenshot', path=" + a_quoted(shot))
        a_crop(shot, (grid.box["x"] * grid.ratio, grid.box["y"] * grid.ratio,
                      (grid.box["x"] + 420) * grid.ratio, (grid.box["y"] + RULER_HEIGHT) * grid.ratio),
               os.path.join(shots, "the_ruler_at_4x.png"), 4)
        numbers["ruler"] = {"click": 30, "drag": steps, "held": held_before_drag}

        print("== seven: the name column does nothing")
        a_click(window, "the_key_of_bone_7_at_10_last", grid.at(shown, "bone:7", 10))
        call(window, "set_frame_5_last", "'set_frame', frame=5")
        before = the_time_view(window, "time_view_before_the_name_press")
        in_the_name = grid.a_name_cell(grid.row_of(shown, "bone:7"))
        a_click(window, "the_name_column", in_the_name)
        after = the_time_view(window, "time_view_after_the_name_press")
        print("  the name column at %s: triple %s -> %s, playhead %s -> %s"
              % (json.dumps(list(in_the_name)), the_triple(before), the_triple(after), before["frame"], after["frame"]))
        judge("a press in the name column changes no key", the_triple(after), the_triple(before))
        judge("a press in the name column moves no playhead", after["frame"], before["frame"])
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
