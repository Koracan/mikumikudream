#!/usr/bin/env python3
import json
import os
import shutil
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
from tools.common import hashing  # noqa: E402

TMP = tmp_root.tmp_dir("t189-the-world-continues-from-its-own-state")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
MMDM = product_exe.cli()
MARK = "[T189] "

SCRIPT = operator_call_support.prelude() + """
import json
import os
import sys

MODE, TARGET, MODEL, MOTION, WORK, MARK = sys.argv[1:7]


def setup():
    call("new_project")
    call("add_model", path=MODEL)
    call("select_row", row="model:0")
    call("open_motion", path=MOTION)


def data(op, **params):
    answer = call(op, **params)
    if not answer.get("ok"):
        raise RuntimeError("%s refused: %s" % (op, answer.get("error")))
    return answer.get("data")


def snapshot(frame, tag):
    data("set_frame", frame=frame)
    diag = data("_world_diagnostics")
    path = os.path.join(WORK, tag + ".jsonl")
    if os.path.isfile(path):
        os.remove(path)
    data("dump_bones", output=path)
    return {"state": diag["state_identity"], "prefix": diag["prefix_identity"],
            "world_builds": diag["world_builds"],
            "hit": diag["hit"], "substeps": diag["substeps"], "path": path}


setup()
if MODE == "cold":
    out = snapshot(int(TARGET), "direct")
else:
    out = {}
    data("push_checkpoint", label="base")
    data("set_frame", frame=4)
    out["f12"] = snapshot(12, "12")
    with open(out["f12"]["path"], encoding="utf-8") as handle:
        names = [json.loads(line)["bone"] for line in handle]
    pivot = next(name for name in names if data("motion_key", name=name, frame=40))
    data("motion_set_key", name=pivot, frame=50, translation=[0.0, -1.5, 0.5],
         rotation=[0.0, 0.0, 0.0, 1.0])
    out["edit_max"] = data("timeline")["max_key_frame"]
    data("push_checkpoint", label="future")
    out["f16_edited"] = snapshot(16, "16-edited")
    data("undo")
    out["f16_undone"] = snapshot(16, "16-undone")
    curve = {"translation_x": [20, 30, 40, 50], "translation_y": [20, 30, 40, 50],
             "translation_z": [20, 30, 40, 50], "rotation": [20, 30, 40, 50]}
    data("motion_set_key", name=pivot, frame=40, interpolation=curve)
    data("push_checkpoint", label="near")
    out["f16_near"] = snapshot(16, "16-near")
    data("undo")
    out["f16_near_undone"] = snapshot(16, "16-near-undone")
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def with_poses(report):
    if "path" in report:
        report["pose"] = hashing.sha256_file(report["path"])
    for value in report.values():
        if isinstance(value, dict):
            with_poses(value)
    return report


_RUN = {}


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    missing = [path for path in (MMDM, MODEL, MOTION) if not os.path.isfile(path)]
    if missing:
        raise AssertionError("this criterion cannot run: %r are not there (looked for the executable at %s,"
                             " the fixtures in %s; mise run build makes the first one)" % (missing, MMDM, FIXTURES))
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    work = os.path.join(TMP, "work")
    os.makedirs(work)
    script = os.path.join(TMP, "world-continues.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)

    def run(mode, target):
        done = subprocess.run([MMDM, "python", script, "--", mode, str(target), MODEL, MOTION, work, MARK],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            raise AssertionError("the %s script did not run (rc=%d): %s"
                                 % (mode, done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
        for line in reversed((done.stdout or "").splitlines()):
            if line.startswith(MARK):
                return with_poses(json.loads(line[len(MARK):]))
        raise AssertionError("the %s script printed no reading line: %s"
                             % (mode, fold((done.stdout or "") + (done.stderr or ""))))

    _RUN["run"] = {"cold12": run("cold", 12), "cold16": run("cold", 16), "warm": run("warm", 0)}
    return _RUN["run"]


class TheWorldContinuesFromItsOwnStateTest(unittest.TestCase):

    def test_segmented_reads_match_single_jump_without_reseed(self):
        reports = the_run()
        cold12, cold16, warm = reports["cold12"], reports["cold16"], reports["warm"]
        self.assertNotEqual(cold12["state"], cold16["state"])
        self.assertNotEqual(cold12["prefix"], cold16["prefix"])
        for cold, key in ((cold12, "f12"), (cold16, "f16_edited"), (cold16, "f16_undone"),
                          (cold16, "f16_near_undone")):
            snap = warm[key]
            self.assertEqual(cold["state"], snap["state"], "%s state differs from the single jump" % key)
            self.assertEqual(cold["prefix"], snap["prefix"], "%s prefix differs from the single jump" % key)
            self.assertEqual(cold["pose"], snap["pose"], "%s pose differs from the single jump" % key)
            self.assertEqual(1, snap["world_builds"], "%s rebuilt the world" % key)
        for key in ("f16_undone", "f16_near_undone"):
            self.assertTrue(warm[key]["hit"], "%s did not reuse the earlier output" % key)
            self.assertEqual(0, warm[key]["substeps"], "%s stepped the world" % key)

    def test_a_future_edit_keeps_the_prefix_and_near_interpolation_changes_it(self):
        reports = the_run()
        cold16, warm = reports["cold16"], reports["warm"]
        self.assertEqual(50, warm["edit_max"], "the future key did not extend the motion")
        self.assertEqual(cold16["prefix"], warm["f16_edited"]["prefix"])
        self.assertEqual(cold16["pose"], warm["f16_edited"]["pose"])
        near = warm["f16_near"]
        self.assertNotEqual(cold16["prefix"], near["prefix"], "the interpolation edit left the prefix unchanged")
        self.assertNotEqual(cold16["pose"], near["pose"], "the interpolation edit left the pose unchanged")
        self.assertEqual(1, near["world_builds"], "the interpolation edit rebuilt the world")


if __name__ == "__main__":
    unittest.main()
