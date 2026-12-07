#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：二进制编码与它的头部。两条编码走同一份表，同一个会话存成哪一种，读回来都是同一份会话。"""
import json
import re
import os
import struct
import subprocess
import sys
import unittest
import zlib

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t03-the-binary-encoding")
MMDM = product_exe.cli()
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
MAGIC = bytes([0x4D, 0x4D, 0x44, 0x4D, 0x50, 0x52, 0x4A, 0x00])
HEADER = 13
MARK = "[T03] "
#: 一个既不等于既定值、float32 又存得下的浮点：三分之一、负零、最小正规数与最大的有限值。
THIRD = 1.0 / 3.0
TINY = 1.1754944e-38
HUGE = 3.4028235e38
START = 10
#: 不有限的浮点在会话里的那个成员：两条编码、写与读都点名同一格。
NON_FINITE_PATH = "project.scene.models[0].motion.bone_tracks[0].keys[0].translation[0]"
#: 一个 float 装不下、但 double 装得下的数：算子的参数收得下，落盘时它已经是无穷。
OVERFLOWING = 1e40

SCRIPT = """
import json
import os
import zlib

import mmdm


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:400]}


def camera_reading():
    keys = []
    for row in (call("row_model")["data"] or {}).get("rows") or []:
        if row.get("kind") != "camera":
            continue
        for frame in row.get("key_frames") or []:
            key = call("camera_key", frame=frame)["data"] or {}
            if key.get("found") and "distance" in key:
                keys.append(key)
    return keys


def readings():
    state = call("state")["data"] or {}
    return {"digest": call("digest", scope="edit_data")["data"]["value"],
            "instances": state.get("instances"), "start_frame": state.get("start_frame"),
            "max_key_frame": state.get("max_key_frame"), "has_motion": state.get("has_motion"),
            "timeline": call("timeline")["data"],
            "rows": call("row_model")["data"]["rows_total"],
            "camera": camera_reading()}


def body_of(path):
    with open(path, "rb") as handle:
        raw = handle.read()
    return raw, zlib.decompress(raw[__HEADER__:])


def a_session():
    call("add_model", path=__MODEL__)
    call("add_model", path=__PENDULUM__)
    call("select_row", row="model:0")
    call("open_motion", path=__MOTION__)
    call("select_row", row="model:1")
    call("open_motion", path=__PENDULUM_MOTION__)
    call("open_camera", path=__CAMERA__)
    call("set_start_frame", frame=__START__)


out = {}
a_session()
out["before"] = readings()

text = call("save_project", path=__TEXT__, encoding="text")
binary = call("save_project", path=__BINARY__, encoding="binary")
out["text_answer"] = text
out["binary_answer"] = binary
call("open_project", path=__TEXT__)
out["from_text"] = readings()
call("open_project", path=__BINARY__)
out["from_binary"] = readings()
call("save_project", path=__TEXT_AGAIN__, encoding="text")
out["text_round_trip_is_the_same_bytes"] = open(__TEXT__, "rb").read() == open(__TEXT_AGAIN__, "rb").read()

raw, body = body_of(__BINARY__)
out["header"] = list(raw[:__HEADER__])
out["binary_bytes"] = len(raw)
out["text_bytes"] = len(open(__TEXT__, "rb").read())
out["body_bytes"] = len(body)
with open(__TEXT__, encoding="utf-8") as handle:
    out["text_format"] = json.load(handle)["format"]

# 同一个会话再存一次二进制：同一个构建、同样的输入，字节相同。
call("open_project", path=__TEXT__)
call("save_project", path=__BINARY_TWICE__, encoding="binary")
out["two_binary_saves_are_the_same_bytes"] = open(__BINARY__, "rb").read() == open(__BINARY_TWICE__, "rb").read()

# 名字与内容不一致的两个方向。
with open(__BINARY__, "rb") as source, open(__TEXT_IN_MMDM_NAME__, "wb") as target:
    target.write(source.read())
with open(__TEXT__, "rb") as source, open(__BINARY_IN_JSON_NAME__, "wb") as target:
    target.write(source.read())
out["binary_under_a_text_name"] = call("open_project", path=__TEXT_IN_MMDM_NAME__)["ok"]
out["text_under_a_binary_name"] = call("open_project", path=__BINARY_IN_JSON_NAME__)["ok"]

# 闭集之外的名字：一个字节都不写。
call("open_project", path=__BINARY__)
out["off_set"] = call("save_project", path=__NEVER__, encoding="yaml")
out["off_set_wrote_nothing"] = not __os_path_exists__(__NEVER__)

# 非常规浮点：三分之一、负零、最小正规数、最大的有限值。
call("new_project")
call("add_model", path=__PENDULUM__)
call("select_row", row="model:0")
call("motion_set_key", name=__BONE__, frame=3, translation=[__THIRD__, -0.0, __TINY__],
    rotation=[-0.0, __HUGE__, -__HUGE__, 1.0])
call("motion_set_key", name=__BONE__, frame=4, translation=[-0.0, -0.0, -0.0],
    rotation=[0.0, 0.0, 0.0, 1.0])
out["floats_before"] = call("digest", scope="edit_data")["data"]["value"]
out["float_save"] = call("save_project", path=__FLOATS__, encoding="binary")
floats_raw, floats_body = body_of(__FLOATS__)
out["float_bits"] = {"third": __THIRD_BITS__.hex(), "negative_zero": __NEGATIVE_ZERO_BITS__.hex(),
                     "tiny": __TINY_BITS__.hex(), "huge": __HUGE_BITS__.hex(),
                     "negative_zero_run": __NEGATIVE_RUN_BITS__.hex()}
out["float_bits_in_body"] = {name: (bytes.fromhex(bits) in floats_body)
                             for name, bits in out["float_bits"].items()}
call("open_project", path=__FLOATS__)
out["floats_after"] = call("digest", scope="edit_data")["data"]["value"]
call("save_project", path=__FLOATS_AGAIN__, encoding="binary")
out["float_resave_is_the_same_bytes"] = open(__FLOATS__, "rb").read() == open(__FLOATS_AGAIN__, "rb").read()

# 打开失败时，当前打开的那份工程一格都不动。
call("open_project", path=__BINARY__)
kept = {"project_path": (call("state")["data"] or {}).get("project_path"),
        "digest": call("digest", scope="edit_data")["data"]["value"]}
with open(__BINARY__, "rb") as handle:
    held = handle.read()
broken = {}
for name, mutate in (("compression", lambda raw: raw[:12] + bytes([7]) + raw[13:]),
                     ("cut", lambda raw: raw[:-20]),
                     ("tail", lambda raw: raw + b"zz"),
                     ("number", lambda raw: raw[:11] + bytes([(raw[11] + 1) % 256]) + raw[12:])):
    path = __BROKEN__ % name
    with open(path, "wb") as handle:
        handle.write(mutate(held))
    broken[name] = call("open_project", path=path)
out["broken"] = broken
out["kept_after_failures"] = {"project_path": (call("state")["data"] or {}).get("project_path"),
                              "digest": call("digest", scope="edit_data")["data"]["value"]}
out["kept"] = kept

# 不有限的浮点：两条编码在写的时候都拒绝，句子点名同一格。
call("new_project")
call("add_model", path=__PENDULUM__)
call("select_row", row="model:0")
call("motion_set_key", name=__BONE__, frame=0, translation=[__OVERFLOWING__, 0.0, 0.0])
out["non_finite"] = {
    "text": call("save_project", path=__NON_FINITE_TEXT__, encoding="text"),
    "binary": call("save_project", path=__NON_FINITE_BINARY__, encoding="binary")}
# 读的时候也拒绝：一份存好的二进制，正文里那一格换成 NaN 的位型，压回去。
call("new_project")
call("add_model", path=__PENDULUM__)
call("select_row", row="model:0")
call("motion_set_key", name=__BONE__, frame=0, translation=[__PLAIN_X__, 0.25, 0.125])
out["plain_save"] = call("save_project", path=__PLAIN__, encoding="binary")
with open(__PLAIN__, "rb") as handle:
    whole = handle.read()
header, body = whole[:__HEADER__], zlib.decompress(whole[__HEADER__:])
wanted = __PLAIN_BYTES__
out["plain_pattern_found"] = wanted in body
doctored = body.replace(wanted, __NAN_BITS__ + wanted[4:], 1)
with open(__NAN_FILE__, "wb") as handle:
    handle.write(header)
    handle.write(zlib.compress(doctored))
out["nan_file"] = call("open_project", path=__NAN_FILE__)

# 保存仍然全有或全无：目录不在时连目录都不建。
out["all_or_none"] = call("save_project", path=__NOWHERE__, encoding="binary")
out["all_or_none_kept_nothing"] = not __os_path_exists__(__NOWHERE__)

print(__MARK__ + json.dumps(out))
"""


def script_of():
    body = SCRIPT
    for name, value in (("__MODEL__", repr(MODEL)), ("__MOTION__", repr(MOTION)),
                        ("__PENDULUM__", repr(PENDULUM)), ("__PENDULUM_MOTION__", repr(PENDULUM_MOTION)),
                        ("__CAMERA__", repr(CAMERA)), ("__BONE__", repr("支点")),
                        ("__HEADER__", str(HEADER)), ("__START__", str(START)),
                        ("__OVERFLOWING__", repr(OVERFLOWING)),
                        ("__PLAIN_X__", repr(0.5)), ("__PLAIN_BYTES__", repr(struct.pack("<fff", 0.5, 0.25, 0.125))),
                        ("__NAN_BITS__", repr(struct.pack("<f", float("nan")))),
                        ("__NON_FINITE_TEXT__", repr(os.path.join(TMP, "non-finite.json"))),
                        ("__NON_FINITE_BINARY__", repr(os.path.join(TMP, "non-finite.mmdm"))),
                        ("__PLAIN__", repr(os.path.join(TMP, "plain.mmdm"))),
                        ("__NAN_FILE__", repr(os.path.join(TMP, "a-float-that-is-nan.mmdm"))),
                        ("__THIRD__", repr(THIRD)), ("__TINY__", repr(TINY)), ("__HUGE__", repr(HUGE)),
                        ("__THIRD_BITS__", repr(struct.pack("<f", THIRD))),
                        ("__NEGATIVE_ZERO_BITS__", repr(struct.pack("<f", -0.0))),
                        ("__TINY_BITS__", repr(struct.pack("<f", TINY))),
                        ("__HUGE_BITS__", repr(struct.pack("<f", HUGE))),
                        ("__NEGATIVE_RUN_BITS__", repr(struct.pack("<fff", -0.0, -0.0, -0.0))),
                        ("__os_path_exists__", "os.path.exists"),
                        ("__TEXT__", repr(os.path.join(TMP, "the-session.json"))),
                        ("__TEXT_AGAIN__", repr(os.path.join(TMP, "the-session-again.json"))),
                        ("__BINARY__", repr(os.path.join(TMP, "the-session.mmdm"))),
                        ("__BINARY_TWICE__", repr(os.path.join(TMP, "the-session-twice.mmdm"))),
                        ("__TEXT_IN_MMDM_NAME__", repr(os.path.join(TMP, "text-under-a-binary-name.mmdm"))),
                        ("__BINARY_IN_JSON_NAME__", repr(os.path.join(TMP, "binary-under-a-text-name.json"))),
                        ("__NEVER__", repr(os.path.join(TMP, "never-written.mmdm"))),
                        ("__FLOATS__", repr(os.path.join(TMP, "floats.mmdm"))),
                        ("__FLOATS_AGAIN__", repr(os.path.join(TMP, "floats-again.mmdm"))),
                        ("__BROKEN__", repr(os.path.join(TMP, "broken-%s.mmdm"))),
                        ("__NOWHERE__", repr(os.path.join(TMP, "no-such-directory", "x.mmdm"))),
                        ("__MARK__", repr(MARK))):
        body = body.replace(name, value)
    return body


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "binary-encoding.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_of())
    done = subprocess.run([MMDM, "python", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s" % (done.returncode, (done.stderr or done.stdout)[-1500:]))
    reading = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    if reading is None:
        raise AssertionError("the script printed no reading: %s" % (done.stderr or done.stdout)[-1500:])
    _RUN["run"] = reading
    return reading


_RUN = {}


def api_table():
    done = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("--api-json failed: %s" % (done.stderr or done.stdout)[-800:])
    return json.loads(done.stdout)


def non_finite_problems(reading):
    problems = []
    for name in ("text", "binary"):
        arm = reading["non_finite"][name]
        if arm["ok"]:
            problems.append("存成 %s 时接受了一个不有限的浮点" % name)
            continue
        if "not a finite float" not in arm["error"]:
            problems.append("存成 %s 的拒绝语没有说不有限：%r" % (name, arm["error"][:160]))
        if NON_FINITE_PATH not in arm["error"]:
            problems.append("存成 %s 的拒绝语没有点名那一格：%r" % (name, arm["error"][:160]))
    if not reading["plain_pattern_found"]:
        problems.append("那份干净的二进制正文里找不到要改的那三个数，判据什么也没测到")
    arm = reading["nan_file"]
    if arm["ok"]:
        problems.append("正文里带 NaN 的二进制被打开了：不有限的浮点进了会话")
    elif NON_FINITE_PATH not in arm["error"]:
        problems.append("读进来的拒绝语没有点名那一格：%r" % (arm["error"][:160],))
    return problems


def same_reading(left, right):
    keys = ("digest", "instances", "start_frame", "max_key_frame", "has_motion", "timeline", "rows", "camera")
    return [key for key in keys if left.get(key) != right.get(key)]


class TheBinaryEncodingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()
        cls.table = api_table()

    def test_the_same_session_reads_the_same_whichever_encoding_it_is_in(self):
        reading = self.reading
        for name in ("text_answer", "binary_answer"):
            self.assertTrue(reading[name]["ok"], "存盘被拒绝了：%r" % (reading[name]["error"],))
        self.assertEqual(same_reading(reading["before"], reading["from_text"]), [],
                         "文本存开之后的读数变了")
        self.assertEqual(same_reading(reading["before"], reading["from_binary"]), [],
                         "二进制存开之后的读数变了")
        self.assertEqual(same_reading(reading["from_text"], reading["from_binary"]), [],
                         "两条编码读回来的读数不一样")
        self.assertTrue(reading["text_round_trip_is_the_same_bytes"],
                        "文本 -> 二进制 -> 文本不是同一份字节")
        self.assertTrue(reading["two_binary_saves_are_the_same_bytes"],
                        "同一个会话两次存成二进制，字节不同")

    def test_the_header_names_the_encoding_before_the_body_starts(self):
        reading = self.reading
        header = bytes(reading["header"])
        self.assertEqual(header[:8], MAGIC, "二进制文件没有以魔数开头")
        self.assertEqual(header[8:12].hex(), reading["text_format"],
                         "头部里的格式号与文本包装层里的 format 不是同一个字符串")
        self.assertEqual(header[12], 1, "压缩号不是 zlib")
        self.assertGreater(reading["text_bytes"], 0)
        with open(os.path.join(TMP, "the-session.json"), "rb") as handle:
            self.assertEqual(handle.read(1), b"{", "文本文件的第一字节是 '{'，二进制头因此认不错")

    def test_either_encoding_opens_whatever_the_name_on_disk_says(self):
        self.assertTrue(self.reading["binary_under_a_text_name"], "文本名字下的二进制工程打不开")
        self.assertTrue(self.reading["text_under_a_binary_name"], "二进制名字下的文本工程打不开")

    def test_a_binary_is_smaller_because_defaults_take_no_bytes(self):
        reading = self.reading
        binary = reading["binary_bytes"]
        text = reading["text_bytes"]
        self.assertLess(binary * 2, text, "二进制 %d 字节，文本 %d 字节：既定值没有省下字节" % (binary, text))
        self.assertGreater(reading["body_bytes"], 0)

    def test_a_float_comes_back_bit_for_bit(self):
        reading = self.reading
        self.assertTrue(reading["float_save"]["ok"], reading["float_save"]["error"])
        missing = [name for name, found in reading["float_bits_in_body"].items() if not found]
        self.assertEqual(missing, [], "这些值的四位十六进制在正文里找不到：%r" % (missing,))
        self.assertEqual(reading["floats_before"], reading["floats_after"], "读回来的浮点改了会话的值")
        self.assertTrue(reading["float_resave_is_the_same_bytes"], "存 -> 开 -> 存不是同一份字节")

    def test_an_encoding_outside_the_closed_set_is_refused_before_a_byte_is_written(self):
        reading = self.reading
        self.assertFalse(reading["off_set"]["ok"], "闭集之外的编码名被接受了")
        self.assertIn("yaml", reading["off_set"]["error"], "拒绝语没有点名那个值")
        for name in ("binary", "text"):
            self.assertIn(name, reading["off_set"]["error"], "拒绝语没有点名闭集里的两个值")
        self.assertTrue(reading["off_set_wrote_nothing"], "被拒绝的那一次仍然写出了文件")

    def test_a_save_is_all_or_nothing_and_a_failed_open_keeps_the_project(self):
        reading = self.reading
        self.assertFalse(reading["all_or_none"]["ok"], "目录不在时存盘被接受了")
        self.assertTrue(reading["all_or_none_kept_nothing"], "被拒绝的那一次留下了东西")
        for name, answer in reading["broken"].items():
            self.assertFalse(answer["ok"], "坏掉的那一份（%s）被打开了" % name)
        self.assertEqual(reading["kept_after_failures"], reading["kept"],
                         "打开失败动了当前打开的那份工程")
        self.assertIn("format", reading["broken"]["number"]["error"], "格式号不同的拒绝语没有点名")

    def test_a_float_that_is_not_finite_is_refused_by_both_encodings(self):
        problems = non_finite_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_table_carries_the_version_its_one_source_declares(self):
        # 版本号的唯一来源是顶层 CMakeLists 的那个数；这里读它，而不是把某个号抄第二遍。
        with open(os.path.join(ROOT, "CMakeLists.txt"), encoding="utf-8") as handle:
            declared = re.search(r"set\(MMDM_API_VERSION\s+(\d+)\)", handle.read())
        self.assertIsNotNone(declared, "CMakeLists.txt declares no MMDM_API_VERSION")
        self.assertEqual(self.table.get("schema"), "mmdm.api/" + declared.group(1),
                         "the binary's schema does not carry the version CMakeLists declares")
        found = [one for one in self.table["operators"] if one["name"] == "save_project"]
        self.assertEqual(len(found), 1)
        params = {one["name"]: one for one in found[0]["params"]}
        self.assertIn("encoding", params, "save_project 没有 encoding 参数")
        self.assertEqual(params["encoding"]["values"], ["binary", "text"])
        self.assertEqual(params["encoding"]["type"], "text")
        self.assertFalse(params["encoding"]["required"], "encoding 成了必填参数")


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def doctored(self, change):
        reading = json.loads(json.dumps(the_run()))
        change(reading)
        return reading

    def test_a_binary_that_reads_differently_from_the_text_is_red(self):
        reading = self.doctored(lambda held: held["from_binary"].update({"digest": "0" * 64}))
        self.assertEqual(same_reading(reading["from_text"], reading["from_binary"]), ["digest"])

    def test_a_binary_that_is_not_smaller_is_red(self):
        reading = self.doctored(lambda held: held.update({"binary_bytes": held["text_bytes"]}))
        self.assertFalse(reading["binary_bytes"] * 2 < reading["text_bytes"])

    def test_a_float_that_lost_its_bits_is_red(self):
        reading = self.doctored(lambda held: held["float_bits_in_body"].update({"negative_zero": False}))
        self.assertTrue([name for name, found in reading["float_bits_in_body"].items() if not found])

    def test_a_binary_that_swallowed_a_nan_is_red(self):
        reading = self.doctored(lambda held: held["nan_file"].update({"ok": True, "error": ""}))
        self.assertTrue(non_finite_problems(reading), "读进一个 NaN 的读数被接受了")

    def test_a_save_that_writes_a_nan_is_red(self):
        reading = self.doctored(lambda held: held["non_finite"]["binary"].update({"ok": True, "error": ""}))
        self.assertTrue(non_finite_problems(reading), "把 NaN 写下去的读数被接受了")

    def test_a_header_that_names_another_format_is_red(self):
        reading = self.doctored(lambda held: held["header"].__setitem__(11, (held["header"][11] + 1) % 256))
        self.assertNotEqual(bytes(reading["header"])[8:12].hex(), reading["text_format"])


if __name__ == "__main__":
    unittest.main()
