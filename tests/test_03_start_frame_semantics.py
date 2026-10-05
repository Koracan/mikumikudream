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
#: 这个模块判的是**种子建在起始帧上**的那套语义：世界从该帧的姿态、零速度建起来，这一帧再推进它自己的
#: N 个子步。预滚开着时种子在**起始帧之前**（从建模静置态缓动到这一帧的姿态、再保持一段），于是
#: 「这一帧从作者姿态起跑」这句话不再成立，下面那几个自由落体的数（一帧落体 0.08163011 与它的
#: 10/3 倍）也失去定义 —— 它们量的就是那一刻的零速度起点。
#: 所以本模块把预滚两段显式写成 0 + 0（= 关闭，也是这套语义现在唯一的入口），而不是吃 profile 的
#: 默认值。默认那一跑（预滚 20 + 200）的起始帧由 tests/test_75_preroll.py 与
#: tests/test_73_mode2_angular_guard.py 判。
ZERO_PREROLL_STEPS = {"blend_steps": 0, "hold_steps": 0}
ZERO_PREROLL_PROFILE = os.path.join(TMP, "zero-preroll-profile.json")


def zero_preroll_profile():
    """仓库那份 profile 的副本，只把预滚两段写成 0 + 0。

    dump_bones 没有 --preroll 开关（它没有"这次运行的有效值"这条通道），所以关闭值只能走 profile 文件；
    bake / physics_probe 上同一件事用 --preroll 0,0 表达（两条路都对）。
    """
    os.makedirs(TMP, exist_ok=True)
    with open(PROFILE, "r", encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = dict(ZERO_PREROLL_STEPS)
    with open(ZERO_PREROLL_PROFILE, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return ZERO_PREROLL_PROFILE
# 一帧的自由落体（N=2 个子步）：起始帧自己也要走这么多，所以它也是「起始帧已经离开作者姿态」的标尺。
ONE_FRAME_FALL = 0.08163011
FALL_TOLERANCE = 1e-3
# 从起始帧姿态起走的 4 个子步（起始帧那 2 个 + 下一帧那 2 个）的落体位移：
# 辛普勒欧拉逐子步累加，位移正比于 (1+2+3+4)，正好是一帧落体的 10/3 倍（实测 0.27203917）。
TWO_FRAME_FALL = ONE_FRAME_FALL * 10.0 / 3.0
CONTROL_BONES = ("全ての親", "地面")
PHYSICS_BONE = "落下物"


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
    # 0 + 0：本模块量的是「从起始帧姿态、零速度起跑」那一刻之后的位移（见文件头）。
    out = os.path.join(TMP, "probe-%s.json" % tag)
    proc = run_mmdm("physics_probe", *args, "--preroll", "0,0", "--output", out)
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
        zero_profile = zero_preroll_profile()
        cls.fk = dump_bones("fk")
        cls.phys = dump_bones("phys", "--profile", zero_profile, "--substeps", str(SUBSTEPS))
        zero_out = os.path.join(TMP, "dump-phys-from-zero.jsonl")
        proc = run_mmdm("dump_bones", "--model", DROP, "--motion", DROP_VMD, "--start", "0",
                        "--end", str(START + 2), "--profile", zero_profile, "--substeps", str(SUBSTEPS),
                        "--output", zero_out)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        cls.phys_start0 = load_worlds(zero_out)

    def test_the_two_dumps_cover_the_same_frames(self):
        self.assertEqual(sorted(self.fk), sorted(self.phys))
        self.assertGreater(len(self.fk), 0)

    def test_the_fk_trajectory_really_moves(self):
        bone = "落下物"
        self.assertGreater(max_abs_diff(self.fk[(START, bone)], self.fk[(START + 1, bone)]), 1e-3)

    def test_the_start_frame_is_the_authors_pose_for_control_bones_only(self):
        # 新契约：控制骨在起始帧**逐位**等于作者写下的姿态（物理从不写控制骨，这是它不变的原因）；
        # 物理骨在起始帧**不再**等于 FK 姿态 —— 起始帧也推进 N 个子步，这一帧的输出已经是那之后的物理结果。
        for bone in CONTROL_BONES:
            self.assertEqual(max_abs_diff(self.fk[(START, bone)], self.phys[(START, bone)]), 0.0,
                             "the control bone %s on frame %d has to be bit for bit the pose the author wrote"
                             % (bone, START))
        advanced = max_abs_diff(self.fk[(START, PHYSICS_BONE)], self.phys[(START, PHYSICS_BONE)])
        self.assertAlmostEqual(advanced, ONE_FRAME_FALL, delta=FALL_TOLERANCE,
                               msg="the physics bone %s on the start frame has to have already run that frame's "
                                   "own %d substeps (= one frame of free fall %r); the old semantics (the start "
                                   "frame does not advance) gives 0 here: measured %r"
                                   % (PHYSICS_BONE, SUBSTEPS, ONE_FRAME_FALL, advanced))

    def test_no_frame_equals_fk_not_even_the_start_frame(self):
        # 旧语义「起始帧是唯一等于 FK 姿态的那一帧」的反面：起始帧也推进 N 个子步，所以它也不再等于 FK。
        for frame in (START, START + 1):
            self.assertGreater(max_abs_diff(self.fk[(frame, PHYSICS_BONE)], self.phys[(frame, PHYSICS_BONE)]), 1e-3,
                               "the physics bone output on frame %d must not equal the FK pose (every visible frame "
                               "advances N substeps)" % frame)

    def test_the_first_moving_frame_starts_from_the_animated_pose(self):
        # 世界仍然在起始帧上从**该帧的姿态、零速度**建起来，但起始帧自己也走完 N 个子步：
        # 于是帧 START+1 的输出 = 4 个子步的落体（起始帧那 2 个 + 它自己那 2 个），
        # 位移正比于 (1+2+3+4)，正好是「一帧落体」的 10/3 倍。
        observed = self.fk[(START, PHYSICS_BONE)][7] - self.phys[(START + 1, PHYSICS_BONE)][7]
        self.assertAlmostEqual(observed, TWO_FRAME_FALL, delta=FALL_TOLERANCE,
                               msg="FK(10)-phys(11) = %r, expected about %r (the free fall of 4 substeps = 10/3 x "
                                   "the fall of one frame %r); the old semantics (the start frame does not "
                                   "advance) accumulates only one frame here"
                                   % (observed, TWO_FRAME_FALL, ONE_FRAME_FALL))

    def test_frame_zero_is_not_the_start_frame(self):
        self.assertGreater(abs(self.fk[(START, PHYSICS_BONE)][7] - self.phys_start0[(0, PHYSICS_BONE)][7]), 0.2,
                           "the FK poses at frame 0 and frame 10 have to differ by the displacement the motion travelled")
        self.assertGreater(max_abs_diff(self.fk[(START, PHYSICS_BONE)], self.phys_start0[(START, PHYSICS_BONE)]), 1e-3,
                           "with --start 0 the frame 10 reached at frame 10 has to already contain physics (its start frame is 0)")
        # 起始帧（帧 10）自己也要推进：它的输出必须已经离开 FK 姿态（旧语义在这里断言逐位相等）。
        self.assertGreater(max_abs_diff(self.fk[(START, PHYSICS_BONE)], self.phys[(START, PHYSICS_BONE)]), 1e-3,
                           "the start frame of --start 10 also advances N substeps, so it must no longer equal the FK pose")

    def test_bake_delivers_the_start_frames_own_physics(self):
        out_dir = workdir("bake")
        proc = run_mmdm("bake", "--model", DROP, "--motion", DROP_VMD, "--output-dir", out_dir,
                        "--profile", PROFILE, "--substeps", str(SUBSTEPS),
                        "--preroll", "0,0", "--start", str(START),
                        "--end", str(START + 2), "--ground-truth", os.path.join(out_dir, "gt.jsonl"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        replay = os.path.join(out_dir, "replay.jsonl")
        proc = run_mmdm("dump_bones", "--model", DROP,
                        "--motion", os.path.join(out_dir, "single-body-drop_baked.vmd"),
                        "--start", str(START), "--end", str(START + 2), "--output", replay)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        truth = load_worlds(os.path.join(out_dir, "gt.jsonl"))
        baked = load_worlds(replay)
        # 控制骨：起始帧上 ground-truth 与烘出的产物都还是作者写下的姿态（逐位）。
        for bone in CONTROL_BONES:
            self.assertEqual(max_abs_diff(self.fk[(START, bone)], truth[(START, bone)]), 0.0,
                             "the start frame evaluation of the control bone %s has to be bit for bit the pose "
                             "the author wrote" % bone)
            self.assertEqual(max_abs_diff(self.fk[(START, bone)], baked[(START, bone)]), 0.0,
                             "the baked product has to keep the author's pose of the control bone %s bit for bit "
                             "on the start frame" % bone)
        # 物理骨：起始帧的求值输出已经是这一帧自己的 N 个子步之后的结果（不再等于 FK 姿态），
        # 而烘出的产物与它逐位相同 —— 物理已经进了产物的第一帧。
        self.assertGreater(max_abs_diff(self.fk[(START, PHYSICS_BONE)], truth[(START, PHYSICS_BONE)]), 1e-3,
                           "the evaluation output at the start frame has to already contain that frame's own physics (the old semantics equals the FK pose bit for bit here)")
        self.assertEqual(max_abs_diff(self.phys[(START, PHYSICS_BONE)], truth[(START, PHYSICS_BONE)]), 0.0,
                         "same start frame + same frame number => bit-for-bit equal: the bake ground-truth has to equal the independent dump_bones result")
        self.assertEqual(max_abs_diff(truth[(START, PHYSICS_BONE)], baked[(START, PHYSICS_BONE)]), 0.0,
                         "the baked product at the start frame has to be bit-for-bit equal to the evaluation output (the physics is already in the product)")
        self.assertGreater(max_abs_diff(self.fk[(START + 1, PHYSICS_BONE)], truth[(START + 1, PHYSICS_BONE)]), 0.05,
                           "there has to be real physics after the start frame, otherwise the equality above spins on nothing")
        self.assertGreater(max_abs_diff(self.fk[(START + 1, PHYSICS_BONE)], baked[(START + 1, PHYSICS_BONE)]), 0.05,
                           "there has to be real physics in the product after the start frame")

    def test_bake_records_the_start_frame_in_the_manifest(self):
        for start, end, expected in ((0, 2, 0), (START, START + 2, START)):
            out_dir = workdir("manifest-%d" % start)
            proc = run_mmdm("bake", "--model", DROP, "--motion", DROP_VMD, "--output-dir", out_dir,
                            "--profile", PROFILE, "--substeps", str(SUBSTEPS), "--preroll", "0,0",
                            "--start", str(start), "--end", str(end))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            with open(os.path.join(out_dir, "manifest.json"), "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
            self.assertIn("start_frame", manifest["physics"],
                          "manifest.physics.start_frame has to be written out (the start frame of ADR-0009)")
            self.assertEqual(manifest["physics"]["start_frame"], expected, manifest["physics"])
            self.assertEqual(manifest["timeline"]["start"], expected,
                             "for contrast: timeline.start is the start of the baked interval; the two fields are independent")


class PhysicsProbeStartFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one = probe("one", "--model", DROP, "--frames", "1", "--start", str(START))
        cls.two = probe("two", "--model", DROP, "--frames", "2", "--start", str(START))

    def test_the_start_frame_advances_the_same_substeps_as_every_other_frame(self):
        # 新契约：记账只有「steps == frames x N」这一栏，没有「跳过」这一栏。
        run = self.one["run"]
        self.assertNotIn("start_frame_substeps_skipped", run,
                         "the start frame no longer has a skipped column: the accounting is frames x N")
        self.assertNotIn("start_frame_advanced", run, run)
        self.assertEqual(run["steps"], SUBSTEPS, run)
        self.assertEqual(run["frames"] * run["substeps"], run["steps"], run)
        self.assertEqual(self.two["run"]["steps"], 2 * SUBSTEPS,
                         "every frame advances N substeps (the start frame included)")

    def test_the_start_frame_sample_is_the_world_after_its_own_substeps(self):
        sample = self.one["frames"][-1]
        self.assertEqual(sample["frame"], START)
        # 模式 0（跟随骨）仍然是刚性跟随：起始帧上它一动不动。
        for index, body in enumerate(self.one["rigid_bodies"]):
            if body["mode"] != "follow-bone":
                continue
            state = sample["bodies"][index]
            self.assertEqual(list(state[7:10]), [0.0, 0.0, 0.0],
                             "the linear velocity of the follow-bone rigid body %s on the start frame has to be "
                             "0, measured %r" % (body["name"], state[7:10]))
            self.assertEqual(list(state[10:13]), [0.0, 0.0, 0.0],
                             "the angular velocity of the follow-bone rigid body %s on the start frame has to be "
                             "0, measured %r" % (body["name"], state[10:13]))
        # 动态刚体：起始帧的采样是这一帧自己的 N 个子步**之后**，所以它已经离开作者写下的位置、并且已经有速度。
        falling = [b for b in self.one["rigid_bodies"] if b["name"] == PHYSICS_BONE][0]
        state = sample["bodies"][falling["index"]]
        self.assertAlmostEqual(state[1], falling["initial_position"][1] - ONE_FRAME_FALL, delta=FALL_TOLERANCE,
                               msg="the sample on the start frame has to have fallen one frame already (%r): "
                                   "measured y=%r" % (ONE_FRAME_FALL, state[1]))
        self.assertLess(state[8], -1.0, "on the sample of the start frame it is already falling: measured vy=%r"
                        % (state[8],))
        after = self.two["frames"][-1]
        self.assertLess(after["bodies"][falling["index"]][8], -1.0,
                        "it really has to be falling after the start frame: measured %r" % (after["bodies"][falling["index"]][8],))
        self.assertLess(after["bodies"][falling["index"]][1], state[1],
                        "the sample of the second frame has to be lower than the start frame: %r -> %r" % (state[1], after["bodies"][falling["index"]][1]))

    def test_the_probe_reports_the_zeroed_initial_state(self):
        for body in self.one["rigid_bodies"]:
            self.assertIn("initial_linear_velocity", body,
                          "the rigid body report has to carry the initial linear velocity (the zero velocity of "
                          "ADR-0009 lands here): %r" % (body,))
            self.assertIn("initial_angular_velocity", body, body)
            self.assertEqual(list(body["initial_linear_velocity"]), [0.0, 0.0, 0.0], body)
            self.assertEqual(list(body["initial_angular_velocity"]), [0.0, 0.0, 0.0], body)
        falling = [b for b in self.one["rigid_bodies"] if b["name"] == "落下物"][0]
        self.assertEqual(list(falling["initial_position"]), [0.0, 1.0, 0.0], falling)


if __name__ == "__main__":
    unittest.main(verbosity=2)
