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
    return ["%s@%d 的插值块 byte 63 = %d（记录偏移 %d / 字节偏移 %d）"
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
        raise AssertionError("inspect 失败了（rc=%d）：\n%s" % (process.returncode, combined(process)))
    document = json.loads(process.stdout)
    return [warning["code"] for warning in document["warnings"]]


def bake(product_dir, model, motion, start, end):
    args = ["bake", "--model", model, "--output-dir", product_dir,
            "--start", str(start), "--end", str(end)]
    if motion:
        args += ["--motion", motion]
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("bake 失败了（rc=%d）：\n%s" % (process.returncode, combined(process)))
    stem = os.path.splitext(os.path.basename(model))[0]
    return os.path.join(product_dir, stem + "_baked.vmd")


class FixtureCarriesANonZeroPhysicsByteTest(unittest.TestCase):
    """A 面之一：样机里真的有一个 byte 63 非 0 的骨键，且读->写逐字节交还。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（找过：%s）。取回：mise run build"
                                    % os.path.join(ROOT, "build", "mmdm.exe"))
        if not os.path.isfile(IO_SELFTEST):
            raise unittest.SkipTest("没有 build/mmdm_io_selftest.exe（找过：%s）。取回：mise run build"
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
                        "content-rich.vmd 的 %d 个骨键里没有一个 byte 63 非 0 —— 这条往返判据没有载体\n"
                        "byte 63 的取值分布：%r"
                        % (len(entries), sorted({entry["value"] for entry in entries})))
        print("[t73] content-rich.vmd 骨键 %d 个，byte 63 非 0 的 %d 个，值 %r（首个 %s@%d 偏移 %d）"
              % (len(entries), len(non_zero), sorted({entry["value"] for entry in non_zero}),
                 non_zero[0]["name"], non_zero[0]["frame"], non_zero[0]["byte63_offset"]))

    def test_read_then_write_returns_that_byte_byte_for_byte(self):
        self.assertIn("content-rich.vmd: file level read then write is byte for byte", self.proc.stdout,
                      "mmdm_io_selftest 没有报告文件级往返逐字节相同：\n%s" % self.proc.stdout[-4000:])
        self.assertTrue(os.path.isfile(self.roundtrip), "自检没有落盘重编码结果：%s" % self.roundtrip)
        source = read_bytes(self.source)
        again = read_bytes(self.roundtrip)
        self.assertEqual(source, again,
                         "content-rich.vmd 读->写不是逐字节相同：源 %d 字节 / 写回 %d 字节，首差字节 %d"
                         % (len(source), len(again), first_difference(source, again)))
        non_zero = [entry for entry in byte63_entries(self.source) if entry["value"] != 0]
        for entry in non_zero:
            at = entry["byte63_offset"]
            self.assertNotEqual(0, source[at])
            self.assertEqual(source[at], again[at],
                             "%s@%d 的字节偏移 %d：源 0x%02x / 写回 0x%02x"
                             % (entry["name"], entry["frame"], at, source[at], again[at]))
        print("[t73] content-rich.vmd 读->写 %d 字节 cmp=identical；其中 byte 63 非 0 的键 %d 个全部原值交还"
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
                            "把 %s@%d 的 byte 63 改成 0，字节流却没变" % (entry["name"], entry["frame"]))
        print("[t73] 反证：%s@%d 字节偏移 %d 由 0x%02x 改成 0x00，逐字节比对在同一个偏移上红"
              % (entry["name"], entry["frame"], entry["byte63_offset"], entry["value"]))


class BakedProductsWriteZeroThereTest(unittest.TestCase):
    """A 面之二：烘焙产物的每一个骨键（物理骨与非物理骨）在那个字节上都是 0。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（找过：%s）。取回：mise run build"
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
            self.assertTrue(entries, "%s 一个骨键都没有" % product)
            problems += ["%s：%s" % (os.path.basename(product), line)
                         for line in byte63_problem_lines(product)]
            stats.append((os.path.basename(product), len(entries),
                          sorted({entry["value"] for entry in entries})))
        self.assertEqual([], problems,
                         "烘焙产物里有键在那个字节上不是 0（写侧本应恒 0）：\n" + "\n".join(problems))
        print("[t73] 烘焙产物 byte 63 全 0（骨键数, 取值集合）：%r" % (stats,))

    def test_the_physics_and_the_non_physics_keys_are_both_watched(self):
        entries = byte63_entries(self.drop_product)
        physics = [entry for entry in entries if entry["name"] in self.physics_bones]
        others = [entry for entry in entries if entry["name"] not in self.physics_bones]
        self.assertTrue(physics, "产物里没有物理骨 %r 的键：%r"
                        % (sorted(self.physics_bones), sorted({e["name"] for e in entries})))
        self.assertTrue(others, "产物里没有非物理骨的键：%r" % sorted({e["name"] for e in entries}))
        self.assertEqual([], [e for e in physics if e["value"] != 0], "the keys of a physics bone carry a non-zero byte 63")
        self.assertEqual([], [e for e in others if e["value"] != 0], "the keys of a non-physics bone carry a non-zero byte 63")
        print("[t73] single-body-drop_baked.vmd：物理骨键 %d（%r）/ 非物理骨键 %d（%r），byte 63 全 0"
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
        self.assertEqual(1, len(problems), "手改一个键的 byte 63 之后判据报的不是一条：%r" % problems)
        self.assertIn(entry["name"], problems[0])
        self.assertIn("byte 63 = 7", problems[0])
        print("[t73] 反证：手改 %s@%d 的 byte 63 为 7 后同一判据红：%s"
              % (entry["name"], entry["frame"], problems[0]))


class ThePerFileWarningIsGoneTest(unittest.TestCase):
    """A 面之三：那条对每份含骨轨文件都一样的警告不再发，其它 VMD 警告照旧。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（找过：%s）。取回：mise run build"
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
                         "那条逐文件的字节警告还在发：%r" % codes)
        print("[t73] content-rich.vmd 装载警告码：%r" % codes)

    def test_the_other_vmd_warnings_still_fire(self):
        codes = inspect_warning_codes(CONTENT_PMX, self.mutated)
        self.assertIn("vmd.bone_name_not_cp932", codes,
                      "停掉那条警告时把别的 VMD 警告一起删掉了：%r" % codes)
        print("[t73] 改名后的 content-rich.vmd 装载警告码：%r" % codes)


class ProbeRefusesANegativeStartFrameTest(unittest.TestCase):
    """B 面：命令行探针与其余四个入口一致地拒绝负的起始帧。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("没有 build/mmdm.exe（找过：%s）。取回：mise run build"
                                    % os.path.join(ROOT, "build", "mmdm.exe"))
        shutil.rmtree(WORK + "-probe", ignore_errors=True)
        os.makedirs(WORK + "-probe", exist_ok=True)

    def test_a_negative_start_frame_is_refused_with_a_named_message(self):
        output = os.path.join(WORK + "-probe", "negative.json")
        process = run_mmdm("physics_probe", "--synthetic", "clamp", "--start", "-1",
                           "--frames", "1", "--output", output)
        self.assertNotEqual(0, process.returncode,
                            "physics_probe 接受了 --start -1：\n%s" % combined(process))
        fail_lines = [line for line in combined(process).splitlines()
                      if line.startswith("[FAIL] ")]
        self.assertEqual(["[FAIL] --start must not be negative"], fail_lines,
                         "探针的拒绝消息与其余入口的风格不同（探针没有 --end，所以只点名 --start）：%r"
                         % fail_lines)
        self.assertFalse(os.path.isfile(output), "拒绝之后还留下了产物：%s" % output)
        print("[t73] physics_probe --start -1：rc=%d 行=%r 产物=%s"
              % (process.returncode, fail_lines[0], os.path.isfile(output)))

    def test_a_zero_start_frame_is_still_accepted(self):
        output = os.path.join(WORK + "-probe", "zero.json")
        process = run_mmdm("physics_probe", "--synthetic", "clamp", "--start", "0",
                           "--frames", "1", "--output", output)
        self.assertEqual(0, process.returncode,
                         "physics_probe 拒绝了 --start 0（正控红了）：\n%s" % combined(process))
        self.assertTrue(os.path.isfile(output), "正控没有落盘产物：%s" % output)
        print("[t73] physics_probe --start 0：rc=0 产物 %d 字节" % os.path.getsize(output))


if __name__ == "__main__":
    unittest.main(verbosity=2)
