#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""存一份工程、读回来，模型还站在同一处。

一份把模型摆过位置的工程按两种编码各存一次，另起的会话读回来，两帧上每一根骨的世界矩阵与存之前逐位对得上；
读回来的模型那一行仍只有号、引用与动作，位置仍在动作里那条根骨的键上——工程里没有第二处说它站在哪。
"""
import copy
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
import tmp_root                                     # noqa: E402
from control_port_support import run_code           # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t153-a-project-remembers-where-the-model-stands")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MARK = "[T153] "
TOLERANCE = 1e-6
REST_FRAME = 0
PLACED_FRAME = 30
PLACED_AT = [1.5, -2.0, 3.25]
ENCODINGS = ("text", "binary")

CALLS = """
import json

import mmdm


def call(_operator, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(_operator, **params).get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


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


def at(frame, path):
    call("set_frame", frame=frame)
    return bones(path)
"""

BUILD = CALLS + """
out = {"new": call("new_project"), "physics": call("switch_physics", on=False),
       "add": call("add_model", path=__MODEL__), "row": call("select_row", row="model:0")}
out["rest"] = call("motion_set_key", name=__ROOT__, frame=__REST__, translation=[0.0, 0.0, 0.0])
out["placed"] = call("motion_set_key", name=__ROOT__, frame=__PLACED__, translation=__PLACED_AT__)
out["rest_bones"], out["rest_dump"] = at(__REST__, __REST_OUT__)
out["placed_bones"], out["placed_dump"] = at(__PLACED__, __PLACED_OUT__)
out["save"] = [call("save_project", path=path, encoding=__ENCODING__) for path in (__TEXT__, __BINARY__)]
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

REOPEN = CALLS + """
out = {"new": call("new_project"), "profile": call("set_profile", profile="none")}
out["open"] = call("open_project", path=__PROJECT__)
out["row"] = call("select_row", row="model:0")
out["rest_bones"], out["rest_dump"] = at(__REST__, __REST_OUT__)
out["placed_bones"], out["placed_dump"] = at(__PLACED__, __PLACED_OUT__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

VALUES = {"__REST__": REST_FRAME, "__PLACED__": PLACED_FRAME, "__PLACED_AT__": PLACED_AT}


def a_script(text, **values):
    body = text.replace("__MARK__", repr(MARK))
    for name, value in VALUES.items():
        body = body.replace(name, repr(value))
    for name, value in values.items():
        body = body.replace("__%s__" % name, repr(value))
    return body


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading: %s" % (what, fold(json.dumps(answer))))


def the_root_bone(path=MODEL):
    """资产自己说它是根骨的那一根：父索引为负一的骨。"""
    parsed = fixture_bytes.pmx(fixture_bytes.read_bytes(path))
    roots = [bone["name"] for bone in parsed["bones"] if bone["parent"] < 0]
    if len(roots) != 1:
        raise AssertionError("%s carries %d root bone(s): this criterion judges a model with exactly one"
                             % (os.path.basename(path), len(roots)))
    return roots[0]


def the_arm():
    os.makedirs(TMP, exist_ok=True)
    home = os.path.join(TMP, "one-model")
    os.makedirs(home, exist_ok=True)
    project = dict((encoding, os.path.join(home, "placed-%s.mmmproject" % encoding)) for encoding in ENCODINGS)
    paths = {}
    for tag in ("built-rest", "built-placed"):
        paths[tag] = os.path.join(home, tag + ".jsonl")
    for encoding in ENCODINGS:
        for tag in ("rest", "placed"):
            paths[encoding + "-" + tag] = os.path.join(home, "%s-%s.jsonl" % (encoding, tag))
    for stale in list(paths.values()) + list(project.values()):
        if os.path.isfile(stale):
            os.remove(stale)
    arm = {"root": the_root_bone(), "project": project}
    host = PortOnAHostWithNoWindow(label="t153-one-model")
    try:
        arm["built"] = ran(host, a_script(BUILD, MODEL=MODEL, ROOT=arm["root"], REST_OUT=paths["built-rest"],
                                          PLACED_OUT=paths["built-placed"], TEXT=project["text"],
                                          BINARY=project["binary"], ENCODING=ENCODINGS[0]), "the save session")
        for encoding in ENCODINGS:
            arm[encoding] = ran(host, a_script(REOPEN, PROJECT=project[encoding],
                                               REST_OUT=paths[encoding + "-rest"],
                                               PLACED_OUT=paths[encoding + "-placed"]),
                                "the session that opens the %s project" % encoding)
    finally:
        host.close()
    return arm


_ARM = {}


def the_read():
    if "arm" not in _ARM:
        _ARM["arm"] = the_arm()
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


def rounded(place):
    return [round(value, 6) for value in place]


def the_worst_gap(one, other):
    if sorted(one) != sorted(other):
        return None
    worst = 0.0
    for name in one:
        worst = max(worst, max(abs(a - b) for a, b in zip(one[name], other[name])))
    return worst


def round_trip_problems(arm):
    problems = []
    for key in ("new", "physics", "add", "row", "rest", "placed"):
        if refused(arm["built"], key):
            problems.append("the save session: %s" % refused(arm["built"], key))
    for key in ("rest_bones", "placed_bones"):
        if not arm["built"].get(key):
            problems.append("the save session: %s is empty, so there is nothing to compare with" % key)
    if problems:
        return problems
    for encoding in ENCODINGS:
        reading = arm[encoding]
        for key in ("new", "profile", "open", "row"):
            if refused(reading, key):
                problems.append("the %s project: %s" % (encoding, refused(reading, key)))
        if problems:
            continue
        for frame in ("rest", "placed"):
            got = reading.get(frame + "_bones") or {}
            wanted = arm["built"].get(frame + "_bones") or {}
            if not got:
                problems.append("the %s project: the bones of frame %s are empty" % (encoding, frame))
                continue
            worst = the_worst_gap(got, wanted)
            if worst is None:
                problems.append("the %s project: frame %s carries %d bone(s) where the saved document carries %d"
                                % (encoding, frame, len(got), len(wanted)))
            elif worst > TOLERANCE:
                problems.append("the %s project: frame %s came back %g away from where it was saved (bone %r stands"
                                " at %r, the saved one at %r)"
                                % (encoding, frame, worst, arm["root"],
                                   rounded(got.get(arm["root"], [0.0] * 12)),
                                   rounded(wanted.get(arm["root"], [0.0] * 12))))
    return problems


def the_saved_row(arm):
    with open(arm["project"]["text"], encoding="utf-8") as handle:
        return json.load(handle)["project"]["scene"]["models"][0]


def one_place_problems(arm):
    """读回来的工程里，位置仍只在动作里那条键上。"""
    problems = []
    if not os.path.isfile(arm["project"]["text"]):
        return ["no text project was written at all: %r" % arm["project"]["text"]]
    row = the_saved_row(arm)
    if sorted(row) != ["identity", "motion", "reference"]:
        problems.append("the model row of the saved project carries %r: a place of its own has no cell in it"
                        % (sorted(row),))
    tracks = dict((track["name"], track) for track in row["motion"]["bone_tracks"])
    if arm["root"] not in tracks:
        return problems + ["the saved project carries no track for the root bone %r: nothing in it says where the"
                           " model stands" % arm["root"]]
    keys = dict((key["frame"], key["translation"]) for key in tracks[arm["root"]]["keys"])
    if sorted(keys) != [REST_FRAME, PLACED_FRAME]:
        problems.append("the root bone's track carries keys at %r, not at the two frames that were written"
                        % (sorted(keys),))
    elif max(abs(a - b) for a, b in zip(keys[PLACED_FRAME], PLACED_AT)) > TOLERANCE:
        problems.append("the root bone's key at frame %d carries %r where the write gave %r"
                        % (PLACED_FRAME, keys[PLACED_FRAME], PLACED_AT))
    return problems


class AProjectRemembersWhereTheModelStandsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_read()

    def test_the_same_document_opened_again_stands_in_the_same_place(self):
        problems = round_trip_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "root bone %r: saved at %r on frame %d, read back from the text project at %r and from the binary"
              " project at %r"
              % (self.arm["root"], rounded(self.arm["built"]["placed_bones"][self.arm["root"]][3:12:4]), PLACED_FRAME,
                 rounded(self.arm["text"]["placed_bones"][self.arm["root"]][3:12:4]),
                 rounded(self.arm["binary"]["placed_bones"][self.arm["root"]][3:12:4])))

    def test_the_place_the_file_keeps_is_the_key_in_the_motion(self):
        problems = one_place_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "the saved model row is %r and its root bone's key at frame %d carries %r"
              % (sorted(the_saved_row(self.arm)), PLACED_FRAME, PLACED_AT))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数：读回来站在静置位置，或者文件里多出一格位置，这两条都要红。"""

    def setUp(self):
        self.arm = copy.deepcopy(the_read())
        self.assertEqual(round_trip_problems(self.arm), [], "the control arm is not green")
        self.assertEqual(one_place_problems(self.arm), [], "the control arm is not green")

    def test_a_document_that_came_back_at_rest_is_red(self):
        self.arm["text"]["placed_bones"] = copy.deepcopy(self.arm["built"]["rest_bones"])
        problems = round_trip_problems(self.arm)
        self.assertTrue(problems, "读回来站在静置位置，这条被接受了")
        self.assertIn("the text project", " ".join(problems))
        print(MARK + "counter-proof (the text project came back at rest): %s" % problems[0][:220])

    def test_a_project_that_lost_a_bone_is_red(self):
        dropped = self.arm["root"]
        self.arm["binary"]["placed_bones"].pop(dropped, None)
        problems = round_trip_problems(self.arm)
        self.assertTrue(problems, "读回来的工程少了一根骨，这条被接受了")
        self.assertIn("the binary project", " ".join(problems))
        print(MARK + "counter-proof (a bone did not come back): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
