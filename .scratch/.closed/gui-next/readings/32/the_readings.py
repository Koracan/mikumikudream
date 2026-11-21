"""Ticket 32's readings: the key selection is written here, and a pick does not move the playhead.

  1. the promise: --api-json says the pick leaves the cursor where it stands, and the build before this ticket said
     it moved it; the block of keys is gone from the shape and is the caller's own set;
  2. one pick: select_key holds the key it names and leaves the playhead on the frame it stood on;
  3. the two doors: select_key's mode and a press on a diamond (the gesture chain ticket 33 hands to a script) leave
     the same set and the same playhead, for replace, add and remove;
  4. a block of keys: the band a drag lays and the same block added key by key are one set (the operator writes one
     key a call, and the caller pays one call per key);
  5. the frame still moves on the calls that name one - set_frame and the frame box - and the key set stays.

Every step is an operator call through the control port, or one pointer event through window_pointer; there is no other
input.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/32/the_readings.py build/mmdm_gui.exe build/readings/32 build/readings/32/data [a build made before this ticket]

The last argument is the build whose --api-json still promised the move; without it section one reads this build only.
"""

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted, the_qt_root  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
BONES = (7, 8, 9)
FRAMES = (10, 20, 30)
STANDING = 5

LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16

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


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


THE_GRID = None


def pointer(window, name, at, phase, held=False, ctrl=False):
    extra = ""
    if held:
        extra += ", held='on'"
    if ctrl:
        extra += ", ctrl='on'"
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'%s" % (at[0], at[1], phase, extra))


def the_cell(window, name, row, frame, ctrl=False):
    """One press and let-go on that cell's diamond: the chain the window runs is what picks the key."""
    at = THE_GRID.cell_point(row, frame)
    pointer(window, name + "_press", at, "press", ctrl=ctrl)
    return pointer(window, name + "_release", at, "release")


class TheGrid:
    def __init__(self, window):
        self.box = a_widget(call(window, "widgets", "'widgets'"), "mmdm_time_view_grid")
        self.zoom = None
        self.scroll = None
        self.drawn = None

    def note_the_view(self, shown):
        self.zoom = shown["zoom"]
        self.scroll = shown["scroll"]
        self.drawn = shown["drawn"]

    def cell_point(self, identity, frame):
        row = self.drawn.index(identity)
        return (self.box["x"] + LABEL_WIDTH + (frame - self.scroll) * self.zoom,
                self.box["y"] + RULER_HEIGHT + row * ROW_HEIGHT + ROW_HEIGHT // 2)


def pairs_of(shown):
    return [[one.get("row"), one.get("frame")] for one in (shown.get("selected_keys") or [])]


def the_main_of(shown):
    if not shown.get("selected_key_present"):
        return ""
    return "%s@%s" % (shown.get("selected_key_row"), shown.get("selected_key_frame"))


def the_anchor_of(shown):
    return "%s@%s" % (shown.get("selected_key_anchor_row"), shown.get("selected_key_anchor_frame"))


def the_words(answer):
    return " ".join([str(line) for line in (answer.get("log") or [])] +
                    [str(answer.get("text") or ""), str(answer.get("stderr") or ""),
                     str(answer.get("message") or "")])


def the_operator_table(exe):
    env = dict(os.environ)
    env["PATH"] = os.path.join(the_qt_root(), "bin") + os.pathsep + env.get("PATH", "")
    done = subprocess.run([os.path.abspath(exe), "--api-json"], env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    if done.returncode != 0:
        raise SystemExit("'%s --api-json' answered %d: %s"
                         % (exe, done.returncode, done.stderr.decode("utf-8", "replace")[:400]))
    return json.loads(done.stdout.decode("utf-8-sig"))


def the_select_key_entry(table):
    for one in table["operators"]:
        if one["name"] == "select_key":
            return one
    raise SystemExit("that operator table holds no select_key")


def the_help_of(entry, name):
    for one in entry["params"]:
        if one["name"] == name:
            return one["help"]
    return ""


#: The three ways one key changes the set, each as the same change through the two doors: select_key names the mode,
#: a pointer press on a diamond names ctrl (the gesture chain of ticket 33 reads it). The start is the selection each
#: door begins from, and the cell is the diamond the pointer presses.
THE_PICKS = (
    ("replace", (), "'select_key', row='bone:7', frame=10", ("bone:7", 10, False)),
    ("add", ("'select_key', row='bone:7', frame=10",), "'select_key', row='bone:8', frame=20, mode='add'",
     ("bone:8", 20, True)),
    ("remove", ("'select_key', row='bone:7', frame=10", "'select_key', row='bone:8', frame=20, mode='add'"),
     "'select_key', row='bone:7', frame=10, mode='remove'", ("bone:7", 10, True)),
)


def the_band_of_keys():
    return [["bone:%d" % bone, frame] for bone in BONES for frame in FRAMES]


def the_calls_that_add_the_band():
    return ["'select_key', row='bone:%d', frame=%d'" % (BONES[0], FRAMES[0])] + \
           ["'select_key', row='bone:%d', frame=%d', mode='add'" % (bone, frame)
            for bone in BONES for frame in FRAMES if (bone, frame) != (BONES[0], FRAMES[0])]


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    before = argv[3] if len(argv) > 3 else None
    os.makedirs(shots, exist_ok=True)

    print("== one: the promise this build makes, and the one the build before it made")
    table = the_operator_table(exe)
    entry = the_select_key_entry(table)
    summary = entry["summary"]
    help_of_the_frame = the_help_of(entry, "frame")
    names = [one["name"] for one in entry["params"]]
    print("  schema:      " + table["schema"])
    print("  this build:  " + summary)
    print("  params:      " + json.dumps(names))
    print("  frame help:  " + help_of_the_frame)
    judge("the summary says the pick leaves the cursor where it stands", "leave the cursor where it stands" in summary,
          True)
    judge("the summary no longer promises to move the cursor to the key", "move the cursor to it" in summary, False)
    judge("the summary says the block of keys is the caller's set", "a hundred keys are a hundred calls" in summary,
          True)
    judge("the frame parameter says the number names a key and not a cursor",
          "not where the cursor goes" in help_of_the_frame, True)
    judge("the shape is row, frame and mode: no extend, no keys", names, ["row", "frame", "mode"])
    num = {"after": {"schema": table["schema"], "summary": summary, "params": names,
                     "frame_help": help_of_the_frame}}
    if before:
        was_table = the_operator_table(before)
        was = the_select_key_entry(was_table)
        print("  before this ticket: " + was["summary"])
        print("  params:             " + json.dumps([one["name"] for one in was["params"]]))
        judge("the build before this ticket promised the move", "move the cursor to it" in was["summary"], True)
        judge("the promise itself changed", was["summary"] == summary, False)
        judge("the shape shrank by the block of keys", [one["name"] for one in was["params"]],
              ["row", "frame", "mode", "extend"])
        judge("the schema number moved with the shape", [was_table["schema"] != table["schema"], table["schema"]],
              [True, "mmdm.api/6"])
        num["before"] = {"schema": was_table["schema"], "summary": was["summary"],
                         "params": [one["name"] for one in was["params"]]}
    NUMBERS["the_promise"] = num

    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        print("== the window: one model, three keyed bones, keys on frames 10, 20 and 30")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        for bone in BONES:
            call(window, "select_bone_%d" % bone, "'select_bone', index=%d" % bone)
            for frame in FRAMES:
                call(window, "keypose_%d_%d" % (bone, frame), "'keypose', bone=None, frame=%d" % frame)
        call(window, "time_display_with_keys", "'time_display', filter='with_keys'")
        call(window, "set_frame_%d" % STANDING, "'set_frame', frame=%d" % STANDING)
        shown = the_time_view(window, "time_view_before_any_pick")
        judge("the playhead stands on 5 to begin with", shown["frame"], STANDING)
        judge("no key is selected to begin with", pairs_of(shown), [])
        global THE_GRID
        THE_GRID = TheGrid(window)
        THE_GRID.note_the_view(shown)

        print("== two: one pick holds the key it names and leaves the playhead")
        first = call(window, "pick_bone_7_at_10", "'select_key', row='bone:7', frame=10")
        after = the_time_view(window, "time_view_after_the_first_pick")
        print("  select_key bone:7@10: held %s, playhead %s" % (json.dumps(pairs_of(after)), after["frame"]))
        judge("the pick holds the key it names", pairs_of(after), [["bone:7", 10]])
        judge("the pick leaves the playhead on 5", after["frame"], STANDING)
        judge("the answer names the frame the cursor stayed on", "the cursor stays on frame 5" in the_words(first), True)
        call(window, "pick_bone_8_at_20", "'select_key', row='bone:8', frame=20")
        second = the_time_view(window, "time_view_after_the_second_pick")
        judge("a second pick replaces the set and still leaves the playhead",
              [pairs_of(second), second["frame"]], [[["bone:8", 20]], STANDING])
        call(window, "set_frame_30", "'set_frame', frame=30")
        call(window, "pick_bone_9_at_10", "'select_key', row='bone:9', frame=10")
        third = the_time_view(window, "time_view_after_the_pick_under_30")
        judge("a pick under a playhead on 30 leaves it on 30",
              [pairs_of(third), third["frame"]], [[["bone:9", 10]], 30])
        NUMBERS["one_pick"] = {"held": pairs_of(after), "frame": after["frame"],
                               "under_30": {"held": pairs_of(third), "frame": third["frame"]},
                               "said": the_words(first)}

        print("== three: the two doors leave the same set and the same playhead")
        by_key_states = {}
        for name, start, through_key, through_pointer in THE_PICKS:
            for at, one in enumerate(start):
                call(window, "%s_start_%d" % (name, at), one)
            call(window, "%s_standing_%d" % (name, STANDING), "'set_frame', frame=%d" % STANDING)
            call(window, "%s_through_select_key" % name, through_key)
            by_key = the_time_view(window, "time_view_%s_through_select_key" % name)
            for at, one in enumerate(start):
                call(window, "%s_start_again_%d" % (name, at), one)
            call(window, "%s_standing_again_%d" % (name, STANDING), "'set_frame', frame=%d" % STANDING)
            the_cell(window, "%s_through_the_pointer" % name, *through_pointer)
            by_cell = the_time_view(window, "time_view_%s_through_the_pointer" % name)
            print("  %-8s select_key %s / playhead %s | pointer %s / playhead %s"
                  % (name, json.dumps(pairs_of(by_key)), by_key["frame"],
                     json.dumps(pairs_of(by_cell)), by_cell["frame"]))
            judge("the two doors agree on the %s pick" % name,
                  [pairs_of(by_key), the_main_of(by_key)], [pairs_of(by_cell), the_main_of(by_cell)])
            judge("neither door moves the playhead on the %s pick" % name,
                  [by_key["frame"], by_cell["frame"]], [STANDING, STANDING])
            NUMBERS["the_" + name + "_pick"] = {"select_key": {"held": pairs_of(by_key), "frame": by_key["frame"]},
                                                "pointer": {"held": pairs_of(by_cell), "frame": by_cell["frame"]}}
            by_key_states[name] = by_key

        print("== four: the band a drag lays, and the same block added key by key, are one set")
        a = THE_GRID.cell_point("bone:7", 10)
        d = THE_GRID.cell_point("bone:9", 30)
        pointer(window, "the_band_press", a, "press")
        pointer(window, "the_band_move", d, "move", held=True)
        pointer(window, "the_band_release", d, "release")
        banded = the_time_view(window, "time_view_after_the_band")
        call(window, "standing_before_the_adds", "'set_frame', frame=%d" % STANDING)
        for at, one in enumerate(the_calls_that_add_the_band()):
            call(window, "add_the_block_%d" % at, one)
        added = the_time_view(window, "time_view_after_the_adds")
        print("  the band: %s / playhead %s | added key by key: %s / playhead %s"
              % (json.dumps(pairs_of(banded)), banded["frame"], json.dumps(pairs_of(added)), added["frame"]))
        judge("the band lays every key of the block", pairs_of(banded), the_band_of_keys())
        judge("the keys added one by one are the same block", pairs_of(added), pairs_of(banded))
        judge("and the same key of them is the main one",
              [the_main_of(added), the_anchor_of(added)], [the_main_of(banded), the_anchor_of(banded)])
        judge("neither the band nor the nine adds moves the playhead: both leave it on 5",
              [added["frame"], banded["frame"]], [STANDING, STANDING])
        refused = call(window, "the_block_as_one_parameter", "'select_key', row='bone:9', frame=30, extend='on'")
        print("  select_key with extend: %s" % the_words(refused)[:180])
        judge("a block named as one parameter is refused by name: the shape has no extend",
              [refused.get("ok"), "has no parameter --extend" in the_words(refused)], [None, True])
        NUMBERS["a_block"] = {"band": {"held": pairs_of(banded), "frame": banded["frame"]},
                              "added": {"held": pairs_of(added), "frame": added["frame"],
                                        "main": the_main_of(added), "anchor": the_anchor_of(added),
                                        "calls": len(the_calls_that_add_the_band())},
                              "extend_said": the_words(refused)[:300]}

        print("== five: the frame still moves on the calls that name one, and the key set stays")
        held_before = pairs_of(the_time_view(window, "held_before_set_frame"))
        call(window, "set_frame_12", "'set_frame', frame=12")
        moved = the_time_view(window, "time_view_after_set_frame")
        print("  set_frame 12: playhead %s, held %s" % (moved["frame"], json.dumps(pairs_of(moved))))
        judge("set_frame still moves the playhead, to 12", moved["frame"], 12)
        judge("set_frame leaves the key set alone", pairs_of(moved), held_before)
        call(window, "the_frame_box", "'time_frame', text='7'")
        boxed = the_time_view(window, "time_view_after_the_frame_box")
        judge("the frame box still moves the playhead, to 7", boxed["frame"], 7)
        NUMBERS["the_frame_moves"] = {"set_frame": {"frame": moved["frame"], "held": pairs_of(moved)},
                                      "frame_box": boxed["frame"]}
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
