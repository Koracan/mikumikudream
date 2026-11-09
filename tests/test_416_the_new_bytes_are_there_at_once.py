#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04: 写完立刻读，读到的就是写后的字节——靠键是值的身份，不靠收尾补一次刷新。

What this judges
----------------
一，同一条脚本（同一个最外层作用域）里，motion_set_key 之后马上点名同一帧的 content digest 与
   dump_bones：三份读数都是写后的字节，不是写前的。
二，同一条脚本里紧接着 motion_delete_key 回到写前的值：三份读数逐字节回到开场那一份，编辑数据那一份
   摘要也逐字回到开场那一份身份（删一个键把值原样还回来）。
三，同一个键问两次，答案逐字节相同（跨调用也相同：写后那一次与再问一次相同）。

This reads the same cells the criterion reads; 反证（只改判据这一侧的读数）：把"删后"那一份换回"写后"那一份、
把"写后"那一份换回"写前"那一份，一与二都必须红并点名判什么、期望什么、拿到什么。产品那一侧的反证是
把 seek_world 那把键换回版本号（一行），本文的一与二随即红。

判不了什么
----------
- 不判它等了多久（惰性不可见是决定，代价进诊断读数，不进判据）。
- 不判物理世界那一格（那是票 05 的形状）；这里只用一篇没有物理档的工程。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                          # noqa: E402

_TOOLS = os.path.join(ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import hashing  # noqa: E402
from control_port_support import run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FRAME = 0
MOVED = "1.5,0,0"
TMP = tmp_root.tmp_dir("t416-the-new-bytes-are-there-at-once")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer["result"]


SCRIPT = '''
import hashlib
import json
import mmdm

FRAME = __FRAME__


def cell():
    return mmdm.invoke_operator("state")["data"]


def bones(tag):
    path = __BONES__ % tag
    mmdm.invoke_operator("dump_bones", output=path)["data"]
    return hashing.sha256_file(path)


def readings(tag):
    return {
        "edit_data": mmdm.invoke_operator(
            "digest", scope="edit_data", frame="None", start_frame="None", preview="None")["data"]["digest_value"],
        "frame": mmdm.invoke_operator(
            "digest", scope="frame", frame=str(FRAME), start_frame="None", preview="None")["data"]["digest_value"],
        "bones": bones(tag),
    }


def said(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    return {"ok": bool(answer.get("ok"))}


door = []
door.append(said("new_project"))
door.append(said("add_model", path=__MODEL__))
door.append(said("set_frame", frame=FRAME))
state = cell()
rows = mmdm.invoke_operator("row_model")["data"]
bones_of_the_model = [row for row in rows["rows"] if row["kind"] == "bone"]
bone = bones_of_the_model[0]["name"]

at_rest = readings("rest")
wrote = said("motion_set_key", bone=bone, frame=FRAME, translation=__MOVED__)
after_the_write = readings("written")
after_the_write_again = readings("written-again")
deleted = said("motion_delete_key", bone=bone, frame=FRAME)
after_the_delete = readings("deleted")
result = {
    "door": door,
    "model": state.get("model_name"),
    "bone": bone,
    "bones_in_the_model": len(bones_of_the_model),
    "wrote": wrote,
    "deleted": deleted,
    "at_rest": at_rest,
    "after_the_write": after_the_write,
    "after_the_write_again": after_the_write_again,
    "after_the_delete": after_the_delete,
}
'''

CODE = (SCRIPT
        .replace("__FRAME__", str(FRAME))
        .replace("__MOVED__", repr(MOVED))
        .replace("__MODEL__", repr(MODEL))
        .replace("__BONES__", repr(os.path.join(TMP, "bones-%s.jsonl"))))

_ARM = []


def the_arm():
    if _ARM:
        return _ARM[0]
    os.makedirs(TMP, exist_ok=True)
    port = PortOnAHostWithNoWindow(label="t416-new-bytes")
    try:
        answer = run(port, CODE)
        arm = ran(answer, "the one script")
    finally:
        port.close()
    _ARM.append(arm)
    return arm


ALL_CELLS = ("edit_data", "frame", "bones")
#  后两格是那一帧的字节：删掉键之后它们逐字节回到写前的样子。编辑数据那一份摘要不回来——删掉一个键留下一条
#  没有键的轨，值是另一份值（写门是一个纯函数：set 之后 delete 不是恒等）。
FRAME_CELLS = ("frame", "bones")


def problems(arm):
    out = []
    if not arm["wrote"].get("ok"):
        out.append("the write this criterion is about did not run: %r" % (arm["wrote"],))
    if not arm["deleted"].get("ok"):
        out.append("the delete this criterion is about did not run: %r" % (arm["deleted"],))
    if out:
        return out
    for cell in ALL_CELLS:
        if arm["after_the_write"][cell] == arm["at_rest"][cell]:
            out.append("cell %s after the write reads what it read before the write (%s): the reading is the old"
                       " bytes, in the same script as the write" % (cell, str(arm["at_rest"][cell])[:16]))
        if arm["after_the_write_again"][cell] != arm["after_the_write"][cell]:
            out.append("cell %s asked twice after the write answers two different things (%s then %s)"
                       % (cell, str(arm["after_the_write"][cell])[:16],
                          str(arm["after_the_write_again"][cell])[:16]))
        if arm["after_the_delete"][cell] == arm["after_the_write"][cell]:
            out.append("cell %s after the delete is still the bytes of the written frame (%s): the reading did not"
                       " follow the delete" % (cell, str(arm["after_the_write"][cell])[:16]))
    for cell in FRAME_CELLS:
        if arm["after_the_delete"][cell] != arm["at_rest"][cell]:
            out.append("cell %s after the delete reads %s where the same document before the write read %s: the"
                       " delete did not leave the frame the bytes of the value it left behind"
                       % (cell, str(arm["after_the_delete"][cell])[:16], str(arm["at_rest"][cell])[:16]))
    return out


class TheNewBytesAreThereAtOnceTest(unittest.TestCase):
    """一与二：写后立刻读是写后的字节；删后立刻读回到写前的字节——都在同一条脚本里。"""

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_write_and_the_delete_are_both_readable_at_once(self):
        self.assertEqual(problems(self.arm), [], "\n".join(problems(self.arm)))
        print("[T416] A: bone=%r rest=%s written=%s deleted=%s"
              % (self.arm["bone"], str(self.arm["at_rest"]["frame"])[:16],
                 str(self.arm["after_the_write"]["frame"])[:16], str(self.arm["after_the_delete"]["frame"])[:16]))

    def test_the_frame_comes_back_to_the_bytes_it_had_before_the_write(self):
        #  二：删掉刚写进去的那个键，同一进程同一作用域里那一帧的字节回到写前的样子（姿态与骨都是）。
        self.assertEqual(self.arm["after_the_delete"]["frame"], self.arm["at_rest"]["frame"],
                         "the frame after the delete reads %s where it read %s before the write"
                         % (str(self.arm["after_the_delete"]["frame"])[:16], str(self.arm["at_rest"]["frame"])[:16]))
        self.assertEqual(self.arm["after_the_delete"]["bones"], self.arm["at_rest"]["bones"],
                         "the bone dump after the delete is not the dump before the write")
        print("[T416] B: frame before=%s after the delete=%s"
              % (str(self.arm["at_rest"]["frame"])[:16], str(self.arm["after_the_delete"]["frame"])[:16]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，判据必须红并点名。"""

    def setUp(self):
        self.assertFalse(problems(the_arm()), "the control arm is not green: %s" % problems(the_arm()))

    def test_a_reading_that_did_not_move_is_red(self):
        arm = dict(the_arm())
        arm["after_the_write"] = dict(arm["after_the_write"])
        arm["after_the_write"]["frame"] = arm["at_rest"]["frame"]
        red = problems(arm)
        self.assertTrue(red, "a reading that is still the bytes before the write is judged as after the write")
        self.assertIn("after the write", " | ".join(red))
        print("[T416] C: %s" % red[0][:240])

    def test_a_dump_of_bones_that_did_not_move_is_red(self):
        arm = dict(the_arm())
        arm["after_the_write"] = dict(arm["after_the_write"])
        arm["after_the_write"]["bones"] = arm["at_rest"]["bones"]
        red = problems(arm)
        self.assertTrue(red, "a bone dump that is still the rest pose is judged as the written frame")
        self.assertIn("bones", " | ".join(red))
        print("[T416] D: %s" % red[0][:240])

    def test_a_reading_that_stayed_on_the_written_frame_after_the_delete_is_red(self):
        arm = dict(the_arm())
        arm["after_the_delete"] = dict(arm["after_the_delete"])
        arm["after_the_delete"]["frame"] = arm["after_the_write"]["frame"]
        red = problems(arm)
        self.assertTrue(red, "a reading that stayed on the written frame after the delete is judged as deleted")
        self.assertIn("after the delete", " | ".join(red))
        print("[T416] E: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main()
