#!/usr/bin/env python3
import json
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

import fixture_bytes as fb  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CONTENT_PMX = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_VMD = os.path.join(FIXTURES, "content-rich.vmd")
DROP_PMX = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_VMD = os.path.join(FIXTURES, "single-body-drop.vmd")
WORK = os.path.join(ROOT, "build", "test-tmp", "t73-physics-byte")

# 骨记录 111 字节：15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值块，块内第 63 字节 = 记录偏移 110。
VMD_BYTE63 = fb.VMD_INTERPOLATION_OFFSET + 63


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def write_bytes(path, data):
    with open(path, "wb") as handle:
        handle.write(data)


def run_mmdm(*args, **kwargs):
    return subprocess.run([MMDM, *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=kwargs.pop("cwd", ROOT), timeout=1800)


def combined(process):
    return (process.stdout or "") + (process.stderr or "")


def byte63_entries(path):
    parsed = fb.vmd(read_bytes(path))
    return [{"name": key["name"], "frame": key["frame"],
             "record_offset": key["offset"], "byte63_offset": key["offset"] + VMD_BYTE63,
             "value": key["block"][63]} for key in parsed["bone_keys"]]


def byte63_problem_lines(path):
    # 判的是「块内第 63 字节为 0」这一条外部可见的字节事实，与读侧是否解它无关。
    return ["%s@%d has interpolation-block byte 63 = %d (record offset %d / byte offset %d)"
            % (entry["name"], entry["frame"], entry["value"], entry["record_offset"],
               entry["byte63_offset"])
            for entry in byte63_entries(path) if entry["value"] != 0]


def physics_bone_names(pmx_path):
    # 物理骨 = 被刚体挂在宿主位置上的骨（静置宿主与被动骨都在内）。
    parsed = fb.pmx(read_bytes(pmx_path))
    names = []
    for body in parsed["rigid_bodies"]:
        bone = body["bone"]
        if 0 <= bone < len(parsed["bones"]):
            names.append(parsed["bones"][bone]["name"])
    return set(names)


def first_difference(a, b):
    common = min(len(a), len(b))
    for index in range(common):
        if a[index] != b[index]:
            return index
    return -1 if len(a) == len(b) else common


def inspect_warning_codes(model, motion):
    process = run_mmdm("inspect", "--model", model, "--motion", motion, "--format", "json")
    if process.returncode != 0:
        raise AssertionError("inspect failed (rc=%d):\n%s" % (process.returncode, combined(process)))
    document = json.loads(process.stdout)
    return [warning["code"] for warning in document["warnings"]]


def bake(product_dir, model, motion, start, end):
    args = ["bake", "--model", model, "--output-dir", product_dir,
            "--start", str(start), "--end", str(end)]
    if motion:
        args += ["--motion", motion]
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("bake failed (rc=%d):\n%s" % (process.returncode, combined(process)))
    stem = os.path.splitext(os.path.basename(model))[0]
    return os.path.join(product_dir, stem + "_baked.vmd")


class FixtureCarriesANonZeroPhysicsByteTest(unittest.TestCase):
    """A 面之一：样机里真的有一个 byte 63 非 0 的骨键，且读->写逐字节交还。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (looked for: %s). Fetch it back with: mise run build"
                                    % os.path.join(ROOT, "build", "mmdm.exe"))
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("there is no build/mmdm_io_selftest.exe (looked for: %s). Fetch it back with: mise run build"
                                    % os.path.join(ROOT, "build", "mmdm_io_selftest.exe"))
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        cls.source = CONTENT_VMD
        cls.roundtrip_dir = os.path.join(WORK, "selftest")
        os.makedirs(cls.roundtrip_dir, exist_ok=True)
        cls.proc = subprocess.run([IO_SELFTEST, cls.roundtrip_dir, cls.source], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=900)
        cls.roundtrip = os.path.join(cls.roundtrip_dir, "content-rich.vmd.roundtrip.vmd")

    def test_the_fixture_really_carries_non_zero_values_in_byte_63(self):
        entries = byte63_entries(self.source)
        non_zero = [entry for entry in entries if entry["value"] != 0]
        self.assertTrue(non_zero,
                        "not one of the %d bone keys of content-rich.vmd has a non-zero byte 63 -- this round-trip criterion has no carrier\n"
                        "the distribution of the values of byte 63: %r"
                        % (len(entries), sorted({entry["value"] for entry in entries})))
        print("[t73] content-rich.vmd has %d bone keys, %d of them have a non-zero byte 63, values %r (the first is %s@%d at offset %d)"
              % (len(entries), len(non_zero), sorted({entry["value"] for entry in non_zero}),
                 non_zero[0]["name"], non_zero[0]["frame"], non_zero[0]["byte63_offset"]))

    def test_read_then_write_returns_that_byte_byte_for_byte(self):
        self.assertIn("content-rich.vmd: file level read then write is byte for byte", self.proc.stdout,
                      "mmdm_io_selftest did not report the file-level round trip as byte-for-byte identical:\n%s" % self.proc.stdout[-4000:])
        self.assertTrue(os.path.isfile(self.roundtrip), "the self test did not write the re-encoded result to disk: %s" % self.roundtrip)
        source = read_bytes(self.source)
        again = read_bytes(self.roundtrip)
        self.assertEqual(source, again,
                         "reading content-rich.vmd and writing it back is not byte-for-byte identical: source %d bytes / written back %d bytes, first differing byte %d"
                         % (len(source), len(again), first_difference(source, again)))
        non_zero = [entry for entry in byte63_entries(self.source) if entry["value"] != 0]
        for entry in non_zero:
            at = entry["byte63_offset"]
            self.assertNotEqual(0, source[at])
            self.assertEqual(source[at], again[at],
                             "%s@%d at byte offset %d: source 0x%02x / written back 0x%02x"
                             % (entry["name"], entry["frame"], at, source[at], again[at]))
        print("[t73] content-rich.vmd read -> write %d bytes cmp=identical; all %d of its keys with a non-zero byte 63 got their original value back"
              % (len(source), len(non_zero)))

    def test_the_round_trip_pin_can_go_red_at_that_byte(self):
        source = bytearray(read_bytes(self.source))
        entry = next(e for e in byte63_entries(self.source) if e["value"] != 0)
        doctored = bytearray(source)
        doctored[entry["byte63_offset"]] = 0
        self.assertEqual(entry["byte63_offset"], first_difference(bytes(source), bytes(doctored)),
                         "the first difference of the counter-evidence is not on the byte that was changed -- the resolving power of this criterion did not land on byte 63")
        write_bytes(os.path.join(WORK, "doctored-byte63.vmd"), bytes(doctored))
        self.assertNotEqual(bytes(source), bytes(doctored),
                            "setting byte 63 of %s@%d to 0 did not change the byte stream" % (entry["name"], entry["frame"]))
        print("[t73] counter-evidence: %s@%d at byte offset %d went from 0x%02x to 0x00 and the byte-for-byte comparison went red at the same offset"
              % (entry["name"], entry["frame"], entry["byte63_offset"], entry["value"]))


class BakedProductsWriteZeroThereTest(unittest.TestCase):
    """A 面之二：烘焙产物的每一个骨键（物理骨与非物理骨）在那个字节上都是 0。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (looked for: %s). Fetch it back with: mise run build"
                                    % os.path.join(ROOT, "build", "mmdm.exe"))
        shutil.rmtree(WORK + "-bake", ignore_errors=True)
        cls.drop_dir = os.path.join(WORK + "-bake", "single-body-drop")
        cls.content_dir = os.path.join(WORK + "-bake", "content-rich")
        os.makedirs(cls.drop_dir, exist_ok=True)
        os.makedirs(cls.content_dir, exist_ok=True)
        cls.drop_product = bake(cls.drop_dir, DROP_PMX, DROP_VMD, 0, 30)
        cls.content_product = bake(cls.content_dir, CONTENT_PMX, CONTENT_VMD, 0, 30)
        cls.physics_bones = physics_bone_names(DROP_PMX)

    def test_every_key_of_every_baked_product_has_a_zero_byte_63(self):
        problems = []
        stats = []
        for product in (self.drop_product, self.content_product):
            entries = byte63_entries(product)
            self.assertTrue(entries, "%s has not one bone key" % product)
            problems += ["%s: %s" % (os.path.basename(product), line)
                         for line in byte63_problem_lines(product)]
            stats.append((os.path.basename(product), len(entries),
                          sorted({entry["value"] for entry in entries})))
        self.assertEqual([], problems,
                         "a key in the baked product is not 0 at that byte (the write side has to be 0 throughout):\n" + "\n".join(problems))
        print("[t73] byte 63 of the baked products is 0 throughout (bone key count, set of values): %r" % (stats,))

    def test_the_physics_and_the_non_physics_keys_are_both_watched(self):
        entries = byte63_entries(self.drop_product)
        physics = [entry for entry in entries if entry["name"] in self.physics_bones]
        others = [entry for entry in entries if entry["name"] not in self.physics_bones]
        self.assertTrue(physics, "the product has no key of the physics bones %r: %r"
                        % (sorted(self.physics_bones), sorted({e["name"] for e in entries})))
        self.assertTrue(others, "the product has no key of a non-physics bone: %r" % sorted({e["name"] for e in entries}))
        self.assertEqual([], [e for e in physics if e["value"] != 0], "the keys of a physics bone carry a non-zero byte 63")
        self.assertEqual([], [e for e in others if e["value"] != 0], "the keys of a non-physics bone carry a non-zero byte 63")
        print("[t73] single-body-drop_baked.vmd: physics bone keys %d (%r) / non-physics bone keys %d (%r), byte 63 is 0 throughout"
              % (len(physics), sorted({e["name"] for e in physics}), len(others),
                 sorted({e["name"] for e in others})))

    def test_the_zero_pin_goes_red_when_one_key_carries_something_else(self):
        self.assertEqual([], byte63_problem_lines(self.drop_product),
                         "the control group (the unmodified product) is red to begin with: this criterion has no resolving power")
        doctored_path = os.path.join(self.drop_dir, "doctored_baked.vmd")
        doctored = bytearray(read_bytes(self.drop_product))
        entry = byte63_entries(self.drop_product)[0]
        doctored[entry["byte63_offset"]] = 7
        write_bytes(doctored_path, bytes(doctored))
        problems = byte63_problem_lines(doctored_path)
        self.assertEqual(1, len(problems), "after hand-editing the byte 63 of one key the criterion does not report exactly one problem: %r" % problems)
        self.assertIn(entry["name"], problems[0])
        self.assertIn("byte 63 = 7", problems[0])
        print("[t73] counter-evidence: after hand-editing the byte 63 of %s@%d to 7 the same criterion goes red: %s"
              % (entry["name"], entry["frame"], problems[0]))


class ThePerFileWarningIsGoneTest(unittest.TestCase):
    """A 面之三：那条对每份含骨轨文件都一样的警告不再发，其它 VMD 警告照旧。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (looked for: %s). Fetch it back with: mise run build"
                                    % os.path.join(ROOT, "build", "mmdm.exe"))
        shutil.rmtree(WORK + "-warn", ignore_errors=True)
        os.makedirs(WORK + "-warn", exist_ok=True)
        cls.mutated = os.path.join(WORK + "-warn", "illegal-cp932.vmd")
        data = bytearray(read_bytes(CONTENT_VMD))
        data[50 + 4] = 0x81
        data[50 + 5] = 0x20
        write_bytes(cls.mutated, bytes(data))

    def test_a_motion_with_bone_tracks_no_longer_reports_the_physics_byte_warning(self):
        codes = inspect_warning_codes(CONTENT_PMX, CONTENT_VMD)
        self.assertNotIn("vmd.physics_flag_not_exposed", codes,
                         "that per-file byte warning is still being emitted: %r" % codes)
        print("[t73] the load warning codes of content-rich.vmd: %r" % codes)

    def test_the_other_vmd_warnings_still_fire(self):
        codes = inspect_warning_codes(CONTENT_PMX, self.mutated)
        self.assertIn("vmd.bone_name_not_cp932", codes,
                      "removing that warning removed the other VMD warnings as well: %r" % codes)
        print("[t73] the load warning codes of the renamed content-rich.vmd: %r" % codes)


class ProbeRefusesANegativeStartFrameTest(unittest.TestCase):
    """B 面：命令行探针与其余四个入口一致地拒绝负的起始帧。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("there is no build/mmdm.exe (looked for: %s). Fetch it back with: mise run build"
                                    % os.path.join(ROOT, "build", "mmdm.exe"))
        shutil.rmtree(WORK + "-probe", ignore_errors=True)
        os.makedirs(WORK + "-probe", exist_ok=True)

    def test_a_negative_start_frame_is_refused_with_a_named_message(self):
        output = os.path.join(WORK + "-probe", "negative.json")
        process = run_mmdm("physics_probe", "--synthetic", "clamp", "--start", "-1",
                           "--frames", "1", "--output", output)
        self.assertNotEqual(0, process.returncode,
                            "physics_probe accepted --start -1:\n%s" % combined(process))
        fail_lines = [line for line in combined(process).splitlines()
                      if line.startswith("[FAIL] ")]
        self.assertEqual(["[FAIL] --start must not be negative"], fail_lines,
                         "the refusal message of the probe is styled differently from the other entry points (the probe has no --end, so it only names --start): %r"
                         % fail_lines)
        self.assertFalse(os.path.isfile(output), "it left a product behind after the refusal: %s" % output)
        print("[t73] physics_probe --start -1: rc=%d lines=%r product=%s"
              % (process.returncode, fail_lines[0], os.path.isfile(output)))

    def test_a_zero_start_frame_is_still_accepted(self):
        output = os.path.join(WORK + "-probe", "zero.json")
        process = run_mmdm("physics_probe", "--synthetic", "clamp", "--start", "0",
                           "--frames", "1", "--output", output)
        self.assertEqual(0, process.returncode,
                         "physics_probe refused --start 0 (the positive control went red):\n%s" % combined(process))
        self.assertTrue(os.path.isfile(output), "the positive control wrote no product to disk: %s" % output)
        print("[t73] physics_probe --start 0: rc=0 product %d bytes" % os.path.getsize(output))


if __name__ == "__main__":
    unittest.main(verbosity=2)
