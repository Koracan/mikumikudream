#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13：入库的四份自造样机真值（assets/oracle/<sample>/）的可提交性守门。

这条测试守的是**数据身份**，不是数值快照：
  1. 四个 oracle.jsonl 的 sha256 与 status.json 记账一致（换一个字节就红）；
  2. provenance.json 里的模型/动作 sha256 与 assets/fixtures/ 里的**实际文件**一致
     —— 这是 ADR-0005 允许"自造样机真值进仓库"的**前提**：真值必须真的是"这份样机跑出来的"。
     样机被重新生成（如 t02c）而真值没重采时，这条会红 —— 那正是应该红的时候；
  3. status.json 的 collected=true 只表示"仓库里有真值"，默认路径 assets/oracle/oracle.jsonl
     仍然不存在（第三方 hutao 样本不得入库）⇒ 不带 --oracle 的 h2_compare 必须仍是 rc=3；
  4. 结构自检：帧号从 0 连续、每帧每骨恰好一条、m 是 16 个数、旋转块正交归一；
     并且 single-leg-ik 的 FK 腿链骨长等于 PMX 静置骨长（0.33/0.34/0.1616）
     —— 这条同时证明了"平移确实落在 3/7/11"（布局错了这个距离就不是常数）。
"""
import hashlib
import json
import math
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ORACLE = os.path.join(ROOT, "assets", "oracle")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MANIFEST_SHA256 = "4bda8ad7b43340bc0b737f3d9975d7fbc596fe5387a1779f67617396f5959eac"

# sample -> (oracle.jsonl sha256, 末帧, 骨数, 样本数)
SAMPLES = {
    "single-body-drop": ("92538a98353bcc119bb79ac42b73c4f164dcf7e5bda511f203cdaa66cb3ee8ed", 30, 3, 93),
    "single-joint-pendulum": ("d74b78d5af28d20b026c47171ae4842eda2fcdc396f84f12a75353587ade4455", 40, 4, 164),
    "single-leg-ik": ("885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2", 30, 6, 186),
    "chain-hang": ("3f348c18492fb9e67e3565c602ff24ac3d3cc39e2c81da8a29c7e6e57782487b", 60, 7, 427),
}


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_rows(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            rows.append(json.loads(line))
    return rows


class OracleSampleFilesTest(unittest.TestCase):
    def test_oracle_bytes_are_the_recorded_ones(self):
        for sample, (sha, end, bones, count) in SAMPLES.items():
            path = os.path.join(ORACLE, sample, "oracle.jsonl")
            self.assertTrue(os.path.exists(path), "缺真值文件：%s" % path)
            self.assertEqual(sha256_of(path), sha, "%s 的字节与记账不一致" % sample)
            rows = load_rows(path)
            self.assertEqual(len(rows), count, "%s 样本数" % sample)
            frames = sorted({row["frame"] for row in rows})
            self.assertEqual(frames, list(range(end + 1)), "%s 帧号必须是 0..%d 连续" % (sample, end))
            self.assertEqual(len({row["bone"] for row in rows}), bones, "%s 骨数" % sample)

    def test_provenance_pins_the_very_fixtures_in_this_repo(self):
        self.assertEqual(sha256_of(os.path.join(FIXTURES, "manifest.json")), MANIFEST_SHA256,
                         "样机 manifest 变了：真值可能已经不是这份样机采的，必须重采或重核")
        for sample, (_, end, _, count) in SAMPLES.items():
            provenance = json.load(open(os.path.join(ORACLE, sample, "provenance.json"), encoding="utf-8"))
            self.assertIs(provenance["collected"], True)
            self.assertEqual(provenance["frames"], {"start": 0, "end": end})
            self.assertEqual(provenance["samples"], count)
            self.assertEqual(provenance["sample"], sample)
            for kind, suffix in (("model", ".pmx"), ("motion", ".vmd")):
                record = provenance[kind]["0"] if "0" in provenance[kind] else provenance[kind]
                fixture = os.path.join(FIXTURES, sample + suffix)
                self.assertEqual(os.path.basename(record["path"].replace("\\", "/")), sample + suffix)
                self.assertEqual(record["sha256"], sha256_of(fixture),
                                 "%s 的%s sha256 与 assets/fixtures/ 里的实际文件不一致" % (sample, kind))
            self.assertIn("3/7/11", provenance["matrix_layout"])

    def test_collected_flag_does_not_imply_a_default_oracle(self):
        status = json.load(open(os.path.join(ORACLE, "status.json"), encoding="utf-8"))
        self.assertIs(status["collected"], True)
        self.assertIs(status.get("default_oracle_missing"), True)
        # 第三方模型样本（hutao）不得入库 ⇒ 默认单文件路径必须仍然不存在
        self.assertFalse(os.path.exists(os.path.join(ORACLE, "oracle.jsonl")),
                         "assets/oracle/oracle.jsonl 被创建了：第三方模型资产不得入库（ADR-0005）")
        recorded = {entry["sample"]: entry["sha256"] for entry in status["collected_samples"]}
        self.assertEqual(recorded, {s: v[0] for s, v in SAMPLES.items()})

    def test_matrices_are_well_formed_and_translation_is_at_3_7_11(self):
        for sample in SAMPLES:
            rows = load_rows(os.path.join(ORACLE, sample, "oracle.jsonl"))
            worst = 0.0
            for row in rows:
                self.assertEqual(len(row["m"]), 16)
                block = [row["m"][0], row["m"][1], row["m"][2],
                         row["m"][4], row["m"][5], row["m"][6],
                         row["m"][8], row["m"][9], row["m"][10]]
                for i in range(3):
                    worst = max(worst, abs(sum(block[3*i+k] ** 2 for k in range(3)) - 1.0))
                    for j in range(i + 1, 3):
                        worst = max(worst, abs(sum(block[3*i+k] * block[3*j+k] for k in range(3))))
            self.assertLess(worst, 1e-5, "%s 的旋转块不是正交归一：%.2e" % (sample, worst))
        # single-leg-ik 的 FK 腿链是刚体：世界距离必须等于 PMX 静置骨长（布局错了就不是常数）
        rows = load_rows(os.path.join(ORACLE, "single-leg-ik", "oracle.jsonl"))
        by = {(row["frame"], row["bone"]): row["m"] for row in rows}
        for child, parent, rest in (("左ひざ", "左足", 0.33), ("左足首", "左ひざ", 0.34),
                                    ("左つま先", "左足首", 0.1616)):
            worst = 0.0
            for frame in range(31):
                a, b = by[(frame, parent)], by[(frame, child)]
                worst = max(worst, abs(math.dist([a[3], a[7], a[11]], [b[3], b[7], b[11]]) - rest))
            self.assertLess(worst, 1e-3, "%s←%s 的跨帧骨长不是常数（平移可能不在 3/7/11）" % (child, parent))


if __name__ == "__main__":
    unittest.main()
