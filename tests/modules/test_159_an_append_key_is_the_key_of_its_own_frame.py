#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The append child of a bake reads the key its parent wrote for that same frame.

fixtures/specs/append-child-first.spec is generated into this module's scratch. Its append child and its append
parent are both dense, and the parent sits on a higher deform layer, so the bake's write order puts the child
first and the parent's key of the frame is the one the child has to read. One process bakes the fixture twice
and reads the export preview of four frames of the window; every bone of every product has to stand where the
export preview of that frame stands, and the two bakes of one input have to be the same bytes.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes                                                   # noqa: E402
import operator_script_support                                         # noqa: E402
import product_exe                                                     # noqa: E402
import tmp_root                                                        # noqa: E402

TMP = tmp_root.tmp_dir("t157-an-append-key-of-its-own-frame")
MMDM = product_exe.cli()
SPECS = os.path.join(ROOT, "fixtures", "specs")
SAMPLE = "append-child-first"
#: 四帧都落在写窗口里、且都在第一帧之后：父骨的第一条键在那之前已经写下了。
FRAMES = (2, 9, 18, 27)
FIRST = 0
LAST = 30
TOLERANCE = 1e-5
MARK = "[T157] "

SCRIPT = """
import json
import os
import sys

import mmdm

MODEL, MOTION, WORK, MARK = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
FRAMES = __FRAMES__
FIRST, LAST = __FIRST__, __LAST__


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def wait_for_the_bake():
    last = None
    for _ in range(200000):
        last = call("export_progress")["data"]
        if last and last.get("finished"):
            return last
    raise AssertionError("the bake never said it had finished within the readings it allows: %r" % (last,))


out = {"preview": {}, "bakes": {}, "baked": {}, "paths": {}}
out["session"] = call("new_project")
out["add"] = call("add_model", path=MODEL)
out["select"] = call("select_row", row="model:0")
out["motion"] = call("open_motion", path=MOTION)
for frame in FRAMES:
    out["preview"]["frame%d" % frame] = call("set_frame", frame=frame)
    name = "preview-%d" % frame
    out["paths"][name] = os.path.join(WORK, name + ".jsonl")
    out["preview"][name] = call("dump_bones", output=out["paths"][name])
for one in (1, 2):
    key = "bake-%d" % one
    product = os.path.join(WORK, key + ".vmd")
    out["bakes"][key] = {"path": product,
                         "started": call("export_baked_vmd", paths=[product], first_frame=FIRST, last_frame=LAST)}
    out["bakes"][key]["progress"] = wait_for_the_bake()
for one in (1, 2):
    key = "bake-%d" % one
    out["baked"][key] = {"poses": {}}
    out["baked"][key]["session"] = call("new_project")
    out["baked"][key]["add"] = call("add_model", path=MODEL)
    call("select_row", row="model:0")
    out["baked"][key]["open"] = call("open_motion", path=out["bakes"][key]["path"])
    out["baked"][key]["physics"] = call("switch_physics", on=False)
    for frame in FRAMES:
        out["baked"][key]["frame%d" % frame] = call("set_frame", frame=frame)
        name = "baked-%d-%d" % (one, frame)
        out["paths"][name] = os.path.join(WORK, name + ".jsonl")
        out["baked"][key]["poses"]["frame%d" % frame] = call("dump_bones", output=out["paths"][name])
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def script_of():
    body = SCRIPT.replace("__FRAMES__", repr(list(FRAMES)))
    body = body.replace("__FIRST__", str(FIRST)).replace("__LAST__", str(LAST))
    return body


def the_fixture():
    """本模块的样机：只把这一份规格交给生成器，产物落在 scratch 里，已提交的字节一份不碰。"""
    specs = os.path.join(TMP, "specs")
    out = os.path.join(TMP, "fixtures")
    for path in (specs, out):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(specs)
    shutil.copyfile(os.path.join(SPECS, SAMPLE + ".spec"), os.path.join(specs, SAMPLE + ".spec"))
    proc = operator_script_support.run(MMDM, "generate_fixtures", {"spec-dir": specs, "output-dir": out})
    if proc.returncode != 0:
        raise AssertionError("%s.spec did not generate (rc=%d): %s"
                             % (SAMPLE, proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
    return out


def poses_of(path):
    rows = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows[row["bone"]] = [float(value) for value in row["m"]]
    return rows


def gap(one, two):
    if one is None or two is None:
        return None
    return max(abs(a - b) for a, b in zip(one, two))


def widest(one, two):
    worst = (None, None)
    for bone in sorted(set(one) & set(two)):
        where = gap(one[bone], two[bone])
        if where is not None and (worst[0] is None or where > worst[0]):
            worst = (where, bone)
    return worst


def place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def widest_over_the_window(read, one):
    worst = (None, None, None)
    for frame in FRAMES:
        where, bone = widest(read["preview"][frame], read["baked"][one][frame])
        if where is not None and (worst[0] is None or where > worst[0]):
            worst = (where, bone, frame)
    return worst


_RUN = {}


def the_read():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    fixtures = the_fixture()
    work = os.path.join(TMP, "work")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    model = os.path.join(fixtures, SAMPLE + ".pmx")
    motion = os.path.join(fixtures, SAMPLE + ".vmd")
    script = os.path.join(TMP, "the-bake.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_of())
    done = subprocess.run([MMDM, "python", script, "--", model, motion, work, MARK], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the script printed no reading line: %s"
                             % fold((done.stdout or "") + (done.stderr or "")))
    paths = report["paths"]
    read = {"answer": report, "bones": fixture_bytes.pmx(fixture_bytes.read_bytes(model))["bones"],
            "preview": {}, "baked": {}}
    for frame in FRAMES:
        read["preview"][frame] = poses_of(paths["preview-%d" % frame])
    for one in (1, 2):
        read["baked"][one] = {frame: poses_of(paths["baked-%d-%d" % (one, frame)]) for frame in FRAMES}
    _RUN["run"] = read
    return read


def the_append_pair(bones):
    """样机里那一对：一个带追加旋转的子骨，和它追加到的父骨。"""
    for bone in bones:
        if bone["flags"] & fixture_bytes.PMX_BONE_FLAG_APPEND_ROTATE and bone["append_parent"] >= 0:
            return bone, bones[bone["append_parent"]]
    return None, None


def fixture_problems(read):
    problems = []
    child, parent = the_append_pair(read["bones"])
    if child is None:
        problems.append("the fixture carries no bone that appends a rotation: there is nothing for the write order to"
                        " get wrong")
        return problems
    if not parent["flags"] & fixture_bytes.PMX_BONE_FLAG_DEFORM_AFTER_PHYSICS:
        problems.append("the append parent %r does not deform after physics, so it is not a dense bone and the bake"
                        " copies its source keys instead of writing one per frame" % parent["name"])
    if parent["layer"] <= child["layer"]:
        problems.append("the append parent %r stands on layer %d and its child %r on layer %d: the write order no"
                        " longer writes the child before the parent, so this fixture cannot tell the two orders"
                        " apart" % (parent["name"], parent["layer"], child["name"], child["layer"]))
    if parent["index"] > child["index"]:
        problems.append("the append parent %r stands later in the bone table than its child %r: the deform layer is no"
                        " longer what puts the child first, so this fixture no longer measures that order"
                        % (parent["name"], child["name"]))
    return problems


def run_problems(read):
    problems = fixture_problems(read)
    answer = read["answer"]
    for name in ("session", "add", "select", "motion"):
        if answer[name].get("ok") is not True:
            problems.append("the session could not %s: %s"
                            % (name, fold(str(answer[name].get("text") or answer[name].get("error")))))
    if answer["motion"].get("ok") is True and (answer["motion"].get("data") or {}).get("shift_frames") != 0:
        problems.append("the motion landed %r frames away from the start: the fixture no longer begins at frame %d"
                        % ((answer["motion"].get("data") or {}).get("shift_frames"), FIRST))
    dumped = [("the export preview", answer["preview"]["frame%d" % frame], "set_frame")
              for frame in FRAMES] + [("the export preview", answer["preview"]["preview-%d" % frame], "dump_bones")
                                      for frame in FRAMES]
    for key in ("bake-1", "bake-2"):
        dumped += [("the product of %s" % key, answer["baked"][key]["frame%d" % frame], "set_frame") for frame in FRAMES]
        dumped += [("the product of %s" % key, answer["baked"][key]["poses"]["frame%d" % frame], "dump_bones")
                   for frame in FRAMES]
    for what, call, name in dumped:
        if call.get("ok") is not True:
            problems.append("%s could not %s: %s"
                            % (what, name, fold(str(call.get("text") or call.get("error")))))
    for key in ("bake-1", "bake-2"):
        bake = answer["bakes"][key]
        if bake["started"].get("ok") is not True:
            problems.append("%s was refused: %s"
                            % (key, fold(str(bake["started"].get("text") or bake["started"].get("error")))))
        progress = bake["progress"] or {}
        if progress.get("finished") is not True or progress.get("ok") is not True:
            problems.append("%s did not land a product: %s" % (key, fold(str(progress.get("problem")))))
        if not os.path.isfile(bake["path"]):
            problems.append("%s wrote no file at %r" % (key, bake["path"]))
        readback = answer["baked"][key]
        if readback["session"].get("ok") is not True or readback["add"].get("ok") is not True:
            problems.append("%s could not be read back into a session: %s"
                            % (key, fold(str(readback["add"].get("error") or readback["session"].get("error")))))
        if readback["open"].get("ok") is not True:
            problems.append("the product of %s cannot be imported: %s"
                            % (key, fold(str(readback["open"].get("error")))))
    return problems


def collapse_problems(read):
    problems = run_problems(read)
    if problems:
        return problems
    for one in (1, 2):
        for frame in FRAMES:
            preview = read["preview"][frame]
            baked = read["baked"][one][frame]
            if not baked:
                problems.append("bake %s produced no bone at frame %d" % (one, frame))
                continue
            if sorted(preview) != sorted(baked):
                problems.append("bake %s names different bones than the export preview at frame %d: %r vs %r"
                                % (one, frame, sorted(baked), sorted(preview)))
            where, bone = widest(preview, baked)
            if where is not None and where > TOLERANCE:
                problems.append("bake %s frame %d bone %r: the key collapses back to %r while the export preview"
                                " stands on %r (gap %.9g)"
                                % (one, frame, bone, place(baked[bone]), place(preview[bone]), where))
    return problems


def the_digest_of_one_product(progress):
    products = (progress or {}).get("products") or []
    return products[0].get("sha256") if len(products) == 1 else None


def bytes_problems(read):
    problems = run_problems(read)
    if problems:
        return problems
    one = the_digest_of_one_product(read["answer"]["bakes"]["bake-1"]["progress"])
    two = the_digest_of_one_product(read["answer"]["bakes"]["bake-2"]["progress"])
    if not one or not two:
        problems.append("a bake answered without the digest of the product it landed (%r, %r)" % (one, two))
    elif one != two:
        problems.append("two bakes of one input in one process landed %s and %s: the same input has to bake to the"
                        " same bytes" % (one, two))
    return problems


class AnAppendKeyIsTheKeyOfItsOwnFrameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_every_baked_frame_collapses_back_to_the_export_preview(self):
        problems = collapse_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        child, parent = the_append_pair(self.read["bones"])
        where, bone, frame = widest_over_the_window(self.read, 1)
        print("[T157] %r appends to %r (layer %d after layer %d): the widest gap over frames %r is %.9g on %r at"
              " frame %d" % (child["name"], parent["name"], parent["layer"], child["layer"], list(FRAMES),
                             where or 0.0, bone, frame))

    def test_two_bakes_of_one_input_are_the_same_bytes(self):
        problems = bytes_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T157] both bakes of one input: %s"
              % the_digest_of_one_product(self.read["answer"]["bakes"]["bake-1"]["progress"]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：把一帧里的一根骨挪开，判据必须红并点名那一根。"""

    def test_a_product_that_moved_one_bone_is_red_and_names_it(self):
        read = copy.deepcopy(the_read())
        frame = FRAMES[1]
        bone = sorted(read["baked"][1][frame])[1]
        read["baked"][1][frame][bone] = [value + 1.0 for value in read["baked"][1][frame][bone]]
        problems = collapse_problems(read)
        self.assertTrue(problems, "一帧里挪开了一根骨的产物被接受了")
        self.assertIn(bone, " ".join(problems))
        print("[T157] counter-proof (one bone moved in the product): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
