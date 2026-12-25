#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两种编码是同一份会话的两条写法：四条路读回来是同一份读数，同一份可执行文件写出的字节也不变。"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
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

SCRIPT = operator_call_support.prelude() + r"""
import json
import os


def camera_reading():
    keys = []
    for row in call("row_model")["data"] or []:
        if row.get("kind") != "camera":
            continue
        for frame in row.get("key_frames") or []:
            keys.extend(call("camera_key", frame=frame)["data"] or [])
    return {"keys": keys}


def reading():
    state = call("state")["data"] or {}
    model = state.get("model") or {}
    return {"digest": call("digest", scope="edit_data")["data"],
            "instances": len(state.get("models") or []),
            "model_path": model.get("path"),
            "has_motion": model.get("has_motion"),
            "dirty": state.get("dirty"),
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

    out["save"]["text-then-binary text"] = save(path, "text")
    opened(path)
    out["save"]["text-then-binary binary"] = save(path, "binary")
    out["arms"]["text-then-binary"] = opened(path)
    out["save"]["text after text-then-binary"] = save(path, "text")
    out["text there and back"] = read(path) == text

    out["save"]["binary-then-text binary"] = save(path, "binary")
    opened(path)
    out["save"]["binary-then-text text"] = save(path, "text")
    out["arms"]["binary-then-text"] = opened(path)
    out["save"]["binary after binary-then-text"] = save(path, "binary")
    out["binary there and back"] = read(path) == binary

    out["sizes"] = {"text": len(text), "binary": len(binary)}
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


def script_of():
    body = SCRIPT
    for name, value in (("__TMP__", repr(TMP)),
                        ("__MARK__", repr(MARK)), ("__MODEL__", repr(MODEL)),
                        ("__MOTION__", repr(MOTION)), ("__OTHER__", repr(OTHER)),
                        ("__OTHER_MOTION__", repr(OTHER_MOTION)), ("__CAMERA__", repr(CAMERA))):
        body = body.replace(name, value)
    return body


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-round-trip.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_of())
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
        if held.get("dirty") is not False:
            problems.append("%r: the %s path came back dirty after opening the file it had just written"
                            % (scene.get("path"), name))
    return problems


def byte_problems(scene):
    """同一个可执行文件把同一份会话再写一次，是同一份字节；两条编码互相转一圈也一样。"""
    problems = []
    for name, answer in (scene.get("save") or {}).items():
        if not answer.get("ok"):
            problems.append("%r: saving %s was refused, so there are no bytes to compare (%s)"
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

    def test_the_four_paths_read_the_same_session(self):
        problems = []
        for name in SCENES:
            problems += arm_problems(self.scenes[name])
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

    def test_a_flipped_byte_or_a_changed_member_is_not_this_session(self):
        scene = self.scenes["real"]
        problems = []
        for name in SCENES:
            for changed in blind_mutations(self.scenes[name]):
                problems.append("%r: the change %r went unseen" % (self.scenes[name]["path"], changed))
        self.assertEqual(problems, [], "\n".join(problems))
        for line in mutation_evidence(scene):
            print("%s%s" % (MARK, line))


if __name__ == "__main__":
    unittest.main(verbosity=2)
