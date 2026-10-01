#!/usr/bin/env python3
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(ROOT, "build", "t23_vmd_order")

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
PREVIOUSLY_REFUSED = ("pendulum-free", "pendulum-tilt", "deform-after-physics")

CAM_AUTHORED_SHA = "63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063"
CAM_AUTHORED_2_SHA = "f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55"
CAM_AUTHORED_REL = ("cam-authored.vmd",)
CAM_AUTHORED_2_REL = ("cam-authored-2.vmd",)

AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
            % path)
    return path

WORST_CASE_MODEL = os.path.join(FIXTURES, "pendulum-free.pmx")

# 64 字节插值块的规范布局（VMD 格式；黄金字节同 src/io/selftest/io_selftest.cpp）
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
    return hashing.sha256_bytes(read_bytes(path))


def run_mmdm(*argv, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def bone_record(name, frame, position):
    raw = name.encode("cp932")
    assert len(raw) <= 15, name
    return (raw + b"\x00" * (15 - len(raw))
            + struct.pack("<I", frame)
            + struct.pack("<3f", *position)
            + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
            + DEFAULT_BONE_BLOCK)


def build_file(model_name, records):
    out = bytearray()
    out += SIGNATURE
    raw = model_name.encode("cp932")
    assert len(raw) <= 20, model_name
    out += raw + b"\x00" * (20 - len(raw))
    out += struct.pack("<i", len(records))
    for name, frame, position in records:
        out += bone_record(name, frame, position)
    out += struct.pack("<i", 0) * 5
    return bytes(out)


def worst_case_bytes():
    return build_file("t23-worst-case", (
        ("棒", 30, (1.0, 2.0, 3.0)),
        ("棒", 0, (0.5, 0.0, -1.5)),
        ("支点", 15, (0.0, 1.0, 0.0)),
        ("支点", 0, (0.0, 0.0, 0.0)),
    ))


def interleaved_bytes():
    return build_file("t23-interleaved", (
        ("棒", 10, (0.0, 1.0, 0.0)),
        ("支点", 0, (0.0, 0.0, 0.0)),
        ("棒", 0, (0.0, 0.0, 0.0)),
        ("支点", 10, (0.0, 1.0, 0.0)),
    ))


def ik_visible_bytes():
    out = bytearray()
    out += SIGNATURE
    raw = "t23-refuse-visible".encode("cp932")
    out += raw + b"\x00" * (20 - len(raw))
    out += struct.pack("<i", 1)
    out += bone_record("棒", 0, (0.0, 0.0, 0.0))
    out += struct.pack("<i", 0) * 4
    out += struct.pack("<i", 1)
    out += struct.pack("<IBi", 0, 2, 1)
    out += "棒".encode("cp932").ljust(20, b"\x00")
    out += struct.pack("<B", 1)
    return bytes(out)


def camera_frames(data):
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
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（先 cmd //c tools\\build.bat）")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_the_sample_list_is_the_one_from_the_ticket(self):
        missing = [name for name in SAMPLES
                   if not os.path.isfile(os.path.join(FIXTURES, name + ".vmd"))
                   or not os.path.isfile(os.path.join(FIXTURES, name + ".pmx"))]
        self.assertEqual(missing, [], "票面的 12 份样机缺了文件：%s" % missing)
        self.assertEqual(len(SAMPLES), 12, "票面的普查表就是 12 份")
        for name in PREVIOUSLY_REFUSED:
            self.assertIn(name, SAMPLES, "票 08 被拒的那三份必须在清单里（否则只是「9 份碰巧」）")

    def test_every_sample_collapses_to_its_own_bytes(self):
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
            if name in PREVIOUSLY_REFUSED:
                self.assertNotIn("[FAIL]", proc.stdout, "%s: 票 08 里被拒的样机现在必须绿" % name)


class FileLevelRoundTripTest(unittest.TestCase):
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
        for path in self.files:
            name = os.path.basename(path)
            self.assertIn("[INFO] %s: " % name, self.proc.stdout, "%s 没有被自检走到" % name)
            self.assertIn("%s: file level read then write is byte for byte" % name, self.proc.stdout)

    def test_the_real_mmd_product_is_byte_for_byte(self):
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
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(camera_frames(read_bytes(source)), [0, 15, 7, 26, 30],
                         "前提变了：这份产物在文件里是乱序的（0,15,7,26,30）—— 要重新解释这个用例")
        roundtrip = os.path.join(WORK + "-selftest", "cam-authored.vmd.roundtrip.vmd")
        self.assertEqual(camera_frames(read_bytes(roundtrip)), [0, 15, 7, 26, 30],
                         "写回的相机键必须保持文件里的顺序（升序化 = 票 23 的缺陷本身）")


class HandmadeWorstCaseTest(unittest.TestCase):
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
        frames = [30, 0, 15, 0]
        self.assertNotEqual(frames, sorted(frames), "帧号顺序与文件顺序必须不同（否则这份样机抓不到东西）")
        self.assertEqual(sorted(frames), [0, 0, 15, 30], "范围 0..30，两条轨道各两个键")
        self.assertEqual(len(self.bytes), 30 + 20 + 4 + 4 * 111 + 20, "手写的字节数 = 头 54 + 4 条骨记录 + 5 个空段计数")

    def test_read_then_write_is_byte_for_byte(self):
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest 红了：\n" + self.proc.stdout[-3000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        self.assertIn("worst-case.vmd: file level read then write is byte for byte", self.proc.stdout)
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
        output = os.path.join(WORK, "ik-visible.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("collapse", "--model", WORST_CASE_MODEL, "--motion", self.visible_path,
                        "--output", output)
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0,
                            "装不下的源文件被当成可复现了 —— 判据被放宽成「记录级相同即可」了？\n" + text)
        self.assertIn("collapse.source_not_reproducible", text)
        match = re.search(r"first difference is at byte (\d+)", text)
        self.assertIsNotNone(match, "报错必须点名首差偏移\n" + text)
        at = int(match.group(1))
        bone_end = 54 + 1 * 111
        self.assertGreaterEqual(at, bone_end,
                                "首差应当落在骨段（到 byte %d）**之后**，实际 byte %d\n%s" % (bone_end, at, text))
        print("[INFO] ik-visible.vmd: collapse 拒绝，首差 byte %d（骨段到 byte %d）" % (at, bone_end))
        for line in text.splitlines():
            if "source_not_reproducible" in line:
                print("[INFO] " + line.strip()[:400])
        self.assertFalse(os.path.isfile(output), "拒绝时不许留下半成品输出")


    def test_the_self_check_still_reports_what_it_cannot_reproduce(self):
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
