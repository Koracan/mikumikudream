#!/usr/bin/env python3
"""票 03（B 段：VMD 读 + 动作进场景 + 畸变输入）的 CLI 缝测试（plan §7：只经 subprocess 跑 mmdm）。

真值样本（只读）：
  .dsh/ground/tok.vmd              —— 只命中 hutao 的一部分骨（上一会话的 recon 写的是 108 骨）
  .dsh/ground/tok-baked-hutao.vmd  —— 239 骨逐帧稠密、123280 个骨骼帧键
  .dsh/ground/hutao/hutao.pmx      —— 250 骨的模型（用来做「轨道是否作用于本实例」的判定）
畸变输入一律写到 build/ 下（不进仓库）。VMD 的定长布局（用于造畸变样本）：
  头 30 字节签名 + 20 字节 CP932 模型名；骨键数 int32 在偏移 50；骨键 111 字节（名字 15 字节在前）。

畸变策略（票 03 的实现决定，写在这里免得读代码才明白）：
  文件级损坏（截断、段计数放不下、签名错、整段名字全坏）→ 非零退出 + [FAIL]；
  个别坏记录（tok.vmd 的 2028 个骨键里就有 4 个非法 CP932 名字）→ [WARN] + 保留轨道，
  因为 MMD 自己也读这种文件，拒绝它就等于读不了真实资产。
"""
import json
import os
import struct
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD_DIR = os.path.join(ROOT, "build")
SAMPLES = "D:/Koracan/source/cpp/mikumikudream/.dsh/ground"
HUTAO = SAMPLES + "/hutao/hutao.pmx"
TOK = SAMPLES + "/tok.vmd"
TOK_BAKED = SAMPLES + "/tok-baked-hutao.vmd"
DEFAULT_CURVE = [20, 20, 107, 107]
VMD_HEADER = 50
BONE_KEYFRAME_STRIDE = 111


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)))


def inspect_json(model, motion):
    process = run_mmdm("inspect", "--model", model, "--motion", motion, "--format", "json")
    if process.returncode != 0:
        raise AssertionError("inspect 失败 (%s): %s" % (motion, process.stderr))
    return json.loads(process.stdout)


def write_temp(name, data):
    os.makedirs(BUILD_DIR, exist_ok=True)
    path = os.path.join(BUILD_DIR, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


class BakedHutaoMotionTest(unittest.TestCase):
    """tok-baked-hutao.vmd：已知事实是 239 骨逐帧稠密、123280 个骨骼帧键。"""

    @classmethod
    def setUpClass(cls):
        for path in (HUTAO, TOK_BAKED):
            if not os.path.isfile(path):
                raise AssertionError("真值样本缺失: %s" % path)
        cls.document = inspect_json(HUTAO, TOK_BAKED)
        cls.motion = cls.document["models"][0]["motion"]
        cls.bones = cls.document["models"][0]["bones"]

    def test_bone_track_and_keyframe_counts_match_known_facts(self):
        self.assertEqual(self.motion["bone_track_count"], 239)
        self.assertEqual(self.motion["bone_keyframe_count"], 123280)
        self.assertEqual(self.motion["camera_keyframe_count"], 0)
        self.assertEqual(self.motion["preferred_fps"], 30.0)
        self.assertEqual(self.motion["max_frame"], 518)
        self.assertEqual(self.document["timeline"], {"fps": 30, "start": 0, "end": 518, "frames": 519})

    def test_every_track_is_dense_over_the_whole_frame_range(self):
        # 样本是烘焙产物：每个骨每帧一个键（239 × 519 = 124041，但实际总键数是 123280 —— 有轨道缺帧，
        # 实测最短的一条是「下半身」484 个键），所以断言的是「基本上是逐帧稠密」而不是逐轨 519。
        dense = 0
        total = 0
        for track in self.motion["bone_tracks"]:
            self.assertGreater(track["keyframe_count"], 0, track["bone_name"])
            self.assertLessEqual(track["last_frame"] - track["first_frame"] + 1, 519, track["bone_name"])
            self.assertGreaterEqual(track["first_frame"], 0)
            self.assertLessEqual(track["last_frame"], 518)
            self.assertEqual(len(track["keyframes"]), track["keyframe_count"], track["bone_name"])
            for previous, keyframe in zip(track["keyframes"], track["keyframes"][1:]):
                self.assertLess(previous["frame"], keyframe["frame"], track["bone_name"])
            dense += 1 if track["keyframe_count"] == 519 else 0
            total += track["keyframe_count"]
        self.assertEqual(total, 123280)
        # 「逐帧稠密」在整份文件的意义上成立：平均每条轨道 515.8 个键（满值是 519），实测 155/239 条正好 519 键。
        self.assertGreater(float(total) / len(self.motion["bone_tracks"]), 500.0)
        self.assertEqual(dense, 155)

    def test_all_tracks_target_bones_this_model_has(self):
        names = {bone["name"] for bone in self.bones}
        for track in self.motion["bone_tracks"]:
            self.assertIn(track["bone_name"], names)
        codes = [warning["code"] for warning in self.document["warnings"]]
        self.assertNotIn("vmd.bone_tracks_not_in_model", codes)

    def test_ik_toggles_are_read_and_attributed(self):
        names = {bone["name"] for bone in self.bones}
        self.assertEqual(self.motion["ik_track_count"], 4)
        self.assertGreater(self.motion["ik_track_count"], 0)
        for track in self.motion["ik_tracks"]:
            self.assertIn(track["bone_name"], names)
            self.assertGreater(track["keyframe_count"], 0)
            for keyframe in track["keyframes"]:
                self.assertIsInstance(keyframe["enabled"], bool)
                self.assertGreaterEqual(keyframe["frame"], 0)

    def test_interpolation_is_kept_as_four_bezier_parameter_sets(self):
        # VMD 的插值必须原样保留（4 组 8 位量化参数），不能在读入时采样成线性。
        curves = 0
        non_default = 0
        for track in self.motion["bone_tracks"]:
            for keyframe in track["keyframes"]:
                for name in ("x", "y", "z", "rotation"):
                    curve = keyframe["interpolation"][name]
                    self.assertEqual(len(curve), 4)
                    for value in curve:
                        self.assertTrue(0 <= value <= 255, curve)
                    curves += 1
                    non_default += 1 if curve != DEFAULT_CURVE else 0
        self.assertGreater(curves, 0)
        self.assertGreater(non_default, 0, "样本里应当有非默认（真实贝塞尔）曲线")

    def test_physics_flag_limitation_is_reported_not_hidden(self):
        # nanoem 的 VMD 解析跳过插值块的第 16..63 字节，MMD 的「物理演算後」位就在里面。
        # 我们不允许假装有数据：必须发一条写明后果的 warning，且键上仍是 true。
        codes = [warning["code"] for warning in self.document["warnings"]]
        self.assertEqual(codes.count("vmd.physics_flag_not_exposed"), 1)
        warning = [w for w in self.document["warnings"] if w["code"] == "vmd.physics_flag_not_exposed"][0]
        self.assertIn("63", warning["message"])
        self.assertIn("true", warning["message"])
        for track in self.motion["bone_tracks"]:
            for keyframe in track["keyframes"]:
                self.assertTrue(keyframe["physics_simulation_enabled"])


class TokMotionTest(unittest.TestCase):
    """tok.vmd：轨道的骨名只有一部分能在 hutao 里找到，命中数与 recon 的结论一致（108）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(TOK):
            raise AssertionError("真值样本缺失: %s" % TOK)
        cls.document = inspect_json(HUTAO, TOK)
        cls.motion = cls.document["models"][0]["motion"]
        cls.bones = cls.document["models"][0]["bones"]

    def test_tracks_are_kept_by_name_even_when_the_model_lacks_them(self):
        names = {bone["name"] for bone in self.bones}
        matched = [t for t in self.motion["bone_tracks"] if t["bone_name"] in names]
        self.assertEqual(len(matched), 108, "recon 的结论是 tok.vmd 命中 hutao 的 108 骨")
        self.assertEqual(self.motion["bone_track_count"], 366)
        self.assertEqual(self.motion["bone_keyframe_count"], 2028)

    def test_unmatched_tracks_and_target_model_mismatch_are_warned(self):
        codes = {warning["code"] for warning in self.document["warnings"]}
        self.assertIn("vmd.bone_tracks_not_in_model", codes)
        self.assertIn("vmd.target_model_name_mismatch", codes)
        self.assertEqual(self.motion["target_model_name"], "Yelan")

    def test_keyframes_are_attributed_to_the_right_track(self):
        by_name = {track["bone_name"]: track for track in self.motion["bone_tracks"]}
        self.assertIn("操作中心", by_name)
        self.assertEqual(by_name["操作中心"]["keyframe_count"], 1)
        self.assertEqual(by_name["操作中心"]["first_frame"], 0)
        # 所有轨道都要有至少一个键，且名字非空
        for track in self.motion["bone_tracks"]:
            self.assertTrue(track["bone_name"])
            self.assertGreater(track["keyframe_count"], 0)


class MalformedMotionTest(unittest.TestCase):
    """畸变 VMD（截断 / 键数与字节数不符 / 骨名非法字节）→ 非零退出码、不崩溃、[FAIL] 说明原因。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(TOK_BAKED):
            raise AssertionError("真值样本缺失: %s" % TOK_BAKED)
        with open(TOK_BAKED, "rb") as handle:
            cls.raw = handle.read()

    def assert_rejected(self, path, expect_text=None):
        process = run_mmdm("inspect", "--model", HUTAO, "--motion", path, "--format", "json")
        self.assertNotEqual(process.returncode, 0, "畸变输入必须非零退出: %s" % path)
        self.assertTrue(0 < process.returncode < 0xC0000000, "非正常退出码 %d（崩溃？）" % process.returncode)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)
        if expect_text is not None:
            self.assertIn(expect_text, process.stderr + process.stdout)
        return process

    def test_truncated_to_the_first_half_is_rejected(self):
        self.assert_rejected(write_temp("t03-trunc-half.vmd", self.raw[: len(self.raw) // 2]))

    def test_header_only_is_rejected(self):
        self.assert_rejected(write_temp("t03-vmd-header-only.vmd", self.raw[:VMD_HEADER]))

    def test_empty_is_rejected(self):
        self.assert_rejected(write_temp("t03-vmd-empty.vmd", b""))

    def test_bone_keyframe_count_larger_than_the_file_is_rejected(self):
        # 「键数与字节数不符」：把骨键数改大 10，文件里没有那么多字节。
        broken = bytearray(self.raw)
        struct.pack_into("<i", broken, VMD_HEADER, struct.unpack_from("<i", self.raw, VMD_HEADER)[0] + 10)
        self.assert_rejected(write_temp("t03-vmd-count-plus.vmd", bytes(broken)), expect_text="keyframe")

    def test_bone_keyframe_count_smaller_than_the_file_is_rejected(self):
        broken = bytearray(self.raw)
        struct.pack_into("<i", broken, VMD_HEADER, 3)
        self.assert_rejected(write_temp("t03-vmd-count-minus.vmd", bytes(broken)))

    def test_illegal_cp932_bytes_in_every_bone_name_are_rejected(self):
        # 名字字段全是非法 CP932（0x81 后面跟不能作尾字节的 0x20）→ 文件级损坏，必须拒绝。
        broken = bytearray(self.raw)
        count = struct.unpack_from("<i", self.raw, VMD_HEADER)[0]
        for i in range(count):
            at = VMD_HEADER + 4 + i * BONE_KEYFRAME_STRIDE
            broken[at] = 0x81
            broken[at + 1] = 0x20
        self.assert_rejected(write_temp("t03-vmd-all-bad-names.vmd", bytes(broken)), expect_text="CP932")

    def test_a_few_illegal_cp932_bone_names_warn_but_do_not_reject_the_file(self):
        # 真实资产里就有这种记录：tok.vmd 的 2028 个骨键里有 4 个名字字段不是合法 CP932，MMD 照样读它。
        # 所以「个别坏记录」必须是警告而不是整文件失败（否则我们的读取器读不了真实资产）。
        # 注意：不能靠「解码后含 U+FFFD」判断 —— nanoem 的 MultiByteToWideChar 会把它悄悄变成 '・' 或私用区字符。
        broken = bytearray(self.raw)
        broken[VMD_HEADER + 4] = 0x81
        broken[VMD_HEADER + 5] = 0x20
        path = write_temp("t03-vmd-one-bad-name.vmd", bytes(broken))
        process = run_mmdm("inspect", "--model", HUTAO, "--motion", path, "--format", "json")
        self.assertEqual(process.returncode, 0, process.stderr)
        document = json.loads(process.stdout)
        codes = [warning["code"] for warning in document["warnings"]]
        self.assertIn("vmd.bone_name_not_cp932", codes)
        # 坏记录的那条轨道仍然在（不丢数据），只是匹配不到任何骨：被改坏名字的那个键另起一条新轨道，
        # 所以轨道数是 239 + 1（原先那条轨道少一个键）。
        self.assertEqual(document["models"][0]["motion"]["bone_track_count"], 240)

    def test_tok_vmd_reports_its_own_bad_name_fields(self):
        # 真值样本 tok.vmd 自带 4 个非法名字字段：必须警告，且文件照常读（帧范围与键数已知）。
        document = inspect_json(HUTAO, TOK)
        codes = [warning["code"] for warning in document["warnings"]]
        self.assertIn("vmd.bone_name_not_cp932", codes)
        self.assertEqual(document["models"][0]["motion"]["bone_keyframe_count"], 2028)

    def test_bad_signature_is_rejected(self):
        broken = bytearray(self.raw)
        broken[2] = ord("X")
        self.assert_rejected(write_temp("t03-vmd-bad-signature.vmd", bytes(broken)), expect_text="Vocaloid Motion Data")

    def test_model_without_motion_still_works(self):
        # 反过来：不给 --motion 时不能受这些检查影响。
        process = run_mmdm("inspect", "--model", HUTAO)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("motion: none", process.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
