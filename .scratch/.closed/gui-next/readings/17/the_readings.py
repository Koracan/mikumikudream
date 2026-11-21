"""Ticket 17's readings in one real window: the time view's five.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself.

  1. the arrow keys go where the keyboard stands: pressed after a press on a structure row they fold and the frame
     stays, pressed after a press on the time view they step the frame and the folds stay;
  2. the three filter buttons stand against the right edge of the row area;
  3. the playhead is one line: one continuous run of its colour down the column, read off the window's own picture;
  4. a press on the panel's blank space takes the keyboard out of the frame box and the number it holds is confirmed;
  5. the alternate rows are told apart by their grounds.

Run it from the repository root:

    python .scratch/gui-next/readings/17/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/17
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


def the_focus_of_the_window(window, name):
    return call(window, name, "'window'")["data"]["focus"]


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def the_structure(window, name):
    answer = call(window, name, "'structure_view'")["data"]
    return {"rows": answer.get("rows"), "visible_rows": answer.get("visible_rows"), "folded": answer.get("folded")}


def the_edge_of_an_item(window, item, row_y, low, high):
    """The first pixel past the item: every move of the row whose answer names it, then the first that does not."""
    last = None
    for x in range(low, high):
        answer = call(window, item, "'window_pointer', at='%d,%d', phase='move'" % (x, row_y))
        if the_item(answer) == item:
            last = x
        elif last is not None:
            break
    return None if last is None else last + 1


def the_runs_of_a_colour(picture, x_from, x_to, y_from, y_to, colour):
    """How many continuous runs of one colour each column of a band holds, top to bottom."""
    import numpy as np
    from PIL import Image
    im = np.array(Image.open(picture).convert("RGB")).astype(int)
    band = im[y_from:y_to, x_from:x_to]
    match = np.all(np.abs(band - np.array(colour)) <= 6, axis=2)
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


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")
    rc = None
    try:
        print("== the window, one model, one bone, one frame")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=1")
        call(window, "set_frame", "'set_frame', frame=12")

        print("== one: the arrow keys go where the keyboard stands")
        the_row = (100, 109)   # the model row of the structure tree, which holds children
        answer = pointer(window, "tree_press", the_row, "press")
        judge("the press landed on the structure tree", the_item(answer), "mmdm_structure_tree")
        pointer(window, "tree_release", the_row, "release")
        judge("the tree holds the keyboard", the_focus_of_the_window(window, "window_tree"), "mmdm_structure_tree")
        started = the_time_view(window, "time_view_before_the_tree_keys")
        tree_before = the_structure(window, "structure_before_the_tree_keys")
        answer = call(window, "left_in_the_tree", "'window_key', key='left'")
        print("  the press of left: %s" % json.dumps(answer.get("data")))
        after = the_time_view(window, "time_view_after_left_in_the_tree")
        tree_after = the_structure(window, "structure_after_left_in_the_tree")
        print("  frame %s -> %s; structure %s -> %s"
              % (started["frame"], after["frame"], json.dumps(tree_before), json.dumps(tree_after)))
        judge("left in the tree left the frame alone", after["frame"], started["frame"])
        judge("left in the tree folded the row", tree_after["visible_rows"] < tree_before["visible_rows"], True)
        call(window, "right_in_the_tree", "'window_key', key='right'")
        unfolded = the_structure(window, "structure_after_right_in_the_tree")
        frame_after_right = the_time_view(window, "time_view_after_right_in_the_tree")["frame"]
        print("  right in the tree: structure %s, frame %s" % (json.dumps(unfolded), frame_after_right))
        judge("right in the tree unfolded the row", unfolded["visible_rows"], tree_before["visible_rows"])
        judge("right in the tree left the frame alone", frame_after_right, started["frame"])
        arrows = [{"focus": "mmdm_structure_tree", "key": "left",
                   "frame": [started["frame"], after["frame"]],
                   "visible_rows": [tree_before["visible_rows"], tree_after["visible_rows"]]},
                  {"focus": "mmdm_structure_tree", "key": "right",
                   "frame": [after["frame"], frame_after_right],
                   "visible_rows": [tree_after["visible_rows"], unfolded["visible_rows"]]}]

        the_blank_of_the_grid = (300, 700)  # the name column of the grid, under the rows: blank, and no frame column
        answer = pointer(window, "time_view_press", the_blank_of_the_grid, "press")
        judge("the press landed on the time view", the_item(answer), "mmdm_time_view_grid")
        pointer(window, "time_view_release", the_blank_of_the_grid, "release")
        judge("the time view holds the keyboard", the_focus_of_the_window(window, "window_time_view"),
              "mmdm_time_view")
        started = the_time_view(window, "time_view_before_the_time_keys")
        tree_before = the_structure(window, "structure_before_the_time_keys")
        answer = call(window, "left_in_the_time_view", "'window_key', key='left'")
        print("  the press of left: %s" % json.dumps(answer.get("data")))
        after = the_time_view(window, "time_view_after_left_in_the_time_view")
        tree_after = the_structure(window, "structure_after_left_in_the_time_view")
        judge("left in the time view stepped the frame back one", after["frame"], started["frame"] - 1)
        judge("left in the time view moved no fold", tree_after, tree_before)
        call(window, "right_in_the_time_view", "'window_key', key='right'")
        frame_after_right = the_time_view(window, "time_view_after_right_in_the_time_view")["frame"]
        tree_after_right = the_structure(window, "structure_after_right_in_the_time_view")
        judge("right in the time view stepped the frame forward one", frame_after_right, after["frame"] + 1)
        judge("right in the time view moved no fold", tree_after_right, tree_before)
        arrows += [{"focus": "mmdm_time_view", "key": "left",
                    "frame": [started["frame"], after["frame"]],
                    "visible_rows": [tree_before["visible_rows"], tree_after["visible_rows"]]},
                   {"focus": "mmdm_time_view", "key": "right",
                    "frame": [after["frame"], frame_after_right],
                    "visible_rows": [tree_after["visible_rows"], tree_after_right["visible_rows"]]}]
        NUMBERS["arrows"] = arrows
        print("  the four readings: %s" % json.dumps(arrows))

        print("== two: the three filter buttons stand against the right edge of the row area")
        widgets = call(window, "widgets", "'widgets'")
        grid = a_widget(widgets, "mmdm_time_view_grid")
        panel = a_widget(widgets, "mmdm_time_view")
        play = a_widget(widgets, "mmdm_time_view_play")
        print("  the panel at %s,%s is %sx%s; the row area at %s,%s is %sx%s"
              % (panel["x"], panel["y"], panel["width"], panel["height"],
                 grid["x"], grid["y"], grid["width"], grid["height"]))
        controls_y = play["y"] + play["height"] // 2
        edges = {}
        for name, low in (("mmdm_time_view_filter", 700), ("mmdm_time_view_filter_with_keys", 790),
                          ("mmdm_time_view_filter_all", 870)):
            edges[name] = the_edge_of_an_item(window, name, controls_y, low, grid["x"] + grid["width"] + 6)
        print("  the buttons' right edges: %s" % json.dumps(edges))
        the_row_area_right = grid["x"] + grid["width"]
        distance = the_row_area_right - (edges["mmdm_time_view_filter_all"] or 0)
        print("  the row area ends at x=%d, the last button at x=%s: %d pixel(s) apart"
              % (the_row_area_right, edges["mmdm_time_view_filter_all"], distance))
        judge("the last of the three buttons ends at the row area's right edge", distance, 0)
        NUMBERS["filters"] = {"row_area_right": the_row_area_right, "button_right": edges, "distance": distance}
        the_time_view_shot = os.path.join(shots, "the_time_view.png")
        call(window, "screenshot_time_view", "'screenshot', path=" + a_quoted(the_time_view_shot))

        print("== three: the playhead is one line, down the whole column")
        from PIL import Image
        ratio = Image.open(the_time_view_shot).size[0] // call(window, "window_for_the_ratio", "'window'")["data"][
            "width"]
        shown = the_time_view(window, "time_view_for_the_line")
        line_x = shown["line_x"]
        x_from = (grid["x"] + line_x - 3) * ratio
        x_to = (grid["x"] + line_x + 5) * ratio
        y_from = grid["y"] * ratio
        y_to = (grid["y"] + grid["height"]) * ratio
        line_colour = the_pixel(the_time_view_shot, ((grid["x"] + line_x) * ratio + 1,
                                                     (grid["y"] + grid["height"] // 2) * ratio))
        print("  the line stands at x=%d of the row area (device x=%d); its colour is %s"
              % (line_x, (grid["x"] + line_x) * ratio, line_colour))
        columns = the_runs_of_a_colour(the_time_view_shot, x_from, x_to, y_from, y_to, line_colour)
        for x, one in columns.items():
            print("  device x %d: %d run(s) of the line colour, %d of %d pixel(s)"
                  % (x, one["runs"], one["pixels"], one["of"]))
        whole = [one for one in columns.values() if one["pixels"] >= one["of"] - 2]
        judge("a column of the line is drawn from the top of the row area to its bottom", len(whole) > 0, True)
        judge("every such column is one continuous run", sorted({one["runs"] for one in whole}), [1])
        NUMBERS["line"] = {"line_x": line_x, "device_x": (grid["x"] + line_x) * ratio, "colour": line_colour,
                           "columns": columns}
        zoomed = a_crop(the_time_view_shot, (x_from - 60, y_from, x_to + 60, y_to),
                        os.path.join(shots, "the_playhead_at_2x.png"), 2)
        print("  the 2x crop of the line: %s (%s)"
              % (zoomed, Image.open(zoomed).size))

        print("== four: a press on the panel's blank takes the keyboard out of the frame box")
        the_box = a_widget(widgets, "mmdm_time_view_frame")
        box_box = (the_box["x"] * ratio, the_box["y"] * ratio, (the_box["x"] + the_box["width"]) * ratio,
                   (the_box["y"] + the_box["height"]) * ratio)
        call(window, "focus_the_frame_box", "'window_focus', widget='mmdm_time_view_frame'")
        judge("the frame box holds the keyboard", the_focus_of_the_window(window, "window_box"),
              "mmdm_time_view_frame")
        call(window, "type_7", "'window_key', key='7'")
        started = the_time_view(window, "time_view_while_the_box_is_typed_in")
        typed_shot = os.path.join(shots, "the_box_holds_the_typed_number.png")
        call(window, "screenshot_box_typed", "'screenshot', path=" + a_quoted(typed_shot))
        print("  while the box holds '7' the frame still stands on %d" % started["frame"])
        blank = (panel["x"] + panel["width"] - 160, panel["y"] + panel["height"] - 8)
        answer = pointer(window, "blank_press", blank, "press")
        judge("the press landed on the panel's blank space", the_item(answer), "mmdm_time_view")
        pointer(window, "blank_release", blank, "release")
        after_focus = the_focus_of_the_window(window, "window_after_the_blank_press")
        after = the_time_view(window, "time_view_after_the_blank_press")
        confirmed_shot = os.path.join(shots, "the_blank_press_confirmed_the_number.png")
        call(window, "screenshot_box_confirmed", "'screenshot', path=" + a_quoted(confirmed_shot))
        print("  window.focus after the blank press: %s; the frame: %d -> %d"
              % (after_focus, started["frame"], after["frame"]))
        judge("the blank press took the keyboard out of the box", after_focus == "mmdm_time_view_frame", False)
        judge("the number the box held is the frame it landed", after["frame"], 7)
        print("  the box before the blank press: %s"
              % a_crop(typed_shot, box_box, os.path.join(shots, "the_box_before.png"), 2))
        print("  the box after it: %s"
              % a_crop(confirmed_shot, box_box, os.path.join(shots, "the_box_after.png"), 2))
        NUMBERS["blank"] = {"focus_before": "mmdm_time_view_frame", "focus_after": after_focus,
                            "frame_before": started["frame"], "frame_after": after["frame"],
                            "box_before": "7 (typed, the frame still 12)", "box_after": str(after["frame"])}

        print("== five: the alternate rows are told apart by their ground")
        call(window, "time_display_all", "'time_display', filter='all'")
        band_shot = os.path.join(shots, "the_band.png")
        call(window, "screenshot_band", "'screenshot', path=" + a_quoted(band_shot))
        row_height = 16
        ruler = 14
        column = (grid["x"] + 168 + 520) * ratio
        grounds = []
        for at in range(2):
            middle = (grid["y"] + ruler + at * row_height + row_height // 2) * ratio
            grounds.append(the_pixel(band_shot, (column, middle)))
        difference = [abs(a - b) for a, b in zip(grounds[0], grounds[1])]
        print("  row 0 and row 1 of the row area: %s and %s; the difference %s"
              % (grounds[0], grounds[1], difference))
        judge("the alternate grounds differ by more than a rounding step on every channel", min(difference) > 4, True)
        NUMBERS["band"] = {"row_even": grounds[0], "row_odd": grounds[1], "difference": difference}
        a_crop(band_shot, (grid["x"] * ratio, grid["y"] * ratio,
                           (grid["x"] + grid["width"]) * ratio, (grid["y"] + 4 * row_height + ruler) * ratio),
               os.path.join(shots, "the_band_rows.png"))
        call(window, "time_display_selected", "'time_display', filter='selected'")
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
