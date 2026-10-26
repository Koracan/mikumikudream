"""第四刀（票 07）：删掉的两条是注入前提（两份 dump 的帧集相同、FK 轨迹真的在动）—— 下面四条的产品读数各自已经把它们变成不可能。重新立的条件：某条产品读数不再覆盖"样本没动"这种失败。
票 16：起始帧的落体位移改成从探针自报的 gravity / frame_rate / substeps 算（辛普勒欧拉子步累加），不再抄实测值。"""
import json
import os
import shutil
import subprocess
import sys
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_VMD = os.path.join(FIXTURES, "single-body-drop.vmd")
TMP = tmp_root.tmp_dir("t03-start-frame")

START = 10
SUBSTEPS = 2
# 预滚显式关成 0+0（profile 默认 20+200）：下面的落体期望只在关闭预滚时有定义（预滚会给落体初速）
ZERO_PREROLL_STEPS = {"blend_steps": 0, "hold_steps": 0}
ZERO_PREROLL_PROFILE = os.path.join(TMP, "zero-preroll-profile.json")


def zero_preroll_profile():
    os.makedirs(TMP, exist_ok=True)
    with open(PROFILE, "r", encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = dict(ZERO_PREROLL_STEPS)
    with open(ZERO_PREROLL_PROFILE, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return ZERO_PREROLL_PROFILE


CONTROL_BONES = ("全ての親", "地面")
PHYSICS_BONE = "落下物"


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace")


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
    proc = run_mmdm("physics_probe", *args, "--preroll", "0,0", "--output", out)
    if proc.returncode != 0 or not os.path.isfile(out):
        raise AssertionError("physics_probe %s failed (rc=%d):\n%s\n%s" % (tag, proc.returncode, proc.stdout,
                             proc.stderr))
    with open(out, "r", encoding="utf-8") as handle:
        return json.load(handle)


def max_abs_diff(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def fall_after_substeps(profile, substeps, steps):
    """从静止起走 steps 个辛普勒欧拉子步：v 每步先加 g*h、再用它推 x，位移是 g*h^2*(1+2+...+steps)。"""
    h = 1.0 / (profile["frame_rate"] * substeps)
    return abs(profile["gravity"][1]) * h * h * steps * (steps + 1) / 2.0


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

    def test_no_frame_equals_fk_not_even_the_start_frame(self):
        for frame in (START, START + 1):
            self.assertGreater(max_abs_diff(self.fk[(frame, PHYSICS_BONE)], self.phys[(frame, PHYSICS_BONE)]), 1e-3,
                               "the physics bone output on frame %d must not equal the FK pose (every visible frame "
                               "advances N substeps)" % frame)


class PhysicsProbeStartFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one = probe("one", "--model", DROP, "--frames", "1", "--start", str(START))
        cls.two = probe("two", "--model", DROP, "--frames", "2", "--start", str(START))

    def test_the_start_frame_sample_is_the_world_after_its_own_substeps(self):
        sample = self.one["frames"][-1]
        self.assertEqual(sample["frame"], START)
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
        falling = [b for b in self.one["rigid_bodies"] if b["name"] == PHYSICS_BONE][0]
        state = sample["bodies"][falling["index"]]
        profile = self.one["profile"]
        substeps = self.one["run"]["substeps"]
        one_frame = fall_after_substeps(profile, substeps, substeps)
        self.assertAlmostEqual(state[1], falling["initial_position"][1] - one_frame, delta=one_frame / 100.0,
                               msg="the sample on the start frame has to have fallen one frame already, one frame "
                                   "being %d substeps of h=1/(%g*%d) at gravity %g => %r: measured y=%r"
                                   % (substeps, profile["frame_rate"], substeps, abs(profile["gravity"][1]),
                                      one_frame, state[1]))
        self.assertLess(state[8], -1.0, "on the sample of the start frame it is already falling: measured vy=%r"
                        % (state[8],))
        after = self.two["frames"][-1]
        self.assertLess(after["bodies"][falling["index"]][8], -1.0,
                        "it really has to be falling after the start frame: measured %r" % (after["bodies"][falling["index"]][8],))
        self.assertLess(after["bodies"][falling["index"]][1], state[1],
                        "the sample of the second frame has to be lower than the start frame: %r -> %r" % (state[1], after["bodies"][falling["index"]][1]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
