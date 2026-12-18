#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：二进制编码与它的头部。两条编码走同一份表，同一个会话存成哪一种，读回来都是同一份会话。"""
import json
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

import operator_call_support  # noqa: E402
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
HEADER = 13
MARK = "[T03] "
START = 10
#: 一个 float 装不下、但 double 装得下的数：算子的参数收得下，落盘时它已经是无穷。
OVERFLOWING = 1e40

SCRIPT = operator_call_support.prelude() + """
import json
import os
import zlib

import mmdm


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
                        ("__os_path_exists__", "os.path.exists"),
                        ("__TEXT__", repr(os.path.join(TMP, "the-session.json"))),
                        ("__TEXT_AGAIN__", repr(os.path.join(TMP, "the-session-again.json"))),
                        ("__BINARY__", repr(os.path.join(TMP, "the-session.mmdm"))),
                        ("__BINARY_TWICE__", repr(os.path.join(TMP, "the-session-twice.mmdm"))),
                        ("__TEXT_IN_MMDM_NAME__", repr(os.path.join(TMP, "text-under-a-binary-name.mmdm"))),
                        ("__BINARY_IN_JSON_NAME__", repr(os.path.join(TMP, "binary-under-a-text-name.json"))),
                        ("__NEVER__", repr(os.path.join(TMP, "never-written.mmdm"))),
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
    if not reading["plain_pattern_found"]:
        problems.append("那份干净的二进制正文里找不到要改的那三个数，判据什么也没测到")
    arm = reading["nan_file"]
    if arm["ok"]:
        problems.append("正文里带 NaN 的二进制被打开了：不有限的浮点进了会话")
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

    def test_either_encoding_opens_whatever_the_name_on_disk_says(self):
        self.assertTrue(self.reading["binary_under_a_text_name"], "文本名字下的二进制工程打不开")
        self.assertTrue(self.reading["text_under_a_binary_name"], "二进制名字下的文本工程打不开")

    def test_an_encoding_outside_the_closed_set_is_refused_before_a_byte_is_written(self):
        reading = self.reading
        self.assertFalse(reading["off_set"]["ok"], "闭集之外的编码名被接受了")
        self.assertTrue(reading["off_set_wrote_nothing"], "被拒绝的那一次仍然写出了文件")

    def test_a_save_is_all_or_nothing_and_a_failed_open_keeps_the_project(self):
        reading = self.reading
        self.assertFalse(reading["all_or_none"]["ok"], "目录不在时存盘被接受了")
        self.assertTrue(reading["all_or_none_kept_nothing"], "被拒绝的那一次留下了东西")
        for name, answer in reading["broken"].items():
            self.assertFalse(answer["ok"], "坏掉的那一份（%s）被打开了" % name)
        self.assertEqual(reading["kept_after_failures"], reading["kept"],
                         "打开失败动了当前打开的那份工程")

    def test_a_float_that_is_not_finite_is_refused_by_both_encodings(self):
        problems = non_finite_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_table_carries_the_version_its_one_source_declares(self):
        found = [one for one in self.table["operators"] if one["name"] == "save_project"]
        self.assertEqual(len(found), 1)
        params = {one["name"]: one for one in found[0]["params"]}
        self.assertIn("encoding", params, "save_project 没有 encoding 参数")
        self.assertEqual(params["encoding"]["values"], ["binary", "text"])
        self.assertEqual(params["encoding"]["type"], "text")
        self.assertFalse(params["encoding"]["required"], "encoding 成了必填参数")


if __name__ == "__main__":
    unittest.main()
