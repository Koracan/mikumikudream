import json
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_VMD = os.path.join(FIXTURES, "single-body-drop.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t03-start-frame")

START = 10
SUBSTEPS = 2
ONE_FRAME_FALL = 0.08163011
FALL_TOLERANCE = 1e-3
MODELED_POSE_FALL_AT_THE_START_FRAME = 0.31496548
MODELED_POSE_FALL_AT_FIRST_MOVING_FRAME = 0.505374427


def run_mmdm(*args, timeout=600):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace", timeout=timeout)


def workdir(name):
    path = os.path.join(TMP, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def load_worlds(path):
    out = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            out[(row["frame"], row["bone"])] = list(row["m"])
    return out


def dump_bones(tag, *extra):
    out = os.path.join(TMP, "dump-%s.jsonl" % tag)
    proc = run_mmdm("dump_bones", "--model", DROP, "--motion", DROP_VMD,
                    "--start", str(START), "--end", str(START + 2), "--output", out, *extra)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return load_worlds(out)


def probe(tag, *args):
    out = os.path.join(TMP, "probe-%s.json" % tag)
    proc = run_mmdm("physics_probe", *args, "--output", out)
    if proc.returncode != 0 or not os.path.isfile(out):
        raise AssertionError("physics_probe %s failed (rc=%d):\n%s\n%s" % (tag, proc.returncode, proc.stdout,
                             proc.stderr))
    with open(out, "r", encoding="utf-8") as handle:
        return json.load(handle)


def max_abs_diff(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


class StartFrameIsTheAuthorPoseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.fk = dump_bones("fk")
        cls.phys = dump_bones("phys", "--profile", PROFILE, "--substeps", str(SUBSTEPS))
        zero_out = os.path.join(TMP, "dump-phys-from-zero.jsonl")
        proc = run_mmdm("dump_bones", "--model", DROP, "--motion", DROP_VMD, "--start", "0",
                        "--end", str(START + 2), "--profile", PROFILE, "--substeps", str(SUBSTEPS),
                        "--output", zero_out)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        cls.phys_start0 = load_worlds(zero_out)

    def test_the_two_dumps_cover_the_same_frames(self):
        self.assertEqual(sorted(self.fk), sorted(self.phys))
        self.assertGreater(len(self.fk), 0)

    def test_the_fk_trajectory_really_moves(self):
        bone = "落下物"
        self.assertGreater(max_abs_diff(self.fk[(START, bone)], self.fk[(START + 1, bone)]), 1e-3)

    def test_start_frame_output_is_the_fk_pose_bit_for_bit(self):
        worst = 0.0
        worst_key = None
        for key, matrix in self.fk.items():
            if key[0] != START:
                continue
            diff = max_abs_diff(matrix, self.phys[key])
            if diff > worst:
                worst, worst_key = diff, key
        self.assertEqual(worst, 0.0,
                         "起始帧（帧 %d）的物理输出与 FK 姿态不逐位相同：最大差 %r 在 %r"
                         % (START, worst, worst_key))

    def test_the_start_frame_is_the_only_frame_that_equals_fk(self):
        bone = "落下物"
        self.assertGreater(max_abs_diff(self.fk[(START + 1, bone)], self.phys[(START + 1, bone)]), 1e-3)

    def test_the_first_moving_frame_starts_from_the_animated_pose(self):
        bone = "落下物"
        observed = self.fk[(START, bone)][7] - self.phys[(START + 1, bone)][7]
        self.assertAlmostEqual(observed, ONE_FRAME_FALL, delta=FALL_TOLERANCE,
                               msg="FK(10)-phys(11) = %r，期望约 %r（一帧的自由落体）；"
                                   "建模姿态初值实测 %r"
                                   % (observed, ONE_FRAME_FALL, MODELED_POSE_FALL_AT_FIRST_MOVING_FRAME))

    def test_frame_zero_is_not_the_start_frame(self):
        bone = "落下物"
        self.assertGreater(abs(self.fk[(START, bone)][7] - self.phys_start0[(0, bone)][7]), 0.2,
                           "帧 0 与帧 10 的 FK 姿态应当差着动作走过的位移")
        self.assertGreater(max_abs_diff(self.fk[(START, bone)], self.phys_start0[(START, bone)]), 1e-3,
                           "--start 0 跑到帧 10 时帧 10 必须已经含物理（它的起始帧是 0）")
        self.assertEqual(max_abs_diff(self.fk[(START, bone)], self.phys[(START, bone)]), 0.0)

    def test_bake_delivers_the_fk_pose_at_the_start_frame(self):
        out_dir = workdir("bake")
        proc = run_mmdm("bake", "--model", DROP, "--motion", DROP_VMD, "--output-dir", out_dir,
                        "--profile", PROFILE, "--substeps", str(SUBSTEPS), "--start", str(START),
                        "--end", str(START + 2), "--ground-truth", os.path.join(out_dir, "gt.jsonl"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        replay = os.path.join(out_dir, "replay.jsonl")
        proc = run_mmdm("dump_bones", "--model", DROP,
                        "--motion", os.path.join(out_dir, "single-body-drop_baked.vmd"),
                        "--start", str(START), "--end", str(START + 2), "--output", replay)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        truth = load_worlds(os.path.join(out_dir, "gt.jsonl"))
        baked = load_worlds(replay)
        bone = "落下物"
        self.assertEqual(max_abs_diff(self.fk[(START, bone)], truth[(START, bone)]), 0.0,
                         "起始帧的求值输出必须逐位等于该帧的 FK 姿态（ground-truth dump 与 FK dump 比）")
        self.assertGreater(max_abs_diff(self.fk[(START + 1, bone)], truth[(START + 1, bone)]), 0.05,
                           "起始帧之后必须真的有物理，否则上面那条相等是空转的")
        self.assertEqual(max_abs_diff(self.fk[(START, bone)], baked[(START, bone)]), 0.0,
                         "烘出的产物在起始帧上必须逐位等于作者写下的姿态")
        self.assertGreater(max_abs_diff(self.fk[(START + 1, bone)], baked[(START + 1, bone)]), 0.05,
                           "起始帧之后必须真的有物理进产物")

    def test_bake_records_the_start_frame_in_the_manifest(self):
        for start, end, expected in ((0, 2, 0), (START, START + 2, START)):
            out_dir = workdir("manifest-%d" % start)
            proc = run_mmdm("bake", "--model", DROP, "--motion", DROP_VMD, "--output-dir", out_dir,
                            "--profile", PROFILE, "--substeps", str(SUBSTEPS),
                            "--start", str(start), "--end", str(end))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            with open(os.path.join(out_dir, "manifest.json"), "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
            self.assertIn("start_frame", manifest["physics"],
                          "manifest.physics.start_frame 必须写出（ADR-0009 的起始帧）")
            self.assertEqual(manifest["physics"]["start_frame"], expected, manifest["physics"])
            self.assertEqual(manifest["timeline"]["start"], expected,
                             "对照：timeline.start 是烘的区间起点，两个字段各自独立")


class PhysicsProbeStartFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one = probe("one", "--model", DROP, "--frames", "1", "--start", str(START))
        cls.two = probe("two", "--model", DROP, "--frames", "2", "--start", str(START))

    def test_no_substep_is_taken_in_the_start_frame(self):
        run = self.one["run"]
        self.assertIn("start_frame_substeps_skipped", run,
                      "physics_probe 必须把起始帧跳过的子步数写进 run（ADR-0009 的可断言证据）")
        self.assertEqual(run["start_frame_substeps_skipped"], SUBSTEPS, run)
        self.assertEqual(run["steps"], 0, run)
        self.assertEqual(self.two["run"]["steps"], SUBSTEPS,
                         "第二帧（= 起始帧之后）必须照常推进：跳过只发生在起始帧上")

    def test_every_body_is_at_rest_at_the_start_frame(self):
        sample = self.one["frames"][-1]
        self.assertEqual(sample["frame"], START)
        for index, body in enumerate(self.one["rigid_bodies"]):
            state = sample["bodies"][index]
            self.assertEqual(list(state[7:10]), [0.0, 0.0, 0.0],
                             "起始帧上 %s 的线速度必须为 0，实测 %r" % (body["name"], state[7:10]))
            self.assertEqual(list(state[10:13]), [0.0, 0.0, 0.0],
                             "起始帧上 %s 的角速度必须为 0，实测 %r" % (body["name"], state[10:13]))
        after = self.two["frames"][-1]
        falling = [b for b in self.two["rigid_bodies"] if b["name"] == "落下物"][0]["index"]
        self.assertLess(after["bodies"][falling][8], -1.0,
                        "起始帧之后必须真的在落：实测 %r" % (after["bodies"][falling][8],))

    def test_the_probe_reports_the_zeroed_initial_state(self):
        for body in self.one["rigid_bodies"]:
            self.assertIn("initial_linear_velocity", body,
                          "刚体报告必须带初始线速度（ADR-0009 的零速度在这里落笔）：%r" % (body,))
            self.assertIn("initial_angular_velocity", body, body)
            self.assertEqual(list(body["initial_linear_velocity"]), [0.0, 0.0, 0.0], body)
            self.assertEqual(list(body["initial_angular_velocity"]), [0.0, 0.0, 0.0], body)
        falling = [b for b in self.one["rigid_bodies"] if b["name"] == "落下物"][0]
        self.assertEqual(list(falling["initial_position"]), [0.0, 1.0, 0.0], falling)


if __name__ == "__main__":
    unittest.main(verbosity=2)
