#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19 的反证：同一份编辑数据，两条前门交出来的摘要是同一份值；改过一个字符的值必红。

两条前门：

一、无窗口宿主上那一条会话（tests/test_341 的五条括号）：第一次点名交出一个 sha256。
二、命令行那一趟 timeline_dump：它自己交出的 edit_before_sha256 是同一条读数在另一条前门上的脸。

判什么

一、两处交出的是同一份值（逐位相同），而"同一份编辑数据"由两处都读同一份资产回答。
二、反证（改答案里的值）：把那一趟 dump 的值改掉一个十六进制字符，同一条判据必红并点名两边的值。

判不了什么

- 不判算一份摘要用了多久（省下的钱要 bench 去记）。
- 不判"记忆化之后算法没变"：值的契约由 test_121 与既有的字节判据守着。
- 不判窗口那一路（这一族都在无窗口宿主与命令行上跑）。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                        # noqa: E402
import tmp_root                                            # noqa: E402
import test_341_the_edit_digest_is_computed_once_per_version as once  # noqa: E402

TMP = tmp_root.tmp_dir("t343-the-digest-memory")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_ARMS = {}


def the_session_arm():
    if "records" not in _ARMS:
        _ARMS["records"] = once.an_arm("t343-the-digest-memory")
    return _ARMS["records"]


def dump_of():
    """一趟 timeline_dump：它自己交出的 edit_before_sha256。"""
    path = os.path.join(TMP, "dump.json")
    os.makedirs(TMP, exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    env = dict(os.environ)
    for name in once.INJECTIONS:
        env.pop(name, None)
    proc = subprocess.run([CLI, "timeline_dump", "--output", path,
                           "--model", ground_truth.require_miku(), "--motion", ground_truth.require_lamb()],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the timeline dump did not run (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return {"stderr": proc.stderr or "", "log": list(data.get("log") or []),
            "value": data.get("edit_before_sha256"), "path": path}


_DUMPS = {}


def the_dump():
    if "dump" not in _DUMPS:
        _DUMPS["dump"] = dump_of()
    return _DUMPS["dump"]


def value_problems(dump, session):
    """两条前门交出的必须是同一份值：它判的是"同一份字节一份摘要"，不是某一趟自己说的数。"""
    problems = []
    here, there = dump.get("value"), session
    for where, value in (("the dump", here), ("the session", there)):
        if not isinstance(value, str) or not HEX64.match(value):
            problems.append("%s handed over %r where the digest of the edit data is a sha256 (64 lowercase hex"
                            " digits)" % (where, value))
    if problems:
        return problems
    if here != there:
        problems.append("the dump handed over %s and the session handed over %s for the same edit data: one"
                        " digest of one version cannot be two values" % (here, there))
    return problems


class TheTwoFrontsHandOverOneValueTest(unittest.TestCase):
    """一、二：两处同一份值；改坏一个字符必红并点名两边的值。"""

    def test_the_dump_hands_over_the_value_the_session_remembered(self):
        session = the_session_arm()
        self.assertTrue(session, "the session arm ran no bracket at all, so there is no value to compare")
        dump = the_dump()
        self.assertEqual(value_problems(dump, session[0]["value"]), [], "\n".join(value_problems(dump, session[0]["value"])))
        print("[T343] A: the dump's edit_before_sha256 = %s (the session's own first naming)"
              % str(dump["value"])[:16])

    def test_a_dump_that_hands_over_another_value_is_red(self):
        session = the_session_arm()
        dump = the_dump()
        self.assertEqual(value_problems(dump, session[0]["value"]), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        doctored = json.loads(json.dumps(dump))
        value = str(dump.get("value"))
        if not HEX64.match(value):
            raise AssertionError("this arm cannot change a digit of %r: the dump handed over no sha256" % (value,))
        doctored["value"] = value[:-1] + ("0" if value[-1] != "0" else "1")
        red = value_problems(doctored, session[0]["value"])
        self.assertTrue(red, "a dump that hands over another digest of the same edit data is still judged as the"
                             " same value")
        self.assertIn(doctored["value"], " ".join(red))
        self.assertIn(value, " ".join(red), "the red does not carry the value the product really handed over")
        print("[T343] B: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
