#!/usr/bin/env python3
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t29")

EXPECTED_NAME = "Tda式ミク・アペンド"
EXPECTED_VERTICES = 25164
EXPECTED_BONES = 206
EXPECTED_MORPHS = 70
EXPECTED_RIGID_BODIES = 90
EXPECTED_JOINTS = 69
EXPECTED_MATERIALS = 17
EXPECTED_TEXTURES = 13
EXPECTED_IK_ITERATIONS = [3, 3, 40, 40]
EXPECTED_IK_CHAINS = 10


def run_mmdm(*args, timeout=600):
    return subprocess.run([MMDM] + list(args), cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def tmp_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def git_ignores(relpath):
    try:
        done = subprocess.run(["git", "check-ignore", "-q", relpath], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "git 跑不起来（%s）—— 无法证明它被忽略，而这必须被证明" % exc
    if done.returncode == 0:
        return True, "git check-ignore 认得它"
    if done.returncode == 1:
        return False, "git check-ignore 不认识它（returncode=1 = 没被任何规则忽略）"
    return False, "git check-ignore 异常退出 rc=%d：%s" % (done.returncode, done.stderr.strip())


def read_jsonl(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class TheModelIsRequiredNotSkippedTest(unittest.TestCase):
    def test_the_missing_asset_error_is_a_failure_not_a_skip(self):
        self.assertTrue(issubclass(gt.RequiredAssetMissing, AssertionError),
                        "a missing asset must be an AssertionError (one failure), not some kind of warning")
        self.assertFalse(issubclass(gt.RequiredAssetMissing, unittest.SkipTest),
                         "a missing asset **must not** be a SkipTest -- that would be a skip, and this one is forbidden by name")

    def test_explicit_directory_that_is_wrong_turns_red_and_does_not_fall_through(self):
        import unittest.mock as mock
        with mock.patch.dict(os.environ, {"MMDM_TDA_DIR": tmp_path("definitely-not-here")}):
            self.assertIsNone(gt.miku_path(),
                              "when there is no miku.pmx in the explicitly given directory, miku_path() must return None (no fallback)")
            with self.assertRaises(gt.RequiredAssetMissing) as ctx:
                gt.require_miku()
            message = str(ctx.exception)
            self.assertIn(gt.MIKU_DOWNLOAD_URL, message, "the red text must carry the download address")
            self.assertIn("explicitly given but not there", message)
            self.assertIn("MMDM_TDA_DIR", message)

    def test_explicit_file_that_is_wrong_turns_red(self):
        import unittest.mock as mock
        with mock.patch.dict(os.environ, {"MMDM_TDA_MIKU": tmp_path("nope.pmx")}):
            with self.assertRaises(gt.RequiredAssetMissing) as ctx:
                gt.require_miku()
            self.assertIn("MMDM_TDA_MIKU", str(ctx.exception))
            self.assertIn(gt.MIKU_DOWNLOAD_URL, str(ctx.exception))

    def test_no_override_and_no_model_turns_red_with_url_and_every_candidate(self):
        import unittest.mock as mock
        saved = {key: os.environ.pop(key) for key in (gt.TDA_DIR_ENV, gt.TDA_MIKU_ENV)
                 if key in os.environ}
        try:
            with mock.patch.object(gt, "ANCESTOR_LOOKUPS", 0):
                ctx = self.assertRaises(gt.RequiredAssetMissing)
                with ctx:
                    gt.require_miku(anchor=tmp_path("empty-anchor"))
            message = str(ctx.exception)
            self.assertIn(gt.MIKU_DOWNLOAD_URL, message)
            self.assertIn("how to complete it", message)
            self.assertIn("why it is not in the repository", message)
            self.assertGreaterEqual(message.count("->"), 1, "it must list the candidates it looked at")
            self.assertIn("miku.pmx", message)
        finally:
            os.environ.update(saved)

    def test_the_model_cannot_be_committed(self):
        relpath = os.path.join(".dsh", "tda", "miku.pmx")
        ignored, why = git_ignores(relpath)
        self.assertTrue(ignored,
                        "%s 必须被 git 忽略（%s）。TDA 条款禁止再分发未处理的原始模型，"
                        "提交它 = 违反许可。检查 .gitignore 里那条 .dsh 规则还在不在。" % (relpath, why))

    def test_the_same_guard_covers_the_textures_next_to_it(self):
        for name in ("body00_MikuAp.tga", "face_MikuAp.tga", "skin_s.bmp"):
            ignored, why = git_ignores(os.path.join(".dsh", "tda", name))
            self.assertTrue(ignored, ".dsh/tda/%s 也必须被忽略（%s）" % (name, why))


class TheFullCharacterModelLoadsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        os.makedirs(TMP, exist_ok=True)

    def test_the_model_is_the_expected_one(self):
        done = run_mmdm("inspect", "--model", self.model)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        line = next((l for l in done.stdout.splitlines() if "| PMX" in l or "| PMD" in l), "")
        self.assertTrue(line, "inspect 没打出身份行：\n" + done.stdout)
        self.assertIn(EXPECTED_NAME, line, "what came back is not this case (the name does not match)")
        for label, value in (("vertices", EXPECTED_VERTICES), ("bones", EXPECTED_BONES),
                             ("morphs", EXPECTED_MORPHS), ("rigid bodies", EXPECTED_RIGID_BODIES),
                             ("joints", EXPECTED_JOINTS), ("materials", EXPECTED_MATERIALS),
                             ("textures", EXPECTED_TEXTURES)):
            self.assertIn("%s %d" % (label, value), line,
                          "身份行里的 %s 不是 %d —— 手上这份不是这份用例：%s" % (label, value, line))

    def test_every_bone_is_read_and_every_matrix_is_finite(self):
        out = tmp_path("rest.jsonl")
        done = run_mmdm("dump_bones", "--model", self.model, "--start", "0", "--end", "0",
                        "--output", out)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        rows = read_jsonl(out)
        self.assertEqual(len(rows), EXPECTED_BONES, "静止姿应当正好 %d 条骨样本" % EXPECTED_BONES)
        self.assertEqual(len({r["bone"] for r in rows}), EXPECTED_BONES, "there are duplicate or dropped bones")
        self.assertEqual(sorted(r["idx"] for r in rows), list(range(EXPECTED_BONES)),
                         "the bone indices must cover 0..205 contiguously")
        for row in rows:
            self.assertEqual(len(row["m"]), 16, row["bone"])
            self.assertTrue(all(math.isfinite(x) for x in row["m"]),
                            "骨 %s 的矩阵里有非有限值" % row["bone"])

    def test_her_ik_chains_survive_the_read(self):
        done = run_mmdm("inspect", "--model", self.model)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        chain_lines = [l for l in done.stdout.splitlines() if "ik target=" in l]
        self.assertGreaterEqual(len(chain_lines), 4, "她的腿部 IK 链没读全：\n" + done.stdout)
        iterations = sorted(int(l.split("iterations=")[1].split()[0]) for l in chain_lines
                            if "iterations=" in l)
        self.assertEqual(len(iterations), EXPECTED_IK_CHAINS,
                         "她有 %d 条 IK 链，读出来 %d 条：%s"
                         % (EXPECTED_IK_CHAINS, len(iterations), iterations))
        self.assertEqual(iterations.count(40), 2,
                         "右足ＩＫ/左足ＩＫ 的 40 次迭代必须原样读出来：%s" % iterations)
        self.assertEqual(iterations.count(3), 2,
                         "两个脚尖 IK 的 3 次迭代必须原样读出来：%s" % iterations)

    def test_she_skins_every_vertex(self):
        bones = tmp_path("skin_bones.jsonl")
        verts = tmp_path("skin_verts.jsonl")
        done = run_mmdm("dump_bones", "--model", self.model, "--start", "0", "--end", "0",
                        "--output", bones, "--vertices", verts)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        frames = read_jsonl(verts)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["count"], EXPECTED_VERTICES,
                         "the vertex count the skinning produces must equal the vertex count of the model (one short already means a dropped skinning)")
        self.assertEqual(len(frames[0]["v"]), EXPECTED_VERTICES)
        for point in frames[0]["v"][:64]:
            self.assertEqual(len(point), 3)
            self.assertTrue(all(math.isfinite(x) for x in point))

    def test_an_existing_fixture_motion_drives_her(self):
        out = tmp_path("driven.jsonl")
        done = run_mmdm("dump_bones", "--model", self.model, "--motion", FIXTURE_MOTION,
                        "--start", "0", "--end", "30", "--output", out)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        rows = read_jsonl(out)
        frames = sorted({r["frame"] for r in rows})
        self.assertEqual(frames[0], 0)
        self.assertEqual(len(frames), 31, "0..30 must be 31 frames")
        self.assertEqual(len(rows), 31 * EXPECTED_BONES)
        self.assertTrue(all(math.isfinite(x) for r in rows for x in r["m"]))
        rest = {r["bone"]: r["m"] for r in rows if r["frame"] == 0}
        moved_any = set()
        worst = (0, None)
        for frame in frames[1:]:
            current = {r["bone"]: r["m"] for r in rows if r["frame"] == frame}
            moved = {name for name in rest
                     if max(abs(a - b) for a, b in zip(rest[name], current[name])) > 1e-6}
            moved_any |= moved
            if len(moved) > worst[0]:
                worst = (len(moved), frame)
        for name in ("左足", "左ひざ", "左足D", "左ひざD", "左足首", "左足ＩＫ"):
            self.assertIn(name, moved_any,
                          "左腿链上的 %s 一次都没动过（动作没驱动她 / 链节读错）：%s"
                          % (name, sorted(moved_any)))
        spilled = sorted(name for name in moved_any
                         if name.startswith(("右", "センター", "全て", "グルーブ", "腰")))
        self.assertEqual(spilled, [], "这条动作只摆左腿，却动了：%s" % spilled)
        self.assertGreaterEqual(worst[0], 8,
                                "最极端的一帧（frame %s）只有 %d 根骨动了：%s"
                                % (worst[1], worst[0], sorted(moved_any)))

    def test_her_rigid_bodies_are_not_silently_pretended_away(self):
        out = tmp_path("nophysics.jsonl")
        done = run_mmdm("dump_bones", "--model", self.model, "--start", "0", "--end", "0",
                        "--output", out)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("physics_not_advanced", done.stdout,
                      "没有 stepper 时必须打出提醒（她的刚体没有第二段变形）：\n" + done.stdout)


if __name__ == "__main__":
    unittest.main()
