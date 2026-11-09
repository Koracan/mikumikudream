#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04 的第八条：一条删键之后 row_model 与 evidence 立刻是删后的样子。

What this judges
----------------
一，同一条脚本里写完立刻读：行模型里命名的那些骨的那一帧进了 key_frames，evidence 的 bone_keys 多一条，
   产物那一份 sha256 换成写后那一份（写门是纯函数：值换了，产物就换）。
二，紧接着一条 motion_delete_key，不另起一次调用：key_frames 回到写前那一串，evidence 的 bone_keys 回到
   写前那一个数，产物 sha256 逐字节回到写前那一份（删一个键把值原样还回来，读数当场就跟上）。
三，这两问各问两次，答案逐字节相同。

This reads the product's own readings only: row_model 的 key_frames 与 evidence 的 bone_keys / product_sha256 /
product_bytes。

反证（只改判据这一侧的读数）：把删后的 key_frames 换回写后那一串、把删后的 evidence 换回写后那一份，
判据必须红并点名判什么、期望什么、拿到什么。

判不了什么
----------
- 不判撤销：一笔删键怎么记进撤销史是撤销那一族的事，这里只判删完读到的样子。
- 不判派生量什么时候算出来的：惰性不可见是决定，代价进诊断读数，不进判据。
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

from control_port_support import run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FRAME = 0
MOVED = "1.5,0,0"

SCRIPT = '''
import mmdm

FRAME = __FRAME__


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def keys_of(bone):
    rows = call("row_model")["data"]["rows"]
    for row in rows:
        if row["kind"] == "bone" and row["name"] == bone:
            return row["key_frames"]
    return None


def evidence():
    data = call("evidence")["data"]
    return {"bone_keys": data["evidence_bone_keys"], "bytes": data["product_bytes"],
            "sha256": data["product_sha256"]}


def reading(bone):
    return {"keys": keys_of(bone), "evidence": evidence()}


call("new_project")
call("add_model", path=__MODEL__)
call("set_frame", frame=FRAME)
bone = [row for row in call("row_model")["data"]["rows"] if row["kind"] == "bone"][0]["name"]
at_rest = reading(bone)
wrote = bool(call("motion_set_key", bone=bone, frame=FRAME, translation=__MOVED__).get("ok"))
after_the_write = reading(bone)
after_the_write_again = reading(bone)
deleted = bool(call("motion_delete_key", bone=bone, frame=FRAME).get("ok"))
after_the_delete = reading(bone)
after_the_delete_again = reading(bone)
result = {"bone": bone, "bones": len([row for row in call("row_model")["data"]["rows"]
                                      if row["kind"] == "bone"]),
          "wrote": wrote, "deleted": deleted, "at_rest": at_rest,
          "after_the_write": after_the_write, "after_the_write_again": after_the_write_again,
          "after_the_delete": after_the_delete, "after_the_delete_again": after_the_delete_again}
'''

CODE = SCRIPT.replace("__FRAME__", str(FRAME)).replace("__MODEL__", repr(MODEL)).replace("__MOVED__", repr(MOVED))

_ARM = []


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_arm():
    if _ARM:
        return _ARM[0]
    port = PortOnAHostWithNoWindow(label="t423-the-rows-follow-the-delete")
    try:
        answer = run_code(port.port, "import mmdm\n" + CODE)
        if answer.get("status") != "ok":
            raise AssertionError("the one script did not run: %s" % fold(json.dumps(answer)))
        arm = answer["result"]
    finally:
        port.close()
    _ARM.append(arm)
    return arm


def problems(arm):
    out = []
    if not arm["wrote"]:
        out.append("the write this criterion is about did not run: %r" % (arm["wrote"],))
    if not arm["deleted"]:
        out.append("the delete this criterion is about did not run: %r" % (arm["deleted"],))
    if out:
        return out
    if arm["at_rest"]["keys"]:
        out.append("the bone %r already carries a key at frame %d before this script writes one (%r): this"
                   " criterion would judge a row that could not move"
                   % (arm["bone"], FRAME, arm["at_rest"]["keys"]))
        return out
    if FRAME not in arm["after_the_write"]["keys"]:
        out.append("row_model after the write does not carry frame %d on %r (%r): the rows are not the rows of"
                   " the value the write left" % (FRAME, arm["bone"], arm["after_the_write"]["keys"]))
    if arm["after_the_write"]["evidence"]["bone_keys"] != arm["at_rest"]["evidence"]["bone_keys"] + 1:
        out.append("evidence after the write says %d bone key(s) where the value the write left carries %d:"
                   " the product is not the product of that value"
                   % (arm["after_the_write"]["evidence"]["bone_keys"],
                      arm["at_rest"]["evidence"]["bone_keys"] + 1))
    if arm["after_the_write"]["evidence"]["sha256"] == arm["at_rest"]["evidence"]["sha256"]:
        out.append("evidence after the write names the same product bytes as before the write (%s): the reading"
                   " is the old one" % str(arm["at_rest"]["evidence"]["sha256"])[:16])
    if arm["after_the_delete"]["keys"] != arm["at_rest"]["keys"]:
        out.append("row_model after the delete reads %r where the same document before the write read %r: the rows"
                   " did not follow the delete" % (arm["after_the_delete"]["keys"], arm["at_rest"]["keys"]))
    if arm["after_the_delete"]["evidence"]["bone_keys"] != arm["at_rest"]["evidence"]["bone_keys"]:
        out.append("evidence after the delete says %d bone key(s) where the same document before the write said %d:"
                   " the product reading did not follow the delete"
                   % (arm["after_the_delete"]["evidence"]["bone_keys"], arm["at_rest"]["evidence"]["bone_keys"]))
    if arm["after_the_delete"]["evidence"]["sha256"] != arm["at_rest"]["evidence"]["sha256"]:
        out.append("evidence after the delete names %s where the same document before the write named %s: the"
                   " product bytes did not follow the delete"
                   % (str(arm["after_the_delete"]["evidence"]["sha256"])[:16],
                      str(arm["at_rest"]["evidence"]["sha256"])[:16]))
    if arm["after_the_write_again"] != arm["after_the_write"]:
        out.append("the same two questions after the write answered two different things: %r then %r"
                   % (arm["after_the_write"], arm["after_the_write_again"]))
    if arm["after_the_delete_again"] != arm["after_the_delete"]:
        out.append("the same two questions after the delete answered two different things: %r then %r"
                   % (arm["after_the_delete"], arm["after_the_delete_again"]))
    return out


class TheRowsFollowTheDeleteTest(unittest.TestCase):
    """一与二：同一条脚本里，写完的读数是写后的、删完的读数是删后的（行模型与产物两份都算）。"""

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_rows_and_the_evidence_are_the_deleted_ones_at_once(self):
        self.assertEqual(problems(self.arm), [], "\n".join(problems(self.arm)))
        print("[T423] A: bone=%r rest=%r written=%r deleted=%r"
              % (self.arm["bone"], self.arm["at_rest"]["keys"], self.arm["after_the_write"]["keys"],
                 self.arm["after_the_delete"]["keys"]))
        print("[T423] B: product before=%s after the write=%s after the delete=%s"
              % (str(self.arm["at_rest"]["evidence"]["sha256"])[:16],
                 str(self.arm["after_the_write"]["evidence"]["sha256"])[:16],
                 str(self.arm["after_the_delete"]["evidence"]["sha256"])[:16]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，判据必须红并点名。"""

    def setUp(self):
        self.assertEqual(problems(the_arm()), [], "the control arm is not green: %s" % problems(the_arm()))

    def test_rows_that_stayed_on_the_written_value_are_red(self):
        arm = dict(the_arm())
        arm["after_the_delete"] = dict(arm["after_the_delete"])
        arm["after_the_delete"]["keys"] = arm["after_the_write"]["keys"]
        red = problems(arm)
        self.assertTrue(red, "rows that stayed on the written value are judged as the rows after the delete")
        self.assertIn("rows did not follow the delete", " | ".join(red))
        print("[T423] C: %s" % red[0][:240])

    def test_an_evidence_that_stayed_on_the_written_value_is_red(self):
        arm = dict(the_arm())
        arm["after_the_delete"] = dict(arm["after_the_delete"])
        arm["after_the_delete"]["evidence"] = arm["after_the_write"]["evidence"]
        red = problems(arm)
        self.assertTrue(red, "an evidence that stayed on the written value is judged as the one after the delete")
        self.assertIn("bone key", " | ".join(red))
        print("[T423] D: %s" % red[0][:240])

    def test_a_product_that_stayed_on_the_written_bytes_is_red(self):
        arm = dict(the_arm())
        arm["after_the_delete"] = dict(arm["after_the_delete"])
        arm["after_the_delete"]["evidence"] = dict(arm["after_the_write"]["evidence"])
        arm["after_the_delete"]["evidence"]["bone_keys"] = arm["at_rest"]["evidence"]["bone_keys"]
        red = problems(arm)
        self.assertTrue(red, "product bytes that stayed on the written value are judged as the deleted bytes")
        self.assertIn("product bytes did not follow the delete", " | ".join(red))
        print("[T423] E: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main()
