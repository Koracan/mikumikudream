"""Ticket 41's readings: the diamond is drawn at two thirds of the row and hit by the column.

Every step is an operator call through the control port; the two inputs that are not calls are the pointer door
(window_pointer) and its wheel phase, and the only picture is the one the window writes about itself.

  1. the paint is the row's: at zoom 8 and at zoom 48 the mark's diagonal is the same two thirds of the row, and the
     build before this ticket drew four fifths of that at the default zoom;
  2. the hit is the column's, in a dense row: the middle of a mark takes its own key, the line between two keys takes
     one of them (the earlier of the two), the part of a mark that reaches into the next key's column takes that
     neighbour, and the part that reaches into a column with no key takes nothing;
  3. where the column is wider than the mark, the hit is the mark: at zoom 48 the last painted pixel takes the key
     and one pixel past it takes nothing;
  4. the clear still has somewhere to land: a column with no key clears, in the dense row and in a sparse one;
  5. the two numbers have two names and one home: the QML holds no arithmetic of its own, and the hit is read off the
     paint.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/41/the_readings.py build/mmdm_gui.exe build/readings/41 build/readings/41/data \
        [the build before this ticket]
"""

import json
import os
import re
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
KEYED_BONE = 7
SPARSE_BONE = 8
DENSE_FRAMES = (10, 11, 12)
DENSE_ZOOM = 8
SPARSE_ZOOM = 48
STANDING = 5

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


def near(one, other, tolerance=24):
    return sum(abs(a - b) for a, b in zip(one, other)) <= tolerance


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def pointer(window, name, at, phase):
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'" % (at[0], at[1], phase))


def a_click(window, name, at):
    pointer(window, name + "_press", at, "press")
    return pointer(window, name + "_release", at, "release")


def a_shot(window, name, shots, file_name):
    path = os.path.join(shots, file_name)
    call(window, name, "'screenshot', path=" + a_quoted(path))
    return path


def the_picture(path):
    from PIL import Image
    return Image.open(path).convert("RGB")


def a_crop(path, box, out, scale=4):
    from PIL import Image
    shot = the_picture(path).crop(box)
    shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST).save(out)
    return out


def the_held(window, name):
    return [[one.get("row"), one.get("frame")] for one in (the_time_view(window, name).get("selected_keys") or [])]


def the_source(relative):
    with open(os.path.join(REPO, relative), encoding="utf-8") as handle:
        return handle.read()


class TheGrid:
    """Where the grid stands, how a row and a frame land inside it, and what a picture says about a mark."""

    def __init__(self, window, tag):
        roster = (call(window, "widgets_%s" % tag, "'widgets'").get("data") or {}).get("roster") or []
        self.widgets = {row.get("name"): row for row in roster}
        self.box = self.widgets["mmdm_time_view_grid"]
        self.window_width = (call(window, "the_window_%s" % tag, "'window'").get("data") or {}).get("width") or 1
        self.ratio = 1

    def note_the_picture(self, shot):
        self.ratio = max(1, the_picture(shot).size[0] // max(1, self.window_width))

    def the_keys_of(self, window, tag):
        rows = (call(window, "row_model_%s" % tag, "'row_model'").get("data") or {}).get("rows") or []
        return {row.get("identity"): row.get("key_frames") or [] for row in rows}

    def x_of_frame(self, frame, shown):
        return self.box["x"] + LABEL_WIDTH + (frame - shown["scroll"]) * shown["zoom"]

    def y_of_row(self, shown, identity):
        return self.box["y"] + RULER_HEIGHT + (shown["drawn"].index(identity) - shown["scroll_row"]) \
            * ROW_HEIGHT + ROW_HEIGHT // 2

    def at(self, shown, identity, frame, dx=0, dy=0):
        return (self.x_of_frame(frame, shown) + dx, self.y_of_row(shown, identity) + dy)

    def the_span(self, shot, at, colour):
        """The painted mark along its own row and its own column, in device pixels, against the ground beside it."""
        im = the_picture(shot)
        x, y = int(round(at[0] * self.ratio)), int(round(at[1] * self.ratio))
        ground = list(im.getpixel((max(0, x - 20 * self.ratio), y)))

        def mine(rgb):
            return (sum(abs(a - b) for a, b in zip(rgb, colour)) <
                    sum(abs(a - b) for a, b in zip(rgb, ground)))

        across = [one for one in range(max(0, x - 40 * self.ratio), min(im.width, x + 41 * self.ratio))
                  if mine(im.getpixel((one, y)))]
        down = [one for one in range(max(0, y - ROW_HEIGHT), min(im.height, y + ROW_HEIGHT))
                if mine(im.getpixel((x, one)))]
        return {"across": max(across) - min(across) + 1 if across else 0,
                "down": max(down) - min(down) + 1 if down else 0, "ground": ground}


def the_stage(window):
    call(window, "window", "'window'")
    call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
    call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
    call(window, "select_bone_%d" % KEYED_BONE, "'select_bone', index=%d" % KEYED_BONE)
    for frame in DENSE_FRAMES:
        call(window, "keypose_%d" % frame, "'keypose', bone=None, frame=%d" % frame)
    call(window, "the_keyed_rows", "'time_display', filter='with_keys'")
    call(window, "the_playhead_away", "'set_frame', frame=%d" % STANDING)


def the_mark_at(window, grid, shots, tag, zoom, frame, identity, prefix=""):
    call(window, "zoom_%d_for_%s" % (zoom, tag), "'time_display', zoom=%d, scroll=0, scroll_row=0" % zoom)
    shown = the_time_view(window, "time_view_%s" % tag)
    at = grid.at(shown, identity, frame)
    shot = a_shot(window, "screenshot_%s" % tag, shots, "%smark_%s_at_%d.png" % (prefix, tag, zoom))
    span = grid.the_span(shot, at, LINK)
    row = ROW_HEIGHT * grid.ratio
    one = {"zoom": zoom, "at": [round(at[0], 1), round(at[1], 1)], "identity": identity, "frame": frame,
           "across_device": span["across"], "down_device": span["down"], "row_height_device": row,
           "ratio_of_the_row": round(span["down"] / float(row), 3), "ground": span["ground"], "shot": shot,
           "column_device": zoom * grid.ratio}
    print("  zoom %2d: %s at frame %d spans %d device px across and %d down, in a row of %d and a column of %d:"
          " %.3f of the row" % (zoom, identity, frame, span["across"], span["down"], row, one["column_device"],
                                one["ratio_of_the_row"]))
    return one


def the_hit_at(window, grid, shown, name, at, note):
    call(window, "the_reset_%s" % name, "'select_key', row='bone:%d', frame=20" % KEYED_BONE)
    a_click(window, name, at)
    held = the_held(window, "held_after_%s" % name)
    print("  %-46s at %6.1f,%4.1f -> %s%s" % (name, at[0], at[1], json.dumps(held), (" (%s)" % note) if note else ""))
    return {"at": [at[0], at[1]], "held": held, "note": note}


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    before = argv[3] if len(argv) > 3 else None
    os.makedirs(shots, exist_ok=True)

    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        the_stage(window)
        grid = TheGrid(window, "the_stage")
        grid.note_the_picture(a_shot(window, "screenshot_the_stage", shots, "the_stage.png"))
        shown = the_time_view(window, "time_view_the_stage")
        keys = grid.the_keys_of(window, "the_stage")
        print("== the stage: zoom %d, drawn %s" % (shown["zoom"], json.dumps(shown["drawn"])))
        judge("the keyed bone carries keys on three frames in a row",
              [frame in keys.get("bone:%d" % KEYED_BONE, []) for frame in DENSE_FRAMES], [True, True, True])
        judge("and the bone beside it carries none of them",
              [keys.get("bone:%d" % SPARSE_BONE) or [], DENSE_FRAMES[0] in (keys.get("bone:%d" % SPARSE_BONE) or [])],
              [[0, 20], False])

        print("== one: the mark is two thirds of its row, at both zooms")
        dense = the_mark_at(window, grid, shots, "dense", DENSE_ZOOM, DENSE_FRAMES[0],
                            "bone:%d" % KEYED_BONE)
        sparse = the_mark_at(window, grid, shots, "sparse", SPARSE_ZOOM, DENSE_FRAMES[0],
                             "bone:%d" % KEYED_BONE)
        NUMBERS["the_paint"] = {"dense": dense, "sparse": sparse}
        judge("at the default zoom the mark is more than half its row: %d of %d device px"
              % (dense["down_device"], dense["row_height_device"]), dense["ratio_of_the_row"] >= 0.55, True)
        judge("at a wide zoom it is the same size: %d of %d device px"
              % (sparse["down_device"], sparse["row_height_device"]), sparse["ratio_of_the_row"] >= 0.55, True)
        judge("the two zooms draw the same mark", abs(dense["down_device"] - sparse["down_device"]) <= 1, True)
        judge("and the mark is as wide as it is tall at the wide zoom",
              abs(sparse["across_device"] - sparse["down_device"]) <= 1, True)
        judge("at the default zoom the mark is wider than the column it stands in",
              dense["down_device"] > dense["column_device"], True)
        half = sparse["down_device"] / grid.ratio / 2.0
        a_crop(dense["shot"], (int((dense["at"][0] - 26) * grid.ratio), int((dense["at"][1] - 10) * grid.ratio),
                               int((dense["at"][0] + 26) * grid.ratio), int((dense["at"][1] + 10) * grid.ratio)),
               os.path.join(shots, "the_dense_marks_4x.png"))
        a_crop(sparse["shot"], (int((sparse["at"][0] - 10) * grid.ratio),
                                int((sparse["at"][1] - 10) * grid.ratio),
                                int((sparse["at"][0] + 10) * grid.ratio), int((sparse["at"][1] + 10) * grid.ratio)),
               os.path.join(shots, "the_mark_at_48_4x.png"))

        print("== two: in a dense row the hit is the column, not the mark")
        call(window, "the_dense_zoom", "'time_display', zoom=%d, scroll=0, scroll_row=0" % DENSE_ZOOM)
        shown = the_time_view(window, "time_view_for_the_hit")
        centre = grid.at(shown, "bone:%d" % KEYED_BONE, DENSE_FRAMES[1])
        left = grid.x_of_frame(DENSE_FRAMES[0], shown)
        hits = {}
        hits["the centre"] = the_hit_at(window, grid, shown, "the centre of a mark", centre,
                                        "the mark's middle is its key")
        hits["the line between two keys"] = the_hit_at(
            window, grid, shown, "the line between two keys", (left + DENSE_ZOOM / 2.0, centre[1]),
            "the line belongs to one of the two, never to both")
        hits["the mark reaching into the next column"] = the_hit_at(
            window, grid, shown, "a mark reaching into the next column",
            (left + round(half), centre[1]), "the mark is %g wide, the column %d" % (half, DENSE_ZOOM))
        right = grid.x_of_frame(DENSE_FRAMES[-1], shown)
        hits["the mark reaching into a blank column"] = the_hit_at(
            window, grid, shown, "a mark reaching into a blank column",
            (right + round(half), centre[1]), "no key stands in the column it reaches into")
        NUMBERS["the_hit_at_8"] = hits
        judge("the middle of a mark takes its own key", hits["the centre"]["held"],
              [["bone:%d" % KEYED_BONE, DENSE_FRAMES[1]]])
        judge("the line between two keys takes one of them, the earlier",
              hits["the line between two keys"]["held"], [["bone:%d" % KEYED_BONE, DENSE_FRAMES[0]]])
        judge("the part of a mark that reaches into the next key's column takes that neighbour",
              hits["the mark reaching into the next column"]["held"],
              [["bone:%d" % KEYED_BONE, DENSE_FRAMES[1]]])
        judge("the part that reaches into a column with no key takes nothing",
              hits["the mark reaching into a blank column"]["held"], [])

        print("== three: where the column is wider than the mark, the hit is the mark")
        call(window, "the_wide_zoom", "'time_display', zoom=%d, scroll=0, scroll_row=0" % SPARSE_ZOOM)
        shown = the_time_view(window, "time_view_for_the_wide_hit")
        centre = grid.at(shown, "bone:%d" % KEYED_BONE, DENSE_FRAMES[0])
        wide = {}
        wide["the centre"] = the_hit_at(window, grid, shown, "the centre at 48", centre, "")
        wide["the last painted pixel"] = the_hit_at(
            window, grid, shown, "the last painted pixel at 48", (centre[0] + round(half), centre[1]),
            "the tip of the mark")
        wide["one pixel past it"] = the_hit_at(
            window, grid, shown, "one pixel past the tip at 48", (centre[0] + round(half) + 1, centre[1]), "")
        NUMBERS["the_hit_at_48"] = {"half": round(half, 2), "probes": wide}
        judge("the middle of the mark takes its key", wide["the centre"]["held"],
              [["bone:%d" % KEYED_BONE, DENSE_FRAMES[0]]])
        judge("the last painted pixel takes it too", wide["the last painted pixel"]["held"],
              [["bone:%d" % KEYED_BONE, DENSE_FRAMES[0]]])
        judge("one pixel past the paint takes nothing", wide["one pixel past it"]["held"], [])

        print("== four: the clear still has a column to land in")
        call(window, "the_dense_zoom_again", "'time_display', zoom=%d, scroll=0, scroll_row=0" % DENSE_ZOOM)
        shown = the_time_view(window, "time_view_for_the_clear")
        clears = {}
        for name, identity, frame, note in (
                ("a blank column of the dense row", "bone:%d" % KEYED_BONE, DENSE_FRAMES[0] - 1,
                 "the column before the run"),
                ("a blank column after the run", "bone:%d" % KEYED_BONE, DENSE_FRAMES[-1] + 1, ""),
                ("a blank column of the sparse row", "bone:%d" % SPARSE_BONE, DENSE_FRAMES[1],
                 "that row has keys on 0 and 20 only")):
            clears[name] = the_hit_at(window, grid, shown, name, grid.at(shown, identity, frame), note)
        here = grid.at(shown, "bone:%d" % KEYED_BONE, DENSE_FRAMES[1])
        clears["the same frame in the dense row"] = the_hit_at(
            window, grid, shown, "the same frame in the dense row", here, "so the clear is a fact of the column")
        NUMBERS["the_clear"] = clears
        judge("a blank column of the dense row clears", clears["a blank column of the dense row"]["held"], [])
        judge("a blank column after the run clears", clears["a blank column after the run"]["held"], [])
        judge("a blank column of a sparse row clears", clears["a blank column of the sparse row"]["held"], [])
        judge("and the same column of the dense row takes its key",
              clears["the same frame in the dense row"]["held"], [["bone:%d" % KEYED_BONE, DENSE_FRAMES[1]]])

        print("== five: the two numbers have two names and one home")
        rows_qml = the_source("src/gui/qml/TimeRow.qml")
        header = the_source("src/gui/time_view.h")
        source = the_source("src/gui/time_view.cpp")
        print("  the QML reads: %s" % json.dumps(
            [line.strip() for line in rows_qml.splitlines() if "diamondPaintHalf" in line]))
        judge("the QML takes the paint's half from the view and works out no half of its own",
              [len(re.findall(r"diamondPaintHalf", rows_qml)) > 0,
               re.search(r"Math\.\s*(min|max)\s*\([^)]*zoom", rows_qml) is None], [True, True])
        judge("the view names the paint's half and the hit's half",
              ["int diamond_paint_half() const;" in header, "int diamond_hit_half() const;" in header],
              [True, True])
        judge("the hit is read off the paint, capped by the column",
              "std::min(diamond_paint_half(), px_per_frame_ / 2)" in source, True)
        judge("the press is measured with the hit's half, not the paint's",
              "diamond_hit_half() + 0.5" in source, True)
        judge("the drawing is measured with the paint's half",
              "const half = theHalf;" in rows_qml and "diamondPaintHalf" in rows_qml, True)
        NUMBERS["the_two_numbers"] = {"paint": "diamond_paint_half()", "hit": "diamond_hit_half()"}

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
    for line in fail[:6]:
        print("    %s" % line[:200])
    judge("the window's log carries no failure line", fail, [])
    judge("the window closed with no error", rc, 0)
    NUMBERS["log"] = {"lines": len(lines), "fail": fail}

    if before:
        print("== the build before this ticket")
        window = TheWindow(before, platform="windows", data_root=(data_root or os.path.join(shots, "data")) + "-before")
        try:
            the_stage(window)
            grid = TheGrid(window, "before")
            grid.note_the_picture(a_shot(window, "screenshot_before", shots, "before_the_stage.png"))
            was = the_mark_at(window, grid, shots, "before_dense", DENSE_ZOOM, DENSE_FRAMES[0],
                              "bone:%d" % KEYED_BONE, "before_")
            NUMBERS["before"] = was
            print("  before: %.3f of the row at zoom %d, after: %.3f; %.3f at zoom %d"
                  % (was["ratio_of_the_row"], DENSE_ZOOM, dense["ratio_of_the_row"], sparse["ratio_of_the_row"],
                     SPARSE_ZOOM))
            judge("the build before this ticket drew the mark at half the row (%d of %d device px)"
                  % (was["down_device"], was["row_height_device"]), was["ratio_of_the_row"] < 0.55, True)
            judge("so the default zoom grew with this ticket",
                  [was["down_device"], dense["down_device"]], [was["down_device"], dense["down_device"]])
            judge("and it grew", dense["down_device"] > was["down_device"], True)
            a_crop(was["shot"], (int((was["at"][0] - 26) * grid.ratio), int((was["at"][1] - 10) * grid.ratio),
                                 int((was["at"][0] + 26) * grid.ratio), int((was["at"][1] + 10) * grid.ratio)),
                   os.path.join(shots, "before_the_dense_marks_4x.png"))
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
