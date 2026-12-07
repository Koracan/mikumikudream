#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把模型挪到位只有一条路：给它根骨写一条键。

同一个会话里先读一份没有键的姿态，再给根骨写两条键（静置位置一条、PlacedAt 一条）：导出预览在那一帧把模型放在
"它自己站着的地方加上键里的平移"上，烘焙产物在那一帧也把它放在同一处。工程文件里模型那一行只有号、引用与动作
三格；把一格模型级的位置塞回文件里，模型站的地方一个字节都不变——文件里说位置的地方只有动作里那条键。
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

import fixture_bytes                                            # noqa: E402
import tmp_root                                                 # noqa: E402
from control_port_support import run_code, wait_for_the_export  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

TMP = tmp_root.tmp_dir("t152-placing-a-model-is-its-root-bone")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MARK = "[T152] "
TOLERANCE = 1e-5
REST_AT = [0.0, 0.0, 0.0]
REST_FRAME = 0
PLACED_FRAME = 30
PLACED_AT = [1.5, -2.0, 3.25]
SOMEWHERE_ELSE = [9.0, -9.0, 4.5]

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

PREVIEW = CALLS + """
out = {"new": call("new_project"), "physics": call("switch_physics", on=False),
       "add": call("add_model", path=__MODEL__), "row": call("select_row", row="model:0")}
out["still_bones"], out["still_dump"] = at(__REST__, __STILL_OUT__)
out["rest"] = call("motion_set_key", name=__ROOT__, frame=__REST__, translation=__REST_AT__)
out["placed"] = call("motion_set_key", name=__ROOT__, frame=__PLACED__, translation=__PLACED_AT__)
out["rest_bones"], out["rest_dump"] = at(__REST__, __REST_OUT__)
out["placed_bones"], out["placed_dump"] = at(__PLACED__, __PLACED_OUT__)
out["save"] = call("save_project", path=__PROJECT__, encoding="text")
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

BAKE = CALLS + """
out = {"new": call("new_project"), "physics": call("switch_physics", on=False),
       "add": call("add_model", path=__MODEL__), "row": call("select_row", row="model:0")}
out["rest"] = call("motion_set_key", name=__ROOT__, frame=__REST__, translation=__REST_AT__)
out["placed"] = call("motion_set_key", name=__ROOT__, frame=__PLACED__, translation=__PLACED_AT__)
out["bake"] = call("export_baked_vmd", paths=[__PRODUCT__], first_frame=__REST__, last_frame=__PLACED__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

READ_BACK = CALLS + """
out = {"new": call("new_project"), "profile": call("set_profile", profile="none"),
       "add": call("add_model", path=__MODEL__), "row": call("select_row", row="model:0")}
out["zero"] = call("set_frame", frame=__REST__)
out["open"] = call("open_motion", path=__PRODUCT__)
out["rest_bones"], out["rest_dump"] = at(__REST__, __REST_OUT__)
out["placed_bones"], out["placed_dump"] = at(__PLACED__, __PLACED_OUT__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

OPEN_THE_FILE = CALLS + """
out = {"new": call("new_project"), "profile": call("set_profile", profile="none")}
out["open"] = call("open_project", path=__PROJECT__)
out["row"] = call("select_row", row="model:0")
out["placed_bones"], out["placed_dump"] = at(__PLACED__, __PLACED_OUT__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

VALUES = {"__REST__": REST_FRAME, "__PLACED__": PLACED_FRAME, "__REST_AT__": REST_AT, "__PLACED_AT__": PLACED_AT}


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


def a_place(matrix):
    """一根骨的世界矩阵里那一点：位置就写在这三格上。"""
    return [matrix[3], matrix[7], matrix[11]]


def the_root_bone(path=MODEL):
    """资产自己说它是根骨的那一根：父索引为负一的骨。"""
    parsed = fixture_bytes.pmx(fixture_bytes.read_bytes(path))
    roots = [bone["name"] for bone in parsed["bones"] if bone["parent"] < 0]
    if len(roots) != 1:
        raise AssertionError("%s carries %d root bone(s): this criterion judges a model with exactly one"
                             % (os.path.basename(path), len(roots)))
    return roots[0]


def doctored_document(path, source):
    """一份把模型级的那一格塞回去的工程：位置只该来自动作，塞进去的这一格没人读。"""
    with open(source, encoding="utf-8") as handle:
        document = json.load(handle)
    document["project"]["scene"]["models"][0]["transform"] = {"translation": list(SOMEWHERE_ELSE),
                                                              "rotation": [0.0, 0.0, 0.0, 1.0]}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    return path


def the_arm():
    os.makedirs(TMP, exist_ok=True)
    home = os.path.join(TMP, "one-model")
    os.makedirs(home, exist_ok=True)
    product = os.path.join(home, "baked.vmd")
    project = os.path.join(home, "placed.mmmproject")
    doctored = os.path.join(home, "with-a-model-level-place.mmmproject")
    paths = {}
    for tag in ("still", "preview-rest", "preview-placed", "product-rest", "product-placed", "file-placed"):
        paths[tag] = os.path.join(home, tag + ".jsonl")
        if os.path.isfile(paths[tag]):
            os.remove(paths[tag])
    for stale in (product, project, doctored):
        if os.path.isfile(stale):
            os.remove(stale)
    arm = {"root": the_root_bone(), "project": project}
    host = PortOnAHostWithNoWindow(label="t152-one-model")
    try:
        arm["preview"] = ran(host, a_script(PREVIEW, MODEL=MODEL, ROOT=arm["root"], STILL_OUT=paths["still"],
                                            REST_OUT=paths["preview-rest"], PLACED_OUT=paths["preview-placed"],
                                            PROJECT=project),
                             "the preview session")
        arm["bake"] = ran(host, a_script(BAKE, MODEL=MODEL, ROOT=arm["root"], PRODUCT=product), "the bake session")
        arm["progress"] = wait_for_the_export(host.port)
        arm["read_back"] = ran(host, a_script(READ_BACK, MODEL=MODEL, PRODUCT=product, REST_OUT=paths["product-rest"],
                                              PLACED_OUT=paths["product-placed"]),
                               "the product read back")
        doctored_document(doctored, project)
        arm["doctored"] = ran(host, a_script(OPEN_THE_FILE, PROJECT=doctored, PLACED_OUT=paths["file-placed"]),
                              "the doctored project")
    finally:
        host.close()
    arm["still"] = a_place(arm["preview"]["still_bones"][arm["root"]])
    return arm


_ARM = {}


def the_read():
    if "arm" not in _ARM:
        _ARM["arm"] = the_arm()
    return _ARM["arm"]


def refused(reading, *keys):
    """一条臂里第一个没说成功的那一步：拒绝语与它自己的名字一起交出来。"""
    held = reading
    for key in keys:
        if not isinstance(held, dict) or key not in held:
            return "%s is missing" % ".".join(keys)
        held = held[key]
    if isinstance(held, dict) and held.get("ok") is False:
        return "%s refused: %s" % (".".join(keys), held.get("error") or held.get("text"))
    return None


def gap(one, other):
    return max(abs(a - b) for a, b in zip(one, other))


def rounded(place):
    return [round(value, 6) for value in place]


def whole_model_problems(side, reading):
    """整份模型跟着根骨走：每一根骨在那一帧都恰好挪了键里的那一段。"""
    problems = []
    rest = reading.get("rest_bones") or {}
    placed = reading.get("placed_bones") or {}
    if not rest or not placed:
        return ["%s: one of the two frames carries no bone at all" % side]
    if sorted(rest) != sorted(placed):
        return ["%s: the two frames carry different bones (%d against %d)"
                % (side, len(rest), len(placed))]
    for name in sorted(placed):
        moved_by = [a - b for a, b in zip(a_place(placed[name]), a_place(rest[name]))]
        if gap(moved_by, PLACED_AT) > TOLERANCE:
            problems.append("%s: bone %r moved by %r between the two frames, not by the key's %r: the key on the"
                            " root bone does not carry the whole model with it"
                            % (side, name, rounded(moved_by), PLACED_AT))
    return problems


def placement_problems(arm):
    """导出预览与烘焙产物在同一帧上把模型放在同一处，而那一处是它自己站着的地方加上键里的平移。"""
    problems = []
    for reading, side, keys in ((arm["preview"], "the preview session", ("new", "add", "row")),
                                (arm["bake"], "the bake session", ("new", "add", "row")),
                                (arm["read_back"], "the product read back", ("new", "add", "row")),
                                (arm["doctored"], "the doctored project", ("new", "open", "row"))):
        for key in keys:
            if refused(reading, key):
                problems.append("%s: %s" % (side, refused(reading, key)))
    if problems:
        return problems
    still = arm["still"]
    moved = [base + step for base, step in zip(still, PLACED_AT)]
    for side, reading in (("the export preview", arm["preview"]), ("the baked product", arm["read_back"])):
        for frame, wanted in (("rest", still), ("placed", moved)):
            rows = reading.get(frame + "_bones") or {}
            if arm["root"] not in rows:
                problems.append("%s: the bones of frame %s carry no %r at all"
                                % (side, frame, arm["root"]))
                continue
            got = a_place(rows[arm["root"]])
            if gap(got, wanted) > TOLERANCE:
                problems.append("%s: bone %r stands at %r on the %s frame where the model's own place %r plus the"
                                " key's %r is %r"
                                % (side, arm["root"], rounded(got), frame, rounded(still),
                                   PLACED_AT if frame == "placed" else REST_AT, rounded(wanted)))
        problems += whole_model_problems(side, reading)
    if (arm["progress"] or {}).get("finished") is not True:
        problems.append("the bake never said it had finished: %s" % fold(json.dumps(arm["progress"])))
    if refused(arm["read_back"], "open"):
        problems.append("the product could not be opened: %s" % refused(arm["read_back"], "open"))
    return problems


def one_place_problems(arm):
    """工程文件里说位置的地方只有一处：模型那一行没有位置格，塞进去的那一格也读不动它。"""
    problems = []
    with open(arm["project"], encoding="utf-8") as handle:
        document = json.load(handle)
    row = document["project"]["scene"]["models"][0]
    if sorted(row) != ["identity", "motion", "reference"]:
        problems.append("the saved model row carries %r: a place of its own has no cell in it" % (sorted(row),))
    tracks = dict((track["name"], track) for track in row["motion"]["bone_tracks"])
    if arm["root"] not in tracks:
        problems.append("the saved model row carries no track for the root bone %r: nothing in the file says where"
                        " the model stands" % arm["root"])
    else:
        keys = dict((key["frame"], key["translation"]) for key in tracks[arm["root"]]["keys"])
        if gap(keys.get(PLACED_FRAME) or REST_AT, PLACED_AT) > TOLERANCE:
            problems.append("the root bone's key at frame %d carries %r where the write gave %r"
                            % (PLACED_FRAME, keys.get(PLACED_FRAME), PLACED_AT))
        if PLACED_FRAME in keys and gap(keys[PLACED_FRAME], SOMEWHERE_ELSE) <= TOLERANCE:
            problems.append("the root bone's key at frame %d carries the model-level place %r: the two cells are"
                            " the same fact" % (PLACED_FRAME, SOMEWHERE_ELSE))
    for key in ("open", "row"):
        if refused(arm["doctored"], key):
            problems.append("the project that carries a model-level place cell: %s" % refused(arm["doctored"], key))
    if problems:
        return problems
    rows = arm["doctored"].get("placed_bones") or {}
    if arm["root"] not in rows:
        return ["the project that carries a model-level place cell: frame %d carries no %r at all"
                % (PLACED_FRAME, arm["root"])]
    got = a_place(rows[arm["root"]])
    wanted = [base + step for base, step in zip(arm["still"], PLACED_AT)]
    elsewhere = [base + step for base, step in zip(arm["still"], SOMEWHERE_ELSE)]
    if gap(got, wanted) > TOLERANCE:
        problems.append("a project whose model row carries the model-level place %r opened with the model standing at"
                        " %r instead of where its root bone's key puts it, %r"
                        % (SOMEWHERE_ELSE, rounded(got), rounded(wanted)))
    if gap(got, elsewhere) <= TOLERANCE:
        problems.append("the model stands where the model-level place cell says (%r): a cell the model row no longer"
                        " carries is being read" % (SOMEWHERE_ELSE,))
    return problems


class PlacingAModelIsItsRootBoneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_read()

    def test_the_preview_and_the_product_place_the_model_where_its_root_bone_says(self):
        problems = placement_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "root bone %r stands at %r with no key: the preview puts it at %r on frame %d and the product at"
              " %r; with the key %r it stands at %r"
              % (self.arm["root"], rounded(self.arm["still"]),
                 rounded(a_place(self.arm["preview"]["rest_bones"][self.arm["root"]])), REST_FRAME,
                 rounded(a_place(self.arm["read_back"]["rest_bones"][self.arm["root"]])), PLACED_AT,
                 rounded(a_place(self.arm["preview"]["placed_bones"][self.arm["root"]]))))

    def test_the_saved_project_carries_the_place_in_the_motion_and_nowhere_else(self):
        problems = one_place_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "a project whose model row also carries %r opens with the model at %r: the key is the only place"
              " the file has" % (SOMEWHERE_ELSE,
                                 rounded(a_place(self.arm["doctored"]["placed_bones"][self.arm["root"]]))))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数：键没落、或者模型站到模型级那一格说的地方，这两条都要红。"""

    def setUp(self):
        self.arm = copy.deepcopy(the_read())
        self.assertEqual(placement_problems(self.arm), [], "the control arm is not green")
        self.assertEqual(one_place_problems(self.arm), [], "the control arm is not green")

    def test_a_model_that_stayed_at_rest_is_red(self):
        self.arm["preview"]["placed_bones"] = copy.deepcopy(self.arm["preview"]["rest_bones"])
        problems = placement_problems(self.arm)
        self.assertTrue(problems, "导出预览在那一帧还站在静置位置，这条被接受了")
        self.assertIn("the export preview", " ".join(problems))
        print(MARK + "counter-proof (the preview stayed at rest): %s" % problems[0][:220])

    def test_a_product_that_stayed_at_rest_is_red(self):
        self.arm["read_back"]["placed_bones"] = copy.deepcopy(self.arm["read_back"]["rest_bones"])
        problems = placement_problems(self.arm)
        self.assertTrue(problems, "烘焙产物在那一帧还站在静置位置，这条被接受了")
        self.assertIn("the baked product", " ".join(problems))
        print(MARK + "counter-proof (the product stayed at rest): %s" % problems[0][:220])

    def test_a_model_that_stood_where_the_model_level_cell_says_is_red(self):
        somewhere = [base + step for base, step in zip(self.arm["still"], SOMEWHERE_ELSE)]
        self.arm["doctored"]["placed_bones"][self.arm["root"]][3] = somewhere[0]
        self.arm["doctored"]["placed_bones"][self.arm["root"]][7] = somewhere[1]
        self.arm["doctored"]["placed_bones"][self.arm["root"]][11] = somewhere[2]
        problems = one_place_problems(self.arm)
        self.assertTrue(problems, "模型站在模型级那一格说的地方，这条被接受了")
        self.assertIn("model-level place cell", " ".join(problems))
        print(MARK + "counter-proof (the model-level cell was read): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
