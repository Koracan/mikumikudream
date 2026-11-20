"""Ticket 27's readings in one real window: a rectangle dragged over the grid picks the keys it covers.

Every step is a pointer press/move/release through window_pointer (the real item tree) or an operator call through the
control port; the only picture is the one the window writes about itself. The fixture is the rich model with its two
keyed bones; three bones get a key on frames 10, 20 and 30 so a row x frame block has more than one row and more than
one frame in it.

  1. press A, drag to D, let go: the six keys that exist in rows 7..9 x frames 20..30 are red and the one outside is
     not; the drag itself changes no selection and shows the rectangle, which is gone on the let-go;
  2. the same block by click A + shift click D: the two sets are the same list, item for item;
  3. a one-row drag (height 0) and a one-column drag (width 0) are the same as shift-clicking along that row or
     down that frame;
  4. a rectangle over cells with no key picks only the key that exists there;
  5. aggregate rows (the model and the group) contribute no key, whichever corner they are;
  6. a drag past the grid's edge is clamped to it, picks no key off the screen and leaves no failure line;
  7. the four-pixel threshold decides: a press, a two-pixel wobble or a drag that never passed it are one click,
     and a drag that passed it is a rectangle even after it came back to the cell it started on;
  8. the door's rectangle is a rectangle even when its two corners are one cell;
  9. the log carries no failure line.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/27/the_readings.py build/mmdm_gui.exe build/readings/27 build/readings/27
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


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def as_pairs(keys):
    return [[one.get("row"), one.get("frame")] for one in keys]


def the_row_keys(window, name):
    data = call(window, name, "'row_model'").get("data") or {}
    out = {}
    for row in data.get("rows", []):
        out[row.get("identity")] = row.get("key_frames") or []
    return out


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


def the_grid_crop(grid, picture, out, scale=2):
    ratio = grid.ratio
    return a_crop(picture, (grid.box["x"] * ratio, grid.box["y"] * ratio,
                            (grid.box["x"] + grid.box["width"]) * ratio,
                            (grid.box["y"] + grid.box["height"]) * ratio), out, scale)


def is_red(rgb):
    return all(abs(a - b) <= 1 for a, b in zip(rgb, SELECTED))


def is_link(rgb):
    return all(abs(a - b) <= 1 for a, b in zip(rgb, LINK))


class TheGrid:
    def __init__(self, window):
        widgets = call(window, "widgets", "'widgets'")
        self.box = a_widget(widgets, "mmdm_time_view_grid")
        self.width = call(window, "window_for_the_ratio", "'window'")["data"]["width"]
        self.ratio = None
        self.zoom = None
        self.scroll = None
        self.scroll_row = None
        self.drawn = None

    def note_the_picture(self, picture):
        from PIL import Image
        self.ratio = Image.open(picture).size[0] // self.width

    def note_the_view(self, shown):
        self.zoom = shown["zoom"]
        self.scroll = shown["scroll"]
        self.scroll_row = shown["scroll_row"]
        self.drawn = shown["drawn"]

    def row_of(self, identity):
        return self.drawn.index(identity)

    def x_of_frame(self, frame):
        return self.box["x"] + LABEL_WIDTH + (frame - self.scroll) * self.zoom

    def y_of_row(self, row):
        return self.box["y"] + RULER_HEIGHT + row * ROW_HEIGHT + ROW_HEIGHT // 2

    def cell_point(self, identity, frame):
        return (self.x_of_frame(frame), self.y_of_row(self.row_of(identity)))

    def diamond_top(self, centre):
        return (centre[0] * self.ratio, (centre[1] - 1) * self.ratio)

    def band_of(self, a, b):
        (row_a, frame_a), (row_b, frame_b) = a, b
        first_row, last_row = sorted((self.row_of(row_a), self.row_of(row_b)))
        first_frame, last_frame = sorted((frame_a, frame_b))
        return {"x": LABEL_WIDTH + (first_frame - self.scroll) * self.zoom,
                "y": RULER_HEIGHT + (first_row - self.scroll_row) * ROW_HEIGHT,
                "width": (last_frame - first_frame + 1) * self.zoom,
                "height": (last_row - first_row + 1) * ROW_HEIGHT}

    def band_pixel(self, band, at):
        return ((self.box["x"] + band["x"] + at[0]) * self.ratio,
                (self.box["y"] + band["y"] + at[1]) * self.ratio)


def band_cells(shown):
    return {k: shown.get(k) for k in ("band_active", "band_x", "band_y", "band_width", "band_height")}


def pointer(window, name, at, phase, held=False):
    extra = ", held='on'" if held else ""
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'%s" % (at[0], at[1], phase, extra))


THE_GRID = None


def the_cell(window, name, row, frame, ctrl=False, shift=False):
    """One press and let-go on that cell's diamond: the chain the window runs is what picks the key."""
    at = THE_GRID.cell_point(row, frame)
    extra = ""
    if ctrl:
        extra += ", ctrl='on'"
    if shift:
        extra += ", shift='on'"
    call(window, name + "_press", "'window_pointer', at='%g,%g', phase='press'%s" % (at[0], at[1], extra))
    return call(window, name + "_release", "'window_pointer', at='%g,%g', phase='release'" % (at[0], at[1]))


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        print("== the window: one model, its motion, and a 3x3 block of keys")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        for bone in (7, 8, 9):
            call(window, "select_bone_%d" % bone, "'select_bone', index=%d" % bone)
            for frame in (10, 20, 30):
                call(window, "keypose_%d_%d" % (bone, frame), "'keypose', bone=None, frame=%d" % frame)
        call(window, "select_bone_7_again", "'select_bone', index=7")
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_20", "'set_frame', frame=20")
        grid = TheGrid(window)
        shot = os.path.join(shots, "the_grid_before.png")
        call(window, "screenshot_before", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot)
        shown = the_time_view(window, "time_view_before")
        grid.note_the_view(shown)
        global THE_GRID
        THE_GRID = grid
        rows_before = the_row_keys(window, "row_model_before")
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        judge("the row model draws the aggregate rows and the three keyed bones",
              shown["drawn"], ["model:0", "group:ungrouped", "bone:7", "bone:8", "bone:9"])
        judge("no key is selected and no rectangle is drawn to begin with",
              [shown.get("selected_key_present"), shown.get("band_active")], [False, False])
        judge("the three bones each carry frames 10, 20 and 30",
              [10 in rows_before.get("bone:7", []), 20 in rows_before.get("bone:7", []),
               30 in rows_before.get("bone:7", []), 10 in rows_before.get("bone:8", []),
               20 in rows_before.get("bone:8", []), 30 in rows_before.get("bone:8", []),
               10 in rows_before.get("bone:9", []), 20 in rows_before.get("bone:9", []),
               30 in rows_before.get("bone:9", [])],
              [True] * 9)
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "ratio": grid.ratio,
                   "zoom": shown["zoom"], "scroll": shown["scroll"], "scroll_row": shown["scroll_row"],
                   "drawn": shown["drawn"]}

        print("== one: press (bone:7, 20), drag to (bone:9, 30), let go")
        the_cell(window, "select_bone_7_on_10_before_the_drag", "bone:7", 10)
        before_drag = the_time_view(window, "time_view_just_before_the_drag")
        a = grid.cell_point("bone:7", 20)
        d = grid.cell_point("bone:9", 30)
        band = grid.band_of(("bone:7", 20), ("bone:9", 30))
        pointer(window, "press_A", a, "press")
        just_pressed = the_time_view(window, "time_view_just_pressed")
        pointer(window, "move_D", d, "move", held=True)
        during = the_time_view(window, "time_view_during_the_drag")
        shot = os.path.join(shots, "the_band_during.png")
        call(window, "screenshot_during", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_band_during_at_2x.png"))
        playhead = the_pixel(shot, ((grid.box["x"] + during["line_x"]) * grid.ratio,
                                    (grid.box["y"] + 2) * grid.ratio))
        border = the_pixel(shot, grid.band_pixel(band, (0, 0)))
        fill = the_pixel(shot, grid.band_pixel(band, (band["width"] // 2, band["height"] // 2)))
        before_fill = the_pixel(os.path.join(shots, "the_grid_before.png"),
                                grid.band_pixel(band, (band["width"] // 2, band["height"] // 2)))
        inside_key = the_pixel(shot, grid.diamond_top(grid.cell_point("bone:9", 30)))
        print("  during: band=%s border=%s playhead=%s fill=%s before_fill=%s inside_key=%s"
              % (json.dumps(band_cells(during)), border, playhead, fill, before_fill, inside_key))
        judge("the drag draws the rectangle over the cells it covers", band_cells(during),
              {"band_active": True, "band_x": band["x"], "band_y": band["y"],
               "band_width": band["width"], "band_height": band["height"]})
        judge("the rectangle's edge is the same highlight the playhead is drawn with", border, playhead)
        judge("the rectangle's inside is not the row ground it covered before the drag", fill != before_fill, True)
        judge("the drag itself writes no selection (the key picked before it is still the only one)",
              as_pairs(during.get("selected_keys")), [["bone:7", 10]])
        judge("the keys inside are not red while the drag is still held", is_red(inside_key), False)
        judge("the press alone draws no rectangle", just_pressed.get("band_active"), False)
        pointer(window, "release_D", d, "release")
        after = the_time_view(window, "time_view_after_the_drag")
        shot = os.path.join(shots, "the_rectangle.png")
        call(window, "screenshot_after", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_rectangle_at_2x.png"))
        pixels = {"bone:7@20": the_pixel(shot, grid.diamond_top(grid.cell_point("bone:7", 20))),
                  "bone:8@20": the_pixel(shot, grid.diamond_top(grid.cell_point("bone:8", 20))),
                  "bone:9@30": the_pixel(shot, grid.diamond_top(grid.cell_point("bone:9", 30))),
                  "bone:7@10": the_pixel(shot, grid.diamond_top(grid.cell_point("bone:7", 10)))}
        the_block = [["bone:7", 20], ["bone:7", 30], ["bone:8", 20], ["bone:8", 30], ["bone:9", 20], ["bone:9", 30]]
        the_rectangle_keys = [[identity, frame] for identity in ("bone:7", "bone:8", "bone:9")
                              for frame in rows_before.get(identity, []) if 20 <= frame <= 30]
        print("  after: band=%s held=%s anchor=(%s,%s) frame=%s pixels=%s"
              % (json.dumps(band_cells(after)), json.dumps(as_pairs(after.get("selected_keys"))),
                 after.get("selected_key_anchor_row"), after.get("selected_key_anchor_frame"), after.get("frame"),
                 json.dumps(pixels)))
        judge("the rectangle is gone once the pointer lets go", after.get("band_active"), False)
        judge("the let-go selects every key that exists in the rows and frames of the rectangle",
              as_pairs(after.get("selected_keys")), the_rectangle_keys)
        judge("the rectangle covers the six keys the row model has there", the_rectangle_keys, the_block)
        judge("the grid paints the three keys checked red",
              [is_red(pixels["bone:7@20"]), is_red(pixels["bone:8@20"]), is_red(pixels["bone:9@30"])],
              [True, True, True])
        judge("the key outside the rectangle is not selected and stays the link colour",
              [["bone:7", 10] in as_pairs(after.get("selected_keys")), is_link(pixels["bone:7@10"])], [False, True])
        judge("the cell the drag let go on is the anchor", [after.get("selected_key_anchor_row"),
                                                            after.get("selected_key_anchor_frame")], ["bone:9", 30])
        judge("the rectangle moves no frame: it stands where it stood before the press",
              [before_drag.get("frame"), after.get("frame")], [before_drag.get("frame")] * 2)
        numbers["rectangle"] = {"A": list(a), "D": list(d), "band": band, "band_during": band_cells(during),
                                "border": border, "playhead": playhead, "fill": fill, "before_fill": before_fill,
                                "inside_key_during": inside_key, "held_during": as_pairs(during.get("selected_keys")),
                                "held_after": as_pairs(after.get("selected_keys")),
                                "anchor": [after.get("selected_key_anchor_row"), after.get("selected_key_anchor_frame")],
                                "frame": after.get("frame"), "pixels": pixels}

        print("== two: the same block by click A and shift click D")
        the_cell(window, "press_A_by_the_door", "bone:7", 20)
        the_cell(window, "shift_D_by_the_door", "bone:9", 30, shift=True)
        clicked = the_time_view(window, "time_view_after_the_two_clicks")
        shot = os.path.join(shots, "the_shift_block.png")
        call(window, "screenshot_shift_block", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_shift_block_at_2x.png"))
        print("  clicked=%s dragged=%s" % (json.dumps(as_pairs(clicked.get("selected_keys"))),
                                          json.dumps(as_pairs(after.get("selected_keys")))))
        judge("click A + shift click D gives the same set as the rectangle (the same list, item for item)",
              as_pairs(clicked.get("selected_keys")), as_pairs(after.get("selected_keys")))
        judge("both roads leave the same anchor and the same cursor",
              [clicked.get("selected_key_anchor_row"), clicked.get("selected_key_anchor_frame"), clicked.get("frame")],
              [after.get("selected_key_anchor_row"), after.get("selected_key_anchor_frame"), after.get("frame")])
        numbers["same_block"] = {"clicked": as_pairs(clicked.get("selected_keys")),
                                 "dragged": as_pairs(after.get("selected_keys")),
                                 "anchor": [clicked.get("selected_key_anchor_row"),
                                            clicked.get("selected_key_anchor_frame")],
                                 "frame": clicked.get("frame")}

        print("== three: a one-row drag (a rectangle with no height) is a shift click along that row")
        a3 = grid.cell_point("bone:7", 10)
        d3 = grid.cell_point("bone:7", 30)
        pointer(window, "row_press", a3, "press")
        pointer(window, "row_move", d3, "move", held=True)
        one_row = the_time_view(window, "time_view_during_the_one_row_drag")
        pointer(window, "row_release", d3, "release")
        one_row_after = the_time_view(window, "time_view_after_the_one_row_drag")
        the_cell(window, "row_click_a", "bone:7", 10)
        the_cell(window, "row_shift_d", "bone:7", 30, shift=True)
        one_row_clicks = the_time_view(window, "time_view_after_the_one_row_clicks")
        shot = os.path.join(shots, "the_one_row_rectangle.png")
        call(window, "screenshot_one_row", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_one_row_rectangle_at_2x.png"))
        print("  during=%s dragged=%s clicked=%s" % (json.dumps(band_cells(one_row)),
                                                    json.dumps(as_pairs(one_row_after.get("selected_keys"))),
                                                    json.dumps(as_pairs(one_row_clicks.get("selected_keys")))))
        judge("the one-row rectangle is one row tall and spans the two frames",
              [one_row.get("band_height"), one_row.get("band_width")],
              [ROW_HEIGHT, (30 - 10 + 1) * grid.zoom])
        judge("the one-row drag picks the three keys of that row",
              as_pairs(one_row_after.get("selected_keys")), [["bone:7", 10], ["bone:7", 20], ["bone:7", 30]])
        judge("the one-row drag and its two clicks are the same set",
              as_pairs(one_row_after.get("selected_keys")), as_pairs(one_row_clicks.get("selected_keys")))
        numbers["one_row"] = {"during": band_cells(one_row), "dragged": as_pairs(one_row_after.get("selected_keys")),
                              "clicked": as_pairs(one_row_clicks.get("selected_keys"))}

        print("== three-b: a one-column drag (a rectangle with no width) is a shift click down that frame")
        a3b = grid.cell_point("bone:7", 20)
        d3b = grid.cell_point("bone:9", 20)
        pointer(window, "column_press", a3b, "press")
        pointer(window, "column_move", d3b, "move", held=True)
        one_column = the_time_view(window, "time_view_during_the_one_column_drag")
        pointer(window, "column_release", d3b, "release")
        one_column_after = the_time_view(window, "time_view_after_the_one_column_drag")
        the_cell(window, "column_click_a", "bone:7", 20)
        the_cell(window, "column_shift_d", "bone:9", 20, shift=True)
        one_column_clicks = the_time_view(window, "time_view_after_the_one_column_clicks")
        shot = os.path.join(shots, "the_one_column_rectangle.png")
        call(window, "screenshot_one_column", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_one_column_rectangle_at_2x.png"))
        print("  during=%s dragged=%s clicked=%s" % (json.dumps(band_cells(one_column)),
                                                    json.dumps(as_pairs(one_column_after.get("selected_keys"))),
                                                    json.dumps(as_pairs(one_column_clicks.get("selected_keys")))))
        judge("the one-column rectangle is one frame wide and spans the three rows",
              [one_column.get("band_width"), one_column.get("band_height")], [grid.zoom, 3 * ROW_HEIGHT])
        judge("the one-column drag picks the three keys of that frame",
              as_pairs(one_column_after.get("selected_keys")),
              [["bone:7", 20], ["bone:8", 20], ["bone:9", 20]])
        judge("the one-column drag and its two clicks are the same set",
              as_pairs(one_column_after.get("selected_keys")), as_pairs(one_column_clicks.get("selected_keys")))
        numbers["one_column"] = {"during": band_cells(one_column),
                                 "dragged": as_pairs(one_column_after.get("selected_keys")),
                                 "clicked": as_pairs(one_column_clicks.get("selected_keys"))}

        print("== four: a press on a cell with no key still starts a rectangle, and only the keys that exist are picked")
        a4 = grid.cell_point("bone:7", 15)
        d4 = grid.cell_point("bone:9", 25)
        pointer(window, "sparse_press", a4, "press")
        pointer(window, "sparse_move", d4, "move", held=True)
        pointer(window, "sparse_release", d4, "release")
        sparse = the_time_view(window, "time_view_after_the_sparse_drag")
        shot = os.path.join(shots, "the_sparse_rectangle.png")
        call(window, "screenshot_sparse", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_sparse_rectangle_at_2x.png"))
        print("  held=%s" % json.dumps(as_pairs(sparse.get("selected_keys"))))
        judge("the rectangle over frames 15..25 picks the three keys on frame 20 and nothing on 10 or 30",
              as_pairs(sparse.get("selected_keys")),
              [["bone:7", 20], ["bone:8", 20], ["bone:9", 20]])
        numbers["sparse"] = {"A": ["bone:7", 15], "D": ["bone:9", 25],
                             "held": as_pairs(sparse.get("selected_keys"))}

        print("== five: aggregate rows contribute no key wherever the rectangle touches them")
        a5 = grid.cell_point("model:0", 20)
        d5 = grid.cell_point("bone:9", 30)
        pointer(window, "aggregate_press", a5, "press")
        pointer(window, "aggregate_move", d5, "move", held=True)
        pointer(window, "aggregate_release", d5, "release")
        from_aggregate = the_time_view(window, "time_view_after_dragging_from_the_model_row")
        a5b = grid.cell_point("bone:7", 10)
        d5b = grid.cell_point("model:0", 30)
        pointer(window, "to_aggregate_press", a5b, "press")
        pointer(window, "to_aggregate_move", d5b, "move", held=True)
        pointer(window, "to_aggregate_release", d5b, "release")
        to_aggregate = the_time_view(window, "time_view_after_dragging_to_the_model_row")
        shot = os.path.join(shots, "the_aggregate_rectangle.png")
        call(window, "screenshot_aggregate", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_aggregate_rectangle_at_2x.png"))
        a5c = grid.cell_point("model:0", 10)
        d5c = grid.cell_point("model:0", 30)
        pointer(window, "only_aggregate_press", a5c, "press")
        pointer(window, "only_aggregate_move", d5c, "move", held=True)
        only_aggregate_during = the_time_view(window, "time_view_during_the_aggregate_drag")
        pointer(window, "only_aggregate_release", d5c, "release")
        only_aggregate = the_time_view(window, "time_view_after_the_aggregate_drag")
        print("  from the model row=%s; to the model row=%s; only the model row=%s (during band=%s)"
              % (json.dumps(as_pairs(from_aggregate.get("selected_keys"))),
                 json.dumps(as_pairs(to_aggregate.get("selected_keys"))),
                 json.dumps(as_pairs(only_aggregate.get("selected_keys"))),
                 json.dumps(band_cells(only_aggregate_during))))
        judge("a rectangle that starts on the model row and ends on bone:9 picks the six keys below it",
              as_pairs(from_aggregate.get("selected_keys")), the_block)
        judge("none of them is the aggregate row's own cell",
              [one[0] for one in as_pairs(from_aggregate.get("selected_keys"))].count("model:0"), 0)
        judge("a rectangle that ends on the model row picks only the bone:7 keys it covers",
              as_pairs(to_aggregate.get("selected_keys")),
              [["bone:7", 10], ["bone:7", 20], ["bone:7", 30]])
        judge("a rectangle that stays on the aggregate row picks nothing and does not crash",
              as_pairs(only_aggregate.get("selected_keys")), [])
        judge("the aggregate row still gets a rectangle while it is held", only_aggregate_during.get("band_active"), True)
        numbers["aggregate"] = {"from": as_pairs(from_aggregate.get("selected_keys")),
                                "to": as_pairs(to_aggregate.get("selected_keys")),
                                "only": as_pairs(only_aggregate.get("selected_keys")),
                                "only_during": band_cells(only_aggregate_during)}

        print("== six: a drag past the grid's edge is clamped to it")
        a6 = grid.cell_point("bone:7", 10)
        far = (grid.box["x"] + grid.box["width"] + 100, grid.box["y"] + grid.box["height"] + 100)
        pointer(window, "outside_press", a6, "press")
        pointer(window, "outside_move", far, "move", held=True)
        outside_during = the_time_view(window, "time_view_during_the_outside_drag")
        shot = os.path.join(shots, "the_outside_drag.png")
        call(window, "screenshot_outside_during", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_outside_drag_at_2x.png"))
        pointer(window, "outside_release", far, "release")
        outside_after = the_time_view(window, "time_view_after_the_outside_drag")
        last_visible_frame = (grid.box["width"] - LABEL_WIDTH - 1) // grid.zoom + grid.scroll
        outside_keys = as_pairs(outside_after.get("selected_keys"))
        in_drawn = all(one[0] in grid.drawn for one in outside_keys)
        in_columns = all(grid.scroll <= one[1] <= last_visible_frame for one in outside_keys)
        print("  during band=%s; last visible frame=%d; held=%s"
              % (json.dumps(band_cells(outside_during)), last_visible_frame, json.dumps(outside_keys)))
        judge("the rectangle is clamped to the grid's right edge",
              outside_during.get("band_x") + outside_during.get("band_width"), grid.box["width"])
        judge("the rectangle is clamped to the last row the grid draws",
              outside_during.get("band_y") + outside_during.get("band_height"),
              RULER_HEIGHT + len(grid.drawn) * ROW_HEIGHT)
        outside_expected = [[identity, frame] for identity in ("bone:7", "bone:8", "bone:9")
                            for frame in rows_before.get(identity, []) if 10 <= frame <= last_visible_frame]
        judge("it picked exactly the keys of the rows and frames the grid still shows",
              outside_keys, outside_expected)
        judge("it picked no key of a row the grid does not draw", in_drawn, True)
        judge("it picked no key of a frame the grid does not show", in_columns, True)
        judge("letting go outside the grid still lands the selection and takes the rectangle away",
              [outside_after.get("band_active"), len(outside_keys) > 0], [False, True])
        numbers["outside"] = {"during": band_cells(outside_during), "held": outside_keys,
                              "last_visible_frame": last_visible_frame,
                              "grid_width": grid.box["width"]}
        a6b = grid.cell_point("bone:9", 30)
        near = (grid.box["x"] - 40, grid.box["y"] - 40)
        pointer(window, "back_press", a6b, "press")
        pointer(window, "back_move", near, "move", held=True)
        back_during = the_time_view(window, "time_view_during_the_back_drag")
        pointer(window, "back_release", near, "release")
        back_after = the_time_view(window, "time_view_after_the_back_drag")
        print("  dragging up and left: band=%s held=%s" % (json.dumps(band_cells(back_during)),
                                                          json.dumps(as_pairs(back_after.get("selected_keys")))))
        judge("a drag above and left of the grid is clamped to its first row and first frame",
              [back_during.get("band_x"), back_during.get("band_y")], [LABEL_WIDTH, RULER_HEIGHT])
        back_expected = [[identity, frame] for identity in ("bone:7", "bone:8", "bone:9")
                         for frame in rows_before.get(identity, []) if 0 <= frame <= 30]
        judge("it picks every key the row model has between its first row and frame 30",
              as_pairs(back_after.get("selected_keys")), back_expected)
        numbers["back"] = {"during": band_cells(back_during), "held": as_pairs(back_after.get("selected_keys"))}

        print("== seven: the threshold decides between a click and a rectangle")
        the_cell(window, "pick_bone_8_on_20", "bone:8", 20)
        plain = the_time_view(window, "time_view_after_the_plain_click")
        key = grid.cell_point("bone:8", 20)
        pointer(window, "same_press", key, "press")
        pointer(window, "same_release", key, "release")
        after_same = the_time_view(window, "time_view_after_the_same_cell_drag")
        wobbled = (key[0] + 2, key[1] + 1)
        pointer(window, "wobble_press", key, "press")
        pointer(window, "wobble_move", wobbled, "move", held=True)
        wobble = the_time_view(window, "time_view_after_a_two_pixel_move")
        pointer(window, "wobble_release", wobbled, "release")
        after_wobble = the_time_view(window, "time_view_after_the_wobble")
        pointer(window, "round_press", key, "press")
        pointer(window, "round_away", grid.cell_point("bone:9", 30), "move", held=True)
        round_away = the_time_view(window, "time_view_while_away")
        pointer(window, "round_back", key, "move", held=True)
        round_back = the_time_view(window, "time_view_back_on_its_cell")
        pointer(window, "round_release", key, "release")
        after_round = the_time_view(window, "time_view_after_the_round_trip")
        the_cell(window, "pick_bone_7_on_10", "bone:7", 10)
        call(window, "set_frame_10_before_the_blank_round_trip", "'set_frame', frame=10")
        before_blank = the_time_view(window, "time_view_before_the_blank_round_trip")
        blank = grid.cell_point("bone:7", 25)
        pointer(window, "blank_round_press", blank, "press")
        pointer(window, "blank_round_away", grid.cell_point("bone:8", 15), "move", held=True)
        pointer(window, "blank_round_back", blank, "move", held=True)
        blank_back = the_time_view(window, "time_view_back_on_the_blank_cell")
        pointer(window, "blank_round_release", blank, "release")
        after_blank_round = the_time_view(window, "time_view_after_the_blank_round_trip")
        shot = os.path.join(shots, "the_threshold.png")
        call(window, "screenshot_threshold", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_threshold_at_2x.png"))
        print("  plain=%s; same cell=%s; two pixels=%s (band %s); away=%s back=%s round trip=%s;"
              " blank round trip=%s (band %s)"
              % (json.dumps(as_pairs(plain.get("selected_keys"))), json.dumps(as_pairs(after_same.get("selected_keys"))),
                 json.dumps(as_pairs(after_wobble.get("selected_keys"))), wobble.get("band_active"),
                 round_away.get("band_active"), round_back.get("band_active"),
                 json.dumps(as_pairs(after_round.get("selected_keys"))),
                 json.dumps(as_pairs(after_blank_round.get("selected_keys"))), blank_back.get("band_active")))
        judge("a press and a let-go on one pixel is the plain click",
              [as_pairs(after_same.get("selected_keys")), after_same.get("frame")],
              [as_pairs(plain.get("selected_keys")), plain.get("frame")])
        judge("a two-pixel wobble is still a click and draws no rectangle",
              [wobble.get("band_active"), as_pairs(after_wobble.get("selected_keys")), after_wobble.get("frame")],
              [False, as_pairs(plain.get("selected_keys")), plain.get("frame")])
        judge("dragging past the threshold draws the rectangle and coming back inside it takes it away",
              [round_away.get("band_active"), round_back.get("band_active")], [True, False])
        judge("a drag that crossed the threshold is a rectangle even after it came back: its cell replaces the set",
              [as_pairs(after_round.get("selected_keys")),
               [after_round.get("selected_key_anchor_row"), after_round.get("selected_key_anchor_frame")]],
              [as_pairs(plain.get("selected_keys")), ["bone:8", 20]])
        judge("a blank start that crossed the threshold comes back as an empty rectangle that moves no cursor",
              [as_pairs(after_blank_round.get("selected_keys")), before_blank.get("frame"), after_blank_round.get("frame")],
              [[], 10, 10])
        judge("no click left a rectangle behind", after_wobble.get("band_active"), False)
        judge("no click left an empty selection behind", after_wobble.get("selected_key_present"), True)
        numbers["threshold"] = {"plain": as_pairs(plain.get("selected_keys")),
                                "same": as_pairs(after_same.get("selected_keys")),
                                "wobble": as_pairs(after_wobble.get("selected_keys")),
                                "wobble_band": wobble.get("band_active"),
                                "round_trip": as_pairs(after_round.get("selected_keys")),
                                "away_band": round_away.get("band_active"),
                                "back_band": round_back.get("band_active"),
                                "blank_round_trip": as_pairs(after_blank_round.get("selected_keys")),
                                "blank_frame_before": before_blank.get("frame"),
                                "blank_frame_after": after_blank_round.get("frame")}

        print("== eight: a rectangle whose two corners are one cell is still a rectangle")
        the_cell(window, "pick_bone_9_on_10_before_the_one_cell_rectangle", "bone:9", 10)
        before_the_one_cell = the_time_view(window, "time_view_before_the_one_cell_rectangle")
        one = grid.cell_point("bone:8", 20)
        pointer(window, "one_cell_press", one, "press")
        pointer(window, "one_cell_away", grid.cell_point("bone:9", 30), "move", held=True)
        pointer(window, "one_cell_back", one, "move", held=True)
        pointer(window, "one_cell_release", one, "release")
        one_cell = the_time_view(window, "time_view_after_the_one_cell_rectangle")
        print("  one cell=%s, playhead %s" % (json.dumps(as_pairs(one_cell.get("selected_keys"))),
                                              one_cell.get("frame")))
        judge("a one-cell rectangle replaces the set with that cell's key and keeps the cursor where it stood",
              [as_pairs(one_cell.get("selected_keys")), one_cell.get("frame")],
              [[["bone:8", 20]], before_the_one_cell.get("frame")])
        numbers["one_cell_rectangle"] = {"held": as_pairs(one_cell.get("selected_keys")), "frame": one_cell.get("frame")}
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
    judge("the log carries no failure line", fail, [])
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
