# -*- coding: utf-8 -*-
"""票 05：物理接缝真的接进了 dump_bones（票 04 的求值路径）的钉子测试。

背景：票 04 的 dump_bones 里 --profile/--substeps 原本只是**参数位预留**（SkeletonEvaluator 传 nullptr，
走 NullPhysicsStepper，并打印 eval.physics_not_advanced）。票 05 把给了 --profile 的那条路换成真的
BulletPhysicsStepper。这里钉住三件事：

1. 给 profile：物理真的推进（不再打印 eval.physics_not_advanced），并且骨骼世界矩阵与「不给 profile」
   的纯 FK/IK 结果**不同**（chain-hang 的链节下垂）。
2. 不给 profile：仍然是票 04 的纯 FK/IK 契约（警告照发）—— 票 04 的 oracle 对账测试依赖它。
3. 反向自证：如果接缝又把 nullptr 传下去，第 1 条会立刻红（空实现必然打那条警告、且结果与纯 FK 逐位相同）。
"""

import json
import math
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
NOT_ADVANCED = "eval.physics_not_advanced"


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def dump(tag, model, motion, start, end, *extra):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "seam-" + tag + ".jsonl")
    if os.path.exists(out):
        os.remove(out)
    args = ["dump_bones", "--model", model, "--output", out, "--start", str(start), "--end", str(end)]
    if motion:
        args += ["--motion", motion]
    args += list(extra)
    return run_mmdm(*args), out


def read_rows(path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def by_key(rows):
    return {(row["frame"], row["idx"]): row for row in rows}


def translation(row):
    # 世界矩阵行主序，平移在 3/7/11（见 dump_bones 文件头注释）。
    return (row["m"][3], row["m"][7], row["m"][11])


class DumpBonesPhysicsSeamTest(unittest.TestCase):
    maxDiff = None

    MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
    MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
    LAST = 60

    @classmethod
    def setUpClass(cls):
        cls.fk_proc, fk_path = dump("chain-fk", cls.MODEL, cls.MOTION, 0, cls.LAST)
        cls.phys_proc, phys_path = dump("chain-phys", cls.MODEL, cls.MOTION, 0, cls.LAST,
                                        "--profile", "stable", "--substeps", "2")
        if cls.fk_proc.returncode != 0 or cls.phys_proc.returncode != 0:
            raise AssertionError("dump_bones failed:\n%s\n%s" % (cls.fk_proc.stdout + cls.fk_proc.stderr,
                                                                cls.phys_proc.stdout + cls.phys_proc.stderr))
        cls.fk = by_key(read_rows(fk_path))
        cls.phys = by_key(read_rows(phys_path))

    def test_no_profile_keeps_the_fk_only_contract(self):
        out = self.fk_proc.stdout + self.fk_proc.stderr
        self.assertIn("[WARN] " + NOT_ADVANCED, out)
        self.assertIn("physical world is not advanced", out)
        self.assertIn("physics driven bones stay at their animated pose", out)

    def test_profile_really_advances_physics(self):
        out = self.phys_proc.stdout + self.phys_proc.stderr
        # 反向自证第 1 条：NullPhysicsStepper 一定会打这条警告；接缝要是又传 nullptr，这里立刻红。
        self.assertNotIn(NOT_ADVANCED, out)
        self.assertIn("physics: profile 'stable'", out)
        self.assertIn("rigid bodies and joints are advanced", out)
        self.assertIn("step_seconds=0.01666666667", out)   # 1/(30*2)
        self.assertNotIn("[FAIL]", out)

    def test_physics_matrices_differ_from_the_animated_pose(self):
        # 反向自证第 2 条：空实现时两次运行逐位相同；真物理会让链节下垂。
        diffs = {}
        for key, fk_row in self.fk.items():
            phys_row = self.phys[key]
            diffs[key] = max(abs(a - b) for a, b in zip(fk_row["m"], phys_row["m"]))
        differing = [key for key, value in diffs.items() if value > 1e-9]
        self.assertGreater(len(differing), 0.5 * len(diffs), len(diffs))
        worst_key = max(diffs, key=lambda key: diffs[key])
        self.assertGreater(diffs[worst_key], 0.1, "max |matrix element| difference = %r" % diffs[worst_key])
        # 末帧的逐骨平移差。
        #
        # 票 11 换掉了这里原来的上界 `moved["リンク4"] < 0.5`：那个 0.5 是**照修复前的坏行为标定的**。
        # 修复前模式 0（跟随骨骼）的「アンカー」刚体根本不动（票 11 实测 |Δbody| = 0.000000，而动画骨
        # |Δbone| = 1.099379，见 tests/test_11_rest_vs_pose.py），链条挂在一个**静止锚点**上，末节相对
        # 刚性 FK 只差 0.164。票 11 让物理读到**动画姿态**之后，链条被移动的锚点拖着走，末节差 0.7654
        # （リンク0..4 = 0.0914 / 0.2383 / 0.4429 / 0.5962 / 0.7654）。
        # ★ 重锚（票 18，2026-09-28）★ 现在实测 リンク0..4 = 0.1030 / 0.2909 / 0.5260 / 0.7484 / 0.9317，
        #   静止间距带上的实测是 0.3008..0.3953（旧记 0.2613..0.3568）——chain-hang 的 VMD 带非默认曲线，
        #   所以求值改归属后物理轨迹（连同这些数）跟着变。三条断言都是**性质**（单调递增 / > 0.05 /
        #   间距带 0.2..0.45），没有任何上界被放宽。复现：build/probe-seam 那份是本次重锚用的量法，
        #   用例本身的断言与打印见下（lag/gaps 都在失败消息里带出来）。照新行为再定一个上界，只是换一个
        # 迟早又过期、又会锁住行为的数字，所以改成三条**性质**断言（票 11 的 tech lead 授权改这一条）：
        #   ① 「模式 0 刚体位移 == 动画骨位移」是**等式**，但它要刚体位置，dump_bones 不输出 ——
        #      那条断言在 tests/test_11_rest_vs_pose.py（eval_probe，实测 max|Δbody−Δbone| = 0）；
        #   ② 滞后沿链**单调递增**（链条被拖动的形状）；
        #   ③ 相邻节距落在静止间距 0.3 附近的合理带里 —— 防「数值爆炸但单调」也能过。
        last = {}
        for (frame, idx), fk_row in self.fk.items():
            if frame != self.LAST:
                continue
            phys_row = self.phys[(frame, idx)]
            last[fk_row["bone"]] = math.dist(translation(fk_row), translation(phys_row))
        moved = {name: value for name, value in last.items() if value > 1e-6}
        self.assertIn("リンク4", moved)
        self.assertGreater(moved["リンク4"], 0.05, moved)

        chain = ["リンク0", "リンク1", "リンク2", "リンク3", "リンク4"]
        lag = [moved[name] for name in chain]
        for previous, current in zip(lag, lag[1:]):
            self.assertGreater(current, previous,
                               "越往末端滞后越大：%r" % (dict(zip(chain, lag)),))

        positions = {}
        for (frame, idx), row in self.phys.items():
            if frame == self.LAST:
                positions[row["bone"]] = translation(row)
        gaps = [math.dist(positions[chain[i]], positions[chain[i + 1]]) for i in range(len(chain) - 1)]
        for gap in gaps:
            # 静止间距 0.3（样机的链节原点相距 0.3）；带比实测（0.2613..0.3568）宽，只挡数值爆炸。
            self.assertGreater(gap, 0.2, gaps)
            self.assertLess(gap, 0.45, gaps)

    def test_broken_profile_is_a_failure_not_a_silent_fk_run(self):
        proc, path = dump("chain-bad", self.MODEL, self.MOTION, 0, 5, "--profile", "no/such/profile.json")
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, out)
        self.assertIn("[FAIL] physics profile path does not exist", out)
        # 失败时绝不产出半个文件
        self.assertFalse(os.path.exists(path), path)

    def test_substeps_outside_the_profile_is_refused(self):
        proc, _ = dump("chain-sub3", self.MODEL, self.MOTION, 0, 5, "--profile", "stable", "--substeps", "3")
        out = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, out)
        self.assertIn("--substeps 3 is not allowed by the profile 'stable' (allowed [1, 2, 4])", out)

    def test_model_without_rigid_bodies_is_unaffected(self):
        # append-chain.pmx 有 0 刚体 0 关节：接了物理也不能改动 FK 结果（逐字节相同），
        # 但不该再打「物理没推进」的警告（世界确实推进了，只是里面没有刚体）。
        model = os.path.join(FIXTURES, "append-chain.pmx")
        motion = os.path.join(FIXTURES, "append-chain.vmd")
        proc_a, path_a = dump("append-fk", model, motion, 0, 20)
        proc_b, path_b = dump("append-phys", model, motion, 0, 20, "--profile", "stable", "--substeps", "4")
        self.assertEqual(proc_a.returncode, 0, proc_a.stdout + proc_a.stderr)
        self.assertEqual(proc_b.returncode, 0, proc_b.stdout + proc_b.stderr)
        self.assertNotIn(NOT_ADVANCED, proc_b.stdout + proc_b.stderr)
        with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
            self.assertEqual(fa.read(), fb.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
