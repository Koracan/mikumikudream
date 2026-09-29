#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13：入库的四份自造样机真值（assets/oracle/<sample>/）的可提交性守门。

这条测试守的是**数据身份**，不是数值快照：
  1. 四个 oracle.jsonl 的 sha256 与 status.json 记账一致（换一个字节就红）；
  2. **provenance 钉住了样机本身**：逐条断言 provenance 里每个 model/motion 的
     `path` 在 assets/fixtures/ 里存在、`sha256` 等于实际文件 ——
     这是 ADR-0005 允许「自造样机真值进仓库」的**前提**：真值必须真的是「这份样机跑出来的」。
     样机被重新生成（如 t02c）而真值没重采时，这条会红 —— 那正是应该红的时候。
     **它不该因为「样机集合变多」而红**：manifest 摘要只当诊断量打印（见 `oracle_common`）。
  3. status.json 的 collected=true 只表示「仓库里有真值」，默认路径 assets/oracle/oracle.jsonl
     仍然不存在（第三方 那份第三方模型见证 样本不得入库）⇒ 不带 --oracle 的 h2_compare 必须仍是 rc=3；
  4. 结构自检：帧号从 0 连续、每帧每骨恰好一条、m 是 16 个数、旋转块正交归一；
     并且 single-leg-ik 的 FK 腿链骨长等于 PMX 静置骨长（0.33/0.34/0.1616）
     —— 这条同时证明了「平移确实落在 3/7/11」（布局错了这个距离就不是常数）。

### 历史（这次改的对象）
原来这里钉的是 `MANIFEST_SHA256 = "4bda8ad7…"`（`assets/fixtures/manifest.json` 的摘要）。
采集资源那批把 manifest 从 15 条加到 27 条（**既有样机一个字节没变**）⇒ 那条断言**假红**。
它钉错了对象：钉的是「样机集合永不增长」，想表达的却是「provenance 钉住了真实存在的样机文件」。
现在：逐条断言（第 2 条）+ 反证（被改一个 hex 字符必须红）+ 正向（样机集合长大不影响通过）。
"""
import json
import math
import os
import tempfile
import unittest

import oracle_common as oc

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()

# sample -> (oracle.jsonl sha256, 末帧, 骨数, 样本数)
SAMPLES = {
    "single-body-drop": ("92538a98353bcc119bb79ac42b73c4f164dcf7e5bda511f203cdaa66cb3ee8ed", 30, 3, 93),
    "single-joint-pendulum": ("d74b78d5af28d20b026c47171ae4842eda2fcdc396f84f12a75353587ade4455", 40, 4, 164),
    "single-leg-ik": ("885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2", 30, 6, 186),
    "chain-hang": ("3f348c18492fb9e67e3565c602ff24ac3d3cc39e2c81da8a29c7e6e57782487b", 60, 7, 427),
}

# ★ 票 28 往 status.json 的 collected_samples 里补的两份「-nocam」干净 IK 真值（collect2，各 186 样本）★
# 这里只记那条**计数钉子**（collected_samples 的样本集合）需要的东西：oracle.jsonl 的 sha256。
# 这两份自己的结构、/1 两代形状、pin、以及「MMD 读到了 IK-off 轨」的语义断言在
# tests/test_28_clean_ik_truth_ingest.py（那里是它们的独立生产者）；本文件只把**集合**钉死。
NOCAM_SAMPLES = {
    "ikon-nocam": "885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2",
    "ikoff-nocam": "c5fdeb2e5b4388f1cae48fa82782e168ef54f3c1d01ade8951625bb8498a490d",
}

# ★ 票 48 往 status.json 的 collected_samples 里补的**第三类**一份（.dsh/ground/collect/append-translate/out
#   ⇒ assets/oracle/append-translate/，155 样本 = 5 骨 × 31 帧，**骨骼级**）★
# 同票 28 的口径：这里只记那条**计数钉子**（collected_samples 的样本集合）需要的东西 —— oracle.jsonl 的
# sha256。它的结构、/1 形状与「MMD 把付与親的**动画平移**传给 移動付与 子骨」的语义断言在
# tests/test_c3_append_translate.py 与 tests/test_48_ingest_witnesses.py（那里是它的独立生产者）。
APPEND_TRANSLATE_SAMPLES = {
    "append-translate": "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792",
}

# ★ 票 58 往 status.json 的 collected_samples 里补的**第四类**一份（.dsh/ground/collect/t11-two-key-attribution/out
#   ⇒ assets/oracle/t11-two-key-attribution/，186 样本 = 6 骨 × 31 帧，**骨骼级**）★
# 同票 28/48 的口径：这里只记那条**计数钉子**（collected_samples 的样本集合）需要的东西 —— oracle.jsonl 的
# sha256。它的结构、**第一份 /2 provenance** 的形状、pin、以及「区间曲线归右端点 == 真 MMD」的语义断言在
# tests/test_58_real_mmd_attribution.py（那里是它的独立生产者）。
T11_ATTRIBUTION_SAMPLES = {
    "t11-two-key-attribution": "2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2",
}


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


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

    def test_every_provenance_pin_points_at_a_real_fixture_file(self):
        """★ 本条是修好的断言：**逐条** provenance 记录断言 path 存在 + sha256 命中。★"""
        problems, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(problems, [], "provenance 没有钉住仓库里的样机文件：\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "一条 provenance 记录都没检查到 ⇒ 这条断言是空的")
        paths = oc.iter_provenance_files(ORACLE)
        self.assertEqual(files, len(paths))
        counts = [(os.path.basename(os.path.dirname(p)), len(oc.provenance_pins(json.load(open(p, encoding="utf-8")))))
                  for p in paths]
        self.assertEqual(checked, sum(count for _, count in counts), "检查过的记录数要对得上")
        thin = [name for name, count in counts if count < 2 and name != "synthetic"]
        self.assertEqual(thin, [], "这些 provenance 一条 model/motion 都没钉住（真值记账漏了）：%s" % thin)
        # ★ 票 01：把门槛**找过哪些字段、解析出哪些文件**打出来（失败时一眼看出它查了什么），
        # 并顺手过一遍输入记账的门槛（/2 才判；这 12 份是 /1 的历史记账 ⇒ 不报问题，见
        # tests/test_27_collect_semantics.py::InputGateReadSideTest 的反证）。
        gate_problems = []
        for path in paths:
            provenance = oc.load_json(path)
            source = os.path.basename(os.path.dirname(path))
            for line in oc.diagnostics_for_provenance_gate(provenance, FIXTURES, source=source):
                print("[GATE] " + line)
            gate_problems += oc.check_provenance_inputs(provenance, source=source)
        self.assertEqual(gate_problems, [], "输入记账的门槛报问题了：\n  " + "\n  ".join(gate_problems))

    def test_a_tampered_provenance_sha256_is_caught(self):
        """反证（能红）：临时副本上改一个 hex 字符 / 指向不存在的文件 / 抹掉 sha ⇒ 必须报问题。"""
        good, _, _ = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(good, [], "正对照：真文件必须是干净的")
        with tempfile.TemporaryDirectory() as tmp:
            for mode, hint in (("sha", "不命中"), ("missing", "没有"), ("truncated", "不完整")):
                root, _ = oc.make_tampered_oracle_root(os.path.join(tmp, mode), mode=mode)
                problems, _, _ = oc.check_all_provenances(root, FIXTURES)
                self.assertTrue(problems, "%s 模式被改了却没问题 ⇒ 这条反证是废的" % mode)
                self.assertIn(hint, problems[0], "问题信息要说清是什么不通：%s" % problems[0])

    def test_a_grown_fixture_set_does_not_fail_this_check(self):
        """正向：样机集合长大（新增样机不在任何 provenance 里）**不准**让这条用例红。"""
        baseline = oc.fixture_census(ORACLE, FIXTURES)
        base_checked = oc.check_all_provenances(ORACLE, FIXTURES)[1]
        print(oc.census_message(baseline))
        with tempfile.TemporaryDirectory() as tmp:
            grown = oc.make_grown_fixtures(os.path.join(tmp, "fixtures"), extra=12)
            census = oc.fixture_census(ORACLE, grown)
            problems, checked, _ = oc.check_all_provenances(ORACLE, grown)
            self.assertEqual(problems, [], "样机集合长大不该让逐条断言红：%s" % problems)
            self.assertEqual(census["samples_on_disk"], baseline["samples_on_disk"] + 24,
                             "临时样机根应当多出 12 份样机（每份 .pmx + .vmd）")
            self.assertGreaterEqual(len(census["without_provenance"]), 12,
                                    "新增的 12 份样机不该出现在任何 provenance 里")
            self.assertEqual(checked, base_checked, "被检查的 provenance 记录数应当与样机集合大小无关")

    def test_manifest_census_is_diagnostic_only(self):
        """manifest 摘要**只是诊断量**：样机集合变了本身不是失败。"""
        manifest_path = os.path.join(FIXTURES, "manifest.json")
        self.assertTrue(os.path.exists(manifest_path), "样机 manifest 应当存在：%s" % manifest_path)
        manifest = json.load(open(manifest_path, encoding="utf-8"))
        self.assertIsInstance(manifest.get("fixtures"), list)
        self.assertGreater(len(manifest["fixtures"]), 0)
        census = oc.fixture_census(ORACLE, FIXTURES)
        print("manifest sha256 = %s（%d 条记录）" % (census.get("manifest_sha256"), census.get("manifest_fixtures")))
        print("★ 这个摘要**不是**判据：它随「样机集合变大」变化，而那**不是**失败"
              "（真值只对已采集的样机存在）。★")
        for line in oc.diagnostics_for_other_provenances(ORACLE, FIXTURES):
            print("诊断（不参与断言）：" + line)

    def test_provenance_structure_of_the_four_skeleton_samples(self):
        for sample, (_, end, _, count) in SAMPLES.items():
            provenance = json.load(open(os.path.join(ORACLE, sample, "provenance.json"), encoding="utf-8"))
            self.assertIs(provenance["collected"], True)
            self.assertEqual(provenance["frames"], {"start": 0, "end": end})
            self.assertEqual(provenance["samples"], count)
            self.assertEqual(provenance["sample"], sample)
            self.assertIn("3/7/11", provenance["matrix_layout"])
            names = {os.path.basename(str(path).replace("\\", "/"))
                     for _, path, _ in oc.provenance_pins(provenance)}
            self.assertEqual(names, {sample + ".pmx", sample + ".vmd"}, "%s 的 provenance 钉的文件不对" % sample)

    def test_collected_flag_does_not_imply_a_default_oracle(self):
        status = json.load(open(os.path.join(ORACLE, "status.json"), encoding="utf-8"))
        self.assertIs(status["collected"], True)
        self.assertIs(status.get("default_oracle_missing"), True)
        # 第三方模型样本（那份第三方模型见证）不得入库 ⇒ 默认单文件路径必须仍然不存在
        self.assertFalse(os.path.exists(os.path.join(ORACLE, "oracle.jsonl")),
                         "assets/oracle/oracle.jsonl 被创建了：第三方模型资产不得入库（ADR-0005）")
        recorded = {entry["sample"]: entry["sha256"] for entry in status["collected_samples"]}
        # ★ 计数钉子（票 58 更新）：collected_samples 从 7 份变 **8** 份（+ collect/t11-two-key-attribution）★
        #   仍然是**恰好相等**（不是「至少包含」）：少记一条、多记一条、任何一个 sha 变了都要红。
        #   旧值（票 48）= 上面这 7 份；新值 = 下面这 8 份（原来那 7 份 + 票 58 的 1 份）。
        expected = {sample: item[0] for sample, item in SAMPLES.items()}
        expected.update(NOCAM_SAMPLES)
        expected.update(APPEND_TRANSLATE_SAMPLES)
        expected.update(T11_ATTRIBUTION_SAMPLES)
        self.assertEqual(recorded, expected)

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
