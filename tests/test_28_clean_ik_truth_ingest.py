#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 28：**干净 IK 真值**（collect2 的 `-nocam` 两份）入库后的守门 + 目录普查。

入库的是 `.dsh/ground/collect2/{ikon-nocam,ikoff-nocam}/out/{oracle.jsonl,provenance.json}`，
现在是 `assets/oracle/{ikon-nocam,ikoff-nocam}/`。本文件守六件事（**每条都配一条会失败的路**，
失败的路一律在临时目录 / 内存里做 —— 不动仓库字节）：

1. **目录普查（双向）**：`assets/oracle/**` 里有 `provenance.json` 的目录 ⇄ `status.json` 的
   `collected_samples` / `collected_vertex_samples` / `synthetic` **恰好相等**；每条记的
   `sha256` / `samples` / `frames` / `provenance_sha256` 与**实际字节、实际行数**一致
   （票 22 的「目录 census」就是这种形状）。
2. **样本数 == jsonl 行数**（Python **独立解析**，不信 `provenance["samples"]` 的自称）：
   帧号 0..30 连续、每帧 6 根骨恰好各一条、索引集合与 provenance 的 `bones` 声明一致、
   矩阵是 16 个数且旋转块正交归一。
3. **两代形状**：这两份是 `/1`（没有 `switches` / `vertex_stream`）⇒ 读侧必须判
   **UNKNOWN（未知）**，**不是** `None`、更不是「当时是关的」；它们的 `provenance_sha256`
   钉在 `status.json` 里 ⇒ 谁想悄悄升成 `/2`（或改一个字节）**先红**。
   > `oracle_common` 的 `/2` 必填项检查（`check_provenance_inputs`）对 `/1` **不适用**（按纪律，
   > 读侧不许拿今天的新纪律回溯判历史记账）—— 这两份的活门槛是**逐条 pin** + 上面那条普查。
4. **入库副本自给自足（换机器的意义）**：`motion` 的 basename 指向 `assets/fixtures/` 里**真实存在**
   且 sha256 命中的那份（= 采集时喂给 MMD 的那份字节）—— 这一条**不依赖** `.dsh/` 在不在。
5. **「只改了一处」可机器核对**：把入库 provenance 还原成采集当时的形状（`motion.path` 换回原值、
   删掉 `ingest` 块、按采集器自己的序列化重放）⇒ sha256 必须等于 `ingest.source_provenance_sha256`。
   采集现场在场时再补一次逐字节 `cmp`（`[INFO]` 打印，**不 skip**）。
6. **语义读数**（读的就是入库字节）：`ikoff-nocam` ⇒ 左ひざ / 左足首 / 左つま先 的世界平移**逐帧恒等**
   （每根骨 31 帧只有 1 个位置）；`ikon-nocam` ⇒ 左ひざ 相对帧 0 的最大位移 **0.611087566**。
   这两条合起来才是「真实 MMD **读到了**模型动作里的 IK 开关轨」的干净证据（带相机段的那几份做不到，
   见票 24/25）。
"""
import json
import math
import os
import shutil
import tempfile
import unittest

import ground_truth as gt  # noqa: E402 —— 真值现场定位的唯一实现（别在别处推导路径）
import oracle_common as oc
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

TOOLS = os.path.join(os.path.dirname(HERE), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()

# 票 28 入库的两份。目录名 == provenance["sample"] == .dsh/ground/collect2/<run>（1:1 可追溯）。
CLEAN_IK = {
    "ikon-nocam": {
        "what": "0 相机键 + IK 段**全 on**",
        "motion_fixture": "ik-toggle-on-nocam.vmd",
        "motion_sha256": "996e163ece356f12e553fe6303ce300c3ac7fd267ae63328a1dda7c3270b3a5c",
        "provenance_sha256": "fe62f642afd1ea246af8384b3cb93b78456547b6fb83b4aa704f943f8af0da27",
        "source_provenance_sha256": "8a3a724d706eecce2b56ec2f6b54293e4bf2224cbd14c7a3a5edddcff30cf2f8",
        "source_motion_basename": "ikon-nocam.vmd",
        "collected_at": "2026-09-28T03:40:00Z",
    },
    "ikoff-nocam": {
        "what": "0 相机键 + IK 段**全 off**（与上一份只差 3 个 IK 位）",
        "motion_fixture": "ik-toggle-off-nocam.vmd",
        "motion_sha256": "aabae791aaf44fdc0e8ef2e80a8670988ac76c6f7ac801a3872ecda81707d4ea",
        "provenance_sha256": "2ee64b196a398a29ec3bae0e624a55a50d1a31a26f1f14042b5f2f33eba3f507",
        "source_provenance_sha256": "ef1339979b7e6e668a6dc17e301c25247715b8e33714a8c0e8b781ae382eb6ed",
        "source_motion_basename": "ikoff-nocam.vmd",
        "collected_at": "2026-09-28T03:35:26Z",
    },
}

# 骨骼级普查（★ 票 58 更新：**旧名/旧值 = BONE_SAMPLES_AFTER_T48 = 7 份 / BONE_SAMPLE_ROWS_AFTER_T48 = 1397 行**
#   —— 那是"票 48 之后"的读数（1242 + 155）★）。新值 = 8 份 / 1583 行：票 58 把
#   .dsh/ground/collect/t11-two-key-attribution/out 入库成 assets/oracle/t11-two-key-attribution/
#   （186 样本 = 6 骨 × 31 帧，**骨骼级**）⇒ collected_samples 从 7 条变 8 条、1397 + 186 = 1583。
#   ★ 没有放宽：下面两条仍然断言**恰好相等**（少记一条 / 多记一条 / 改一个数都要红）★。
#   票 48 的 sdef-skin 是**顶点级**采集 ⇒ 按既有 7 次顶点采集的同一口径记进 collected_vertex_samples、
#   不进 collected_samples（见 test_19 与 test_48）。
BONE_SAMPLES_AFTER_T58 = 8
BONE_SAMPLE_ROWS_AFTER_T58 = 1583
# 这两份的样例形状（独立解析 jsonl 得到，与 provenance / status.json 互相钉）。
FRAMES = "0..30"
BONES_DECLARED = [0, 1, 2, 3, 4, 5]
BONE_NAMES = ("全ての親", "左つま先", "左ひざ", "左足", "左足首", "左足ＩＫ")
# 语义读数（相对帧 0 的最大世界平移；读的就是入库字节）。
IKON_KNEE_MAX_DISPLACEMENT = 0.611087566
LEG_CHAIN_BONES = ("左ひざ", "左足首", "左つま先")


def sha256_of_bytes(blob):
    return hashing.sha256_bytes(blob)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def positions_by_bone(rows):
    """{骨名: {帧: (x, y, z)}} —— 平移取 3/7/11（dump_bones 已转置，票 19 的约定）。"""
    out = {}
    for row in rows:
        out.setdefault(row["bone"], {})[row["frame"]] = (row["m"][3], row["m"][7], row["m"][11])
    return out


def max_displacement(points):
    """相对**最早那一帧**（帧号是 int，min 就是帧 0）的最大世界位移。"""
    base = points[min(points)]
    return max(math.dist(points[frame], base) for frame in points)


def reconstruct_source_provenance(provenance):
    """把入库 provenance 还原成**采集当时的字节**（「只改了一处」的机器核对）。

    只做两件事：把 motion.path 换回 ingest.motion_path_as_collected、删掉 ingest 块；
    然后用采集器自己的序列化重放（json.dumps(indent=2, ensure_ascii=False) + 末尾换行）。
    """
    ingest = provenance.get("ingest") or {}
    restored = json.loads(json.dumps(provenance, ensure_ascii=False))
    restored.pop("ingest", None)
    restored["motion"]["path"] = ingest.get("motion_path_as_collected")
    return (json.dumps(restored, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def census_problems(oracle_root, status):
    """status.json 的逐条记账 ⇄ oracle 根的实际内容（**双向**）。返回问题列表（空 = 通过）。

    这是**目录普查**，不是「读一遍文件就算过」：
      * 磁盘上有 provenance 的目录**必须**在 status.json 里记着（多一个没记账的目录 ⇒ 问题）；
      * status.json 记着的每一条**必须**在磁盘上（少一个 ⇒ 问题）；
      * sha256 / samples / frames / provenance_sha256 / vertices_sha256 与**实际字节、实际行数**一致。
    """
    problems = []
    bone = status.get("collected_samples") or []
    vertex = status.get("collected_vertex_samples") or []
    recorded = {entry.get("sample") for entry in bone} | {entry.get("run") for entry in vertex}
    recorded.add("synthetic")  # 合成对照也在同一个根下（它的 provenance 同样是记账）
    on_disk = {os.path.basename(os.path.dirname(path)) for path in oc.iter_provenance_files(oracle_root)}
    for name in sorted(on_disk - recorded):
        problems.append("目录里有 %s 的 provenance.json，但 status.json 没记它" % name)
    for name in sorted(recorded - on_disk):
        problems.append("status.json 记了 %s，但目录里没有 %s/provenance.json" % (name, name))

    for entry in bone:
        name = entry.get("sample")
        directory = os.path.join(oracle_root, str(name))
        jsonl = os.path.join(directory, "oracle.jsonl")
        if not os.path.isfile(jsonl):
            problems.append("%s：status.json 记了 oracle.jsonl，但文件不在（%s）" % (name, jsonl))
            continue
        if oc.sha256_of(jsonl) != entry.get("sha256"):
            problems.append("%s：oracle.jsonl 的实际 sha256 与记账不一致" % name)
        rows = load_rows(jsonl)
        if len(rows) != entry.get("samples"):
            problems.append("%s：记账 samples=%r，实际解析出 %d 行" % (name, entry.get("samples"), len(rows)))
        frames = sorted({row["frame"] for row in rows})
        actual = "%d..%d" % (frames[0], frames[-1]) if frames else "<空>"
        if actual != entry.get("frames"):
            problems.append("%s：记账 frames=%r，实际帧号是 %s" % (name, entry.get("frames"), actual))
        provenance_sha = entry.get("provenance_sha256")
        if provenance_sha:
            path = os.path.join(directory, "provenance.json")
            if not os.path.isfile(path) or oc.sha256_of(path) != provenance_sha:
                problems.append("%s：provenance.json 的 sha256 与记账不一致（有人改过这份历史记账？）" % name)

    for entry in vertex:
        run = entry.get("run")
        for key, filename in (("vertices_sha256", "oracle.vertices.jsonl"),
                              ("oracle_sha256", "oracle.jsonl"),
                              ("provenance_sha256", "provenance.json")):
            expected = entry.get(key)
            if not expected:
                continue
            path = os.path.join(oracle_root, str(run), filename)
            if not os.path.isfile(path) or oc.sha256_of(path) != expected:
                problems.append("%s：%s 的 %s 与记账不一致" % (run, filename, key))
    return problems


def ground_out_dir(run):
    """采集现场的 out/（**整体不在 ⇒ None**；现场在而文件缺 ⇒ 由 ground_truth 报红，**不吞**）。"""
    try:
        return os.path.dirname(gt.require("collect2", run, "out", "oracle.jsonl"))
    except gt.GroundTruthUnavailable:
        return None


class CleanIkTruthCensusTest(unittest.TestCase):
    """★ 目录普查（双向）：status.json ⇄ assets/oracle/** ⇄ 实际字节 ★"""

    def test_the_two_new_samples_are_recorded_and_pass_the_reader_gate(self):
        problems, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(problems, [], "读侧门槛报问题了：\n  " + "\n  ".join(problems))
        self.assertGreater(checked, 0, "一条 provenance 记录都没检查到 ⇒ 这条断言是空的")
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        checked_dirs = {os.path.basename(os.path.dirname(path)) for path in oc.iter_provenance_files(ORACLE)}
        self.assertTrue(set(CLEAN_IK) <= checked_dirs, "票 28 的两份必须在被检查的 provenance 里")

    def test_the_census_matches_the_directory_and_the_bytes(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = census_problems(ORACLE, status)
        self.assertEqual(problems, [], "普查不一致：\n  " + "\n  ".join(problems))
        bone = status["collected_samples"]
        print("[CENSUS] 骨骼级 %d 份、共 %d 样本；顶点级 %d 次；实际记账目录 %d 个"
              % (len(bone), sum(entry["samples"] for entry in bone),
                 len(status["collected_vertex_samples"]), len(oc.iter_provenance_files(ORACLE))))
        self.assertEqual(len(bone), BONE_SAMPLES_AFTER_T58, "骨骼级份数变了：先说清为什么，再改这条")
        self.assertEqual(sum(entry["samples"] for entry in bone), BONE_SAMPLE_ROWS_AFTER_T58)
        for run in CLEAN_IK:
            self.assertIn(run, {entry["sample"] for entry in bone}, "票 28 的 %s 没进 status.json" % run)

    def test_a_wrong_census_is_caught(self):
        """★ 反证（能红）★：少记一条 / 样本数改 1 / frames 改掉 / 两个 sha 各翻一位 / 多一个没记账的目录。"""
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        self.assertEqual(census_problems(ORACLE, status), [], "正对照：真文件必须干净")

        def with_ikoff_entry_changed(**changes):
            copy = json.loads(json.dumps(status))
            for entry in copy["collected_samples"]:
                if entry["sample"] == "ikoff-nocam":
                    entry.update(changes)
            return copy

        def without_ikoff():
            copy = json.loads(json.dumps(status))
            copy["collected_samples"] = [entry for entry in copy["collected_samples"]
                                         if entry["sample"] != "ikoff-nocam"]
            return copy

        info = CLEAN_IK["ikoff-nocam"]
        cases = [
            ("样本数 +1", with_ikoff_entry_changed(samples=187), ORACLE),
            ("frames 改掉", with_ikoff_entry_changed(frames="0..31"), ORACLE),
            ("oracle sha256 翻一位", with_ikoff_entry_changed(sha256="0" + info["motion_sha256"][1:]), ORACLE),
            ("provenance sha256 翻一位",
             with_ikoff_entry_changed(provenance_sha256="0" + info["provenance_sha256"][1:]), ORACLE),
            ("少记一条", without_ikoff(), ORACLE),
        ]
        for label, broken, root in cases:
            problems = census_problems(root, broken)
            self.assertTrue(problems, "%s 改了却没问题 ⇒ 这条反证是废的" % label)

        # 目录里多一个没记账的（拷一份真记账过去，名字不在 status.json 里）
        with tempfile.TemporaryDirectory() as tmp:
            extra = os.path.join(tmp, "figment-nocam")
            os.makedirs(extra)
            for name in ("oracle.jsonl", "provenance.json"):
                shutil.copyfile(os.path.join(ORACLE, "ikon-nocam", name), os.path.join(extra, name))
            problems = census_problems(tmp, status)
            self.assertTrue(any("figment-nocam" in problem for problem in problems),
                            "多了一个没记账的目录却没报问题：%s" % problems)

    def test_the_sample_count_is_the_line_count_and_the_frames_are_self_consistent(self):
        """样本数 == 行数（**独立解析**），帧 0..30 连续、每帧 6 骨各一条、矩阵 16 个数且正交归一。"""
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        for run in CLEAN_IK:
            directory = os.path.join(ORACLE, run)
            rows = load_rows(os.path.join(directory, "oracle.jsonl"))
            provenance = oc.load_json(os.path.join(directory, "provenance.json"))
            self.assertEqual(len(rows), 186, "%s 的行数" % run)
            self.assertEqual(len(rows), provenance["samples"], "%s 的 samples 自称与行数不符" % run)
            self.assertEqual(len(rows), recorded[run]["samples"], "%s 的 status 记账与行数不符" % run)
            self.assertEqual(provenance["frames"], {"start": 0, "end": 30}, run)
            self.assertEqual(recorded[run]["frames"], FRAMES, run)
            self.assertEqual(provenance["bones"], {"0": BONES_DECLARED}, run)
            self.assertEqual(sorted({row["bone"] for row in rows}), sorted(BONE_NAMES), run)
            self.assertEqual(sorted({row["idx"] for row in rows}), BONES_DECLARED, run)
            per_frame = {}
            for row in rows:
                self.assertEqual(set(row), {"frame", "bone", "idx", "m"}, run)
                self.assertEqual(len(row["m"]), 16, run)
                per_frame.setdefault(row["frame"], []).append(row["idx"])
            self.assertEqual(sorted(per_frame), list(range(31)), "%s 的帧号必须是 0..30 连续" % run)
            for frame, indices in per_frame.items():
                self.assertEqual(sorted(indices), BONES_DECLARED,
                                 "%s 帧 %d 的骨索引不是恰好各一条" % (run, frame))
            worst = 0.0
            for row in rows:
                block = [row["m"][0], row["m"][1], row["m"][2],
                         row["m"][4], row["m"][5], row["m"][6],
                         row["m"][8], row["m"][9], row["m"][10]]
                for i in range(3):
                    worst = max(worst, abs(sum(block[3 * i + k] ** 2 for k in range(3)) - 1.0))
                    for j in range(i + 1, 3):
                        worst = max(worst, abs(sum(block[3 * i + k] * block[3 * j + k] for k in range(3))))
            self.assertLess(worst, 1e-5, "%s 的旋转块不是正交归一：%.2e" % (run, worst))


class CleanIkTruthShapeTest(unittest.TestCase):
    """★ 两代形状：/1 ⇒ UNKNOWN（不是 None），而且不许被悄悄升成 /2 ★"""

    def test_both_are_v1_without_switches_or_vertex_stream(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        for run, info in CLEAN_IK.items():
            provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
            self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V1,
                             "%s 是历史记账：不许被悄悄升版" % run)
            self.assertNotIn("switches", provenance, run)
            self.assertNotIn("vertex_stream", provenance, run)
            for key, value in oc.provenance_switches(provenance).items():
                self.assertIs(value, oc.UNKNOWN, "%s 的 %s 必须判为**未知**，不许用 None 冒充" % (run, key))
                self.assertIsNot(value, None, run)
            self.assertIs(oc.provenance_vertex_stream(provenance), oc.UNKNOWN,
                          "%s 是骨骼级采集：顶点流事实是**未知**（那份文件没记过），不是「没有顶点流」" % run)
            # /2 的必填项检查对 /1 **不适用**（读侧不许拿今天的新纪律回溯判历史记账）
            self.assertEqual(oc.check_provenance_schema(provenance, source=run), [])
            self.assertEqual(oc.check_provenance_inputs(provenance, source=run), [])
            # 而且：这两份的字节钉在 status.json 里 ⇒ 升版 / 改一个字节都要先红
            self.assertEqual(oc.sha256_of(os.path.join(ORACLE, run, "provenance.json")),
                             info["provenance_sha256"], run)
            self.assertEqual(recorded[run]["provenance_sha256"], info["provenance_sha256"], run)

    def test_a_v2_upgrade_of_a_v1_file_is_caught(self):
        """★ 反证（能红）★：把入库副本的 schema 改成 /2（内存里）⇒ 读侧必须报「没有 switches 块」。"""
        provenance = oc.load_json(os.path.join(ORACLE, "ikon-nocam", "provenance.json"))
        self.assertEqual(oc.check_provenance_schema(provenance, source="ikon-nocam"), [], "正对照必须干净")
        upgraded = json.loads(json.dumps(provenance))
        upgraded["schema"] = oc.PROVENANCE_SCHEMA_V2
        problems = oc.check_provenance_schema(upgraded, source="ikon-nocam(升版)")
        self.assertTrue(problems, "把 /1 升成 /2 却没报问题 ⇒ 这条纪律没人守")
        self.assertIn("switches", " ".join(problems))


class CleanIkTruthPinTest(unittest.TestCase):
    """★ 入库副本自给自足：motion 的 basename 指向仓库样机、字节一致 ★"""

    def test_the_recorded_motion_is_the_fixture_byte_for_byte(self):
        for run, info in CLEAN_IK.items():
            provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
            basename = os.path.basename(str(provenance["motion"]["path"]).replace("\\", "/"))
            self.assertEqual(basename, info["motion_fixture"],
                             "%s 的 motion.path 必须指向仓库里那份样机的 basename" % run)
            fixture = os.path.join(FIXTURES, basename)
            self.assertTrue(os.path.isfile(fixture), fixture)
            self.assertEqual(oc.sha256_of(fixture), info["motion_sha256"], run)
            self.assertEqual(provenance["motion"]["sha256"], info["motion_sha256"],
                             "%s 的 motion.sha256 必须与仓库样机逐位相同（两处同字节 ⇒ 同一个值）" % run)
            self.assertEqual(oc.check_provenance_pins(provenance, FIXTURES, source=run), [], run)
            collected = provenance["ingest"]["motion_path_as_collected"]
            self.assertEqual(os.path.basename(str(collected).replace("\\", "/")),
                             info["source_motion_basename"], run)

    def test_one_flipped_fixture_byte_makes_the_pin_red(self):
        """★ 反证（能红）★：临时样机根里把那两份样机各翻 1 位 ⇒ 逐条 pin 必须红（不动仓库字节）。"""
        with tempfile.TemporaryDirectory() as tmp:
            grown = os.path.join(tmp, "fixtures")
            os.makedirs(grown)
            for name in os.listdir(FIXTURES):
                source = os.path.join(FIXTURES, name)
                if os.path.isfile(source):
                    shutil.copyfile(source, os.path.join(grown, name))
            for run, info in CLEAN_IK.items():
                provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
                self.assertEqual(oc.check_provenance_pins(provenance, grown, source=run), [],
                                 "先决条件：逐字节拷贝出来的样机根必须干净")
                target = os.path.join(grown, info["motion_fixture"])
                with open(target, "rb") as handle:
                    blob = bytearray(handle.read())
                blob[20] ^= 0x01
                with open(target, "wb") as handle:
                    handle.write(blob)
                problems = oc.check_provenance_pins(provenance, grown, source=run)
                self.assertTrue(problems, "%s：样机翻了一位却没红 ⇒ 这条 pin 是废的" % run)
                self.assertIn("不命中", " ".join(problems), run)


class CleanIkTruthIngestEditTest(unittest.TestCase):
    """★ 「只改了一处」的机器核对（**不依赖 .dsh/**）★"""

    def test_the_ingested_provenance_is_the_source_with_one_field_changed(self):
        for run, info in CLEAN_IK.items():
            path = os.path.join(ORACLE, run, "provenance.json")
            provenance = oc.load_json(path)
            ingest = provenance["ingest"]
            self.assertEqual(ingest["source_provenance_sha256"], info["source_provenance_sha256"], run)
            reconstructed = reconstruct_source_provenance(provenance)
            self.assertEqual(sha256_of_bytes(reconstructed), info["source_provenance_sha256"],
                             "%s：把 motion.path 换回来、删掉 ingest 块之后必须逐字节等于采集当时那份" % run)
            with open(path, "rb") as handle:
                self.assertNotEqual(handle.read(), reconstructed,
                                    "入库副本与源形状相同 ⇒ 那句「只改了一处」是废的（根本就没改？）")
            self.assertIn("collect2/%s" % run, ingest["ingested_from"], run)
            self.assertIn("ik-toggle-", ingest["motion_path_rewritten_to_basename"], run)
            self.assertEqual(ingest["ticket"], "28", run)

    def test_a_silent_edit_anywhere_else_breaks_the_reconstruction(self):
        """★ 反证（能红）★：除了 motion.path 与 ingest 块之外再动一处 ⇒ 还原出来的字节就不等于源。"""
        provenance = oc.load_json(os.path.join(ORACLE, "ikoff-nocam", "provenance.json"))
        source_sha = CLEAN_IK["ikoff-nocam"]["source_provenance_sha256"]
        self.assertEqual(sha256_of_bytes(reconstruct_source_provenance(provenance)), source_sha,
                         "正对照必须对得上")
        tampered = json.loads(json.dumps(provenance))
        tampered["samples"] = 187
        self.assertNotEqual(sha256_of_bytes(reconstruct_source_provenance(tampered)), source_sha,
                            "悄悄改了 samples 却还能还原成源字节 ⇒ 这条核对是废的")

    def test_when_the_ground_site_is_here_the_ingested_bytes_equal_it(self):
        """采集现场在场时补一次 `cmp`（**不在场只打印 [INFO]，不 skip**：入库的价值正是这条不依赖它）。"""
        for run, info in CLEAN_IK.items():
            source = ground_out_dir(run)
            if source is None:
                print("[INFO] .dsh/ground/collect2/%s/out 不在本机 ⇒ 只核对仓库内的链路"
                      "（这正是入库要消除的那条依赖）" % run)
                continue
            with open(os.path.join(source, "oracle.jsonl"), "rb") as handle:
                source_jsonl = handle.read()
            with open(os.path.join(ORACLE, run, "oracle.jsonl"), "rb") as handle:
                ingested_jsonl = handle.read()
            self.assertEqual(source_jsonl, ingested_jsonl,
                             "%s：入库的 oracle.jsonl 与采集现场不是逐字节相同" % run)
            with open(os.path.join(source, "provenance.json"), "rb") as handle:
                source_provenance = handle.read()
            self.assertEqual(sha256_of_bytes(source_provenance), info["source_provenance_sha256"], run)
            provenance = oc.load_json(os.path.join(ORACLE, run, "provenance.json"))
            self.assertEqual(reconstruct_source_provenance(provenance), source_provenance,
                             "%s：还原出来的字节必须与采集现场那份逐字节相同" % run)
            collected_motion = provenance["ingest"]["motion_path_as_collected"]
            with open(collected_motion, "rb") as handle:
                ground_motion = handle.read()
            with open(os.path.join(FIXTURES, info["motion_fixture"]), "rb") as handle:
                self.assertEqual(handle.read(), ground_motion,
                                 "%s：仓库样机与采集时喂给 MMD 的那份不是逐字节相同" % run)
            print("[INFO] %s：采集现场在场，oracle.jsonl / 源 provenance / 动作字节都已逐字节核对" % run)


class CleanIkTruthSemanticsTest(unittest.TestCase):
    """★ 语义：这两份合起来才证明「MMD 读到了 IK 开关轨」（读的就是入库字节）★"""

    def test_ik_off_leaves_the_leg_positions_bit_identical(self):
        rows = load_rows(os.path.join(ORACLE, "ikoff-nocam", "oracle.jsonl"))
        points = positions_by_bone(rows)
        for bone in LEG_CHAIN_BONES:
            self.assertEqual(len(set(points[bone].values())), 1,
                             "ikoff-nocam 的 %s 动了 ⇒ MMD 没读 IK-off 轨？" % bone)
            self.assertEqual(max_displacement(points[bone]), 0.0, bone)
        # 反证（能红）：把某一帧的那根骨挪一点 ⇒ 「逐帧恒等」必须破
        mutated = positions_by_bone(json.loads(json.dumps(rows)))
        x, y, z = mutated["左ひざ"][15]
        mutated["左ひざ"][15] = (x, y + 0.001, z)
        self.assertEqual(len(set(mutated["左ひざ"].values())), 2,
                         "改了 1 帧却没破「恒等」⇒ 这条断言是废的")

    def test_ik_on_moves_the_knee(self):
        rows = load_rows(os.path.join(ORACLE, "ikon-nocam", "oracle.jsonl"))
        points = positions_by_bone(rows)
        self.assertEqual(len(set(points["左ひざ"].values())), 31, "31 帧应当每帧一个不同的位置")
        self.assertAlmostEqual(max_displacement(points["左ひざ"]), IKON_KNEE_MAX_DISPLACEMENT, places=6)
        # 髋（左足）由父链决定 ⇒ 两份里都不动（票 19 的同一条读数）
        self.assertEqual(len(set(points["左足"].values())), 1)
        self.assertEqual(max_displacement(points["左足"]), 0.0)
        # 目标骨 左足ＩＫ 由骨键直接驱动 ⇒ 两份里都在动（动的是目标，不是解算结果）
        self.assertEqual(len(set(points["左足ＩＫ"].values())), 31)
        off_rows = load_rows(os.path.join(ORACLE, "ikoff-nocam", "oracle.jsonl"))
        self.assertEqual(len(set(positions_by_bone(off_rows)["左足ＩＫ"].values())), 31)
        # 反证（能红）：把**取到最大位移的那一帧**再挪 0.01 ⇒ 最大位移必须变
        base = points["左ひざ"][min(points["左ひざ"])]
        argmax = max(points["左ひざ"], key=lambda frame: math.dist(points["左ひざ"][frame], base))
        mutated = positions_by_bone(json.loads(json.dumps(rows)))
        x, y, z = mutated["左ひざ"][argmax]
        mutated["左ひざ"][argmax] = (x, y + 0.01, z)
        self.assertNotAlmostEqual(max_displacement(mutated["左ひざ"]), IKON_KNEE_MAX_DISPLACEMENT, places=6,
                                  msg="把峰值那一帧挪了 0.01 却还是同一个最大位移 ⇒ 这条断言是废的")


if __name__ == "__main__":
    unittest.main(verbosity=2)
