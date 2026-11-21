"""Ticket 28's readings in one real window: a line typed into the console runs, and the panel keeps what it printed.

Three walks over one window, every step an operator call through the control port:

  one   the keyboard door. The console's own input line takes the keyboard (window_focus), a digit is typed with
        window_key and return is pressed. The press is a real key into the window, so it is the panel's own QML
        handler that hands the line over; the key table names return but keeps out of a text input, which the
        press's own answer says (bound true, landed empty).
  two   the pointer door. Three digits are typed the same way, then the Run button is pressed with window_pointer at
        the pixel the door answers with that button's own name: the aim is read, not guessed.
  three the console operator. One business line with calls in it, which no keyboard can spell (the key names carry
        no parenthesis): it proves the console runs Python and not only what a key can type.

The reading is the console panel's own cells (widgets: the text it appended and the count its input keeps), the
answer each press gives (the focus it found and the item it landed on), and the window's own picture. The picture
is the corroboration: the output area's pixels are compared against the empty console's, and a line of text that
appeared is a pixel that moved.

Run it from the repository root:

    python .scratch/gui-next/readings/28/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/28
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted  # noqa: E402

INPUT = "mmdm_console_input"
RUN = "mmdm_console_run"
OUTPUT = "mmdm_console_output"
DOCK = "mmdm_dock_console"

#   The one business line: a call, so nothing a keyboard could spell, and a printed True, so the answer is read.
BUSINESS = "import mmdm; print(mmdm.invoke_operator('state')['ok'])"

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


def data_of(answer):
    return answer.get("data") or {}


def console(window, name):
    cells = data_of(call(window, name, "'widgets'")).get("console") or {}
    return {"output": cells.get("output"), "lines": cells.get("lines")}


def roster(window, name):
    return {row["name"]: row for row in data_of(call(window, name, "'widgets'")).get("roster", [])}


def find_item(window, box, wanted):
    """The middle pixel of the strip the door answers with that item's name, inside one box of window pixels."""
    hits = []
    for y in range(box[1], box[3], 3):
        for x in range(box[2], box[0], -4):
            answer = call(window, "probe", "'window_pointer', at='%d,%d', phase='move'" % (x, y))
            if data_of(answer).get("item") == wanted:
                hits.append((x, y))
    print("  %d probe(s) over the console's bottom row, %d of them on %s" % (
        max(1, len(range(box[1], box[3], 3))) * max(1, len(range(box[2], box[0], -4))), len(hits), wanted))
    if not hits:
        return None
    return hits[len(hits) // 2]


def a_shot(window, name, shots, tag):
    path = os.path.join(shots, tag + ".png")
    answer = call(window, name, "'screenshot', path=" + a_quoted(path))
    return path if answer.get("ok") else ""


def a_crop(picture, box, out, scale=1):
    from PIL import Image
    shot = Image.open(picture).convert("RGB").crop((int(box[0]), int(box[1]), int(box[2]), int(box[3])))
    if scale != 1:
        shot = shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST)
    shot.save(out)
    return out


def the_change(empty, after, box):
    """How many pixels one picture has that the empty console's does not, and how many device rows they stand on."""
    import numpy as np
    from PIL import Image
    first = np.array(Image.open(empty).convert("RGB")).astype(int)
    second = np.array(Image.open(after).convert("RGB")).astype(int)
    cut = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
    a = first[cut[1]:cut[3], cut[0]:cut[2]]
    b = second[cut[1]:cut[3], cut[0]:cut[2]]
    moved = np.any(a != b, axis=2)
    return int(moved.sum()), int(moved.any(axis=1).sum())


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")
    rc = None
    try:
        print("== the window: the console's dock is open and its own input line holds the keyboard")
        shown = data_of(call(window, "window", "'window'"))
        call(window, "console_on", "'switch_panel', panel='console', on='on'")
        cells = roster(window, "roster")
        judge("the console dock is open", cells.get(DOCK, {}).get("visible"), True)
        judge("the console's output area is drawn", cells.get(OUTPUT, {}).get("visible"), True)
        focus = data_of(call(window, "focus", "'window_focus', widget=" + a_quoted(INPUT)))
        judge("the keyboard went into the console's input line", focus.get("focus"), INPUT)
        before = console(window, "console_before")
        judge("the empty console holds no text and its input has let no line through", before,
              {"output": "", "lines": 0})
        empty = a_shot(window, "shot_empty", shots, "the_console_is_empty")
        NUMBERS["window"] = {k: shown.get(k) for k in ("width", "height")}
        dock = {k: cells.get(DOCK, {}).get(k) for k in ("x", "y", "width", "height")}
        NUMBERS["dock"] = dock
        output_box = {k: cells.get(OUTPUT, {}).get(k) for k in ("x", "y", "width", "height")}
        NUMBERS["output"] = output_box

        print("== one: a digit typed with the keyboard door, then return")
        typed = data_of(call(window, "key_one", "'window_key', key='1'"))
        judge("the digit went into the input line", [typed.get("focus_before"), typed.get("focus_after")],
              [INPUT, INPUT])
        judge("the input line took the digit", typed.get("accepted"), True)
        pressed = data_of(call(window, "key_return", "'window_key', key='return'"))
        judge("the key table names return", pressed.get("bound"), True)
        judge("the key table kept out of the text input (no call of its own ran)", pressed.get("landed"), "")
        one = console(window, "console_one")
        judge("the panel's own door counted the line", one.get("lines"), 1)
        judge("the output area holds the line and what it printed", one.get("output"), ">>> 1\n1\n")
        NUMBERS["keyboard"] = one
        keyboard_shot = a_shot(window, "shot_keyboard", shots, "the_line_the_keyboard_sent")

        print("== two: three digits, then the Run button pressed with the pointer door")
        for digit in ("2", "4", "6"):
            call(window, "key_" + digit, "'window_key', key='%s'" % digit)
        strip = (dock["x"] + dock["width"] - 150, output_box["y"] + output_box["height"] + 1,
                 dock["x"] + dock["width"] - 1, dock["y"] + dock["height"] - 4)
        pixel = find_item(window, strip, RUN)
        judge("the Run button is on the console's bottom row", pixel is not None, True)
        if pixel is None:
            raise SystemExit("the pointer door never answered with the Run button; nothing was pressed")
        NUMBERS["run_pixel"] = list(pixel)
        at = "'window_pointer', at='%d,%d', phase=" % pixel
        down = data_of(call(window, "run_press", at + "'press'"))
        judge("the press landed on the Run button", down.get("item"), RUN)
        up = data_of(call(window, "run_release", at + "'release'"))
        judge("the release landed on the Run button", up.get("item"), RUN)
        two = console(window, "console_two")
        judge("the panel's door counted the second line", two.get("lines"), 2)
        judge("the output area holds both lines", two.get("output"), ">>> 1\n1\n\n>>> 246\n246\n")
        NUMBERS["pointer"] = two
        run_shot = a_shot(window, "shot_run", shots, "the_line_the_button_sent")

        print("== three: one business line through the console operator")
        answer = call(window, "business", "'console', code=" + json.dumps(BUSINESS))
        judge("the operator ran the line", answer.get("ok"), True)
        three = console(window, "console_three")
        judge("the panel holds what the business line printed", (three.get("output") or "").endswith("True\n"), True)
        judge("the operator's road is not the panel's door (its count did not move)", three.get("lines"), 2)
        NUMBERS["business"] = three
        business_shot = a_shot(window, "shot_business", shots, "the_business_line")

        print("== four: the picture, against the empty console's")
        from PIL import Image
        ratio = 1
        if shown.get("width"):
            ratio = Image.open(empty).size[0] // int(shown["width"])
        NUMBERS["ratio"] = ratio
        box = (output_box["x"] * ratio, output_box["y"] * ratio,
               (output_box["x"] + output_box["width"]) * ratio,
               (output_box["y"] + output_box["height"]) * ratio)
        grew = []
        for tag, picture in (("keyboard", keyboard_shot), ("pointer", run_shot), ("business", business_shot)):
            pixels, rows = the_change(empty, picture, box)
            grew.append(pixels)
            NUMBERS["pixels_" + tag] = {"moved": pixels, "rows": rows}
            print("  %-8s %d device pixel(s) moved in the output area, on %d row(s)" % (tag, pixels, rows))
        judge("each walk put text into the output area", all(one > 0 for one in grew), True)
        judge("each walk put more text there than the one before", grew == sorted(grew) and len(set(grew)) == 3, True)
        a_crop(business_shot, box, os.path.join(shots, "the_console_output_at_2x.png"), 2)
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
