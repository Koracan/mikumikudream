"""Ticket 19's readings in one real window: the left inset the panel's content stands on.

One window, one model, one bone, one frame. Every step is an operator call through the control port, every picture is
the window's own screenshot, and the one input that is not a call is the pointer door (window_pointer, move only),
which answers the item a point lands on.

  1. the structure view: the header's own left edge, a first-level row's name and a second-level row's name, and the
     kind column's header against the kind column's rows. The two levels are judged against each other as well: the
     step between them is the tree's indentation, and it is the same step the build before this ticket had;
  2. the properties panel: the panel's own left edge, its title, its summary lines, its pose line, a cell's label, the
     cell's arrow and the cell's field.

The same script is run against the window built before this ticket and against the one built after it: the numbers
below are the two runs, and the checks the run before cannot pass are the three arrows the ticket names.

A glyph's first ink is not its text origin: 类 and 相 carry their own half-device-pixel bearing, so a band read off
the picture is judged with one device pixel of slack. A band the pointer door answers is judged exactly.

Run it from the repository root:

    python .scratch/gui-next/readings/19/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/19
    python .scratch/gui-next/readings/19/the_readings.py .dsh/wt/19-before/build/mmdm_gui.exe \
        .scratch/gui-next/readings/19/before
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

#   The inset this ticket puts the two panels' content on: one number for the whole window (MainWindow::kPanelInset),
#   which a script cannot ask the scene for, so the reading states it here.
THE_INSET = 8
THE_ARROW = 18
THE_GAP = 2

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


def judge_within(what, got, want, slack):
    ok = got is not None and abs(got - want) <= slack
    CHECKS.append({"what": what, "got": got, "want": want, "slack": slack, "ok": ok})
    print("  [%s] %s: %s (wanted %s +-%s)" % ("OK" if ok else "FAIL", what, got, want, slack))
    return ok


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


def the_pixels(path):
    import numpy as np
    from PIL import Image

    return np.array(Image.open(path).convert("RGB")).astype(int)


def the_ink_of(band):
    """Which pixels of the band are text: brighter than the band's own ground by more than a hairline's worth.

    The ground is the colour the band is mostly made of, so the panel's background is read from the picture instead of
    being assumed; a selection fill is not text and stays below the threshold.
    """
    import numpy as np

    colours, counts = np.unique(band.reshape(-1, 3), axis=0, return_counts=True)
    ground = colours[int(np.argmax(counts))]
    luma = 0.299 * band[:, :, 0] + 0.587 * band[:, :, 1] + 0.114 * band[:, :, 2]
    ground_luma = 0.299 * float(ground[0]) + 0.587 * float(ground[1]) + 0.114 * float(ground[2])
    return luma > ground_luma + 60


def the_first_ink(picture, box):
    """The first device column of a device box that holds a text pixel, or None."""
    x0, y0, x1, y1 = [int(round(value)) for value in box]
    columns = the_ink_of(the_pixels(picture)[y0:y1, x0:x1]).sum(axis=0)
    for at in range(len(columns)):
        if columns[at] > 0:
            return x0 + at
    return None


def the_first_ink_of(picture, box, ratio):
    """The first device column of a logical box that holds a text pixel, or None."""
    return the_first_ink(picture, [value * ratio for value in box])


def the_lines_of_ink(picture, box, ratio):
    """The device rows the logical box holds text on, as (top, bottom) bands, top to bottom."""
    x0, y0, x1, y1 = [value * ratio for value in box]
    rows = the_ink_of(the_pixels(picture)[int(y0):int(y1), int(x0):int(x1)]).sum(axis=1)
    lines = []
    start = None
    for at, count in enumerate(rows):
        if count > 0 and start is None:
            start = at
        elif count == 0 and start is not None:
            lines.append((int(y0) + start, int(y0) + at))
            start = None
    if start is not None:
        lines.append((int(y0) + start, int(y1)))
    return lines


def a_crop(picture, box, out, scale=2):
    from PIL import Image

    image = Image.open(picture).convert("RGB")
    shot = image.crop(tuple(int(round(value)) for value in box))
    shot = shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST)
    shot.save(out)
    return out


def the_edge_of_an_item(window, name, y, left, right, wanted):
    """The first logical x the pointer door answers with one of the wanted items, walking right along one row."""
    for x in range(left, right):
        answer = call(window, name + "_probe", "'window_pointer', at='%d,%d', phase='move'" % (x, y))
        if (answer.get("data") or {}).get("item") in wanted:
            return x
    return None


def the_structure_numbers(shot, widgets, structure, ratio):
    """The header's edge, a first-level row's name, a second-level row's name, and the kind column's two edges."""
    dock = a_widget({"data": widgets}, "mmdm_dock_structure")
    tree = a_widget({"data": widgets}, "mmdm_structure_tree")
    inset = structure["first_column_x"]
    columns = structure["columns"]
    indentation = structure["indentation"]
    header_top = tree["y"] - 21
    #   The band of a row starts at the row's own name, past the fold band the level draws, so the symbol is not read
    #   as the name.
    def a_name_band(row, level):
        return (dock["x"] + inset + (level + 1) * indentation + 3, tree["y"] + 18 * row + 2,
                dock["x"] + columns["object"] - 1, tree["y"] + 18 * row + 16)

    numbers = {
        "dock_x": dock["x"],
        "inset": inset,
        "indentation": indentation,
        "columns": columns,
        "header": the_first_ink_of(shot, (dock["x"] + 1, header_top, dock["x"] + columns["object"] - 1,
                                          tree["y"] - 4), ratio),
        "level0_name": the_first_ink_of(shot, (dock["x"] + inset, tree["y"] + 2, dock["x"] + columns["object"] - 1,
                                               tree["y"] + 16), ratio),
        "level1_name": the_first_ink(shot, [value * ratio for value in a_name_band(2, 1)]),
        "header_kind": the_first_ink_of(shot, (dock["x"] + columns["object"] + 1, header_top,
                                               dock["x"] + columns["object"] + columns["kind"] - 1, tree["y"] - 4),
                                        ratio),
        "row_kind": the_first_ink_of(shot, (dock["x"] + columns["object"] + 1, tree["y"] + 2,
                                            dock["x"] + columns["object"] + columns["kind"] - 1, tree["y"] + 16),
                                     ratio),
    }
    return numbers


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
        widgets = call(window, "widgets", "'widgets'")["data"]
        structure = call(window, "structure_view", "'structure_view'")["data"]
        cells = call(window, "window_cells", "'window'")["data"]
        props = a_widget({"data": widgets}, "mmdm_dock_properties")
        body = a_widget({"data": widgets}, "mmdm_properties_body")
        shot = os.path.join(shots, "the_structure_and_the_properties.png")
        answer = call(window, "screenshot", "'screenshot', path=" + a_quoted(shot))
        judge("the window wrote its own picture", answer.get("data", {}).get("bytes", 0) > 0, True)
        from PIL import Image

        ratio = Image.open(shot).size[0] // cells["width"]
        print("  the shot is %sx%s for a %sx%s window: one logical pixel is %s device pixels"
              % (Image.open(shot).size[0], Image.open(shot).size[1], cells["width"], cells["height"], ratio))
        print("  the view's own reading: columns=%s indentation=%s first_column_x=%s (the wanted inset: %s)"
              % (json.dumps(structure["columns"]), structure["indentation"], structure["first_column_x"], THE_INSET))

        print("== one: the structure view's header, its two levels and its kind column")
        numbers = the_structure_numbers(shot, widgets, structure, ratio)
        tree = a_widget({"data": widgets}, "mmdm_structure_tree")
        dock = a_widget({"data": widgets}, "mmdm_dock_structure")
        print("  the header 对象 starts at device x %s (logical %.1f)"
              % (numbers["header"], (numbers["header"] - dock["x"] * ratio) / ratio))
        print("  the first-level name camera starts at device x %s (logical %.1f)"
              % (numbers["level0_name"], (numbers["level0_name"] - dock["x"] * ratio) / ratio))
        print("  the second-level name Root starts at device x %s (logical %.1f)"
              % (numbers["level1_name"], (numbers["level1_name"] - dock["x"] * ratio) / ratio))
        print("  the header 类型 starts at device x %s and the first row's 相机 at %s"
              % (numbers["header_kind"], numbers["row_kind"]))
        step = numbers["level1_name"] - numbers["level0_name"]
        print("  the step between the two levels is %s device pixels (%s logical); the tree's indentation is %s"
              % (step, step / ratio, numbers["indentation"]))
        judge("the header's first column stands on the panel's inset", numbers["header"],
              (dock["x"] + THE_INSET) * ratio)
        judge_within("a first-level row's name stands one indentation and one gap past the header",
                     numbers["level0_name"], numbers["header"] + (numbers["indentation"] + 3) * ratio, 1)
        judge_within("one level deeper is one indentation deeper", step, numbers["indentation"] * ratio, 2)
        judge_within("the kind header and the first row's kind share one left edge", numbers["header_kind"],
                     numbers["row_kind"], 1)
        judge("the kind column's text stands on the same inset inside its own column", numbers["row_kind"],
              (dock["x"] + numbers["columns"]["object"] + THE_INSET) * ratio)
        judge("the current row's own text rect stands on the same formula", structure["text_rect"]["x"],
              structure["first_column_x"] + structure["current_indent"] + 3)
        print("  the object column's right edge is at device x %s and the kind text starts at %s: a gutter of %s"
              % ((dock["x"] + numbers["columns"]["object"]) * ratio, numbers["row_kind"],
                 numbers["row_kind"] - (dock["x"] + numbers["columns"]["object"]) * ratio))
        numbers["ratio"] = ratio
        numbers["step"] = step
        NUMBERS["structure"] = numbers
        a_crop(shot, ((dock["x"]) * ratio, (tree["y"] - 47) * ratio, (dock["x"] + dock["width"]) * ratio,
                      (tree["y"] + 18 * 3 + 6) * ratio),
               os.path.join(shots, "the_structure_columns_at_2x.png"))

        print("== two: the properties panel's one inset")
        lines = the_lines_of_ink(shot, (props["x"] + 2, body["y"], props["x"] + 300, body["y"] + 500), ratio)
        starts = [the_first_ink(shot, ((props["x"] + 1) * ratio, one[0], (props["x"] + 300) * ratio, one[1]))
                  for one in lines]
        print("  the body's %s lines, top to bottom, start at device x %s" % (len(lines), starts))
        title_ink = the_first_ink_of(shot, (props["x"] + 1, props["y"] + 2, props["x"] + 300, body["y"] - 2), ratio)
        print("  the panel's own left edge is logical x %s; its title starts at device x %s" % (props["x"], title_ink))
        judge("the panel title stands on the panel's inset", title_ink, (props["x"] + THE_INSET) * ratio)
        for at, label in enumerate(("the summary's first line", "the summary's second line",
                                    "the summary's third line", "the summary's fourth line", "the pose line",
                                    "the first cell's label")):
            judge_within(label + " stands on the panel's inset", starts[at], (props["x"] + THE_INSET) * ratio, 1)
        field_line = lines[6]
        field_y = (field_line[0] + field_line[1]) // (2 * ratio)
        arrow_x = the_edge_of_an_item(window, "px_arrow", field_y, props["x"] + 1, props["x"] + 40,
                                      ("mmdm_prop_px_left",))
        box_x = the_edge_of_an_item(window, "px_box", field_y, props["x"] + 1, props["x"] + 80,
                                    ("mmdm_prop_px", "mmdm_prop_px_number"))
        print("  at the first field's own row (logical y %s) the arrow's cell begins at x %s and the field's box at %s"
              % (field_y, arrow_x, box_x))
        judge("a cell's arrow stands on the panel's inset, the same x as its label", arrow_x - props["x"], THE_INSET)
        judge("a cell's field stands one arrow (%s) and one gap (%s) past that" % (THE_ARROW, THE_GAP),
              box_x - props["x"] - THE_INSET, THE_ARROW + THE_GAP)
        NUMBERS["properties"] = {
            "panel_x": props["x"], "inset": THE_INSET, "title_ink": title_ink, "line_starts": starts,
            "arrow_x": arrow_x, "box_x": box_x, "box_past_label": box_x - props["x"] - THE_INSET, "ratio": ratio,
        }
        a_crop(shot, (props["x"] * ratio, lines[3][0] - 10, (props["x"] + 200) * ratio, lines[7][1] + 10),
               os.path.join(shots, "the_properties_margins_at_2x.png"))

        print("== three: the pictures")
        for name in ("the_structure_columns_at_2x.png", "the_properties_margins_at_2x.png",
                     "the_structure_and_the_properties.png"):
            print("  %s (%s bytes)" % (os.path.join(shots, name), os.path.getsize(os.path.join(shots, name))))
    finally:
        rc = window.close()
    with open(os.path.join(shots, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "numbers": NUMBERS, "calls": READING, "checks": CHECKS}, handle,
                  indent=1, ensure_ascii=False)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"]), json.dumps(one["want"])))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
