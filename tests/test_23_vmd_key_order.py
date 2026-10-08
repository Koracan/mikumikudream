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

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t23-vmd-order")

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
            "the real MMD product is not in the repository: %s -- it ships with the repository"
            " (assets/mmd-authored/, landed in by ticket 48; since ticket 52 the consumers read it from"
            " here instead of .dsh/ground/collect2/). Missing it = this tree is incomplete => **red**"
            " (not a skip)." % path)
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
            raise unittest.SkipTest("no build/mmdm.exe (run mise run build first)")
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)

    def test_the_sample_list_is_the_one_from_the_ticket(self):
        missing = [name for name in SAMPLES
                   if not os.path.isfile(os.path.join(FIXTURES, name + ".vmd"))
                   or not os.path.isfile(os.path.join(FIXTURES, name + ".pmx"))]
        self.assertEqual(missing, [], "the 12 samples of the ticket are missing files: %s" % missing)
        self.assertEqual(len(SAMPLES), 12, "the census table of the ticket holds exactly 12")
        for name in PREVIOUSLY_REFUSED:
            self.assertIn(name, SAMPLES, "the three that ticket 08 refused must be in the manifest (otherwise it is only '9 by coincidence')")

    def test_every_sample_collapses_to_its_own_bytes(self):
        for name in SAMPLES:
            source = os.path.join(FIXTURES, name + ".vmd")
            output = os.path.join(WORK, name + ".collapsed.vmd")
            proc = run_mmdm("collapse", "--model", os.path.join(FIXTURES, name + ".pmx"),
                            "--motion", source, "--output", output)
            self.assertEqual(proc.returncode, 0,
                             "%s: collapse failed (rc=%d)\n%s%s" % (name, proc.returncode, proc.stdout, proc.stderr))
            self.assertIn("collapse.baseline:", proc.stdout, "%s: the baseline line was not seen" % name)
            self.assertIn("identical=true", proc.stdout,
                          "%s: the baseline line must say identical=true (re-encoded vs the source file's raw bytes)" % name)
            source_bytes, output_bytes = read_bytes(source), read_bytes(output)
            source_sha, output_sha = sha256_of(source), sha256_of(output)
            self.assertEqual(source_bytes, output_bytes,
                             "%s: read->write must be byte for byte identical (source %d bytes / output %d bytes)\n%s%s"
                             % (name, len(source_bytes), len(output_bytes), proc.stdout, proc.stderr))
            print("[INFO] %-26s %6d bytes  sha256=%s  cmp=identical" % (name, len(source_bytes), source_sha))
            if name in PREVIOUSLY_REFUSED:
                self.assertNotIn("[FAIL]", proc.stdout, "%s: the sample that ticket 08 refused must be green now" % name)


class FileLevelRoundTripTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("no build/mmdm_io_selftest.exe (run mise run build first)")
        shutil.rmtree(WORK + "-selftest", ignore_errors=True)
        os.makedirs(WORK + "-selftest", exist_ok=True)
        cls.files = [mmd_authored(*CAM_AUTHORED_REL), mmd_authored(*CAM_AUTHORED_2_REL)]
        cls.files += [os.path.join(FIXTURES, name + ".vmd") for name in SAMPLES]
        proc = subprocess.run([IO_SELFTEST, WORK + "-selftest", *cls.files], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        print(proc.stdout)
        cls.proc = proc

    def test_selftest_is_green_on_the_real_products_and_the_twelve_samples(self):
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest is red:\n" + self.proc.stdout[-4000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        for path in self.files:
            name = os.path.basename(path)
            self.assertIn("[INFO] %s: " % name, self.proc.stdout, "%s was not reached by the self-check" % name)
            self.assertIn("%s: file level read then write is byte for byte" % name, self.proc.stdout)

    def test_the_real_mmd_product_is_byte_for_byte(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(sha256_of(source), CAM_AUTHORED_SHA, "the external product has been changed: first confirm that it is still the product of that MMD v9.32 run")
        roundtrip = os.path.join(WORK + "-selftest", "cam-authored.vmd.roundtrip.vmd")
        self.assertTrue(os.path.isfile(roundtrip), "the self-check did not write the re-encoded result to disk: %s" % roundtrip)
        source_bytes, roundtrip_bytes = read_bytes(source), read_bytes(roundtrip)
        self.assertEqual(len(source_bytes), 416, "this product is 416 bytes (30+20+4 counts + 5*61 camera + lamp/self-shadow/show-frame)")
        self.assertEqual(source_bytes, roundtrip_bytes,
                         "the whole file must be byte for byte identical: source %s / written back %s\nsource sha256   = %s\nwritten sha256 = %s"
                         % (len(source_bytes), len(roundtrip_bytes), sha256_of(source), sha256_of(roundtrip)))
        print("[INFO] cam-authored.vmd whole-file read->write cmp=identical  bytes=%d  sha256=%s"
              % (len(roundtrip_bytes), sha256_of(roundtrip)))

    def test_the_camera_key_order_survives(self):
        source = mmd_authored(*CAM_AUTHORED_REL)
        self.assertEqual(camera_frames(read_bytes(source)), [0, 15, 7, 26, 30],
                         "the premise changed: in the file this product is out of order (0,15,7,26,30) -- this case has to be reinterpreted")
        roundtrip = os.path.join(WORK + "-selftest", "cam-authored.vmd.roundtrip.vmd")
        self.assertEqual(camera_frames(read_bytes(roundtrip)), [0, 15, 7, 26, 30],
                         "the camera keys written back must keep the order of the file (sorting them is the very defect of ticket 23)")


class HandmadeWorstCaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM) or not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("no build/mmdm.exe / build/mmdm_io_selftest.exe (run mise run build first)")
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
        self.assertNotEqual(frames, sorted(frames), "the frame order must differ from the file order (otherwise this sample catches nothing)")
        self.assertEqual(sorted(frames), [0, 0, 15, 30], "range 0..30, two keys on each of the two tracks")
        self.assertEqual(len(self.bytes), 30 + 20 + 4 + 4 * 111 + 20, "the hand-computed byte count = header 54 + 4 bone records + 5 empty-section counts")

    def test_read_then_write_is_byte_for_byte(self):
        self.assertEqual(self.proc.returncode, 0, "mmdm_io_selftest is red:\n" + self.proc.stdout[-3000:])
        self.assertNotIn("[FAIL]", self.proc.stdout)
        self.assertIn("worst-case.vmd: file level read then write is byte for byte", self.proc.stdout)
        self.assertIn("worst-case.vmd: the internal motion keeps the file's bone record order", self.proc.stdout)
        self.assertIn("棒@30 棒@0 支点@15 支点@0", self.proc.stdout,
                      "the bone key order in the internal motion model must be the order of the file (after sorting it becomes 支点@0 棒@0 支点@15 棒@30)")
        roundtrip = os.path.join(WORK + "-worst", "worst-case.vmd.roundtrip.vmd")
        self.assertEqual(read_bytes(roundtrip), self.bytes, "the file-level read->write must be byte for byte identical")

        output = os.path.join(WORK + "-worst", "worst-case.collapsed.vmd")
        proc = run_mmdm("collapse", "--model", WORST_CASE_MODEL, "--motion", self.path, "--output", output)
        self.assertEqual(proc.returncode, 0, "collapse refused this sample:\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        self.assertEqual(read_bytes(output), self.bytes,
                         "collapse (read in + written out) must be byte for byte identical\n%s%s" % (proc.stdout, proc.stderr))
        print("[INFO] worst-case.vmd %d bytes sha256=%s cmp=identical" % (len(self.bytes), sha256_of(self.path)))


class TheJudgementWasNotRelaxedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("no build/mmdm.exe (run mise run build first)")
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
        self.assertEqual(proc.returncode, 0, "collapse refused the file with interleaved tracks:\n%s%s" % (proc.stdout, proc.stderr))
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        source = read_bytes(self.interleaved_path)
        self.assertEqual(read_bytes(output), source, "the source file of the interleaved tracks must be handed back byte for byte")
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
                            "a source that does not fit was taken for reproducible -- has the criterion been relaxed to 'matching at record level'?\n" + text)
        self.assertIn("collapse.source_not_reproducible", text)
        match = re.search(r"first difference is at byte (\d+)", text)
        self.assertIsNotNone(match, "the error must name the first differing offset\n" + text)
        at = int(match.group(1))
        bone_end = 54 + 1 * 111
        self.assertGreaterEqual(at, bone_end,
                                "the first difference must land **after** the bone section (which ends at byte %d), actual byte %d\n%s" % (bone_end, at, text))
        print("[INFO] ik-visible.vmd: collapse refused, first difference at byte %d (the bone section ends at byte %d)" % (at, bone_end))
        for line in text.splitlines():
            if "source_not_reproducible" in line:
                print("[INFO] " + line.strip()[:400])
        self.assertFalse(os.path.isfile(output), "a refusal must not leave a half-finished output behind")


    def test_the_self_check_still_reports_what_it_cannot_reproduce(self):
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("no build/mmdm_io_selftest.exe (run mise run build first)")
        out_dir = os.path.join(WORK, "selftest-refused")
        shutil.rmtree(out_dir, ignore_errors=True)
        os.makedirs(out_dir, exist_ok=True)
        proc = subprocess.run([IO_SELFTEST, out_dir, self.visible_path], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        text = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "a file that cannot hold it was taken for byte-for-byte reproducible (the self-check has no teeth)")
        self.assertIn("[FAIL]", text)
        self.assertIn("the read side's own re-encode check has nothing to report", text)
        self.assertIn("first difference is at byte", text, "the error message must name the first differing offset")
        self.assertIn("NOT byte for byte here", text)
        for line in text.splitlines():
            if "[FAIL]" in line and "ik-visible" in line:
                print("[INFO] " + line.strip()[:500])


if __name__ == "__main__":
    unittest.main(verbosity=2)
