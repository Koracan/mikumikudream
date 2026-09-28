# -*- coding: utf-8 -*-
"""票 03（起始帧语义，ADR-0009）的验收测试 —— 唯一的缝仍然是 CLI（plan §7）。

被测事实（ADR-0009 + CONTEXT.md 的「起始帧」）：
  * 起始帧是一个**显式概念**，与「帧 0」分开：`bake --start 10` 的初态取自**帧 10 的动画姿态**；
  * 起始帧内**不推进物理**：这一帧的输出**逐位等于该帧的 FK 姿态**，物理从下一帧开始；
  * 刚体的初值 = 该帧动画姿态所驱动的骨骼位置（不是静置/建模位置），线速度与角速度**为零**；
  * bake 的 manifest 记录起始帧（`physics.start_frame`）。

每一条断言都配一条**会失败的路径**（本票的票面明确要求「会失败的断言先红一次」）：
  * 起始帧输出：改回"起始帧内跑 N 个子步"或改回"刚体摆在建模姿态"都会让它红；
  * 零速度：起始帧上只要跑了一个子步，速度就不是 0；
  * 初值取自哪一帧的姿态：起跑后的第一帧与 FK 的差 = **一帧**的自由落体量；
    若初值取自建模姿态（静置），这个差会大出一个"动画在这 10 帧里走掉的距离"（实测 0.314965 vs 0.0816301）。

实测（本机、本票的构建）：FK 帧 10 的 落下物 y = 1.23333549、帧 11 = 1.25667191；
物理帧 11 = 1.15170538（= FK 帧 10 - 0.0816301，两子步的自由落体量）；
改之前物理帧 10 = 0.918370008（= 建模位置 1.0 - 0.0816301）—— 差的 0.314965 就是"摆错了地方"。
"""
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

START = 10          # 起始帧：**不是**帧 0（票面要求「起始帧与帧 0 分开」）
SUBSTEPS = 2        # profile stable 的默认子步数（ADR-0009 的"跑几个子步"就是它）
# 单刚体自由落体在两子步里掉多少（实测 1.23333549 - 1.15170538 = 0.08163011；
# 理论值 98 * (N+1)/(2*900*N) = 0.0816667，差在阻尼上）：
ONE_FRAME_FALL = 0.08163011
FALL_TOLERANCE = 1e-3
# 改之前（刚体摆在建模姿态 + 起始帧内跑 2 个子步）的两个实测值：
#   * 起始帧（帧 10）与 FK 的差 = 0.31496548（= 动画在这 10 帧里走掉的 0.23333549 + 一帧的子步 0.08163）；
#   * FK(10) - phys(11) = 0.505374427（起跑后第一帧的偏差）：它不是"一帧的物理"，而是"摆错位置 + 一帧的物理"。
# 两者都与上面的一帧自由落体量差着 3.8 / 6.2 倍，容差不可能把它们混起来。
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
    """dump_bones --format json 的产物 -> {(frame, bone): 16 个数}。"""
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
    """跑一次 dump_bones 并返回 {(frame, bone): m}；正文里断言 returncode。"""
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
    """起始帧的输出逐位等于该帧的 FK 姿态（ADR-0009 的前半条）。"""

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
        """比较器不是空的：两次 dump 的帧/骨集合必须一致，否则下面的逐位比较没有意义。"""
        self.assertEqual(sorted(self.fk), sorted(self.phys))
        self.assertGreater(len(self.fk), 0)

    def test_the_fk_trajectory_really_moves(self):
        """反证：这份动作真的在动 —— 帧 10 与帧 11 的 FK 姿态必须不同。

        否则"起始帧输出 == FK 姿态"可能只是因为两边都不动（那样这条断言是空转的）。
        """
        bone = "落下物"
        self.assertGreater(max_abs_diff(self.fk[(START, bone)], self.fk[(START + 1, bone)]), 1e-3)

    def test_start_frame_output_is_the_fk_pose_bit_for_bit(self):
        """★ 本票的核心断言 ★ 起始帧（帧 10）的输出必须**逐位**等于该帧的 FK 姿态。

        注意是哪一种相等：不是"等于静置"，也不是"等于前进一步"，而是**逐位相等**（差 0，不是容差内）。
        改之前这里差 0.31496538（刚体摆在建模姿态 + 起始帧内跑了 2 个子步）。
        """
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
        """物理真的在起始帧**之后**推进：帧 11 与 FK 不同（而且是"一帧"的量级，见下一个用例）。"""
        bone = "落下物"
        self.assertGreater(max_abs_diff(self.fk[(START + 1, bone)], self.phys[(START + 1, bone)]), 1e-3)

    def test_the_first_moving_frame_starts_from_the_animated_pose(self):
        """★ 初值取自**该帧动画姿态** ★ 起跑后第一帧与 FK 的差 = **一帧**的自由落体量。

        FK(10) - phys(11) = 0.0816301（实测）= 两子步的自由落体量：物理从**帧 10 的动画姿态**起步、
        零速度，所以帧 11 只多了"一帧的物理"。若初值取自建模姿态（静置位），这个差是 0.31496538 ——
        多出来的 0.2333 正好是这根骨在这 10 帧里随动画走掉的位移。
        """
        bone = "落下物"
        observed = self.fk[(START, bone)][7] - self.phys[(START + 1, bone)][7]
        self.assertAlmostEqual(observed, ONE_FRAME_FALL, delta=FALL_TOLERANCE,
                               msg="FK(10)-phys(11) = %r，期望约 %r（一帧的自由落体）；"
                                   "建模姿态初值实测 %r"
                                   % (observed, ONE_FRAME_FALL, MODELED_POSE_FALL_AT_FIRST_MOVING_FRAME))

    def test_frame_zero_is_not_the_start_frame(self):
        """「起始帧」与「帧 0」不是一回事：--start 10 与 --start 0 是两次不同的模拟。

        证据（双向）：
          * FK 帧 0 与帧 10 的姿态**不同**（动作在这 10 帧里走掉了 0.23333549）；
          * --start 0 跑到帧 10 时，帧 10 **有**物理差异（它的起始帧是 0，帧 10 是第 10 个被推进的帧）；
          * --start 10 时帧 10 **没有**物理差异（它就是起始帧）。
        """
        bone = "落下物"
        self.assertGreater(abs(self.fk[(START, bone)][7] - self.phys_start0[(0, bone)][7]), 0.2,
                           "帧 0 与帧 10 的 FK 姿态应当差着动作走过的位移")
        self.assertGreater(max_abs_diff(self.fk[(START, bone)], self.phys_start0[(START, bone)]), 1e-3,
                           "--start 0 跑到帧 10 时帧 10 必须已经含物理（它的起始帧是 0）")
        self.assertEqual(max_abs_diff(self.fk[(START, bone)], self.phys[(START, bone)]), 0.0)

    def test_bake_delivers_the_fk_pose_at_the_start_frame(self):
        """产物层：烘出的 VMD 在**起始帧**上逐位等于作者写下的姿态。

        做法与票 06 的自洽检查同源：把烘出的 VMD 喂回我们自己的 reader + 求值器（纯 FK、无物理），
        与直接求值（含物理）的 ground truth 比。起始帧必须**逐位**相等（实测差 0），而起始帧之后
        必须真的有物理（帧 11 实测差 0.10496653）。
        """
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
        # ① 求值层：起始帧的求值输出逐位等于 FK 姿态；起始帧之后真的动了（反证：否则相等是空转的）。
        self.assertEqual(max_abs_diff(self.fk[(START, bone)], truth[(START, bone)]), 0.0,
                         "起始帧的求值输出必须逐位等于该帧的 FK 姿态（ground-truth dump 与 FK dump 比）")
        self.assertGreater(max_abs_diff(self.fk[(START + 1, bone)], truth[(START + 1, bone)]), 0.05,
                           "起始帧之后必须真的有物理，否则上面那条相等是空转的")
        # ② 产物层：烘出的 VMD 重放出来就是求值结果（票 06 的自洽），所以起始帧照样逐位等于 FK。
        self.assertEqual(max_abs_diff(self.fk[(START, bone)], baked[(START, bone)]), 0.0,
                         "烘出的产物在起始帧上必须逐位等于作者写下的姿态")
        self.assertGreater(max_abs_diff(self.fk[(START + 1, bone)], baked[(START + 1, bone)]), 0.05,
                           "起始帧之后必须真的有物理进产物")

    def test_bake_records_the_start_frame_in_the_manifest(self):
        """manifest 记录起始帧（机器可读、稳定的字段名）。"""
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
    """自检算子（physics_probe）在起始帧上同样不推进物理：零子步、零速度。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one = probe("one", "--model", DROP, "--frames", "1", "--start", str(START))
        cls.two = probe("two", "--model", DROP, "--frames", "2", "--start", str(START))

    def test_no_substep_is_taken_in_the_start_frame(self):
        """起始帧上 skipped == N、steps == 0；下一帧起 steps 正常增长（双向）。"""
        run = self.one["run"]
        self.assertIn("start_frame_substeps_skipped", run,
                      "physics_probe 必须把起始帧跳过的子步数写进 run（ADR-0009 的可断言证据）")
        self.assertEqual(run["start_frame_substeps_skipped"], SUBSTEPS, run)
        self.assertEqual(run["steps"], 0, run)
        self.assertEqual(self.two["run"]["steps"], SUBSTEPS,
                         "第二帧（= 起始帧之后）必须照常推进：跳过只发生在起始帧上")

    def test_every_body_is_at_rest_at_the_start_frame(self):
        """★ 零速度 ★ 起始帧上每个刚体的线速度与角速度都必须是 0。

        起始帧的采样就是初值本身（一个子步都没跑），所以这条直接读到"初速度 = 0"。
        """
        sample = self.one["frames"][-1]
        self.assertEqual(sample["frame"], START)
        for index, body in enumerate(self.one["rigid_bodies"]):
            state = sample["bodies"][index]
            self.assertEqual(list(state[7:10]), [0.0, 0.0, 0.0],
                             "起始帧上 %s 的线速度必须为 0，实测 %r" % (body["name"], state[7:10]))
            self.assertEqual(list(state[10:13]), [0.0, 0.0, 0.0],
                             "起始帧上 %s 的角速度必须为 0，实测 %r" % (body["name"], state[10:13]))
        # 反证：物理真的会动 —— 起始帧之后 落下物 必须已经被重力拉起来（速度非 0）。
        after = self.two["frames"][-1]
        falling = [b for b in self.two["rigid_bodies"] if b["name"] == "落下物"][0]["index"]
        self.assertLess(after["bodies"][falling][8], -1.0,
                        "起始帧之后必须真的在落：实测 %r" % (after["bodies"][falling][8],))

    def test_the_probe_reports_the_zeroed_initial_state(self):
        """显式初值：刚体报告里给出"显式清零后"的初速度读数（不是靠引擎默认值）。"""
        for body in self.one["rigid_bodies"]:
            self.assertIn("initial_linear_velocity", body,
                          "刚体报告必须带初始线速度（ADR-0009 的零速度在这里落笔）：%r" % (body,))
            self.assertIn("initial_angular_velocity", body, body)
            self.assertEqual(list(body["initial_linear_velocity"]), [0.0, 0.0, 0.0], body)
            self.assertEqual(list(body["initial_angular_velocity"]), [0.0, 0.0, 0.0], body)
        # 初值位置也照样是"摆到位的初值"（这里没有动作，所以就是静置位驱动的摆放）。
        falling = [b for b in self.one["rigid_bodies"] if b["name"] == "落下物"][0]
        self.assertEqual(list(falling["initial_position"]), [0.0, 1.0, 0.0], falling)


if __name__ == "__main__":
    unittest.main(verbosity=2)
