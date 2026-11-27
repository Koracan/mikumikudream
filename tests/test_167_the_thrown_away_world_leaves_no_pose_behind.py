#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""丢掉的世界不在姿态里留下自己：扔完之后这一帧的姿态是动作给的，重建出来的世界是同一个值第一次建出来的那一个。

一个夹具、一个物理档、一帧。世界在那条夹具上把四根骨写回得很远，所以「从动作的姿态播种」与「从上一座世界的答案播种」
是两件看得见的事。四条主张：扔完那一刻（还没读世界）这一帧的姿态等于同一帧把物理关掉的那一份；随后读一次建出来的
世界等于同一个值在同一个预览里第一次建出来的那一个；连按两次、每次读同一帧，两次逐骨相同；反证那一侧——导出预览
在任何一次这样的重读上读数不变，同一份场景烘出来的产物字节前后不变。
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE,):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                        # noqa: E402

TMP = tmp_root.tmp_dir("t167-the-thrown-away-world-leaves-no-pose-behind")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "chain-pinned.pmx")
MOTION = os.path.join(FIXTURES, "chain-pinned.vmd")
MARK = "[T167] "
FRAME = 60

CALLS = r"""
import json
import os
import sys

import mmdm

MODEL, MOTION, WORK, MARK = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
FRAME = 60


def call(_operator, **params):
    try:
        return mmdm.invoke_operator(_operator, **params).get("data") or {}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        why = ((held or {}).get("error") if isinstance(held, dict) else None) or str(exc)[:600]
        raise SystemExit("%s(%r) failed: %s" % (_operator, params, why))


def bones(tag):
    path = os.path.join(WORK, "bones-%s.jsonl" % tag)
    if os.path.isfile(path):
        os.remove(path)
    call("dump_bones", output=path)
    found = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            one = json.loads(line)
            found[one["bone"]] = [one["m"][i] for i in range(16)]
    return found


def scene(preview):
    call("new_project")
    call("add_model", path=MODEL)
    call("open_motion", path=MOTION)
    call("switch_physics", on=True)
    call("set_preview", name=preview)


def carried(preview):
    scene(preview)
    for frame in range(0, FRAME + 1):
        call("set_frame", frame=frame)


out = {}

scene("real-time")
call("set_frame", frame=FRAME)
out["first_build"] = bones("first-build")

scene("real-time")
call("switch_physics", on=False)
call("set_frame", frame=FRAME)
out["animation"] = bones("animation")

carried("real-time")
out["carried"] = bones("carried")
out["thrown"] = call("reset_physics")
out["right_after_the_throw"] = bones("right-after-the-throw")
call("set_frame", frame=FRAME)
out["rebuilt"] = bones("rebuilt")
out["thrown_again"] = call("reset_physics")
call("set_frame", frame=FRAME)
out["rebuilt_again"] = bones("rebuilt-again")

scene("export")
call("set_frame", frame=FRAME)
out["export_one"] = bones("export-one")
call("set_frame", frame=FRAME)
out["export_again"] = bones("export-again")

carried("real-time")
call("reset_physics")
call("set_preview", name="export")
call("set_frame", frame=FRAME)
out["export_after_the_throw"] = bones("export-after-the-throw")

out["driven"] = sorted(name for name in out["carried"]
                       if out["carried"][name] != out["animation"].get(name))
print(MARK + json.dumps(out, ensure_ascii=False))
"""

BAKE = r"""
import hashlib
import json
import os
import sys

import mmdm

MODEL, MOTION, WORK, ARM, MARK = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
FRAME = 60


def call(_operator, **params):
    try:
        return mmdm.invoke_operator(_operator, **params).get("data") or {}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        why = ((held or {}).get("error") if isinstance(held, dict) else None) or str(exc)[:600]
        raise SystemExit("%s(%r) failed: %s" % (_operator, params, why))


def wait():
    progress = {}
    for _ in range(200000):
        progress = call("export_progress")
        if progress.get("finished"):
            break
    return progress


call("new_project")
call("add_model", path=MODEL)
call("open_motion", path=MOTION)
if ARM != "untouched":
    call("set_preview", name="real-time")
    for frame in range(0, FRAME + 1):
        call("set_frame", frame=frame)
if ARM == "thrown":
    call("reset_physics")
product = os.path.join(WORK, "baked-%s.vmd" % ARM)
call("export_baked_vmd", paths=[product], first_frame=0, last_frame=FRAME)
progress = wait()
out = {"arm": ARM, "finished": progress.get("finished") is True, "bytes": 0, "sha256": None}
if os.path.isfile(product):
    with open(product, "rb") as handle:
        out["sha256"] = hashlib.sha256(handle.read()).hexdigest()
    out["bytes"] = os.path.getsize(product)
print(MARK + json.dumps(out, ensure_ascii=False))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run_script(text, name, argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    done = subprocess.run([MMDM, "python", path, "--"] + argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script %s did not run (rc=%d): %s"
                             % (name, done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
    reading = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    if reading is None:
        raise AssertionError("the script %s printed no reading line: %s"
                             % (name, fold((done.stdout or "") + (done.stderr or ""))))
    return reading


_READ = {}
_BAKED = {}


def the_read():
    if "run" not in _READ:
        missing = [path for path in (MMDM, MODEL, MOTION) if not os.path.isfile(path)]
        if missing:
            raise AssertionError("this criterion cannot run: %r are not there (looked for the executable at %s and"
                                 " the fixtures in %s; mise run build makes the first one)"
                                 % (missing, MMDM, FIXTURES))
        if os.path.isdir(TMP):
            shutil.rmtree(TMP)
        work = os.path.join(TMP, "work")
        os.makedirs(work)
        _READ["run"] = run_script(CALLS, "worlds.py", [MODEL, MOTION, work, MARK])
    return _READ["run"]


def the_bake():
    if "run" not in _BAKED:
        the_read()
        work = os.path.join(TMP, "work")
        _BAKED["run"] = dict((arm, run_script(BAKE, "bake-%s.py" % arm, [MODEL, MOTION, work, arm, MARK]))
                             for arm in ("untouched", "carried", "thrown"))
    return _BAKED["run"]


def place(matrix):
    return [round(matrix[3], 4), round(matrix[7], 4), round(matrix[11], 4)]


def bone_problems(read, left, right, why):
    """两份姿态逐骨（整条世界矩阵）比对：哪一根骨在哪一份里站在哪里，一句话说清。"""
    problems = []
    held, wanted = read.get(left) or {}, read.get(right) or {}
    if not held or not wanted:
        return ["%s: one of the two poses is not there (%r carries %d bone(s), %r carries %d)"
                % (why, left, len(held), right, len(wanted))]
    missing = sorted(set(held) - set(wanted)) + sorted(set(wanted) - set(held))
    if missing:
        problems.append("%s: the two poses carry different bones (%r)" % (why, missing[:6]))
    moved = [name for name in held if name in wanted and held[name] != wanted[name]]
    if moved:
        problems.append("%s: %d bone(s) differ, e.g. %r stands at %r in %r while it stands at %r in %r"
                        % (why, len(moved), moved[0], place(held[moved[0]]), left,
                           place(wanted[moved[0]]), right))
    return problems


class TheThrownAwayWorldLeavesNoPoseBehindTest(unittest.TestCase):
    """扔掉的世界的产物不许留在这一帧，也不许当下一座世界的种子。"""

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_the_fixture_carries_bones_the_world_drives(self):
        driven = self.read.get("driven") or []
        self.assertTrue(driven, "no bone of %s reads differently with the world on than with it off: this criterion"
                                " has nothing to stand on" % os.path.basename(MODEL))
        print("%sworld write-back moves %d bone(s) of %s at frame %d: %r"
              % (MARK, len(driven), os.path.basename(MODEL), FRAME, driven))

    def test_the_pose_right_after_the_throw_is_the_one_the_motion_gives(self):
        read = self.read
        self.assertTrue((read.get("thrown") or {}).get("written"),
                        "reset_physics did not throw a world away: %r" % (read.get("thrown"),))
        problems = bone_problems(read, "right_after_the_throw", "animation",
                                 "right after the throw the frame still carries the pose of the world that was"
                                 " thrown away, not the animated one")
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sright after the throw the frame carries the pose the motion gives at frame %d, and none of the"
              " world that was thrown away" % (MARK, FRAME))

    def test_the_world_built_again_is_the_world_a_first_build_gives(self):
        problems = bone_problems(self.read, "rebuilt", "first_build",
                                 "the world built again is not the world the same value builds out of nothing")
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe world built after the throw is the world the same scene at frame %d builds out of nothing,"
              " bone for bone" % (MARK, FRAME))

    def test_the_button_has_a_fixed_point(self):
        read = self.read
        self.assertTrue((read.get("thrown_again") or {}).get("written"),
                        "the second reset_physics did not throw a world away: %r" % (read.get("thrown_again"),))
        problems = bone_problems(read, "rebuilt_again", "rebuilt",
                                 "throwing the world away a second time and reading the same frame hands out another"
                                 " pose")
        self.assertEqual(problems, [], "\n".join(problems))
        print("%stwo throws in a row hand out the same world at frame %d: the button has a fixed point"
              % (MARK, FRAME))


class TheExportPreviewAndTheBakeDoNotSeeTheThrowTest(unittest.TestCase):
    """反证那一侧：交付读的那一份与产物都不该被这一改动到。"""

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()
        cls.baked = the_bake()

    def test_the_export_read_is_the_same_after_a_realtime_world_was_thrown_away(self):
        read = self.read
        problems = bone_problems(read, "export_after_the_throw", "export_one",
                                 "the export preview reads another pose on the same frame after a real-time world"
                                 " was thrown away")
        problems += bone_problems(read, "export_again", "export_one",
                                  "the export preview reads another pose when the same frame is read twice")
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe export preview reads the same pose at frame %d before, after, and after a real-time world was"
              " thrown away" % (MARK, FRAME))

    def test_the_baked_product_keeps_its_bytes(self):
        baked = self.baked
        problems = []
        for arm in ("untouched", "carried", "thrown"):
            one = baked.get(arm) or {}
            if one.get("finished") is not True:
                problems.append("the bake of the %r session did not finish: %r" % (arm, one))
            elif not one.get("sha256"):
                problems.append("the bake of the %r session landed no product: %r" % (arm, one))
        digests = dict((arm, (baked.get(arm) or {}).get("sha256")) for arm in ("untouched", "carried", "thrown"))
        if len(set(digests.values())) > 1:
            problems.append("the same scene baked to different bytes depending on what the store did before it: %r"
                            % (digests,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe same scene bakes to one product (%s, %r bytes) whether a real-time world was carried, thrown"
              " away, or never built" % (MARK, digests["untouched"][:16], (baked["untouched"] or {}).get("bytes")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
