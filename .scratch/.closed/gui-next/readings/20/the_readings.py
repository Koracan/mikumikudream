"""Ticket 20's readings in one real window: the arrows you can see, and the row that stands on one line.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself (2560x1600 device pixels for a
1280x800 window).

  1. the structure view's fold mark: its ink box in device pixels, its colour in both states, and the width of the
     row band whose press really folds it (walked pixel by pixel, not read off the QML);
  2. the properties view's two notch keys: the same ink box and colour, the box of the item the pointer lands on,
     and one click moving the number one notch;
  3. the time view's one row: the vertical centre of the play key, the frame box, the two readings and the three
     filter keys, all on one line within a device pixel.

Run it from the repository root:

    python .scratch/gui-next/readings/20/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/20

The third word names the run (default 'after') and the fourth the logical x the row names start at (default 17);
the run before this ticket is read with 9.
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


def call(window, name, expression):
    answer = window.call(expression)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want, ok):
    CHECKS.append({"what": what, "got": got, "want": want, "ok": bool(ok)})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got, ensure_ascii=False)))


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


def pointer(window, name, at, phase):
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'" % (at[0], at[1], phase))


def the_item(answer):
    return (answer.get("data") or {}).get("item")


def find_an_item(window, name, ats):
    for at in ats:
        answer = pointer(window, name + "_probe", at, "move")
        if the_item(answer) == name:
            return at
    return None


def the_span_of_an_item(window, name, seed, axis):
    """The first and last pixel of a row or a column whose move answers with the item."""
    found = []
    for step in range(0, 40):
        points = ((seed[0], seed[1] - step), (seed[0], seed[1] + step)) if axis == "y" else \
                 ((seed[0] - step, seed[1]), (seed[0] + step, seed[1]))
        for point in points:
            answer = pointer(window, name + "_edge", point, "move")
            if the_item(answer) == name:
                found.append(point)
    if not found:
        return None
    xs = [one[0] for one in found]
    ys = [one[1] for one in found]
    return (min(xs), min(ys), max(xs), max(ys))


def an_ink_box(picture, x0, x1, y0, y1, threshold=20):
    """The ink in a crop: its bounding box, its background and the colour furthest from it."""
    import numpy as np
    from PIL import Image
    im = np.array(Image.open(picture).convert("RGB")).astype(int)
    band = im[y0:y1, x0:x1]
    flat = band.reshape(-1, 3)
    colours, counts = np.unique(flat, axis=0, return_counts=True)
    bg = colours[int(np.argmax(counts))]
    distance = np.abs(band - bg).max(axis=2)
    ys, xs = np.nonzero(distance > threshold)
    if len(ys) == 0:
        return {"bg": [int(v) for v in bg], "empty": True}
    pixels = band[ys, xs]
    colours, counts = np.unique(pixels, axis=0, return_counts=True)
    enough = counts >= 6
    if not enough.any():
        enough = counts >= 1
    luma = 0.299 * colours[:, 0] + 0.587 * colours[:, 1] + 0.114 * colours[:, 2]
    brightest = colours[int(np.argmax(luma * enough))]
    darkest = colours[int(np.argmin(luma + (1 - enough) * 1e6))]
    return {"bg": [int(v) for v in bg], "ink": [int(v) for v in brightest],
            "darkest": [int(v) for v in darkest],
            "x0": int(x0 + xs.min()), "x1": int(x0 + xs.max()),
            "y0": int(y0 + ys.min()), "y1": int(y0 + ys.max()),
            "width": int(xs.max() - xs.min() + 1), "height": int(ys.max() - ys.min() + 1),
            "center_x": float(x0 + (xs.min() + xs.max()) / 2.0),
            "center_y": float(y0 + (ys.min() + ys.max()) / 2.0)}


def a_crop(picture, box, out, scale=2):
    from PIL import Image
    im = Image.open(picture).convert("RGB")
    shot = im.crop((int(box[0]), int(box[1]), int(box[2]), int(box[3])))
    shot = shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST)
    shot.save(out)
    return out


def the_label_groups(picture, x0, x1, y0, y1):
    """The runs of ink columns between two known items, with runs a word apart joined and labels left apart."""
    import numpy as np
    from PIL import Image
    im = np.array(Image.open(picture).convert("RGB")).astype(int)
    band = im[y0:y1, x0:x1]
    luma = 0.299 * band[:, :, 0] + 0.587 * band[:, :, 1] + 0.114 * band[:, :, 2]
    columns = (luma > 80).sum(axis=0)
    runs = []
    inside = False
    for at, count in enumerate(columns):
        if count > 0 and not inside:
            start = at
            inside = True
        if count == 0 and inside:
            runs.append([x0 + start, x0 + at])
            inside = False
    if inside:
        runs.append([x0 + start, x0 + len(columns)])
    joined = []
    for one in runs:
        if joined and one[0] - joined[-1][1] < 13:
            joined[-1][1] = one[1]
        else:
            joined.append(list(one))
    return joined


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    label = argv[2] if len(argv) > 2 else "after"
    name_x = int(argv[3]) if len(argv) > 3 else 17
    os.makedirs(shots, exist_ok=True)
    numbers = {"label": label}
    window = TheWindow(exe, platform="windows")
    try:
        print("== the window, one model, one bone, one frame")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=1")
        call(window, "set_frame", "'set_frame', frame=12")

        widgets = call(window, "widgets", "'widgets'")
        body = a_widget(widgets, "mmdm_properties_body")
        tree = a_widget(widgets, "mmdm_structure_tree")
        panel = a_widget(widgets, "mmdm_time_view")
        grid = a_widget(widgets, "mmdm_time_view_grid")
        play = a_widget(widgets, "mmdm_time_view_play")
        frame = a_widget(widgets, "mmdm_time_view_frame")
        print("  tree at %s,%s %sx%s; body at %s,%s %sx%s; grid at %s,%s %sx%s"
              % (tree["x"], tree["y"], tree["width"], tree["height"],
                 body["x"], body["y"], body["width"], body["height"],
                 grid["x"], grid["y"], grid["width"], grid["height"]))
        numbers["geometry"] = {"tree": tree, "body": body, "grid": grid, "play": play, "frame": frame,
                               "panel": panel}

        print("== one: the structure view's fold mark, in both states")
        row_y = tree["y"] + 18 + 9
        expanded_shot = os.path.join(shots, "the_tree_expanded_%s.png" % label)
        call(window, "screenshot_expanded", "'screenshot', path=" + a_quoted(expanded_shot))
        expanded = an_ink_box(expanded_shot, 0, name_x * 2 - 2, (row_y - 9) * 2, (row_y + 9) * 2)
        pointer(window, "fold_press", (3, row_y), "press")
        pointer(window, "fold_release", (3, row_y), "release")
        folded = call(window, "structure_folded", "'structure_view'").get("data", {}).get("folded")
        collapsed_shot = os.path.join(shots, "the_tree_collapsed_%s.png" % label)
        call(window, "screenshot_collapsed", "'screenshot', path=" + a_quoted(collapsed_shot))
        collapsed = an_ink_box(collapsed_shot, 0, name_x * 2 - 2, (row_y - 9) * 2, (row_y + 9) * 2)
        print("  folded by the press: %s" % json.dumps(folded))
        print("  expanded mark: %s" % json.dumps(expanded))
        print("  collapsed mark: %s" % json.dumps(collapsed))
        judge("the press on the cell folded the model row", folded, ["model:0"], folded == ["model:0"])
        judge("the folded mark is a grey, darker than the open one", collapsed.get("ink"),
              "a visible grey below the open mark",
              collapsed.get("ink") is not None and sum(collapsed["ink"]) > sum(collapsed["bg"]) + 90
              and sum(collapsed["ink"]) < sum(expanded.get("ink", [0, 0, 0])))
        judge("the open mark is white", expanded.get("ink"), [255, 255, 255],
              expanded.get("ink") == [255, 255, 255])
        pointer(window, "unfold_press", (3, row_y), "press")
        pointer(window, "unfold_release", (3, row_y), "release")

        print("== two: the width of the row band whose press folds it")
        inside_x = []
        for x in range(0, 32):
            before = call(window, "folded_before_%d" % x, "'structure_view'").get("data", {}).get("folded")
            pointer(window, "scan_press_%d" % x, (x, row_y), "press")
            pointer(window, "scan_release_%d" % x, (x, row_y), "release")
            after = call(window, "folded_after_%d" % x, "'structure_view'").get("data", {}).get("folded")
            if before != after:
                inside_x.append(x)
                pointer(window, "restore_press_%d" % x, (x, row_y), "press")
                pointer(window, "restore_release_%d" % x, (x, row_y), "release")
        hit = [min(inside_x), row_y - 9, max(inside_x) - min(inside_x) + 1, 18] if inside_x else None
        print("  the pixels of the row whose press folded it: %s" % json.dumps(inside_x))
        judge("the fold target of the model row is at least 16 logical pixels wide", hit[-2] if hit else None,
              "at least 16", bool(hit) and hit[2] >= 16 and hit[3] >= 16)
        numbers["structure"] = {
            "row_y_logical": row_y, "fold_by_the_cell": folded,
            "expanded": expanded, "collapsed": collapsed, "hit_logical": hit, "hit_x": inside_x,
            "crop_expanded": a_crop(expanded_shot, (0, (row_y - 9) * 2, 64, (row_y + 9) * 2),
                                    os.path.join(shots, "the_tree_mark_expanded_at_2x_%s.png" % label)),
            "crop_collapsed": a_crop(collapsed_shot, (0, (row_y - 9) * 2, 64, (row_y + 9) * 2),
                                     os.path.join(shots, "the_tree_mark_collapsed_at_2x_%s.png" % label))}
        call(window, "select_bone_again", "'select_bone', index=1")

        print("== three: the two notch keys of the position X cell")
        left = find_an_item(window, "mmdm_prop_px_left",
                            [(body["x"] + 10, y) for y in range(body["y"] + 2,
                                                                body["y"] + body["height"] - 2, 2)])
        right = None
        if left is not None:
            right = find_an_item(window, "mmdm_prop_px_right",
                                 [(x, left[1]) for x in range(body["x"] + 20, body["x"] + body["width"], 2)])
        judge("the door found the left notch key", left is not None, True, left is not None)
        judge("the door found the right notch key", right is not None, True, right is not None)
        if left is None or right is None:
            return 1
        left_x = the_span_of_an_item(window, "mmdm_prop_px_left", left, "x")
        left_y = the_span_of_an_item(window, "mmdm_prop_px_left", left, "y")
        right_x = the_span_of_an_item(window, "mmdm_prop_px_right", right, "x")
        right_y = the_span_of_an_item(window, "mmdm_prop_px_right", right, "y")
        shot = os.path.join(shots, "the_arrows_%s.png" % label)
        call(window, "screenshot_arrows", "'screenshot', path=" + a_quoted(shot))
        left_box = an_ink_box(shot, left_x[0] * 2, (left_x[2] + 1) * 2, left_y[1] * 2, (left_y[3] + 1) * 2)
        right_box = an_ink_box(shot, right_x[0] * 2, (right_x[2] + 1) * 2, right_y[1] * 2,
                               (right_y[3] + 1) * 2)
        print("  the left key stands at %s; its target is x %s, y %s; its mark %s"
              % (left, left_x, left_y, json.dumps(left_box)))
        print("  the right key stands at %s; its target is x %s, y %s; its mark %s"
              % (right, right_x, right_y, json.dumps(right_box)))
        judge("the left key is white", left_box.get("ink"), [255, 255, 255], left_box.get("ink") == [255, 255, 255])
        judge("the right key is white", right_box.get("ink"), [255, 255, 255],
              right_box.get("ink") == [255, 255, 255])
        target = {"left": [left_x[2] - left_x[0] + 1, left_y[3] - left_y[1] + 1],
                  "right": [right_x[2] - right_x[0] + 1, right_y[3] - right_y[1] + 1]}
        judge("both notch keys take a press over at least 16x16 logical pixels", target,
              "at least 16 wide and 16 tall", all(one[0] >= 16 and one[1] >= 16 for one in target.values()))
        numbers["properties"] = {
            "target_logical": target, "mark_device": {"left": left_box, "right": right_box},
            "crop": a_crop(shot, (left_x[0] * 2 - 10, left_y[1] * 2 - 10,
                                  (right_x[2] + 1) * 2 + 10, (left_y[3] + 1) * 2 + 10),
                           os.path.join(shots, "the_properties_arrows_at_2x_%s.png" % label))}

        print("== four: one click on the left key is one notch")
        pointer(window, "left_press", left, "press")
        pointer(window, "left_release", left, "release")
        after = call(window, "widgets_after_the_left_click", "'widgets'")
        cell = [one for one in after.get("data", {}).get("properties", {}).get("values", [])
                if one.get("component") == "px"]
        value = cell[0]["value"] if cell else None
        print("  the position X cell after one click on the left key: %s" % json.dumps(cell))
        judge("one click on the left key is one notch", value, -0.01, value == -0.01)
        pointer(window, "right_press", right, "press")
        pointer(window, "right_release", right, "release")
        numbers["one_click"] = {"px": value}

        print("== five: the time view's one row")
        shot_row = os.path.join(shots, "the_time_row_%s.png" % label)
        call(window, "screenshot_row", "'screenshot', path=" + a_quoted(shot_row))
        y0 = play["y"] * 2
        y1 = (play["y"] + play["height"]) * 2
        right_edge = grid["x"] + grid["width"]
        elements = {}
        elements["play"] = an_ink_box(shot_row, play["x"] * 2, (play["x"] + play["width"]) * 2, y0, y1)
        elements["frame"] = an_ink_box(shot_row, frame["x"] * 2, (frame["x"] + frame["width"]) * 2, y0, y1)
        labels = the_label_groups(shot_row, (frame["x"] + frame["width"] + 4) * 2,
                                  (right_edge - 252 - 4) * 2, y0, y1)
        print("  the ink columns of the two readings: %s" % json.dumps(labels))
        if len(labels) >= 2:
            elements["range"] = an_ink_box(shot_row, labels[0][0], labels[0][1], y0, y1)
            elements["time"] = an_ink_box(shot_row, labels[1][0], labels[-1][1], y0, y1)
        for at, name in enumerate(("filter", "filter_with_keys", "filter_all")):
            x0 = right_edge - 252 + at * 86
            elements[name] = an_ink_box(shot_row, x0 * 2, (x0 + 80) * 2, y0, y1)
            elements[name]["box"] = [x0, play["y"], 80, play["height"]]

        #   The item's own box, found with the pointer: a move names the item it stands on, so every box here is the
        #   one the window really lays out, not a guess from the style's padding.
        names = {"play": "mmdm_time_view_play", "frame": "mmdm_time_view_frame",
                 "range": "mmdm_time_view_range", "time": "mmdm_time_view_time",
                 "filter": "mmdm_time_view_filter", "filter_with_keys": "mmdm_time_view_filter_with_keys",
                 "filter_all": "mmdm_time_view_filter_all"}
        seeds = {"play": (play["x"] + 5, play["y"] + play["height"] - 5),
                 "frame": (frame["x"] + 10, frame["y"] + frame["height"] // 2)}
        if len(labels) > 0:
            seeds["range"] = (labels[0][0] // 2 + 3, play["y"] + play["height"] // 2)
        if len(labels) > 1:
            seeds["time"] = (labels[1][0] // 2 + 3, play["y"] + play["height"] // 2)
        for at, name in enumerate(("filter", "filter_with_keys", "filter_all")):
            seeds[name] = (right_edge - 252 + at * 86 + 8, play["y"] + 6)
        for name in names:
            seed = seeds.get(name)
            if seed is None:
                continue
            answer = pointer(window, "row_item_" + name, seed, "move")
            landed = the_item(answer)
            if landed != names[name] and seed[1] - 9 > play["y"]:
                answer = pointer(window, "row_item_" + name + "_again", (seed[0], seed[1] - 9), "move")
                landed = the_item(answer)
            if landed != names[name]:
                print("  the pointer names '%s' at %s, not '%s'" % (landed, seed, names[name]))
                continue
            span_x = the_span_of_an_item(window, names[name], seed, "x")
            span_y = the_span_of_an_item(window, names[name], (seed[0], seed[1]), "y")
            elements[name]["item"] = {"y": span_y[1], "height": span_y[3] - span_y[1] + 1,
                                      "center_y": float(span_y[1] + span_y[3] + 1)}
        centers = {name: elements[name]["item"]["center_y"] for name in elements if "item" in elements[name]}
        spread = max(centers.values()) - min(centers.values()) if len(centers) >= 4 else None
        ink_centers = {name: elements[name]["center_y"] for name in elements if "center_y" in elements[name]}
        for name, one in elements.items():
            print("  %-16s item=%s centre y=%s device, ink=%s at y=%s" % (
                name, json.dumps(one.get("item")), one.get("item", {}).get("center_y"), one.get("ink"),
                one.get("center_y")))
        print("  the items' centres: %s; spread %s device pixel(s)" % (json.dumps(centers), spread))
        print("  the ink boxes' centres: %s" % json.dumps(ink_centers))
        numbers["time_row"] = {"elements": elements, "item_centers": centers, "item_spread": spread,
                               "ink_centers": ink_centers,
                               "crop": a_crop(shot_row, (panel["x"] * 2, (play["y"] - 2) * 2,
                                                         right_edge * 2, (play["y"] + play["height"] + 2) * 2),
                                              os.path.join(shots, "the_time_row_at_2x_%s.png" % label))}
        judge("the row's things stand on one line within one device pixel", [len(centers), spread],
              "seven of them, at most 1", len(centers) == 7 and spread is not None and spread <= 1)
    finally:
        rc = window.close()
    failed = [one for one in CHECKS if not one["ok"]]
    numbers["checks"] = CHECKS
    with open(os.path.join(shots, "the_readings_%s.json" % label), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "numbers": numbers, "calls": READING}, handle, indent=1,
                  ensure_ascii=False)
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"]), one["want"]))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


CHECKS = []

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
