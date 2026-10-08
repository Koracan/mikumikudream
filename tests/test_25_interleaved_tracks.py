#!/usr/bin/env python3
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t25-interleaved")
MODEL = os.path.join(FIXTURES, "pendulum-free.pmx")


SIGNATURE = b"Vocaloid Motion Data 0002" + b"\x00" * 5
SIGNATURE_0001 = b"Vocaloid Motion Data 0001" + b"\x00" * 5

# 64 字节插值块的规范布局（VMD 格式；黄金字节同 src/io/selftest/io_selftest.cpp）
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
    return hashing.sha256_bytes(read_bytes(path))


def fixed_name(text, size=15):
    raw = text.encode("cp932")
    assert len(raw) <= size, text
    return raw + b"\x00" * (size - len(raw))


def bone_record(name, frame, position, block=DEFAULT_BONE_BLOCK):
    return (fixed_name(name) + struct.pack("<I", frame) + struct.pack("<3f", *position)
            + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + block)


def build_file(signature=SIGNATURE, model_name="t25", bones=(), morphs=(), lights=(), self_shadows=(),
               iks=(), ik_visible=1):
    out = bytearray(signature)
    out += fixed_name(model_name, 20)
    out += struct.pack("<i", len(bones))
    for name, frame, position, block in bones:
        out += bone_record(name, frame, position, block)
    out += struct.pack("<i", len(morphs))
    for name, frame, weight in morphs:
        out += fixed_name(name) + struct.pack("<I", frame) + struct.pack("<f", weight)
    out += struct.pack("<i", 0)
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
    return build_file(
        model_name="t25-interleaved",
        bones=(("棒", 10, (0.0, 1.0, 0.0), DEFAULT_BONE_BLOCK),
               ("支点", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),
               ("棒", 0, (0.5, 0.0, -1.5), DEFAULT_BONE_BLOCK),
               ("支点", 10, (0.0, 1.0, 0.0), DEFAULT_BONE_BLOCK)),
        morphs=(("笑い", 5, 0.25), ("怒り", 0, 0.5), ("笑い", 0, 1.0), ("怒り", 5, 0.75)))


def refused_visible_bytes():
    return build_file(model_name="t25-refuse-visible",
                      bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),),
                      iks=((0, (("棒", 1),)),), ik_visible=2)


def refused_enabled_bytes():
    return build_file(model_name="t25-refuse-enabled",
                      bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),),
                      iks=((0, (("棒", 2),)),), ik_visible=1)


def bone_section_end(data):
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


def require_binaries(_case, *paths):
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        # setUpClass 拿到的也是这个函数（只是第一个参数是类）：抛 SkipTest 才在两种调用点都成立。
        raise unittest.SkipTest(
            "the build products are not on this machine: %s (looked at: %s; first mise run build; or point the MMDM_EXE environment"
            "variable at an mmdm.exe elsewhere)" % (", ".join(missing), "; ".join(paths)))


class HandmadeInterleavedTest(unittest.TestCase):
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
        self.assertEqual(len(self.bytes), 610,
                         "the hand-computed byte count = header 54 + 4 bone records (444) + morph section count and 4 records (96) + the remaining 4 section counts (16)")
        file_order = [("棒", 10), ("支点", 0), ("棒", 0), ("支点", 10)]
        grouped = [("棒", 10), ("棒", 0), ("支点", 0), ("支点", 10)]
        sorted_by_frame = sorted(file_order, key=lambda item: item[1])
        self.assertNotEqual(file_order, grouped, "the two tracks must alternate in the file (otherwise this sample cannot catch the interleaving)")
        self.assertNotEqual(file_order, sorted_by_frame, "the file order must differ from the frame-number order")
        frames = [struct.unpack_from("<I", self.bytes, 54 + i * 111 + 15)[0] for i in range(4)]
        names = [self.bytes[54 + i * 111:54 + i * 111 + 15].split(b"\x00")[0].decode("cp932") for i in range(4)]
        self.assertEqual(list(zip(names, frames)), file_order)

    def test_file_level_and_internal_order_round_trip(self):
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest went red:\n" + self.proc.stdout[-4000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        self.assertIn("interleaved.vmd: file level read then write is byte for byte", self.proc.stdout)
        self.assertIn("interleaved.vmd: the internal motion keeps the file's bone record order", self.proc.stdout)
        self.assertIn("棒@10 支点@0 棒@0 支点@10", self.proc.stdout,
                      "the internal motion model must be able to reorder itself back into the flat order of the file (this is the load-bearing one of ticket 25)")
        self.assertIn("interleaved.vmd: the internal motion keeps the file's morph record order", self.proc.stdout)
        self.assertIn("笑い@5 怒り@0 笑い@0 怒り@5", self.proc.stdout, "the morph section has to go back into the file order as well")
        roundtrip = os.path.join(WORK, "selftest", "interleaved.vmd.roundtrip.vmd")
        self.assertTrue(os.path.isfile(roundtrip), "the self test did not write the re-encoded result to disk: %s" % roundtrip)
        self.assertEqual(read_bytes(roundtrip), self.bytes, "the file-level read->write must be byte for byte identical")
        for line in self.proc.stdout.splitlines():
            if "interleaved.vmd" in line:
                print("[INFO] " + line.strip())

    def test_collapse_reproduces_it_byte_for_byte(self):
        output = os.path.join(WORK, "interleaved.collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", self.path, "--output", output)
        self.assertEqual(proc.returncode, 0, "collapse refused the interleaved sample:\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        self.assertEqual(read_bytes(output), self.bytes,
                         "collapse (read in + written out) must be byte for byte identical\n%s%s" % (proc.stdout, proc.stderr))
        print("[INFO] collapse interleaved %d bytes sha256=%s cmp=identical" % (len(self.bytes), sha256_of(output)))


class StillRefusedTest(unittest.TestCase):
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
        self.assertNotEqual(proc.returncode, 0, "%s was taken for reproducible - was the criterion relaxed?\n%s" % (tag, text))
        self.assertIn(must_name, text, "the refusal of %s must name the reason (what it looked for was %r)\n%s" % (tag, must_name, text))
        self.assertFalse(os.path.isfile(output), "a refusal must not leave a half-finished output behind")
        return text

    def test_ik_visible_byte_that_is_not_0_or_1_is_refused(self):
        text = self.assert_refused("visible2", "collapse.source_not_reproducible")
        match = re.search(r"first difference is at byte (\d+)", text)
        self.assertIsNotNone(match, "the error must name the first-difference offset\n" + text)
        at = int(match.group(1))
        end = bone_section_end(self.refused["visible2"])
        self.assertGreaterEqual(at, end, "the first difference must fall outside the bone section (which ends at byte %d), actual byte %d" % (end, at))
        print("[INFO] visible=2: refused, first difference at byte %d (the bone section ends at byte %d)" % (at, end))

    def test_ik_enabled_byte_that_is_not_0_or_1_is_refused(self):
        text = self.assert_refused("enabled2", "collapse.source_not_reproducible")
        self.assertIn("first difference is at byte", text)

    def test_a_light_section_is_refused(self):
        text = self.assert_refused("light", "collapse.source_not_reproducible")
        self.assertIn("first difference is at byte", text)

    def test_a_self_shadow_section_is_refused(self):
        text = self.assert_refused("selfshadow", "collapse.source_not_reproducible")
        self.assertIn("first difference is at byte", text)

    def test_vmd_0001_is_refused(self):
        text = self.assert_refused("vmd0001", "INVALID_SIGNATURE")
        self.assertIn("cannot read motion", text)

    def test_a_relaxed_criterion_would_have_accepted_the_visible_probe(self):
        plain = build_file(model_name="t25-refuse-visible",
                           bones=(("棒", 0, (0.0, 0.0, 0.0), DEFAULT_BONE_BLOCK),))
        plain_path = os.path.join(WORK, "visible2-plain.vmd")
        with open(plain_path, "wb") as handle:
            handle.write(plain)
        plain_out = os.path.join(WORK, "visible2-plain.collapsed.vmd")
        if os.path.exists(plain_out):
            os.remove(plain_out)
        proc = run_mmdm("collapse", "--model", MODEL, "--motion", plain_path, "--output", plain_out)
        self.assertEqual(proc.returncode, 0, "the copy with the IK section removed must be green (the bone section itself is reproducible):\n%s%s"
                         % (proc.stdout, proc.stderr))
        self.assertEqual(read_bytes(plain_out), plain, "the copy with the IK section removed must be byte for byte identical")
        end = bone_section_end(plain)
        self.assertEqual(len(plain), end + 20, "outside the bone section there are only 5 section counts (4 bytes x 5)")
        text = self.assert_refused("visible2", "collapse.source_not_reproducible")
        at = int(re.search(r"first difference is at byte (\d+)", text).group(1))
        self.assertGreaterEqual(at, end,
                                "a relaxed criterion would not see this one: the first difference at byte %d must fall outside the bone section (which ends at byte %d)"
                                % (at, end))
        print("[INFO] loosened detectability: the bone section (up to byte %d) is reproducible byte for byte, the refused copy differs at byte %d (outside the bone section)" % (end, at))

    def test_the_file_level_self_check_still_reports_what_it_cannot_reproduce(self):
        require_binaries(self, IO_SELFTEST)
        proc = run_selftest(os.path.join(WORK, "selftest-refused"), self.paths["visible2"])
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the file of visible=2 was taken for byte-for-byte reproducible (the self-check has no teeth)")
        self.assertIn("[FAIL]", text)
        self.assertIn("the read side's own re-encode check has nothing to report", text)
        self.assertIn("first difference is at byte", text)
        self.assertIn("NOT byte for byte here", text)
        for line in text.splitlines():
            if "[FAIL]" in line and "visible2" in line:
                print("[INFO] " + line.strip()[:400])


if __name__ == "__main__":
    unittest.main(verbosity=2)
