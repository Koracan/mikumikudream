#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19：入库的**顶点级**真值（7 次采集）的可提交性 + 语义守门。

守的仍然是**数据身份 + 已实测的语义**，不是随手挑的快照：
  1. 21 个文件（7 目录 × oracle.jsonl/oracle.vertices.jsonl/provenance.json）的 sha256 与
     status.json 的记账**双向**一致；provenance 里的 pmx/vmd sha256 == assets/fixtures/ 实际文件
     （ADR-0005 允许入库的前提，样机一变这条就红）；
  2. **buffer 下标 ≡ PMX 顶点号**：single-leg-ik 的两份 mode=all 真值里 24 个顶点**只有 2 个不同**。
  3. **世界位移 ≠ 形态偏移**（README「使用须知」第 1 条）：那 2 个不同顶点的位移是
     (0,+0.05,0) 与 (0,+0.04,0) —— 后者是形态偏移 (0,-0.05,0) 经**多骨权重混合**后的结果
     （等效 ×0.8 且反向），所以断言 `Δv5 == -0.8 * (-0.05)` 而不是 `Δv5 == 形态偏移`；
     单骨(w=1)的顶点 0 才是逐位相等。
  4. **运行间噪声 = 0**：chain-hang-vertex-0 与 -0-another 三个文件**逐字节相同**；
     因此 chain-hang-vertex-1 与 -0 的差异（骨矩阵 sha 就不同）是**状态差**，不是噪声。
"""
import hashlib
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ORACLE = os.path.join(ROOT, "assets", "oracle")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MANIFEST_SHA256 = "4bda8ad7b43340bc0b737f3d9975d7fbc596fe5387a1779f67617396f5959eac"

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


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class VertexOracleSampleTest(unittest.TestCase):
    def test_bytes_match_status_and_provenance_pins_the_fixtures(self):
        self.assertEqual(sha256_of(os.path.join(FIXTURES, "manifest.json")), MANIFEST_SHA256)
        status = json.load(open(os.path.join(ORACLE, "status.json"), encoding="utf-8"))
        recorded = {entry["run"]: entry for entry in status["collected_vertex_samples"]}
        self.assertEqual(set(recorded), set(RUNS), "status.json 的顶点记账与用例表不一致")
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
            self.assertEqual(provenance["model"]["0"]["sha256"], sha256_of(os.path.join(FIXTURES, sample + ".pmx")),
                             "%s 的 pmx 与 assets/fixtures/ 里的实际文件不一致" % run)
            self.assertEqual(provenance["motion"]["sha256"], sha256_of(os.path.join(FIXTURES, sample + ".vmd")),
                             "%s 的 vmd 与 assets/fixtures/ 里的实际文件不一致" % run)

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
                            "如果这条成立了，说明'世界位移 == 形态偏移'，README 的使用须知要重写")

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
