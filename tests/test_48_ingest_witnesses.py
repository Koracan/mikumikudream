#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 48：把**可入库的见证**入库后的守门 + 目录普查。

入库了什么（两个来源、四种文件）：
  * `.dsh/ground/collect/append-translate/out/{oracle.jsonl,provenance.json}`
      ⇒ `assets/oracle/append-translate/`（**骨骼级** 155 样本 = 5 骨 × 31 帧；让 `test_c3` 摆脱 (c)）
  * `.dsh/ground/collect/sdef-skin/out/{oracle.jsonl,oracle.vertices.jsonl,provenance.json}`
      ⇒ `assets/oracle/sdef-skin/`（**顶点级** 984 样本 = 24 顶点 × 41 帧；让 `test_14` 摆脱 (c)）
  * `.dsh/ground/collect2/cam-authored{, -2}.vmd`
      ⇒ `assets/mmd-authored/`（★ **我们自己**在真实 MMD 9.32 里手工导出的**相机**动作，416 B / 233 B；
        不是第三方资产 ⇒ 按 ADR-0005 第 11 行的裁决**可以入库**）

本文件守这些事（**每条都配一条会失败的路**；失败的路一律在临时目录 / 内存里做 —— 不动仓库字节）：

1. **目录普查（双向）**：`assets/oracle/**` 里有 `provenance.json` 的目录 ⇄ `status.json` 的
   `collected_samples` / `collected_vertex_samples` / `synthetic` **恰好相等**，每条记的
   `sha256` / `samples` / `frames` / `provenance_sha256` 与**实际字节、实际行数**一致
   （普查的**唯一实现**在 `tests/test_28_clean_ik_truth_ingest.py` —— 本文件**复用**它，不写第二份）。
2. **样本数 == 行数**（Python **独立解析**，不信 provenance 的自称）：帧号连续、每帧每骨恰好一条、
   索引集合与 `bones` 声明一致、矩阵 16 个数且旋转块正交归一；顶点级那份是 24 顶点 × 41 帧、buffer 恒 0。
3. ★ **零改动** ★：这两份入库的 `provenance.json` 与采集现场那份**逐字节相同**（sha256 相等）——
   没有 `ingest` 块、没有"只改一处"（对照票 28）。采集现场在场时再逐文件 `cmp`
   （**不在场只打印 `[INFO]`，不 skip**：入库的价值正是这条不依赖它）。
4. **两代形状**：两份都是 `/1`（没有 `switches` / `vertex_stream`）⇒ 读侧必须判 **UNKNOWN（未知）**，
   不是 `None`、更不是"当时是关的"；它们的 `provenance_sha256` 钉在 `status.json` 里 ⇒
   谁想悄悄升成 `/2`（或改一个字节）**先红**。
5. **换机器自足**：所有断言只读仓库内的字节 ⇒ 把 `tests/` + `assets/` 拷到仓库外（没有 `.dsh/`）照样绿、0 skip；
   `model` / `motion` 的 basename 指向 `assets/fixtures/` 里真实存在且 sha256 命中的那份。
6. ★ **cam-authored 的入库依据**（这是它能入库的**唯一**依据，必须有会失败的一侧）★：
   用自己的读取器逐段核 —— `mmdm camera_dump --rewrite` 对它 rc=0、自报
   `1 light / 1 self shadow / 0 IK / 0 bone / 0 morph`、且读→写**逐字节相同**；
   同一把尺子对**带骨段**的文件是**点名拒绝**（`an MMD camera action is camera-only`）⇒ 反证。
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt  # noqa: E402 —— 真值现场定位的**唯一**实现（别在别处推导路径）
import oracle_common as oc
import test_28_clean_ik_truth_ingest as t28  # noqa: E402 —— 目录普查的**唯一**实现（票 22/28 的形状）

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t48_ingest_witnesses")

# ---- 票 48 入库的两份采集（目录名 == provenance["sample"] == .dsh/ground/collect/<sample>）--------
INGESTED = {
    "append-translate": {
        "what": "移動付与（平移付与）的真值：付与親 的动画平移 × 付与率（子1 +9.0 / 子2 +4.5 / 対照 0）",
        "files": {
            "oracle.jsonl": "153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792",
            "provenance.json": "5a48108224bb0e49cfceaec52ea0c6b5a75b002b86885d089850d969ed0e4fc0",
        },
        "rows_file": "oracle.jsonl", "rows": 155, "frames": (0, 30),
        "bones": ("全ての親", "付与親", "移動付与子1", "移動付与子2", "対照"),
        "source": ("collect", "append-translate", "out"),
    },
    "sdef-skin": {
        "what": "SDEF 与 BDEF2 的逐帧差（顶点级）：|v21-v22| 的 41 帧真值",
        "files": {
            "oracle.jsonl": "67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0",
            "oracle.vertices.jsonl": "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa",
            "provenance.json": "8d801e7b005fab0cdee39fce589a580c8597d135708f2417b8857293877fbdf7",
        },
        "rows_file": "oracle.vertices.jsonl", "rows": 984, "frames": (0, 40),
        "bones": ("全ての親", "腕元", "肘"),
        "source": ("collect", "sdef-skin", "out"),
    },
}

# 普查的**当前**读数（status.json ⇄ 目录必须恰好对上；改一个数就红 —— 见 test_a_wrong_census_is_caught）
BONE_SAMPLES_NOW = 8           # 票 48 之后是 7；票 58 加 t11-two-key-attribution ⇒ 8
BONE_SAMPLE_ROWS_NOW = 1583    # 1397 + 186
VERTEX_RUNS_NOW = 8            # 7 + sdef-skin

# ---- 票 48 入库的两份**我们自己手工产出**的相机 VMD（不是第三方资产 ⇒ ADR-0005 第 11 行的裁决）----
AUTHORED_CAMERA = {
    "cam-authored.vmd": {
        "bytes": 416, "sha256": "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063",
        "camera_keys": (0, 15, 7, 26, 30),          # ★ 文件里的顺序**不是升序**（这是它当见证的一半价值）
        "all_groups_default": True,
    },
    "cam-authored-2.vmd": {
        "bytes": 233, "sha256": "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55",
        "camera_keys": (0, 20),
        "all_groups_default": False,                # 帧 20 的第 0 组（X）= 00 7f 7f 00（用户只拉了 X 曲线）
    },
}
# README 的记账（作者 / 日期 / 工具与版本）：一个字都不许与这些事实漂开。
AUTHORED_AUTHOR = "Koracan"
AUTHORED_DATE = "2026-09-28"
AUTHORED_TOOL = "MikuMikuDance v9.32 x64"
MODEL_NAME_FIELD = "カメラ・照明".encode("cp932") + b"\x00" + b"on Data"

# VMD 的字节布局（与 tests/test_32_motion_edit.py 同源；只走我们自己的文件级读入之外的那条独立路）
VMD_HEADER = 30 + 20
BONE_STRIDE, MORPH_STRIDE, CAMERA_STRIDE = 111, 23, 61
LIGHT_STRIDE, SELF_SHADOW_STRIDE, IK_STRIDE, IK_ENABLE_STRIDE = 28, 9, 9, 21
DEFAULT_CAMERA_GROUP = bytes([0x14, 0x6B, 0x14, 0x6B])


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def require_mmdm():
    """要 mmdm.exe（**可再生成**的构建产物，属 (a)）：不在 ⇒ **响亮 skip**（原因 + 候选 + 取回命令）。"""
    if os.path.isfile(MMDM):
        return MMDM
    candidates = [MMDM, os.path.join(ROOT, "build", "mmdm.exe")]
    raise unittest.SkipTest(
        "mmdm.exe 不在本机（它是**可再生成**的构建产物，不是库的依赖）⇒ 这条用例这次没跑。"
        "找过的候选：%s。取回命令：set MMDM_QT_ROOT=%%CD%%\\.dsh\\qt\\6.11.2\\msvc2022_64 && "
        "cmd //c \"tools\\build.bat\""
        % "; ".join("%s(%s)" % (path, "存在" if os.path.isfile(path) else "不存在") for path in candidates))


def run_mmdm(*args):
    process = subprocess.run([require_mmdm()] + [str(a) for a in args],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
    return process


def collected_dir(*relparts):
    """采集现场的候选目录（**不判定、不抛**）：走 gt 的唯一实现，现场没解析到则退回"本应在哪"。"""
    return gt.expected_path(*relparts)


def vmd_sections(blob):
    """**独立**的 VMD 段走查（不 import 项目代码、不调用 C++；与 tests/test_32 同一条布局）。

    返回 dict：各段记录数 + 相机键的原始 61 字节记录 + 走到的结束偏移。
    判据是 `end == len(blob)`：**每一个字节都要被某一段认领**（段计数或宽度一错就走到别处）。
    """
    offset = VMD_HEADER

    def u32():
        nonlocal offset
        value = struct.unpack_from("<i", blob, offset)[0]
        offset += 4
        return value

    bones = u32()
    offset += bones * BONE_STRIDE
    morphs = u32()
    offset += morphs * MORPH_STRIDE
    camera_count = u32()
    cameras = []
    for _ in range(camera_count):
        cameras.append(blob[offset:offset + CAMERA_STRIDE])
        offset += CAMERA_STRIDE
    lights = u32()
    offset += lights * LIGHT_STRIDE
    self_shadows = u32()
    offset += self_shadows * SELF_SHADOW_STRIDE
    ik_count = u32()
    ik_entries = 0
    for _ in range(ik_count):
        entries = struct.unpack_from("<i", blob, offset + 5)[0]
        offset += IK_STRIDE + entries * IK_ENABLE_STRIDE
        ik_entries += entries
    return {"bones": bones, "morphs": morphs, "cameras": camera_count, "camera_records": cameras,
            "lights": lights, "self_shadows": self_shadows, "ik": ik_count,
            "ik_entries": ik_entries, "end": offset}

class IngestCensusTest(unittest.TestCase):
    """★ 目录普查（双向）：status.json ⇄ assets/oracle/** ⇄ 实际字节 ★"""

    def test_the_census_matches_the_directory_and_the_bytes(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = t28.census_problems(ORACLE, status)
        self.assertEqual(problems, [], "普查不一致：\n  " + "\n  ".join(problems))
        bone = status["collected_samples"]
        vertex = status["collected_vertex_samples"]
        print("[CENSUS] 骨骼级 %d 份 / %d 样本；顶点级 %d 次；实际记账目录 %d 个"
              % (len(bone), sum(entry["samples"] for entry in bone), len(vertex),
                 len(oc.iter_provenance_files(ORACLE))))
        # ★ 计数钉子（票 58 的读数；旧值 7 / 1397 / 8 —— 见 tests/test_28_clean_ik_truth_ingest.py 与
        #   tests/test_19_vertex_oracle_samples.py 的注释）★ 仍然是**恰好相等**。
        self.assertEqual(len(bone), BONE_SAMPLES_NOW, "骨骼级份数变了：先说清为什么，再改这条")
        self.assertEqual(sum(entry["samples"] for entry in bone), BONE_SAMPLE_ROWS_NOW)
        self.assertEqual(len(vertex), VERTEX_RUNS_NOW, "顶点级次数变了：先说清为什么，再改这条")
        self.assertIn("append-translate", {entry["sample"] for entry in bone})
        self.assertIn("sdef-skin", {entry["run"] for entry in vertex})
        for name in INGESTED:
            self.assertTrue(os.path.isfile(os.path.join(ORACLE, name, "provenance.json")), name)

    def test_a_wrong_census_is_caught(self):
        """★ 反证（能红）★：少记一条 / 样本数 +1 / frames 改掉 / 两个 sha 各翻一位 / 多一个没记账的目录。"""
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        self.assertEqual(t28.census_problems(ORACLE, status), [], "正对照：真文件必须干净")

        def with_new_sample_changed(**changes):
            copy = json.loads(json.dumps(status))
            for entry in copy["collected_samples"]:
                if entry["sample"] == "append-translate":
                    entry.update(changes)
            return copy

        info = INGESTED["append-translate"]
        cases = [
            ("样本数 +1", with_new_sample_changed(samples=156)),
            ("frames 改掉", with_new_sample_changed(frames="0..31")),
            ("oracle sha256 翻一位", with_new_sample_changed(sha256="0" + info["files"]["oracle.jsonl"][1:])),
            ("provenance sha256 翻一位",
             with_new_sample_changed(provenance_sha256="0" + info["files"]["provenance.json"][1:])),
            ("少记一条（骨骼级）", {**status, "collected_samples": [entry for entry in status["collected_samples"]
                                                              if entry["sample"] != "append-translate"]}),
            ("少记一条（顶点级）", {**status, "collected_vertex_samples": [
                entry for entry in status["collected_vertex_samples"] if entry["run"] != "sdef-skin"]}),
        ]
        for label, broken in cases:
            self.assertTrue(t28.census_problems(ORACLE, broken),
                            "%s 改了却没问题 ⇒ 这条反证是废的" % label)

        # 目录里多一个没记账的（拷一份真记账过去，名字不在 status.json 里）
        with tempfile.TemporaryDirectory() as tmp:
            extra = os.path.join(tmp, "figment-sample")
            os.makedirs(extra)
            for name in ("oracle.jsonl", "provenance.json"):
                shutil.copyfile(os.path.join(ORACLE, "append-translate", name), os.path.join(extra, name))
            self.assertTrue(any("figment-sample" in problem for problem in t28.census_problems(tmp, status)),
                            "多了一个没记账的目录却没报问题")

    def test_the_sample_count_is_the_line_count_and_the_frames_are_self_consistent(self):
        """样本数 == 行数（**独立解析**）；帧号连续、每帧每骨恰好一条、矩阵正交归一。"""
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        vertex = {entry["run"]: entry for entry in status["collected_vertex_samples"]}
        for name, info in INGESTED.items():
            directory = os.path.join(ORACLE, name)
            provenance = oc.load_json(os.path.join(directory, "provenance.json"))
            oracle_rows = load_rows(os.path.join(directory, "oracle.jsonl"))
            self.assertEqual(provenance["sample"], name, name)
            self.assertEqual(len(oracle_rows), provenance["samples"], "%s 的 samples 自称与行数不符" % name)
            self.assertEqual(len(oracle_rows), 123 if name == "sdef-skin" else 155, name)
            self.assertEqual(sorted({row["bone"] for row in oracle_rows}), sorted(info["bones"]), name)
            self.assertEqual(sorted({row["frame"] for row in oracle_rows}),
                             list(range(info["frames"][0], info["frames"][1] + 1)), "%s 的帧号必须连续" % name)
            per_frame = {}
            for row in oracle_rows:
                self.assertEqual(set(row), {"frame", "bone", "idx", "m"}, name)
                self.assertEqual(len(row["m"]), 16, name)
                per_frame.setdefault(row["frame"], []).append(row["idx"])
            for frame, indices in per_frame.items():
                self.assertEqual(len(indices), len(set(indices)), "%s 帧 %d 的骨索引重复" % (name, frame))
            worst = 0.0
            for row in oracle_rows:
                block = [row["m"][0], row["m"][1], row["m"][2], row["m"][4], row["m"][5], row["m"][6],
                         row["m"][8], row["m"][9], row["m"][10]]
                for i in range(3):
                    worst = max(worst, abs(sum(block[3 * i + k] ** 2 for k in range(3)) - 1.0))
                    for j in range(i + 1, 3):
                        worst = max(worst, abs(sum(block[3 * i + k] * block[3 * j + k] for k in range(3))))
            self.assertLess(worst, 1e-5, "%s 的旋转块不是正交归一：%.2e" % (name, worst))
            if name == "append-translate":
                self.assertEqual(recorded[name]["samples"], len(oracle_rows))
                self.assertEqual(recorded[name]["frames"], "0..30")
                self.assertEqual(provenance["frames"], {"start": 0, "end": 30})
                self.assertEqual(provenance["bones"], {"0": [0, 1, 2, 3, 4]})
            else:
                # 顶点级那份：24 顶点 × 41 帧 = 984，buffer 恒 0，帧 0..40 每帧 24 个顶点各一条
                vertices = load_rows(os.path.join(directory, "oracle.vertices.jsonl"))
                self.assertEqual(len(vertices), info["rows"], "sdef-skin 的顶点样本数")
                self.assertEqual(len(vertices), provenance["vertices"]["samples"])
                self.assertEqual(len(vertices), vertex[name]["samples"])
                self.assertEqual(sorted({row["frame"] for row in vertices}), list(range(41)))
                self.assertEqual(sorted({row["vertex"] for row in vertices}), list(range(24)))
                self.assertEqual({row["buffer"] for row in vertices}, {0})
                for row in vertices:
                    self.assertEqual(set(row), {"frame", "buffer", "vertex", "p"})
                    self.assertEqual(len(row["p"]), 3)
                grouped = {}
                for row in vertices:
                    grouped.setdefault(row["frame"], []).append(row["vertex"])
                for frame, indices in grouped.items():
                    self.assertEqual(sorted(indices), list(range(24)), "帧 %d 的顶点不齐" % frame)


class IngestShapeTest(unittest.TestCase):
    """★ 两代形状：/1 ⇒ UNKNOWN（不是 None），而且不许被悄悄升成 /2 ★"""

    def test_both_are_v1_without_switches_or_vertex_stream(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        # 只有票 28 / 票 48 入的这几条记了 provenance_sha256（前四份骨骼级真值没记）⇒ 用 .get 取。
        recorded = {entry["sample"]: entry.get("provenance_sha256") for entry in status["collected_samples"]}
        recorded.update({entry["run"]: entry.get("provenance_sha256")
                         for entry in status["collected_vertex_samples"]})
        for name in INGESTED:
            provenance = oc.load_json(os.path.join(ORACLE, name, "provenance.json"))
            self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V1,
                             "%s 是真值记账：不许被悄悄升版" % name)
            self.assertNotIn("switches", provenance, name)
            self.assertNotIn("vertex_stream", provenance, name)
            for key, value in oc.provenance_switches(provenance).items():
                self.assertIs(value, oc.UNKNOWN, "%s 的 %s 必须判为**未知**，不许用 None 冒充" % (name, key))
                self.assertIsNot(value, None, name)
            self.assertIs(oc.provenance_vertex_stream(provenance), oc.UNKNOWN,
                          "%s 是 /1：顶点流事实**未知**（那份文件没记过），不是「没有顶点流」" % name)
            # /2 的必填项检查对 /1 **不适用**（读侧不许拿今天的新纪律回溯判历史记账）
            self.assertEqual(oc.check_provenance_schema(provenance, source=name), [])
            self.assertEqual(oc.check_provenance_inputs(provenance, source=name), [])
            # 字节钉在 status.json 里 ⇒ 升版 / 改一个字节都要先红
            self.assertEqual(sha256_of(os.path.join(ORACLE, name, "provenance.json")),
                             INGESTED[name]["files"]["provenance.json"], name)
            self.assertEqual(recorded[name], INGESTED[name]["files"]["provenance.json"], name)
            # 逐条 pin 必须命中仓库里的样机（ADR-0005 允许入库的**前提**）
            self.assertEqual(oc.check_provenance_pins(provenance, FIXTURES, source=name), [], name)
            names = {os.path.basename(str(path).replace("\\", "/")) for _, path, _ in oc.provenance_pins(provenance)}
            self.assertEqual(names, {name + ".pmx", name + ".vmd"}, "%s 的 pin 指向的样机不对" % name)

    def test_a_v2_upgrade_of_a_v1_file_is_caught(self):
        """★ 反证（能红）★：把入库副本的 schema 改成 /2（内存里）⇒ 读侧必须报「没有 switches 块」。"""
        for name in INGESTED:
            provenance = oc.load_json(os.path.join(ORACLE, name, "provenance.json"))
            self.assertEqual(oc.check_provenance_schema(provenance, source=name), [], "正对照必须干净")
            upgraded = json.loads(json.dumps(provenance))
            upgraded["schema"] = oc.PROVENANCE_SCHEMA_V2
            problems = oc.check_provenance_schema(upgraded, source=name + "(升版)")
            self.assertTrue(problems, "把 /1 升成 /2 却没报问题 ⇒ 这条纪律没人守")
            self.assertIn("switches", " ".join(problems))


class IngestZeroEditTest(unittest.TestCase):
    """★ 零改动：入库副本与采集现场**逐字节相同**（没有 ingest 块、没有"只改一处"）★"""

    def test_the_ingested_files_are_byte_for_byte_the_collected_ones(self):
        for name, info in INGESTED.items():
            source = collected_dir(*info["source"])
            if not os.path.isdir(source):
                print("[INFO] %s 的采集现场不在本机（%s）⇒ 只核对仓库内的链路"
                      "（这正是入库要消除的那条依赖）" % (name, source))
                continue
            for file, digest in sorted(info["files"].items()):
                ingested = os.path.join(ORACLE, name, file)
                raw_source = os.path.join(source, file)
                self.assertTrue(os.path.isfile(raw_source), raw_source)
                with open(raw_source, "rb") as handle:
                    source_bytes = handle.read()
                with open(ingested, "rb") as handle:
                    ingested_bytes = handle.read()
                self.assertEqual(source_bytes, ingested_bytes,
                                 "%s：入库的 %s 与采集现场不是逐字节相同" % (name, file))
                self.assertEqual(hashing.sha256_bytes(source_bytes), digest, "%s/%s 的记账" % (name, file))
            self.assertEqual(sha256_of(os.path.join(source, "provenance.json")),
                             info["files"]["provenance.json"],
                             "%s：**零改动** 的可核对形式 = 两边的 provenance sha256 相等" % name)
            print("[INFO] %s：采集现场在场，%d 个文件逐字节相同（provenance sha256 也相等 ⇒ 零改动）"
                  % (name, len(info["files"])))

    def test_the_ingested_provenance_has_no_ingest_block(self):
        """零改动的**形状**：没有 `ingest` 块（对照票 28 的两份，那里有一个记"只改一处"的块）。"""
        for name in INGESTED:
            provenance = oc.load_json(os.path.join(ORACLE, name, "provenance.json"))
            self.assertNotIn("ingest", provenance,
                             "%s：入库是**零改动**（路径与 sha256 本来就命中）⇒ 不许有 ingest 块" % name)
            self.assertFalse(any(key.startswith("ingest") for key in provenance), name)

    def test_a_flipped_provenance_byte_makes_the_census_red(self):
        """★ 反证（能红）★：临时副本上把入库 provenance 翻一位 ⇒ 普查必须报「与记账不一致」。"""
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "oracle")
            shutil.copytree(ORACLE, root)
            self.assertEqual(t28.census_problems(root, status), [], "先决条件：逐字节拷贝出来的根必须干净")
            for name in INGESTED:
                target = os.path.join(root, name, "provenance.json")
                with open(target, "rb") as handle:
                    blob = bytearray(handle.read())
                blob[len(blob) // 2] ^= 0x01
                with open(target, "wb") as handle:
                    handle.write(blob)
                problems = t28.census_problems(root, status)
                self.assertTrue(problems, "%s：翻了一位却没红 ⇒ 这条 pin 是废的" % name)
                self.assertIn("与记账不一致", " ".join(problems), name)
                with open(target, "rb") as handle:      # 还原，让下一份从干净状态出发
                    blob = bytearray(handle.read())
                blob[len(blob) // 2] ^= 0x01
                with open(target, "wb") as handle:
                    handle.write(blob)
        # 读侧那条门槛也抓得到：临时 oracle 根里改一个 pin 的十六进制字符
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = oc.make_tampered_oracle_root(
                tmp, source=os.path.join(ORACLE, "append-translate", "provenance.json"))
            problems, _, _ = oc.check_all_provenances(root, FIXTURES)
            self.assertTrue(problems, "读侧门槛没抓到被改过的 pin")
            self.assertIn("不命中", " ".join(problems))


class AuthoredCameraWitnessTest(unittest.TestCase):
    """★ 我们自己 MMD 手工产出的相机 VMD：逐段核 + 记账 + 反证 ★"""

    def test_every_byte_is_accounted_for_by_an_independent_section_walk(self):
        """独立走查：**每一个字节都要被某一段认领**，而且骨/形态/IK 三段必须是 0 条。"""
        for name, want in AUTHORED_CAMERA.items():
            path = os.path.join(AUTHORED, name)
            self.assertTrue(os.path.isfile(path), path)
            with open(path, "rb") as handle:
                blob = handle.read()
            self.assertEqual(len(blob), want["bytes"], "%s 的字节数" % name)
            self.assertEqual(hashing.sha256_bytes(blob), want["sha256"], "%s 的 sha256" % name)
            self.assertEqual(blob[:30], b"Vocaloid Motion Data 0002" + b"\x00" * 5, name)
            # 模型名字段 = "カメラ・照明" + NUL + "on Data"（20 字节定长）—— 不是任何**模型**的名字
            self.assertEqual(blob[30:50], MODEL_NAME_FIELD, "%s 的模型名字段" % name)
            walked = vmd_sections(blob)
            self.assertEqual(walked["end"], len(blob),
                             "%s：段走查没有恰好走到 EOF（说明某段的计数/宽度对不上）" % name)
            self.assertEqual(walked["bones"], 0, "%s 里出现了骨段 ⇒ 它不再是 camera-only" % name)
            self.assertEqual(walked["morphs"], 0, name)
            self.assertEqual(walked["ik"], 0, name)
            self.assertEqual(walked["ik_entries"], 0, name)
            self.assertEqual(walked["lights"], 1, name)
            self.assertEqual(walked["self_shadows"], 1, name)
            frames = tuple(struct.unpack_from("<I", raw, 0)[0] for raw in walked["camera_records"])
            self.assertEqual(frames, want["camera_keys"], "%s 的相机键帧号（**文件里的顺序**）" % name)
            groups = [raw[32:56][4 * i:4 * i + 4] for raw in walked["camera_records"] for i in range(6)]
            if want["all_groups_default"]:
                self.assertEqual(set(groups), {DEFAULT_CAMERA_GROUP},
                                 "%s 的 6 组插值块必须全是 MMD 的默认 14 6b 14 6b" % name)
            else:
                # cam-authored-2：只有帧 20 的第 0 组（X 曲线）非默认 = 00 7f 7f 00（用户只拉了 X）
                self.assertEqual(walked["camera_records"][1][32:36], bytes([0x00, 0x7F, 0x7F, 0x00]), name)
                # groups 是**按记录拍平**的 6 组：前 6 个是帧 0 的，第 7 个是帧 20 的 X（非默认），
                # 剩下的 5 个必须还是默认 —— 这条正是"只有用户拉过的那一组变了"的形状。
                self.assertEqual(groups[6], bytes([0x00, 0x7F, 0x7F, 0x00]), name)
                self.assertEqual(set(groups[7:]), {DEFAULT_CAMERA_GROUP}, "除帧 20 的 X 之外必须全默认")
            print("[WALK] %s：%d 字节全部被认领；0 bone / 0 morph / 0 IK / %d camera / %d light / %d self-shadow"
                  % (name, len(blob), walked["cameras"], walked["lights"], walked["self_shadows"]))

    def test_our_reader_calls_them_camera_only_and_rewrites_them_byte_for_byte(self):
        """★ 入库的**唯一依据**：用自己的读取器逐段核 ★ 它 rc=0、自报三段为 0、读→写逐字节相同。"""
        work = os.path.join(WORK, "authored")
        os.makedirs(work, exist_ok=True)
        for name in AUTHORED_CAMERA:
            path = os.path.join(AUTHORED, name)
            rewrite = os.path.join(work, name + ".rewrite.vmd")
            process = run_mmdm("camera_dump", "--motion", path, "--output", os.path.join(work, name + ".jsonl"),
                               "--format", "json", "--rewrite", rewrite)
            text = (process.stdout or "") + (process.stderr or "")
            self.assertEqual(process.returncode, 0, "自己的读取器读不了这份见证：\n" + text)
            for needle in ("1 light", "1 self shadow", "0 IK", "0 bone", "0 morph"):
                self.assertIn(needle, text, "%s：读取器的逐段自报里少了 %r\n%s" % (name, needle, text))
            self.assertTrue(os.path.isfile(rewrite), rewrite)
            with open(path, "rb") as handle:
                original = handle.read()
            with open(rewrite, "rb") as handle:
                again = handle.read()
            self.assertEqual(again, original, "%s：读→写必须逐字节相同（原样带过）" % name)
            print("[READER] %s：rc=0；自报 1 light / 1 self shadow / 0 IK / 0 bone / 0 morph；"
                  "读→写 %d 字节逐字节相同" % (name, len(original)))

    def test_our_reader_refuses_a_motion_that_carries_bone_keys(self):
        """★ 反证（这条路有失败的一侧）★：带骨段的动作必须被**点名拒绝** —— 否则上面那条自报是空话。"""
        victim = os.path.join(FIXTURES, "single-leg-ik.vmd")   # 入库样机：有骨键 + 相机键
        work = os.path.join(WORK, "refusal")
        os.makedirs(work, exist_ok=True)
        rewrite = os.path.join(work, "refused.rewrite.vmd")
        process = run_mmdm("camera_dump", "--motion", victim, "--output", os.path.join(work, "refused.jsonl"),
                           "--format", "json", "--rewrite", rewrite)
        text = (process.stdout or "") + (process.stderr or "")
        self.assertNotEqual(process.returncode, 0, "带骨段的动作被放过了 ⇒ 「camera-only」这条判据是空的：\n" + text)
        self.assertIn("camera-only", text)
        self.assertFalse(os.path.exists(rewrite), "拒绝时不许留下产物：%s" % rewrite)
        print("[REFUSE] %s：rc=%d 且点名 camera-only（没有产物）" % (os.path.basename(victim), process.returncode))

    def test_the_readme_records_author_date_tool_size_and_sha256(self):
        """README 的记账与**字节**互核（数字只从这里的常量读，字节只从盘上读）。"""
        readme_path = os.path.join(AUTHORED, "README.md")
        self.assertTrue(os.path.isfile(readme_path), readme_path)
        with open(readme_path, "r", encoding="utf-8") as handle:
            readme = handle.read()
        for needle in (AUTHORED_AUTHOR, AUTHORED_DATE, AUTHORED_TOOL):
            self.assertIn(needle, readme, "README 里少了 %r" % needle)
        for name, want in AUTHORED_CAMERA.items():
            with open(os.path.join(AUTHORED, name), "rb") as handle:
                blob = handle.read()
            self.assertEqual(len(blob), want["bytes"], name)
            self.assertEqual(hashing.sha256_bytes(blob), want["sha256"], name)
            self.assertIn(want["sha256"], readme, "%s 的 sha256 没写进 README" % name)
            self.assertIn("| **%d** |" % want["bytes"], readme, "%s 的字节数没写进 README" % name)
        # 为什么不放 assets/fixtures/：那是生成物目录，README 里必须写明这条理由（免得后人"顺手搬过去"）
        self.assertIn("assets/fixtures", readme)
        self.assertIn("test_02_fixtures", readme)

    def test_a_flipped_authored_byte_makes_the_pin_red(self):
        """★ 反证（能红）★：翻一个字节（内存里的副本）⇒ sha256 与结构走查都必须变。"""
        for name, want in AUTHORED_CAMERA.items():
            with open(os.path.join(AUTHORED, name), "rb") as handle:
                blob = bytearray(handle.read())
            self.assertEqual(hashing.sha256_bytes(bytes(blob)), want["sha256"], "正对照")
            # 翻一个**内容**字节：第一个相机键的位置 X 的低字节（记录起点 = header+3 个计数，
            # 位置在记录内偏移 8）—— 不许翻到段计数上（那会把下面那条结构反证弄成"走查崩了"）。
            content_byte = VMD_HEADER + 12 + 8
            self.assertLess(content_byte, len(blob), name)
            blob[content_byte] ^= 0x01
            self.assertNotEqual(hashing.sha256_bytes(bytes(blob)), want["sha256"],
                                "%s：翻了一位 sha256 却没变 ⇒ 这条 pin 是废的" % name)
            # 结构那一侧也能红：把一段骨段**接上去**（骨计数 0→1、文件里多 111 字节、走查仍然走到 EOF）
            grafted = bytearray(blob)
            struct.pack_into("<i", grafted, VMD_HEADER, 1)
            grafted[VMD_HEADER + 4:VMD_HEADER + 4] = b"\x00" * BONE_STRIDE
            walked = vmd_sections(bytes(grafted))
            self.assertEqual(walked["end"], len(grafted), "接上去之后走查仍应恰好走到 EOF（这个嫁接是良构的）")
            self.assertEqual(walked["bones"], 1, "接上去的骨段没有被认出来 ⇒ 段走查是空的")
            self.assertEqual(walked["cameras"], len(want["camera_keys"]),
                             "%s：嫁接之后相机段仍应被认出来" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
