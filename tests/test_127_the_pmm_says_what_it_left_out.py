#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root that holds the shipped plugin and judges what its run says.
"""What the shipped plugin says when it is done: nothing at all when the whole project landed, the summary that names
and counts what was left out, each family of left-out things with its own count, and only the families the file has."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools"), os.path.join(ROOT, "plugins", "mmd_pmm")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pmm  # noqa: E402
import pmm_bytes  # noqa: E402
import pmm_import_support as support  # noqa: E402
import tmp_root  # noqa: E402
import tracks  # noqa: E402
import vmd  # noqa: E402
from control_port_support import Port, run_code, WINDOW_LANGUAGE  # noqa: E402

TMP = tmp_root.tmp_dir("t127-pmm-say")
PMM_CATALOG = os.path.join(ROOT, "plugins", "mmd_pmm", "catalog.tsv")
MAIN_CATALOG = os.path.join(ROOT, "i18n", "catalog.tsv")
ROW = "mmdm_plugin_row_mmd_pmm_import_pmm"
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
SECOND = os.path.join(ROOT, "assets", "fixtures", "collision-pair.pmx")
MISSING = "models/not-here.pmx"
PMD = "stage.pmd"
VIDEO = "bg/clip.avi"
IMAGE = "bg/plate.png"
LONG = "とても長い名前の骨"
ANSWER = os.path.join(TMP, "answer.txt")
STATE_FILE = os.path.join(TMP, "plan.json")

PRELUDE = r'''
import json
import os

import mmdm
import mmdm_dialogs
import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

ROW = __ROW__
ANSWER = __ANSWER__
STATE_FILE = __STATE_FILE__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
row = scene.findChild(QObject, ROW)
with open(STATE_FILE, encoding="utf-8") as handle:
    plan = json.load(handle)


def chosen(caption, kind, patterns):
    with open(ANSWER, encoding="utf-8") as handle:
        return handle.read().strip()


mmdm_dialogs.open_path = chosen
'''

CLICK = '''

mmdm.invoke_operator("new_project")
row.click()
saved_to = plan.get("save_to")
if saved_to:
    mmdm.invoke_operator("save_project", path=saved_to)
print("[CLICK] " + json.dumps({"done": True, "saved_to": saved_to}))
'''

STATUS = '''

print("[STATUS] " + json.dumps({"status": str(backend.property("statusText")),
                                  "said": [str(one["text"]) for one in mmdm_ui.toasts()]},
                                 ensure_ascii=False))
'''

STATE = '''

print("[STATE] " + json.dumps(mmdm.invoke_operator("state")["data"], sort_keys=True))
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
    first = len(port.lines)
    run_code(port.port, code)
    for line in reversed(list(port.lines[first:])):
        if line.startswith(mark + " "):
            return json.loads(line[len(mark) + 1:])
    raise AssertionError("the driver printed no %s line: %s"
                         % (mark, support.fold("\n".join(port.lines[first:]))))


def the_window():
    if "reading" in _CACHE:
        return _CACHE
    os.makedirs(TMP, exist_ok=True)
    data = support.plugin_data_root("t127-data")
    paths = _paths()
    prelude = (PRELUDE.replace("__ROW__", repr(ROW)).replace("__ANSWER__", repr(ANSWER))
               .replace("__STATE_FILE__", repr(STATE_FILE)))
    port = Port(env={"MMDM_DATA_DIR": data}, label="pmm-say")
    try:
        arms = []
        for index, path in enumerate(paths):
            with open(ANSWER, "w", encoding="utf-8") as handle:
                handle.write(path)
            plan = {"pmm": path}
            if index == 0:
                plan["save_to"] = os.path.join(TMP, "rich.project.json")
            with open(STATE_FILE, "w", encoding="utf-8") as handle:
                json.dump(plan, handle)
            before = _line(port, prelude + STATUS, "[STATUS]")
            _line(port, prelude + CLICK, "[CLICK]")
            after = _line(port, prelude + STATUS, "[STATUS]")
            state = _line(port, prelude + STATE, "[STATE]")
            arms.append({"pmm": path, "before": _last_said(before), "after": _last_said(after),
                         "status": after["status"], "save_to": plan.get("save_to"),
                         "instances": state["instances"], "dirty": state["dirty"]})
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


_CATALOGS = {}


def _catalog(path):
    if path not in _CATALOGS:
        lines = {}
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("#") or not line.strip():
                    continue
                key, language, value = line.rstrip("\n").split("\t", 2)
                lines[(key, language)] = value
        _CATALOGS[path] = lines
    return _CATALOGS[path]


def _told(path, key, *values):
    #   判据按同一份目录拼出该有的那句：目录改措辞，这里跟着改；少一族、数错了，才红。
    return _catalog(path)[(key, WINDOW_LANGUAGE)] % values


def _framed(sentence):
    #   插件那句话经窗口自己那一行框进来，框也是目录里的（界面目录那一侧用 %1）。
    frame = _catalog(MAIN_CATALOG)[("toast.problem.plugin_status", WINDOW_LANGUAGE)]
    return frame.replace("%1", sentence)


def _summary(imported, bone_keys, morph_keys, phrases):
    return _framed(_told(PMM_CATALOG, "plugin.mmd_pmm.summary", imported, bone_keys, morph_keys, 0, 0,
                         ", ".join(phrases)))


def _rich_phrases():
    return [_told(PMM_CATALOG, "plugin.mmd_pmm.note.accessories", 2),
            _told(PMM_CATALOG, "plugin.mmd_pmm.note.light_keys", 2),
            _told(PMM_CATALOG, "plugin.mmd_pmm.note.background_video", VIDEO,
                  _told(PMM_CATALOG, "plugin.mmd_pmm.note.enabled")),
            _told(PMM_CATALOG, "plugin.mmd_pmm.note.background_image", IMAGE,
                  _told(PMM_CATALOG, "plugin.mmd_pmm.note.disabled")),
            _told(PMM_CATALOG, "plugin.mmd_pmm.note.display_keys", 1),
            _told(PMM_CATALOG, "plugin.mmd_pmm.note.missing", MISSING),
            _told(PMM_CATALOG, "plugin.mmd_pmm.note.pmd", os.path.normpath(os.path.join(support.TMP, PMD)))]


def _counts(cache, index, models):
    document = pmm.load(cache["paths"][index])
    landed = document.models[:models]
    return (sum(len(tracks.bone_key_rows(model)) for model in landed),
            sum(len(tracks.morph_key_rows(model)) for model in landed))


def _rich_counts(cache):
    return _counts(cache, 0, 2)


def summary_problems(cache):
    problems = []
    arm = _arm(cache, 0)
    line = arm["after"] or ""
    bone_total, morph_total = _rich_counts(cache)
    wanted = _summary(2, bone_total, morph_total, _rich_phrases())
    if line != wanted:
        problems.append("the summary says %r instead of %r" % (line, wanted))
    if arm["instances"] != 2:
        problems.append("two models landed and the scene holds %d" % (arm["instances"],))
    if arm["after"] == arm["before"]:
        problems.append("the window said nothing about the import")
    if "imported" in (arm["status"] or "") or not (arm["status"] or "").startswith("session:"):
        problems.append("the summary landed on the status line: %r" % (arm["status"],))
    if arm["save_to"]:
        session = support.read_project(arm["save_to"])
        models = session["scene"]["models"]
        keys = sum(len(track["keys"]) for track in models[0]["motion"]["bone_tracks"]) + \
            sum(len(track["keys"]) for track in models[1]["motion"]["bone_tracks"])
        morphs = sum(len(track["keys"]) for track in models[0]["motion"]["morph_tracks"]) + \
            sum(len(track["keys"]) for track in models[1]["motion"]["morph_tracks"])
        if len(models) != arm["instances"]:
            problems.append("the summary counts %d model(s) and the session holds %d"
                            % (arm["instances"], len(models)))
        if keys != bone_total or morphs != morph_total:
            problems.append("the session holds %d bone and %d morph key(s) while the summary says %r"
                            % (keys, morphs, line))
    return problems


def long_name_problems(cache):
    problems = []
    arm = _arm(cache, 1)
    line = arm["after"] or ""
    wanted = _framed(_told(PMM_CATALOG, "plugin.mmd_pmm.note.bone_names_over", SECOND, 1, vmd.NAME_BYTES))
    if line != wanted:
        problems.append("the line says %r instead of %r" % (line, wanted))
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
    line = arm["after"] or ""
    bone_total, morph_total = _counts(cache, 3, 1)
    wanted = _summary(1, bone_total, morph_total, [_told(PMM_CATALOG, "plugin.mmd_pmm.note.missing", MISSING)])
    if line != wanted:
        problems.append("the sparse project's summary says %r instead of %r" % (line, wanted))
    if arm["instances"] != 1:
        problems.append("one model landed and the scene holds %d" % (arm["instances"],))
    return problems


def all_problems(cache):
    if cache["reading"] is None:
        return ["the driver printed no reading"]
    return (summary_problems(cache) + long_name_problems(cache) + quiet_problems(cache)
            + sparse_problems(cache))


def doctored(changes):
    import copy
    cache = {"reading": copy.deepcopy(_CACHE["reading"]), "paths": _CACHE["paths"], "port": None}
    changes(cache)
    return cache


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


class TheDoctoredReadingsGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cache = the_window()

    def setUp(self):
        self.assertEqual(all_problems(self.cache), [], "the control reading is not green")

    def test_a_summary_that_leaves_a_phrase_out_is_red(self):
        def drop(cache):
            bone_total, morph_total = _rich_counts(cache)
            cache["reading"]["arms"][0]["after"] = _summary(2, bone_total, morph_total, _rich_phrases()[1:])

        problems = summary_problems(doctored(drop))
        self.assertTrue(problems, "a summary that forgot the accessories was accepted")
        self.assertIn("the summary says", " ".join(problems))
        print("[PMM] counter-proof (phrase dropped): %s" % problems[0][:160])

    def test_a_count_that_disagrees_with_the_session_is_red(self):
        def miscount(cache):
            bone_total, morph_total = _rich_counts(cache)
            cache["reading"]["arms"][0]["after"] = _summary(99, bone_total, morph_total, _rich_phrases())

        problems = summary_problems(doctored(miscount))
        self.assertTrue(problems, "a summary with a wrong key count was accepted")
        self.assertIn("the summary says", " ".join(problems))
        print("[PMM] counter-proof (count wrong): %s" % problems[0][:160])

    def test_a_family_that_is_not_in_the_file_must_not_be_named(self):
        def named(cache):
            light = _told(PMM_CATALOG, "plugin.mmd_pmm.note.light_keys", 0)
            cache["reading"]["arms"][3]["after"] = cache["reading"]["arms"][3]["after"] + ", " + light

        problems = sparse_problems(doctored(named))
        self.assertTrue(problems, "a summary naming a family the file does not have was accepted")
        self.assertIn("the sparse project's summary says", " ".join(problems))
        print("[PMM] counter-proof (absent family named): %s" % problems[0][:160])

    def test_a_quiet_import_that_says_something_is_red(self):
        def noisy(cache):
            cache["reading"]["arms"][2]["after"] = "imported 1 model(s): 0 bone key(s)"

        problems = quiet_problems(doctored(noisy))
        self.assertTrue(problems, "a whole import that still announced itself was accepted")
        self.assertIn("made the window say", " ".join(problems))
        print("[PMM] counter-proof (quiet import speaks): %s" % problems[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
