#!/usr/bin/env python3
"""票 02 的 CLI 缝测试：测试样机生成器（plan §7 —— 只通过 subprocess 跑 mmdm）。

覆盖：生成的样机存在且非空、魔数正确、生成器内置的**独立字节校验器**全绿、
畸变样本按预期被拒、两次生成逐位相同（确定性）、以及「落进仓库的 assets/fixtures 与
当前代码生成出来的字节完全一致」。

跑法：<python> tests/run_all.py（或 cmd /c tools\test.bat）。
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t02_fixtures_tests")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")

FIXTURES = [
    "single-body-drop",
    "single-joint-pendulum",
    "chain-hang",
    "single-leg-ik",
    "append-chain",
    "collision-pair",
    "pmx21-soft-body",
]
MALFORMED = [
    "truncated-bone.pmx",
    "bad-bone-ref.pmx",
    "width-mismatch.pmx",
    "old-soft-body-width-bug.pmx",
    "bad-vmd-counts.vmd",
]


def run_generate(out_dir):
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = subprocess.run(
        [MMDM, "generate_fixtures", "--output-dir", out_dir],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_vmd_tracks(path):
    """按字节解析 VMD 的各段（独立于 C++ 校验器的最小实现，用于逐字段断言相机轨与 IK 键）。

    骨骼键 111 字节 / 形态键 23 字节 / 相机键 61 字节 / IK 条目 21 字节。
    """
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", path
    off = 50
    for size in (111, 23):  # 骨骼键、形态键
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4 + count * size
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append({
            "frame": int.from_bytes(data[off:off + 4], "little"),
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "position": struct.unpack_from("<3f", data, off + 8),
            "rotation": struct.unpack_from("<3f", data, off + 20),
            "interp": bytes(data[off + 32:off + 56]),
            "fov": int.from_bytes(data[off + 56:off + 60], "little", signed=True),
        })
        off += 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    off += 4  # 自阴影段（本工具不产生）
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = int.from_bytes(data[off:off + 4], "little")
        visible = data[off + 4] != 0
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += 9
        enables = []
        for _ in range(entries):
            name = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, data[off + 20] != 0))
            off += 21
        ik_keys.append({"frame": frame, "visible": visible, "enables": enables})
    return cameras, ik_keys, off, len(data)


class FixtureGenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_a = os.path.join(WORK, "a")
        cls.out_b = os.path.join(WORK, "b")
        cls.rc_a, cls.log_a = run_generate(cls.out_a)
        cls.rc_b, cls.log_b = run_generate(cls.out_b)

    def test_operator_exits_zero_and_verifier_is_green(self):
        self.assertEqual(self.rc_a, 0, "generate_fixtures 退出码不为 0:\n" + self.log_a)
        self.assertNotIn("[FAIL]", self.log_a, "生成器自校验报了失败:\n" + self.log_a)
        ok_lines = [line for line in self.log_a.splitlines() if line.startswith("[OK]")]
        self.assertGreaterEqual(len(ok_lines), 15, "自校验的 [OK] 行太少")

    def test_every_fixture_exists_and_is_nonempty(self):
        expected = []
        for name in FIXTURES:
            expected.append(name + ".pmx")
            expected.append(name + ".vmd")
        expected.append("collision-pair.b.pmx")
        expected.extend(["manifest.json", "README.md"])
        expected.extend(os.path.join("malformed", name) for name in MALFORMED)
        for rel in expected:
            path = os.path.join(self.out_a, rel)
            self.assertTrue(os.path.isfile(path), "缺少产物: " + rel)
            self.assertGreater(os.path.getsize(path), 0, "产物为空: " + rel)

    def test_magic_numbers(self):
        for name in FIXTURES:
            pmx = read_bytes(os.path.join(self.out_a, name + ".pmx"))
            self.assertEqual(pmx[:4], b"PMX ", name + ".pmx 魔数不对")
            version = int.from_bytes(pmx[4:8], "little")
            self.assertIn(version, (0x40000000, 0x40066666), name + ".pmx 版本不是 2.0/2.1")
            vmd = read_bytes(os.path.join(self.out_a, name + ".vmd"))
            self.assertEqual(vmd[:20], b"Vocaloid Motion Data", name + ".vmd 签名不对")
            self.assertEqual(vmd[20:25], b" 0002", name + ".vmd 不是 0002")

    def test_independent_byte_verifier_accepts_every_fixture(self):
        for name in FIXTURES:
            self.assertIn("[OK] fixtures/" + name + ".pmx", self.log_a, name + ".pmx 没有被独立校验器验过")
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd 没有被独立校验器验过")
        self.assertIn("[OK] fixtures/collision-pair.b.pmx", self.log_a)

    def test_malformed_samples_are_rejected_with_a_reason(self):
        for name in MALFORMED:
            marker = "[OK] malformed/" + name + " rejected as expected:"
            line = next((l for l in self.log_a.splitlines() if l.startswith(marker)), None)
            self.assertIsNotNone(line, "畸变样本没有被拒绝: " + name + "\n" + self.log_a)
            self.assertGreater(len(line.split(":", 1)[1].strip()), 5, "拒绝理由太空: " + line)

    def test_two_runs_are_bit_identical(self):
        self.assertEqual(self.rc_b, 0, self.log_b)
        tree_a = self._tree(self.out_a)
        tree_b = self._tree(self.out_b)
        self.assertEqual(sorted(tree_a), sorted(tree_b), "两次生成的文件集合不同")
        for rel in sorted(tree_a):
            self.assertEqual(read_bytes(os.path.join(self.out_a, rel)),
                             read_bytes(os.path.join(self.out_b, rel)),
                             "两次生成的字节不同: " + rel)

    def test_committed_assets_match_the_current_code(self):
        self.assertTrue(os.path.isdir(COMMITTED), "仓库里没有 assets/fixtures")
        # .gitattributes 是仓库的一部分，不是生成物。
        tree_committed = [f for f in self._tree(COMMITTED) if not f.startswith(".")]
        tree_fresh = self._tree(self.out_a)
        self.assertEqual(sorted(tree_committed), sorted(tree_fresh),
                         "assets/fixtures 与刚生成的文件集合不同（需要重新生成并提交）")
        for rel in sorted(tree_fresh):
            self.assertEqual(read_bytes(os.path.join(COMMITTED, rel)),
                             read_bytes(os.path.join(self.out_a, rel)),
                             "assets/fixtures 与当前代码生成的不一致: " + rel)

    def test_manifest_matches_the_files_it_describes(self):
        manifest = json.loads(read_bytes(os.path.join(self.out_a, "manifest.json")).decode("utf-8"))
        self.assertTrue(manifest["fixtures"], "manifest 里没有 fixtures")
        seen = set()
        for entry in manifest["fixtures"]:
            rel = entry["path"].split("assets/fixtures/", 1)[1]
            self.assertNotIn(rel, seen, "manifest 里有重复条目: " + rel)
            seen.add(rel)
            data = read_bytes(os.path.join(self.out_a, rel))
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"], rel + " 的 sha256 对不上")
            self.assertIn("counts", entry)
            self.assertTrue(entry["purpose"], rel + " 没有用途说明")
        for entry in manifest["malformed"]:
            rel = "malformed/" + entry["path"].rsplit("/", 1)[1]
            self.assertTrue(os.path.isfile(os.path.join(self.out_a, rel)), "manifest 提到的畸变文件不存在")
            self.assertIn(entry["expected"], ("parse-error", "semantic-problem"))
            self.assertTrue(entry["observed"])

    def test_camera_track_has_real_keyframes(self):
        cameras, _ik, consumed, total = read_vmd_tracks(os.path.join(self.out_a, "collision-pair.vmd"))
        self.assertEqual(consumed, total, "相机段之后的字节没有对上")
        self.assertEqual([c["frame"] for c in cameras], [0, 15, 30], "相机帧号不是稀疏分布")
        self.assertTrue(any(abs(c["distance"] + 40.0) < 1e-5 for c in cameras), "没有非默认距离 -40.0")
        self.assertTrue(any(c["fov"] == 45 for c in cameras), "没有非默认视野角 45")
        self.assertGreater(len({c["position"] for c in cameras}), 1, "相机位置没有变化")
        self.assertGreater(len({c["rotation"] for c in cameras}), 1, "相机旋转没有变化")
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(c["interp"] != default_block for c in cameras), "相机插值块全是默认值")

    def test_ik_toggle_track_in_every_vmd(self):
        cameras, ik_keys, consumed, total = read_vmd_tracks(os.path.join(self.out_a, "single-leg-ik.vmd"))
        del cameras
        self.assertEqual(consumed, total)
        self.assertEqual([k["frame"] for k in ik_keys], [0, 15, 30])
        self.assertFalse(ik_keys[0]["enables"][0][1], "帧 0 的 IK 键必须是关闭的（票 06 的烘焙要写这个形状）")
        self.assertTrue(ik_keys[1]["enables"][0][1])
        self.assertFalse(ik_keys[2]["enables"][0][1])
        for name in FIXTURES:
            _cameras, keys, consumed2, total2 = read_vmd_tracks(os.path.join(self.out_a, name + ".vmd"))
            self.assertEqual(consumed2, total2, name + ".vmd 没有被完整读完")
            self.assertTrue(keys, name + ".vmd 里没有 IK 开关键")

    def test_manifest_lists_key_frames(self):
        manifest = json.loads(read_bytes(os.path.join(self.out_a, "manifest.json")).decode("utf-8"))
        vmd = {e["path"].rsplit("/", 1)[1]: e for e in manifest["fixtures"] if e["kind"] == "vmd"}
        self.assertEqual(vmd["collision-pair.vmd"]["key_frames"]["camera"], [0, 15, 30])
        self.assertEqual(vmd["single-leg-ik.vmd"]["key_frames"]["ik"], [0, 15, 30])
        for name in FIXTURES:
            entry = vmd[name + ".vmd"]
            self.assertTrue(entry["key_frames"]["camera"], name + ".vmd 的 manifest 没写相机帧")
            self.assertTrue(entry["key_frames"]["ik"], name + ".vmd 的 manifest 没写 IK 帧")

    @staticmethod
    def _tree(root):
        found = []
        for base, _dirs, files in os.walk(root):
            for name in files:
                found.append(os.path.relpath(os.path.join(base, name), root))
                found[-1] = found[-1].replace(os.sep, "/")
        return found


if __name__ == "__main__":
    unittest.main(verbosity=2)
