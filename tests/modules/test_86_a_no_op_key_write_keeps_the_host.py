#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次把键写成它已经是的值：答 None，值不动，宿主还活着。

这一条兜住的是一个只有进程被真的跑起来才看得见的缺陷：那条分支答 ok 却不带值，调用方解了空的可选值。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                                  # noqa: E402
import tmp_root                                               # noqa: E402
from control_port_support import run_code                      # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

TMP = tmp_root.tmp_dir("t486-a-no-op-key-write")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "\u652f\u70b9"
MARK = "[T486] "

SCRIPT = operator_call_support.prelude() + """
import json


call("new_project")
call("new_project")
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
out = {}
first = call("motion_set_key", name=__BONE__, frame=7, translation=[0.25, 0.0, 0.0])
out["first"] = first
out["digest_after_first"] = call("digest", scope="edit_data")["data"]
call("push_checkpoint", label="first")
out["history_after_first"] = call("history")["data"]
second = call("motion_set_key", name=__BONE__, frame=7, translation=[0.25, 0.0, 0.0])
out["second"] = second
out["digest_after_second"] = call("digest", scope="edit_data")["data"]
out["history_after_second"] = call("history")["data"]
call("push_checkpoint", label="second")
out["history_after_second_push"] = call("history")["data"]
out["still_here"] = call("timeline")["data"]
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


class AKeyWrittenAsItAlreadyStandsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t486-door")
        script = SCRIPT.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(BONE))
        script = script.replace("__MARK__", repr(MARK))
        answer = run_code(cls.host.port, script)
        cls.answer = answer
        cls.reading = None
        if answer.get("status") == "ok":
            for line in (answer.get("stdout") or "").splitlines():
                if line.startswith(MARK):
                    cls.reading = json.loads(line[len(MARK):])

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def test_the_host_survives_the_write_that_changes_nothing(self):
        self.assertEqual(self.answer.get("status"), "ok", fold(json.dumps(self.answer)))
        self.assertIsNotNone(self.reading, "脚本没有打出读数那一行: %s" % fold(json.dumps(self.answer)))

    def test_the_second_write_answers_none_and_writes_nothing(self):
        second = self.reading["second"]
        self.assertTrue(second["ok"], fold(json.dumps(second)))
        self.assertIsNone(second["data"], fold(json.dumps(second)))
        self.assertEqual(self.reading["digest_after_second"], self.reading["digest_after_first"],
                         "一次不写值的调用改了编辑数据")
        self.assertEqual(self.reading["history_after_second"], self.reading["history_after_first"],
                         "一次不写值的调用动了撤销历史")

    def test_the_value_stands_where_it_stood(self):
        self.assertGreaterEqual(self.reading["history_after_first"]["depth"], 1,
                                "第一笔写键没有压成撤销格：%r" % (self.reading["history_after_first"],))
        self.assertEqual(self.reading["history_after_second_push"], self.reading["history_after_first"],
                         "一次不写值的调用不压撤销格")
        self.assertEqual(self.reading["digest_after_second"], self.reading["digest_after_first"],
                         "一次不写值的调用改了编辑数据")
        self.assertEqual(self.reading["still_here"]["max_key_frame"], 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
