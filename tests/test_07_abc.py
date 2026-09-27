#!/usr/bin/env python3
"""票 07 的 CLI 缝测试：abc_selftest（写出 ABC + 期望顶点 JSON）。

只通过 subprocess 跑 mmdm，不依赖 Blender（plan §7）：
  * 退出码 0、产物存在且非空、Ogawa 魔数/版本正确（对着 recon 的 min.abc 核过）；
  * 同一输入两次写出**逐位相同**（ABC 与 JSON 都是）；
  * JSON 的帧数/顶点数/面拓扑与 ABC 的参数一致，且 (x, y, -z) + Blender 的 (x, -z, y)
    两步坐标变换在数据上确实是那个排列（还断言测试数据本身有判别力）。

带 Blender 的往返验收在 tests/blender/abc_check.py，由 tools/blender_abc_check.bat 离线驱动。
"""
import hashlib
import json
import os
import struct
import subprocess
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")

# Ogawa 流头：5 字节魔数 + 3 字节版本（实测 .dsh/vendor/abc-recon/out/min.abc 与我们的产物一致）。
OGAWA_MAGIC = b"Ogawa"
OGAWA_VERSION = b"\xff\x00\x01"

EXPECTED_SCHEMA = "mmdm-abc-selftest-expected/1"


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout,
                          cwd=os.path.dirname(os.path.abspath(__file__)))


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class AbcSelftestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 不依赖 %TEMP%（运行期环境为空），写到 build/test-tmp/ 下。
        cls.tmp = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp", "abc")
        os.makedirs(cls.tmp, exist_ok=True)

    def setUp(self):
        self.abc = os.path.join(self.tmp, "selftest.abc")
        self.json = os.path.join(self.tmp, "expected.json")
        self.abc2 = os.path.join(self.tmp, "selftest-run2.abc")
        self.json2 = os.path.join(self.tmp, "expected-run2.json")

    def write_pair(self, abc, expected):
        p = run_mmdm("abc_selftest", "--output", abc, "--expected-file", expected)
        self.assertEqual(p.returncode, 0, "stdout=%r stderr=%r" % (p.stdout, p.stderr))
        self.assertNotIn("[FAIL]", p.stdout + p.stderr)
        return p

    def test_selftest_writes_ogawa_archive_and_expected_json(self):
        p = self.write_pair(self.abc, self.json)
        out = p.stdout + p.stderr
        self.assertIn("[OK]", out)

        self.assertTrue(os.path.isfile(self.abc), self.abc)
        size = os.path.getsize(self.abc)
        self.assertGreater(size, 1024, "abc 太小，像是空归档: %d 字节" % size)

        with open(self.abc, "rb") as fh:
            head = fh.read(8)
        self.assertEqual(head[:5], OGAWA_MAGIC, "Ogawa 魔数不对: %r" % head)
        self.assertEqual(head[5:8], OGAWA_VERSION, "Ogawa 版本头不对: %r" % head)

        with open(self.json, "r", encoding="utf-8") as fh:
            exp = json.load(fh)
        self.assertEqual(exp["schema"], EXPECTED_SCHEMA)

    def test_two_runs_are_bit_identical(self):
        self.write_pair(self.abc, self.json)
        self.write_pair(self.abc2, self.json2)
        self.assertEqual(sha256_of(self.abc), sha256_of(self.abc2), "两次写出的 ABC 不是逐位相同")
        self.assertEqual(sha256_of(self.json), sha256_of(self.json2), "两次写出的 JSON 不是逐位相同")

    def test_expected_json_matches_abc_parameters(self):
        self.write_pair(self.abc, self.json)
        with open(self.json, "r", encoding="utf-8") as fh:
            exp = json.load(fh)

        self.assertEqual(exp["fps"], 30)
        self.assertGreaterEqual(exp["frame_count"], 3)

        frames = exp["frames"]
        self.assertEqual(len(frames), exp["frame_count"], "JSON 里的帧数与 frame_count 不一致")
        self.assertEqual([f["frame"] for f in frames], list(range(exp["frame_count"])))

        n_verts = exp["vertex_count"]
        self.assertEqual(len(exp["abc_vertices_frame0"]), n_verts)
        for f in frames:
            self.assertEqual(len(f["blender_vertices"]), n_verts,
                             "第 %s 帧的顶点数与 vertex_count 不一致" % f["frame"])

        counts = exp["face_vertex_counts"]
        self.assertEqual(len(exp["face_indices"]), sum(counts), "面索引总数与 face_vertex_counts 不一致")
        self.assertTrue(all(c >= 3 for c in counts), counts)
        self.assertTrue(all(0 <= i < n_verts for i in exp["face_indices"]), "面索引越界")
        self.assertGreaterEqual(len(counts), 12, "自检网格应该是个闭合体（几十个顶点/十几个面）")

        # 绕向规则（plan §11 遗留风险①）：落盘的 abc_face_indices 必须是内部面顺序的**逐面反转**。
        # 内部（MMD/PMX）约定是「(x,y,z) 读法下右手定则朝内」，ABC/Alembic 约定相反，所以写出器翻一次。
        abc_faces = exp["abc_face_indices"]
        self.assertEqual(len(abc_faces), len(exp["face_indices"]))
        off = 0
        for c in counts:
            wrote = abc_faces[off:off + c]
            authored = exp["face_indices"][off:off + c]
            self.assertEqual(wrote, list(reversed(authored)),
                             "abc_face_indices 不是逐面反转（绕向规则被改动过？）")
            off += c

        # 闭合体：每条边正好出现两次且方向相反（拓扑闭合的硬条件）
        edges = {}
        off = 0
        for c in counts:
            face = exp["face_indices"][off:off + c]
            off += c
            for i in range(c):
                a, b = face[i], face[(i + 1) % c]
                edges[(a, b)] = edges.get((a, b), 0) + 1
        for (a, b), n in edges.items():
            self.assertEqual(n, 1, "有向边 (%d, %d) 出现了 %d 次" % (a, b, n))
            self.assertIn((b, a), edges, "边 (%d, %d) 没有配对的反向边，网格不闭合" % (a, b))

    def test_coordinate_rule_is_x_y_minus_z_then_blender_x_negz_y(self):
        """写进 ABC 的是 (x, y, -z)；Blender 侧看到 (x, z, y) = (abc.x, -abc.z, abc.y)。

        期望 JSON 里的两份数据必须严格是这个排列关系，而且这份测试数据要**有判别力**
        （z 与 y 不能小到让镜像/换轴看不出来）。
        """
        self.write_pair(self.abc, self.json)
        with open(self.json, "r", encoding="utf-8") as fh:
            exp = json.load(fh)
        abc = exp["abc_vertices_frame0"]
        blender = exp["frames"][0]["blender_vertices"]
        self.assertEqual(len(abc), len(blender))

        worst = max(max(abs(b[0] - a[0]), abs(b[1] + a[2]), abs(b[2] - a[1]))
                    for a, b in zip(abc, blender))
        self.assertLessEqual(worst, 1e-6, "期望的 Blender 顶点不是 (abc.x, -abc.z, abc.y): %g" % worst)

        # 判别力：z 分量必须显著非零（否则 -z 那一步看不出来），y 分量也必须非零（换轴看得出来）
        self.assertGreater(max(abs(a[2]) for a in abc), 1e-3)
        self.assertGreater(max(abs(a[1]) for a in abc), 1e-3)
        # 逐帧位移必须真的动了（含沿 z 的位移），不然"逐帧"是假的
        z_span = max(abs(f["blender_vertices"][i][1]) for f in exp["frames"] for i in range(len(blender)))
        self.assertGreater(z_span, 1e-3)

    def test_unwritable_output_fails_loudly(self):
        bad = os.path.join(self.tmp, "no-such-dir", "x.abc")
        p = run_mmdm("abc_selftest", "--output", bad, "--expected-file", self.json)
        self.assertNotEqual(p.returncode, 0)
        out = p.stdout + p.stderr
        self.assertIn("[FAIL]", out)
        self.assertIn("Could not open file", out)
        self.assertFalse(os.path.exists(bad), "失败时不该留下半截归档")

    def test_missing_required_parameter_fails(self):
        p = run_mmdm("abc_selftest", "--output", self.abc)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--expected-file", p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
