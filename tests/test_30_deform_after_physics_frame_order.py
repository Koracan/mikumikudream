import json
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "deform-after-physics.pmx")
MOTION = os.path.join(FIXTURES, "deform-after-physics.vmd")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")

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

    def test_the_dump_actually_covers_every_frame(self):
        self.assertIsNotNone(self.raised, self.proc.stdout + self.proc.stderr)
        self.assertEqual(sorted(self.raised), list(range(FRAMES)),
                         "the dump does not cover %d frames: %s" % (FRAMES, sorted(self.raised)))

    def test_the_flagged_bone_follows_its_own_animation(self):
        for frame in sorted(self.raised):
            got = self.raised[frame]["flagged"]
            want = animated_position(frame, REST_FLAGGED)
            for axis, (a, b) in enumerate(zip(got, want)):
                self.assertAlmostEqual(
                    a, b, delta=TOL,
                    msg="frame %d, the '物理親あり'(0x1000) bone, component %d = %r, expected %r (rest "
                        "origin + 0.04*frame X); the measured position of the whole bone = %r, the "
                        "control bone without the flag in the same frame = %r. If the measurement is "
                        "(0,0,0), the first pass skipped this bone again (in the channel its "
                        "position became the parent's position)."
                        % (frame, axis, a, b, got, self.raised[frame]["plain"]))

    def test_the_two_parents_stay_mirror_images(self):
        for frame in sorted(self.raised):
            flagged = self.raised[frame]["flagged"]
            plain = self.raised[frame]["plain"]
            mirror = (plain[0], plain[1], -plain[2])
            for axis, (a, b) in enumerate(zip(flagged, mirror)):
                self.assertAlmostEqual(a, b, delta=TOL,
                                       msg="frame %d: the mirror %r of plain=%r differs from flagged=%r in component %d"
                                           % (frame, flagged, plain, mirror, axis))

    def test_the_unflagged_twin_satisfies_the_same_expectation(self):
        for frame in sorted(self.raised):
            got = self.raised[frame]["plain"]
            want = animated_position(frame, REST_PLAIN)
            for axis, (a, b) in enumerate(zip(got, want)):
                self.assertAlmostEqual(a, b, delta=TOL,
                                       msg="frame %d, the '物理親なし' bone, component %d = %r, expected %r"
                                           % (frame, axis, a, b))


if __name__ == "__main__":
    unittest.main(verbosity=2)
