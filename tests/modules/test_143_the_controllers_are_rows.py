#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行模型里没有链行：链的目标与极向量各是控制器那一组里的一行。

一条链不再出两行（目标、开关）。骨仍然只有它自己那一行，一根骨一行；链的非骨控制器 —— 目标是控制器的那种链，
以及每一档极向量 —— 在控制器那一组里各有一行，身份是计划里的名字。落在控制器行上的 Return 写的就是那条链的
那一格（目标或极向量），走 ik_set_key 同一个写门；开关不是行，是属性面板上的一格（另一个模块量那一格）。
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

import operator_call_support                                 # noqa: E402
import tmp_root                                              # noqa: E402
from control_port_support import run_code                      # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow    # noqa: E402

TMP = tmp_root.tmp_dir("t4143-controllers-are-rows")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
MARK = "[T143] "

GOAL = "left_arm_ik"
POLE = "left_elbow_pole"
SPINE = "\u30bb\u30f3\u30bf\u30fc"
GOAL_FRAME = 0
POLE_FRAME = 3
MORPH = "\u307e\u3070\u305f\u304d"
MULTI_FRAME = 2

SCRIPT = operator_call_support.prelude() + """
import json


def rows():
    return call("row_model")["data"] or []


def row_of(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return {key: row.get(key) for key in ("identity", "kind", "name", "level", "parent", "key_frames")}
    return {}


def chain_named(name):
    for chain in call("ik_chains")["data"] or []:
        if chain.get("name") == name:
            return chain
    return {}


out = {}
call("new_project")
call("add_model", path=__ARMS__)
model_rows = call("row_model")["data"] or []
bone_rows = [row for row in model_rows if row.get("kind") == "bone"]
out["bone_rows"] = len(bone_rows)
out["distinct_bone_identities"] = len({row.get("identity") for row in bone_rows})
out["distinct_bone_names"] = len({row.get("name") for row in bone_rows})
out["bones"] = ((call("state")["data"] or {}).get("model") or {}).get("bones")
out["goal_row_identity"] = row_of("controller", __GOAL__).get("identity")
out["pole_row_identity"] = row_of("controller", __POLE__).get("identity")
out["goal_bone_row"] = row_of("bone", __GOAL__)

# 落键：控制器行上的 Return 写这条链的那一格。
out["select_goal"] = call("select_row", row=out["goal_row_identity"])
out["keypose_goal"] = call("keypose", frame=__GOAL_FRAME__)
out["goal_row_after"] = row_of("controller", __GOAL__)
out["goal_key"] = call("motion_key", name=__GOAL__, frame=__GOAL_FRAME__)
out["goal_chain_after"] = chain_named(__GOAL__)
out["select_pole"] = call("select_row", row=out["pole_row_identity"])
out["keypose_pole"] = call("keypose", frame=__POLE_FRAME__)
out["pole_row_after"] = row_of("controller", __POLE__)
out["pole_key"] = call("motion_key", name=__POLE__, frame=__POLE_FRAME__)
out["goal_row_after_pole"] = row_of("controller", __GOAL__)
out["chain_after_pole"] = chain_named(__GOAL__)

# 一次 _delete_key 跨骨与 morph 两行仍是一步撤销：删键那一侧随链行一起去掉了两档写门，骨与 morph 两档还在。
call("motion_set_key", name=__SPINE__, frame=__MULTI_FRAME__, translation=[0.0, 0.0, 0.0])
call("motion_set_morph_key", morph=__MORPH__, frame=__MULTI_FRAME__, weight=0.5)
out["multi_bone_before"] = row_of("bone", __SPINE__)
out["multi_morph_before"] = row_of("morph", __MORPH__)
call("_select_key", row=out["multi_bone_before"].get("identity") or "", frame=__MULTI_FRAME__)
call("_select_key", row=out["multi_morph_before"].get("identity") or "", frame=__MULTI_FRAME__, mode="add")
call("push_checkpoint", label="before the delete")
out["multi_state_before"] = {"history": call("history")["data"] or {},
                             "edit_identity": (call("_appearance")["data"] or {}).get("edit_identity")}
out["multi_delete"] = call("_delete_key")
call("push_checkpoint", label="after the delete")
out["multi_state_after"] = {"history": call("history")["data"] or {},
                            "edit_identity": (call("_appearance")["data"] or {}).get("edit_identity")}
out["multi_bone_after"] = row_of("bone", __SPINE__)
out["multi_morph_after"] = row_of("morph", __MORPH__)
out["multi_undo"] = call("undo")
out["multi_state_undone"] = {"history": call("history")["data"] or {},
                             "edit_identity": (call("_appearance")["data"] or {}).get("edit_identity")}
out["multi_bone_undone"] = row_of("bone", __SPINE__)
out["multi_morph_undone"] = row_of("morph", __MORPH__)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class TheControllersAreRowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t4143-controllers")
        script = (SCRIPT.replace("__ARMS__", repr(ARMS)).replace("__MARK__", repr(MARK))
                  .replace("__GOAL__", repr(GOAL)).replace("__POLE__", repr(POLE))
                  .replace("__GOAL_FRAME__", str(GOAL_FRAME)).replace("__POLE_FRAME__", str(POLE_FRAME))
                  .replace("__SPINE__", repr(SPINE)).replace("__MORPH__", repr(MORPH))
                  .replace("__MULTI_FRAME__", str(MULTI_FRAME)))
        cls.answer = run_code(cls.host.port, script)
        cls.reading = None
        if cls.answer.get("status") == "ok":
            for line in (cls.answer.get("stdout") or "").splitlines():
                if line.startswith(MARK):
                    cls.reading = json.loads(line[len(MARK):])

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def read(self):
        self.assertEqual(self.answer.get("status"), "ok", fold(self.answer))
        self.assertIsNotNone(self.reading, "脚本没有打出读数那一行: %s" % fold(self.answer))
        return self.reading

    def test_one_row_per_bone_and_no_second_row_for_a_chain(self):
        reading = self.read()
        self.assertEqual(reading["bone_rows"], reading["bones"],
                         "一根骨一行：骨行数与骨架一样多: %r / bones %r"
                         % (reading["bone_rows"], reading["bones"]))
        self.assertEqual(reading["distinct_bone_identities"], reading["bone_rows"],
                         "骨行身份重号: %r" % (reading,))
        self.assertEqual(reading["distinct_bone_names"], reading["bone_rows"],
                         "一根骨出了不止一行: %r" % (reading,))
        self.assertEqual(reading["goal_bone_row"], {},
                         "链又占了一条骨行: %r" % (reading["goal_bone_row"],))

    def test_a_pole_row_writes_the_pole_of_its_chain(self):
        reading = self.read()
        self.assertTrue(reading["select_pole"].get("ok"), fold(reading["select_pole"]))
        self.assertTrue(reading["keypose_pole"].get("ok"), fold(reading["keypose_pole"]))
        self.assertEqual(len(reading["pole_key"].get("data") or []), 1,
                         "Return 没有把极向量键写到它自己那条控制器轨上: %s" % fold(reading["pole_key"]))
        self.assertEqual(reading["pole_row_after"].get("key_frames"), [POLE_FRAME],
                         "写下的极向量键在它自己那一行上: %s" % fold(reading["pole_row_after"]))

    def test_a_goal_row_writes_the_goal_of_its_chain(self):
        reading = self.read()
        self.assertTrue(reading["select_goal"].get("ok"), fold(reading["select_goal"]))
        self.assertTrue(reading["keypose_goal"].get("ok"), fold(reading["keypose_goal"]))
        self.assertEqual(len(reading["goal_key"].get("data") or []), 1,
                         "Return 没有把目标键写到它自己那条控制器轨上: %s" % fold(reading["goal_key"]))
        self.assertEqual(reading["goal_row_after"].get("key_frames"), [GOAL_FRAME],
                         "写下的目标键在它自己那一行上: %s" % fold(reading["goal_row_after"]))
        chain = reading["goal_chain_after"]
        self.assertEqual(chain.get("goal_keys"), [GOAL_FRAME], "ik_chains 读的是同一个键: %s" % fold(chain))
        self.assertIs(chain.get("driven"), True, fold(chain))

    def test_only_the_rows_that_were_written_carry_a_key(self):
        reading = self.read()
        self.assertEqual(reading["goal_row_after_pole"].get("key_frames"), [GOAL_FRAME],
                         "写极向量的那一次没有动目标那一行: %s" % fold(reading["goal_row_after_pole"]))
        chain = reading["chain_after_pole"]
        self.assertEqual(chain.get("goal_keys"), [GOAL_FRAME], fold(chain))
        self.assertEqual(chain.get("switch_keys"), [], "没有谁写过开关: %s" % fold(chain))

    def test_one_delete_key_across_a_bone_and_a_morph_is_one_undo_step(self):
        reading = self.read()
        answer = reading["multi_delete"]
        self.assertTrue(answer.get("ok"), fold(answer))
        self.assertNotIn(MULTI_FRAME, reading["multi_bone_after"].get("key_frames") or [], fold(reading["multi_bone_after"]))
        self.assertNotIn(MULTI_FRAME, reading["multi_morph_after"].get("key_frames") or [],
                         fold(reading["multi_morph_after"]))
        self.assertEqual(reading["multi_state_after"]["history"].get("cursor"),
                         reading["multi_state_before"]["history"].get("cursor") + 1,
                         "两行仍是一步: %s" % fold({"before": reading["multi_state_before"],
                                                   "after": reading["multi_state_after"]}))
        self.assertTrue(reading["multi_undo"].get("ok"), fold(reading["multi_undo"]))
        self.assertEqual(reading["multi_state_undone"].get("edit_identity"),
                         reading["multi_state_before"].get("edit_identity"), "一次撤销把两样一起放回")
        self.assertIn(MULTI_FRAME, reading["multi_bone_undone"].get("key_frames") or [], fold(reading["multi_bone_undone"]))
        self.assertIn(MULTI_FRAME, reading["multi_morph_undone"].get("key_frames") or [],
                      fold(reading["multi_morph_undone"]))

if __name__ == "__main__":
    unittest.main(verbosity=2)
