#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One hand-built VMD carries one bone key and one IK key: the open_motion answer counts both kinds and the operator table declares the cell."""
import json
import os
import struct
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

TMP = tmp_root.tmp_dir("t513-the-motion-answer-counts-its-ik-keys")
MMDM = product_exe.cli()
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(TMP, "one-bone-key-one-ik-key.vmd")
BONE_NAME = "center"
BONE_FRAME = 0
#: The rod bone of the fixture model, written as an escape because its name is not ASCII.
IK_BONE = "\u68d2"
IK_FRAME = 100
MARK = "[T513] "
#: The 64 byte block MMD writes for a linear bone curve: four channels, the same (x1, y1, x2, y2) = (20, 20, 107, 107).
LINEAR_INTERPOLATION = bytes([
    20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
    20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
    20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
    20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0,
])

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, MARK = sys.argv[1], sys.argv[2], sys.argv[3]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


report = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("set_frame", frame=0)
report["motion"] = call("open_motion", path=MOTION)
print(MARK + json.dumps(report, sort_keys=True))
"""


def a_fixed_field(text, size):
    raw = text.encode("cp932")
    if len(raw) >= size:
        raise AssertionError("the name %r does not fit a %d byte field" % (text, size))
    return raw + b"\0" * (size - len(raw))


def the_motion_bytes():
    """One bone key at frame 0, no morph or camera keys, and one IK record at frame 100 that switches one bone on."""
    out = bytearray(b"Vocaloid Motion Data 0002" + b"\0" * 5)
    out += b"\0" * 20
    out += struct.pack("<i", 1)
    out += a_fixed_field(BONE_NAME, 15)
    out += struct.pack("<I", BONE_FRAME)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
    out += LINEAR_INTERPOLATION
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 1)
    out += struct.pack("<I", IK_FRAME)
    out += b"\x01"
    out += struct.pack("<i", 1)
    out += a_fixed_field(IK_BONE, 20)
    out += b"\x01"
    return bytes(out)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_RUN = {}


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    with open(MOTION, "wb") as handle:
        handle.write(the_motion_bytes())
    path = os.path.join(TMP, "one-motion.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, MARK], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold(done.stderr or done.stdout)))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the script printed no reading line: %s" % fold(done.stderr or done.stdout))
    table = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    if table.returncode != 0:
        raise AssertionError("%s --api-json did not run (rc=%d): %s"
                             % (MMDM, table.returncode, fold(table.stderr or table.stdout)))
    _RUN["run"] = {"report": report, "table": json.loads(table.stdout)}
    return _RUN["run"]


def answer_problems(run):
    problems = []
    opened = run["report"]["motion"] or {}
    if opened.get("ok") is not True:
        return ["open_motion refused the file: %s" % (fold(str(opened.get("error") or opened.get("text"))),)]
    data = opened.get("data") or {}
    for name, wanted in (("bone_keys", 1), ("morph_keys", 0), ("ik_keys", 1)):
        if data.get(name) != wanted:
            problems.append("the answer counts %r %s while the file carries %d"
                            % (data.get(name), name, wanted))
    if data.get("max_key_frame") != IK_FRAME:
        problems.append("the answer puts the last key at frame %r while the IK key sits at frame %d"
                        % (data.get("max_key_frame"), IK_FRAME))
    return problems


def table_problems(run):
    problems = []
    found = [one for one in run["table"].get("operators") or [] if one.get("name") == "open_motion"]
    if len(found) != 1:
        return ["the operator table carries %d open_motion entries" % (len(found),)]
    entry = found[0]
    fields = [one.get("name") for one in (entry.get("data") or {}).get("fields") or []]
    for name in ("bone_keys", "morph_keys", "ik_keys"):
        if name not in fields:
            problems.append("the table declares no %s cell (declared: %r)" % (name, fields))
    summary = entry.get("summary") or ""
    if "ik_keys" not in summary:
        problems.append("the summary does not name the ik_keys cell: %r" % (summary[-160:],))
    for word in ("bone", "morph", "IK"):
        if word not in summary:
            problems.append("the summary does not name the %s keys: %r" % (word, summary[-160:]))
    return problems


def all_problems(run):
    return answer_problems(run) + table_problems(run)


def doctored(changes):
    run = json.loads(json.dumps(the_run()))
    changes(run)
    return run


class TheMotionAnswerCountsItsIkKeysTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_the_answer_counts_the_bone_and_the_ik_key(self):
        problems = answer_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T513] answer: %r" % (self.reading["report"]["motion"].get("data"),))

    def test_the_table_declares_the_ik_cell_and_names_the_three_kinds(self):
        problems = table_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        entry = [one for one in self.reading["table"]["operators"] if one["name"] == "open_motion"][0]
        print("[T513] table: fields=%r" % ([one["name"] for one in entry["data"]["fields"]],))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """The counter-proofs change only the readings this side holds."""

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control run is not green")

    def test_an_answer_that_counts_no_ik_key_is_red(self):
        def no_ik_key(run):
            run["report"]["motion"]["data"]["ik_keys"] = 0

        problems = answer_problems(doctored(no_ik_key))
        self.assertTrue(problems, "an answer that counts no IK key was accepted")
        self.assertIn("ik_keys", " ".join(problems))
        print("[T513] counter-proof (no IK key counted): %s" % problems[0][:220])

    def test_an_ik_key_counted_but_not_landed_is_red(self):
        def not_landed(run):
            run["report"]["motion"]["data"]["max_key_frame"] = 0

        problems = answer_problems(doctored(not_landed))
        self.assertTrue(problems, "an IK key counted but left out of the document was accepted")
        self.assertIn("last key", " ".join(problems))
        print("[T513] counter-proof (IK key not landed): %s" % problems[0][:220])

    def test_a_table_without_the_ik_cell_is_red(self):
        def no_cell(run):
            entry = [one for one in run["table"]["operators"] if one["name"] == "open_motion"][0]
            entry["data"]["fields"] = [one for one in entry["data"]["fields"] if one["name"] != "ik_keys"]

        problems = table_problems(doctored(no_cell))
        self.assertTrue(problems, "a table without the ik_keys cell was accepted")
        self.assertIn("ik_keys", " ".join(problems))
        print("[T513] counter-proof (no ik_keys cell): %s" % problems[0][:220])

    def test_a_summary_that_does_not_name_the_ik_keys_is_red(self):
        def quiet_summary(run):
            entry = [one for one in run["table"]["operators"] if one["name"] == "open_motion"][0]
            entry["summary"] = entry["summary"].replace("IK", "").replace("ik_keys", "")

        problems = table_problems(doctored(quiet_summary))
        self.assertTrue(problems, "a summary that says nothing about IK keys was accepted")
        self.assertIn("IK", " ".join(problems))
        print("[T513] counter-proof (summary without IK): %s" % problems[-1][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
