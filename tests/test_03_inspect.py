#!/usr/bin/env python3
"""票 03（A 段：场景模型 + PMX 读 + inspect）的 CLI 缝测试（plan §7：只经 subprocess 跑 mmdm）。

真值样本是**只读**的（不得写入）：
  D:/Koracan/source/cpp/mikumikudream/.dsh/ground/hutao/hutao.pmx        （1.27 MB，159 刚体）
  D:/Koracan/source/cpp/mikumikudream/.dsh/ground/_recon/hutao.json      （独立解析器的 oracle）

为什么拿 oracle 对账：inspect 的产物是我们自己的解析器的输出，用同一份代码自证没有意义。
oracle 是上一会话用**另一个独立解析器**逐字段解出来的 hutao.json（nBone/nRB/nJ/nDisp/nMorph +
每根骨的 parent/depth/flag/append/IK/linkBone + 每根刚体的 shape/op/尺寸/质量/阻尼…）。

被构建的 mmdm 路径从环境变量 MMDM_EXE 拿（tests/run_all.py 设置）。
畸变输入一律写到 build/ 下（不进仓库）。
"""
import json
import os
import struct
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD_DIR = os.path.join(ROOT, "build")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（tests/ground_truth.py）

# 真值样本是**只读**的（不得写入）。定位规则只有一份（tests/ground_truth.py）：原先这里写死的是
# 本机绝对路径 `D:/Koracan/source/cpp/mikumikudream/.dsh/ground`（换机器/换检出位置就飘）。
# 用 expected_path()（**不判存在性**）是为了保住原来的语义：这几条用例缺文件时是
# `raise AssertionError` ⇒ **红**（不是 skip），判定留给用例自己。
SAMPLES = gt.expected_path()
HUTAO = gt.expected_path("hutao", "hutao.pmx")
ORACLE = gt.expected_path("_recon", "hutao.json")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

# oracle 里 rigid body 的 op 字段 = PMX 的「物理演算」字节（0=追従 1=物理演算 2=物理演算+位置合わせ）。
RB_SHAPE = {"sphere": 0, "box": 1, "capsule": 2}


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)))


def write_temp(name, data):
    os.makedirs(BUILD_DIR, exist_ok=True)
    path = os.path.join(BUILD_DIR, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def nearly_equal(a, b, tolerance=1e-5):
    return abs(a - b) <= tolerance


def close_vec(a, b, tolerance=1e-5):
    return len(a) == len(b) and all(abs(x - y) <= tolerance for x, y in zip(a, b))


class HutaoInspectTest(unittest.TestCase):
    """真值样本 hutao.pmx：inspect 的结构必须与独立解析器的 oracle 逐字段一致。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(HUTAO):
            raise AssertionError("真值样本缺失: %s" % HUTAO)
        if not os.path.isfile(ORACLE):
            raise AssertionError("独立解析器 oracle 缺失: %s" % ORACLE)
        with open(ORACLE, encoding="utf-8") as handle:
            cls.oracle = json.load(handle)
        cls.process = run_mmdm("inspect", "--model", HUTAO, "--format", "json")
        cls.stdout = cls.process.stdout
        cls.parsed = json.loads(cls.stdout)   # 合法性由 test_json_output_is_machine_readable 断言
        cls.model = cls.parsed["models"][0]
        with open(HUTAO, "rb") as handle:
            cls.raw_size = len(handle.read())

    def test_json_output_is_machine_readable(self):
        # stdout 必须整体就是一个 JSON 文档（票 08 的报告要消费它），不能掺 [INFO] 行。
        self.assertEqual(self.process.returncode, 0, "stderr=%r" % self.process.stderr)
        self.assertTrue(self.stdout.lstrip().startswith("{"))
        self.assertEqual(self.parsed["schema"], "mmdm.inspect/1")
        self.assertEqual(len(self.parsed["models"]), 1)

    def test_counts_match_independent_oracle(self):
        oracle = self.oracle
        counts = self.model["counts"]
        self.assertEqual(counts["vertices"], oracle["nV"])
        self.assertEqual(counts["indices"], oracle["nFaces"] * 3)
        self.assertEqual(counts["materials"], oracle["nMat"])
        self.assertEqual(counts["textures"], oracle["nTex"])
        self.assertEqual(counts["bones"], oracle["nBone"])
        self.assertEqual(counts["morphs"], oracle["nMorph"])
        self.assertEqual(counts["display_frames"], oracle["nDisp"])
        self.assertEqual(counts["rigid_bodies"], oracle["nRB"])
        self.assertEqual(counts["joints"], oracle["nJ"])
        self.assertEqual(counts["soft_bodies"], oracle.get("nSB") or 0)
        self.assertEqual(self.model["format"], "PMX 2.0")
        self.assertEqual(self.model["name"], oracle["info"]["modelName"])

    def test_source_bytes_are_kept_for_lossless_write(self):
        # 无损兼容的载体（ADR-0002 修订）：模型实例里必须留着读入时的原字节。
        self.assertEqual(self.model["source_byte_count"], self.raw_size)
        self.assertEqual(self.model["source_byte_count"], self.oracle["fileSize"])

    def test_bone_names_and_parents_match_oracle(self):
        oracle_bones = self.oracle["bones"]
        bones = self.model["bones"]
        self.assertEqual(len(bones), len(oracle_bones))
        for expected, got in zip(oracle_bones, bones):
            self.assertEqual(got["index"], expected["idx"])
            self.assertEqual(got["name"], expected["name"], "bone #%d" % expected["idx"])
            self.assertEqual(got["parent"], expected["parent"], "bone '%s'" % expected["name"])
            self.assertEqual(got["deform_layer"], expected["depth"], "bone '%s' deform_layer" % expected["name"])
            self.assertTrue(close_vec(got["origin"], expected["pos"]), "bone '%s' origin" % expected["name"])

    def test_append_and_ik_fields_match_oracle(self):
        oracle_bones = self.oracle["bones"]
        bones = self.model["bones"]
        ik_bones = 0
        append_bones = 0
        for expected, got in zip(oracle_bones, bones):
            self.assertEqual(got["append"]["parent"], expected.get("appendBone", -1), "bone '%s' append parent" % expected["name"])
            self.assertTrue(nearly_equal(got["append"]["ratio"], expected.get("appendWeight", 0.0)),
                            "bone '%s' append ratio" % expected["name"])
            append_bones += 1 if expected.get("appendBone", -1) >= 0 else 0
            self.assertEqual(got["ik"]["target"], expected.get("ikTarget", -1), "bone '%s' ik target" % expected["name"])
            self.assertEqual(got["ik"]["iteration_count"], expected.get("ikIter", 0), "bone '%s' ik iterations" % expected["name"])
            self.assertTrue(nearly_equal(got["ik"]["angle_limit"], expected.get("ikLimit", 0.0)),
                            "bone '%s' ik angle limit" % expected["name"])
            self.assertEqual(got["ik"]["enabled"], expected.get("ikTarget", -1) >= 0 or bool(expected["flag"] & 32),
                             "bone '%s' ik enabled" % expected["name"])
            ik_bones += 1 if got["ik"]["enabled"] else 0
            self.assertEqual(len(got["ik"]["joints"]), len(expected.get("links", [])), "bone '%s' ik links" % expected["name"])
            for link_expected, link_got in zip(expected.get("links", []), got["ik"]["joints"]):
                self.assertEqual(link_got["bone"], link_expected[0], "bone '%s' ik link" % expected["name"])
                if link_expected[1] is None:
                    self.assertFalse(link_got["has_angle_limit"], "bone '%s' 无限位的链接不该有角度限制" % expected["name"])
                else:
                    self.assertTrue(link_got["has_angle_limit"])
                    self.assertTrue(close_vec(link_got["lower_limit"], link_expected[1]))
                    self.assertTrue(close_vec(link_got["upper_limit"], link_expected[2]))
            # 接続先
            expected_link = expected.get("linkBone", -1)
            self.assertEqual(got["connection"]["has_bone"], expected_link >= 0, "bone '%s' 接続先" % expected["name"])
            if expected_link >= 0:
                self.assertEqual(got["connection"]["bone"], expected_link)
        # hutao 里恰好 4 根 IK 骨、22 根付与骨（oracle 的 flag&32 / flag&256 也是这个数）
        self.assertEqual(ik_bones, sum(1 for b in oracle_bones if b["flag"] & 32))
        self.assertEqual(append_bones, sum(1 for b in oracle_bones if b["flag"] & 256))

    def test_rigid_bodies_match_oracle(self):
        oracle_bodies = self.oracle["rbs"]
        bodies = self.model["rigid_bodies"]
        self.assertEqual(len(bodies), len(oracle_bodies))
        for expected, got in zip(oracle_bodies, bodies):
            where = "rigid body '%s'" % expected["name"]
            self.assertEqual(got["name"], expected["name"])
            self.assertEqual(got["bone"], expected["bone"], where + " bone")
            self.assertEqual(got["shape"], {v: k for k, v in RB_SHAPE.items()}[expected["shape"]], where + " shape")
            self.assertEqual(got["collision_group"], expected["group"], where + " group")
            self.assertEqual(got["collision_mask"], expected["cg"], where + " mask")
            self.assertEqual(got["mode_byte"], expected["op"], where + " transform type")
            self.assertTrue(nearly_equal(got["mass"], expected["mass"]), where + " mass")
            self.assertTrue(nearly_equal(got["linear_damping"], expected["tdim"]), where + " linear damping")
            self.assertTrue(nearly_equal(got["angular_damping"], expected["rdim"]), where + " angular damping")
            self.assertTrue(nearly_equal(got["friction"], expected["fric"]), where + " friction")
            self.assertTrue(nearly_equal(got["restitution"], expected["rep"]), where + " restitution")
            self.assertTrue(close_vec(got["size"], expected["size"]), where + " size")
            self.assertTrue(close_vec(got["origin"], expected["pos"]), where + " origin")
            self.assertTrue(close_vec(got["orientation"], expected["rot"]), where + " orientation")

    def test_rigid_body_transform_types_cover_the_three_pmx_modes(self):
        # 侦察报告把「刚体 transform type 的取值域」列为未决风险（它猜 nanoem 只认 1/2/3）。
        # 实测：hutao 的 159 根刚体取值全在 {0,1,2}，nanoem 一根都没拒 —— 分布与 oracle 的 op 完全一致。
        types = [body["mode_byte"] for body in self.model["rigid_bodies"]]
        self.assertEqual(sorted(set(types)), [0, 1, 2])
        distribution = {value: types.count(value) for value in (0, 1, 2)}
        oracle_distribution = {}
        for body in self.oracle["rbs"]:
            oracle_distribution[body["op"]] = oracle_distribution.get(body["op"], 0) + 1
        self.assertEqual(distribution, oracle_distribution)
        # 语义名也必须落在三种模式里（没有 unknown）
        self.assertNotIn("unknown", [body["mode"] for body in self.model["rigid_bodies"]])

    def test_joints_match_oracle(self):
        oracle_joints = self.oracle["joints"]
        joints = self.model["joints"]
        self.assertEqual(len(joints), len(oracle_joints))
        for expected, got in zip(oracle_joints, joints):
            where = "joint '%s'" % expected["name"]
            self.assertEqual(got["name"], expected["name"])
            self.assertEqual(got["rigid_body_a"], expected["a"], where + " rigid body A")
            self.assertEqual(got["rigid_body_b"], expected["b"], where + " rigid body B")
            self.assertEqual(got["type"], "spring-6dof")
            self.assertTrue(close_vec(got["origin"], expected["pos"]), where + " origin")
            self.assertTrue(close_vec(got["orientation"], expected["rot"]), where + " orientation")

    def test_text_format_dumps_the_scene_structure(self):
        process = run_mmdm("inspect", "--model", HUTAO)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        out = process.stdout
        self.assertIn("[OK] inspect", out)
        self.assertIn("bones 250", out)
        self.assertIn("rigid bodies 159", out)
        self.assertIn("joints 143", out)
        self.assertIn("'全ての親'", out)          # 骨名真的打出来了
        self.assertIn("rigid_body[0]", out)
        self.assertIn("joint[0]", out)
        self.assertIn("morph '", out)

    def test_missing_file_exits_nonzero_with_fail(self):
        process = run_mmdm("inspect", "--model", SAMPLES + "/does-not-exist.pmx")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)

    def test_unknown_format_is_rejected(self):
        process = run_mmdm("inspect", "--model", HUTAO, "--format", "yaml")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stderr + process.stdout)


class MalformedPmxTest(unittest.TestCase):
    """截断/损坏的文件必须报错并以非零码退出，**不崩溃**（issue 03 验收项）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(HUTAO):
            raise AssertionError("真值样本缺失: %s" % HUTAO)
        with open(HUTAO, "rb") as handle:
            cls.raw = handle.read()

    def assert_rejected(self, path, expect_text=None):
        process = run_mmdm("inspect", "--model", path)
        self.assertNotEqual(process.returncode, 0, "损坏的输入必须非零退出: %s" % path)
        # 崩溃（Windows 结构化异常）会给出 0xC0000005 这类巨大/负数返回码 —— 必须只是普通失败。
        self.assertTrue(0 < process.returncode < 0xC0000000, "非正常退出码 %d（崩溃？）" % process.returncode)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)
        if expect_text is not None:
            self.assertIn(expect_text, process.stderr + process.stdout)
        return process

    def test_truncated_to_the_first_half_is_rejected(self):
        path = write_temp("t03-truncated-half.pmx", self.raw[: len(self.raw) // 2])
        self.assert_rejected(path)

    def test_truncated_header_only_is_rejected(self):
        path = write_temp("t03-truncated-header.pmx", self.raw[:8])
        self.assert_rejected(path)

    def test_empty_file_is_rejected(self):
        path = write_temp("t03-empty.pmx", b"")
        self.assert_rejected(path)

    def test_info_length_tampered_is_rejected(self):
        # nanoem 在 info_length != 8 时**返回成功**却给出空模型（ADR-0002 修订记录的静默截断）。
        # 我们自己在进 nanoem 之前拦下来，所以这里必须报错而不是「成功 + 空场景」。
        broken = bytearray(self.raw)
        self.assertEqual(broken[8], 8)
        broken[8] = 7
        path = write_temp("t03-info-length-7.pmx", bytes(broken))
        self.assert_rejected(path, expect_text="info_length")

    def test_bad_signature_is_rejected(self):
        broken = bytearray(self.raw[:64])
        broken[1] = ord("X")
        path = write_temp("t03-bad-signature.pmx", bytes(broken))
        self.assert_rejected(path)

    def test_truncated_tail_keeps_nanoem_honest(self):
        # 从尾部切掉 4 KB：nanoem 会解析到「消费的字节数 != 文件长度」，必须拒绝而不是静默丢数据。
        path = write_temp("t03-short-tail.pmx", self.raw[:-4096])
        self.assert_rejected(path)


class FixtureManifestTest(unittest.TestCase):
    """票 02 的样机（assets/fixtures）落地后，用 manifest 对账 inspect 的读数。"""

    def test_fixtures_manifest_matches_inspect_counts(self):
        manifest_path = os.path.join(FIXTURES, "manifest.json")
        if not os.path.isfile(manifest_path):
            self.skipTest("skipped: fixtures not present (%s)" % manifest_path)
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        checked = 0
        for fixture in manifest.get("fixtures", []):
            if fixture.get("kind") != "pmx":
                continue
            logical = fixture["path"]
            relative = logical.split("fixtures/", 1)[-1]
            path = os.path.join(FIXTURES, *relative.split("/"))
            if not os.path.isfile(path):
                self.fail("manifest 里记了 %s，但文件不存在: %s" % (logical, path))
            process = run_mmdm("inspect", "--model", path, "--format", "json")
            self.assertEqual(process.returncode, 0, "%s: stderr=%r" % (logical, process.stderr))
            counts = json.loads(process.stdout)["models"][0]["counts"]
            expected = fixture["counts"]
            for key in ("vertices", "indices", "materials", "bones", "morphs", "rigid_bodies", "joints", "soft_bodies"):
                if key in expected:
                    self.assertEqual(counts[key], expected[key], "%s: %s" % (logical, key))
            if "frames" in expected:
                self.assertEqual(counts["display_frames"], expected["frames"], "%s: display frames" % logical)
            checked += 1
        self.assertGreater(checked, 0, "manifest 里没有任何 PMX 样机")
        # 畸变样本：manifest 说 parse-error 的，inspect 必须非零退出且给 [FAIL]。
        for entry in manifest.get("malformed", []):
            if entry.get("expected") != "parse-error":
                continue
            relative = entry["path"].split("fixtures/", 1)[-1]
            path = os.path.join(FIXTURES, *relative.split("/"))
            if not os.path.isfile(path):
                continue
            process = run_mmdm("inspect", "--model", path)
            self.assertNotEqual(process.returncode, 0, "%s 应该被拒绝" % entry["path"])
            self.assertIn("[FAIL]", process.stderr)
            self.assertTrue(0 < process.returncode < 0xC0000000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
