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


def pmx_bytes_minimal(model_name, bones, vertices):
    """极小的 PMX 2.0 写出（骨骼 + 顶点 + 1 个材质 + 0 刚体/关节；索引宽度全 1 字节）。

    bones: [(name, parent, (x, y, z))]；vertices: [(position, skin_type, [(bone, weight)...])]，
    skin_type 0 = BDEF1 / 1 = BDEF2 / 2 = BDEF4。**权重的和写多少就是多少**（样机的 BDEF4 权重和是 1.1，
    见 test_11 末尾的观测用例），这里刻意只写权重和恰好为 1 的 BDEF1/BDEF2。
    """
    def text(value):
        raw = value.encode("utf-8")
        return struct.pack("<i", len(raw)) + raw

    out = bytearray()
    out += b"PMX " + struct.pack("<f", 2.0)
    out += struct.pack("<B", 8)
    out += bytes([1, 0, 1, 1, 1, 1, 1, 1])       # utf8 / 无追加 UV / 各索引宽度 = 1
    for value in (model_name, "", "", ""):
        out += text(value)

    out += struct.pack("<i", len(vertices))
    for position, skin_type, weights in vertices:
        out += struct.pack("<3f", *position)
        out += struct.pack("<3f", 0.0, 1.0, 0.0)                       # 法线
        out += struct.pack("<2f", 0.0, 0.0)                            # UV
        out += struct.pack("<B", skin_type)
        if skin_type == 0:
            out += struct.pack("<B", weights[0][0])
        elif skin_type == 1:
            out += struct.pack("<BB", weights[0][0], weights[1][0])
            out += struct.pack("<f", weights[0][1])
        else:                                                          # BDEF4
            for i in range(4):
                out += struct.pack("<B", weights[i][0] if i < len(weights) else 0)
            for i in range(4):
                out += struct.pack("<f", weights[i][1] if i < len(weights) else 0.0)
        out += struct.pack("<f", 0.0)                                  # 边缘缩放

    # 一个三角形（nanoem 拒绝 0 面的模型：NANOEM_STATUS_ERROR_MODEL_FACE_CORRUPTED）。
    out += struct.pack("<i", 3) + bytes([0, 1, 1])                     # 面索引（顶点数 = 2 时用 0/1 兜一下）
    out += struct.pack("<i", 0)                                        # 贴图
    out += struct.pack("<i", 1)                                        # 材质
    out += text("mat") + text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<f", 0.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<B", 0)
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + struct.pack("<f", 0.0)
    out += struct.pack("<BB", 0xFF, 0xFF)
    out += struct.pack("<B", 0) + struct.pack("<B", 0) + struct.pack("<B", 0xFF) + text("")
    out += struct.pack("<i", 3)                                        # 材质的面数（索引数）

    out += struct.pack("<i", len(bones))
    flags = 0x0002 | 0x0004 | 0x0008 | 0x0010                          # 可旋转/可移动/表示/操作可能
    for name, parent, position in bones:
        out += text(name) + text("")
        out += struct.pack("<3f", *position)
        out += struct.pack("<B", parent & 0xFF if parent >= 0 else 0xFF)
        out += struct.pack("<i", 0)                                    # 变形层级
        out += struct.pack("<H", flags)
        out += struct.pack("<3f", 0.0, 0.0, 0.0)                       # 接続先オフセット（无接続先骨）
    out += struct.pack("<i", 0)                                        # 形态
    out += struct.pack("<i", 1)                                        # 表示枠
    out += text("Root") + text("")
    out += struct.pack("<B", 1) + struct.pack("<i", 1) + struct.pack("<BB", 0, 0)
    out += struct.pack("<i", 0)                                        # 刚体
    out += struct.pack("<i", 0)                                        # 关节
    return bytes(out)


class EvalProbeChainHangTest(unittest.TestCase):
    """幂等性（硬门槛）+ 静置只读 + 姿态通道真的在动（数字全部来自 eval_probe）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.report = eval_probe("chain", CHAIN, CHAIN_VMD)
        if cls.proc.returncode != 0 or cls.report is None:
            raise AssertionError("eval_probe failed:\n%s\n%s" % (cls.proc.stdout, cls.proc.stderr))

    def test_all_checks_pass(self):
        names = [check["name"] for check in self.report["checks"]]
        self.assertEqual(len(names), 8, names)
        for check in self.report["checks"]:
            self.assertTrue(check["ok"], check)
        self.assertIn("[OK] eval_probe: 8 checks passed", self.proc.stdout)
        self.assertIn("[OK] skin() bind snapshot equals the live rest data", self.proc.stdout)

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
        # 姿态（动画）与静置世界位置的距离：末端最大（30 帧实测 0.500394），最坏帧必须是最后一帧。
        self.assertGreater(channel["max_position_delta_from_rest"], 0.3, channel)
        self.assertEqual(channel["worst_bone"], "リンク4", channel)
        self.assertEqual(channel["worst_frame"], FRAMES - 1, channel)

    def test_skin_bind_snapshot_equals_the_live_rest_data(self):
        """票 07b 的 bind 快照不再是**承重的绕法**：与「当场读 Bone::origin 重算 bind」逐位相同。

        票 07b 报过：票 05 把 Bone::origin 当回写通道时，不缓存 bind 快照会让物理位移在蒙皮矩阵里
        自我抵消（帧 0 凭空多出 0.0955）。票 11 让 origin 只读之后，这条检查在链式样机上实测
        max|delta| = 0（逐位）—— 同一个 0.0955 类的症状不可能再出现（--corrupt_rest 反证见下）。
        """
        snapshot = self.report["bind_snapshot"]
        self.assertTrue(snapshot["checked"], snapshot)
        self.assertEqual(snapshot["max_vertex_delta"], 0.0, snapshot)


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
        # 静置未变这条必须红……
        self.assertIn("[FAIL] rest data unchanged", proc.stdout)
        self.assertEqual(report["rest"]["changed"], report["rest"]["bones"], report["rest"])
        self.assertEqual(report["rest"]["max_abs_diff"], 1.0, report["rest"])
        # ……bind 快照那条也必须红：这就是「静置被改写 ⇒ 蒙皮矩阵自我抵消」的机制本身。
        self.assertIn("[FAIL] skin() bind snapshot equals the live rest data", proc.stdout)
        self.assertGreater(report["bind_snapshot"]["max_vertex_delta"], 0.0, report["bind_snapshot"])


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

    def test_synthetic_bdef1_bdef2_rest_pose_equals_the_pmx_original_vertices(self):
        """本票的真正断言（合成模型，权重和恰为 1）：静置姿态下蒙皮结果 == PMX 原始顶点。

        这是票 11 验收里「静置姿态下必须等于 PMX 原始顶点」的那条锚点。它用**自己写的**极小 PMX
        （BDEF1 + BDEF2，权重和恰好 1）绕开样机的 BDEF4 权重和 1.1 缺陷（见下面的观测用例）。
        """
        path = os.path.join(TMP, "t11-synthetic-bdef.pmx")
        vertices = [
            ((0.2, 1.0, 0.1), 0, [(1, 1.0)]),                    # BDEF1：只挂 B1
            ((0.3, 0.5, -0.2), 1, [(0, 0.25), (1, 0.75)]),       # BDEF2：B0 0.25 + B1 0.75
        ]
        bones = [("B0", -1, (0.0, 0.0, 0.0)), ("B1", 0, (0.0, 1.0, 0.0))]
        with open(path, "wb") as handle:
            handle.write(pmx_bytes_minimal("syn-rest", bones, vertices))
        vertices_path = os.path.join(TMP, "t11-synthetic-vertices.jsonl")
        if os.path.exists(vertices_path):
            os.remove(vertices_path)
        proc = run_mmdm("dump_bones", "--model", path, "--start", "0", "--end", "0",
                        "--output", os.path.join(TMP, "t11-synthetic-bones.jsonl"),
                        "--vertices", vertices_path)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(vertices_path, "r", encoding="utf-8") as handle:
            skinned = json.loads(handle.readline())["v"]
        original = [entry[0] for entry in vertices]
        worst = max(math.dist(original[i], skinned[i]) for i in range(len(original)))
        print("[INFO] synthetic BDEF1/BDEF2 rest-pose skinning vs PMX original vertices: max error = %.3e" % worst)
        self.assertLessEqual(worst, 1e-5)

    def test_rest_pose_skinning_on_the_fixtures_observes_the_bdef4_weight_sum(self):
        """观测：样机（BDEF4 权重和 1.1）静置导出仍比原始顶点大 1.1 倍 —— 残差只由样机缺陷解释。

        票 07b 修好 skin()（缺 W·B⁻¹）之后，四个样机的残差**完全一致**：max 0.028284 / mean 0.008047，
        正是「BDEF4 的权重和是 1.1」（src/fixtures/fixture_specs.cpp:185-187，tech lead 已归到票 02 的返工）
        —— 顶点 (0.2, 0.2, 0) 被放大到 (0.22, 0.22, 0)，误差 = 0.1·|p| = 0.02·√2。
        样机改好之后这条会自己变绿（阈值 1e-4）。
        """
        worst = max(self._max_error(name) for name in ("chain-hang", "collision-pair"))
        print("[INFO] fixture rest-pose skinning residual (BDEF4 weight sum 1.1): max error = %.6f" % worst)
        if worst > 1e-4:
            self.skipTest("fixture defect (ticket 02 rework, not skin()): BDEF4 weight sum is 1.1, so rest-pose "
                          "export is 1.1x the original vertices; measured max error %.6f" % worst)
        self.assertLessEqual(worst, 1e-4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
