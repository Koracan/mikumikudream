"""Ticket 23's readings in one real window: the drag that comes back.

Five orders of the two keyboard drags (g and r), each driven through the window's own key entry and the
viewport's own pointer entry, and the pose read after every drag. The invariant: a drag begins where the
last one left the pose, so after the second drag both numbers are the ones their own drags left.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/23/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/23 build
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
#   The left arm: a bone no IK chain drives at this frame, so Return writes its key (the legs are IK at frame 0).
BONE = 13
ORDERS = (("g", "g"), ("g", "r"), ("r", "g"), ("r", "r"), ("g", "r", "g"))
EPS = 1e-4

READING = []
CHECKS = []


def call(window, name, expression, timeout=120.0):
    answer = window.call(expression, timeout=timeout)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got, ensure_ascii=False)))


def pointer(window, name, at, phase):
    return call(window, name, "'viewport_pointer', phase='%s', x=%r, y=%r" % (phase, float(at[0]), float(at[1])))


def the_pose(window, name):
    answer = call(window, name + "_pose", "'properties'")
    pose = (answer.get("data") or {}).get("pose") or {}
    return {"translation": pose.get("translation"), "rotation": pose.get("rotation"),
            "ok": pose.get("ok"), "problem": pose.get("problem", "")}


def the_pixel_of(window, name, bone):
    answer = call(window, name + "_pixel", "'pixel_of', bone=%d" % bone)
    data = answer.get("data") or {}
    if not answer.get("ok") or data.get("pixel_x") is None:
        return None
    return (data["pixel_x"], data["pixel_y"])


def moved(from_here, to_there):
    if from_here is None or to_there is None:
        return None
    return any(abs(a - b) > EPS for a, b in zip(from_here, to_there))


def same(from_here, to_there):
    if from_here is None or to_there is None:
        return None
    return all(abs(a - b) <= EPS for a, b in zip(from_here, to_there))


def a_drag(window, name, key, start, delta):
    """One keyboard drag the way a hand makes it: stand on the pixel, press the key, walk the pointer, press left."""
    pointer(window, name + "_stand", start, "move")
    keyed = call(window, name + "_key", "'window_key', key='%s'" % key)
    end = (start[0] + delta[0], start[1] + delta[1])
    for at in (1, 2, 3):
        on_the_way = (start[0] + delta[0] * at / 3.0, start[1] + delta[1] * at / 3.0)
        pointer(window, name + "_move_%d" % at, on_the_way, "move")
    ended = pointer(window, name + "_end", end, "press")
    landed = (keyed.get("data") or {}).get("landed")
    return {"key": key, "start": list(start), "end": list(end), "landed": landed,
            "key_answer": (keyed.get("data") or {}),
            "end_answer": (ended.get("data") or {})}


def the_undo(window, name):
    answer = call(window, name + "_state", "'state'")
    data = answer.get("data") or {}
    return {"undo_depth": data.get("undo_depth"), "undo_cursor": data.get("undo_cursor")}


def the_order(window, name, order, start_pixel, base):
    """One order of drags, each measured after it: what it left, and what the drag before it had left."""
    left = {"translation": base["translation"], "rotation": base["rotation"]}
    steps = []
    pixel = start_pixel
    for at, key in enumerate(order):
        channel = "translation" if key == "g" else "rotation"
        other = "rotation" if key == "g" else "translation"
        here = a_drag(window, "%s_%d_%s" % (name, at, key), key, pixel, (80.0, 0.0) if key == "g" else (0.0, 80.0))
        pose = the_pose(window, "%s_%d_%s" % (name, at, key))
        kept = same(left[other], pose[other]) if left[other] is not None else True
        step = {"drag": at + 1, "key": key, "pose": pose, "the_other_number_it_kept": kept,
                "the_number_before": left[channel], "the_number_now": pose[channel], "landed": here["landed"]}
        print("  drag %d %s: translation=%s rotation=%s keeps the %s=%s: %s"
              % (at + 1, key, pose["translation"], pose["rotation"], other, left[other],
                 "yes" if kept else "NO"))
        steps.append(step)
        left[channel] = pose[channel]
    return steps


def main(argv):
    exe = argv[0] if argv else os.path.join("build", "mmdm_gui.exe")
    out = argv[1] if len(argv) > 1 else HERE
    data_root = os.path.abspath(argv[2]) if len(argv) > 2 else os.path.abspath(os.path.dirname(os.path.abspath(exe)))
    os.makedirs(out, exist_ok=True)
    port_file = os.path.join(data_root, "config", "control-port.json")
    if os.path.isfile(port_file):
        os.remove(port_file)
    window = TheWindow(exe, platform="windows", data_root=data_root)
    results = {"exe": os.path.abspath(exe), "data_root": data_root, "orders": {}, "undo": {}, "log": {}}
    try:
        print("== the window, the model, the bone")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "select_bone", "'select_bone', index=%d" % BONE)
        size = call(window, "window_again", "'window'").get("data") or {}
        print("  the viewport is %sx%s" % (size.get("viewport_width"), size.get("viewport_height")))
        base = the_pose(window, "base")
        print("  the bone stands at translation=%s rotation=%s" % (base["translation"], base["rotation"]))
        judge("the pose is the one the keys say", base["ok"], True)
        width = size.get("viewport_width") or 716
        height = size.get("viewport_height") or 537
        bone_pixel = the_pixel_of(window, "base", BONE) or (width / 2.0, height / 2.0)
        #   The hand stands off the pivot: a rotate drag begun exactly on the pivot has no angle to measure from.
        start = (min(max(bone_pixel[0] + 30.0, 4.0), width - 4.0), min(max(bone_pixel[1] - 30.0, 4.0), height - 4.0))
        print("  the bone stands on pixel %s; the hand stands on %s" % (bone_pixel, start))

        for order in ORDERS:
            name = "".join(order)
            print("== the order %s" % ",".join(order))
            call(window, name + "_reset", "'viewport_key', key='escape'")
            back = the_pose(window, name + "_base")
            judge("the pose is back on the keys before the order %s" % name,
                  [same(back["translation"], base["translation"]), same(back["rotation"], base["rotation"])],
                  [True, True])
            steps = the_order(window, name, order, start, back)
            results["orders"][name] = {"order": list(order), "base": back, "steps": steps}
            first = steps[0]
            judge("the first drag %s moved the %s" % (order[0], "translation" if order[0] == "g" else "rotation"),
                  moved(first["the_number_before"] if first["the_number_before"] is not None else
                        (base["translation"] if order[0] == "g" else base["rotation"]), first["the_number_now"]),
                  True)
            last = steps[-1]
            judge("the last drag of %s kept what the drag before it left" % name, last["the_other_number_it_kept"],
                  True)
            judge("the last drag of %s moved its own number" % name,
                  moved(last["the_number_before"], last["the_number_now"]), True)

        print("== the drag that is still running when the other key comes")
        #   Not one of the five orders: a drag nobody finished. The key table's own rule is that the drag that runs
        #   is dropped before the other one begins, so this is read and reported, not judged.
        call(window, "running_reset", "'viewport_key', key='escape'")
        pointer(window, "running_stand", start, "move")
        call(window, "running_g", "'window_key', key='g'")
        pointer(window, "running_g_move", (start[0] + 40.0, start[1]), "move")
        during_g = the_pose(window, "running_during_g")
        call(window, "running_r", "'window_key', key='r'")
        pointer(window, "running_r_move", (start[0] + 40.0, start[1] + 80.0), "move")
        during_r = the_pose(window, "running_during_r")
        pointer(window, "running_end", (start[0] + 40.0, start[1] + 80.0), "press")
        after_r = the_pose(window, "running_after_r")
        print("  the g drag held translation=%s; after r came: translation=%s rotation=%s"
              % (during_g["translation"], after_r["translation"], after_r["rotation"]))
        results["the_running_drag"] = {"during_g": during_g, "during_r": during_r, "after_r": after_r,
                                       "kept_the_g": same(during_g["translation"], after_r["translation"])}
        call(window, "running_reset_again", "'viewport_key', key='escape'")

        print("== the undo stack: two drags, then one Return")
        call(window, "undo_reset", "'viewport_key', key='escape'")
        before = the_undo(window, "undo_before")
        print("  before the drags: %s" % before)
        g_step = a_drag(window, "undo_g", "g", start, (80.0, 0.0))
        r_step = a_drag(window, "undo_r", "r", start, (0.0, 80.0))
        between = the_undo(window, "undo_between")
        print("  after the two drags, before Return: %s" % between)
        the_two = the_pose(window, "undo_the_two")
        print("  the pose the two drags hold: translation=%s rotation=%s"
              % (the_two["translation"], the_two["rotation"]))
        written = call(window, "undo_keypose", "'keypose', bone=None, frame=-1")
        after = the_undo(window, "undo_after")
        print("  after Return: %s" % after)
        undo = call(window, "undo_once", "'undo'")
        undone = the_pose(window, "undo_the_pose_after_one_undo")
        print("  one undo later: translation=%s rotation=%s" % (undone["translation"], undone["rotation"]))
        results["undo"] = {"before": before, "after_the_two_drags": between, "after_return": after,
                           "the_two_drags_hold": the_two, "one_undo_later": undone,
                           "keypose_ok": (written.get("data") or written).get("ok"),
                           "undo_ok": (undo.get("data") or undo).get("ok")}
        judge("the two drags write no edit of their own", between, before)
        judge("one Return writes one edit", (after["undo_depth"] or 0) - (before["undo_depth"] or 0), 1)
        judge("one undo takes both drags away",
              [same(undone["translation"], base["translation"]), same(undone["rotation"], base["rotation"])],
              [True, True])
    finally:
        rc = window.close()
    log_path = os.path.join(data_root, "gui.log")
    lines = []
    if os.path.isfile(log_path):
        with open(log_path, "rb") as handle:
            lines = handle.read().decode("utf-8", "replace").splitlines()
        shutil.copyfile(log_path, os.path.join(out, "gui.log"))
    results["log"] = {"lines": len(lines), "fail": [line for line in lines if line.startswith("[FAIL]")]}
    print("== the log, %d lines" % len(lines))
    for line in results["log"]["fail"][:6]:
        print("    %s" % line[:200])
    judge("no line is a failure", results["log"]["fail"], [])
    with open(os.path.join(out, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "results": results, "calls": READING, "checks": CHECKS}, handle,
                  indent=1, ensure_ascii=False)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"], ensure_ascii=False),
                                                  json.dumps(one["want"], ensure_ascii=False)))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
