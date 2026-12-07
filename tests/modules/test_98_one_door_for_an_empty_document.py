#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空文档只有一个门：open_session 退场，new_project 收下 camera_aspect。"""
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

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t98-empty-document")
MMDM = product_exe.cli()
GONE = "open_session"
NEVER = "a_name_no_build_ever_had"
MARK = "REPORT "

#: 今天不带参数那一次答复：一个格子都不能多、不能少。
TODAY = {"instances": 0, "camera_keys": 0, "start_frame": 0, "max_key_frame": 0, "profile": "stable",
         "physics": True}
#: 空文档自己的宽高比：new_project 不给这一格时，落盘的就是它。
DEFAULT_ASPECT = 1.6

SCRIPT = """
import json
import os
import sys

import mmdm

WHERE = sys.argv[1]
NAMES = json.loads(sys.argv[2])
GONE, NEVER = NAMES[0], NAMES[1]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": "", "raised": "", "exit_code": None}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc), "raised": type(exc).__name__,
                "exit_code": getattr(exc, "exit_code", None)}


def identity():
    return mmdm.invoke_operator("state")["data"]["edit_identity"]




def saved(path):
    mmdm.invoke_operator("save_project", path=path, encoding="text")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


report = {}
default = call("new_project")
report["default"] = {"answer": default, "document": saved(os.path.join(WHERE, "default.json"))}
report["named"] = {"answer": call("new_project", camera_aspect=1.5)}
report["named"]["document"] = saved(os.path.join(WHERE, "named.json"))
at_named = identity()
report["zero"] = call("new_project", camera_aspect=0)
report["zero"]["moved"] = identity() != at_named
report["negative"] = call("new_project", camera_aspect=-1.5)
report["negative"]["moved"] = identity() != at_named
report["gone"] = {name: call(name, start=0, camera_aspect=1.0) for name in NAMES}
print(%r + json.dumps(report, sort_keys=True))
""" % MARK


def run_script():
    path = os.path.join(TMP, "empty-document.py")
    os.makedirs(TMP, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    return subprocess.run([MMDM, "python", path, "--", TMP, json.dumps([GONE, NEVER])], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


class OneDoorForAnEmptyDocument(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        done = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        cls.table = json.loads(done.stdout)
        ran = run_script()
        if ran.returncode != 0:
            raise AssertionError("the script did not run (rc=%d): %s"
                                 % (ran.returncode, (ran.stderr or ran.stdout)[-1500:]))
        report = None
        for line in (ran.stdout or "").splitlines():
            if line.startswith(MARK):
                report = json.loads(line[len(MARK):])
        if report is None:
            raise AssertionError("the script printed no report: %s" % (ran.stderr or ran.stdout)[-1500:])
        cls.report = report

    def declared(self, name):
        found = [one for one in self.table["operators"] if one["name"] == name]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def test_open_session_is_not_in_the_table(self):
        names = [one["name"] for one in self.table["operators"]]
        self.assertNotIn(GONE, names)
        self.assertIn("new_project", names)

    def test_calling_it_is_like_calling_a_name_that_never_existed(self):
        gone = self.report["gone"][GONE]
        never = self.report["gone"][NEVER]
        self.assertNotEqual(never["raised"], "", "the probe did not raise for a name that never existed")
        self.assertEqual(gone["raised"], never["raised"])
        self.assertEqual(gone["exit_code"], never["exit_code"])
        self.assertNotEqual(gone["exit_code"], 0, "a deleted name was answered with a green exit code")

    def test_a_call_that_names_no_aspect_answers_exactly_the_same_cells(self):
        answer = self.report["default"]["answer"]
        self.assertTrue(answer["ok"], answer["error"])
        self.assertEqual(answer["data"], TODAY)
        self.assertNotIn("camera_aspect", answer["data"], "the answer grew a cell a call that named none never wrote")
        document = self.report["default"]["document"]
        self.assertAlmostEqual(document["project"]["viewport"]["camera_aspect"], DEFAULT_ASPECT, places=6)

    def test_a_named_aspect_is_the_one_the_new_document_holds(self):
        named = self.report["named"]
        self.assertTrue(named["answer"]["ok"], named["answer"]["error"])
        self.assertAlmostEqual(named["answer"]["data"]["camera_aspect"], 1.5, places=6)
        expected = dict(TODAY)
        expected["camera_aspect"] = 1.5
        self.assertEqual(named["answer"]["data"], expected)
        document = named["document"]
        self.assertAlmostEqual(document["project"]["viewport"]["camera_aspect"], 1.5, places=6)
        apart = json.loads(json.dumps(self.report["default"]["document"]))
        apart["project"]["viewport"]["camera_aspect"] = None
        document = json.loads(json.dumps(document))
        document["project"]["viewport"]["camera_aspect"] = None
        self.assertEqual(document, apart, "the named aspect changed another cell of the new document")

    def test_a_number_that_is_not_a_width_over_height_is_refused_by_name(self):
        for label in ("zero", "negative"):
            arm = self.report[label]
            self.assertFalse(arm["ok"], "new_project accepted %s as a camera aspect" % label)
            self.assertIn("new_project: refusing:", arm["error"])
            self.assertFalse(arm["moved"], "a refused new_project moved the document")


if __name__ == "__main__":
    unittest.main()
