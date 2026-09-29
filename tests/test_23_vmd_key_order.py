#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 23：读侧必须保住 VMD 文件里的键顺序 —— 「载入后未加修改即写出」逐字节可复现。

## 被测的两条缝（**都不经过 src/eval 的 camera_dump --rewrite**）

  A. mmdm collapse --model <pmx> --motion <vmd> --output <out>（**不带** --bindings）：
     没有约束图时这个算子就是「读进来 + 写出去」，而且它自己拿源文件的**原始字节**做基线比对
     （collapse.baseline / collapse.source_not_reproducible，见 src/eval/collapse_operator.cpp）。
  B. build/mmdm_io_selftest.exe <out> <vmd>...：src/io 自己的自检对每份样机做
     io::read_vmd_file → io::write_vmd 并逐字节比对，另外把重编码结果**落到盘上**
     （<out>/<名字>.roundtrip.vmd），于是本文件可以自己 cmp 两个真实文件。
     见 src/io/selftest/io_selftest.cpp 的 round_trip_file。

## 期望值从哪来（**不是**被测实现自己造的）

  * 12 份样机的期望 = 仓库里那 12 份 .vmd 文件**自己的字节**（cmp，不是「记录级相同」）；
  * 真实 MMD 产物的期望 = 票 24 冻结的 sha256 + 文件自己的字节（位置定位只走
    tests/ground_truth.py，见它的三条纪律）；
  * 手工最坏情况样机 = 本文件按 VMD 字节布局**手写**出来的（每一段都标了来历），
    刻意不调用写侧去算期望值。

## ★ 会红的路径（反证）★

  1. 把 src/io/vmd_reader.cpp 的 order_by_file_index 换成「按帧号排序」⇒
     HandmadeWorstCaseTest 红（两条轨道会被交错成 支点@0 棒@0 支点@15 棒@30），
     12 份样机里的 deform-after-physics（4 条轨道同帧各有一条键）与 cam-authored.vmd 也红。
  2. test_collapse_still_refuses_a_source_it_cannot_reproduce：**判据一个字都没放宽** ——
     内部表示**装不下**的形状（表示枠记录的 visible 字节 = 2）仍然必须被拒，并点名首差偏移。
     票 23 这条用的是**交错**的源文件；票 25 把交错改成逐字节交还（BoneKeyframe::file_record，
     见 tests/test_25_interleaved_tracks.py），所以反证的形态换成「内部表示装不下」那一类。
  3. test_the_self_check_still_reports_what_it_cannot_reproduce：文件级自检**必须点名报出来**
     （长度 + 首差偏移），不许静默声称成功 —— 同一条判据的同一个反证形态。
     票 23 用的是真实产物 tok.vmd；票 25 把它的 146 条非规范插值块 + 4 条非法 CP932 名字段改成
     **原样交还**（tok.vmd 的 228034 个字节现在整文件读→写逐字节相同，见正向那条
     test_the_self_check_reports_a_real_product_it_now_reproduces），所以反证换成手写的样机。

跑法：<python> tests/run_all.py（或 cmd //c tools\test.bat）
"""
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（票 01）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t23_vmd_order")

# 票面的普查表：12 份样机（我们自己的测试样机，每份都有 .pmx + .vmd）。
# 前 9 份在票 08 落地时就逐字节可复现；后 3 份被 collapse 正当地拒了（首差 byte 54 / 54 / 3495）。
SAMPLES = (
    "single-body-drop",
    "single-joint-pendulum",
    "chain-hang",
    "single-leg-ik",
    "append-chain",
    "append-translate",
    "collision-pair",
    "sdef-skin",
    "pmx21-soft-body",
    "pendulum-free",
    "pendulum-tilt",
    "deform-after-physics",
)
# 票 08 的普查表里**被拒**的那三份：本票必须让它们也逐字节相同（否则这条检查只是「9 份碰巧」）。
PREVIOUSLY_REFUSED = ("pendulum-free", "pendulum-tilt", "deform-after-physics")

# ★ 票 52：改读**库内**（assets/mmd-authored/）★ 票 48 已把这两份零改动入库 ⇒ 本模块不再从
# 真值现场拿它们（`tok.vmd` 那一条仍走 gt.require：它是第三方采集）。
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)
# 票 24 冻结的 sha256（同一份产物；对不上说明文件被换过，先别下结论）。
CAM_AUTHORED_SHA = "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063"
CAM_AUTHORED_2_SHA = "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55"
TOK_VMD_REL = ("tok.vmd",)
# 库内副本根（票 52）。判据没改：sha256 钉 + 整文件读→写逐字节 照旧。
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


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

# 手工样机用的骨名取自 assets/fixtures/pendulum-free.pmx（collapse 需要一份 --model）。
WORST_CASE_MODEL = os.path.join(FIXTURES, "pendulum-free.pmx")

# MMD 的默认（线性）插值块：4 通道滑窗布局，与写侧 put_bone_interpolation 的 4x16 rows 一致，
# 也与 src/io/selftest/io_selftest.cpp 的黄金字节、tests/test_io_vmd_curve_semantics.py::default_block 一致。
DEFAULT_BONE_BLOCK = bytes([
    20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
    20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
    20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
    20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0,
])
SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def bone_record(name, frame, position):
    """VMD 骨键的定长记录：15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值（= 111 字节）。"""
    raw = name.encode("cp932")
    assert len(raw) <= 15, name
    return (raw + b"\x00" * (15 - len(raw))
            + struct.pack("<I", frame)
            + struct.pack("<3f", *position)
            + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
            + DEFAULT_BONE_BLOCK)


def build_file(model_name, records):
    """一份最小的模型动作：只有骨段（其余 5 段的计数都是 0）。"""
    out = bytearray()
    out += SIGNATURE
    raw = model_name.encode("cp932")
    assert len(raw) <= 20, model_name
    out += raw + b"\x00" * (20 - len(raw))
    out += struct.pack("<i", len(records))
    for name, frame, position in records:
        out += bone_record(name, frame, position)
    out += struct.pack("<i", 0) * 5      # 形态 / 相机 / 灯光 / 自阴影 / 表示枠
    return bytes(out)


def worst_case_bytes():
    """最坏情况样机：两条轨道**同帧**各有键，轨道先后与帧号顺序不一致，且轨道内部也不按帧号升序。

    * 棒   @30, @0   （同一轨道里 30 在 0 之前：文件顺序 != 帧号顺序）
    * 支点 @15, @0   （另一条轨道；与「棒」在帧 0 上**同帧**）
    * 轨道先后 = 文件里先出现「棒」，但帧号最小的键属于「支点」⇒ 与帧号顺序相反
    按帧号排序会把这份文件变成 支点@0 棒@0 支点@15 棒@30（轨道被交错）—— 正是要抓的东西。
    """
    return build_file("t23-worst-case", (
        ("棒", 30, (1.0, 2.0, 3.0)),
        ("棒", 0, (0.5, 0.0, -1.5)),
        ("支点", 15, (0.0, 1.0, 0.0)),
        ("支点", 0, (0.0, 0.0, 0.0)),
    ))


def interleaved_bytes():
    """**交错**的样机： 棒@10 支点@0 棒@0 支点@10（两条轨道交替、棒 这条轨内部 10 在 0 之前）。

    票 23 时这份样机是「两条路都复现不了它」的形态：
      * 内部动作模型**按骨名分轨**（core/scene.h 的 BoneTrack）⇒ 按轨道分组写回去：
        棒@10 棒@0 支点@0 支点@10；
      * 「按帧号排序」那条绕路 ⇒ 支点@0 棒@0 支点@10 棒@10。
    票 25 给每条键加了「源文件段里的记录下标」（BoneKeyframe::file_record），写侧按它摆回去，
    所以现在**逐字节交还**（正向那两条用例钉住）；「仍然会被拒」的反证换成了**内部表示装不下**的
    形态（见 ik_visible_bytes 与 test_collapse_still_refuses_a_source_it_cannot_reproduce）。
    """
    return build_file("t23-interleaved", (
        ("棒", 10, (0.0, 1.0, 0.0)),
        ("支点", 0, (0.0, 0.0, 0.0)),
        ("棒", 0, (0.0, 0.0, 0.0)),
        ("支点", 10, (0.0, 1.0, 0.0)),
    ))


def ik_visible_bytes():
    """内部表示**装不下**的形状：表示枠记录的 visible 字节 = 2（内部只有 bool ⇒ 写回去只能是 0/1）。

    骨段（1 条骨记录）本身是可复现的 ⇒ 首差必然落在骨段**之后**（IK 段里）。这份样机是票 25 的
    「判据没放宽」反证：把基线判据放宽成「骨集合相同就算过」的话，这条会变绿。
    """
    out = bytearray()
    out += SIGNATURE
    raw = "t23-refuse-visible".encode("cp932")
    out += raw + b"\x00" * (20 - len(raw))
    out += struct.pack("<i", 1)
    out += bone_record("棒", 0, (0.0, 0.0, 0.0))
    out += struct.pack("<i", 0) * 4                    # 形态 / 相机 / 灯光 / 自阴影
    out += struct.pack("<i", 1)                        # 表示枠：1 条
    out += struct.pack("<IBi", 0, 2, 1)                # 帧 0 / **visible = 2** / 1 个状态
    out += "棒".encode("cp932").ljust(20, b"\x00")   # IK 名字段共 20 字节（15 名字 + 5 个 0）
    out += struct.pack("<B", 1)
    return bytes(out)


def camera_frames(data):
    """独立的最小走字节（只用来核对顺序）：头部 -> 骨段 -> 形态段 -> 相机段的帧号序列。"""
    offset = 30 + 20
    bone_count = struct.unpack_from("<i", data, offset)[0]
    offset += 4 + bone_count * 111
    morph_count = struct.unpack_from("<i", data, offset)[0]
    offset += 4 + morph_count * 23
    camera_count = struct.unpack_from("<i", data, offset)[0]
    offset += 4
    frames = []
    for _ in range(camera_count):
        frames.append(struct.unpack_from("<I", data, offset)[0])
        offset += 61
    return frames


class CollapseReproducesTheTwelveSamplesTest(unittest.TestCase):
    """A. 12 份样机：collapse（不带 --bindings）⇒ cmp 逐字节相同 + sha256。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（先 cmd //c tools\\build.bat）")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_the_sample_list_is_the_one_from_the_ticket(self):
        """清单本身也是断言的一部分：12 份、每份都有 .pmx/.vmd，且含票 08 被拒的那三份。"""
        missing = [name for name in SAMPLES
                   if not os.path.isfile(os.path.join(FIXTURES, name + ".vmd"))
                   or not os.path.isfile(os.path.join(FIXTURES, name + ".pmx"))]
        self.assertEqual(missing, [], "票面的 12 份样机缺了文件：%s" % missing)
        self.assertEqual(len(SAMPLES), 12, "票面的普查表就是 12 份")
        for name in PREVIOUSLY_REFUSED:
            self.assertIn(name, SAMPLES, "票 08 被拒的那三份必须在清单里（否则只是「9 份碰巧」）")

    def test_every_sample_collapses_to_its_own_bytes(self):
        """★ 主钉 ★ 12 份样机逐字节相同（这条就是票面「正向验收」那一条）。"""
        for name in SAMPLES:
            source = os.path.join(FIXTURES, name + ".vmd")
            output = os.path.join(WORK, name + ".collapsed.vmd")
            proc = run_mmdm("collapse", "--model", os.path.join(FIXTURES, name + ".pmx"),
                            "--motion", source, "--output", output)
            self.assertEqual(proc.returncode, 0,
                             "%s: collapse 失败了（rc=%d）\n%s%s" % (name, proc.returncode, proc.stdout, proc.stderr))
            self.assertIn("collapse.baseline:", proc.stdout, "%s: 没看到基线行" % name)
            self.assertIn("identical=true", proc.stdout,
                          "%s: 基线行必须说 identical=true（重编码 vs 源文件原始字节）" % name)
            source_bytes, output_bytes = read_bytes(source), read_bytes(output)
            source_sha, output_sha = sha256_of(source), sha256_of(output)
            self.assertEqual(source_bytes, output_bytes,
                             "%s: 读->写必须逐字节相同（源 %d 字节 / 输出 %d 字节）\n%s%s"
                             % (name, len(source_bytes), len(output_bytes), proc.stdout, proc.stderr))
            print("[INFO] %-26s %6d bytes  sha256=%s  cmp=identical" % (name, len(source_bytes), source_sha))
            # 这三个是票 08 的普查表里被拒的：它们必须**同时**满足「rc=0」和「cmp 相同」，
            # 否则本票就只是把拒绝换成了另一种沉默。
            if name in PREVIOUSLY_REFUSED:
                self.assertNotIn("[FAIL]", proc.stdout, "%s: 票 08 里被拒的样机现在必须绿" % name)


class FileLevelRoundTripTest(unittest.TestCase):
    """B. src/io 的文件级往返：read_vmd_file → write_vmd ⇒ 逐字节相同（真实 MMD 产物在内）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("没有 build/mmdm_io_selftest.exe（先 cmd //c tools\\build.bat）")
        shutil.rmtree(WORK + "-selftest", ignore_errors=True)
        os.makedirs(WORK + "-selftest", exist_ok=True)
        cls.files = [mmd_authored(*CAM_AUTHORED_REL), mmd_authored(*CAM_AUTHORED_2_REL)]
        cls.files += [os.path.join(FIXTURES, name + ".vmd") for name in SAMPLES]
        proc = subprocess.run([IO_SELFTEST, WORK + "-selftest", *cls.files], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        print(proc.stdout)
        cls.proc = proc

    def test_selftest_is_green_on_the_real_products_and_the_twelve_samples(self):
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest 红了：\n" + self.proc.stdout[-4000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        # 覆盖检查：每一份样机都必须真的被走了一遍（否则「没红」可能只是没跑）。
        for path in self.files:
            name = os.path.basename(path)
            self.assertIn("[INFO] %s: " % name, self.proc.stdout, "%s 没有被自检走到" % name)
            self.assertIn("%s: file level read then write is byte for byte" % name, self.proc.stdout)

    def test_the_real_mmd_product_is_byte_for_byte(self):
        """★ 主钉 ★ 真实 MMD 产物（相机键在文件里就是 0,15,7,26,30）整文件读→写 cmp。"""
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_SHA, "外部产物被改动过：先确认还是那次 MMD v9.32 的产物")
        roundtrip = os.path.join(WORK + "-selftest", "cam-authored.vmd.roundtrip.vmd")
        self.assertTrue(os.path.isfile(roundtrip), "自检没有把重编码结果落到盘上：%s" % roundtrip)
        source_bytes, roundtrip_bytes = read_bytes(source), read_bytes(roundtrip)
        self.assertEqual(len(source_bytes), 416, "这份产物是 416 字节（30+20+4 计数 + 5*61 相机 + 灯光/自阴影/表示枠）")
        self.assertEqual(source_bytes, roundtrip_bytes,
                         "整文件必须逐字节相同：源 %s / 写回 %s\n源 sha256   = %s\n写回 sha256 = %s"
                         % (len(source_bytes), len(roundtrip_bytes), sha256_of(source), sha256_of(roundtrip)))
        print("[INFO] cam-authored.vmd 整文件读->写 cmp=identical  bytes=%d  sha256=%s"
              % (len(roundtrip_bytes), sha256_of(roundtrip)))

    def test_the_camera_key_order_survives(self):
        """相机键的顺序（0,15,7,26,30）必须原样；相机轨是扁平 vector，与骨轨是两条不同的代码路径。"""
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(camera_frames(read_bytes(source)), [0, 15, 7, 26, 30],
                         "前提变了：这份产物在文件里是乱序的（0,15,7,26,30）—— 要重新解释这个用例")
        roundtrip = os.path.join(WORK + "-selftest", "cam-authored.vmd.roundtrip.vmd")
        self.assertEqual(camera_frames(read_bytes(roundtrip)), [0, 15, 7, 26, 30],
                         "写回的相机键必须保持文件里的顺序（升序化 = 票 23 的缺陷本身）")


class HandmadeWorstCaseTest(unittest.TestCase):
    """C. 手工最坏情况样机：两条轨道同帧各有键、顺序与帧号顺序不一致 ⇒ 读→写逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM) or not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("没有 build/mmdm.exe / build/mmdm_io_selftest.exe（先 cmd //c tools\\build.bat）")
        shutil.rmtree(WORK + "-worst", ignore_errors=True)
        os.makedirs(WORK + "-worst", exist_ok=True)
        cls.path = os.path.join(WORK + "-worst", "worst-case.vmd")
        cls.bytes = worst_case_bytes()
        with open(cls.path, "wb") as handle:
            handle.write(cls.bytes)
        cls.proc = subprocess.run([IO_SELFTEST, WORK + "-worst", cls.path], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=300)

    def test_the_sample_has_discriminating_power(self):
        """样机本身先自证：文件里的帧号序列既不是升序、也和「按轨道分组」的升序不同。"""
        frames = [30, 0, 15, 0]
        self.assertNotEqual(frames, sorted(frames), "帧号顺序与文件顺序必须不同（否则这份样机抓不到东西）")
        self.assertEqual(sorted(frames), [0, 0, 15, 30], "范围 0..30，两条轨道各两个键")
        self.assertEqual(len(self.bytes), 30 + 20 + 4 + 4 * 111 + 20, "手写的字节数 = 头 54 + 4 条骨记录 + 5 个空段计数")

    def test_read_then_write_is_byte_for_byte(self):
        """★ 主钉 ★ 文件级（src/io 的 API）与内部动作模型级（collapse）都必须逐字节相同。"""
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest 红了：\n" + self.proc.stdout[-3000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        self.assertIn("worst-case.vmd: file level read then write is byte for byte", self.proc.stdout)
        # 内部动作模型那一侧的顺序：两条轨道、轨道内部不升序 —— 一个字都不许被重排。
        self.assertIn("worst-case.vmd: the internal motion keeps the file's bone record order", self.proc.stdout)
        self.assertIn("棒@30 棒@0 支点@15 支点@0", self.proc.stdout,
                      "内部动作模型里的骨键顺序必须就是文件顺序（排序后会变成 支点@0 棒@0 支点@15 棒@30）")
        roundtrip = os.path.join(WORK + "-worst", "worst-case.vmd.roundtrip.vmd")
        self.assertEqual(read_bytes(roundtrip), self.bytes, "文件级读->写必须逐字节相同")

        output = os.path.join(WORK + "-worst", "worst-case.collapsed.vmd")
        proc = run_mmdm("collapse", "--model", WORST_CASE_MODEL, "--motion", self.path, "--output", output)
        self.assertEqual(proc.returncode, 0, "collapse 拒绝了这份样机：\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        self.assertEqual(read_bytes(output), self.bytes,
                         "collapse（读进来 + 写出去）必须逐字节相同\n%s%s" % (proc.stdout, proc.stderr))
        print("[INFO] worst-case.vmd %d bytes sha256=%s cmp=identical" % (len(self.bytes), sha256_of(self.path)))


class TheJudgementWasNotRelaxedTest(unittest.TestCase):
    """D. 判据的两条反证：**会红**的路（票面第 1 条纪律：判据不许放宽）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（先 cmd //c tools\\build.bat）")
        os.makedirs(WORK, exist_ok=True)
        cls.interleaved_path = os.path.join(WORK, "interleaved.vmd")
        with open(cls.interleaved_path, "wb") as handle:
            handle.write(interleaved_bytes())
        cls.visible_path = os.path.join(WORK, "ik-visible.vmd")
        with open(cls.visible_path, "wb") as handle:
            handle.write(ik_visible_bytes())

    def test_collapse_now_accepts_interleaved_tracks(self):
        """★ 票 25 的正向那一条 ★ 交错轨道的文件不再被拒：rc=0 且产物逐字节相同。

        （票 23 时这条是**反向**的：内部表示按骨名分轨、拼不回文件顺序 ⇒ 基线检查正当地拒绝。）
        """
        output = os.path.join(WORK, "interleaved.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("collapse", "--model", WORST_CASE_MODEL, "--motion", self.interleaved_path,
                        "--output", output)
        self.assertEqual(proc.returncode, 0, "collapse 拒绝了交错轨道的文件：\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        source = read_bytes(self.interleaved_path)
        self.assertEqual(read_bytes(output), source, "交错轨道的源文件必须逐字节交还")
        print("[INFO] interleaved.vmd %d bytes: collapse rc=0 cmp=identical sha256=%s"
              % (len(source), sha256_of(output)))

    def test_collapse_still_refuses_a_source_it_cannot_reproduce(self):
        """★ 判据一个字都没放宽 ★ 表示枠记录的 visible 字节 = 2（内部只有 bool ⇒ 写回去只能 0/1）
        ⇒ collapse **必须拒**，并点名首差字节（落在骨段**之后**：骨段本身是可复现的）。"""
        output = os.path.join(WORK, "ik-visible.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("collapse", "--model", WORST_CASE_MODEL, "--motion", self.visible_path,
                        "--output", output)
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0,
                            "装不下的源文件被当成可复现了 —— 判据被放宽成「记录级相同即可」了？\n" + text)
        self.assertIn("collapse.source_not_reproducible", text)
        # 报错必须点名**首差字节**（这条判据的核心就是「拿源文件的原始字节逐字节比」）。
        match = re.search(r"first difference is at byte (\d+)", text)
        self.assertIsNotNone(match, "报错必须点名首差偏移\n" + text)
        at = int(match.group(1))
        bone_end = 54 + 1 * 111       # 这份样机只有 1 条骨记录
        self.assertGreaterEqual(at, bone_end,
                                "首差应当落在骨段（到 byte %d）**之后**，实际 byte %d\n%s" % (bone_end, at, text))
        print("[INFO] ik-visible.vmd: collapse 拒绝，首差 byte %d（骨段到 byte %d）" % (at, bone_end))
        for line in text.splitlines():
            if "source_not_reproducible" in line:
                print("[INFO] " + line.strip()[:400])
        self.assertFalse(os.path.isfile(output), "拒绝时不许留下半成品输出")

    def test_the_self_check_reports_a_real_product_it_now_reproduces(self):
        """★ 票 25 的第二条正向 ★ 真实产物 tok.vmd 整文件读→写**逐字节相同**。

        票 23 时它是红的（64 字节插值块里只有 16 个字节被建模、4 条名字段不是合法 CP932）；
        票 25 把那两处原样交还（BoneKeyframe::raw_interpolation / raw_name_field）之后，文件级自检
        **没有话说**，而且内部动作模型按 file_record 重排之后与文件里的记录序列一致。
        """
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("没有 build/mmdm_io_selftest.exe（先 cmd //c tools\\build.bat）")
        source = gt.require(*TOK_VMD_REL)
        out_dir = os.path.join(WORK, "tok")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir, source], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, "tok.vmd 的文件级自检红了：\n" + text[-4000:])
        self.assertNotIn("[FAIL]", text)
        self.assertIn("tok.vmd: file level read then write is byte for byte", text)
        self.assertIn("tok.vmd: the internal motion keeps the file's bone record order", text)
        roundtrip = os.path.join(out_dir, "tok.vmd.roundtrip.vmd")
        self.assertEqual(read_bytes(roundtrip), read_bytes(source), "整文件读->写必须逐字节相同")
        print("[INFO] tok.vmd %d bytes: 文件级自检全绿（file level byte for byte + 内部扁平顺序）"
              % len(read_bytes(source)))

    def test_the_self_check_still_reports_what_it_cannot_reproduce(self):
        """★ 判据没放宽（文件级那一半）★ visible = 2 的样机：read_vmd_file → write_vmd **不是**逐字节，
        自检必须点名两个长度与首差偏移（不许静默声称成功）。"""
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("没有 build/mmdm_io_selftest.exe（先 cmd //c tools\\build.bat）")
        out_dir = os.path.join(WORK, "selftest-refused")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir, self.visible_path], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "装不下的文件被当成逐字节可复现了（自检没有牙）")
        self.assertIn("[FAIL]", text)
        self.assertIn("the read side's own re-encode check has nothing to report", text)
        self.assertIn("first difference is at byte", text, "报错必须点名首差偏移")
        self.assertIn("NOT byte for byte here", text)
        for line in text.splitlines():
            if "[FAIL]" in line and "ik-visible" in line:
                print("[INFO] " + line.strip()[:500])


if __name__ == "__main__":
    unittest.main(verbosity=2)
