#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 58：真 MMD 的「插值曲线归哪根键管辖」见证入库 + ★ 会失败的判据 ★。

### 这份判什么

一段骨键的插值曲线（64 字节块）**归段左端那根键、还是右端（目标键）管辖**。
动作 `assets/fixtures/two-key-attribution.vmd` 在根骨 `全ての親` 上只有帧 0/30 两根键，
两根键的块**故意做得不同**（键 0 = (110,10,120,120)，键 1 = (10,110,20,120)）⇒
中帧姿态**只会匹配一种解释**。真 MMD 逐帧采到的世界矩阵就是答案（入库在
`assets/oracle/t11-two-key-attribution/oracle.jsonl`）。

★ 为什么必须有这份真数据 ★：自造的 2 键 VMD + 我们自己的解析解只能判「我们按我们的规则算」，
**对左键/右键都能变绿**（见 tests/test_18_interp_curve_attribution.py 的登记）—— 归属方向
只有真 MMD 能判。票 51 删掉了原来挂在第三方资产上的 RealOracleTest；本票用**我们自己的**
模型与动作重采（模型/动作都是入库样机 ⇒ 按 ADR-0005 可入库），把那条判据立回库内字节上。

### 三条用例（每条都配会失败的路）

1. **入库普查 + 形状**：`status.json` ⇄ `assets/oracle/**` ⇄ 实际字节恰好对上（复用票 28/48 的
   唯一普查实现）；这份是**第一份入库的 `/2` provenance** ⇒ 按 `/2` 校验（`switches`、
   `physics_reset`、`collector_sha256` 都在），且 `vertices: "none"` ⇒ **没有** `vertex_stream`
   （合法的「没有那条流」）。两份文件的 sha256 钉在下面 ⇒ 改一个字节先红。
2. **归属判据**：`dump_bones` 跑帧 0..30，取 `全ての親` 世界矩阵，与入库的 MMD 逐帧比。
   先比帧 0/帧 30 的**输入一致性**（不一致就不比答案）；再判帧 1..29 的最大差 ≤ 阈值。
   阈值 = **实测**：最大测地角 **0.033669°**（帧 23）、最大旋转分量差 **1.270e-04**（帧 5）
   ⇒ 这里写 0.1° / 1e-3（约 3x / 8x 余量；左键归属实测 72.606204°，差三个数量级）。
3. **反证（会失败的那一侧）**：把两根键的 64 字节块**对调**写进副本（= 左键归属），
   再跑同一个 `dump_bones` ⇒ **判据必须不成立**（实测最大 72.606204°，帧 10）。
   两条用例共用同一个判据函数 `criterion_holds`，所以「正控绿 / 反证红」判的是**同一条**规则。

### 记账事实（读的就是入库字节）

| 项 | 值 |
|---|---|
| 来源 | `.dsh/ground/collect/t11-two-key-attribution/out/{oracle.jsonl,provenance.json}` |
| 入库 | `assets/oracle/t11-two-key-attribution/`（**零改动**：逐字节复制、没有 `ingest` 块） |
| oracle.jsonl | 186 样本（6 骨 × 31 帧），sha256 `2162a149…0b2` |
| provenance.json | `/2`，sha256 `ac64f0a1…4ad`；`switches` = physics_enabled true / morph_weights 0 / ik_tracks untouched；`physics_reset=false` |
| 结果 | ★ 与我们的产品归属（**右端点/目标键**）一致 ⇒ **没有要改 `src/**` 的东西** ★ |

★ `physics_reset=false` 的记账提醒 ★：采集时没记/没做「reset 物理 → 播到第 0 帧」。本动作只驱动
`全ての親`（`parent=-1`、不在任何 IK 链、不挂刚体），且帧 0/30 两侧姿态逐位相同、中帧只差浮点噪声
⇒ 归属结论不受影响；但按 ADR-0009 这份数据的**帧 0 不能当物理初始条件**用。
"""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import oracle_common as oc  # noqa: E402
import test_28_clean_ik_truth_ingest as t28  # noqa: E402 —— 目录普查的唯一实现（复用，不写第二份）

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t58")

SAMPLE = "t11-two-key-attribution"
DIR = os.path.join(ORACLE, SAMPLE)
ORACLE_JSONL_SHA256 = "2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2"
PROVENANCE_SHA256 = "ac64f0a10691e68881532207c5532fc598a3f87ee3f22998151d7ed6719394ad"
# ★ 采集器那份**历史版本**的字节（入库 provenance 里记的值）★：2026-09-30 的裁决把它收编进唯一实现
# （`tools/hashing.py`）⇒ 本仓那份从此是新版本；**入库记录不同步改**（票 05：provenance 的历史不许改）。
COLLECTOR_SHA256 = "674749c841f1984a56523fce5d5b165e98a02557da6acdab4a9199dbc317aafb"
PMX_FIXTURE = "single-leg-ik.pmx"
VMD_FIXTURE = "two-key-attribution.vmd"
BONE = u"全ての親"
BONES_ALL = [0, 1, 2, 3, 4, 5]
FRAMES = (0, 30)
ROWS = 186

# ★ 阈值：实测（帧 1..29）★ 最大测地角 0.033669°（帧 23）、最大旋转分量差 1.270e-04（帧 5）。
#   取 0.1° / 1e-3（约 3x / 8x 余量）。对照：把两块互换（左键归属）后最大 72.606204°（帧 10）。
MAX_MID_ANGLE_DEG = 0.1
MAX_ROT_COMPONENT_DIFF = 1e-3
# 反证那一侧必须**远远**超差：实测最大 72.606204°、最小 7.778049°（帧 29）⇒ 门槛取 10°。
FLIPPED_MIN_ANGLE_DEG = 10.0

VMD_HEADER = 30 + 20
BONE_STRIDE = 111
BLOCK_OFFSET_IN_RECORD = 47
BLOCK_BYTES = 64
KEY_FRAMES = (0, 30)


def sha256_of(path):
    return oc.sha256_of(path)


def load_rows(path):
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def by_frame(rows, bone=BONE):
    return {row["frame"]: row["m"] for row in rows if row["bone"] == bone}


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


def run_dump(motion, tag):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "t58-%s.jsonl" % tag)
    proc = subprocess.run([require_mmdm(), "dump_bones", "--model", os.path.join(FIXTURES, PMX_FIXTURE),
                           "--motion", motion, "--start", str(FRAMES[0]), "--end", str(FRAMES[1]),
                           "--output", out],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=300)
    if proc.returncode != 0:
        raise AssertionError("dump_bones 失败（%s）：\n%s\n%s" % (tag, proc.stdout, proc.stderr))
    return by_frame(load_rows(out))


def interpolate_blocks(blob, first, second):
    """把第 `first` 与第 `second` 根骨键的 64 字节插值块**对调**（返回新字节）。"""
    out = bytearray(blob)
    offset = VMD_HEADER
    count = struct.unpack_from("<i", out, offset)[0]
    offset += 4
    assert count == 2, "two-key-attribution.vmd 的骨键数 = %d，声明的 2" % count
    starts = []
    for index in range(count):
        starts.append(offset + BLOCK_OFFSET_IN_RECORD)
        offset += BONE_STRIDE
    a = bytes(out[starts[first]:starts[first] + BLOCK_BYTES])
    b = bytes(out[starts[second]:starts[second] + BLOCK_BYTES])
    out[starts[first]:starts[first] + BLOCK_BYTES] = b
    out[starts[second]:starts[second] + BLOCK_BYTES] = a
    return bytes(out), starts


def rotation_matrix(m):
    return [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]


def angle_from_identity_deg(m):
    r = rotation_matrix(m)
    trace = r[0][0] + r[1][1] + r[2][2]
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


def geodesic_deg(a, b):
    """世界矩阵旋转部分之间的测地角（度）：R(a)^T R(b) 的转角。"""
    ra, rb = rotation_matrix(a), rotation_matrix(b)
    relative = [[sum(ra[k][i] * rb[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    trace = relative[0][0] + relative[1][1] + relative[2][2]
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


def rot_component_diff(a, b):
    return max(abs(a[i] - b[i]) for i in (0, 1, 2, 4, 5, 6, 8, 9, 10))


def mid_frame_agreement(ours, mmd):
    """帧 1..29 上我们的产物 vs MMD 的最大差（角度 + 矩阵分量）。"""
    worst = {"angle": 0.0, "angle_frame": None, "component": 0.0, "component_frame": None}
    for frame in range(1, 30):
        angle = geodesic_deg(ours[frame], mmd[frame])
        if angle > worst["angle"]:
            worst["angle"], worst["angle_frame"] = angle, frame
        component = rot_component_diff(ours[frame], mmd[frame])
        if component > worst["component"]:
            worst["component"], worst["component_frame"] = component, frame
    return worst


def criterion_holds(stats):
    """★ 判据本体（正控与反证共用）★：帧 1..29 的最大差必须在实测阈值内。"""
    return (stats["angle"] <= MAX_MID_ANGLE_DEG and stats["component"] <= MAX_ROT_COMPONENT_DIFF)


def print_table(mmd, orig, swapped):
    print("[t58] %4s | %10s %10s %10s | %10s %10s" %
          ("f", "MMD deg", "our deg", "swap deg", "MMD-our", "MMD-swap"))
    for frame in range(FRAMES[0], FRAMES[1] + 1):
        print("[t58] %4d | %10.4f %10.4f %10.4f | %10.4f %10.4f" %
              (frame, angle_from_identity_deg(mmd[frame]),
               angle_from_identity_deg(orig[frame]),
               angle_from_identity_deg(swapped[frame]),
               geodesic_deg(mmd[frame], orig[frame]),
               geodesic_deg(mmd[frame], swapped[frame])))


class IngestCensusTest(unittest.TestCase):
    """★ 入库普查 + `/2` 形状 + 逐条 pin + 零改动 ★"""

    def test_the_census_and_the_reader_gate_agree(self):
        status = oc.load_json(os.path.join(ORACLE, "status.json"))
        problems = t28.census_problems(ORACLE, status)
        self.assertEqual(problems, [], "普查不一致：\n  " + "\n  ".join(problems))
        gate, checked, files = oc.check_all_provenances(ORACLE, FIXTURES)
        self.assertEqual(gate, [], "读侧门槛报问题了：\n  " + "\n  ".join(gate))
        self.assertGreater(checked, 0)
        self.assertEqual(files, len(oc.iter_provenance_files(ORACLE)))
        recorded = {entry["sample"]: entry for entry in status["collected_samples"]}
        self.assertIn(SAMPLE, recorded, "票 58 的这份没进 status.json 的 collected_samples")
        self.assertEqual(recorded[SAMPLE]["samples"], ROWS)
        self.assertEqual(recorded[SAMPLE]["frames"], "0..30")
        self.assertEqual(recorded[SAMPLE]["sha256"], ORACLE_JSONL_SHA256)
        self.assertEqual(recorded[SAMPLE]["provenance_sha256"], PROVENANCE_SHA256)
        print("[CENSUS] 骨骼级 %d 份 / %d 样本；顶点级 %d 次"
              % (len(status["collected_samples"]),
                 sum(entry["samples"] for entry in status["collected_samples"]),
                 len(status["collected_vertex_samples"])))

    def test_the_ingested_bytes_are_pinned_and_the_shape_is_v2(self):
        oracle_path = os.path.join(DIR, "oracle.jsonl")
        provenance_path = os.path.join(DIR, "provenance.json")
        self.assertEqual(sha256_of(oracle_path), ORACLE_JSONL_SHA256)
        self.assertEqual(sha256_of(provenance_path), PROVENANCE_SHA256)
        provenance = oc.load_json(provenance_path)
        rows = load_rows(oracle_path)

        # 形状：**第一份入库的 /2**（不是 /1 ⇒ 开关值不是 UNKNOWN，而是逐字记下来的）
        self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V2,
                         "票 58 的这份是 /2；把它降成 /1 就是把开关值读成未知")
        self.assertEqual(oc.check_provenance_schema(provenance, source=SAMPLE), [])
        self.assertEqual(oc.check_provenance_inputs(provenance, source=SAMPLE), [])
        self.assertEqual(oc.provenance_switches(provenance),
                         {"physics_enabled": True, "morph_weights": 0, "ik_tracks": "untouched"})
        self.assertIs(oc.provenance_physics_reset(provenance), False,
                      "这份记的是 physics_reset=false（布尔）—— 不许用 null 冒充")
        self.assertEqual(oc.provenance_collector(provenance)["sha256"], COLLECTOR_SHA256)
        # ★ 记录是**历史值**（2026-09-30 的裁决）★：collector_sha256 记的是**当时在跑的那份副本**的字节
        # （见同一份 provenance 的 collector_path），而采集器已经收编进唯一实现（`tools/hashing.py`）——
        # 本仓那份从此是新版本。**记录不同步改**（票 05：provenance 的历史不许改），所以这里钉的是
        # 「记录没被同步过来」，不是「两边相等」；真要更新它，就重新采一份数据，把这两个常量与记录一起
        # 有意地改掉。
        collector = os.path.join(ROOT, "scripts", "mmd_oracle_collect.py")
        if os.path.isfile(collector):
            self.assertNotEqual(sha256_of(collector), COLLECTOR_SHA256,
                                "入库的 collector_sha256 是**历史值**（当时那份副本的字节）；它等于本仓"
                                "这份说明有人把记录同步过来了 —— 那会把 provenance 的历史改掉")
        self.assertIsNone(oc.provenance_vertex_stream(provenance),
                          "配置 vertices=none ⇒ 没有顶点流（合法的『没有那条流』，不是未知）")

        # 逐条 pin：模型/动作就是 assets/fixtures/ 里那两份字节（ADR-0005 可入库的前提）
        self.assertEqual(oc.check_provenance_pins(provenance, FIXTURES, source=SAMPLE), [])
        names = {os.path.basename(str(path).replace("\\", "/"))
                 for _, path, _ in oc.provenance_pins(provenance)}
        self.assertEqual(names, {PMX_FIXTURE, VMD_FIXTURE})
        self.assertTrue(provenance["collected"])
        self.assertTrue(provenance["manual_step"])
        self.assertIn("MikuMikuDance", provenance["mmd_version"])
        self.assertEqual(provenance["sample"], SAMPLE)
        self.assertEqual(provenance["samples"], ROWS)
        self.assertEqual(provenance["frames"], {"start": FRAMES[0], "end": FRAMES[1]})
        self.assertEqual(provenance["bones"], {"0": BONES_ALL})
        self.assertIn("3/7/11", provenance["matrix_layout"])

        # 样本数 == 行数（独立解析）；帧号连续、每帧 6 骨各一条、矩阵正交归一
        self.assertEqual(len(rows), ROWS)
        self.assertEqual(sorted({row["frame"] for row in rows}), list(range(FRAMES[0], FRAMES[1] + 1)))
        self.assertEqual(sorted({row["idx"] for row in rows}), BONES_ALL)
        self.assertEqual(sorted({row["bone"] for row in rows}),
                         sorted([u"全ての親", u"左つま先", u"左ひざ", u"左足", u"左足首", u"左足ＩＫ"]))
        per_frame = {}
        worst_ortho = 0.0
        for row in rows:
            self.assertEqual(set(row), {"frame", "bone", "idx", "m"})
            self.assertEqual(len(row["m"]), 16)
            per_frame.setdefault(row["frame"], []).append(row["idx"])
            block = [row["m"][0], row["m"][1], row["m"][2], row["m"][4], row["m"][5], row["m"][6],
                     row["m"][8], row["m"][9], row["m"][10]]
            for i in range(3):
                worst_ortho = max(worst_ortho, abs(sum(block[3 * i + k] ** 2 for k in range(3)) - 1.0))
                for j in range(i + 1, 3):
                    worst_ortho = max(worst_ortho, abs(sum(block[3 * i + k] * block[3 * j + k]
                                                         for k in range(3))))
        self.assertLess(worst_ortho, 1e-5)
        for frame, indices in per_frame.items():
            self.assertEqual(len(indices), len(set(indices)), "帧 %d 的骨索引重复" % frame)
            self.assertEqual(sorted(indices), BONES_ALL, "帧 %d 的骨不齐" % frame)
        print("[t58] 入库：%d 样本 / %d 骨 / 帧 %d..%d；provenance schema=%s；pin=%s"
              % (len(rows), len(BONES_ALL), FRAMES[0], FRAMES[1], oc.provenance_schema(provenance),
                 ", ".join(sorted(names))))

    def test_zero_edit_against_the_collected_site_when_present(self):
        """**零改动**：采集现场在场时逐字节 `cmp`；不在场只打印 `[INFO]`（**不 skip**）。"""
        site = os.path.join(ROOT, ".dsh", "ground", "collect", SAMPLE, "out")
        if not os.path.isdir(site):
            print("[INFO] 采集现场不在本机（%s）⇒ 只核对仓库内的链路（这正是入库要消除的那条依赖）" % site)
            return
        for name, digest in (("oracle.jsonl", ORACLE_JSONL_SHA256),
                             ("provenance.json", PROVENANCE_SHA256)):
            with open(os.path.join(site, name), "rb") as handle:
                raw = handle.read()
            with open(os.path.join(DIR, name), "rb") as handle:
                ingested = handle.read()
            self.assertEqual(raw, ingested, "%s：入库副本与采集现场不是逐字节相同" % name)
            self.assertEqual(hashing.sha256_bytes(raw), digest, name)
        provenance = oc.load_json(os.path.join(DIR, "provenance.json"))
        self.assertNotIn("ingest", provenance, "入库是零改动 ⇒ 不许有 ingest 块")
        print("[INFO] 采集现场在场：oracle.jsonl / provenance.json 逐字节相同；provenance 无 ingest 块")


class AttributionWitnessTest(unittest.TestCase):
    """★ 归属判据：我们的求值 vs 入库的真 MMD；反证 = 互换两块 ⇒ 必须红 ★"""

    @classmethod
    def setUpClass(cls):
        cls.mmd = by_frame(load_rows(os.path.join(DIR, "oracle.jsonl")))
        cls.orig = run_dump(os.path.join(FIXTURES, VMD_FIXTURE), "orig")
        with open(os.path.join(FIXTURES, VMD_FIXTURE), "rb") as handle:
            blob = handle.read()
        cls.original_sha = hashing.sha256_bytes(blob)
        swapped, starts = interpolate_blocks(blob, 0, 1)
        cls.swapped_sha = hashing.sha256_bytes(swapped)
        cls.swapped_bytes_diff = sum(1 for i in range(len(blob)) if blob[i] != swapped[i])
        # 互换的只是两根键的 64 字节块 —— 记录它的偏移范围，供反证打印
        cls.swapped_range = (starts[0], starts[1] + BLOCK_BYTES)
        os.makedirs(TMP, exist_ok=True)
        cls.swapped_path = os.path.join(TMP, "two-key-attribution-swapped.vmd")
        with open(cls.swapped_path, "wb") as handle:
            handle.write(swapped)
        cls.swapped = run_dump(cls.swapped_path, "swapped")

    def test_the_motion_is_the_fixture_we_think_it_is(self):
        with open(os.path.join(FIXTURES, VMD_FIXTURE), "rb") as handle:
            blob = handle.read()
        self.assertEqual(len(blob), 296)
        self.assertEqual(self.original_sha, "ff9d72d4c91324790cf72afd3bf802079323f97ba15853e7b14aeca94eef0334")
        self.assertNotEqual(self.swapped_sha, self.original_sha)
        self.assertEqual(self.swapped_bytes_diff, 80, "互换两块应当只动 80 个字节（40 对不同）")
        # 反证的有效性前提：互换块以后**只有插值块**变了（帧号/四元数/平移一个都没动）
        self.assertEqual(os.path.getsize(self.swapped_path), 296)

    def test_the_inputs_are_consistent_at_the_two_keys(self):
        """★ 先比输入 ★：帧 0 与帧 30 上我们的姿态必须与 MMD 逐位相同，否则中帧的对比不算数。"""
        for frame in KEY_FRAMES:
            self.assertEqual(geodesic_deg(self.orig[frame], self.mmd[frame]), 0.0,
                             "帧 %d 的输入不一致 ⇒ 不许比答案" % frame)
            for index in (3, 7, 11):
                self.assertEqual(self.orig[frame][index], self.mmd[frame][index],
                                 "帧 %d 的平移分量 %d 不一致" % (frame, index))
        print("[t58] 输入一致性：帧 0/30 的世界矩阵逐位相同（测地角 0.000000000°）")

    def test_our_evaluation_matches_the_ingested_real_mmd(self):
        """★ 正控 ★：帧 1..29 上我们的右键归属与真 MMD 一致（阈值 = 实测）。"""
        print_table(self.mmd, self.orig, self.swapped)
        stats = mid_frame_agreement(self.orig, self.mmd)
        print("[t58] 帧 1..29 我们 vs MMD：最大测地角 %.6f°（帧 %s）；最大旋转分量差 %.3e（帧 %s）"
              % (stats["angle"], stats["angle_frame"], stats["component"], stats["component_frame"]))
        self.assertTrue(criterion_holds(stats),
                        "我们的归属与真 MMD 不一致：最大测地角 %.6f° > %.6f°（阈值来自实测 0.033669°）"
                        % (stats["angle"], MAX_MID_ANGLE_DEG))

    def test_swapping_the_two_blocks_turns_the_criterion_red(self):
        """★ 反证（能红）★：把两根键的块对调（= 左键归属）⇒ 同一条判据必须不成立。"""
        stats = mid_frame_agreement(self.swapped, self.mmd)
        print("[t58] 反证（键 0/键 30 的 64 字节块对调，只动 %d 个字节；sha %s -> %s）："
              % (self.swapped_bytes_diff, self.original_sha[:16], self.swapped_sha[:16]))
        print("[t58]   互换后（左键归属）vs MMD：最大测地角 %.6f°（帧 %s）；最大旋转分量差 %.3e（帧 %s）；"
              "最小测地角 %.6f°"
              % (stats["angle"], stats["angle_frame"], stats["component"], stats["component_frame"],
                 min(geodesic_deg(self.swapped[frame], self.mmd[frame])
                     for frame in range(1, 30))))
        print("[t58]   判据（阈值 %.4f° / %.0e）在互换后成立？ %s"
              % (MAX_MID_ANGLE_DEG, MAX_ROT_COMPONENT_DIFF, criterion_holds(stats)))
        self.assertFalse(criterion_holds(stats),
                         "互换两块后判据仍然成立 ⇒ 这条判据没有牙（它判不出归属）")
        self.assertGreater(stats["angle"], FLIPPED_MIN_ANGLE_DEG,
                           "互换后与 MMD 的差（%.6f°）没有远超阈值 ⇒ 这条件分不开两种归属"
                           % stats["angle"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
