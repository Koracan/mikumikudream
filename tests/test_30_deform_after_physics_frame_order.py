import json
import os
import subprocess
import unittest

import tmp_root

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "deform-after-physics.pmx")
MOTION = os.path.join(FIXTURES, "deform-after-physics.vmd")
TMP = tmp_root.tmp_dir("t30-deform-frame-order")

FRAMES = 5
FLAGGED = 1
PLAIN = 3
REST_FLAGGED = (0.0, 1.0, -0.4)
REST_PLAIN = (0.0, 1.0, 0.4)
STEP_X = 0.04
TOL = 1.0e-6


def animated_position(frame, rest):
    return (rest[0] + STEP_X * frame, rest[1], rest[2])


def translation_of(matrix):
    return (matrix[3], matrix[7], matrix[11])


def run_dump():
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "t30-deform-after-physics-dump.jsonl")
    if os.path.exists(out):
        os.remove(out)
    proc = subprocess.run([MMDM, "eval_probe", "--model", MODEL, "--motion", MOTION,
                           "--frames", str(FRAMES), "--dump_frames", out],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")
    with open(out, "r", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    return proc, rows


class DeformAfterPhysicsFrameOrderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc, rows = run_dump()
        cls.raised = {}
        for row in rows:
            cls.raised[row["frame"]] = {
                "flagged": translation_of(row["bones"][FLAGGED]),
                "plain": translation_of(row["bones"][PLAIN]),
            }

    def test_the_two_parents_stay_mirror_images(self):
        for frame in sorted(self.raised):
            flagged = self.raised[frame]["flagged"]
            plain = self.raised[frame]["plain"]
            mirror = (plain[0], plain[1], -plain[2])
            for axis, (a, b) in enumerate(zip(flagged, mirror)):
                self.assertAlmostEqual(a, b, delta=TOL,
                                       msg="frame %d: the mirror %r of plain=%r differs from flagged=%r in component %d"
                                           % (frame, flagged, plain, mirror, axis))


if __name__ == "__main__":
    unittest.main(verbosity=2)
