#!/usr/bin/env python3
"""第四刀（票 08）：删掉的三条是同一件坏事的第二处读数与前置 —— 父骨动画平移不动（子骨那条已隐含）、子骨不在别的轴上漂（MMD 真值那条逐点多覆盖它）、烘焙时父骨保住自己的键（反向变换那条已隐含）；重新立的条件：它读到的是另一份产品读数。"""
import importlib.util
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("c3")

MODEL = os.path.join(FIXTURES, "append-translate.pmx")
MOTION = os.path.join(FIXTURES, "append-translate.vmd")

MODEL_SHA256 = "a5969239e2cdb14e2f095fc7c52dca701f21476c9aaf640cc8d984502faffa16"
MOTION_SHA256 = "c32657511611a90af3601919c0e11dc10641dafe4362fa74d5e4a8e1096ff303"

PARENT = "付与親"
CHILD_FULL = "移動付与子1"
CHILD_HALF = "移動付与子2"
CONTROL = "対照"
ROOT_BONE = "全ての親"
BONES = (ROOT_BONE, PARENT, CHILD_FULL, CHILD_HALF, CONTROL)

RATE = {CHILD_FULL: 1.0, CHILD_HALF: 0.5}
REST_X = {ROOT_BONE: 0.0, PARENT: 0.0, CHILD_FULL: 1.0, CHILD_HALF: 2.0, CONTROL: 1.0}
REST_YZ = {CHILD_FULL: (1.0, 0.0), CHILD_HALF: (1.0, 0.0), CONTROL: (0.5, 0.0)}
PER_FRAME_X = 0.3
LAST_FRAME = 30
POS_TOL = 1.0e-5


def _load_c3c5_helpers():
    path = os.path.join(HERE, "test_c3c5_collect_assets.py")
    spec = importlib.util.spec_from_file_location("_c3c5_collect_assets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


C3C5 = _load_c3c5_helpers()


sha256_file = hashing.sha256_file


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def combined(process):
    return (process.stdout or "") + (process.stderr or "")


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def read_vmd_bone_keys(path):
    with open(path, "rb") as handle:
        raw = handle.read()
    assert raw[:20] == b"Vocaloid Motion Data", "not a VMD: %s" % path
    count = struct.unpack_from("<i", raw, 50)[0]
    offset = 54
    keys = []
    for _ in range(count):
        name = raw[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        position = struct.unpack_from("<3f", raw, offset + 19)
        rotation = struct.unpack_from("<4f", raw, offset + 31)
        keys.append({"name": name, "frame": frame, "position": position, "rotation": rotation})
        offset += 111
    assert offset <= len(raw), "trailing structure mismatch in %s" % path
    return keys


def track(keys):
    out = {}
    for key in keys:
        out.setdefault(key["name"], []).append(key)
    return out


def load_world_positions(path):
    table = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            matrix = row["m"]
            table[(int(row["frame"]), row["bone"])] = (matrix[3], matrix[7], matrix[11])
    return table


TRUTH_PATH = os.path.join(ROOT, "assets", "oracle", "append-translate", "oracle.jsonl")
TRUTH_SHA256 = "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792"
TRUTH_ENV = "MMDM_APPEND_TRANSLATE_TRUTH"


def require_mmd_truth():
    declared = os.environ.get(TRUTH_ENV)
    if declared:
        declared = os.path.abspath(declared)
        if not os.path.isfile(declared):
            raise AssertionError("the file %s=%s points at explicitly does not exist (explicitly given yet missing = the environment is broken, "
                                 "not the no-ground-truth case)" % (TRUTH_ENV, declared))
        return declared
    if not os.path.isfile(TRUTH_PATH):
        raise AssertionError("the in-repo ground truth is not there: %s -- it ships with the repository (assets/oracle/append-translate/); "
                             "missing = the repository is incomplete, not a machine-without-ground-truth case" % TRUTH_PATH)
    return TRUTH_PATH


class FixtureIsolationTest(unittest.TestCase):
    def test_fixture_bytes_are_the_pinned_ones(self):
        self.assertEqual(sha256_file(MODEL), MODEL_SHA256,
                         "the bytes of append-translate.pmx changed: both the parse solution and the ground truth have to be derived again")
        self.assertEqual(sha256_file(MOTION), MOTION_SHA256,
                         "the bytes of append-translate.vmd changed: both the parse solution and the ground truth have to be derived again")


class EvalAppendTranslateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.out = os.path.join(case_dir("eval"), "dump.jsonl")
        process = run_mmdm("dump_bones", "--model", MODEL, "--motion", MOTION,
                           "--start", "0", "--end", str(LAST_FRAME), "--output", cls.out, "--format", "json")
        cls.process = process
        if process.returncode != 0:
            raise AssertionError("dump_bones failed (rc=%d):\n%s" % (process.returncode, combined(process)))
        cls.world = load_world_positions(cls.out)

    def test_matches_the_real_mmd_truth_all_four_bones(self):
        truth_path = require_mmd_truth()
        self.assertEqual(sha256_file(truth_path), TRUTH_SHA256,
                         "the committed ground truth bytes were modified => the reconciliation of this file (and of the analytic solution) no longer holds: %s" % truth_path)
        provenance_path = os.path.join(os.path.dirname(truth_path), "provenance.json")
        with open(provenance_path, encoding="utf-8") as handle:
            provenance = json.load(handle)
        self.assertEqual(provenance["model"]["0"]["sha256"], sha256_file(MODEL),
                         "the PMX used when the ground truth was collected is not the same bytes as the sample in this repository => it cannot be used for the reconciliation")
        self.assertEqual(provenance["motion"]["sha256"], sha256_file(MOTION),
                         "the VMD used when the ground truth was collected is not the same bytes as the sample in this repository => it cannot be used for the reconciliation")
        self.assertEqual(provenance["mmd_version"], "MikuMikuDance v9.32 x64")
        truth = load_world_positions(truth_path)
        worst = 0.0
        worst_key = None
        samples = 0
        for (frame, name), point in truth.items():
            if name not in BONES:
                continue
            got = self.world[(frame, name)]
            deviation = max(abs(got[axis] - point[axis]) for axis in range(3))
            samples += 1
            if deviation > worst:
                worst, worst_key = deviation, (frame, name)
        self.assertEqual(samples, len(BONES) * (LAST_FRAME + 1), "the (frame, bone) coverage of the ground truth is not complete")
        self.assertLess(worst, POS_TOL,
                        "the largest world position difference against the real MMD v9.32 is %.3e (at %s), above %.1e" % (worst, worst_key, POS_TOL))


class BakeAppendReverseTransformTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.out = case_dir("bake")
        cls.gt = os.path.join(cls.out, "gt.jsonl")
        process = run_mmdm("bake", "--model", MODEL, "--motion", MOTION, "--output-dir", cls.out,
                           "--start", "0", "--end", str(LAST_FRAME), "--ground-truth", cls.gt)
        cls.process = process
        if process.returncode != 0:
            raise AssertionError("bake failed (rc=%d):\n%s" % (process.returncode, combined(process)))
        cls.tracks = track(read_vmd_bone_keys(os.path.join(cls.out, "append-translate_baked.vmd")))
        cls.ground_truth = load_world_positions(cls.gt)

    def test_baked_vmd_replays_into_the_mmd_truth_world_positions(self):
        replay_path = os.path.join(self.out, "replay.jsonl")
        process = run_mmdm("dump_bones", "--model", MODEL,
                           "--motion", os.path.join(self.out, "append-translate_baked.vmd"),
                           "--start", "0", "--end", str(LAST_FRAME), "--output", replay_path,
                           "--format", "json")
        self.assertEqual(process.returncode, 0, "dump_bones failed:\n%s" % combined(process))
        replay = load_world_positions(replay_path)
        for name, ratio in RATE.items():
            for frame in range(LAST_FRAME + 1):
                want = REST_X[name] + ratio * PER_FRAME_X * frame
                self.assertAlmostEqual(replay[(frame, name)][0], want, delta=POS_TOL,
                                       msg="replay %s frame %d world x" % (name, frame))
        for frame in range(LAST_FRAME + 1):
            self.assertAlmostEqual(replay[(frame, PARENT)][0], PER_FRAME_X * frame, delta=POS_TOL)
            self.assertAlmostEqual(replay[(frame, CONTROL)][0], REST_X[CONTROL], delta=POS_TOL)


if __name__ == "__main__":
    unittest.main()
