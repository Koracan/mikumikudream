"""Ticket 22's readings in one real window: the key over the playhead and the key that is selected.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself.

  1. a key that stands on the playhead is drawn whole: the key colour runs unbroken through the column the line
     stands on, and the diamond holds as many pixels there as the same row's key does away from the line;
  2. the playhead is still one line: ticket 17's scan of its own state, and, with a key on it, one run of the line
     or the key laid over it from the top of the row area to its bottom;
  3. the selected key's diamond is the measured red, every other key keeps the link colour, and a row that names a
     group selects no key at all;
  4. the selected key is the session's cell, not a copy the scene keeps: a click on another row and a click on
     another frame move it, and the red follows; a key is not a frame, so neither click moves the playhead.

Run it from the repository root:

    python .scratch/gui-next/readings/22/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/22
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

#   The grid's own numbers: the label column, the ruler, one row. The diamond is the row canvas's own shape at the
#   zoom this run stands on, half = max(2, min(4, zoom / 2)).
LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16

#   The two colours a key is drawn in: the palette's link role for a key that is not selected, and the measured red
#   the ticket names for the one that is.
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


def pointer(window, name, at, phase):
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'" % (at[0], at[1], phase))


def the_item(answer):
    return (answer.get("data") or {}).get("item")


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def the_pixels(picture):
    import numpy as np
    from PIL import Image
    return np.array(Image.open(picture).convert("RGB")).astype(int)


def the_pixel(picture, at):
    from PIL import Image
    return list(Image.open(picture).convert("RGB").getpixel((int(at[0]), int(at[1]))))


def the_runs_of_a_colour(picture, x_from, x_to, y_from, y_to, colours):
    """How many continuous runs of these colours each column of a band holds, top to bottom."""
    import numpy as np
    im = the_pixels(picture)
    band = im[y_from:y_to, x_from:x_to]
    match = np.zeros(band.shape[:2], dtype=bool)
    for colour in colours:
        match |= np.all(np.abs(band - np.array(colour)) <= 6, axis=2)
    out = {}
    for at in range(match.shape[1]):
        column = match[:, at]
        runs = 0
        inside = False
        for value in column:
            if value and not inside:
                runs += 1
            inside = bool(value)
        out[x_from + at] = {"runs": runs, "pixels": int(column.sum()), "of": y_to - y_from}
    return out


def the_other_colour_inside(picture, x, y_from, y_to, colour, other):
    """How many pixels of another colour lie between the first and the last pixel of one colour down a column."""
    im = the_pixels(picture)
    column = im[y_from:y_to, x]
    mine = [at for at in range(column.shape[0])
            if all(abs(a - b) <= 6 for a, b in zip(column[at], colour))]
    theirs = [at for at in range(column.shape[0])
              if all(abs(a - b) <= 6 for a, b in zip(column[at], other))]
    if not mine:
        return None
    return sum(1 for at in theirs if mine[0] < at < mine[-1])


def the_count_inside(picture, box, colour):
    """How many pixels of one colour stand inside a box of the picture."""
    import numpy as np
    im = the_pixels(picture)
    band = im[box[1]:box[3], box[0]:box[2]]
    return int(np.all(np.abs(band - np.array(colour)) <= 6, axis=2).sum())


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

    def diamond_box(self, centre):
        """The square the diamond stands in, in device pixels."""
        r = self.ratio
        h = self.half
        return ((centre[0] - h) * r, (centre[1] - h) * r, (centre[0] + h) * r, (centre[1] + h) * r)

    def the_column(self, centre, columns=2):
        """The device columns the line covers, starting at the diamond's own centre."""
        return (centre[0] * self.ratio, (centre[0] + columns) * self.ratio)

    def the_row_band(self, centre):
        return ((centre[1] - self.half) * self.ratio, (centre[1] + self.half) * self.ratio)


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")
    rc = None
    try:
        print("== the window: one model with two keyed bones, one motion, the rows that hold keys")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=7")
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_20", "'set_frame', frame=20")
        grid = TheGrid(window)
        shot = os.path.join(shots, "the_keys_before_any_selection.png")
        call(window, "screenshot_keys_before", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot)
        shown = the_time_view(window, "time_view_before_any_selection")
        grid.note_the_zoom(shown)
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        print("  zoom %d, scroll %d, line_x %d, frame %d" % (shown["zoom"], shown["scroll"], shown["line_x"],
                                                            shown["frame"]))
        judge("the playhead stands on 20", shown["frame"], 20)
        judge("the line stands on the keyed bones' frame", (shown["line_x"] - LABEL_WIDTH) // shown["zoom"],
              shown["frame"])
        judge("no key is selected to begin with", shown.get("selected_key_present"), False)
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "ratio": grid.ratio,
                   "zoom": shown["zoom"], "scroll": shown["scroll"], "line_x": shown["line_x"],
                   "drawn": shown["drawn"]}

        print("== one: the diamond the playhead runs through is whole")
        on_the_line = (grid.x_of_frame(20, shown), grid.y_of_row(grid.row_of(shown, "bone:7")))
        away = (grid.x_of_frame(0, shown), grid.y_of_row(grid.row_of(shown, "bone:7")))
        column_x = grid.the_column(on_the_line)
        rows_y = grid.the_row_band(on_the_line)
        runs = the_runs_of_a_colour(shot, column_x[0], column_x[1], rows_y[0], rows_y[1], [LINK])
        print("  the key colour down the line's own column through the keyed row: %s" % json.dumps(runs))
        judge("the key colour runs unbroken through the column the line stands on",
              sorted({one["runs"] for one in runs.values()}), [1])
        on_count = the_count_inside(shot, grid.diamond_box(on_the_line), LINK)
        away_count = the_count_inside(shot, grid.diamond_box(away), LINK)
        line_colour = the_pixel(shot, (column_x[0] + 1, (grid.box["y"] + grid.box["height"] // 2) * grid.ratio))
        inside = the_other_colour_inside(shot, column_x[0], rows_y[0], rows_y[1], LINK, line_colour)
        print("  the diamond on the line holds %d pixel(s) of the key colour, the same row's key at frame 0 holds %d;"
              " %s pixel(s) of the line inside the diamond's own run" % (on_count, away_count, inside))
        judge("a key on the playhead holds as many pixels of its own colour as the same row's key away from it",
              on_count, away_count)
        judge("the line stands nowhere inside the diamond", inside, 0)
        numbers["key_on_the_line"] = {"column": list(column_x), "rows": list(rows_y), "runs": runs,
                                      "pixels_on_the_line": on_count, "pixels_away_from_it": away_count,
                                      "line_pixels_inside_the_diamond": inside}
        a_crop(shot, ((on_the_line[0] - 40) * grid.ratio, (grid.box["y"] + RULER_HEIGHT) * grid.ratio,
                      (on_the_line[0] + 40) * grid.ratio,
                      (grid.box["y"] + RULER_HEIGHT + 4 * ROW_HEIGHT) * grid.ratio),
               os.path.join(shots, "the_key_on_the_playhead_at_2x.png"), 2)
        a_crop(shot, grid.diamond_box(on_the_line), os.path.join(shots, "the_key_on_the_playhead_at_4x.png"), 4)

        print("== two: the playhead is still one line")
        rows_holding_a_key = []
        the_kind_of = {}
        row_model = call(window, "row_model", "'row_model'")["data"]["rows"]
        for identity in shown["drawn"]:
            for one in row_model:
                if one["identity"] == identity and shown["frame"] in one["key_frames"]:
                    rows_holding_a_key.append(identity)
                    the_kind_of[identity] = one.get("kind")
        call(window, "frame_12", "'set_frame', frame=12")
        alone_shot = os.path.join(shots, "the_line_alone.png")
        call(window, "screenshot_line_alone", "'screenshot', path=" + a_quoted(alone_shot))
        bare = the_time_view(window, "time_view_at_frame_12")
        line_x = bare["line_x"]
        line_colour = the_pixel(alone_shot, ((grid.box["x"] + line_x) * grid.ratio + 1,
                                             (grid.box["y"] + grid.box["height"] // 2) * grid.ratio))
        x_from = (grid.box["x"] + line_x - 3) * grid.ratio
        x_to = (grid.box["x"] + line_x + 5) * grid.ratio
        y_from = grid.box["y"] * grid.ratio
        y_to = (grid.box["y"] + grid.box["height"]) * grid.ratio
        alone = the_runs_of_a_colour(alone_shot, x_from, x_to, y_from, y_to, [line_colour])
        whole = [one for one in alone.values() if one["pixels"] >= one["of"] - 2]
        print("  at frame 12 no key stands on the line; its colour is %s and down the whole row area: %s"
              % (line_colour, json.dumps({x: one for x, one in alone.items() if one["pixels"]})))
        judge("a column of the line is drawn from the top of the row area to its bottom", len(whole) > 0, True)
        judge("every such column is one continuous run", sorted({one["runs"] for one in whole}), [1])
        x_from_20 = (grid.box["x"] + shown["line_x"] - 3) * grid.ratio
        x_to_20 = (grid.box["x"] + shown["line_x"] + 5) * grid.ratio
        with_keys = the_runs_of_a_colour(shot, x_from_20, x_to_20, y_from, y_to, [line_colour])
        print("  at frame 20 four key(s) stand on it (%s); the line's own colour then holds %s"
              % (rows_holding_a_key, json.dumps({x: one for x, one in with_keys.items() if one["pixels"]})))
        #   A solid key hides the line for its whole height; an aggregate row's mark is hollow, so the line still
        #   runs through its inside and is interrupted only where the outline crosses the column twice.
        solid_rows = [one for one in rows_holding_a_key if the_kind_of.get(one) not in ("model", "group")]
        hollow_rows = [one for one in rows_holding_a_key if the_kind_of.get(one) in ("model", "group")]
        expected_runs = 1 + len(solid_rows) + 2 * len(hollow_rows)
        line_column = (grid.box["x"] + shown["line_x"]) * grid.ratio + 1
        through = {one: the_pixel(shot, (line_column, grid.y_of_row(grid.row_of(shown, one)) * grid.ratio))
                   for one in rows_holding_a_key}
        print("  solid rows %s hide the line, hollow rows %s let it through: %s; expected %d run(s)"
              % (solid_rows, hollow_rows, json.dumps(through), expected_runs))
        judge("the line is hidden by each solid key and shows through each hollow mark",
              [through[one] == line_colour for one in hollow_rows] + [through[one] != line_colour
                                                                      for one in solid_rows],
              [True] * len(rows_holding_a_key))
        judge("with keys on it, the line is broken by each solid key and by both vertices of each hollow mark",
              sorted({one["runs"] for one in with_keys.values() if one["pixels"]}), [expected_runs])
        numbers["line"] = {"line_x_at_12": line_x, "colour": line_colour, "alone": alone,
                           "keys_on_the_line_at_20": rows_holding_a_key, "solid_rows": solid_rows,
                           "hollow_rows": hollow_rows, "expected_runs": expected_runs,
                           "line_at_each_row_centre": through, "with_keys": with_keys}
        a_crop(alone_shot, (x_from - 30, y_from, x_to + 30, y_to),
               os.path.join(shots, "the_line_through_the_rows_at_2x.png"), 2)
        call(window, "frame_20_again", "'set_frame', frame=20")

        print("== three: the selected key is the measured red, and the others are not")
        answer = pointer(window, "press_the_key_of_bone_7", on_the_line, "press")
        judge("the press landed on the grid", the_item(answer), "mmdm_time_view_grid")
        pointer(window, "release_the_key_of_bone_7", on_the_line, "release")
        shot = os.path.join(shots, "the_selected_key.png")
        call(window, "screenshot_selected_key", "'screenshot', path=" + a_quoted(shot))
        shown = the_time_view(window, "time_view_with_a_selected_key")
        print("  the time view answers: present %s, row %s, frame %s"
              % (shown.get("selected_key_present"), a_quoted(shown.get("selected_key_row")),
                 shown.get("selected_key_frame")))
        judge("the key the pointer pressed is the one the session holds",
              [shown.get("selected_key_present"), shown.get("selected_key_row"), shown.get("selected_key_frame")],
              [True, "bone:7", 20])
        selected_centre = (grid.x_of_frame(20, shown), grid.y_of_row(grid.row_of(shown, "bone:7")))
        other_centre = (grid.x_of_frame(20, shown), grid.y_of_row(grid.row_of(shown, "bone:8")))
        selected = the_pixel(shot, (selected_centre[0] * grid.ratio, (selected_centre[1] - 1) * grid.ratio))
        other = the_pixel(shot, (other_centre[0] * grid.ratio, (other_centre[1] - 1) * grid.ratio))
        print("  the selected diamond is %s; the key of the row under it is %s" % (selected, other))
        judge("the selected key's diamond is the measured red, within a rounding step on every channel",
              [abs(a - b) <= 1 for a, b in zip(selected, SELECTED)], [True, True, True])
        judge("a key that is not selected keeps the link colour", other, LINK)
        numbers["colour"] = {"selected": selected, "unselected": other}
        for name, centre in (("the_selected_key", selected_centre), ("the_unselected_key", other_centre)):
            around = ((centre[0] - 16) * grid.ratio, (centre[1] - 16) * grid.ratio,
                      (centre[0] + 16) * grid.ratio, (centre[1] + 16) * grid.ratio)
            a_crop(shot, around, os.path.join(shots, name + "_at_2x.png"), 2)
            a_crop(shot, grid.diamond_box(centre), os.path.join(shots, name + "_at_4x.png"), 4)

        print("== four: the selected key is the session's cell, and it moves with it")
        moves = []
        started = shown
        answer = pointer(window, "press_the_key_of_bone_8", other_centre, "press")
        pointer(window, "release_the_key_of_bone_8", other_centre, "release")
        call(window, "screenshot_another_row", "'screenshot', path=" + a_quoted(shot))
        after = the_time_view(window, "time_view_on_another_row")
        moves.append({"press": "bone:8 at frame 20 (another row)",
                      "before": [started.get("selected_key_row"), started.get("selected_key_frame")],
                      "after": [after.get("selected_key_row"), after.get("selected_key_frame")],
                      "frame": after["frame"],
                      "red": the_pixel(shot, (other_centre[0] * grid.ratio, (other_centre[1] - 1) * grid.ratio)),
                      "red_before": the_pixel(shot, (selected_centre[0] * grid.ratio,
                                                     (selected_centre[1] - 1) * grid.ratio))})
        judge("a press on another row's key moves the selection to it",
              [after.get("selected_key_row"), after.get("selected_key_frame")], ["bone:8", 20])
        judge("the red follows: the row just pressed is red, the one it left is not",
              [moves[-1]["red"] == SELECTED, moves[-1]["red_before"] != SELECTED], [True, True])

        started = after
        frame_zero = (grid.x_of_frame(0, shown), grid.y_of_row(grid.row_of(shown, "bone:8")))
        answer = pointer(window, "press_the_key_of_bone_8_at_frame_0", frame_zero, "press")
        pointer(window, "release_the_key_of_bone_8_at_frame_0", frame_zero, "release")
        call(window, "screenshot_another_frame", "'screenshot', path=" + a_quoted(shot))
        after = the_time_view(window, "time_view_on_another_frame")
        moves.append({"press": "bone:8 at frame 0 (another frame)",
                      "before": [started.get("selected_key_row"), started.get("selected_key_frame")],
                      "after": [after.get("selected_key_row"), after.get("selected_key_frame")],
                      "frame": after["frame"],
                      "red": the_pixel(shot, (frame_zero[0] * grid.ratio, (frame_zero[1] - 1) * grid.ratio)),
                      "red_before": the_pixel(shot, (other_centre[0] * grid.ratio,
                                                     (other_centre[1] - 1) * grid.ratio))})
        judge("a press on another frame's key moves the selection to it",
              [after.get("selected_key_row"), after.get("selected_key_frame")], ["bone:8", 0])
        judge("the playhead stayed where it stood", after["frame"], started["frame"])
        judge("the red follows: the key just pressed is red, the one it left is not",
              [moves[-1]["red"] == SELECTED, moves[-1]["red_before"] != SELECTED], [True, True])

        print("== five: a diamond that speaks for a whole row of keys selects no key")
        started = after
        aggregate = (grid.x_of_frame(20, shown), grid.y_of_row(grid.row_of(shown, "model:0")))
        answer = pointer(window, "the_model_rows_diamond_press", aggregate, "press")
        pointer(window, "the_model_rows_diamond_release", aggregate, "release")
        call(window, "screenshot_aggregate", "'screenshot', path=" + a_quoted(shot))
        after = the_time_view(window, "time_view_after_the_model_rows_diamond")
        moves.append({"press": "a pointer press on model:0 at frame 20 (a diamond that folds a whole model)",
                      "before": [started.get("selected_key_row"), started.get("selected_key_frame")],
                      "after": [after.get("selected_key_present"), after.get("selected_key_row"),
                                after.get("selected_key_frame")],
                      "frame": after["frame"],
                      "red": the_pixel(shot, (aggregate[0] * grid.ratio, (aggregate[1] - 1) * grid.ratio)),
                      "red_before": the_pixel(shot, (frame_zero[0] * grid.ratio, (frame_zero[1] - 1) * grid.ratio))})
        print("  the three moves: %s" % json.dumps(moves))
        judge("the press landed on the time view's grid", the_item(answer), "mmdm_time_view_grid")
        judge("it holds no key: a hollow diamond leaves the set and the anchor it extends from empty",
              [after.get("selected_key_present"), after.get("selected_key_row"), after.get("selected_key_frame")],
              [False, "", -1])
        judge("nothing is red afterwards, and the key it left is red no longer",
              [moves[-1]["red"] != SELECTED, moves[-1]["red_before"] != SELECTED], [True, True])
        NUMBERS["moves"] = moves
        NUMBERS.update(numbers)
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
