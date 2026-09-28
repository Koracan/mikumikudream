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
import math
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

MMDM = os.environ.get("MMDM_EXE") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "mmdm.exe")

# Ogawa 流头：5 字节魔数 + 3 字节版本（实测 .dsh/vendor/abc-recon/out/min.abc 与我们的产物一致）。
OGAWA_MAGIC = b"Ogawa"
OGAWA_VERSION = b"\xff\x00\x01"

EXPECTED_SCHEMA = "mmdm-abc-selftest-expected/1"
# --model（真模型静置姿态）的期望 JSON 多一份 PMX 逐顶点法线，用来给 Blender 侧判绕向当真值。
EXPECTED_SCHEMA_MODEL = "mmdm-abc-selftest-expected/2"

# 真模型样本：只读、不进仓库的本地真值（.dsh/ground/... 属于工作区，不入 git）。
HUTAO_ENV = "MMDM_HUTAO_PMX"
HUTAO_REL = os.path.join(".dsh", "ground", "hutao", "hutao.pmx")


def find_real_model():
    """往上找 .dsh/ground/hutao/hutao.pmx；这里只判存在性，不存在就由用例 skip（理由要打出来）。"""
    override = os.environ.get(HUTAO_ENV)
    if override:
        return override if os.path.isfile(override) else None
    here = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        candidate = os.path.join(here, HUTAO_REL)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
    return None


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

        # 绕向规则（plan §11 遗留风险①）：落盘的 abc_face_indices 必须是内部面顺序的**原样透传**。
        # 内部（MMD/PMX）在 (x,y,z) 读法下右手定则朝外；写出 ABC 时坐标要做 (x, y, -z)（一个镜像），
        # 镜像把「朝外」翻成「朝内」= Alembic 的「从外面看顺时针」，所以不需要再翻。
        # 真模型 A/B（23739/23944 = 0.9914 vs 故意翻回去 205/23944 = 0.0086）见 tests/blender/abc_check.py。
        abc_faces = exp["abc_face_indices"]
        self.assertEqual(len(abc_faces), len(exp["face_indices"]))
        self.assertEqual(abc_faces, exp["face_indices"],
                         "abc_face_indices 不再等于内部面顺序：绕向规则被改动过？"
                         "（若真改了，必须同时改 abc_file.h 的实测数字与 Blender 侧的 A/B）")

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


class RealModelRestPoseTest(unittest.TestCase):
    """--model：读真模型、写**静置姿态**（单采样）的 ABC + 期望 JSON（t07a4）。

    这一段的目的是「资产接地」：合成闭合体上的体积/外向判据对真人模型不管用（头发/衣摆是开片），
    所以把 PMX 自带的逐顶点法线写进期望 JSON，让 Blender（外部读取器）逐面判
    「按绕向算的几何法线 · 该面资产法线均值」。判据的 A/B 数字（正确绕向 23739/23944 = 0.9914，
    故意翻回去 205/23944 = 0.0086）在票 07 Comments 里；这里只保证 CLI 缝上的口径：
    静置姿态 = 一个采样、面顺序**原样透传**、法线随行、Ogawa 头正确。

    样本缺失时 skip 并打印理由 —— skip 不是证据（真数字靠 tools/blender_abc_check.bat 离线跑）。
    """

    def test_model_rest_pose_abc_and_expected_json(self):
        sample = find_real_model()
        if sample is None:
            self.skipTest("真值样本缺失：找不到 %s（或在 6 层父目录内没找到）；"
                          "它是只读、不进仓库的本地样本，设 %s=<pmx 路径> 可强制启用。"
                          "真模型绕向的 Blender A/B 数字见 .scratch/cli-bake-pipeline/issues/"
                          "07-abc-export.md 的 Comments。" % (HUTAO_REL, HUTAO_ENV))
        tmp = tempfile.mkdtemp(prefix="mmdm-abc-model-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        abc = os.path.join(tmp, "rest.abc")
        exp_path = os.path.join(tmp, "rest.json")
        p = run_mmdm("abc_selftest", "--output", abc, "--expected-file", exp_path, "--model", sample)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(exp_path, "rb") as fh:
            raw = fh.read()
        exp = json.loads(raw.decode("utf-8"))

        self.assertEqual(exp["schema"], EXPECTED_SCHEMA_MODEL)
        self.assertEqual(exp["source_model"], sample)
        self.assertEqual(exp["fps"], 30)
        # 静置姿态 = 一个采样（Blender 对「所有采样都相同」的 ABC 本来就当静态处理，
        # 写重复采样没有意义；多采样路径由合成模式的 5 帧用例覆盖）。
        self.assertEqual(exp["frame_count"], 1)
        self.assertEqual(len(exp["frames"]), 1)
        self.assertEqual([f["frame"] for f in exp["frames"]], [0])

        verts = exp["frames"][0]["blender_vertices"]
        counts = exp["face_vertex_counts"]
        self.assertEqual(len(exp["blender_normals"]), len(verts))
        self.assertEqual(exp["vertex_count"], len(verts))
        self.assertGreater(len(verts), 1000, "真模型应该是有规模的网格")
        self.assertGreater(len(counts), 1000)
        # 面顺序**原样透传**（t07a4 绕向修正）：内部=PMX 的顶点顺序，镜像那一步已经把
        # 「右手定则朝外」翻成 Alembic 的「从外面看顺时针」，所以这里不该再翻一次。
        self.assertEqual(exp["abc_face_indices"], exp["face_indices"])
        self.assertEqual(counts, [3] * len(counts), "PMX 的面都是三角形")
        self.assertLessEqual(max(exp["face_indices"]), len(verts) - 1)

        # 法线必须是真的资产数据（不是占位）：PMX 存的是单位法线，但这件资产的实测长度在
        # [0.988270, 1.0]（p1 = 0.996994，p5 起就 ≥ 0.999957）—— 是导出端量化偏差，不是我们造成的。
        # 所以判「都在 [0.9, 1.1] 且 ≥99% 落在 1±1e-2」：足以排除占位/零法线，又不对资产过度断言。
        norms = exp["blender_normals"]
        lens = [math.sqrt(sum(c * c for c in n)) for n in norms]
        outside = [i for i, L in enumerate(lens) if not 0.9 <= L <= 1.1]
        self.assertEqual(outside[:5], [], "有 %d 个法线长度离谱（前几个：%s）" % (len(outside), outside[:5]))
        near_unit = sum(1 for L in lens if abs(L - 1.0) <= 1e-2)
        self.assertGreaterEqual(near_unit, 0.99 * len(lens),
                                "只有 %d/%d 个法线在 1±1e-2 内（min %.6f, max %.6f）"
                                % (near_unit, len(lens), min(lens), max(lens)))
        distinct = {(round(n[0], 4), round(n[1], 4), round(n[2], 4)) for n in norms}
        self.assertGreater(len(distinct), 1000, "法线全一样的话，Blender 侧的绕向判据就没有判别力")

        with open(abc, "rb") as fh:
            head = fh.read(8)
            size = os.path.getsize(abc)
        self.assertEqual(head[:5], OGAWA_MAGIC)
        self.assertEqual(head[5:8], OGAWA_VERSION)
        self.assertGreater(size, 10000, "真模型的 ABC 不该这么小")


if __name__ == "__main__":
    unittest.main(verbosity=2)
