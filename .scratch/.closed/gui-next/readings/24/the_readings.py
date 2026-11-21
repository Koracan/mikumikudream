"""Ticket 24's readings in one real window: a diamond on a model row is a click, not a refusal.

Every step is an operator call through the control port; the only input that is not a call is the pointer door
(window_pointer), and the only picture is the one the window writes about itself.

  1. a press on a bone row's diamond still selects that key: selected_key_present is true, the row and frame are the
     diamond's, the playhead follows it, and the diamond is the measured red;
  2. a press on a model row's diamond is a blank click: selected_key_present is false, the key set and the anchor it
     extends from are empty (a hollow diamond names no cell of its own, so there is no anchor to extend from), the
     playhead stays where it stood (ticket 29), and nothing turns red - not the key the press left, not the diamond it
     landed on, which is hollow;
  3. select_key refuses the model row by name and leaves the set where it stood, and a bone row's diamond still turns
     red.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/24/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/24 build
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

#   The grid's own numbers: the label column, the ruler, one row.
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


def the_key_words(answer):
    return " ".join([str(line) for line in (answer.get("log") or [])] +
                    [str(answer.get("text") or ""), str(answer.get("stderr") or ""),
                     str(answer.get("refusal") or ""), str(answer.get("message") or "")])


def the_key_triple(shown):
    return [shown.get("selected_key_present"), shown.get("selected_key_row"), shown.get("selected_key_frame")]


def the_fail_lines(data_root):
    path = os.path.join(data_root, "gui.log")
    if not os.path.isfile(path):
        return []
    with open(path, "rb") as handle:
        return [line for line in handle.read().decode("utf-8", "replace").splitlines()
                if line.startswith("[FAIL]")]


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

    def diamond_top(self, centre):
        """The logical pixel one above a diamond's centre: the key's own colour when it is red, the link's otherwise."""
        return (centre[0] * self.ratio, (centre[1] - 1) * self.ratio)


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows", data_root=data_root)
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
        shot = os.path.join(shots, "the_rows_before_any_press.png")
        call(window, "screenshot_before", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot)
        shown = the_time_view(window, "time_view_before_any_press")
        grid.note_the_zoom(shown)
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        judge("the row model draws the two aggregate rows and the two keyed bones",
              shown["drawn"], ["model:0", "group:ungrouped", "bone:7", "bone:8"])
        judge("no key is selected to begin with", shown.get("selected_key_present"), False)
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "ratio": grid.ratio,
                   "zoom": shown["zoom"], "scroll": shown["scroll"], "drawn": shown["drawn"]}

        print("== one: a press on a bone row's diamond selects that key")
        bone_7 = (grid.x_of_frame(20, shown), grid.y_of_row(grid.row_of(shown, "bone:7")))
        answer = pointer(window, "press_the_key_of_bone_7", bone_7, "press")
        pointer(window, "release_the_key_of_bone_7", bone_7, "release")
        print("  the press landed on %s and the keyboard stands on %s"
              % (json.dumps(the_item(answer)), json.dumps((answer.get("data") or {}).get("focus"))))
        judge("the press landed on the time view's grid", the_item(answer), "mmdm_time_view_grid")
        shot = os.path.join(shots, "the_bone_key_selected.png")
        call(window, "screenshot_bone_selected", "'screenshot', path=" + a_quoted(shot))
        after = the_time_view(window, "time_view_after_the_bone_press")
        red_on_bone = the_pixel(shot, grid.diamond_top(bone_7))
        print("  selected key: %s; the diamond is %s" % (json.dumps(the_key_triple(after)), red_on_bone))
        judge("the key the press landed on is the selected key", the_key_triple(after), [True, "bone:7", 20])
        judge("the playhead stands on the key's frame", after["frame"], 20)
        judge("the diamond of the selected key is the measured red, within a rounding step on every channel",
              [abs(a - b) <= 1 for a, b in zip(red_on_bone, SELECTED)], [True, True, True])
        a_crop(shot, grid.diamond_box(bone_7), os.path.join(shots, "the_bone_key_selected_at_4x.png"), 4)
        numbers["bone"] = {"at": list(bone_7), "triple": the_key_triple(after), "red": red_on_bone}

        print("== two: a press on a model row's diamond selects no key and says why nothing is wrong")
        call(window, "set_frame_0", "'set_frame', frame=0")
        shot = os.path.join(shots, "the_bone_key_selected_at_frame_0.png")
        call(window, "screenshot_at_frame_0", "'screenshot', path=" + a_quoted(shot))
        still_red = the_pixel(shot, grid.diamond_top(bone_7))
        model = (grid.x_of_frame(20, shown), grid.y_of_row(grid.row_of(shown, "model:0")))
        fails_before = the_fail_lines(window.data_root)
        answer = pointer(window, "press_the_models_diamond", model, "press")
        pointer(window, "release_the_models_diamond", model, "release")
        fails_after = the_fail_lines(window.data_root)
        shot = os.path.join(shots, "the_models_diamond_after_the_press.png")
        call(window, "screenshot_after_the_model_press", "'screenshot', path=" + a_quoted(shot))
        aggregated = the_time_view(window, "time_view_after_the_model_press")
        red_on_bone = the_pixel(shot, grid.diamond_top(bone_7))
        inside_the_model = the_pixel(shot, (model[0] * grid.ratio, model[1] * grid.ratio))
        model_ground = the_pixel(shot, (grid.x_of_frame(2, shown) * grid.ratio, model[1] * grid.ratio))
        print("  the press landed on %s; selected key: %s; the playhead stands on %s"
              % (json.dumps(the_item(answer)), json.dumps(the_key_triple(aggregated)),
                 aggregated["frame"]))
        print("  the key the press left at frame 20 is %s; the model row's own diamond is %s (row ground %s);"
              " %d -> %d failure line(s)"
              % (red_on_bone, inside_the_model, model_ground, len(fails_before), len(fails_after)))
        judge("the model row's diamond is the row the press found", the_item(answer), "mmdm_time_view_grid")
        judge("the press leaves the playhead where it stood", aggregated["frame"], 0)
        judge("the model row's diamond selects no key, and leaves no anchor for a shift click to extend from",
              the_key_triple(aggregated), [False, "", -1])
        judge("the key it left is red no longer", red_on_bone, LINK)
        judge("the model row's own diamond is hollow: its inside is the row's ground", inside_the_model, model_ground)
        judge("the press added no failure line", fails_after[len(fails_before):], [])
        judge("no line of the run is a failure", fails_after, [])
        a_crop(shot, grid.diamond_box(model), os.path.join(shots, "the_models_diamond_at_4x.png"), 4)
        numbers["model"] = {"at": list(model), "triple": the_key_triple(aggregated), "frame": aggregated["frame"],
                            "red_before": still_red, "red_after": red_on_bone, "inside_the_diamond": inside_the_model,
                            "row_ground": model_ground, "failure_lines": fails_after}

        print("== three: a key call on the model row is refused, and a bone row still turns red")
        bone_8 = (grid.x_of_frame(0, shown), grid.y_of_row(grid.row_of(shown, "bone:8")))
        pointer(window, "press_the_key_of_bone_8", bone_8, "press")
        pointer(window, "release_the_key_of_bone_8", bone_8, "release")
        shot = os.path.join(shots, "the_key_of_bone_8_selected.png")
        call(window, "screenshot_bone_8", "'screenshot', path=" + a_quoted(shot))
        bone_again = the_time_view(window, "time_view_after_the_second_bone_press")
        red_on_bone_8 = the_pixel(shot, grid.diamond_top(bone_8))
        print("  selected key: %s; the diamond is %s" % (json.dumps(the_key_triple(bone_again)), red_on_bone_8))
        judge("a second bone row's diamond still selects its key", the_key_triple(bone_again), [True, "bone:8", 0])
        judge("its diamond is the measured red", [abs(a - b) <= 1 for a, b in zip(red_on_bone_8, SELECTED)],
              [True, True, True])
        refused = call(window, "the_model_rows_diamond_by_select_key", "'select_key', row='model:0', frame=20")
        from_the_key = the_time_view(window, "time_view_after_the_folded_row_select_key")
        print("  select_key on model:0 at frame 20: %s; selected key: %s"
              % (the_key_words(refused)[:160], json.dumps(the_key_triple(from_the_key))))
        judge("select_key refuses the model row by name: it stands for no key of its own",
              [refused.get("ok"), "aggregate row" in the_key_words(refused)], [None, True])
        judge("the refusal leaves the set where it stood, on the bone row's key",
              the_key_triple(from_the_key), the_key_triple(bone_again))
        numbers["bone_8"] = {"at": list(bone_8), "triple": the_key_triple(bone_again), "red": red_on_bone_8}
        NUMBERS["numbers"] = numbers
    finally:
        rc = window.close()
    log_path = os.path.join(window.data_root, "gui.log")
    lines = []
    if os.path.isfile(log_path):
        with open(log_path, "rb") as handle:
            lines = handle.read().decode("utf-8", "replace").splitlines()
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
