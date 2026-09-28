#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 25：交错记录的 VMD —— 内部表示要能承载「文件里的扁平记录顺序」。

## 这条缺陷的形状

真实 MMD 动作**按帧**写记录：同一帧上所有有键的骨挨着出现，于是同一个骨的键被别的骨的键隔开。
实测 .dsh/ground/tok.vmd：2028 条骨记录 / 366 个骨名 / 拼成 **1894 段**；.dsh/ground/tok-baked-hutao.vmd：
123280 条 / 239 个骨名 / 123274 段。内部动作模型（core/scene.h 的 Motion）是「**按骨名分轨**」的，
所以「载入后未加修改即写出」在内部表示里复原不出文件里的记录顺序 ⇒ 重编码必然与源文件不同 ⇒
collapse 的基线检查（重编码 vs 源文件**原始字节**）正当地拒绝。票 23 修的是轨道**顺序**（同一条轨道的
键连续、但轨与轨的先后不是按帧号），本票修的是**交错**：给每条键加上它在源文件段里的记录下标
（BoneKeyframe/MorphKeyframe 的 file_record），写侧（collapse 的 VmdDraft::to_vmd_file）按它摆回去。

## 被测的三条缝

  A. build/mmdm_io_selftest.exe <out> <vmd>...：文件级 io::read_vmd_file → io::write_vmd **逐字节**比对，
     并且断言**内部动作模型**按 file_record 重排之后与文件里的记录序列同名同帧同序（票 25 的扁平顺序）。
  B. mmdm collapse --model <pmx> --motion <vmd> --output <out>（**不带** --bindings）：没有接管时它就是
     「读进来 + 写出去」，而且自己拿源文件的**原始字节**做基线比对（collapse.baseline）。
     ★ 判据一个字都没放宽 ★：仍然是「重编码 vs 源文件原始字节」。
  C. 真资产：.dsh/ground/tok.vmd（519 帧 / 228034 字节）与 .dsh/ground/tok-baked-hutao.vmd
     （13691929 字节，票 10 记的「byte 46 被拒」= 模型名字段里 NUL 之后的 0x05 残串）。

## 期望值从哪来（**不是**被测实现自己造的）

  * 手工样机：本文件按 VMD 字节布局**手写**（期望值就是那段字节，不调用写侧去算）；
  * 真资产：文件自己的字节（cmp）+ 票 23/24 冻结的 sha256；
  * 「仍然会被拒」的那几条：手写的、内部表示**装不下**的形状（IK 段的 visible/enabled 字节非 0/1、
    灯光段、自阴影段、VMD 0001）。

## ★ 会红的路径（反证）★

  1. 把 file_record 去掉（读侧不填 / 写侧退回「按轨道分组」）⇒ HandmadeInterleavedTest 与
     RealAssetTest 红：collapse 报 collapse.source_not_reproducible（首差落在骨段里）。
  2. 把 collapse 的基线比对**放宽**（例如「骨集合相同就算过」）⇒ StillRefusedTest 红
     （见 test_a_relaxed_criterion_would_have_accepted_the_visible_probe：那几条的差**只**在骨段之外）。

跑法：<python> tests/run_all.py（或 cmd //c tools\test.bat）
"""
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现（票 01）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t25_interleaved")
MODEL = os.path.join(FIXTURES, "pendulum-free.pmx")

# 真值现场要用的两份（定位只许走 gt.require；现场不在本机 ⇒ skip，现场在而文件缺 ⇒ 红）。
TOK_REL = ("tok.vmd",)
TOK_BAKED_REL = ("tok-baked-hutao.vmd",)
HUTAO_REL = ("hutao", "hutao.pmx")
# 这两份真资产的 sha256（票 25 冻结）：对不上说明文件被换过/重新采集过，先别下结论。
TOK_SHA = "7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184"
TOK_BAKED_SHA = "8652f2a8729c0e4421df6cba2d1d5eebd6fea2804502e9410f7fc7bf764c068a"

SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5
SIGNATURE_0001 = b"Vocaloid Motion Data 0001" + b"\x00" * 5

# MMD 的默认（线性）插值块：4 通道滑窗布局，与写侧 put_bone_interpolation 的 4x16 rows 一致
# （与 src/io/selftest/io_selftest.cpp 的黄金字节、tests/test_23_vmd_key_order.py 的 DEFAULT_BONE_BLOCK 同源）。
DEFAULT_BONE_BLOCK = bytes([
    20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
    20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
    20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
    20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0,
])


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def fixed_name(text, size=15):
    raw = text.encode("cp932")
    assert len(raw) <= size, text
    return raw + b"\x00" * (size - len(raw))


def bone_record(name, frame, position, block=DEFAULT_BONE_BLOCK):
    """VMD 骨键的定长记录：15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值（= 111 字节）。"""
    return (fixed_name(name) + struct.pack("<I", frame) + struct.pack("<3f", *position)
            + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + block)


def build_file(signature=SIGNATURE, model_name="t25", bones=(), morphs=(), lights=(), self_shadows=(),
               iks=(), ik_visible=1):
    """按 VMD 字节布局手写一份最小的动作文件（相机段恒为 0 键，本文件不需要相机）。

    bones:  (name, frame, (x, y, z), block)
    morphs: (name, frame, weight)
    lights: (frame,)
    self_shadows: (frame, mode, distance)
    iks:    (frame, ((name, enabled_byte), ...))
    """
    out = bytearray(signature)
    out += fixed_name(model_name, 20)
    out += struct.pack("<i", len(bones))
    for name, frame, position, block in bones:
        out += bone_record(name, frame, position, block)
    out += struct.pack("<i", len(morphs))
    for name, frame, weight in morphs:
        out += fixed_name(name) + struct.pack("<I", frame) + struct.pack("<f", weight)
    out += struct.pack("<i", 0)                        # 相机
    out += struct.pack("<i", len(lights))
    for frame in lights:
        out += struct.pack("<I", frame) + struct.pack("<6f", 1.0, 1.0, 1.0, 0.0, 0.0, 0.0)
    out += struct.pack("<i", len(self_shadows))
    for frame, mode, distance in self_shadows:
        out += struct.pack("<IBf", frame, mode, distance)
    out += struct.pack("<i", len(iks))
    for frame, states in iks:
        out += struct.pack("<IBi", frame, ik_visible, len(states))
        for name, enabled in states:
            out += fixed_name(name, 20) + struct.pack("<B", enabled)
    return bytes(out)


def interleaved_bytes():
    """手工样机（610 字节）：**刻意交错** + 轨道内**不按帧号升序** + 形态段同样交错。

    文件里的记录顺序（= 期望值，按字节手写，不调用写侧）：
        骨段:   棒@10, 支点@0, 棒@0, 支点@10     （两条轨道交替；棒 内部 10 在 0 之前）
        形态段: 笑い@5, 怒り@0, 笑い@0, 怒り@5
    「按骨名分轨」写回去会得到 棒@10 棒@0 支点@0 支点@10（票 25 之前的形状）；
    「按帧号排序」会得到 支点@0 棒@0 棒@10 支点@10（票 23 的缺陷本身）。
    """
    return build_file(
        model_name="t25-interleaved",
        bones=(("棒", 10, (0.0, 1.0, 0.0), DEFAULT_BONE_BLOCK),
               ("支点", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),
               ("棒", 0, (0.5, 0.0, -1.5), DEFAULT_BONE_BLOCK),
               ("支点", 10, (0.0, 1.0, 0.0), DEFAULT_BONE_BLOCK)),
        morphs=(("笑い", 5, 0.25), ("怒り", 0, 0.5), ("笑い", 0, 1.0), ("怒り", 5, 0.75)))


def refused_visible_bytes():
    """表示枠记录里 visible = 2（内部只有 bool）⇒ 写回去只能 1。骨段本身是可复现的。"""
    return build_file(model_name="t25-refuse-visible",
                      bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),),
                      iks=((0, (("棒", 1),)),), ik_visible=2)


def refused_enabled_bytes():
    """表示枠里 enabled = 2（内部只有 bool）⇒ 写回去只能 1。"""
    return build_file(model_name="t25-refuse-enabled",
                      bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),),
                      iks=((0, (("棒", 2),)),), ik_visible=1)


def bone_section_end(data):
    """独立走字节：骨段结束偏移 = 50 头 + 4 计数 + 骨键数 x 111。"""
    count, = struct.unpack_from("<i", data, 50)
    return 54 + count * 111


def run_mmdm(*argv, timeout=900):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def run_selftest(out_dir, *files, timeout=900):
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    return subprocess.run([IO_SELFTEST, out_dir, *files], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, cwd=ROOT)


def require_binaries(case, *paths):
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        case.skipTest("构建产物不在本机：%s（找过：%s；先 cmd //c tools\\build.bat；或用 MMDM_EXE 环境变量"
                      "指到别处的 mmdm.exe）" % (", ".join(missing), "; ".join(paths)))


class HandmadeInterleavedTest(unittest.TestCase):
    """A+B. 手写的交错样机：读→写逐字节相同（文件级 + 内部动作模型 + collapse 基线）。"""

    @classmethod
    def setUpClass(cls):
        require_binaries(cls, MMDM, IO_SELFTEST)
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        cls.bytes = interleaved_bytes()
        cls.path = os.path.join(WORK, "interleaved.vmd")
        with open(cls.path, "wb") as handle:
            handle.write(cls.bytes)
        cls.proc = run_selftest(os.path.join(WORK, "selftest"), cls.path)

    def test_the_sample_is_really_interleaved(self):
        """样机先自证：文件里的记录序列既不是「按轨道分组」、也不是「按帧号排序」。"""
        self.assertEqual(len(self.bytes), 610,
                         "手写字节数 = 头 54 + 4 条骨记录（444）+ 形态段计数与 4 条记录（96）+ 其余 4 个段计数（16）")
        file_order = [("棒", 10), ("支点", 0), ("棒", 0), ("支点", 10)]
        grouped = [("棒", 10), ("棒", 0), ("支点", 0), ("支点", 10)]
        sorted_by_frame = sorted(file_order, key=lambda item: item[1])
        self.assertNotEqual(file_order, grouped, "两条轨道必须在文件里交替出现（否则这份样机抓不到交错）")
        self.assertNotEqual(file_order, sorted_by_frame, "文件顺序必须与帧号顺序不同")
        # 骨段里的字节顺序就是上面那四条（独立按偏移走一遍，不经过任何被测代码）
        frames = [struct.unpack_from("<I", self.bytes, 54 + i * 111 + 15)[0] for i in range(4)]
        names = [self.bytes[54 + i * 111:54 + i * 111 + 15].split(b"\x00")[0].decode("cp932") for i in range(4)]
        self.assertEqual(list(zip(names, frames)), file_order)

    def test_file_level_and_internal_order_round_trip(self):
        """★ 主钉 ★ src/io 的文件级往返 + 内部动作模型的**扁平记录顺序**。"""
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest 红了：\n" + self.proc.stdout[-4000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        self.assertIn("interleaved.vmd: file level read then write is byte for byte", self.proc.stdout)
        # 内部动作模型那一侧：按 file_record 重排之后必须与文件里的记录序列一致
        # （「按轨道拼」会得到 棒@10 棒@0 支点@0 支点@10）。
        self.assertIn("interleaved.vmd: the internal motion keeps the file's bone record order", self.proc.stdout)
        self.assertIn("棒@10 支点@0 棒@0 支点@10", self.proc.stdout,
                      "内部动作模型必须能重排回文件里的扁平顺序（这是票 25 的承重一条）")
        self.assertIn("interleaved.vmd: the internal motion keeps the file's morph record order", self.proc.stdout)
        self.assertIn("笑い@5 怒り@0 笑い@0 怒り@5", self.proc.stdout, "形态段同样要摆回文件顺序")
        roundtrip = os.path.join(WORK, "selftest", "interleaved.vmd.roundtrip.vmd")
        self.assertTrue(os.path.isfile(roundtrip), "自检没有把重编码结果落到盘上：%s" % roundtrip)
        self.assertEqual(read_bytes(roundtrip), self.bytes, "文件级读->写必须逐字节相同")
        for line in self.proc.stdout.splitlines():
            if "interleaved.vmd" in line:
                print("[INFO] " + line.strip())

    def test_collapse_reproduces_it_byte_for_byte(self):
        """★ 主钉 ★ collapse（不带 --bindings）在交错样机上不再拒绝：rc=0 且逐字节相同。"""
        output = os.path.join(WORK, "interleaved.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", self.path, "--output", output)
        self.assertEqual(proc.returncode, 0, "collapse 拒绝了交错样机：\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        self.assertEqual(read_bytes(output), self.bytes,
                         "collapse（读进来 + 写出去）必须逐字节相同\n%s%s" % (proc.stdout, proc.stderr))
        print("[INFO] collapse interleaved %d bytes sha256=%s cmp=identical" % (len(self.bytes), sha256_of(output)))


class RealAssetTest(unittest.TestCase):
    """C. 真资产：真实 MMD 的动作文件整文件读→写逐字节相同。"""

    def test_tok_vmd_round_trips_byte_for_byte(self):
        """★ 头号验收 ★ .dsh/ground/tok.vmd（519 帧 / 228034 字节 / 2028 条骨记录 / 1894 段）。"""
        require_binaries(self, MMDM, IO_SELFTEST)
        source = gt.require(*TOK_REL)
        self.assertEqual(sha256_of(source), TOK_SHA,
                         "tok.vmd 被换过了（sha256 对不上票 25 冻结的那份）：先确认还是那次真实采集")
        # (1) 文件级：read_vmd_file → write_vmd 逐字节相同 + 内部动作模型保住了扁平顺序
        proc = run_selftest(os.path.join(WORK, "tok"), source)
        self.assertEqual(proc.returncode, 0, "mmdm_io_selftest 红了：\n" + proc.stdout[-4000:])
        self.assertIn("tok.vmd: file level read then write is byte for byte", proc.stdout)
        self.assertIn("tok.vmd: the internal motion keeps the file's bone record order", proc.stdout)
        self.assertIn("tok.vmd: the internal motion keeps the file's morph record order", proc.stdout)
        roundtrip = os.path.join(WORK, "tok", "tok.vmd.roundtrip.vmd")
        self.assertEqual(read_bytes(roundtrip), read_bytes(source), "文件级读->写必须逐字节相同")
        # (2) collapse：基线检查（重编码 vs 源文件原始字节）必须通过，产物逐字节相同
        model = gt.require(*HUTAO_REL)
        output = os.path.join(WORK, "tok.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        started = time.time()
        run = run_mmdm("collapse", "--model", model, "--motion", source, "--output", output)
        elapsed = time.time() - started
        self.assertEqual(run.returncode, 0, "collapse 拒绝了 tok.vmd：\n%s%s" % (run.stdout, run.stderr))
        self.assertIn("collapse.baseline:", run.stdout)
        self.assertIn("identical=true", run.stdout)
        source_bytes, output_bytes = read_bytes(source), read_bytes(output)
        self.assertEqual(len(source_bytes), 228034, "tok.vmd 是 228034 字节（519 帧）")
        self.assertEqual(source_bytes, output_bytes,
                         "整文件逐字节相同才算过：源 %d / 产物 %d" % (len(source_bytes), len(output_bytes)))
        print("[INFO] tok.vmd %d bytes rc=0 in %.0f ms sha256=%s cmp=identical"
              % (len(output_bytes), elapsed * 1000.0, sha256_of(output)))

    def test_tok_baked_hutao_round_trips_byte_for_byte(self):
        """顺带：tok-baked-hutao.vmd（票 10 记的「byte 46 被拒」= 模型名字段里 NUL 之后的 0x05 残串）。

        它 123280 条骨记录 / 123274 段，块全是规范块 —— 卡住的**只有模型名字段那条残串**，
        所以它是「内部表示要承载的不只是记录顺序」的第二个证据（票 25 之后能逐字节交还）。
        """
        require_binaries(self, MMDM)
        source = gt.require(*TOK_BAKED_REL)
        self.assertEqual(sha256_of(source), TOK_BAKED_SHA,
                         "tok-baked-hutao.vmd 被换过了（sha256 对不上票 25 冻结的那份）")
        model = gt.require(*HUTAO_REL)
        output = os.path.join(WORK, "tok-baked-hutao.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        started = time.time()
        proc = run_mmdm("collapse", "--model", model, "--motion", source, "--output", output)
        elapsed = time.time() - started
        self.assertEqual(proc.returncode, 0, "collapse 拒绝了 tok-baked-hutao.vmd：\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("identical=true", proc.stdout)
        self.assertEqual(read_bytes(source), read_bytes(output), "整文件逐字节相同才算过")
        print("[INFO] tok-baked-hutao.vmd %d bytes rc=0 in %.0f ms sha256=%s cmp=identical"
              % (os.path.getsize(output), elapsed * 1000.0, sha256_of(output)))


class StillRefusedTest(unittest.TestCase):
    """D. **判据一个字都没放宽**：内部表示装不下的形状仍然被基线检查拒，并点名首差字节。

    这条就是票 25 的「反证」那一半：把判据改松（例如「骨集合相同就算过」）会让它变绿。
    """

    @classmethod
    def setUpClass(cls):
        require_binaries(cls, MMDM)
        os.makedirs(WORK, exist_ok=True)
        cls.refused = {
            "visible2": refused_visible_bytes(),
            "enabled2": refused_enabled_bytes(),
            "light": build_file(model_name="t25-refuse-light",
                                bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),), lights=(0,)),
            "selfshadow": build_file(model_name="t25-refuse-shadow",
                                     bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),),
                                     self_shadows=((0, 1, 100.0),)),
            "vmd0001": build_file(signature=SIGNATURE_0001, model_name="t25-refuse-0001",
                                  bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),)),
        }
        cls.paths = {}
        for tag, data in cls.refused.items():
            path = os.path.join(WORK, tag + ".vmd")
            with open(path, "wb") as handle:
                handle.write(data)
            cls.paths[tag] = path

    def collapse(self, tag):
        output = os.path.join(WORK, tag + ".collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", self.paths[tag], "--output", output)
        return proc, output

    def assert_refused(self, tag, must_name):
        proc, output = self.collapse(tag)
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "%s 被当成可复现了 —— 判据被放宽了？\n%s" % (tag, text))
        self.assertIn(must_name, text, "%s 的拒绝必须点名原因（找的是 %r）\n%s" % (tag, must_name, text))
        self.assertFalse(os.path.isfile(output), "拒绝时不许留下半成品输出")
        return text

    def test_ik_visible_byte_that_is_not_0_or_1_is_refused(self):
        """visible = 2：内部只有 bool ⇒ 写回 1 ⇒ 基线检查必须红，并点名首差偏移（落在骨段**之后**）。"""
        text = self.assert_refused("visible2", "collapse.source_not_reproducible")
        match = re.search(r"first difference is at byte (\d+)", text)
        self.assertIsNotNone(match, "报错必须点名首差偏移\n" + text)
        at = int(match.group(1))
        end = bone_section_end(self.refused["visible2"])
        self.assertGreaterEqual(at, end, "首差应当落在骨段（到 byte %d）之外，实际 byte %d" % (end, at))
        print("[INFO] visible=2: 拒绝、首差 byte %d（骨段到 byte %d）" % (at, end))

    def test_ik_enabled_byte_that_is_not_0_or_1_is_refused(self):
        """enabled = 2：同上（票 23 登记的四类例外里的「非 0/1 的 visible/enabled」）。"""
        text = self.assert_refused("enabled2", "collapse.source_not_reproducible")
        self.assertIn("first difference is at byte", text)

    def test_a_light_section_is_refused(self):
        """灯光段：内部动作模型没有这个通道 ⇒ 少一段字节 ⇒ 基线检查红（并给出两个长度）。"""
        text = self.assert_refused("light", "collapse.source_not_reproducible")
        self.assertIn("first difference is at byte", text)

    def test_a_self_shadow_section_is_refused(self):
        """自阴影段：同灯光段（内部动作模型没有这个通道）。"""
        text = self.assert_refused("selfshadow", "collapse.source_not_reproducible")
        self.assertIn("first difference is at byte", text)

    def test_vmd_0001_is_refused(self):
        """VMD 0001：写侧只产 0002 ⇒ 必须红，并点名 nanoem 的拒因。"""
        text = self.assert_refused("vmd0001", "INVALID_SIGNATURE")
        self.assertIn("cannot read motion", text)

    def test_a_relaxed_criterion_would_have_accepted_the_visible_probe(self):
        """反证的**可检出性**（= 判据没放宽）：这几条样机的骨段**逐字节可复现**，差只在骨段**之外**
        —— 所以任何「只看骨集合 / 只看骨段」的放宽都会放它们过去。

        做法（不需要重编译）：同一份骨键、**不带**那条 IK 记录的样机必须 rc=0 且逐字节相同；
        带上的那份被拒且首差 ≥ 骨段结束。
        """
        plain = build_file(model_name="t25-refuse-visible",
                           bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),))
        plain_path = os.path.join(WORK, "visible2-plain.vmd")
        with open(plain_path, "wb") as handle:
            handle.write(plain)
        plain_out = os.path.join(WORK, "visible2-plain.collapsed.vmd")
        if os.path.exists(plain_out):
            os.remove(plain_out)
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", plain_path, "--output", plain_out)
        self.assertEqual(proc.returncode, 0, "去掉 IK 段的那份必须绿（骨段本身可复现）：\n%s%s"
                         % (proc.stdout, proc.stderr))
        self.assertEqual(read_bytes(plain_out), plain, "去掉 IK 段的那份必须逐字节相同")
        end = bone_section_end(plain)
        self.assertEqual(len(plain), end + 20, "骨段之外只有 5 个段计数（4 字节 x 5）")
        text = self.assert_refused("visible2", "collapse.source_not_reproducible")
        at = int(re.search(r"first difference is at byte (\d+)", text).group(1))
        self.assertGreaterEqual(at, end,
                                "放宽的判据会看不见这一条：首差 byte %d 必须落在骨段（到 byte %d）之外"
                                % (at, end))
        print("[INFO] 放宽可检出性：骨段（到 byte %d）逐字节可复现，被拒的那份差在 byte %d（骨段之外）" % (end, at))

    def test_the_file_level_self_check_still_reports_what_it_cannot_reproduce(self):
        """文件级自检也仍然有牙：visible = 2 的文件 read_vmd_file → write_vmd **不是**逐字节，
        自检必须**点名**两个长度与首差偏移（不许静默声称成功）。"""
        require_binaries(self, IO_SELFTEST)
        proc = run_selftest(os.path.join(WORK, "selftest-refused"), self.paths["visible2"])
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "visible=2 的文件被当成逐字节可复现了（自检没有牙）")
        self.assertIn("[FAIL]", text)
        self.assertIn("the read side's own re-encode check has nothing to report", text)
        self.assertIn("first difference is at byte", text)
        self.assertIn("NOT byte for byte here", text)
        for line in text.splitlines():
            if "[FAIL]" in line and "visible2" in line:
                print("[INFO] " + line.strip()[:400])


if __name__ == "__main__":
    unittest.main(verbosity=2)
