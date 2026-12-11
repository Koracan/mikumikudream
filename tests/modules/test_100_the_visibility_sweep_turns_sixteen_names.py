#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 它要窗口程序自己的那一份 --api-json，包内 SKILL.md 的算子清单正是从那一份渲染的。
"""可见性一次翻完：一批转 visible、一批转 internal，其余一个字不动。"""
import json
import os
import re
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t100-visibility-sweep")
MMDM = product_exe.cli()
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")

#: 表里报 visible 的这些条。
TURNED_VISIBLE = ("beat", "properties", "playback", "timeline",
                  "discard_candidate_pose", "dump_bones")
#: 窗口自己拿着、不再进表的这几个名字。
NO_LONGER_IN_THE_TABLE = ("refresh_widgets", "window_key", "window_pointer", "console")
#: 表里报 internal 的这些条。
TURNED_INTERNAL = ("_select_bone", "_select_model", "_switch_physics", "_model_usage", "_appearance",
                   "_pixel_of", "_edit_pose", "_edit_camera", "_edit_morph")
#: 这几条各自的答复字段，按表读到的那一份钉住。
DECLARED = {
    "_select_bone": ["row", "kind", "mode", "bone", "bone_index", "morph", "model", "bones", "bone_count",
                    "main_bone", "main_bone_name", "morphs", "morph_count", "main_morph", "controller", "camera",
                    "keys", "written"],
    "_select_model": ["model", "bones", "bone_count", "main_bone", "main_bone_name", "morphs", "morph_count",
                     "main_morph", "controller", "camera", "keys", "written", "no_op"],
    "_switch_physics": ["on", "profile", "substeps", "written", "no_op"],
    "_model_usage": ["model_usage_rows", "columns", "runtime_builds", "sampler_builds", "skins",
                    "world_matrix_updates", "after_physics_world_matrix_updates", "notes"],
    "_appearance": ["frame", "edit_identity", "view_key", "pose_sha256", "physics_advanced"],
    "dump_bones": ["outputs", "frame", "bones", "path"],
}
MARK = "[T4100] "

#: 随包 SKILL 的清单规则：一条一行，摘要截到算子自己那句话的第一个停点，还超长就截到词边界。
STOP_MARKS = (":", ".")
SUMMARY_MAX = 120
ELLIPSIS = chr(8230)
ENTRY_LINE = re.compile("^- ([a-z_][a-z0-9_]*): (.*)$")
POINTER_LINE = re.compile(r"->\s*\S+\.md:[0-9]")
STALE_NAMES = ("PYTHON-API",)


def utterance(summary):
    one = str(summary).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    stops = [one.find(mark) for mark in STOP_MARKS if mark in one]
    return one[:min(stops)].rstrip() if stops else one


def one_line(summary):
    clause = utterance(summary)
    if len(clause) <= SUMMARY_MAX:
        return clause
    head = clause[:SUMMARY_MAX]
    space = head.rfind(" ")
    return (head if space <= 0 else head[:space]).rstrip() + ELLIPSIS


def listed(text):
    found = []
    for line in text.splitlines():
        match = ENTRY_LINE.match(line.strip())
        if match is not None:
            found.append((match.group(1), match.group(2)))
    return found

CALLS = operator_call_support.prelude() + """
import json
import os

import mmdm

MODEL = %r
WHERE = %r


def keys_of(_operator, **params):
    answer = call(_operator, **params)
    return {"ok": answer["ok"], "keys": sorted((answer["data"] or {}).keys()), "error": answer["error"]}


call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
out = {}
out["_select_bone"] = keys_of("_select_bone", index=0)
out["_select_model"] = keys_of("_select_model")
out["_switch_physics"] = keys_of("_switch_physics", on=True)
out["_model_usage"] = keys_of("_model_usage")
out["_appearance"] = keys_of("_appearance")
out["dump_bones"] = keys_of("dump_bones", output=os.path.join(WHERE, "bones.json"))
print(%r + json.dumps(out, sort_keys=True))
""" % (MODEL, TMP, MARK)

_ARM = {}


def payload_of_the_window():
    environment = gui_environment()
    environ = dict(os.environ)
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    done = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=environ)
    return json.loads(done.stdout)


def the_calls_arm():
    if "run" in _ARM:
        return _ARM["run"]
    os.makedirs(TMP, exist_ok=True)
    with PortOnAHostWithNoWindow(label="t4100-calls") as port:
        answer = run_code(port.port, CALLS)
        if answer.get("status") != "ok":
            raise AssertionError("the calls arm did not run: %s" % json.dumps(answer)[-1200:])
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the calls arm printed no reading line: %s" % json.dumps(answer)[-1200:])
    _ARM["run"] = block
    return block


class TheVisibilitySweepTurnsSixteenNames(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = payload_of_the_window()
        cls.visibility = {one["name"]: one["visible"] for one in cls.payload["operators"]}

    def test_the_visible_ones_are_visible_and_the_internal_ones_are_not(self):
        for name in TURNED_VISIBLE:
            self.assertIn(name, self.visibility)
            self.assertTrue(self.visibility[name], name)
        for name in TURNED_INTERNAL:
            self.assertIn(name, self.visibility)
            self.assertFalse(self.visibility[name], name)

    def test_the_window_facilities_are_no_longer_in_the_table(self):
        self.assertEqual([name for name in NO_LONGER_IN_THE_TABLE if name in self.visibility], [],
                         "these names are still operators, so a script would reach them through the table again")

    def test_the_seven_still_answer_the_cells_the_table_declares(self):
        calls = the_calls_arm()
        for name, declared in DECLARED.items():
            arm = calls[name]
            self.assertTrue(arm["ok"], "%s stopped answering: %r" % (name, arm["error"]))
            self.assertEqual([one for one in arm["keys"] if one not in declared], [],
                             "%s answered a cell the table does not declare" % name)
            self.assertTrue(arm["keys"], "%s answered no cell at all" % name)

    def test_the_skill_carries_one_line_for_every_visible_operator(self):
        from tools.package_docs import skill_doc
        text = skill_doc.skill_doc_text(self.payload)
        wanted = [one["name"] for one in self.payload["operators"] if one.get("visible")]
        self.assertTrue(wanted, "that export point reports no visible operator at all")
        self.assertEqual([name for name, _summary in listed(text)], wanted,
                         "the list has to name every visible operator once, in the order the export reports them")

    def test_each_line_is_that_operator_s_own_sentence_cut_to_one_line(self):
        from tools.package_docs import skill_doc
        text = skill_doc.skill_doc_text(self.payload)
        sentences = {one["name"]: one.get("summary", "") for one in self.payload["operators"]}
        for name, summary in listed(text):
            self.assertEqual(summary, one_line(sentences[name]),
                             "%s is not its own sentence cut to one line: %r" % (name, summary))
            self.assertLessEqual(len(summary), SUMMARY_MAX,
                                 "%s carries %d characters, past the one-line bound" % (name, len(summary)))

    def test_the_skill_points_at_no_other_document_and_holds_no_internal_name(self):
        from tools.package_docs import skill_doc
        text = skill_doc.skill_doc_text(self.payload)
        for name in STALE_NAMES:
            self.assertNotIn(name, text, "the skill still points at %s, which does not ship beside it" % name)
        for number, line in enumerate(text.splitlines(), 1):
            self.assertIsNone(POINTER_LINE.search(line),
                              "line %d of the skill is a line range into another document: %r" % (number, line))
        for name in TURNED_INTERNAL:
            self.assertNotIn(name, text, "%s is internal and the skill names it anyway" % name)


if __name__ == "__main__":
    unittest.main()
