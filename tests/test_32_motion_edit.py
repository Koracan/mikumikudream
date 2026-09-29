#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 32：内存内编辑算子（motion_set_key / motion_delete_key）的**记录脚本**判据与点名拒绝。

## 被测的形状

两个算子的语义是「插入或替换 / 删掉 (骨, 帧) 上的**那一条**键，其余键、其余轨道、**扁平记录顺序**
一个字节都不动」。判据因此不是「大致像」，而是一条**记录脚本**（record script）：

    F' == apply_record_script(F, E)
      ① 骨段：源文件那 n 条 111 字节记录保持原顺序；被点名的「替换」留在**原槽位**、只改被点名的
         12/16 个字节（名字段与 64 字节插值块**逐字节不变**，含票 25 的原字节）；被点名的「删除」消失；
         每条「插入」按「同轨按帧号的邻居」插在 prev 记录之后（没有 prev 就插在 next 之前；
         该轨没有源键就追加在整段之后）；
      ② 骨段之外（形态/相机/灯光/自阴影/IK/版本/模型名字段）与 F **逐字节相同**；
      ③ 偏移：插入点之后 +111×k、删除点之后 -111×k。

**期望值从哪来（不是被测实现自己造的）**：本文件用源文件的**原始字节** + 上面那条规则在 Python 里
重算整份产物（记录定长 111 字节），再与算子写出的文件逐字节比。49 行那条规则在 C++ 侧的实现在
src/eval/vmd_draft.cpp；两条互相独立，对不上就红。

## 会红的路径（反证）

  1. 让写侧重排扁平记录顺序 ⇒ InterleavedPrototypeTest 红（入库样机 content-rich.vmd，同一骨名的
     连续段 85 > 轨数 12）；
  2. 让替换丢掉 raw_interpolation / raw_name_field ⇒ Fixture/Real 的替换用例红（这些样机的 64 字节块
     本来就不是规范块，见本文件打印的 block_canonical 证据）；
  3. 让「插入」变成整段重写 ⇒ 插入用例的整文件比对红；
  4. 让未知骨静默跳过 ⇒ RefusalTest 红（rc 与点名两条都判）；
  5. 让锚点规则的组内顺序反过来 ⇒ 插入的槽位断言红。

跑法：<python> tests/run_all.py（或 cmd //c tools\\test.bat；GUI 那几批要 MMDM_QT_ROOT）
"""
import hashlib
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)


MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t32_motion_edit")

# VMD 的字节布局（src/io/vmd_file.cpp）：签名 30 + 模型名 20 + 骨段计数 4 + 111/条。
SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5
HEADER = 30 + 20
BONE_STRIDE = 111          # 15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值
# MMD 新建关键帧的**线性**默认曲线（票 35：inserted_key_curves 的「没有邻居」那一档）。
DEFAULT_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))
MORPH_STRIDE = 23
CAMERA_STRIDE = 61
LIGHT_STRIDE = 28
SELF_SHADOW_STRIDE = 9
IK_STRIDE = 9
IK_ENABLE_STRIDE = 21

# ★ 票 55b ★：扁平记录顺序 / 非规范块这两条原来读 .dsh/ground/ 下的第三方资产 —— 改读**入库样机**
# content-rich.{pmx,vmd}（票 55a 生成、随仓库走；缺了是**红**，不是 skip）。它为什么够用（实测）：
# 119 条骨记录 / 12 个骨名 / 记录按帧号**铺平交错**（同一骨名的连续段 85 > 轨数 12）/ 107 条非规范插值块 /
# 左腕 在帧 0 与 50 上有键 ⇒ 插入帧 10 的左右邻居是 0 与 50，左腕@0 的扁平下标是 4。
CONTENT_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
# ★ 票 52：cam-authored 那两份改读**库内** assets/mmd-authored/（票 48 零改动入库）★
# 它们随仓库走 ⇒ 缺了是**红**（不是 skip）：没有「本机没采过」这回事。
# 判据的常数一个都没改（rc=1、首差 byte 367 / 184、`source_not_reproducible` 点名）。
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)


def mmd_authored(*relparts):
    """要一份库内的真实 MMD 产物（路径相对 assets/mmd-authored/）：**缺了就是红**，不是 skip。

    库内字节随仓库走（票 48 零改动入库）⇒ 不依赖任何本机采集现场，"干净克隆 ⇒ 响亮 skip"
    那条针对 `.dsh/` 下第三方采集的纪律不适用：它不在 = 这棵树不完整。
    """
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
            % path)
    return path


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*args):
    argv = [MMDM] + [str(a) for a in args]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc


def output_text(proc):
    return proc.stdout + proc.stderr


def fixed_name_bytes(text, size):
    raw = text.encode("cp932")
    assert len(raw) <= size, text
    return raw + b"\x00" * (size - len(raw))


def bone_records(blob):
    """骨段：[(名字字节, 帧, 111 字节原始记录, 记录起点)] + 段的结束偏移。"""
    count = struct.unpack_from("<i", blob, HEADER)[0]
    start = HEADER + 4
    records = []
    for index in range(count):
        offset = start + index * BONE_STRIDE
        raw = blob[offset:offset + BONE_STRIDE]
        records.append((raw[:15].split(b"\x00", 1)[0], struct.unpack_from("<I", raw, 15)[0], raw, offset))
    return records, start + count * BONE_STRIDE


def curve_fields(block):
    """64 字节块的 4 条曲线 → [(x1,y1,x2,y2) x4]（layouts: src/io/vmd_file.cpp read_bone_interpolation）。"""
    curves = []
    for channel in range(4):
        values = block[channel * 16:(channel + 1) * 16]
        curves.append((values[0], values[4], values[8], values[12]))
    return curves


def canonical_block(curves):
    """规范插值块（src/io/vmd_file.cpp canonical_bone_interpolation_block 的布局，按文档重写一遍）。"""
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = bytearray()
    for row in rows:
        out += bytes(row)
    return bytes(out)


def with_bone_count(blob, count):
    """把骨段计数改成 count（记录脚本的另一半：整份文件的计数也要对上）。"""
    return blob[:HEADER] + struct.pack("<i", count) + blob[HEADER + 4:]


def record_bytes(name, frame, position, rotation, block):
    return (fixed_name_bytes(name, 15) + struct.pack("<I", frame) + struct.pack("<3f", *position)
            + struct.pack("<4f", *rotation) + block)


def first_bone_of(blob):
    records, _ = bone_records(blob)
    return records[0][0].decode("cp932", "replace")


def assert_no_product(test, path):
    test.assertFalse(os.path.exists(path), "被拒绝的运行留下了产物：%s" % path)


class FixtureRecordScriptTest(unittest.TestCase):
    """单腿 IK 样机（1 条轨 / 2 条记录 / 帧 0 与 30）：三种编辑的整文件记录脚本。

    这份样机的 64 字节插值块**不是**规范块（本类开头会断言这一点）⇒ 它同时是「原字节必须原样带走」的靶子。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        cls.source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        cls.blob = read_bytes(cls.source)
        cls.records, cls.bone_end = bone_records(cls.blob)
        cls.bone = cls.records[0][0].decode("cp932", "replace")

    def test_the_python_record_script_layout_matches_the_frozen_golden_block(self):
        """本文件的 canonical_block 是**独立重写**的一遍；先用票 25 冻结的默认块把它钉住。"""
        default = canonical_block([(20, 20, 107, 107)] * 4)
        golden = bytes([
            20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
            20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
            20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
            20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0,
        ])
        self.assertEqual(default, golden, "本文件的规范块布局与票 25 的黄金字节不一致")

    def test_the_fixture_block_carries_a_non_default_Y_curve(self):
        """这份样机的插值块里 Y 通道不是默认曲线（64,8,95,96）⇒ 替换时那条曲线也必须原样带走。"""
        raw = self.records[0][2][47:111]
        curves = curve_fields(raw)
        self.assertEqual(raw, canonical_block(curves), "这份样机的块不是『曲线的规范编码』")
        self.assertNotEqual(curves[1], (20, 20, 107, 107), "Y 通道是默认曲线 ⇒ 换一份能测曲线的样机")

    def test_insert_splices_one_record_after_its_frame_neighbour(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-insert.vmd")
        if os.path.exists(out):
            os.remove(out)
        # 左足ＩＫ 的键在帧 0 与 30 ⇒ 往帧 15 插：prev = 帧 0 那条，next = 帧 30 那条。
        rotation = (0.0, 0.0, 0.25881905, 0.96592583)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "15", "--translation", "1,2,3",
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        # 期望值：Python 从源字节重算（新键的曲线取**右邻**= 帧 30 那条的曲线，块按规范编码重建）。
        right = self.records[1]
        new_record = record_bytes(self.bone, 15, (1.0, 2.0, 3.0), rotation,
                                  canonical_block(curve_fields(right[2][47:111])))
        splice = self.records[0][3] + BONE_STRIDE
        expected = with_bone_count(self.blob[:splice] + new_record + self.blob[splice:], len(self.records) + 1)
        self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, "产物必须正好长一条 111 字节的记录")
        self.assertEqual(got, expected, "插入的记录没有落在『同一轨按帧号的邻居』之间，或字节不对")
        # 骨段之外的段逐字节相同
        self.assertEqual(got[self.bone_end + BONE_STRIDE:], self.blob[self.bone_end:], "骨段之外的段被改了")

    def test_replace_changes_only_the_named_bytes_and_keeps_the_raw_block(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-replace.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, -0.5, 0.8660254)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "30",
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        offset = self.records[1][3]
        expected = (self.blob[:offset + 31] + struct.pack("<4f", *rotation)
                    + self.blob[offset + 47:])
        self.assertEqual(got, expected, "替换只能改被点名的 16 字节（名字段与 64 字节插值块必须原样）")
        # 显式再钉一次：64 字节块与原来逐字节相同（它不是规范块）
        self.assertEqual(got[offset + 47:offset + 111], self.blob[offset + 47:offset + 111])

    def test_a_key_inserted_into_a_track_with_no_keys_uses_the_default_curve(self):
        """★ 票 35 的牙口（编辑这一侧，第一档）★：一条源键都没有的轨 ⇒ 新键取**默认曲线**（20,20,107,107）。

        期望值不来自被测实现：默认块按 src/io/vmd_file.cpp 的 canonical 布局在本文件里重写一遍
        （canonical_block(DEFAULT_CURVES)，布局本身另有黄金字节自检）。

        **载体由票 37 换过（原载体 左足）**：票 37 之后，帧 15 上的 **左足** 是被模型自带 IK（左足ＩＫ）
        解出来的**链节骨**，往它上面写旋转键会被算子**点名拒绝**（键承载不住那个姿态）—— 那是被测行为
        真的变严了，所以换脚手架、不换判据。本用例的前提与判据一字未改，只有**一个常量**跟着动了：
        记录里那 15 字节的名字段（左足 -> 左つま先，故 expected_record 的字节与长度跟着变）。
        新载体 左つま先 的前提由 tests/test_37_refuse_ik_solved_keys.py 的
        test_the_new_carrier_keeps_the_premise 逐条钉住：(a) 这份动作里没有 左つま先 的轨、
        (b) 它自己的局部旋转里没有 IK 贡献（IK 开/关两份动作里它与父骨的**相对**变换在 1e-6 量级内不变，
            而对照 左ひざ 差 2.0 —— 见那条用例打印的数字）、
        (c) 它不是付与子（这份模型一根付与骨都没有）、(d) 帧 15 上一条键都没有。
        """
        work = ensure_work()
        out = os.path.join(work, "fixture-insert-default.vmd")
        if os.path.exists(out):
            os.remove(out)
        # 左つま先 在这份样机的动作里一条键都没有（只有 左足ＩＫ 有）⇒ 新键没有任何邻居。
        self.assertEqual([r for r in self.records if r[0].decode("cp932", "replace") == "左つま先"], [],
                         "这份样机的 左つま先 居然有键 ⇒ 它不是「没有邻居」那个档")
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", "左つま先", "--frame", "15", "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        bones_end = HEADER + 4 + BONE_STRIDE * len(self.records)
        expected_record = record_bytes("左つま先", 15, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0),
                                       canonical_block(DEFAULT_CURVES))
        expected = with_bone_count(self.blob[:bones_end] + expected_record + self.blob[bones_end:],
                                   len(self.records) + 1)
        self.assertEqual(got, expected,
                         "没有邻居的新键没有取默认曲线（左つま先@15 落在骨段末尾）")

    def test_a_key_inserted_after_the_last_key_takes_the_left_neighbour(self):
        """★ 票 35 的牙口（编辑这一侧，第二档）★：没有右邻 ⇒ 取**左邻**的曲线。

        手工样机：给 左つま先 补一条帧 40 的记录（源文件的字节 + 一条记录，计数 +1）⇒ max_frame = 40
        而 左足ＩＫ 的最后一条键在 30 ⇒ 往帧 35 插的新键**没有右邻**（左邻 = 帧 30，它的曲线不是默认）。
        """
        work = ensure_work()
        hand = os.path.join(work, "left-neighbour.vmd")
        bones_end = HEADER + 4 + BONE_STRIDE * len(self.records)
        extra = record_bytes("左つま先", 40, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0),
                             canonical_block(DEFAULT_CURVES))
        hand_blob = with_bone_count(self.blob[:bones_end] + extra + self.blob[bones_end:], len(self.records) + 1)
        with open(hand, "wb") as handle:
            handle.write(hand_blob)
        last = self.records[1]
        self.assertEqual(last[1], 30, "左足ＩＫ 的最后一条键不在帧 30 ⇒ 这份样机的前提变了")
        left_block = last[2][47:111]
        self.assertNotEqual(curve_fields(left_block), DEFAULT_CURVES,
                            "帧 30 的曲线就是默认曲线 ⇒ 这条判据抓不住「取左邻」")
        # 平移显式给（取样机的 float32 值）⇒ 这个用例只考**曲线**，不把求值器也拖进来。
        translation = struct.unpack_from("<3f", last[2], 19)
        out = os.path.join(work, "left-neighbour-out.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", hand,
                        "--bone", self.bone, "--frame", "35",
                        "--translation", ",".join(repr(v) for v in translation),
                        "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        expected_record = record_bytes(self.bone, 35, translation, (0.0, 0.0, 0.0, 1.0),
                                       canonical_block(curve_fields(left_block)))
        # 槽位：同轨的帧 30 那条之后（左邻 = prev），也就是 左つま先@40 那条之前 ⇒ 偏移 = 骨段末尾。
        expected = with_bone_count(hand_blob[:bones_end] + expected_record + hand_blob[bones_end:],
                                   len(self.records) + 2)
        self.assertEqual(got, expected, "没有右邻的新键没有取左邻（帧 30）的曲线，或槽位不对")

    def test_delete_removes_exactly_that_record(self):
        work = ensure_work()
        out = os.path.join(work, "fixture-delete.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_delete_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "30", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        offset = self.records[1][3]
        expected = with_bone_count(self.blob[:offset] + self.blob[offset + BONE_STRIDE:], len(self.records) - 1)
        self.assertEqual(got, expected, "删除必须正好去掉那一条 111 字节的记录")


class InterleavedPrototypeTest(unittest.TestCase):
    """入库样机 content-rich.vmd（119 条骨记录 / 12 个骨名 / 85 个交错段）——扁平记录顺序的靶子。"""

    @classmethod
    def setUpClass(cls):
        cls.source = CONTENT_MOTION
        cls.model = CONTENT_MODEL
        cls.blob = read_bytes(cls.source)
        cls.records, cls.bone_end = bone_records(cls.blob)
        cls.bone = "左腕"

    def test_insert_keeps_the_flat_record_order_and_only_adds_one_record(self):
        work = ensure_work()
        out = os.path.join(work, "prototype-insert.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, 0.25881905, 0.96592583)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "10", "--translation", "0.25,-0.5,0.125",
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        # 期望值：同一条规则在 Python 里重算 —— prev = 该轨里 frame < 10 的最大者（左腕@0）。
        same_track = [r for r in self.records if r[0].decode("cp932", "replace") == self.bone]
        previous = max((r for r in same_track if r[1] < 10), key=lambda r: r[1])
        following = min((r for r in same_track if r[1] > 10), key=lambda r: r[1])
        self.assertEqual(previous[1], 0)
        self.assertEqual(following[1], 50)
        new_record = record_bytes(self.bone, 10, (0.25, -0.5, 0.125), rotation,
                                  canonical_block(curve_fields(following[2][47:111])))
        splice = previous[3] + BONE_STRIDE
        expected = with_bone_count(self.blob[:splice] + new_record + self.blob[splice:], len(self.records) + 1)
        self.assertEqual(len(got), len(self.blob) + BONE_STRIDE, "必须正好多一条 111 字节记录")
        self.assertEqual(got, expected, "扁平记录顺序被重排，或新记录的槽位/字节不对")
        self.assertEqual(got[self.bone_end + BONE_STRIDE:], self.blob[self.bone_end:],
                         "骨段之外的段（形态/相机/IK…）被改了")

    def test_insert_slot_is_after_the_source_record_at_flat_index_4(self):
        """E3 的预测：左腕@10 的新记录落在扁平下标 5（左腕@0 的记录下标是 4）。"""
        work = ensure_work()
        out = os.path.join(work, "prototype-insert-slot.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", "10", "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        records, _ = bone_records(read_bytes(out))
        inserted = [i for i, r in enumerate(records)
                    if r[0].decode("cp932", "replace") == self.bone and r[1] == 10]
        self.assertEqual(len(inserted), 1, "插入的记录数不是 1")
        self.assertEqual(inserted[0], 5, "新记录不在左腕@0（下标 4）之后")
        self.assertEqual(records[4][1], 0)
        self.assertEqual(records[6][1], 0, "5 之后的记录不该被挤走")

    def test_the_prototype_really_has_non_canonical_blocks(self):
        """入库样机里非规范块 ≥ 100 条 —— 下面那条替换用例的靶子（没有它，那条用例是空的）。"""
        non_canonical = [r for r in self.records if r[2][47:111] != canonical_block(curve_fields(r[2][47:111]))]
        self.assertGreaterEqual(len(non_canonical), 100,
                                "content-rich.vmd 的非规范插值块少于 100 条（实测 107）⇒ 靶子没了")

    def test_replace_keeps_a_non_canonical_block_of_the_edited_record(self):
        work = ensure_work()
        # センター 在 content-rich.vmd 里带非规范插值块（107 条之一），而且它在 content-rich.pmx 里存在。
        bone = "センター"
        candidates = []
        for name_bytes, frame, raw, offset in self.records:
            if name_bytes.decode("cp932", "replace") != bone:
                continue
            block = raw[47:111]
            if block != canonical_block(curve_fields(block)):
                candidates.append((frame, raw, offset, block))
        self.assertTrue(candidates, "content-rich.vmd 的 %s 里没有带非规范插值块的可编辑记录" % bone)
        frame, raw, offset, block = candidates[0]
        out = os.path.join(work, "prototype-replace.vmd")
        if os.path.exists(out):
            os.remove(out)
        rotation = (0.0, 0.0, 0.5, 0.86602540)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", bone, "--frame", str(frame),
                        "--rotation", ",".join(repr(v) for v in rotation), "--output", out)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        got = read_bytes(out)
        self.assertEqual(len(got), len(self.blob), "替换不该改变文件长度")
        self.assertEqual(got[offset + 47:offset + 111], block, "那条记录的原字节插值块被重写了")
        self.assertEqual(got[:offset + 31], self.blob[:offset + 31])
        self.assertEqual(got[offset + 47:], self.blob[offset + 47:])

    def test_insert_then_delete_gives_the_prototype_source_back(self):
        work = ensure_work()
        inserted = os.path.join(work, "prototype-roundtrip-insert.vmd")
        deleted = os.path.join(work, "prototype-roundtrip-delete.vmd")
        for path in (inserted, deleted):
            if os.path.exists(path):
                os.remove(path)
        first = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                         "--bone", self.bone, "--frame", "10", "--rotation", "0,0,0,1", "--output", inserted)
        self.assertEqual(first.returncode, 0, output_text(first))
        second = run_mmdm("motion_delete_key", "--model", self.model, "--motion", inserted,
                          "--bone", self.bone, "--frame", "10", "--output", deleted)
        self.assertEqual(second.returncode, 0, output_text(second))
        self.assertEqual(read_bytes(deleted), self.blob,
                         "插入再删除必须**逐字节**回到入库样机（13373 字节）")


class IdempotenceTest(unittest.TestCase):
    """同一条编辑再来一次：数据已经等于参数值 ⇒ 不写、不推 journal、产物逐字节不变。"""

    def test_second_identical_edit_is_a_noop_with_the_same_bytes(self):
        work = ensure_work()
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        bone = first_bone_of(read_bytes(source))
        once = os.path.join(work, "idem-1.vmd")
        twice = os.path.join(work, "idem-2.vmd")
        for path in (once, twice):
            if os.path.exists(path):
                os.remove(path)
        args = ["--model", model, "--bone", bone, "--frame", "30", "--rotation", "0,0,0.70710678,0.70710678"]
        first = run_mmdm("motion_set_key", "--motion", source, "--output", once, *args)
        self.assertEqual(first.returncode, 0, output_text(first))
        second = run_mmdm("motion_set_key", "--motion", once, "--output", twice, *args)
        self.assertEqual(second.returncode, 0, output_text(second))
        self.assertIn("motion_set_key.unchanged", output_text(second), "第二次必须点名『什么都没改』")
        self.assertEqual(read_bytes(twice), read_bytes(once), "幂等：同样输入两次产出逐字节相同")


class RefusalTest(unittest.TestCase):
    """拒绝要**点名**、rc 有纪律（运行器级 rc=2 / 算子级 rc=1，见票 32 的裁决 D2 = R1）、且不留产物。"""

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        cls.source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        cls.blob = read_bytes(cls.source)
        cls.bone = first_bone_of(cls.blob)
        cls.max_frame = max(frame for _, frame, _, _ in bone_records(cls.blob)[0])

    def _refuse(self, name, args, expect_rc, needles):
        work = ensure_work()
        out = os.path.join(work, name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key" if name.startswith("set") else "motion_delete_key", *args, "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, expect_rc, "%s：rc 不对（%d）：\n%s" % (name, proc.returncode, text))
        for needle in needles:
            self.assertIn(needle, text, "%s：没有点名 %r：\n%s" % (name, needle, text))
        assert_no_product(self, out)
        return proc

    def test_unknown_bone_is_named(self):
        self._refuse("set-unknown-bone",
                     ["--model", self.model, "--motion", self.source, "--bone", "Kokoro-no-such-bone",
                      "--frame", "0", "--rotation", "0,0,0,1"],
                     1, ["Kokoro-no-such-bone", "motion_set_key", "is not in model", "bones"])

    def test_frame_out_of_range_is_named(self):
        self._refuse("set-frame-out-of-range",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone,
                      "--frame", "99999", "--rotation", "0,0,0,1"],
                     1, ["99999", "outside [0,", "max frame"])

    def test_delete_without_a_key_is_named(self):
        self._refuse("delete-missing",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone,
                      "--frame", "7"],
                     1, ["no key at frame 7", "nothing to delete"])

    def test_no_new_value_is_a_flag_scope_refusal_with_rc_2(self):
        self._refuse("set-no-value",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone, "--frame", "0"],
                     2, ["--translation", "--rotation", "no new value"])

    def test_missing_required_param_is_rc_2(self):
        work = ensure_work()
        out = os.path.join(work, "set-missing-bone.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--frame", "0", "--rotation", "0,0,0,1", "--output", out)
        self.assertEqual(proc.returncode, 2, output_text(proc))
        self.assertIn("--bone", output_text(proc))
        assert_no_product(self, out)

    def test_degenerate_rotation_is_named(self):
        self._refuse("set-degenerate-rotation",
                     ["--model", self.model, "--motion", self.source, "--bone", self.bone,
                      "--frame", "0", "--rotation", "0,0,0,0"],
                     1, ["degenerate", "motion_set_key"])

    def test_ambiguous_duplicate_records_are_refused(self):
        work = ensure_work()
        hand = os.path.join(work, "duplicate-frame30.vmd")
        count = struct.unpack_from("<i", self.blob, HEADER)[0]
        body_start = HEADER + 4
        section = self.blob[body_start:body_start + BONE_STRIDE * count]
        # 复制第二条记录（帧 30）⇒ 同一 (骨, 帧) 上有两条记录（真实文件里 0 例，但 locate_span 明说可以）
        duplicate = (self.blob[:HEADER] + struct.pack("<i", count + 1) + section
                     + section[BONE_STRIDE:2 * BONE_STRIDE] + self.blob[body_start + BONE_STRIDE * count:])
        with open(hand, "wb") as handle:
            handle.write(duplicate)
        records, _ = bone_records(duplicate)
        self.assertEqual(sum(1 for r in records if r[1] == 30), 2, "手工样机没造出同帧两条记录")
        self._refuse("set-ambiguous",
                     ["--model", self.model, "--motion", hand, "--bone", self.bone,
                      "--frame", "30", "--rotation", "0,0,0,1"],
                     1, ["records at frame 30", "AMBIGUOUS", "nothing was written"])

    def test_a_source_the_internal_representation_cannot_carry_is_refused(self):
        """真实采集 cam-authored.vmd 带灯光 + 自阴影段（内部动作模型没有这两个通道）。"""
        source = mmd_authored(*CAM_AUTHORED_REL)
        # 模型只是「编辑请求里的骨名有地方找」：载体自检在骨名判定**之前**就拒绝（见 CarrierTableTest）。
        model = CONTENT_MODEL
        work = ensure_work()
        out = os.path.join(work, "set-unreproducible.vmd")
        if os.path.exists(out):
            os.remove(out)
        proc = run_mmdm("motion_set_key", "--model", model, "--motion", source, "--bone", "左腕",
                        "--frame", "0", "--rotation", "0,0,0,1", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("motion_edit.source_not_reproducible", text, text)
        self.assertIn("first difference is at byte 367", text, text)
        assert_no_product(self, out)


class EvaluationVisibilityTest(unittest.TestCase):
    """编辑之后**重新求值**：那一帧那根骨的姿态真的变了，而且别的骨没被牵动。"""

    def test_the_edited_bone_pose_changes_and_its_ancestor_does_not(self):
        work = ensure_work()
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        source = os.path.join(FIXTURES, "single-leg-ik.vmd")
        bone = first_bone_of(read_bytes(source))
        edited = os.path.join(work, "eval-visibility.vmd")
        if os.path.exists(edited):
            os.remove(edited)
        proc = run_mmdm("motion_set_key", "--model", model, "--motion", source, "--bone", bone,
                        "--frame", "30", "--rotation", "0,0,0,1", "--output", edited)
        self.assertEqual(proc.returncode, 0, output_text(proc))
        self.assertIn("pose_changed=true", output_text(proc),
                      "算子自己的求值见证没说姿态变了（帧 30 / %s）" % bone)
        before = os.path.join(work, "dump-before.jsonl")
        after = os.path.join(work, "dump-after.jsonl")
        for path, motion in ((before, source), (after, edited)):
            dump = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", "30", "--end", "30",
                            "--output", path)
            self.assertEqual(dump.returncode, 0, output_text(dump))
        lines_before = read_bytes(before).decode("utf-8").strip().splitlines()
        lines_after = read_bytes(after).decode("utf-8").strip().splitlines()
        self.assertEqual(len(lines_before), len(lines_after), "骨数变了")
        changed = [i for i, (a, b) in enumerate(zip(lines_before, lines_after)) if a != b]
        self.assertTrue(changed, "编辑之后那一帧的骨姿态一个都没变")
        for index in changed:
            self.assertIn('"bone":"%s"' % bone, lines_after[index],
                          "变的不只是被编辑的那根骨：%s" % lines_after[index])


class CarrierTableTest(unittest.TestCase):
    """载体自检的**清单**（票 32 的实测表，real assets + 12 份样机 + cam-authored*）。

    这张表把「可编辑域 == collapse 可复现域」那句口号变成可执行的判据：谁敢把这些结论改掉，
    这一条就红。表里的 rc/首差偏移是**实测**值（见票面 Comments），不是从实现里读出来的。
    """

    def _row(self, name, model, motion, expect_rc, needles):
        work = ensure_work()
        out = os.path.join(work, "carrier-" + name + ".vmd")
        if os.path.exists(out):
            os.remove(out)
        records, _ = bone_records(read_bytes(motion))
        # 一份骨段为空的文件（cam-authored*.vmd：它只有相机/灯光/自阴影）没有可借的骨名 ——
        # 载体自检在骨名判定**之前**就拒绝，所以这里给一个模型里有的名字就够。
        bone = records[0][0].decode("cp932", "replace") if records else "左腕"
        proc = run_mmdm("motion_set_key", "--model", model, "--motion", motion, "--bone", bone,
                        "--frame", "0", "--rotation", "0,0,0,1", "--output", out)
        text = output_text(proc)
        self.assertEqual(proc.returncode, expect_rc, "%s：rc 不对：\n%s" % (name, text))
        for needle in needles:
            self.assertIn(needle, text, "%s：没有 %r：\n%s" % (name, needle, text))
        if expect_rc == 0:
            self.assertTrue(os.path.exists(out), "%s：接受了却没写产物" % name)
        else:
            assert_no_product(self, out)

    def test_the_twelve_fixtures_and_the_library_prototype_are_editable(self):
        fixtures = [
            "append-chain", "append-translate", "chain-hang", "collision-pair", "deform-after-physics",
            "pendulum-free", "pendulum-tilt", "pmx21-soft-body", "sdef-skin", "single-body-drop",
            "single-joint-pendulum", "single-leg-ik",
        ]
        for stem in fixtures:
            with self.subTest(fixture=stem):
                self._row(stem, os.path.join(FIXTURES, stem + ".pmx"), os.path.join(FIXTURES, stem + ".vmd"),
                          0, ["motion_edit.carrier", "identical=true"])
        with self.subTest(real="content-rich"):
            self._row("content-rich", CONTENT_MODEL, CONTENT_MOTION, 0,
                      ["motion_edit.carrier", "identical=true"])

    def test_the_camera_products_with_light_and_self_shadow_are_refused(self):
        for label, rel, offset in (("cam-authored", CAM_AUTHORED_REL, 367),
                                   ("cam-authored-2", CAM_AUTHORED_2_REL, 184)):
            with self.subTest(real=label):
                self._row(label, CONTENT_MODEL, mmd_authored(*rel), 1,
                          ["motion_edit.source_not_reproducible", "first difference is at byte %d" % offset])


if __name__ == "__main__":
    unittest.main()
