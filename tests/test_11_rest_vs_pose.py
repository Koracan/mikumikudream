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

    for _ in range(4):
        off = skip_text(off)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    positions = []
    for _ in range(vertex_count):
        positions.append(struct.unpack_from("<3f", data, off))
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type == 2:
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4
    return positions


def pmx_bytes_minimal(model_name, bones, vertices):
    def text(value):
        raw = value.encode("utf-8")
        return struct.pack("<i", len(raw)) + raw

    out = bytearray()
    out += b"PMX " + struct.pack("<f", 2.0)
    out += struct.pack("<B", 8)
    out += bytes([1, 0, 1, 1, 1, 1, 1, 1])
    for value in (model_name, "", "", ""):
        out += text(value)

    out += struct.pack("<i", len(vertices))
    for position, skin_type, weights in vertices:
        out += struct.pack("<3f", *position)
        out += struct.pack("<3f", 0.0, 1.0, 0.0)
        out += struct.pack("<2f", 0.0, 0.0)
        out += struct.pack("<B", skin_type)
        if skin_type == 0:
            out += struct.pack("<B", weights[0][0])
        elif skin_type == 1:
            out += struct.pack("<BB", weights[0][0], weights[1][0])
            out += struct.pack("<f", weights[0][1])
        else:
            for i in range(4):
                out += struct.pack("<B", weights[i][0] if i < len(weights) else 0)
            for i in range(4):
                out += struct.pack("<f", weights[i][1] if i < len(weights) else 0.0)
        out += struct.pack("<f", 0.0)

    out += struct.pack("<i", 3) + bytes([0, 1, 1])
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 1)
    out += text("mat") + text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<f", 0.0)
    out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<B", 0)
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + struct.pack("<f", 0.0)
    out += struct.pack("<BB", 0xFF, 0xFF)
    out += struct.pack("<B", 0) + struct.pack("<B", 0) + struct.pack("<B", 0xFF) + text("")
    out += struct.pack("<i", 3)

    out += struct.pack("<i", len(bones))
    flags = 0x0002 | 0x0004 | 0x0008 | 0x0010
    for name, parent, position in bones:
        out += text(name) + text("")
        out += struct.pack("<3f", *position)
        out += struct.pack("<B", parent & 0xFF if parent >= 0 else 0xFF)
        out += struct.pack("<i", 0)
        out += struct.pack("<H", flags)
        out += struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 1)
    out += text("Root") + text("")
    out += struct.pack("<B", 1) + struct.pack("<i", 1) + struct.pack("<BB", 0, 0)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 0)
    return bytes(out)


class EvalProbeChainHangTest(unittest.TestCase):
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
        fresh = self.report["repeat_fresh_stepper"]
        self.assertEqual(fresh["samples"], (FRAMES) * 7)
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
        # 重锚（默认预滚打开）：这条的正题是"姿态通道每一帧都发布、而且确实离开了静置"，两个数
        # （0.3 的下界没动）。动的是"哪根骨离静置最远、在哪一帧"这两个观测值：
        #   * 重锚（预滚默认落地）：预滚开着时这条链在可见范围开始之前已经沉下来（混合 20 + 保持 200 步），
        #     下来的姿态与旧语义（世界建在起始帧姿态、零速度）不同，离静置最远的因此从 リンク4 变成
        #     リンク3；实测 max_position_delta_from_rest = 0.714972232、worst_frame = 29。
        #   * 重锚（隐式地面）：世界现在有一个 y=0 的静态平面，而这条链垂到 y≈0.44 —— 最低那一节被地面
        #     托住，于是"离静置最远"回到**最低的那一节** リンク4，时刻从最后一帧挪到第 24 帧（它先被
        #     地面顶住、再摆回去）。实测 max_position_delta_from_rest = 0.652913451（下界 0.3，余量
        #     2.2 倍）、worst_frame = 24。
        # 这是观测值的重测，不是把判据放宽 —— 若链的物理或样机变了，这两个数要重标定。
        channel = self.report["pose_channel"]
        self.assertTrue(channel["published_every_frame"], channel)
        self.assertGreater(channel["max_position_delta_from_rest"], 0.3, channel)
        self.assertEqual(channel["worst_bone"], "リンク4",
                         "under the defaults (preroll 20 + 200, implicit ground at y=0) the bone farthest "
                         "from rest (the lowest link is held up by the ground); with preroll off "
                         "it is リンク3: %r" % (channel,))
        self.assertEqual(channel["worst_frame"], 24, channel)

    def test_skin_bind_snapshot_equals_the_live_rest_data(self):
        snapshot = self.report["bind_snapshot"]
        self.assertTrue(snapshot["checked"], snapshot)
        self.assertEqual(snapshot["max_vertex_delta"], 0.0, snapshot)


class Mode0FollowTest(unittest.TestCase):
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
        self.assertTrue(entry["asserted"], entry)
        self.assertGreater(entry["bone_delta"], 0.3, entry)
        self.assertLessEqual(abs(entry["body_delta"] - entry["bone_delta"]), 1e-6, entry)
        self.assertLessEqual(entry["max_delta_mismatch"], 1e-6, entry)

    def test_mode0_body_with_an_offset_still_follows_the_bone(self):
        self.assertIsNotNone(self.drop_report, self.drop_proc.stdout + self.drop_proc.stderr)
        ground = [entry for entry in self.drop_report["mode0_follow"] if entry["body"] == "地面"]
        self.assertEqual(len(ground), 1, self.drop_report["mode0_follow"])
        entry = ground[0]
        self.assertGreater(entry["bone_delta"], 0.5, entry)
        self.assertGreater(entry["body_delta"], 0.5 * entry["bone_delta"], entry)
        self.assertLessEqual(entry["max_delta_mismatch"], 0.1, entry)


class WritebackAndConsumerTest(unittest.TestCase):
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
        self.assertEqual(len(writeback), 5, writeback)
        for entry in writeback:
            self.assertEqual(entry["mode"], "physics", entry)
            self.assertLessEqual(entry["max_distance"], 1e-4, entry)

    def test_dump_bones_shows_the_physics_pose_for_driven_bones(self):
        self.assertEqual(self.fk_proc.returncode, 0, self.fk_proc.stdout + self.fk_proc.stderr)
        self.assertEqual(self.ph_proc.returncode, 0, self.ph_proc.stdout + self.ph_proc.stderr)
        diff = max(abs(a - b) for a, b in zip(self.fk[(FRAMES, "リンク4")], self.ph[(FRAMES, "リンク4")]))
        self.assertGreater(diff, 0.05, diff)

    def test_physics_does_not_move_bones_it_does_not_drive(self):
        for bone in ("全ての親", "アンカー"):
            for frame in (0, FRAMES):
                self.assertEqual(self.fk[(frame, bone)], self.ph[(frame, bone)], (frame, bone))

    def test_mode2_keeps_the_animated_position_and_takes_the_physics_rotation(self):
        self.assertEqual(self.pair_fk_proc.returncode, 0, self.pair_fk_proc.stdout + self.pair_fk_proc.stderr)
        self.assertEqual(self.pair_ph_proc.returncode, 0, self.pair_ph_proc.stdout + self.pair_ph_proc.stderr)
        bone = "ブロック"
        fk_matrix = self.pair_fk[(FRAMES, bone)]
        ph_matrix = self.pair_ph[(FRAMES, bone)]
        self.assertEqual(translation(fk_matrix), translation(ph_matrix))
        rotation_diff = max(abs(a - b) for a, b in zip(fk_matrix[:9], ph_matrix[:9]))
        self.assertGreater(rotation_diff, 1e-4, rotation_diff)


class NegativeControlTest(unittest.TestCase):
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
        self.assertEqual(report["rest"]["changed"], report["rest"]["bones"], report["rest"])
        self.assertEqual(report["rest"]["max_abs_diff"], 1.0, report["rest"])
        self.assertIn("[FAIL] skin() bind snapshot equals the live rest data", proc.stdout)
        self.assertGreater(report["bind_snapshot"]["max_vertex_delta"], 0.0, report["bind_snapshot"])


class RestPoseSkinningAnchorTest(unittest.TestCase):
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
        path = os.path.join(TMP, "t11-synthetic-bdef.pmx")
        vertices = [
            ((0.2, 1.0, 0.1), 0, [(1, 1.0)]),
            ((0.3, 0.5, -0.2), 1, [(0, 0.25), (1, 0.75)]),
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

    def test_rest_pose_skinning_on_the_fixtures_matches_the_asset_vertices(self):
        worst = max(self._max_error(name) for name in ("chain-hang", "collision-pair"))
        print("[INFO] fixture rest-pose skinning residual (BDEF4 weight sum = 1): max error = %.6e" % worst)
        self.assertLessEqual(worst, 1e-5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
