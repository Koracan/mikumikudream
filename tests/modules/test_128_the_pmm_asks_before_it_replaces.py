#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root that holds the shipped plugin and answers its question.
"""A dirty session asks before a .pmm replaces it: cancel keeps it, discard replaces it, save writes it first and only
then replaces it, a save that fails replaces nothing, and a clean session is not asked at all."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools"), os.path.join(ROOT, "plugins")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pmm_bytes  # noqa: E402
import pmm_import_support as support  # noqa: E402
import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402

TMP = tmp_root.tmp_dir("t128-pmm-replace")
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
SECOND = os.path.join(ROOT, "assets", "fixtures", "collision-pair.pmx")
STATE_FILE = os.path.join(TMP, "answer.json")

PRELUDE = operator_call_support.prelude() + r'''
import json
import os

import mmdm
from mmdm import i18n, window
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

LABEL = "plugin.mmd_pmm.import"
STATE_FILE = __STATE_FILE__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
menu = scene.findChild(QObject, "mmdm_menu_file")
row = next((action for action in menu.findChildren(QObject)
            if action.inherits("QQuickAction") and action.property("text") == i18n.tr(LABEL)), None)
with open(STATE_FILE, encoding="utf-8") as handle:
    plan = json.load(handle)
asked = []
saved = []


def open_path(caption, filters):
    return plan["pmm"]


def choice(title_key, question_key, buttons):
    asked.append({"title": title_key, "question": question_key, "buttons": [one[0] for one in buttons],
                  "labels": [one[1] for one in buttons]})
    return plan["answer"]


def save_path(caption, filters):
    saved.append([caption, filters])
    return plan["save"]


window.open_path = open_path
window.choice = choice
window.save_path = save_path
'''

CLICK = '''

call("new_project")
if plan.get("dirty"):
    call("add_model", path=plan["model"])
if plan.get("click", True):
    row.trigger(None)
state = call("state")["data"]
saved_to = plan.get("save_to")
if saved_to:
    call("save_project", path=saved_to, encoding="text")
print("[ARM] " + json.dumps({"asked": asked, "saved": saved, "instances": state["instances"],
                             "model_path": state["model_path"], "dirty": state["dirty"],
                             "project_path": state["project_path"], "save_to": saved_to}, sort_keys=True))
'''

STATUS = '''

print("[STATUS] " + json.dumps({"status": str(backend.property("statusText")),
                                  "said": [[str(one["kind"]), str(one["text"])] for one in window.toasts()]},
                                 ensure_ascii=False))
'''

_CACHE = {}
ARMS = ("clean", "cancel", "same-setup", "save-fail", "save-ok", "discard")


def _pmm():
    project = pmm_bytes.Project()
    model = pmm_bytes.Model(SECOND, name="two", bone_names=["全ての親", "アンカー", "ブロック"], morph_names=[])
    model.bone("ブロック", 12, translation=(0.0, 2.0, 0.0))
    project.model(model)
    return support.pmm_file("replace.pmm", project)


def _line(port, code, mark, output=None):
    # 窗口的 stdout 由另一个线程搬运；等到这一调用自己的标记行出现，本调用之前的行就一定都在了。
    first = len(port.lines)
    answer = run_code(port.port, code)
    if answer.get("status") != "ok":
        raise AssertionError("the driver did not run: %s" % support.fold(json.dumps(answer)))
    port.wait_for_lines(lambda lines: any(line.startswith(mark + " ") for line in lines[first:]))
    fresh = list(port.lines[first:])
    if output is not None:
        output.extend(fresh)
    for line in reversed(fresh):
        if line.startswith(mark + " "):
            return json.loads(line[len(mark) + 1:])
    raise AssertionError("the driver printed no %s line: %s" % (mark, support.fold("\n".join(fresh))))


def the_window():
    if "arms" in _CACHE:
        return _CACHE
    os.makedirs(TMP, exist_ok=True)
    data = support.data_root_beside("t128-data")
    pmm = _pmm()
    with open(os.path.join(TMP, "a-file.txt"), "w", encoding="utf-8") as handle:
        handle.write("a file, not a directory")
    plans = {
        "clean": {"pmm": pmm, "answer": None, "dirty": False, "save": ""},
        "cancel": {"pmm": pmm, "answer": "cancel", "dirty": True, "save": "",
                   "save_to": os.path.join(TMP, "cancel-after.project.json")},
        "same-setup": {"pmm": pmm, "answer": None, "dirty": True, "save": "", "click": False,
                       "save_to": os.path.join(TMP, "same-setup.project.json")},
        "save-fail": {"pmm": pmm, "answer": "save", "dirty": True,
                      "save": os.path.join(TMP, "a-file.txt", "project.json")},
        "save-ok": {"pmm": pmm, "answer": "save", "dirty": True,
                    "save": os.path.join(TMP, "saved.project.json")},
        "discard": {"pmm": pmm, "answer": "discard", "dirty": True, "save": ""},
    }
    prelude = PRELUDE.replace("__STATE_FILE__", repr(STATE_FILE))
    port = Port(env={"MMDM_DATA_DIR": data}, label="pmm-replace")
    try:
        arms = {}
        for name in ARMS:
            plan = dict(plans[name])
            plan["model"] = PENDULUM
            with open(STATE_FILE, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            reading = {"output": []}
            reading.update(_line(port, prelude + CLICK, "[ARM]", reading["output"]))
            with open(STATE_FILE, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            answer = _line(port, prelude + STATUS, "[STATUS]")
            reading["status"] = answer["status"]
            reading["said"] = answer["said"]
            arms[name] = reading
        _CACHE.update({"port": port, "arms": arms, "pmm": pmm, "saved": os.path.join(TMP, "saved.project.json")})
    except BaseException:
        port.close()
        raise
    return _CACHE


def catalog_lines():
    lines = {}
    with open(os.path.join(ROOT, "plugins", "mmd_pmm", "catalog.tsv"), encoding="utf-8") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            key, language, text = line.rstrip("\n").split("\t")
            lines.setdefault(key, {})[language] = text
    return lines


def question_problems(cache):
    problems = []
    arm = cache["arms"]["cancel"]
    if len(arm["asked"]) != 1:
        problems.append("a dirty session was asked %d time(s)" % (len(arm["asked"]),))
        return problems
    asked = arm["asked"][0]
    if asked["title"] != "plugin.mmd_pmm.replace.title" or asked["question"] != "plugin.mmd_pmm.replace.question":
        problems.append("the question reads %r / %r, not the plugin's own keys"
                        % (asked["title"], asked["question"]))
    if asked["buttons"] != ["save", "discard", "cancel"]:
        problems.append("the offered answers are %r" % (asked["buttons"],))
    if asked["labels"] != ["plugin.mmd_pmm.save", "plugin.mmd_pmm.discard", "plugin.mmd_pmm.cancel"]:
        problems.append("the answer labels are %r, not the plugin's own keys" % (asked["labels"],))
    catalog = catalog_lines()
    for key in [asked["title"], asked["question"]] + asked["labels"]:
        if key not in catalog:
            problems.append("the plugin's catalog carries no %r line" % (key,))
    return problems


def cancel_problems(cache):
    problems = []
    arm = cache["arms"]["cancel"]
    if arm["instances"] != 1 or os.path.normcase(arm["model_path"]) != os.path.normcase(PENDULUM):
        problems.append("cancel replaced the session anyway: instances=%r model=%r"
                        % (arm["instances"], arm["model_path"]))
    if not arm["dirty"]:
        problems.append("the session was dirty and is now clean")
    if [one for kind, one in arm["said"] if kind == "failure"]:
        problems.append("cancel said the import failed: %r" % (arm["said"],))
    if arm["saved"]:
        problems.append("cancel wrote a file: %r" % (arm["saved"],))
    after = arm.get("save_to")
    control = cache["arms"]["same-setup"].get("save_to")
    if not after or not control:
        problems.append("the cancelled session was never written out")
    elif not (os.path.isfile(after) and os.path.isfile(control)):
        problems.append("a session file is missing: %r / %r" % (after, control))
    else:
        with open(after, "rb") as one, open(control, "rb") as other:
            if one.read() != other.read():
                problems.append("the cancelled session is not the session built the same way without an import")
    return problems


def same_setup_problems(cache):
    problems = []
    arm = cache["arms"]["same-setup"]
    if arm["asked"]:
        problems.append("the control arm asked a question it has no click for: %r" % (arm["asked"],))
    if arm["instances"] != 1 or os.path.normcase(arm["model_path"]) != os.path.normcase(PENDULUM):
        problems.append("the control session is not the one the cancel arm kept: instances=%r model=%r"
                        % (arm["instances"], arm["model_path"]))
    if not arm["dirty"]:
        problems.append("the control session is not dirty")
    return problems


def save_failure_problems(cache):
    problems = []
    arm = cache["arms"]["save-fail"]
    if arm["instances"] != 1 or os.path.normcase(arm["model_path"]) != os.path.normcase(PENDULUM):
        problems.append("a failed save let the project be replaced: instances=%r model=%r"
                        % (arm["instances"], arm["model_path"]))
    if not arm["dirty"]:
        problems.append("a failed save left the session clean")
    if not arm["saved"]:
        problems.append("the save dialog was never offered")
    failures = [one for kind, one in arm["said"] if kind == "failure"]
    if not failures:
        problems.append("a failed save said %r" % (arm["said"],))
    elif not [one for one in failures if "a-file.txt" in one]:
        problems.append("the failed save's row names no reason: %r" % (failures,))
    elif [one for one in failures if one.startswith("failed: ")]:
        problems.append("the failed save's row still repeats the stderr prefix: %r" % (failures,))
    reason = [line for line in arm.get("output", []) if "a-file.txt" in line]
    if not reason:
        problems.append("the run names no reason for the failed save: %r" % (arm.get("output", [])[-3:],))
    return problems


def save_success_problems(cache):
    problems = []
    arm = cache["arms"]["save-ok"]
    if len(arm["asked"]) != 1:
        problems.append("the dirty session was asked %d time(s)" % (len(arm["asked"]),))
    if not os.path.isfile(cache["saved"]):
        problems.append("the save the answer asked for wrote no file")
    if arm["instances"] != 1 or os.path.normcase(arm["model_path"]) != os.path.normcase(SECOND):
        problems.append("after the save the .pmm was not imported: instances=%r model=%r"
                        % (arm["instances"], arm["model_path"]))
    if arm["project_path"]:
        problems.append("the imported session carries the saved path %r" % (arm["project_path"],))
    return problems


def discard_problems(cache):
    problems = []
    arm = cache["arms"]["discard"]
    if arm["instances"] != 1 or os.path.normcase(arm["model_path"]) != os.path.normcase(SECOND):
        problems.append("discard did not let the .pmm in: instances=%r model=%r"
                        % (arm["instances"], arm["model_path"]))
    if arm["instances"] != 1 or not arm["dirty"]:
        problems.append("the imported session is not dirty")
    return problems


def clean_problems(cache):
    problems = []
    arm = cache["arms"]["clean"]
    if arm["asked"]:
        problems.append("a clean session was asked: %r" % (arm["asked"],))
    if os.path.normcase(arm["model_path"]) != os.path.normcase(SECOND):
        problems.append("the clean session did not take the .pmm: model=%r" % (arm["model_path"],))
    return problems


def all_problems(cache):
    return (question_problems(cache) + cancel_problems(cache) + same_setup_problems(cache)
            + save_failure_problems(cache) + save_success_problems(cache) + discard_problems(cache)
            + clean_problems(cache))


def doctored(changes):
    import copy
    cache = {"arms": copy.deepcopy(_CACHE["arms"]), "saved": _CACHE["saved"], "pmm": _CACHE["pmm"],
             "port": None}
    changes(cache)
    return cache


class TheReplaceQuestionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cache = the_window()

    @classmethod
    def tearDownClass(cls):
        port = cls.cache.get("port")
        if port is not None:
            port.close()

    def test_the_question_offers_the_plugins_own_three_answers(self):
        problems = question_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] asked: %r" % (self.cache["arms"]["cancel"]["asked"],))

    def test_cancel_keeps_the_session_as_it_was(self):
        problems = cancel_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] cancel: %r" % (self.cache["arms"]["cancel"],))

    def test_a_save_that_fails_replaces_nothing(self):
        problems = save_failure_problems(self.cache) + same_setup_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] save-fail: %r" % (self.cache["arms"]["save-fail"],))

    def test_a_save_that_works_is_written_before_the_import(self):
        problems = save_success_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] save-ok: %r" % (self.cache["arms"]["save-ok"],))

    def test_discard_lets_the_project_in(self):
        problems = discard_problems(self.cache) + clean_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] discard: %r" % (self.cache["arms"]["discard"],))
        print("[PMM] clean: %r" % (self.cache["arms"]["clean"],))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cache = the_window()

    def setUp(self):
        self.assertEqual(all_problems(self.cache), [], "the control reading is not green")

    def test_a_cancel_that_replaced_the_session_is_red(self):
        def replaced(cache):
            cache["arms"]["cancel"]["model_path"] = SECOND

        problems = cancel_problems(doctored(replaced))
        self.assertTrue(problems, "cancel that replaced the session was accepted")
        self.assertIn("cancel replaced", " ".join(problems))
        print("[PMM] counter-proof (cancel replaced): %s" % problems[0][:160])

    def test_a_clean_session_that_was_asked_is_red(self):
        def asked(cache):
            cache["arms"]["clean"]["asked"].append({"title": "x", "question": "y", "buttons": [], "labels": []})

        problems = clean_problems(doctored(asked))
        self.assertTrue(problems, "a question asked of a clean session was accepted")
        self.assertIn("clean session was asked", " ".join(problems))
        print("[PMM] counter-proof (clean asked): %s" % problems[0][:160])

    def test_a_question_with_other_answers_is_red(self):
        def wrong(cache):
            cache["arms"]["cancel"]["asked"][0]["buttons"] = ["yes", "no"]

        problems = question_problems(doctored(wrong))
        self.assertTrue(problems, "a question offering other answers was accepted")
        self.assertIn("offered answers", " ".join(problems))
        print("[PMM] counter-proof (other answers): %s" % problems[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
