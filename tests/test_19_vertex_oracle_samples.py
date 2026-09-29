#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19：入库的**顶点级**真值（7 次采集）的可提交性 + 语义守门。

守的仍然是**数据身份 + 已实测的语义**，不是随手挑的快照：
  1. 24 个文件（8 目录 × oracle.jsonl/oracle.vertices.jsonl/provenance.json；第 8 个目录 = 票 48 的
     `sdef-skin`）的 sha256 与
     status.json 的记账**双向**一致；
  2. **provenance 钉住了样机本身**：逐条断言 provenance 里每个 model/motion 的 path 存在 +
     sha256 等于 assets/fixtures/ 的实际文件（ADR-0005 允许入库的前提）。
     这条**不该**因为「样机集合变多」而红 —— manifest 摘要只当诊断量（见 `oracle_common`；
     本条原来也钉了 `MANIFEST_SHA256`，是同一处根因的第二份）；
  3. **buffer 下标 ≡ PMX 顶点号**：single-leg-ik 的两份 mode=all 真值里 24 个顶点**只有 2 个不同**；
  4. **世界位移 ≠ 形态偏移**（README「使用须知」第 1 条）：那 2 个不同顶点的位移是
     (0,+0.05,0) 与 (0,+0.04,0) —— 后者是形态偏移 (0,-0.05,0) 经**多骨权重混合**后的结果
     （等效 ×0.8 且反向）；单骨(w=1)的顶点 0 才是逐位相等；
  5. **运行间噪声 = 0**：chain-hang-vertex-0 与 -0-another 三个文件**逐字节相同**；
     因此 chain-hang-vertex-1 与 -0 的差异（骨矩阵 sha 就不同）是**状态差**，不是噪声。
"""
import json
import os
import tempfile
import unittest

import oracle_common as oc

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()

RUNS = {
    # run 目录: (样机, 顶点配置 mode, 顶点样本数, vertices_sha256)
    "chain-hang-vertex-0": ("chain-hang", "indices", 2,
                            "668081e8411c87b5da38bf5c4381e4cac76dba39a0c49e9a35407db06b3c41b4"),
    "chain-hang-vertex-0-another": ("chain-hang", "indices", 2,
                                    "668081e8411c87b5da38bf5c4381e4cac76dba39a0c49e9a35407db06b3c41b4"),
    "chain-hang-vertex-1": ("chain-hang", "indices", 2,
                            "7f8be905ae09eb03891f5fb8f5b662567d3dc669d79e18c0b3e95be56a8aa93f"),
    "single-leg-ik-vertex-0": ("single-leg-ik", "indices", 2,
                               "6bffbd714ba9269a648a931c9eed163e85dfd1e0db686cdd7f779642405ce7cd"),
    "single-leg-ik-vertex-1": ("single-leg-ik", "indices", 2,
                               "bbf049c5248a73cadcfdcbaec2ce84c15578a2d99de3c0bda38dec8227a90655"),
    "single-leg-ik-vertex-full-0": ("single-leg-ik", "all", 24,
                                    "62098fd527ab7bbaed0fa423ab379556f19778fda1f916c221d0ac4c78ada6fe"),
    "single-leg-ik-vertex-full-1": ("single-leg-ik", "all", 24,
                                    "a2cccf13427e62fa3a4a53b5a43c97c107f032279fe7a75ba01d1b18e4dd461c"),
}

# ★ 票 48 的**顶点级**那一份（sdef-skin）★ 它**不进**上面那张 RUNS 表：那张表按「只采帧 0」的结构逐条
# 断言（frames == {start:0,end:0}、indices == [0,5] 或全 24、骨架 7/6 行…），而 sdef-skin 是
# **帧 0..40 的连续窗口**（24 顶点 × 41 帧 = 984 样本）⇒ 结构与它不同，硬塞进去会把那些断言变成错的。
# 它的**集合钉子**在下面（保持「恰好相等」的强度）；它的独立生产者是
# tests/test_14_sdef_real_spherical_deform.py（数值锚点）与 tests/test_48_ingest_witnesses.py（普查 + 逐字节副本）。
EXTRA_VERTEX_RUNS = {
    "sdef-skin": {"sample": "sdef-skin", "samples": 984, "mode": "all", "frames": "0..40",
                  "vertices_sha256": "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa",
                  "oracle_sha256": "67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0",
                  "provenance_sha256": "8d801e7b005fab0cdee39fce589a580c8597d135708f2417b8857293877fbdf7"},
}


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class VertexOracleSampleTest(unittest.TestCase):
    def test_bytes_match_status_and_provenance_pins_the_fixtures(self):
        status = json.load(open(os.path.join(ORACLE, "status.json"), encoding="utf-8"))
        recorded = {entry["run"]: entry for entry in status["collected_vertex_samples"]}
        # ★ 计数钉子（票 48 更新）：从 RUNS（7 次）变成 RUNS ∪ EXTRA_VERTEX_RUNS（8 次，+ sdef-skin）★
        #   仍然是**恰好相等**（不是「至少包含」）：少记一条、多记一条都要红。
        self.assertEqual(set(recorded), set(RUNS) | set(EXTRA_VERTEX_RUNS),
                         "status.json 的顶点记账与用例表不一致")
        for run, (sample, mode, samples, vertices_sha) in RUNS.items():
            directory = os.path.join(ORACLE, run)
            self.assertEqual(sha256_of(os.path.join(directory, "oracle.vertices.jsonl")), vertices_sha, run)
            self.assertEqual(recorded[run]["vertices_sha256"], vertices_sha)
            for name, key in (("oracle.jsonl", "oracle_sha256"), ("provenance.json", "provenance_sha256")):
                self.assertEqual(sha256_of(os.path.join(directory, name)), recorded[run][key], "%s/%s" % (run, name))
            provenance = json.load(open(os.path.join(directory, "provenance.json"), encoding="utf-8"))
            self.assertIs(provenance["collected"], True)
            self.assertEqual(provenance["sample"], sample)
            self.assertEqual(provenance["frames"], {"start": 0, "end": 0})
            self.assertEqual(provenance["vertices"]["mode"], mode)
            self.assertEqual(provenance["vertices"]["samples"], samples)
            self.assertEqual(provenance["vertices"]["file"], "oracle.vertices.jsonl")
        # ★ 票 48 的那一份（sdef-skin）：三个 sha256 与样本数逐条对上（第 1 条的"恰好"靠集合 + 这里）★
        for run, want in EXTRA_VERTEX_RUNS.items():
            directory = os.path.join(ORACLE, run)
            for key in ("sample", "samples", "mode", "frames"):
                self.assertEqual(recorded[run][key], want[key], "%s 的 status 记账 %s" % (run, key))
            for key, filename in (("vertices_sha256", "oracle.vertices.jsonl"),
                                  ("oracle_sha256", "oracle.jsonl"),
                                  ("provenance_sha256", "provenance.json")):
                self.assertEqual(sha256_of(os.path.join(directory, filename)), want[key], "%s/%s" % (run, filename))
                self.assertEqual(recorded[run][key], want[key], "%s 的 %s 记账" % (run, key))
            rows = load_rows(os.path.join(directory, "oracle.vertices.jsonl"))
            self.assertEqual(len(rows), want["samples"], "%s 的顶点样本数 != 记账" % run)
            self.assertEqual(sorted({row["frame"] for row in rows}), list(range(41)), "%s 的帧号必须是 0..40" % run)
        # ★ 逐条断言（原先是钉 manifest 摘要的常量断言）★
        problems, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(problems, [], "provenance 没有钉住仓库里的样机文件：\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "一条 provenance 记录都没检查到 ⇒ 这条断言是空的")
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        checked_runs = {os.path.basename(os.path.dirname(p)) for p in oc.iter_provenance_files(ORACLE)}
        self.assertTrue(set(RUNS) <= checked_runs, "顶点级那 7 次采集必须也在被检查的 provenance 里")

    def test_a_tampered_provenance_sha256_is_caught(self):
        """反证（能红）：临时副本上改一个 hex 字符 ⇒ 必须报问题（不动仓库文件）。"""
        self.assertEqual(oc.check_all_provenances(ORACLE, FIXTURES)[0], [], "正对照：真文件必须干净")
        with tempfile.TemporaryDirectory() as tmp:
            root, target = oc.make_tampered_oracle_root(os.path.join(tmp, "tampered"), mode="sha")
            provenance = json.load(open(target, encoding="utf-8"))
            self.assertTrue(oc.provenance_pins(provenance), "临时副本里应当有 model/motion 记录")
            problems, _, _ = oc.check_all_provenances(root, FIXTURES)
            self.assertEqual(len(problems), 1, "改一个 hex 字符必须恰好报一条问题：%s" % problems)
            self.assertIn("不命中", problems[0])

    def test_a_grown_fixture_set_does_not_fail_this_check(self):
        """正向：新增样机（不在任何 provenance 里）**不准**让这条用例红。"""
        baseline = oc.fixture_census(ORACLE, FIXTURES)
        base_checked = oc.check_all_provenances(ORACLE, FIXTURES)[1]
        print(oc.census_message(baseline))
        with tempfile.TemporaryDirectory() as tmp:
            grown = oc.make_grown_fixtures(os.path.join(tmp, "fixtures"), extra=12)
            census = oc.fixture_census(ORACLE, grown)
            problems, checked, _ = oc.check_all_provenances(ORACLE, grown)
            self.assertEqual(problems, [], "样机集合长大不该让逐条断言红：%s" % problems)
            self.assertEqual(census["samples_on_disk"], baseline["samples_on_disk"] + 24)
            self.assertGreaterEqual(len(census["without_provenance"]), 12)
            self.assertEqual(checked, base_checked)

    def test_manifest_census_is_diagnostic_only(self):
        census = oc.fixture_census(ORACLE, FIXTURES)
        print("manifest sha256 = %s（%d 条记录）—— **不是**判据" % (
            census.get("manifest_sha256"), census.get("manifest_fixtures")))
        for line in oc.diagnostics_for_other_provenances(ORACLE, FIXTURES):
            print("诊断（不参与断言）：" + line)
        self.assertTrue(os.path.exists(os.path.join(FIXTURES, "manifest.json")))

    def test_record_shape_and_buffer_semantics(self):
        for run, (_, mode, samples, _) in RUNS.items():
            rows = load_rows(os.path.join(ORACLE, run, "oracle.vertices.jsonl"))
            self.assertEqual(len(rows), samples, run)
            expected_indices = [0, 5] if mode == "indices" else list(range(24))
            self.assertEqual([row["vertex"] for row in rows], expected_indices, run)
            for row in rows:
                self.assertEqual(row["frame"], 0)
                self.assertEqual(row["buffer"], 0, "本样机只有 1 个顶点缓冲：buf 必须恒为 0")
                self.assertEqual(len(row["p"]), 3)
            skeleton = load_rows(os.path.join(ORACLE, run, "oracle.jsonl"))
            self.assertEqual({row["frame"] for row in skeleton}, {0})
            self.assertEqual(len(skeleton), 7 if run.startswith("chain-hang") else 6)

    def test_buffer_index_is_the_pmx_vertex_number_and_world_differs_from_morph(self):
        full0 = {row["vertex"]: row["p"] for row in load_rows(os.path.join(ORACLE, "single-leg-ik-vertex-full-0", "oracle.vertices.jsonl"))}
        full1 = {row["vertex"]: row["p"] for row in load_rows(os.path.join(ORACLE, "single-leg-ik-vertex-full-1", "oracle.vertices.jsonl"))}
        self.assertEqual(len(full0), len(full1), "两份全缓冲必须覆盖同一批顶点")
        differing = [v for v in full0 if full0[v] != full1[v]]
        # 形态表（single-leg-ik.pmx 的 テスト押上）只有两个顶点有偏移 ⇒ 只有这两个能动
        self.assertEqual(sorted(differing), [0, 5],
                         "只有 PMX 形态表里列出的顶点能动；别的顶点动了说明 buffer 下标 != PMX 顶点号")
        delta0 = [round(full1[0][k] - full0[0][k], 6) for k in range(3)]
        delta5 = [round(full1[5][k] - full0[5][k], 6) for k in range(3)]
        self.assertEqual(delta0, [0.0, 0.05, 0.0], "顶点 0 是单骨权重 w=1 ⇒ 世界位移逐位等于形态偏移")
        # 顶点 5 是 4 骨权重：形态偏移 (0,-0.05,0) 被混合成 (0,+0.04,0) —— 缩放 0.8 且反向
        self.assertEqual(delta5, [0.0, 0.04, 0.0], "多骨权重的顶点：世界位移 != 形态偏移（见 README 使用须知）")
        self.assertNotEqual(delta5[1], -0.05,
                            "如果这条成立了，说明世界位移 == 形态偏移，README 的使用须知要重写")

    def test_repeat_run_is_bit_identical_so_differences_are_state_not_noise(self):
        a, b = os.path.join(ORACLE, "chain-hang-vertex-0"), os.path.join(ORACLE, "chain-hang-vertex-0-another")
        for name in ("oracle.jsonl", "oracle.vertices.jsonl"):
            self.assertEqual(sha256_of(os.path.join(a, name)), sha256_of(os.path.join(b, name)),
                             "同一条链同一配置重采必须逐字节相同（噪声 0）：%s" % name)
        c = os.path.join(ORACLE, "chain-hang-vertex-1")
        self.assertNotEqual(sha256_of(os.path.join(a, "oracle.jsonl")), sha256_of(os.path.join(c, "oracle.jsonl")),
                            "chain-hang-vertex-1 与 -0 的骨矩阵不同 ⇒ 两次采集的物理状态不同（不是噪声）")


if __name__ == "__main__":
    unittest.main()
