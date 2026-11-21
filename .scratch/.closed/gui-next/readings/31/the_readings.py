"""Ticket 31's readings in one real window: the diamond the grid draws is the cell a press lands on.

The one formula both sides answer with: the list holds as many rows as the grid takes from the time view's
scroll row on, so the row at the top of the list is drawn row scroll_row and a cell of row r and frame f stands
at grid.x + label + (f - scroll) * zoom, grid.y + ruler + (r - scroll_row) * rowHeight + rowHeight / 2 - which is
also the pixel the time view reads a press back from.

  1. every key cell of every row on screen puts a diamond on that pixel, and a press there selects that key;
  2. the same after each round of "mark a crowd of rows, scroll the page, collapse the marks back to one row":
     the page must come back to the top with its rows where the formula puts them;
  3. the same at the end, once more, over every cell of the page.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/31/the_readings.py build/mmdm_gui.exe build/readings/31 build/readings/31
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
STEPS = [0]


def call(window, name, expression):
    STEPS[0] += 1
    answer = window.call(expression)
    READING.append({"step": STEPS[0], "call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"step": STEPS[0], "what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] step %d %s: %s" % ("OK" if ok else "FAIL", STEPS[0], what, json.dumps(got)))
    return ok


def pointer(window, name, at, phase, ctrl=False, shift=False):
    extra = ""
    if ctrl:
        extra += ", ctrl='on'"
    if shift:
        extra += ", shift='on'"
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'%s" % (at[0], at[1], phase, extra))


def a_click(window, name, at, ctrl=False, shift=False):
    pointer(window, name + "_press", at, "press", ctrl=ctrl, shift=shift)
    return pointer(window, name + "_release", at, "release", ctrl=ctrl, shift=shift)


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def the_held(window, name):
    return the_time_view(window, name).get("selected_keys") or []


def the_row_model(window, name):
    data = call(window, name, "'row_model'").get("data") or {}
    return {row.get("identity"): row for row in data.get("rows", [])}


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


def the_pixel(picture, at):
    from PIL import Image
    return list(Image.open(picture).convert("RGB").getpixel((int(at[0]), int(at[1]))))


def a_crop(picture, box, out, scale=2):
    from PIL import Image
    im = Image.open(picture).convert("RGB")
    shot = im.crop((int(box[0]), int(box[1]), int(box[2]), int(box[3])))
    if scale != 1:
        shot = shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST)
    shot.save(out)
    return out


def is_link(rgb):
    return all(abs(a - b) <= 2 for a, b in zip(rgb, LINK))


def is_selected(rgb):
    return all(abs(a - b) <= 2 for a, b in zip(rgb, SELECTED))


class TheGrid:
    """Where the grid stands, how many rows it takes, and where a cell of the page lands in it."""

    def __init__(self, window):
        self.box = a_widget(call(window, "widgets", "'widgets'"), "mmdm_time_view_grid")
        self.width = call(window, "window_for_the_ratio", "'window'")["data"]["width"]
        self.ratio = None
        self.zoom = None
        self.scroll = None
        self.scroll_row = None
        self.drawn = None
        self.page = None
        self.rows_on_screen = 0

    def note_the_picture(self, picture):
        from PIL import Image
        self.ratio = Image.open(picture).size[0] // self.width

    def note_the_view(self, shown):
        self.zoom = shown["zoom"]
        self.scroll = shown["scroll"]
        self.scroll_row = shown["scroll_row"]
        self.drawn = shown["drawn"]
        self.rows_on_screen = max(0, (self.box["height"] - RULER_HEIGHT) // ROW_HEIGHT)
        self.page = self.drawn[self.scroll_row:self.scroll_row + self.rows_on_screen]

    def slot_on_screen(self, identity):
        return self.drawn.index(identity) - self.scroll_row

    def x_of_frame(self, frame):
        return self.box["x"] + LABEL_WIDTH + (frame - self.scroll) * self.zoom

    def y_of_row(self, identity):
        return self.box["y"] + RULER_HEIGHT + self.slot_on_screen(identity) * ROW_HEIGHT + ROW_HEIGHT // 2

    def cell(self, identity, frame):
        return (self.x_of_frame(frame), self.y_of_row(identity))

    def the_pixel_of(self, picture, at):
        return the_pixel(picture, (at[0] * self.ratio, at[1] * self.ratio))

    def visible_frames(self, keys):
        last = self.scroll + max(0, (self.box["width"] - LABEL_WIDTH - 1) // self.zoom)
        return [frame for frame in keys if self.scroll <= frame <= last]


def the_cells_the_grid_draws(grid, rows):
    """Every (identity, frame) the page holds a key on, aggregate rows left out: their diamonds name no key."""
    cells = []
    for identity in grid.page:
        row = rows.get(identity) or {}
        if row.get("kind") in ("model", "group") or row.get("special"):
            continue
        for frame in grid.visible_frames(row.get("key_frames") or []):
            cells.append((identity, frame))
    return cells


def judge_the_cells(window, grid, rows, tag, shots=None):
    """Each cell of the page: the diamond is on the pixel the formula gives, and a press there selects that key."""
    cells = the_cells_the_grid_draws(grid, rows)
    picture = None
    if shots is not None and cells:
        picture = os.path.join(shots, tag + ".png")
        call(window, tag + "_screenshot", "'screenshot', path=" + a_quoted(picture))
    drawn_where_the_formula_says = []
    for identity, frame in cells:
        at = grid.cell(identity, frame)
        rgb = grid.the_pixel_of(picture, at) if picture is not None else None
        drawn_where_the_formula_says.append({
            "cell": [identity, frame], "at": [at[0], at[1]], "rgb": rgb,
            "diamond": bool(rgb is not None and (is_link(rgb) or is_selected(rgb)))})
    held = []
    if cells:
        a_click(window, tag + "_click_the_first_cell", grid.cell(*cells[0]))
        held = the_held(window, tag + "_held_after_the_first_cell")
    return {"cells": cells, "pixels": drawn_where_the_formula_says, "first_held": held}


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        print("== the window: one model, seven keyed bones at frames 10, 20 and 30")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        bones = (7, 8, 9, 10, 11, 12, 13)
        for bone in bones:
            call(window, "select_bone_%d" % bone, "'select_bone', index=%d" % bone)
            for frame in (10, 20, 30):
                call(window, "keypose_%d_%d" % (bone, frame), "'keypose', bone=None, frame=%d" % frame)
        call(window, "select_bone_7_again", "'select_bone', index=7")
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_10", "'set_frame', frame=10")
        grid = TheGrid(window)
        first = os.path.join(shots, "the_page_before_any_mark.png")
        call(window, "screenshot_before_any_mark", "'screenshot', path=" + a_quoted(first))
        grid.note_the_picture(first)
        shown = the_time_view(window, "time_view_before_any_mark")
        grid.note_the_view(shown)
        rows = the_row_model(window, "row_model_before")
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        print("  zoom %d, first column %d, first row %d: the page holds %s"
              % (grid.zoom, grid.scroll, grid.scroll_row, grid.page))
        judge("the page starts at the list's own top row, so row 0 is drawn at the ruler",
              [grid.scroll_row, grid.slot_on_screen(grid.page[0])], [0, 0])
        judge("every keyed bone of the page is drawn, and the aggregates come with them",
              [identity in shown["drawn"] for identity in ("model:0", "bone:7", "bone:8")], [True, True, True])

        print("== one: before any mark, every diamond of the page is where the formula puts it")
        before = judge_the_cells(window, grid, rows, "the_page_before", shots)
        for one in before["pixels"]:
            judge("the diamond of %s is on its cell's pixel %s" % (one["cell"], json.dumps(one["at"])),
                  [one["cell"], one["diamond"]], [one["cell"], True])
        judge("a press on the first diamond of the page selects that key",
              [[k.get("row"), k.get("frame")] for k in before["first_held"]],
              [list(before["cells"][0])] if before["cells"] else [])
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "ratio": grid.ratio,
                   "zoom": grid.zoom, "scroll": grid.scroll, "scroll_row": grid.scroll_row,
                   "page": grid.page, "drawn": shown["drawn"], "cells": len(before["cells"])}

        print("== two: mark a crowd of rows, scroll the page, then collapse the marks back to one row")
        crowd = [identity for identity in rows if identity.startswith("bone:")][:20]
        the_first_failures = []
        rounds = []
        for round_at in range(1, 5):
            for identity in crowd:
                call(window, "mark_%d_%s" % (round_at, identity), "'select_row', row=%s, mode='add'" % a_quoted(identity))
            grown = the_time_view(window, "time_view_round_%d_marked" % round_at)
            call(window, "scroll_the_page_%d" % round_at, "'time_display', scroll_row=3")
            scrolled = the_time_view(window, "time_view_round_%d_scrolled" % round_at)
            print("  round %d: %d row(s) marked, the list holds %d row(s), scrolled to row %d"
                  % (round_at, len(crowd), grown["rows"], scrolled["scroll_row"]))
            judge("round %d: a crowd of marks makes the list longer than the page" % round_at,
                  grown["rows"] > grid.box["height"] // ROW_HEIGHT, True)
            judge("round %d: the page really moved" % round_at, scrolled["scroll_row"], 3)
            call(window, "collapse_the_marks_%d" % round_at,
                 "'select_row', row='bone:7', mode='replace'")
            after = the_time_view(window, "time_view_round_%d_collapsed" % round_at)
            grid.note_the_view(after)
            print("  round %d: the marks collapsed to one row, the list holds %s at row %s: page %s"
                  % (round_at, after["rows"], after["scroll_row"], grid.page))
            judge("round %d: the page is the rows that fit from the scroll row on" % round_at,
                  [len(grid.page), min(grid.rows_on_screen, after["rows"] - after["scroll_row"])],
                  [min(grid.rows_on_screen, after["rows"] - after["scroll_row"])] * 2)
            judge("round %d: the scroll row stands inside the list" % round_at,
                  after["scroll_row"] <= max(0, after["rows"] - grid.rows_on_screen), True)
            check = judge_the_cells(window, grid, rows, "the_page_after_round_%d" % round_at, shots)
            off = [one for one in check["pixels"] if not one["diamond"]]
            rounds.append({"round": round_at, "rows_before": grown["rows"], "scroll_row": scrolled["scroll_row"],
                           "rows_after": after["rows"], "page": grid.page, "missed": off,
                           "cells": check["cells"], "first_held": check["first_held"]})
            judge("round %d: every diamond of the page is still on its cell's pixel" % round_at,
                  [[one["cell"], one["at"]] for one in off], [])
            if check["cells"]:
                judge("round %d: a press on the page's first diamond selects that key" % round_at,
                      [[k.get("row"), k.get("frame")] for k in check["first_held"]],
                      [list(check["cells"][0])])
            for one in off:
                the_first_failures.append({"round": round_at, "cell": one["cell"], "at": one["at"],
                                           "rgb": one["rgb"]})
            numbers["round_%d" % round_at] = {"marks": len(crowd), "rows_before": grown["rows"],
                                              "scroll_row": scrolled["scroll_row"], "rows_after": after["rows"],
                                              "page": grid.page, "missed": off}
            if off:
                a_crop(os.path.join(shots, "the_page_after_round_%d.png" % round_at),
                       (grid.box["x"] * grid.ratio, grid.box["y"] * grid.ratio,
                        (grid.box["x"] + 420) * grid.ratio, (grid.box["y"] + 200) * grid.ratio),
                       os.path.join(shots, "the_page_after_round_%d_at_2x.png" % round_at), 1)
        print("  the first cell whose diamond was not where the hit map reads it: %s"
              % json.dumps(the_first_failures[:3]))
        numbers["rounds"] = rounds
        numbers["first_missed"] = the_first_failures[:6]

        print("== three: at the end, every cell of the page again, one press each")
        shown = the_time_view(window, "time_view_at_the_end")
        grid.note_the_view(shown)
        rows = the_row_model(window, "row_model_at_the_end")
        cells = the_cells_the_grid_draws(grid, rows)
        print("  the page holds %s and %d key cell(s): %s"
              % (grid.page, len(cells), [[identity, frame] for identity, frame in cells]))
        picture = os.path.join(shots, "the_page_at_the_end.png")
        call(window, "screenshot_at_the_end", "'screenshot', path=" + a_quoted(picture))
        hits = []
        for identity, frame in cells:
            at = grid.cell(identity, frame)
            rgb = grid.the_pixel_of(picture, at)
            a_click(window, "the_cell_%s_%d" % (identity.replace(":", "_"), frame), at)
            held = [[k.get("row"), k.get("frame")] for k in the_held(window, "held_%s_%d" % (identity, frame))]
            hits.append({"cell": [identity, frame], "at": [at[0], at[1]], "rgb": rgb,
                         "diamond": is_link(rgb) or is_selected(rgb), "held": held})
        for one in hits:
            judge("the diamond of %s is on its cell's pixel %s" % (one["cell"], json.dumps(one["at"])),
                  [one["cell"], one["diamond"]], [one["cell"], True])
            judge("a press on the diamond of %s selects that key" % one["cell"], one["held"], [one["cell"]])
        numbers["at_the_end"] = {"page": grid.page, "hits": hits}
        if hits:
            a_crop(picture, (grid.box["x"] * grid.ratio, grid.box["y"] * grid.ratio,
                             (grid.box["x"] + 420) * grid.ratio, (grid.box["y"] + 200) * grid.ratio),
                   os.path.join(shots, "the_page_at_the_end_at_2x.png"), 1)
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
