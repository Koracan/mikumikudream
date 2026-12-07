#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两种编码是同一份会话的两条写法：四条路读回来是同一份读数，同一份可执行文件写出的字节也不变。"""
import json
import os
import re
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t06-the-round-trip")
MMDM = product_exe.cli()
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
OTHER = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
OTHER_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
MARK = "[T06] "
#: 四条路：哪一种编码，以及它最后停在哪种编码上。
PATHS = ("text", "binary", "text-then-binary", "binary-then-text")
#: 存盘前后必须一样的会话读数；存盘点与工程路径是存盘这件事自己动的两格，另算。
CONTENT = ("digest", "instances", "model_path", "has_motion", "timeline", "rows", "camera")
SCENES = ("real", "empty", "two-models")
FORMAT = re.compile(r"^[0-9a-f]{8}$")
ID = re.compile(r"^urn:mmdm:project:([0-9a-f]{8})$")

SCRIPT = r"""
import json
import os

import mmdm


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:400]}


def camera_reading():
    keys = []
    for row in (call("row_model")["data"] or {}).get("rows") or []:
        if row.get("kind") != "camera":
            continue
        for frame in row.get("key_frames") or []:
            key = call("camera_key", frame=frame)["data"] or {}
            if key.get("found") and "distance" in key:
                keys.append(key)
    return {"keys": keys}


def reading():
    state = call("state")["data"] or {}
    return {"digest": call("digest", scope="edit_data")["data"]["value"],
            "instances": state.get("instances"),
            "model_path": state.get("model_path"),
            "has_motion": state.get("has_motion"),
            "save_point": state.get("save_point"),
            "project_path": state.get("project_path"),
            "timeline": call("timeline")["data"],
            "rows": call("row_model")["data"],
            "camera": camera_reading()}


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


def save(path, encoding):
    return call("save_project", path=path, encoding=encoding)


def opened(path):
    answer = call("open_project", path=path)
    return {"opened": answer["ok"], "error": answer["error"],
            "reading": reading() if answer["ok"] else None}


def the_scene(build, path):
    build()
    out = {"path": path, "before": reading(), "save": {}, "arms": {}}

    out["save"]["text"] = save(path, "text")
    text = read(path)
    out["save"]["text again"] = save(path, "text")
    out["text twice"] = read(path) == text
    out["arms"]["text"] = opened(path)

    out["save"]["binary"] = save(path, "binary")
    binary = read(path)
    out["save"]["binary again"] = save(path, "binary")
    out["binary twice"] = read(path) == binary
    out["arms"]["binary"] = opened(path)

    save(path, "text")
    opened(path)
    save(path, "binary")
    out["arms"]["text-then-binary"] = opened(path)
    save(path, "text")
    out["text there and back"] = read(path) == text

    save(path, "binary")
    opened(path)
    save(path, "text")
    out["arms"]["binary-then-text"] = opened(path)
    save(path, "binary")
    out["binary there and back"] = read(path) == binary

    out["sizes"] = {"text": len(text), "binary": len(binary)}
    out["format"] = {"schema": __SCHEMA__, "text": json.loads(text.decode("utf-8"))["format"],
                     "binary": binary[8:12].hex()}
    return out, text, binary


def a_real_session():
    call("new_project")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    call("open_motion", path=__MOTION__)
    call("open_camera", path=__CAMERA__)


def an_empty_session():
    call("new_project")


def a_two_model_session():
    call("new_project")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    call("open_motion", path=__MOTION__)
    call("add_model", path=__OTHER__)
    call("select_row", row="model:1")
    call("open_motion", path=__OTHER_MOTION__)
    call("open_camera", path=__CAMERA__)


result = {"scenes": {}}
kept = {}
for name, build in (("real", a_real_session), ("empty", an_empty_session),
                    ("two-models", a_two_model_session)):
    scene, text, binary = the_scene(build, os.path.join(__TMP__, name + ".project"))
    result["scenes"][name] = scene
    kept[name] = (scene, text, binary)

scene, text, binary = kept["real"]
mutations = {}
flipped = bytearray(binary)
flipped[-1] ^= 0xFF
path = os.path.join(__TMP__, "a-byte-of-the-binary-flipped.mmdm")
with open(path, "wb") as handle:
    handle.write(bytes(flipped))
mutations["a byte of the binary body flipped"] = opened(path)

changed = json.loads(text.decode("utf-8"))
changed["project"]["scene"]["physics"]["gravity"] = [0, -5, 0]
path = os.path.join(__TMP__, "a-member-of-the-text-changed.json")
with open(path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write(json.dumps(changed, ensure_ascii=False, indent=2) + "\n")
mutations["a member of the text changed"] = opened(path)
result["scenes"]["real"]["mutations"] = mutations

print(__MARK__ + json.dumps(result, ensure_ascii=False))
"""


def script_of(schema_tail):
    body = SCRIPT
    for name, value in (("__SCHEMA__", repr(schema_tail)), ("__TMP__", repr(TMP)),
                        ("__MARK__", repr(MARK)), ("__MODEL__", repr(MODEL)),
                        ("__MOTION__", repr(MOTION)), ("__OTHER__", repr(OTHER)),
                        ("__OTHER_MOTION__", repr(OTHER_MOTION)), ("__CAMERA__", repr(CAMERA))):
        body = body.replace(name, value)
    return body


def schema_tail():
    done = subprocess.run([MMDM, "--project-schema"], capture_output=True)
    if done.returncode != 0:
        raise AssertionError("--project-schema exited %d: %s"
                             % (done.returncode, done.stderr.decode("utf-8", "replace")[-400:]))
    found = ID.match(json.loads(done.stdout.decode("utf-8")).get("$id") or "")
    if found is None:
        raise AssertionError("the exported schema's $id is %r, not urn:mmdm:project:<8 lower case hex digits>"
                             % (json.loads(done.stdout.decode("utf-8")).get("$id"),))
    return found.group(1)


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-round-trip.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_of(schema_tail()))
    done = subprocess.run([MMDM, "python", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, (done.stderr or done.stdout)[-1500:]))
    reading = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    if reading is None:
        raise AssertionError("the script printed no reading: %s" % (done.stderr or done.stdout)[-1500:])
    _RUN["run"] = reading
    return reading


_RUN = {}


def short(value, limit=120):
    return json.dumps(value, ensure_ascii=False)[:limit]


def arm_problems(scene):
    """四条路读回来的必须是同一份会话，而且就是存盘前的那一份。"""
    problems = []
    readings = {}
    for name in PATHS:
        arm = (scene.get("arms") or {}).get(name) or {}
        if not arm.get("opened") or not isinstance(arm.get("reading"), dict):
            problems.append("%r: the %s path did not open the file it had just written (%s)"
                            % (scene.get("path"), name, short(arm.get("error") or "")))
            continue
        readings[name] = arm["reading"]
    if problems:
        return problems
    reference = readings[PATHS[0]]
    for name in PATHS[1:]:
        for cell in sorted(set(reference) | set(readings[name])):
            if readings[name].get(cell) != reference.get(cell):
                problems.append("%r: the %s path answers another %s than the text path: %s against %s"
                                % (scene.get("path"), name, cell, short(readings[name].get(cell)),
                                   short(reference.get(cell))))
    for name in PATHS:
        held = readings[name]
        for cell in CONTENT:
            if held.get(cell) != (scene.get("before") or {}).get(cell):
                problems.append("%r: the %s path came back with another %s than the session had before the save:"
                                " %s against %s" % (scene.get("path"), name, cell, short(held.get(cell)),
                                                    short((scene.get("before") or {}).get(cell))))
        if held.get("project_path") != scene.get("path"):
            problems.append("%r: the %s path says the project lives at %r after opening that very file"
                            % (scene.get("path"), name, held.get("project_path")))
        if held.get("save_point") != held.get("digest"):
            problems.append("%r: the %s path stands at save point %s where the value it opened answers %s"
                            % (scene.get("path"), name, short(held.get("save_point"), 64),
                               short(held.get("digest"), 64)))
    return problems


def byte_problems(scene):
    """同一个可执行文件把同一份会话再写一次，是同一份字节；两条编码互相转一圈也一样。"""
    problems = []
    for name in ("text", "binary"):
        answer = (scene.get("save") or {}).get(name) or {}
        if not answer.get("ok"):
            problems.append("%r: saving as %s was refused, so there are no bytes to compare (%s)"
                            % (scene.get("path"), name, short(answer.get("error") or "")))
    for cell in ("text twice", "binary twice", "text there and back", "binary there and back"):
        if scene.get(cell) is not True:
            problems.append("%r: %r came back %r where the same executable has to write those bytes again"
                            % (scene.get("path"), cell, scene.get(cell)))
    sizes = scene.get("sizes") or {}
    if not isinstance(sizes.get("text"), int) or sizes["text"] <= 0:
        problems.append("%r: the text file is %r bytes" % (scene.get("path"), sizes.get("text")))
    if not isinstance(sizes.get("binary"), int) or sizes["binary"] <= 0:
        problems.append("%r: the binary file is %r bytes" % (scene.get("path"), sizes.get("binary")))
    return problems


def format_problems(scene):
    """Schema 的 $id、文本包装层的 format、二进制头第 8..11 字节，是同一个号的三个落点。"""
    problems = []
    found = scene.get("format") or {}
    for place in ("schema", "text", "binary"):
        value = found.get(place)
        if not isinstance(value, str) or not FORMAT.match(value):
            problems.append("%r: the format number of the %s is %r, not eight lower case hex digits"
                            % (scene.get("path"), place, value))
    numbers = [found.get(place) for place in ("schema", "text", "binary")]
    if len(set(numbers)) != 1:
        problems.append("%r: one number in three places, and here they are %d: the schema $id says %r, the text"
                        " file says %r, the binary header says %r"
                        % ((scene.get("path"), len(set(numbers))) + tuple(numbers)))
    return problems


def keyed(rows, kind):
    return [row for row in rows if row.get("kind") == kind and row.get("key_frames")]


def shape_problems(name, scene):
    """一份读数得先证明它读的是一份会话：键在、模型在、空工程真的是空的。"""
    problems = []
    before = scene.get("before") or {}
    rows = (before.get("rows") or {}).get("rows") or []
    if name == "real":
        if not keyed(rows, "bone"):
            problems.append("%r: the real session carries no bone row that holds a key" % (scene.get("path"),))
        if not keyed(rows, "morph"):
            problems.append("%r: the real session carries no morph row that holds a key" % (scene.get("path"),))
        if not (before.get("camera") or {}).get("keys"):
            problems.append("%r: the real session carries no camera key" % (scene.get("path"),))
        if before.get("instances") != 1 or before.get("has_motion") is not True:
            problems.append("%r: the real session answers %r instance(s) and has_motion %r"
                            % (scene.get("path"), before.get("instances"), before.get("has_motion")))
    elif name == "two-models":
        if before.get("instances") != 2:
            problems.append("%r: the two model session answers %r instance(s)"
                            % (scene.get("path"), before.get("instances")))
        if not keyed(rows, "bone"):
            problems.append("%r: the two model session carries no bone row that holds a key" % (scene.get("path"),))
    elif name == "empty":
        if before.get("instances") != 0:
            problems.append("%r: the empty session answers %r instance(s)"
                            % (scene.get("path"), before.get("instances")))
        if (before.get("rows") or {}).get("has_model") is not False:
            problems.append("%r: the empty session answers has_model %r"
                            % (scene.get("path"), (before.get("rows") or {}).get("has_model")))
    else:
        problems.append("%r: this scene declares no shape" % (scene.get("path"),))
    return problems


def mutations_of(scene):
    return scene.get("mutations") or {}


def mutation_detected(scene, arm):
    if not arm.get("opened"):
        return True
    held = arm.get("reading") or {}
    return any(held.get(cell) != (scene.get("before") or {}).get(cell) for cell in CONTENT)


def blind_mutations(scene):
    return sorted(name for name, arm in mutations_of(scene).items() if not mutation_detected(scene, arm))


def mutation_evidence(scene):
    out = []
    for name, arm in sorted(mutations_of(scene).items()):
        if not arm.get("opened"):
            out.append("%s: refused (%s)" % (name, short(arm.get("error") or "")))
        else:
            out.append("%s: opened, digest %s"
                       % (name, short((arm.get("reading") or {}).get("digest"), 12)))
    return out


class TheRoundTripCrossesBothEncodingsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("no executable at %r: run mise run build first" % MMDM)
        cls.arm = the_run()
        cls.scenes = cls.arm["scenes"]

    def test_the_scenes_are_the_sessions_they_claim_to_be(self):
        problems = []
        for name in SCENES:
            problems += shape_problems(name, self.scenes[name])
        self.assertEqual(problems, [], "\n".join(problems))
        for name in SCENES:
            scene = self.scenes[name]
            before = scene["before"]
            print("%s%-10s %d instance(s), %d row(s), %d camera key(s), text %d bytes, binary %d bytes"
                  % (MARK, name, before.get("instances"),
                     (before.get("rows") or {}).get("rows_total"),
                     len((before.get("camera") or {}).get("keys") or []),
                     scene["sizes"]["text"], scene["sizes"]["binary"]))

    def test_the_four_paths_read_the_same_session(self):
        problems = []
        for name in SCENES:
            problems += arm_problems(self.scenes[name]) + shape_problems(name, self.scenes[name])
        self.assertEqual(problems, [], "\n".join(problems))
        for name in SCENES:
            print("%s%-10s four paths, one reading: digest %s"
                  % (MARK, name, self.scenes[name]["before"]["digest"][:12]))

    def test_the_same_session_is_written_as_the_same_bytes(self):
        problems = []
        for name in SCENES:
            problems += byte_problems(self.scenes[name])
        self.assertEqual(problems, [], "\n".join(problems))
        for name in SCENES:
            scene = self.scenes[name]
            print("%s%-10s twice: text %s, binary %s; there and back: text %s, binary %s"
                  % (MARK, name, scene["text twice"], scene["binary twice"],
                     scene["text there and back"], scene["binary there and back"]))

    def test_the_format_number_is_one_number_in_three_places(self):
        problems = []
        for name in SCENES:
            problems += format_problems(self.scenes[name])
        self.assertEqual(problems, [], "\n".join(problems))
        for name in SCENES:
            found = self.scenes[name]["format"]
            print("%s%-10s format %s in the schema $id, the text file and the binary header"
                  % (MARK, name, found["schema"]))

    def test_a_flipped_byte_or_a_changed_member_is_not_this_session(self):
        scene = self.scenes["real"]
        self.assertEqual(sorted(mutations_of(scene)),
                         ["a byte of the binary body flipped", "a member of the text changed"],
                         "the two kind of change this criterion is shown against are not both here")
        problems = []
        for name in SCENES:
            for changed in blind_mutations(self.scenes[name]):
                problems.append("%r: the change %r went unseen" % (self.scenes[name]["path"], changed))
        self.assertEqual(problems, [], "\n".join(problems))
        for line in mutation_evidence(scene):
            print("%s%s" % (MARK, line))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def doctored(self):
        return json.loads(json.dumps(the_run()))

    def test_an_arm_that_answers_another_value_is_red(self):
        arm = self.doctored()
        arm["scenes"]["real"]["arms"]["binary"]["reading"]["digest"] = "0" * 64
        problems = arm_problems(arm["scenes"]["real"])
        self.assertTrue(problems, "a binary path answering another digest was accepted")
        self.assertIn("binary", " ".join(problems))

    def test_a_save_point_that_is_not_the_value_is_red(self):
        arm = self.doctored()
        arm["scenes"]["two-models"]["arms"]["text"]["reading"]["save_point"] = "0" * 64
        problems = arm_problems(arm["scenes"]["two-models"])
        self.assertTrue(problems, "an opened project standing at another save point was accepted")
        self.assertIn("save point", " ".join(problems))

    def test_a_byte_claim_that_is_not_true_is_red(self):
        arm = self.doctored()
        arm["scenes"]["empty"]["text there and back"] = False
        problems = byte_problems(arm["scenes"]["empty"])
        self.assertTrue(problems, "a text file that came back as other bytes was accepted")
        self.assertIn("there and back", " ".join(problems))

    def test_a_format_number_that_is_not_the_same_is_red(self):
        arm = self.doctored()
        arm["scenes"]["real"]["format"]["binary"] = "00000000"
        problems = format_problems(arm["scenes"]["real"])
        self.assertTrue(problems, "three places with two numbers were accepted")
        self.assertIn("00000000", " ".join(problems))

    def test_a_change_that_left_the_session_alone_is_red(self):
        arm = self.doctored()
        scene = arm["scenes"]["real"]
        scene["mutations"]["a member of the text changed"]["reading"] = json.loads(
            json.dumps(scene["before"]))
        self.assertEqual(blind_mutations(scene), ["a member of the text changed"],
                         "a changed file that read as the session it was changed from was accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
