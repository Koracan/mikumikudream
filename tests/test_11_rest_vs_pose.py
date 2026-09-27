# -*- coding: utf-8 -*-
"""票 11：把「逐帧姿态」与「静置数据」分开 —— CLI 缝测试（plan §7：唯一测试缝是 CLI）。

被测事实（票 05 报告、tech lead 核过）：
  * 票 05 的物理曾经把结果写回 scene 的 Bone::origin，而求值每帧用 origin 算静置偏移
    → ① 求值非幂等（依赖上一帧的改写）；② 物理看到的是**静置姿态**，模式 0 的刚体不跟随动画。
票 11 引入场景的**姿态通道**（core/scene.h 的 PoseChannel）之后：
  * 求值每帧把动画姿态发布到通道（整体覆盖，不携带历史）；
  * 物理读通道来驱动模式 0、把模式 1/2 的结果写回通道；Bone::origin 变成只读；
  * 帧号回退（同一 Scene 从同一帧重跑）时物理世界回退重建。

本文件里的断言分两类：
  * **数字来自 eval_probe**（票 11 的自检算子；它把幂等/静置不变/跟随/写回四件事跑成可断言的 JSON）。
    其中「同一 Scene 同一起始帧连跑两次」必须用**能失败**的设计：第二遍用全新步进器
    （专门隔离「静置数据被改写」），以及复用步进器（检验世界回退重建）。
  * **consumer 视角来自 dump_bones**：姿态通道的内容必须出现在逐帧骨骼世界矩阵里。
另外两条**反证**（--shift_compare / --corrupt_rest）证明这些检查不是永远绿的。

已知缺口（票 07b 修，本票只观测并给出数字）：skin_vertices 缺 W·B⁻¹，
所以「静置姿态下蒙皮结果 == PMX 原始顶点」现在**不成立**（见文件末尾的观测用例）。
"""
import json
import math
import os
import struct
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_VMD = os.path.join(FIXTURES, "chain-hang.vmd")
FRAMES = 30
SUBSTEPS = 2
# 该样机的链节：静止时相距 0.3（fixtures 的 make_tube/骨骼原点），相邻节距的合理带见下。
CHAIN_BONES = ["リンク0", "リンク1", "リンク2", "リンク3", "リンク4"]


def run_mmdm(*args):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def translation(matrix):
    return (matrix[3], matrix[7], matrix[11])


def eval_probe(tag, model, motion=None, frames=FRAMES, substeps=SUBSTEPS, extra=()):
    out = os.path.join(TMP, "t11-" + tag + ".json")
    if os.path.exists(out):
        os.remove(out)
    args = ["eval_probe", "--model", model, "--frames", str(frames), "--substeps", str(substeps),
            "--output", out]
    if motion:
        args += ["--motion", motion]
    args += list(extra)
    proc = run_mmdm(*args)
    return proc, (read_json(out) if os.path.exists(out) else None)


def dump_bones(tag, model, motion=None, start=0, end=FRAMES, extra=()):
    out = os.path.join(TMP, "t11-" + tag + ".jsonl")
    if os.path.exists(out):
        os.remove(out)
    args = ["dump_bones", "--model", model, "--start", str(start), "--end", str(end), "--output", out]
    if motion:
        args += ["--motion", motion]
    args += list(extra)
    proc = run_mmdm(*args)
    rows = {}
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    row = json.loads(line)
                    rows[(row["frame"], row["bone"])] = row["m"]
    return proc, rows


def pmx_vertex_positions(path):
    """独立的**最小** PMX 顶点读取（只取位置；不调用被测 C++ 的任何代码）。

    头部布局与宽度按文件自述（test_02 的读法同一路数），权重段按 skin_type 跳过。
    """
    with open(path, "rb") as handle:
        data = handle.read()
    assert data[:4] == b"PMX ", path
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    bone_index_size = data[14]
    off = 9 + setting_count

    def skip_text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        return at + 4 + length

    for _ in range(4):                      # name / name_en / comment / comment_en
        off = skip_text(off)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    positions = []
    for _ in range(vertex_count):
        positions.append(struct.unpack_from("<3f", data, off))
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:                  # BDEF1
            off += bone_index_size
        elif skin_type == 1:                # BDEF2
            off += bone_index_size * 2 + 4
        elif skin_type == 2:                # BDEF4
            off += bone_index_size * 4 + 16
        elif skin_type == 3:                # SDEF
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:                # QDEF
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4                            # edge scale
    return positions


class EvalProbeChainHangTest(unittest.TestCase):
    """幂等性（硬门槛）+ 静置只读 + 姿态通道真的在动（数字全部来自 eval_probe）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.report = eval_probe("chain", CHAIN, CHAIN_VMD)
        if cls.proc.returncode != 0 or cls.report is None:
            raise AssertionError("eval_probe failed:\n%s\n%s" % (cls.proc.stdout, cls.proc.stderr))

    def test_all_checks_pass(self):
        names = [check["name"] for check in self.report["checks"]]
        self.assertEqual(len(names), 7, names)
        for check in self.report["checks"]:
            self.assertTrue(check["ok"], check)
        self.assertIn("[OK] eval_probe: 7 checks passed", self.proc.stdout)

    def test_same_scene_rerun_from_the_same_start_frame_is_bit_identical(self):
        """第二遍用**全新**步进器：只可能因为「静置数据被改写」而不同（修复前 differing=150/210）。"""
        fresh = self.report["repeat_fresh_stepper"]
        self.assertEqual(fresh["samples"], (FRAMES) * 7)          # 30 帧 x 7 骨
        self.assertEqual(fresh["differing"], 0, fresh)
        self.assertEqual(fresh["max_abs_diff"], 0.0, fresh)

    def test_rerun_with_the_same_stepper_rewinds_the_physics_world(self):
        same = self.report["repeat_same_stepper"]
        self.assertEqual(same["samples"], FRAMES * 7)
        self.assertEqual(same["differing"], 0, same)
        self.assertEqual(same["max_abs_diff"], 0.0, same)
        self.assertTrue(same["rewound"], same)
        self.assertIn("physics world rewound", self.proc.stdout)

    def test_rest_data_is_not_written_by_evaluation_or_physics(self):
        rest = self.report["rest"]
        self.assertEqual(rest["bones"], 7)
        self.assertEqual(rest["changed"], 0, rest)
        self.assertEqual(rest["max_abs_diff"], 0.0, rest)
        self.assertIn("[OK] rest data unchanged", self.proc.stdout)

    def test_pose_channel_is_published_every_frame_and_differs_from_rest(self):
        channel = self.report["pose_channel"]
        self.assertTrue(channel["published_every_frame"], channel)
        # 姿态（动画）与静置位置的差距：链路末端最大（实测 7.86 = 末节被链式下垂带到很远）。
        self.assertGreater(channel["max_position_delta_from_rest"], 1.0, channel)
        self.assertEqual(channel["worst_bone"], "リンク4", channel)


class Mode0FollowTest(unittest.TestCase):
    """物理**读**姿态：模式 0（跟随骨骼）的刚体必须跟着**动画骨骼**动。

    修复前的数字（同一实验，见票面 Comments）：chain-hang 的「アンカー」刚体 |Δbody| = 0.000000
    而动画骨 |Δbone| = 1.099379 —— 刚体压根没动，因为物理读的是静置姿态。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.report = eval_probe("chain-follow", CHAIN, CHAIN_VMD)
        if cls.report is None:
            raise AssertionError("eval_probe failed:\n%s\n%s" % (cls.proc.stdout, cls.proc.stderr))
        cls.by_body = {entry["body"]: entry for entry in cls.report["mode0_follow"]}
        cls.drop_proc, cls.drop_report = eval_probe("drop-follow",
                                                    os.path.join(FIXTURES, "single-body-drop.pmx"),
                                                    os.path.join(FIXTURES, "single-body-drop.vmd"))

    def test_mode0_body_sitting_on_its_bone_follows_it_exactly(self):
        entry = self.by_body.get("アンカー")
        self.assertIsNotNone(entry, self.report["mode0_follow"])
        # 刚体就坐在宿主骨原点上（偏移平移 = 0）⇒ 位移必须**逐位相等**（是等式，不是上界）。
        self.assertTrue(entry["asserted"], entry)
        self.assertGreater(entry["bone_delta"], 0.3, entry)        # 动画真的在动（0..29 帧实测 0.397995）
        self.assertLessEqual(abs(entry["body_delta"] - entry["bone_delta"]), 1e-6, entry)
        self.assertLessEqual(entry["max_delta_mismatch"], 1e-6, entry)

    def test_mode0_body_with_an_offset_still_follows_the_bone(self):
        """single-body-drop 的「地面」刚体相对宿主骨有偏移（不是等式），但必须跟着动。"""
        self.assertIsNotNone(self.drop_report, self.drop_proc.stdout + self.drop_proc.stderr)
        ground = [entry for entry in self.drop_report["mode0_follow"] if entry["body"] == "地面"]
        self.assertEqual(len(ground), 1, self.drop_report["mode0_follow"])
        entry = ground[0]
        self.assertGreater(entry["bone_delta"], 0.5, entry)        # 宿主骨移动 1.079741
        self.assertGreater(entry["body_delta"], 0.5 * entry["bone_delta"], entry)   # 修复前这里是 0.0
        self.assertLessEqual(entry["max_delta_mismatch"], 0.1, entry)   # 实测 0.050150（偏移的杠杆臂）


class WritebackAndConsumerTest(unittest.TestCase):
    """物理**写**姿态：模式 1/2 的结果落在姿态通道，同一帧就能被求值看到；dump_bones 是消费者。"""

    @classmethod
    def setUpClass(cls):
        cls.probe_proc, cls.probe = eval_probe("chain-writeback", CHAIN, CHAIN_VMD)
        if cls.probe is None:
            raise AssertionError("eval_probe failed:\n%s\n%s" % (cls.probe_proc.stdout, cls.probe_proc.stderr))
        cls.fk_proc, cls.fk = dump_bones("seam-fk", CHAIN, CHAIN_VMD)
        cls.ph_proc, cls.ph = dump_bones("seam-ph", CHAIN, CHAIN_VMD,
                                         extra=["--profile", "stable", "--substeps", str(SUBSTEPS)])
        cls.pair_fk_proc, cls.pair_fk = dump_bones("mode2-fk", os.path.join(FIXTURES, "collision-pair.pmx"),
                                                   os.path.join(FIXTURES, "collision-pair.vmd"))
        cls.pair_ph_proc, cls.pair_ph = dump_bones("mode2-ph", os.path.join(FIXTURES, "collision-pair.pmx"),
                                                   os.path.join(FIXTURES, "collision-pair.vmd"),
                                                   extra=["--profile", "stable", "--substeps", str(SUBSTEPS)])

    def test_physics_writeback_reaches_the_evaluation_in_the_same_frame(self):
        writeback = self.probe["writeback"]
        self.assertEqual(len(writeback), 5, writeback)             # 模式 1 的 5 个链节
        for entry in writeback:
            self.assertEqual(entry["mode"], "physics", entry)
            self.assertLessEqual(entry["max_distance"], 1e-4, entry)   # 实测逐位 0（不是「上一帧」）

    def test_dump_bones_shows_the_physics_pose_for_driven_bones(self):
        self.assertEqual(self.fk_proc.returncode, 0, self.fk_proc.stdout + self.fk_proc.stderr)
        self.assertEqual(self.ph_proc.returncode, 0, self.ph_proc.stdout + self.ph_proc.stderr)
        # 物理真的改了被驱动骨的世界矩阵（链路末端最大）。
        diff = max(abs(a - b) for a, b in zip(self.fk[(FRAMES, "リンク4")], self.ph[(FRAMES, "リンク4")]))
        self.assertGreater(diff, 0.05, diff)

    def test_physics_does_not_move_bones_it_does_not_drive(self):
        # 「全ての親」（无刚体）与「アンカー」（模式 0：骨骼驱动刚体，物理不反向写）必须**逐位相同**。
        for bone in ("全ての親", "アンカー"):
            for frame in (0, FRAMES):
                self.assertEqual(self.fk[(frame, bone)], self.ph[(frame, bone)], (frame, bone))

    def test_mode2_keeps_the_animated_position_and_takes_the_physics_rotation(self):
        """模式 2（物理演算 + 骨骼位置合わせ）：位置留给自己（动画），旋转取物理。"""
        self.assertEqual(self.pair_fk_proc.returncode, 0, self.pair_fk_proc.stdout + self.pair_fk_proc.stderr)
        self.assertEqual(self.pair_ph_proc.returncode, 0, self.pair_ph_proc.stdout + self.pair_ph_proc.stderr)
        bone = "ブロック"
        fk_matrix = self.pair_fk[(FRAMES, bone)]
        ph_matrix = self.pair_ph[(FRAMES, bone)]
        self.assertEqual(translation(fk_matrix), translation(ph_matrix))     # 位置不动（实测差 0.000000）
        rotation_diff = max(abs(a - b) for a, b in zip(fk_matrix[:9], ph_matrix[:9]))
        self.assertGreater(rotation_diff, 1e-4, rotation_diff)              # 旋转来自物理（实测 0.006154）


class NegativeControlTest(unittest.TestCase):
    """反证：这些检查必须**会失败**（plan §11 的教训：验证工具本身也会骗人）。"""

    def test_shifted_comparison_control_fails(self):
        proc, report = eval_probe("shift", CHAIN, CHAIN_VMD, frames=10, extra=["--shift_compare", "1"])
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("[FAIL] repeat(fresh stepper, bit-identical)", proc.stdout)
        self.assertGreater(report["repeat_fresh_stepper"]["differing"], 0, report["repeat_fresh_stepper"])
        self.assertFalse(report["ok"])

    def test_corrupted_rest_control_fails(self):
        proc, report = eval_probe("corrupt", CHAIN, CHAIN_VMD, frames=10, extra=["--corrupt_rest", "1"])
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("[FAIL] rest data unchanged", proc.stdout)
        self.assertEqual(report["rest"]["changed"], 1, report["rest"])
        self.assertEqual(report["rest"]["max_abs_diff"], 1.0, report["rest"])


class RestPoseSkinningAnchorTest(unittest.TestCase):
    """观测锚点：静置姿态下 dump_bones --vertices 必须等于 PMX 原始顶点。

    **已知缺口**：skin_vertices 缺 W·B⁻¹（saba 是 GlobalTransform * InverseInitTransform，
    PMXModel.cpp:289），所以现在不成立。票 07b 拿到授权修 src/eval 的 skin() 与 test_04 那两条
    错的期望值；本票只测数字、不修实现（两人改同一处必然冲突）。缺口在时本用例 skip 并打印数字，
    07b 合进来之后它会自动生效（同一份断言立刻变绿）。
    """

    def _max_error(self, name):
        model = os.path.join(FIXTURES, name + ".pmx")
        vertices_path = os.path.join(TMP, "t11-%s-rest-vertices.jsonl" % name)
        if os.path.exists(vertices_path):
            os.remove(vertices_path)
        proc = run_mmdm("dump_bones", "--model", model, "--start", "0", "--end", "0",
                        "--output", os.path.join(TMP, "t11-%s-rest.jsonl" % name),
                        "--vertices", vertices_path)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(vertices_path, "r", encoding="utf-8") as handle:
            skinned = json.loads(handle.readline())["v"]
        original = pmx_vertex_positions(model)
        self.assertEqual(len(original), len(skinned))
        return max(math.dist(original[i], skinned[i]) for i in range(len(original)))

    def test_rest_pose_skinning_matches_the_pmx_original_vertices(self):
        worst = self._max_error("chain-hang")
        print("[INFO] rest-pose skinning vs PMX original vertices (chain-hang): max error = %.6f" % worst)
        if worst > 1e-4:
            self.skipTest("known gap (ticket 07b): skin_vertices lacks W*B^-1; measured max error %.6f "
                          "on chain-hang.pmx -- this assertion starts enforcing itself as soon as 07b lands"
                          % worst)
        self.assertLessEqual(worst, 1e-4)

    def test_the_gap_is_not_a_single_vertex_artifact(self):
        """至少量两个样机：缺口是结构的（每根骨的静置世界矩阵都不是单位阵），不是某一个顶点的怪值。"""
        worst = self._max_error("collision-pair")
        print("[INFO] rest-pose skinning vs PMX original vertices (collision-pair): max error = %.6f" % worst)
        if worst > 1e-4:
            self.skipTest("known gap (ticket 07b): measured max error %.6f on collision-pair.pmx" % worst)
        self.assertLessEqual(worst, 1e-4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
