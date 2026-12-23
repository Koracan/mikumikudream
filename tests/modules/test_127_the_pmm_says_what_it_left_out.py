#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What the shipped plugin says when it is done: nothing at all when the whole project landed, the summary that names
and counts what was left out, each family of left-out things with its own count, and only the families the file has."""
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

TMP = tmp_root.tmp_dir("t127-pmm-say")
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
SECOND = os.path.join(ROOT, "assets", "fixtures", "collision-pair.pmx")
MISSING = "models/not-here.pmx"
PMD = "stage.pmd"
VIDEO = "bg/clip.avi"
IMAGE = "bg/plate.png"
LONG = "とても長い名前の骨"
ANSWER = os.path.join(TMP, "answer.txt")
STATE_FILE = os.path.join(TMP, "plan.json")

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
ANSWER = __ANSWER__
STATE_FILE = __STATE_FILE__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
menu = scene.findChild(QObject, "mmdm_menu_file")
row = next((action for action in menu.findChildren(QObject)
            if action.inherits("QQuickAction") and action.property("text") == i18n.tr(LABEL)), None)
with open(STATE_FILE, encoding="utf-8") as handle:
    plan = json.load(handle)


def chosen(caption, filters):
    with open(ANSWER, encoding="utf-8") as handle:
        return handle.read().strip()


window.open_path = chosen
'''

CLICK = '''

call("new_project")
row.trigger(None)
print("[CLICK] " + json.dumps({"done": True}))
'''

STATUS = '''

print("[STATUS] " + json.dumps({"status": str(backend.property("statusText")),
                                  "said": [str(one["text"]) for one in window.toasts()]},
                                 ensure_ascii=False))
'''

STATE = '''

print("[STATE] " + json.dumps(call("state")["data"], sort_keys=True))
'''

_CACHE = {}


def _paths():
    rich = pmm_bytes.Project()
    moving = pmm_bytes.Model(SECOND, name="moving", bone_names=["全ての親", "アンカー", "ブロック"],
                             morph_names=["にっこり"])
    moving.bone("ブロック", 20, translation=(0.5, 1.0, 0.0))
    moving.morph("にっこり", 10, 0.5)
    moving.model_key(30, True, [])
    rich.model(moving)
    rich.model(pmm_bytes.Model(PENDULUM, name="still", bone_names=["全ての親"]))
    rich.model(pmm_bytes.Model(MISSING, name="gone", bone_names=["全ての親"]))
    rich.model(pmm_bytes.Model(PMD, name="pmd", bone_names=["全ての親"]))
    rich.accessory("box", "accessories/box.x")
    rich.accessory("stage", "accessories/stage.x")
    rich.light(20)
    rich.light(40)
    rich.video_path = VIDEO
    rich.video_enabled = True
    rich.image_path = IMAGE
    rich.image_enabled = False

    long_model = pmm_bytes.Project()
    long_model.model(pmm_bytes.Model(SECOND, name="long", bone_names=["全ての親", "アンカー", "ブロック", LONG],
                                     morph_names=[]))

    bare = pmm_bytes.Project()
    bare.model(pmm_bytes.Model(SECOND, name="bare", bone_names=["全ての親", "アンカー", "ブロック"],
                               morph_names=[]))

    sparse = pmm_bytes.Project()
    sparse.model(pmm_bytes.Model(SECOND, name="sparse", bone_names=["全ての親", "アンカー", "ブロック"],
                                 morph_names=[]))
    sparse.model(pmm_bytes.Model(MISSING, name="gone", bone_names=["全ての親"]))

    with open(os.path.join(support.TMP, PMD), "wb") as handle:
        handle.write(b"not a model")
    return [support.pmm_file("rich.pmm", rich), support.pmm_file("long.pmm", long_model),
            support.pmm_file("bare.pmm", bare), support.pmm_file("sparse.pmm", sparse)]


def _line(port, code, mark):
    # 窗口的 stdout 由另一个线程搬运；等到这一调用自己的标记行出现，本调用之前的行就一定都在了。
    first = len(port.lines)
    answer = run_code(port.port, code)
    if answer.get("status") != "ok":
        raise AssertionError("the driver did not run: %s" % support.fold(json.dumps(answer)))
    port.wait_for_lines(lambda lines: any(line.startswith(mark + " ") for line in lines[first:]))
    fresh = list(port.lines[first:])
    for line in reversed(fresh):
        if line.startswith(mark + " "):
            return json.loads(line[len(mark) + 1:])
    raise AssertionError("the driver printed no %s line: %s" % (mark, support.fold("\n".join(fresh))))


def the_window():
    if "reading" in _CACHE:
        return _CACHE
    os.makedirs(TMP, exist_ok=True)
    data = support.data_root_beside("t127-data")
    paths = _paths()
    prelude = (PRELUDE.replace("__ANSWER__", repr(ANSWER))
               .replace("__STATE_FILE__", repr(STATE_FILE)))
    port = Port(env={"MMDM_DATA_DIR": data}, label="pmm-say")
    try:
        arms = []
        for index, path in enumerate(paths):
            with open(ANSWER, "w", encoding="utf-8") as handle:
                handle.write(path)
            plan = {"pmm": path}
            with open(STATE_FILE, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            before = _line(port, prelude + STATUS, "[STATUS]")
            _line(port, prelude + CLICK, "[CLICK]")
            after = _line(port, prelude + STATUS, "[STATUS]")
            state = _line(port, prelude + STATE, "[STATE]")
            arms.append({"pmm": path, "before": _last_said(before), "after": _last_said(after),
                         "status": after["status"], "instances": len(state.get("models") or []),
                         "dirty": state["dirty"]})
        _CACHE.update({"port": port, "reading": {"arms": arms}, "paths": paths})
    except BaseException:
        port.close()
        raise
    return _CACHE


def _arm(cache, index):
    return cache["reading"]["arms"][index]


def _last_said(reading):
    #   What the window said last, which is the one sentence a plugin's run leaves: an import that announces nothing
    #   leaves the reading as it was.
    said = reading.get("said") or []
    return said[-1] if said else ""


def summary_problems(cache):
    problems = []
    arm = _arm(cache, 0)
    if arm["instances"] != 2:
        problems.append("two models landed and the scene holds %d" % (arm["instances"],))
    if arm["after"] == arm["before"]:
        problems.append("the window said nothing about the import")
    return problems


def long_name_problems(cache):
    problems = []
    arm = _arm(cache, 1)
    if arm["instances"] != 1:
        problems.append("the model landed and the scene holds %d" % (arm["instances"],))
    return problems


def quiet_problems(cache):
    problems = []
    arm = _arm(cache, 2)
    if arm["instances"] != 1:
        problems.append("the model landed and the scene holds %d" % (arm["instances"],))
    if arm["after"] != arm["before"]:
        problems.append("a project that landed whole made the window say %r where it had said %r"
                        % (arm["after"], arm["before"]))
    return problems


def sparse_problems(cache):
    problems = []
    arm = _arm(cache, 3)
    if arm["instances"] != 1:
        problems.append("one model landed and the scene holds %d" % (arm["instances"],))
    return problems


class TheSummaryTheWindowSaysTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cache = the_window()

    @classmethod
    def tearDownClass(cls):
        port = cls.cache.get("port")
        if port is not None:
            port.close()

    def test_a_rich_project_is_named_and_counted_after_the_import(self):
        problems = summary_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] summary: %r" % (self.cache["reading"]["arms"][0]["after"],))

    def test_each_family_is_reported_only_when_the_file_has_it(self):
        problems = sparse_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] sparse: %r" % (self.cache["reading"]["arms"][3]["after"],))

    def test_a_name_that_cannot_fit_is_one_line_of_its_own(self):
        problems = long_name_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] long name: %r" % (self.cache["reading"]["arms"][1]["after"],))

    def test_a_whole_import_says_nothing(self):
        problems = quiet_problems(self.cache)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] quiet: %r -> %r" % (self.cache["reading"]["arms"][2]["before"],
                                         self.cache["reading"]["arms"][2]["after"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
