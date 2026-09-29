#!/usr/bin/env python3
"""票 03（A 段：场景模型 + PMX 读 + inspect）的 CLI 缝测试（plan §7：只经 subprocess 跑 mmdm）。

模型样本 = **完整人物模型**（tests/ground_truth.py 的第二类资产：**缺 ⇒ 红**，不走 skip）：
  <repo>/.dsh/tda/miku.pmx（Tda式ミク・アペンド，PMX 2.0）
定位只有一份实现（tests/ground_truth.py 的 require_miku()），本文件不自己拼路径。

为什么还要一个"独立生产者"：inspect 的产物是我们自己的解析器的输出，用同一份代码自证没有意义。
所以**计数字段**与仓库自带、**独立于 nanoem、也独立于本仓库 C++ 写侧**的严格解析器
`tools/pmx_strict_parser.py` 对账（它只按文件头声明的宽度读、必须恰好停在 EOF、且校验每个索引 < 段元素个数）。

★ 票 51：本文件原来拿 `.dsh/ground/hutao/hutao.pmx` + `.dsh/ground/_recon/hutao.json`
（另一个独立解析器逐字段解出来的 oracle，**含模型 EULA 原文**）做**逐字段**对账 —— 那条依赖与那份
第三方派生数据都按用户 2026-09-29 的决定清掉了。**字段级**（每根骨的 parent/flag/append/IK links、
每根刚体的 shape/质量/阻尼/尺寸、每根关节的 a/b）的对照今天**没有了**：补它需要一个新写的
「独立解析 ⇒ 字段级 JSON oracle」工具（t47 §4-H1 已记，代价 = 一个小工具），那是后续单独的票。
今天保住的是**计数**级的独立对照（strict parser）+ 索引取值域的独立校验（strict parser 自己做的）
+ 全部非 oracle 判据。

被构建的 mmdm 路径从环境变量 MMDM_EXE 拿（tests/run_all.py 设置）。
畸变输入一律写到 build/ 下（不进仓库）。
"""
import importlib.util
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD_DIR = os.path.join(ROOT, "build")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ground_truth as gt  # noqa: E402  —— 不可提交资产的**唯一**定位实现（tests/ground_truth.py）

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")


def load_strict_parser():
    """把 tools/pmx_strict_parser.py 当独立模块加载（纯 Python；与 test_02_fixtures 同一份用法）。"""
    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx_t03inspect", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx_t03inspect"] = module
    spec.loader.exec_module(module)
    return module


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)))


def write_temp(name, data):
    os.makedirs(BUILD_DIR, exist_ok=True)
    path = os.path.join(BUILD_DIR, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


class ModelInspectTest(unittest.TestCase):
    """完整人物模型（.dsh/tda/miku.pmx）：inspect 的计数须与**独立**严格解析器一致。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()          # 缺 ⇒ RequiredAssetMissing（红），不是 skip
        cls.strict = load_strict_parser()
        cls.process = run_mmdm("inspect", "--model", cls.model_path, "--format", "json")
        cls.stdout = cls.process.stdout
        cls.parsed = json.loads(cls.stdout)   # 合法性由 test_json_output_is_machine_readable 断言
        cls.model = cls.parsed["models"][0]
        with open(cls.model_path, "rb") as handle:
            cls.raw = handle.read()
        cls.independent = cls.strict.parse(cls.raw, os.path.basename(cls.model_path))

    def test_json_output_is_machine_readable(self):
        # stdout 必须整体就是一个 JSON 文档（票 08 的报告要消费它），不能掺 [INFO] 行。
        self.assertEqual(self.process.returncode, 0, "stderr=%r" % self.process.stderr)
        self.assertTrue(self.stdout.lstrip().startswith("{"))
        self.assertEqual(self.parsed["schema"], "mmdm.inspect/1")
        self.assertEqual(len(self.parsed["models"]), 1)

    def test_counts_match_the_independent_strict_parser(self):
        # 两个独立生产者：我们的 inspect（nanoem 读侧 + 我们自己的转换）vs
        # tools/pmx_strict_parser.py（只按声明宽度读、必须恰好停在 EOF、每个索引 < 段元素个数）。
        strict = self.independent
        self.assertEqual([], strict.errors, "严格解析器读不通这个模型：%s" % strict.errors[:2])
        self.assertEqual(len(self.raw), strict.end, "严格解析器没有恰好读到文件末尾")
        counts = self.model["counts"]
        for ours, theirs in (("vertices", "vertices"), ("indices", "indices"),
                             ("materials", "materials"), ("textures", "textures"),
                             ("bones", "bones"), ("morphs", "morphs"),
                             ("display_frames", "frames"), ("rigid_bodies", "rigid_bodies"),
                             ("joints", "joints"), ("soft_bodies", "soft_bodies")):
            self.assertEqual(counts[ours], strict.counts[theirs], "计数 %s 两边不一致" % ours)
        self.assertEqual(self.model["format"], "PMX 2.0")

    def test_source_bytes_are_kept_for_lossless_write(self):
        # 无损兼容的载体（ADR-0002 修订）：模型实例里必须留着读入时的原字节。
        self.assertEqual(self.model["source_byte_count"], len(self.raw))

    def test_rigid_body_transform_types_cover_the_three_pmx_modes(self):
        # 侦察报告把「刚体 transform type 的取值域」列为未决风险（它猜 nanoem 只认 1/2/3）。
        # 实测：这个模型的刚体取值全在 {0,1,2}，nanoem 一根都没拒（三种模式都出现）。
        types = [body["mode_byte"] for body in self.model["rigid_bodies"]]
        self.assertEqual(sorted(set(types)), [0, 1, 2])
        # 语义名也必须落在三种模式里（没有 unknown）
        self.assertNotIn("unknown", [body["mode"] for body in self.model["rigid_bodies"]])

    def test_bone_and_rigid_body_indices_are_in_range(self):
        """字段级的「取值域」这条**独立判据**保留：strict parser 逐字段校验索引范围。

        这是原来那份逐字段 oracle 里**能独立重做**的那一半（另一半要新工具，见模块头）。
        """
        strict = self.independent
        self.assertTrue(strict.ok, "严格解析器报了这个模型不干净：%s" % strict.errors[:2])
        bones = self.model["bones"]
        for bone in bones:
            parent = bone["parent"]
            if parent >= 0:
                self.assertLess(parent, len(bones), "bone '%s' 的父骨越界" % bone["name"])
            self.assertLess(bone["ik"]["target"], len(bones), "bone '%s' 的 IK 目标越界" % bone["name"])
            for joint in bone["ik"]["joints"]:
                self.assertLess(joint["bone"], len(bones), "bone '%s' 的 IK 链节越界" % bone["name"])
        bodies = self.model["rigid_bodies"]
        self.assertGreater(len(bodies), 0)
        for body in bodies:
            if body["bone"] >= 0:
                self.assertLess(body["bone"], len(bones), "rigid body '%s' 的宿主骨越界" % body["name"])
            body_bone = body["bone"]
            self.assertTrue(-1 <= body_bone < len(bones), body["name"])
        for entry in self.model["joints"]:
            for side in ("rigid_body_a", "rigid_body_b"):
                self.assertLess(entry[side], len(bodies), "joint '%s' 的 %s 越界" % (entry["name"], side))

    def test_text_format_dumps_the_scene_structure(self):
        process = run_mmdm("inspect", "--model", self.model_path)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        out = process.stdout
        self.assertIn("[OK] inspect", out)
        self.assertIn("bones %d" % self.model["counts"]["bones"], out)
        self.assertIn("rigid bodies %d" % self.model["counts"]["rigid_bodies"], out)
        self.assertIn("joints %d" % self.model["counts"]["joints"], out)
        self.assertIn("'全ての親'", out)          # 骨名真的打出来了
        self.assertIn("rigid_body[0]", out)
        self.assertIn("joint[0]", out)
        self.assertIn("morph '", out)

    def test_missing_file_exits_nonzero_with_fail(self):
        process = run_mmdm("inspect", "--model",
                           os.path.join(os.path.dirname(self.model_path), "does-not-exist.pmx"))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stderr)
        self.assertNotIn("Traceback", process.stderr)

    def test_unknown_format_is_rejected(self):
        process = run_mmdm("inspect", "--model", self.model_path, "--format", "yaml")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("[FAIL]", process.stderr + process.stdout)


class MalformedPmxTest(unittest.TestCase):
    """截断/损坏的文件必须报错并以非零码退出，**不崩溃**（issue 03 验收项）。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        with open(cls.model_path, "rb") as handle:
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
