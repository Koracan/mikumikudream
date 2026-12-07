#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一件事：一次多骨手势把一份有两根根骨的模型摆到位，落成的是每根自己的键。
"""一份模型不止一根根骨时，摆它不需要新的概念：选中那两根，拖一次，回车一次。

拖的是那一份模型自己的一套骨（这里是真的 miku：206 根骨，父索引为负一的有两根），手柄与键位都是窗口里本来就有的
那一套。一次手势落一条键到每一根选中的根骨上，两根的键带同一个世界位移（它们都没有父骨，所以同一个位移就是同样的
键空间数）；同一手势只选中一根时，只有那一根落键——落几根由选择说，不由根骨数说。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes                                # noqa: E402
import ground_truth as gt                           # noqa: E402
import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402

TMP = tmp_root.tmp_dir("t155-two-root-bones-take-one-gesture")
MARK = "[T155] "
TOLERANCE = 1e-5
FRAME = 0

ARM = """
import json

import mmdm

MODEL = __MODEL__
ROOTS = __ROOTS__
BOTH = __BOTH__
AT = __AT__
OUT = __OUT__


def call(_operator, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(_operator, **params).get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def at(x, y, phase, button=None):
    params = {"at": "%d,%d" % (x, y), "phase": phase}
    if button:
        params["button"] = button
    return call("window_pointer", **params)


def bones(path):
    written = call("dump_bones", output=path)
    rows = {}
    if not written["ok"]:
        return rows, written
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            one = json.loads(line)
            rows[one["bone"]] = one["m"]
    return rows, written


out = {"new": call("new_project"), "physics": call("switch_physics", on=False),
       "add": call("add_model", path=MODEL), "model": call("select_row", row="model:0")}
out["frame"] = call("set_frame", frame=__FRAME__)
out["rest_bones"], out["rest_dump"] = bones(OUT + ".rest.jsonl")
rows = []
for number, name in enumerate(ROOTS):
    if not BOTH and number > 0:
        continue
    rows.append(call("select_row", row="bone:%d" % number, mode="replace" if number == 0 else "add"))
out["selected"] = rows
out["selection"] = call("state")
out["hover"] = at(AT[0], AT[1], "move")
out["grab"] = call("window_key", key="g")
out["first_move"] = at(AT[0] + 40, AT[1], "move", "left")
out["press"] = at(AT[0] + 40, AT[1], "press", "left")
out["grab_again"] = call("window_key", key="g")
out["second_move"] = at(AT[0] + 80, AT[1], "move", "left")
out["held"] = call("properties")
out["land"] = call("keypose", bone=None, frame=__FRAME__)
out["keys"] = [call("motion_key", name=name, frame=__FRAME__) for name in ROOTS]
out["placed_bones"], out["placed_dump"] = bones(OUT + ".placed.jsonl")
out["state"] = call("state")
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def a_script(model, roots, both, out):
    body = ARM.replace("__MARK__", repr(MARK))
    body = body.replace("__MODEL__", repr(model)).replace("__ROOTS__", repr(list(roots)))
    body = body.replace("__BOTH__", repr(both)).replace("__AT__", repr([400, 300]))
    body = body.replace("__OUT__", repr(out)).replace("__FRAME__", repr(FRAME))
    return body


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_two_root_bones():
    """真的那一份 miku 自己说它有两根根骨：父索引为负一的那两根。"""
    path = gt.require_miku()
    parsed = fixture_bytes.pmx(fixture_bytes.read_bytes(path))
    roots = [(bone["index"], bone["name"]) for bone in parsed["bones"] if bone["parent"] < 0]
    if len(roots) != 2:
        raise AssertionError("%s carries %d root bone(s): this criterion judges a model that carries two"
                             % (os.path.basename(path), len(roots)))
    return path, roots, len(parsed["bones"])


def the_windows():
    model, roots, bones_in_it = the_two_root_bones()
    os.makedirs(TMP, exist_ok=True)
    arm = {"model": model, "roots": roots, "bones": bones_in_it, "cases": {}}
    for name, both in (("both roots", True), ("one root", False)):
        label = "t155-the-%s-gesture" % name.replace(" ", "-")
        home = os.path.join(TMP, name.replace(" ", "-"))
        os.makedirs(home, exist_ok=True)
        window = Port(label=label)
        try:
            if window.port is None:
                raise AssertionError("the window that drags %s opened no control port at all: %s"
                                     % (name, " / ".join(window.lines[-20:])))
            answer = run_code(window.port, a_script(model, [bone for _index, bone in roots], both,
                                                    os.path.join(home, "bones")))
            if answer.get("status") != "ok":
                raise AssertionError("the window script for %s did not run: %s" % (name, fold(json.dumps(answer))))
            reading = None
            for line in (answer.get("stdout") or "").splitlines():
                if line.startswith(MARK):
                    reading = json.loads(line[len(MARK):])
            if reading is None:
                raise AssertionError("the window script for %s printed no reading: %s"
                                     % (name, fold(json.dumps(answer))))
            arm["cases"][name] = reading
        finally:
            window.close()
    return arm


_ARM = {}


def the_read():
    if "arm" not in _ARM:
        _ARM["arm"] = the_windows()
    return _ARM["arm"]


def refused(reading, *keys):
    held = reading
    for key in keys:
        if not isinstance(held, dict) or key not in held:
            return "%s is missing" % ".".join(keys)
        held = held[key]
    if isinstance(held, dict) and held.get("ok") is False:
        return "%s refused: %s" % (".".join(keys), held.get("error") or held.get("text"))
    return None


def a_place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def rounded(values):
    return [round(value, 6) for value in values]


def gap(one, other):
    return max(abs(a - b) for a, b in zip(one, other))


def the_key_of(reading, number):
    keys = reading.get("keys") or []
    if number >= len(keys):
        return {}
    return (keys[number] or {}).get("data") or {}


def the_written_rows(reading):
    land = (reading.get("land") or {}).get("data") or {}
    return [row for row in (land.get("rows") or []) if row.get("kind") == "bone"]


def one_gesture_problems(arm):
    """一次手势，每一根选中的根骨各落一条自己的键。"""
    problems = []
    roots = [name for _index, name in arm["roots"]]
    for name in ("both roots", "one root"):
        reading = arm["cases"][name]
        for key in ("new", "physics", "add", "model", "frame", "hover", "grab", "first_move", "press",
                    "grab_again", "second_move", "held", "land"):
            if refused(reading, key):
                problems.append("the %s gesture: %s" % (name, refused(reading, key)))
        selected = (reading.get("selection") or {}).get("data") or {}
        wanted = roots if name == "both roots" else roots[:1]
        if selected.get("selected_bones") != wanted:
            problems.append("the %s gesture was dragged over %r where this arm selects %r: the selection, not the"
                            " root count, says which bones a drag moves"
                            % (name, selected.get("selected_bones"), wanted))
    if problems:
        return problems
    both = arm["cases"]["both roots"]
    rows = the_written_rows(both)
    if [row.get("name") for row in rows] != roots:
        problems.append("one gesture over both root bones landed rows %r, not one row per root bone %r"
                        % ([row.get("name") for row in rows], roots))
    if any(row.get("held") is not True for row in rows):
        problems.append("a row the multi-bone gesture selected was not written from the candidate it holds: %r"
                        % (rows,))
    held = ((both.get("held") or {}).get("data") or {}).get("pose") or {}
    if not held.get("translation"):
        problems.append("the gesture held no translation at all: %s" % fold(json.dumps(both.get("held"))))
    translations = []
    for number, name in enumerate(roots):
        key = the_key_of(both, number)
        if key.get("found") is not True:
            problems.append("the root bone %r carries no key at frame %d after the gesture that selected it"
                            % (name, FRAME))
            continue
        if key.get("records") != 1:
            problems.append("the root bone %r carries %r key(s) at frame %d where one gesture writes one"
                            % (name, key.get("records"), FRAME))
        translations.append(key.get("translation") or [])
    if len(translations) == len(roots) and len(roots) == 2:
        if gap(translations[0], [0.0, 0.0, 0.0]) <= TOLERANCE:
            problems.append("the root bone %r came out of the gesture at the rest numbers %r: nothing was placed"
                            % (roots[0], translations[0]))
        if gap(translations[0], translations[1]) > TOLERANCE:
            problems.append("the two root bones of one gesture carry %r and %r: one drag over two bones that both"
                            " have no parent is one displacement" % (rounded(translations[0]),
                                                                    rounded(translations[1])))
        if held.get("translation") and gap(translations[0], held["translation"]) > TOLERANCE:
            problems.append("the gesture held the translation %r and the keys carry %r: the row a drag holds and the"
                            " key it lands are not the same numbers"
                            % (rounded(held["translation"]), rounded(translations[0])))
    rest = both.get("rest_bones") or {}
    placed = both.get("placed_bones") or {}
    for number, name in enumerate(roots):
        if name not in rest or name not in placed:
            problems.append("the bones of the two frames carry no %r at all" % name)
            continue
        moved_by = [a - b for a, b in zip(a_place(placed[name]), a_place(rest[name]))]
        key = the_key_of(both, number).get("translation") or moved_by
        if gap(moved_by, key) > TOLERANCE:
            problems.append("after the gesture the root bone %r stands %r away from where it stood, and its own key"
                            " carries %r: the key is not what places it"
                            % (name, rounded(moved_by), rounded(key)))
    return problems


def one_root_problems(arm):
    """同一手势只选中一根时，只有那一根落键：落几根由选择说。"""
    problems = []
    roots = [name for _index, name in arm["roots"]]
    reading = arm["cases"]["one root"]
    rows = the_written_rows(reading)
    if [row.get("name") for row in rows] != roots[:1]:
        problems.append("one gesture over one selected root bone landed rows %r, not the one row it selected"
                        % ([row.get("name") for row in rows],))
    if the_key_of(reading, 0).get("found") is not True:
        problems.append("the selected root bone %r carries no key after the gesture" % roots[0])
    if the_key_of(reading, 1).get("found") is True:
        problems.append("the root bone %r that the gesture did not select carries a key: a drag writes bones it was"
                        " not handed" % roots[1])
    return problems


class TwoRootBonesTakeOneGestureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_read()

    def test_one_gesture_lands_one_key_on_each_root_bone(self):
        problems = one_gesture_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        names = [name for _index, name in self.arm["roots"]]
        print(MARK + "%d bone(s), %d of them root bones %r: one drag over both landed %r and %r"
              % (self.arm["bones"], len(names), names,
                 rounded(the_key_of(self.arm["cases"]["both roots"], 0).get("translation") or []),
                 rounded(the_key_of(self.arm["cases"]["both roots"], 1).get("translation") or [])))

    def test_the_same_gesture_over_one_root_lands_one_key(self):
        self.assertEqual(one_gesture_problems(self.arm), [], "the control arm the two arms are read against moved")
        problems = one_root_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "the same drag over one selected root bone landed %r only"
              % ([row.get("name") for row in the_written_rows(self.arm["cases"]["one root"])],))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数：只落了一根、或者两根的键不是同一次手势的数，这两条都要红。"""

    def setUp(self):
        import copy
        self.arm = copy.deepcopy(the_read())
        self.assertEqual(one_gesture_problems(self.arm), [], "the control arm is not green")

    def test_a_gesture_that_landed_one_root_alone_is_red(self):
        second = self.arm["roots"][1][1]
        self.arm["cases"]["both roots"]["keys"][1]["data"]["found"] = False
        problems = one_gesture_problems(self.arm)
        self.assertTrue(problems, "两根选中的根骨只落了一根，这条被接受了")
        self.assertIn(second, " ".join(problems))
        print(MARK + "counter-proof (one root bone alone): %s" % problems[0][:220])

    def test_two_bones_that_moved_apart_are_red(self):
        self.arm["cases"]["both roots"]["keys"][1]["data"]["translation"] = [7.0, 0.0, 0.0]
        problems = one_gesture_problems(self.arm)
        self.assertTrue(problems, "一次手势让两根没有父骨的根骨走了两段，这条被接受了")
        self.assertIn("one displacement", " ".join(problems))
        print(MARK + "counter-proof (two displacements): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
