"""Ticket 26's readings in one real window: the playhead's centre and the key's centre are one column.

Every step is an operator call through the control port; the only picture is the one the window writes about
itself. The scene is the four rows ticket 22 reads (model:0, group:ungrouped, bone:7, bone:8), all of them
holding a key on frame 20, which is where the playhead stands.

For each row the two centres are read in device pixels:

  1. the line's own columns, in the band of the row above the diamond, where the row's ground is the only
     thing under the line;
  2. the diamond's own columns, in the band of the row the diamond stands in.

A column is the half-open span the colour covers, and its centre is (first + last + 1) / 2. The criterion is
that the two centres stand within one device pixel of each other on all four rows.

Run it from the repository root:

    python .scratch/gui-next/readings/26/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/26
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

#   The grid's own numbers: the label column, the ruler, one row. The diamond is the row canvas's own shape at
#   the zoom this run stands on, half = max(2, min(4, zoom / 2)).
LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16

#   The two colours the scene is read by: the palette's highlight role for the playhead, the link role for a
#   key that is not selected.
HIGHLIGHT = [0, 120, 212]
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


def the_pixels(picture):
    import numpy as np
    from PIL import Image
    return np.array(Image.open(picture).convert("RGB")).astype(int)


def the_columns(picture, x_from, x_to, y_from, y_to, colour):
    """The device columns of one colour in a box: how many pixels each holds, and the half-open span it covers."""
    import numpy as np
    im = the_pixels(picture)
    band = im[y_from:y_to, x_from:x_to]
    match = np.all(np.abs(band - np.array(colour)) <= 6, axis=2)
    held = {x_from + at: int(match[:, at].sum()) for at in range(match.shape[1]) if match[:, at].any()}
    if not held:
        return held, None
    first, last = min(held), max(held)
    return held, [first, last + 1, (first + last + 1) / 2.0]


def a_crop(picture, box, out, scale=1):
    from PIL import Image
    im = Image.open(picture).convert("RGB")
    shot = im.crop((int(box[0]), int(box[1]), int(box[2]), int(box[3])))
    if scale != 1:
        shot = shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST)
    shot.save(out)
    return out


class TheGrid:
    """Where the grid stands in the window, and how a row and a frame land inside it."""

    def __init__(self, window):
        widgets = call(window, "widgets", "'widgets'")
        self.box = a_widget(widgets, "mmdm_time_view_grid")
        self.width = call(window, "window_for_the_ratio", "'window'")["data"]["width"]
        self.ratio = None
        self.zoom = None
        self.half = None

    def note_the_picture(self, picture):
        from PIL import Image
        self.ratio = Image.open(picture).size[0] // self.width

    def note_the_zoom(self, shown):
        self.zoom = shown["zoom"]
        self.half = max(2, min(4, self.zoom // 2))

    def x_of_frame(self, frame, shown):
        return self.box["x"] + LABEL_WIDTH + (frame - shown["scroll"]) * self.zoom

    def y_of_row(self, row):
        return self.box["y"] + RULER_HEIGHT + row * ROW_HEIGHT + ROW_HEIGHT // 2

    def row_of(self, shown, identity):
        return shown["drawn"].index(identity)

    def the_box(self, x_from, y_from, x_to, y_to):
        r = self.ratio
        return (x_from * r, y_from * r, x_to * r, y_to * r)


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")
    rc = None
    try:
        print("== the window: one model with two keyed bones, one motion, the four rows that hold keys")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=7")
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_20", "'set_frame', frame=20")
        grid = TheGrid(window)
        shot = os.path.join(shots, "the_line_and_the_key.png")
        call(window, "screenshot", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot)
        shown = call(window, "time_view", "'time_view'")["data"]
        grid.note_the_zoom(shown)
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d; it draws %(drawn)s"
              % dict(grid.box, drawn=shown["drawn"]))
        print("  DPR %d, zoom %d, scroll %d, line_x %d, frame %d"
              % (grid.ratio, shown["zoom"], shown["scroll"], shown["line_x"], shown["frame"]))
        judge("the playhead stands on 20", shown["frame"], 20)
        judge("the four rows of the scene are drawn", len(shown["drawn"]), 4)
        line_x = grid.x_of_frame(shown["frame"], shown)
        judge("the line's own x is the frame's own x", line_x, grid.box["x"] + shown["line_x"])

        print("== one: on every one of the four rows, the line's centre and the diamond's centre")
        rows = []
        for row in range(len(shown["drawn"])):
            identity = shown["drawn"][row]
            centre = (line_x, grid.y_of_row(row))
            #   The line is read above the diamond, where nothing but the row's ground lies under it; the
            #   diamond is read over its own eight device pixels of height.
            above = grid.the_box(line_x - 4, centre[1] - 8 + 1, line_x + 6, centre[1] - 8 + 4)
            around = grid.the_box(line_x - 6, centre[1] - grid.half, line_x + 6, centre[1] + grid.half)
            line_held, line = the_columns(shot, above[0], above[2], above[1], above[3], HIGHLIGHT)
            key_held, key = the_columns(shot, around[0], around[2], around[1], around[3], LINK)
            if line is None or key is None:
                print("  [FAIL] %s: line %s, diamond %s" % (identity, json.dumps(line), json.dumps(key)))
                CHECKS.append({"what": "%s: both the line and the diamond are drawn" % identity,
                               "got": [line, key], "want": "two spans", "ok": False})
                continue
            apart = abs(line[2] - key[2])
            rows.append({"row": row, "identity": identity, "line": line, "diamond": key,
                         "line_held": line_held, "diamond_held": key_held, "apart": apart})
            print("  %-16s line %s centre %.1f | diamond %s centre %.1f | apart %.1f device pixel(s)"
                  % (identity, line[:2], line[2], key[:2], key[2], apart))
            judge("%s: the line's centre and the diamond's centre stand within one device pixel" % identity,
                  apart <= 1, True)
        NUMBERS["rows"] = rows
        ok_rows = [one for one in rows if one["apart"] <= 1]
        judge("all four rows are measured", [len(rows), len(ok_rows)], [4, 4])
        NUMBERS["grid"] = {k: grid.box[k] for k in ("x", "y", "width", "height")}
        NUMBERS["ratio"] = grid.ratio
        NUMBERS["zoom"] = shown["zoom"]
        NUMBERS["scroll"] = shown["scroll"]
        NUMBERS["line_x"] = shown["line_x"]
        NUMBERS["drawn"] = shown["drawn"]

        print("== two: the picture at eight times")
        picture = a_crop(shot, ((line_x - 30) * grid.ratio,
                                (grid.box["y"] + RULER_HEIGHT) * grid.ratio,
                                (line_x + 30) * grid.ratio,
                                (grid.box["y"] + RULER_HEIGHT + len(shown["drawn"]) * ROW_HEIGHT) * grid.ratio),
                         os.path.join(shots, "the_line_and_the_key_at_8x.png"), 4)
        print("  %s" % picture)
    finally:
        rc = window.close()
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
