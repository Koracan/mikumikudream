#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：ik_chains 是这个模型有几条链的读数。

模型自带的一条腿 IK 与这台机器为手臂生成的两条链同时出现在一份答复里；每条链都要说出名字、去向、
链上诸骨、目标值住在哪、哪些帧带键、这一帧驱不驱动。连调两次，第二次是命中缓存。读它什么也不写。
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

import tmp_root                                                   # noqa: E402
from control_port_support import run_code                          # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow         # noqa: E402
from windowless_host_launcher import run_mmdm                       # noqa: E402

TMP = tmp_root.tmp_dir("t490-ik-chains-is-the-reading")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#: 自带两条腿 IK、手臂上没有任何 IK 的模型：两半链同时在这份答复里。
BOTH = os.path.join(FIXTURES, "arms-without-ik.pmx")
BOTH_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
LEG = os.path.join(FIXTURES, "single-leg-ik.pmx")
#: 同一份动作的两份 IK 段：键在同样的帧上，一份全开、一份全关。
OFF = os.path.join(FIXTURES, "ik-toggle-off.vmd")
ON = os.path.join(FIXTURES, "ik-toggle-on.vmd")
MARK = "[T490] "
FRAMES = (0, 5, 15, 30)

SCRIPT = """
import json

import mmdm


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def opened(model, motion=None):
    call("new_project")
    call("new_project")
    call("set_frame", frame=0)
    call("add_model", path=model)
    call("select_row", row="model:0")
    if motion is not None:
        call("open_motion", path=motion)
    call("set_frame", frame=0)


def state():
    return call("state")["data"] or {}


out = {}
opened(__BOTH__, __BOTH_MOTION__)
out["before"] = state()
out["first"] = call("ik_chains", model=out["before"].get("model_identity"))
out["second"] = call("ik_chains")
out["after"] = state()

def chain_of(frame, name):
    call("set_frame", frame=frame)
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if chain.get("name") == name:
            return chain
    return {}


def world_at(frame):
    path = __WHERE__ + "/drive-%d.jsonl" % frame
    call("set_frame", frame=frame)
    call("dump_bones", output=path)
    out = {}
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        out[row["bone"]] = [row["m"][3], row["m"][7], row["m"][11]]
    return out


for label, motion in (("off", __OFF__), ("on", __ON__)):
    opened(__LEG__, motion)
    readings = {}
    for frame in __FRAMES__:
        call("set_frame", frame=frame)
        readings[str(frame)] = call("ik_chains")
    out[label] = readings

# C：两个目标键之间的每一帧都解算；够不到时读数说出还差多远；开关记录保持到下一条。
opened(__BOTH__, __BOTH_MOTION__)
arm = next(chain for chain in (call("ik_chains")["data"] or {}).get("chains") or []
           if chain.get("kind") == "generated")
name = arm.get("name")
wrist = arm.get("end_bone")
goal = arm.get("goal_world") or [0.0, 0.0, 0.0]
out["drive_rest"] = world_at(5).get(wrist)
target = [goal[0] + 1.0, goal[1] - 2.0, goal[2] - 3.0]
call("ik_key", chain=name, frame=0, goal=target)
call("ik_key", chain=name, frame=10, goal=target)
out["drive"] = {}
for frame in (0, 5, 10):
    out["drive"][str(frame)] = chain_of(frame, name)
out["drive_wrist_5"] = world_at(5).get(wrist)
far = [goal[0] + 40.0, goal[1] + 40.0, goal[2] + 40.0]
call("ik_key", chain=name, frame=20, goal=far)
out["far"] = chain_of(20, name)
call("ik_key", chain=name, frame=10, driven=False)
call("ik_key", chain=name, frame=20, driven=True)
out["switch"] = {str(frame): chain_of(frame, name).get("driven") for frame in (10, 15, 19, 20)}

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def at_most(value):
    return float(value) if value is not None else float("inf")


def distance(left, right):
    return sum((float(a) - float(b)) ** 2 for a, b in zip(left, right)) ** 0.5


class IkChainsReadTheModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t490-chains")
        script = (SCRIPT.replace("__BOTH__", repr(BOTH)).replace("__BOTH_MOTION__", repr(BOTH_MOTION))
                  .replace("__LEG__", repr(LEG)).replace("__OFF__", repr(OFF)).replace("__ON__", repr(ON))
                  .replace("__FRAMES__", repr(list(FRAMES))).replace("__MARK__", repr(MARK))
                  .replace("__WHERE__", repr(TMP)))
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
        self.assertEqual(self.answer.get("status"), "ok", fold(json.dumps(self.answer)))
        self.assertIsNotNone(self.reading, "脚本没有打出读数那一行: %s" % fold(json.dumps(self.answer)))
        return self.reading

    def chains_of(self, answer):
        self.assertTrue(answer.get("ok"), fold(json.dumps(answer)))
        return (answer.get("data") or {}).get("chains") or []

    def test_a_model_with_its_own_ik_lists_every_chain(self):
        data = (self.read()["first"].get("data") or {})
        chains = data.get("chains") or []
        self.assertTrue(chains, "这个模型有链，答复一条都没列")
        derived = [chain for chain in chains if chain.get("kind") == "derived"]
        generated = [chain for chain in chains if chain.get("kind") == "generated"]
        self.assertEqual(data.get("derived"), len(derived), fold(json.dumps(data, ensure_ascii=False)))
        self.assertEqual(data.get("generated"), len(generated), fold(json.dumps(data, ensure_ascii=False)))
        self.assertEqual(len(chains), len(derived) + len(generated),
                         "每条链只属于两类中的一类")
        self.assertGreaterEqual(len(derived), 1, "这份资产自带腿 IK")
        self.assertGreaterEqual(len(generated), 1, "这份资产的手臂上没有 IK，于是这台机器为它生成链")
        for chain in chains:
            self.assertTrue(chain.get("name"), "每条链都要有名字: %s" % fold(json.dumps(chain, ensure_ascii=False)))
            self.assertIn(chain.get("kind"), ("derived", "generated"))

    def test_a_generated_chain_names_both_controllers_and_their_capture(self):
        chains = self.chains_of(self.read()["first"])
        generated = [chain for chain in chains if chain.get("kind") == "generated"]
        self.assertTrue(generated, "这份资产的手臂上没有 IK，答复里应当有为它生成的链")
        for chain in generated:
            self.assertEqual(chain.get("goal_home"), "controller",
                             "合成链的目标值住在它自己的轨道里: %s" % fold(json.dumps(chain, ensure_ascii=False)))
            goal = chain.get("goal") or ""
            pole = chain.get("pole") or ""
            self.assertTrue(goal, "合成链要说它的目标控制器名")
            self.assertTrue(pole, "合成链要说它的极向量控制器名")
            self.assertNotEqual(goal, pole, "目标与极向量是两个控制器")
            self.assertTrue(chain.get("capture_bone"), "两个控制器的捕获位置要有它所在的那根骨")
            for name in ("goal_rest", "pole_rest"):
                self.assertEqual(len(chain.get(name) or []), 3, "%s 是一个三位的位置" % name)

    def test_every_chain_answers_where_its_value_lives(self):
        chains = self.chains_of(self.read()["first"])
        homes = {"bone", "controller"}
        for chain in chains:
            self.assertIn(chain.get("goal_home"), homes,
                          "每条链都要说目标值住在骨键还是控制器轨道: %s" % fold(json.dumps(chain, ensure_ascii=False)))
            self.assertTrue(chain.get("goal"), "值住在哪要连名字一起说")
            self.assertTrue(chain.get("switch_bone"), "每条链都要说它的开关记在哪根骨的 IK 轨上")
            self.assertTrue(chain.get("bones"), "每条链都要列出链上诸骨")
        bone_chains = [chain for chain in chains if chain.get("goal_home") == "bone"]
        self.assertTrue(bone_chains, "这份资产自带腿 IK，它的目标是骨型")
        for chain in bone_chains:
            self.assertEqual(chain.get("kind"), "derived", "模型自带的链是骨型目标")

    def test_a_chain_solves_on_every_frame_its_goal_carries_a_value(self):
        reading = self.read()
        for frame in ("0", "5", "10"):
            chain = reading["drive"][frame]
            self.assertIs(chain.get("driven"), True,
                          "第 %s 帧的这条链由 IK 驱动: %s" % (frame, fold(json.dumps(chain, ensure_ascii=False))))
            self.assertIs(chain.get("solved"), True,
                          "第 %s 帧解出来了: %s" % (frame, fold(json.dumps(chain, ensure_ascii=False))))
            self.assertEqual(chain.get("outcome"), "converged",
                             "第 %s 帧解到了目标上: %s" % (frame, fold(json.dumps(chain, ensure_ascii=False))))
            self.assertLessEqual(at_most(chain.get("residual")), 1.0e-3, fold(json.dumps(chain, ensure_ascii=False)))
        moved = distance(reading["drive_wrist_5"], reading["drive_rest"])
        self.assertGreater(moved, 0.5, "两个键之间的第 5 帧跟着解算，不是静置的 FK: 只挪了 %r" % moved)

    def test_a_goal_out_of_reach_says_how_far_short_the_chain_stands(self):
        far = self.read()["far"]
        self.assertIs(far.get("driven"), True, fold(json.dumps(far, ensure_ascii=False)))
        self.assertGreater(at_most(far.get("requested_distance")), 1.0,
                           "够不到时读数说出还差多远: %s" % fold(json.dumps(far, ensure_ascii=False)))

    def test_a_switch_record_holds_until_the_next_record(self):
        switches = self.read()["switch"]
        for frame in ("10", "15", "19"):
            self.assertIs(switches[frame], False, "第 %s 帧这条链是关的" % frame)
        self.assertIs(switches["20"], True, "第 20 帧的记录把它打开")

    def test_the_frame_is_driven_the_way_the_motions_switch_and_its_value_say(self):
        chains = self.chains_of(self.read()["first"])
        generated = [chain for chain in chains if chain.get("kind") == "generated"]
        self.assertTrue(generated)
        for chain in generated:
            self.assertEqual(chain.get("switch_keys"), [], "这条动作没有写过这条链的 IK 开关")
            self.assertIs(chain.get("driven"), False,
                          "这条动作也没写过它的目标，所以这一帧它不解算: %s"
                          % fold(json.dumps(chain, ensure_ascii=False)))

        readings = self.read()
        off_chain = self.only_derived_chains(readings["off"]["0"])[0]
        on_chain = self.only_derived_chains(readings["on"]["0"])[0]
        self.assertEqual(off_chain.get("switch_keys"), on_chain.get("switch_keys"),
                         "两份动作的 IK 段键在同样的帧上")
        self.assertTrue(off_chain.get("switch_keys"), "这两份动作都写过这条链的 IK 开关")
        for frame in FRAMES:
            off = self.only_derived_chains(readings["off"][str(frame)])[0]
            on = self.only_derived_chains(readings["on"][str(frame)])[0]
            self.assertIs(off.get("driven"), False,
                          "这份动作在帧 %d 上是全关: %s" % (frame, fold(json.dumps(off, ensure_ascii=False))))
            self.assertIs(on.get("driven"), True,
                          "这份动作在帧 %d 上是全开: %s" % (frame, fold(json.dumps(on, ensure_ascii=False))))

    def only_derived_chains(self, answer):
        chains = self.chains_of(answer)
        derived = [chain for chain in chains if chain.get("kind") == "derived"]
        self.assertTrue(derived, fold(json.dumps(answer, ensure_ascii=False)))
        return derived

    def test_the_second_call_is_answered_from_the_store_cell(self):
        reading = self.read()
        first = reading["first"]
        second = reading["second"]
        #   The row model reads the same cell, so the first call may already find it planned; what matters is that a
        #   second call is answered from it and that answering does not plan again.
        self.assertIs((second.get("data") or {}).get("hit"), True, "第二次调用命中缓存")
        self.assertEqual((first.get("data") or {}).get("builds"), (second.get("data") or {}).get("builds"),
                         "命中缓存不增加算的次数")
        self.assertGreaterEqual((second.get("data") or {}).get("builds") or 0, 1, "这一格至少算过一次")
        self.assertEqual((first.get("data") or {}).get("chains"), (second.get("data") or {}).get("chains"),
                         "两次答复的链一样")

    def test_it_writes_nothing(self):
        reading = self.read()
        before = reading["before"]
        after = reading["after"]
        self.assertEqual(after.get("edit_identity"), before.get("edit_identity"), "读它不动编辑数据")
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth"), "读它不动撤销")
        self.assertEqual(after.get("undo_cursor"), before.get("undo_cursor"), "读它不压撤销格")
        self.assertEqual(after.get("frame"), before.get("frame"), "读它不动游标")

        table = run_mmdm("--api-json")
        self.assertEqual(table.returncode, 0, fold(table.stderr))
        document = json.loads(table.stdout)
        entries = [entry for entry in document["operators"] if entry["name"] == "ik_chains"]
        self.assertEqual(len(entries), 1, "算子表里这条名字只有一条")
        self.assertEqual(entries[0]["writes"], [], "这条读数的声明里没有写面")
        self.assertIs(entries[0]["visible"], True, "它是用户要用的读数")


if __name__ == "__main__":
    unittest.main(verbosity=2)
