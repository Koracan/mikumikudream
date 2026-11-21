"""Ticket 25's readings in one real window: a key set picked with ctrl and shift, and a delete that leaves it alone.

Every step is an operator call through the control port; the only picture is the one the window writes about itself.
The two doors are the pointer's own gesture chain (ctrl/shift) and select_key (mode, one key a call). The fixture is the rich model
with its two keyed bones; three bones get a key on frames 10, 20 and 30 so a row x frame block has more than one row
and more than one frame in it.

  1. ctrl: click A, ctrl-click B leaves both red, ctrl-click B again leaves only A;
  2. shift: A at (20, bone:7) and D at (30, bone:9) make a block, and every key that exists in rows 7..9 x frames
     20..30 is red (six of them), while a key outside the block is not;
  3. a set spanning different rows and frames, read as the ordered list the view holds;
  4. delete: three keys picked across rows and frames, one delete takes all three (one undo step), the structure
     view's marked rows are the same before and after, and the grid paints no selected key where the keys were;
  5. one undo puts all three keys back, and the same held set paints them red again (the selection was never cleared).

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/25/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/25 build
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


def the_held(window, name):
    return the_time_view(window, name).get("selected_keys") or []


def the_shown(window, name):
    return the_time_view(window, name).get("selected_keys_shown") or []


def as_pairs(keys):
    return [[one.get("row"), one.get("frame")] for one in keys]


def the_row_keys(window, name):
    data = call(window, name, "'row_model'").get("data") or {}
    out = {}
    for row in data.get("rows", []):
        out[row.get("identity")] = row.get("key_frames") or []
    return out


def the_marked(window, name):
    return (call(window, name, "'structure_view'").get("data") or {}).get("marked")


def the_undo_depth(window, name):
    return (call(window, name, "'state'").get("data") or {}).get("undo_depth")


THE_GRID = None
THE_SHOWN = None


def the_cell(window, name, row, frame, ctrl=False, shift=False):
    """One press and let-go on that cell's diamond: what picks the key is the chain the window runs, not this file."""
    at = THE_GRID.cell_of(THE_SHOWN, row, frame)
    extra = ""
    if ctrl:
        extra += ", ctrl='on'"
    if shift:
        extra += ", shift='on'"
    call(window, name + "_press", "'window_pointer', at='%g,%g', phase='press'%s" % (at[0], at[1], extra))
    return call(window, name + "_release", "'window_pointer', at='%g,%g', phase='release'" % (at[0], at[1]))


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


def the_fail_lines(data_root):
    path = os.path.join(data_root, "gui.log")
    if not os.path.isfile(path):
        return []
    with open(path, "rb") as handle:
        return [line for line in handle.read().decode("utf-8", "replace").splitlines()
                if line.startswith("[FAIL]")]


class TheGrid:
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

    def cell_of(self, shown, identity, frame):
        return (self.x_of_frame(frame, shown), self.y_of_row(self.row_of(shown, identity)))

    def diamond_top(self, centre):
        return (centre[0] * self.ratio, (centre[1] - 1) * self.ratio)

    def diamond_box(self, centre):
        r = self.ratio
        h = self.half
        return ((centre[0] - h) * r, (centre[1] - h) * r, (centre[0] + h) * r, (centre[1] + h) * r)


def is_red(rgb):
    return all(abs(a - b) <= 1 for a, b in zip(rgb, SELECTED))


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
        shot = os.path.join(shots, "the_keys_before_any_pick.png")
        call(window, "screenshot_before", "'screenshot', path=" + a_quoted(shot))
        grid.note_the_picture(shot)
        shown = the_time_view(window, "time_view_before_any_pick")
        grid.note_the_zoom(shown)
        global THE_GRID, THE_SHOWN
        THE_GRID, THE_SHOWN = grid, shown
        print("  the grid stands at %(x)d,%(y)d and is %(width)dx%(height)d at DPR %(ratio)d; it draws %(drawn)s"
              % dict(grid.box, ratio=grid.ratio, drawn=shown["drawn"]))
        judge("the row model draws the aggregate rows and the three keyed bones",
              shown["drawn"], ["model:0", "group:ungrouped", "bone:7", "bone:8", "bone:9"])
        judge("no key is selected to begin with", shown.get("selected_key_present"), False)
        rows_before = the_row_keys(window, "row_model_before")
        judge("the three bones each carry frames 10, 20 and 30",
              [10 in rows_before.get("bone:7", []), 20 in rows_before.get("bone:7", []), 30 in rows_before.get("bone:7", []),
               10 in rows_before.get("bone:8", []), 20 in rows_before.get("bone:8", []), 30 in rows_before.get("bone:8", []),
               10 in rows_before.get("bone:9", []), 20 in rows_before.get("bone:9", []), 30 in rows_before.get("bone:9", [])],
              [True] * 9)
        numbers = {"grid": {k: grid.box[k] for k in ("x", "y", "width", "height")}, "ratio": grid.ratio,
                   "zoom": shown["zoom"], "scroll": shown["scroll"], "drawn": shown["drawn"]}

        print("== one: ctrl adds one key and ctrl on it again takes it out")
        a = grid.cell_of(shown, "bone:7", 20)
        b = grid.cell_of(shown, "bone:8", 20)
        the_cell(window, "pick_A", "bone:7", 20)
        the_cell(window, "ctrl_B", "bone:8", 20, ctrl=True)
        both = the_time_view(window, "time_view_after_ctrl_B")
        shot = os.path.join(shots, "the_ctrl_set.png")
        call(window, "screenshot_ctrl_set", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_ctrl_set_at_2x.png"))
        red_a = the_pixel(shot, grid.diamond_top(a))
        red_b = the_pixel(shot, grid.diamond_top(b))
        print("  held=%s shown=%s; A=%s B=%s"
              % (json.dumps(as_pairs(the_held(window, "held_ctrl_B"))), json.dumps(both.get("selected_keys_shown")),
                 red_a, red_b))
        judge("ctrl-click B leaves A and B selected", as_pairs(both.get("selected_keys")), [["bone:7", 20], ["bone:8", 20]])
        judge("both diamonds are the measured red", [is_red(red_a), is_red(red_b)], [True, True])
        both_red = [red_a, red_b]
        the_cell(window, "ctrl_B_again", "bone:8", 20, ctrl=True)
        only_a = the_time_view(window, "time_view_after_ctrl_B_again")
        shot = os.path.join(shots, "the_ctrl_removed.png")
        call(window, "screenshot_ctrl_removed", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_ctrl_removed_at_2x.png"))
        red_a = the_pixel(shot, grid.diamond_top(a))
        red_b = the_pixel(shot, grid.diamond_top(b))
        print("  held=%s; A=%s B=%s" % (json.dumps(as_pairs(only_a.get("selected_keys"))), red_a, red_b))
        judge("ctrl-click B again leaves only A", as_pairs(only_a.get("selected_keys")), [["bone:7", 20]])
        judge("A is red and B is the link colour again", [is_red(red_a), red_b], [True, LINK])
        numbers["ctrl"] = {"A": list(a), "B": list(b), "both": as_pairs(both.get("selected_keys")),
                           "both_red": both_red, "after_red": [red_a, red_b],
                           "after_the_second_ctrl": as_pairs(only_a.get("selected_keys"))}

        print("== two: shift from (20, bone:7) to (30, bone:9) is a row x frame block")
        d = grid.cell_of(shown, "bone:9", 30)
        outside = grid.cell_of(shown, "bone:7", 10)
        the_cell(window, "pick_A_again", "bone:7", 20)
        the_cell(window, "shift_D", "bone:9", 30, shift=True)
        block = the_time_view(window, "time_view_after_shift_D")
        expected = [["bone:7", 20], ["bone:7", 30], ["bone:8", 20], ["bone:8", 30], ["bone:9", 20], ["bone:9", 30]]
        shot = os.path.join(shots, "the_shift_block.png")
        call(window, "screenshot_shift_block", "'screenshot', path=" + a_quoted(shot))
        cells = [grid.cell_of(shown, "bone:%d" % bone, frame) for bone in (7, 8, 9) for frame in (20, 30)]
        pixels = [the_pixel(shot, grid.diamond_top(one)) for one in cells]
        outside_pixel = the_pixel(shot, grid.diamond_top(outside))
        print("  held=%s; six diamonds=%s; the key at (10, bone:7)=%s"
              % (json.dumps(as_pairs(block.get("selected_keys"))), json.dumps(pixels), outside_pixel))
        judge("the anchor has the clicked key as the main one", the_time_view(window, "main_after_shift").get("selected_key_row"), "bone:9")
        judge("the shift picks every key in rows 7..9 x frames 20..30",
              as_pairs(block.get("selected_keys")), expected)
        judge("all six diamonds are the measured red", [is_red(one) for one in pixels], [True] * 6)
        judge("the key outside the block keeps the link colour", outside_pixel, LINK)
        the_grid_crop(grid, shot, os.path.join(shots, "the_shift_block_at_2x.png"))
        a_crop(shot, grid.diamond_box(d), os.path.join(shots, "the_shift_target_at_4x.png"), 4)
        #   select_key writes one key a call, so the same block is the anchor and then one add per other key: the set a
        #   caller works out is the set the pointer door laid.
        call(window, "the_doors_anchor", "'select_key', row='bone:7', frame=20")
        door_answers = [call(window, "the_same_block_through_select_key_%d" % at,
                             "'select_key', row='%s', frame=%d, mode='add'" % (one[0], one[1]))
                        for at, one in enumerate(expected[1:])]
        from_the_door = the_time_view(window, "time_view_after_select_key_adds")
        judge("the same block added key by key through select_key is the block the pointer door laid",
              as_pairs(from_the_door.get("selected_keys")), expected)
        numbers["shift"] = {"A": list(a), "D": list(d), "held": as_pairs(block.get("selected_keys")),
                            "pixels": pixels, "outside": outside_pixel,
                            "door_ok": [one.get("ok") for one in door_answers]}

        print("== three: a set across different rows and frames, one reading")
        the_cell(window, "pick_7_10", "bone:7", 10)
        the_cell(window, "add_8_30", "bone:8", 30, ctrl=True)
        the_cell(window, "add_9_20", "bone:9", 20, ctrl=True)
        the_cell(window, "add_7_30", "bone:7", 30, ctrl=True)
        across = the_time_view(window, "time_view_across")
        across_pairs = as_pairs(across.get("selected_keys"))
        rows_used = sorted(set(one[0] for one in across_pairs))
        frames_used = sorted(set(one[1] for one in across_pairs))
        print("  held=%s; rows=%s frames=%s" % (json.dumps(across_pairs), rows_used, frames_used))
        judge("the set stands on four cells of three rows and three frames", across_pairs,
              [["bone:7", 10], ["bone:8", 30], ["bone:9", 20], ["bone:7", 30]])
        judge("at least two rows and two frames are in it", [len(rows_used) >= 2, len(frames_used) >= 2], [True, True])
        numbers["across"] = {"held": across_pairs, "rows": rows_used, "frames": frames_used}

        print("== four: delete three selected keys, and the rows stay selected")
        call(window, "select_bone_7_for_the_rows", "'select_bone', index=7")
        marked_before = the_marked(window, "structure_before_delete")
        depth_before = the_undo_depth(window, "undo_before_delete")
        the_cell(window, "delete_pick_7_10", "bone:7", 10)
        the_cell(window, "delete_add_8_20", "bone:8", 20, ctrl=True)
        the_cell(window, "delete_add_9_30", "bone:9", 30, ctrl=True)
        before_delete = the_time_view(window, "time_view_before_delete")
        shot = os.path.join(shots, "the_delete_before.png")
        call(window, "screenshot_before_delete", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_delete_before_at_2x.png"))
        print("  before delete: held=%s shown=%s marked=%s"
              % (json.dumps(as_pairs(before_delete.get("selected_keys"))),
                 json.dumps(as_pairs(before_delete.get("selected_keys_shown"))), json.dumps(marked_before)))
        judge("three keys are selected before the delete", as_pairs(before_delete.get("selected_keys")),
              [["bone:7", 10], ["bone:8", 20], ["bone:9", 30]])
        deleted = call(window, "delete_the_three", "'delete_key'")
        after_delete = the_time_view(window, "time_view_after_delete")
        after_rows = the_row_keys(window, "row_model_after_delete")
        marked_after = the_marked(window, "structure_after_delete")
        depth_after = the_undo_depth(window, "undo_after_delete")
        shot = os.path.join(shots, "the_delete_after.png")
        call(window, "screenshot_after_delete", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_delete_after_at_2x.png"))
        gone = [10 in after_rows.get("bone:7", []), 20 in after_rows.get("bone:8", []), 30 in after_rows.get("bone:9", [])]
        pixels_after = [the_pixel(shot, grid.diamond_top(grid.cell_of(shown, "bone:7", 10))),
                        the_pixel(shot, grid.diamond_top(grid.cell_of(shown, "bone:8", 20))),
                        the_pixel(shot, grid.diamond_top(grid.cell_of(shown, "bone:9", 30)))]
        print("  after delete: keys still there=%s; shown=%s; marked=%s; undo %s -> %s; pixels=%s"
              % (json.dumps(gone), json.dumps(as_pairs(after_delete.get("selected_keys_shown"))),
                 json.dumps(marked_after), depth_before, depth_after, json.dumps(pixels_after)))
        judge("delete_key ran", (deleted.get("data") or {}).get("ok", deleted.get("ok")), True)
        judge("the three keys are gone from the motions", gone, [False, False, False])
        judge("one delete is one step of the history", (depth_after or 0) - (depth_before or 0), 1)
        judge("the structure view's marked rows did not move", marked_after, marked_before)
        judge("the key selection is still the three keys (a deleted key does not unselect anything)",
              as_pairs(after_delete.get("selected_keys")), [["bone:7", 10], ["bone:8", 20], ["bone:9", 30]])
        judge("the grid paints no selected key where the keys were", as_pairs(after_delete.get("selected_keys_shown")), [])
        judge("the three diamonds are gone from the grid (the pixels are the row ground, not the key red)",
              [is_red(one) for one in pixels_after], [False, False, False])

        print("== five: one undo puts the three keys back, and the held set paints them red again")
        call(window, "undo_once", "'undo'")
        after_undo = the_time_view(window, "time_view_after_undo")
        after_undo_rows = the_row_keys(window, "row_model_after_undo")
        shot = os.path.join(shots, "the_delete_undone.png")
        call(window, "screenshot_after_undo", "'screenshot', path=" + a_quoted(shot))
        the_grid_crop(grid, shot, os.path.join(shots, "the_delete_undone_at_2x.png"))
        back = [10 in after_undo_rows.get("bone:7", []), 20 in after_undo_rows.get("bone:8", []),
                30 in after_undo_rows.get("bone:9", [])]
        pixels_undo = [the_pixel(shot, grid.diamond_top(grid.cell_of(shown, "bone:7", 10))),
                       the_pixel(shot, grid.diamond_top(grid.cell_of(shown, "bone:8", 20))),
                       the_pixel(shot, grid.diamond_top(grid.cell_of(shown, "bone:9", 30)))]
        print("  after undo: keys back=%s; held=%s; shown=%s; pixels=%s"
              % (json.dumps(back), json.dumps(as_pairs(after_undo.get("selected_keys"))),
                 json.dumps(as_pairs(after_undo.get("selected_keys_shown"))), json.dumps(pixels_undo)))
        judge("one undo puts the three keys back", back, [True, True, True])
        judge("the held set is still the same three keys", as_pairs(after_undo.get("selected_keys")),
              [["bone:7", 10], ["bone:8", 20], ["bone:9", 30]])
        judge("the grid paints all three red again", [is_red(one) for one in pixels_undo], [True, True, True])
        numbers["delete"] = {"marked_before": marked_before, "marked_after": marked_after,
                             "depth_before": depth_before, "depth_after": depth_after,
                             "held_after": as_pairs(after_delete.get("selected_keys")),
                             "shown_after": as_pairs(after_delete.get("selected_keys_shown")),
                             "pixels_after": pixels_after,
                             "shown_after_undo": as_pairs(after_undo.get("selected_keys_shown")),
                             "pixels_after_undo": pixels_undo}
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
    for line in fail[:8]:
        print("    %s" % line[:240])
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
