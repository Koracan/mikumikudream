#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 29：完整人物模型是**必需但不可提交**的资产 —— 缺了就**红**，绝不许 skip。

用户 2026-09-28 的决定，两条：
  1. 以后**所有**需要完整人物模型的测试都以她（TDA 式ミク・アペンド）为用例；
  2. 模型**不进 git**（TDA 条款 Prohibitions #1：不得再分发未处理的原始模型），
     但**禁止 skip**：不在本机 ⇒ **报红**，并要求测试者去 https://bowlroll.net/file/4576 下载。

这条规定与仓库原有的跳过契约（docs/agents/test-disciplines.md）**故意不同**：
真值现场 / vendor 参考源整体不在本机是「干净克隆的合法状态」⇒ skip；而她是**唯一**一份
完整人物模型用例，静默跳过 = 这一整类覆盖变成 0 而看起来是绿的（同样的坑，见 ground_truth.py 第 3 条）。

类与判据的对应：
  * TheModelIsRequiredNotSkippedTest —— 政策本身（**不需要**模型在本机就能跑）：
      显式指定却不在 ⇒ 红（且**不回落到猜测**）、红的类型是 AssertionError 而**不是** SkipTest、
      红的话里必须带下载地址与**全部**候选、这份模型必须**被 git 忽略**（否则她可能被误提交）。
  * TheFullCharacterModelLoadsTest —— 她真的被读进来了：身份、206 骨、IK 链、蒙皮顶点，
      再用一份**既有 fixture 动作**驱动她（跨 fixture：动作来自小样机，角色是她）。
  * 本模块**没有** skip 这条路：那个类在 setUpClass 里直接 require_miku()。
"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 不可提交资产的定位器（唯一实现）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#: 一份**仓库内**的既有动作：拿它驱动真角色 = 跨 fixture（动作来自小样机，角色是她）。
FIXTURE_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t29")

# ---- 身份常量：钉的是**这份资产**的字节事实（不是被测实现算出来的数）----------------------
# 换一个 miku.pmx（或下载到别的版本）就会在这里红 —— 那是**要的**：测试者必须知道
# 自己手上的不是这份用例。
EXPECTED_NAME = "Tda式ミク・アペンド"
EXPECTED_VERTICES = 25164
EXPECTED_BONES = 206
EXPECTED_MORPHS = 70
EXPECTED_RIGID_BODIES = 90
EXPECTED_JOINTS = 69
EXPECTED_MATERIALS = 17
EXPECTED_TEXTURES = 13
#: 她的腿部 IK 链（右足ＩＫ/左足ＩＫ 各 40 次迭代，两个脚尖 IK 各 3 次）。这不是我们编的，
#: 是 PMX 里写的（读侧必须原样交出来，否则真角色上的 IK 会被静默削弱）。
EXPECTED_IK_ITERATIONS = [3, 3, 40, 40]
#: 她一共有几条 IK 链（实测：腿 40x2、脚尖 3x2，另有 5/5/5/10/10/10 共 6 条别的链）。
EXPECTED_IK_CHAINS = 10


def run_mmdm(*args, timeout=600):
    return subprocess.run([MMDM] + list(args), cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def tmp_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def git_ignores(relpath):
    """git 是否忽略 relpath；返回 (是否忽略, 说明)。git 跑不起来也算**不忽略**（要人来决定）。"""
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


# =====================================================================================
# 一、政策本身（**不需要**模型在本机）
# =====================================================================================

class TheModelIsRequiredNotSkippedTest(unittest.TestCase):
    """缺了必须**红**：不是 skip、回落不许、红的话必须能带人走完修复。"""

    def test_the_missing_asset_error_is_a_failure_not_a_skip(self):
        """★ 主钉 ★ 类型学：AssertionError ⇒ 一条失败；不是 SkipTest ⇒ 不会被 [SKIP-CENSUS] 吃掉。"""
        self.assertTrue(issubclass(gt.RequiredAssetMissing, AssertionError),
                        "缺资产必须是 AssertionError（一条失败），不是某种警告")
        self.assertFalse(issubclass(gt.RequiredAssetMissing, unittest.SkipTest),
                         "缺资产**不许**是 SkipTest —— 那就是 skip 了，而这一条被明令禁止")

    def test_explicit_directory_that_is_wrong_turns_red_and_does_not_fall_through(self):
        """显式指定**权威**：指错了就红，**绝不**偷偷回落到祖先里那份真文件。

        回落是最难查的一类假绿：报告里写着「我指向了 X」，跑的却是 Y。
        """
        import unittest.mock as mock
        with mock.patch.dict(os.environ, {"MMDM_TDA_DIR": tmp_path("definitely-not-here")}):
            self.assertIsNone(gt.miku_path(),
                              "显式指定的目录里没有 miku.pmx 时，miku_path() 必须返回 None（不回落）")
            with self.assertRaises(gt.RequiredAssetMissing) as ctx:
                gt.require_miku()
            message = str(ctx.exception)
            self.assertIn(gt.MIKU_DOWNLOAD_URL, message, "红的话里必须有下载地址")
            self.assertIn("显式指定却不在", message)
            self.assertIn("MMDM_TDA_DIR", message)

    def test_explicit_file_that_is_wrong_turns_red(self):
        import unittest.mock as mock
        with mock.patch.dict(os.environ, {"MMDM_TDA_MIKU": tmp_path("nope.pmx")}):
            with self.assertRaises(gt.RequiredAssetMissing) as ctx:
                gt.require_miku()
            self.assertIn("MMDM_TDA_MIKU", str(ctx.exception))
            self.assertIn(gt.MIKU_DOWNLOAD_URL, str(ctx.exception))

    def test_no_override_and_no_model_turns_red_with_url_and_every_candidate(self):
        """没人显式指定、候选里也没有 ⇒ 红，且话里带下载地址 + 找过的**全部**候选。"""
        import unittest.mock as mock
        saved = {key: os.environ.pop(key) for key in (gt.TDA_DIR_ENV, gt.TDA_MIKU_ENV)
                 if key in os.environ}
        try:
            # ANCESTOR_LOOKUPS 归零：否则从 <repo>/build/... 往上走一定会撞见真文件
            # （那是**功能**，不是 bug）。这里要证的是「候选全空 ⇒ 红」。
            with mock.patch.object(gt, "ANCESTOR_LOOKUPS", 0):
                ctx = self.assertRaises(gt.RequiredAssetMissing)
                with ctx:
                    gt.require_miku(anchor=tmp_path("empty-anchor"))
            message = str(ctx.exception)
            self.assertIn(gt.MIKU_DOWNLOAD_URL, message)
            self.assertIn("怎么补", message)
            self.assertIn("为什么它不在仓库里", message)
            self.assertGreaterEqual(message.count("->"), 1, "必须列出找过的候选")
            self.assertIn("miku.pmx", message)
        finally:
            os.environ.update(saved)

    def test_the_model_cannot_be_committed(self):
        """★ 必需的法律护栏 ★ 她**必须**被 git 忽略 —— 否则某次 git add -A 就把她提交了。

        条款依据：TDA 模型 Prohibitions #1「不得再分发未处理的原始模型」。
        """
        relpath = os.path.join(".dsh", "tda", "miku.pmx")
        ignored, why = git_ignores(relpath)
        self.assertTrue(ignored,
                        "%s 必须被 git 忽略（%s）。TDA 条款禁止再分发未处理的原始模型，"
                        "提交它 = 违反许可。检查 .gitignore 里那条 .dsh 规则还在不在。" % (relpath, why))

    def test_the_same_guard_covers_the_textures_next_to_it(self):
        """模型不是单个文件：她旁边还有贴图（tga/bmp/jpg）。整目录都必须进不去仓库。"""
        for name in ("body00_MikuAp.tga", "face_MikuAp.tga", "skin_s.bmp"):
            ignored, why = git_ignores(os.path.join(".dsh", "tda", name))
            self.assertTrue(ignored, ".dsh/tda/%s 也必须被忽略（%s）" % (name, why))


# =====================================================================================
# 二、她真的被读进来了（缺 ⇒ setUpClass 红，并把下载地址打出来）
# =====================================================================================

class TheFullCharacterModelLoadsTest(unittest.TestCase):
    """这份资产在**我们的读侧**成立：身份、骨、IK 链、蒙皮、以及被一份既有动作驱动。"""

    @classmethod
    def setUpClass(cls):
        # ★ 没有 skip 这条路 ★ 模型不在本机 ⇒ 本类整体报错，话里带下载地址。
        cls.model = gt.require_miku()
        os.makedirs(TMP, exist_ok=True)

    def test_the_model_is_the_expected_one(self):
        done = run_mmdm("inspect", "--model", self.model)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        line = next((l for l in done.stdout.splitlines() if "| PMX" in l or "| PMD" in l), "")
        self.assertTrue(line, "inspect 没打出身份行：\n" + done.stdout)
        self.assertIn(EXPECTED_NAME, line, "拿到的不是这份用例（名字对不上）")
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
        self.assertEqual(len({r["bone"] for r in rows}), EXPECTED_BONES, "有重名或被丢掉的骨")
        self.assertEqual(sorted(r["idx"] for r in rows), list(range(EXPECTED_BONES)),
                         "骨的下标必须连续覆盖 0..205")
        for row in rows:
            self.assertEqual(len(row["m"]), 16, row["bone"])
            self.assertTrue(all(math.isfinite(x) for x in row["m"]),
                            "骨 %s 的矩阵里有非有限值" % row["bone"])

    def test_her_ik_chains_survive_the_read(self):
        """真角色上的 IK 必须原样读出来（迭代次数被削弱 = 静默的行为改变）。"""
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
                         "蒙皮产出的顶点数必须等于模型的顶点数（少一个都算漏蒙皮）")
        self.assertEqual(len(frames[0]["v"]), EXPECTED_VERTICES)
        for point in frames[0]["v"][:64]:
            self.assertEqual(len(point), 3)
            self.assertTrue(all(math.isfinite(x) for x in point))

    def test_an_existing_fixture_motion_drives_her(self):
        """跨 fixture：仓库内那份小样机的动作，喂给真角色，必须真的驱动**左腿链**，且不碰右腿。

        她的腿是 TDA 的 D 骨结构：IK 的链节是**基准骨**（左足/左ひざ），左足D/左ひざD 用付与
        （append_parent=基准骨, ratio=1）跟着基准骨走。所以"动了"必须同时包含基准骨与 D 骨 ——
        只动 D 骨说明我们把 IK 的链节读错了。另外动作只摆左腿，右腿与中心骨一个都不许动。
        """
        out = tmp_path("driven.jsonl")
        done = run_mmdm("dump_bones", "--model", self.model, "--motion", FIXTURE_MOTION,
                        "--start", "0", "--end", "30", "--output", out)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        rows = read_jsonl(out)
        frames = sorted({r["frame"] for r in rows})
        self.assertEqual(frames[0], 0)
        self.assertEqual(len(frames), 31, "0..30 应当是 31 帧")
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
        """她有 90 个刚体：不给 --profile 时物理**不推进**，而那必须被说出来、不是静默。"""
        out = tmp_path("nophysics.jsonl")
        done = run_mmdm("dump_bones", "--model", self.model, "--start", "0", "--end", "0",
                        "--output", out)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("physics_not_advanced", done.stdout,
                      "没有 stepper 时必须打出提醒（她的刚体没有第二段变形）：\n" + done.stdout)


if __name__ == "__main__":
    unittest.main()
