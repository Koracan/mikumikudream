#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：ik_key 的第一半，一条链在一帧上的开关。

一条动作里关着的链，写一次 driven=true 之后答复与 ik_chains 都说这一帧驱动；再写一次同样的状态是一个
no_op，编辑数据逐字节不变也不压撤销格；写 driven=false 之后这条链这一帧不再被求解（合成链也一样，导出
与实时两种预览给同一个答案）；一次调用是一步撤销；写开关不动任何骨键；ik_takeover 这个名字不存在了。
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

TMP = tmp_root.tmp_dir("t492-ik-key-drives-a-chain")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#: 自带一条腿 IK，手臂上没有 IK：两半链都在。
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
LEG = os.path.join(FIXTURES, "single-leg-ik.pmx")
#: 同一份动作的 IK 段：这份在 0/15/30 上都关着。
OFF = os.path.join(FIXTURES, "ik-toggle-off.vmd")
SAVED_BEFORE = os.path.join(TMP, "before.mmdm.json")
SAVED_AFTER = os.path.join(TMP, "after.mmdm.json")
SAVED_AGAIN = os.path.join(TMP, "again.mmdm.json")
MARK = "[T492] "
NEVER = "a_name_no_build_ever_had"

SCRIPT = """
import json

import mmdm


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "exit_code": getattr(exc, "exit_code", None),
                "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def state():
    return call("state")["data"] or {}


def chain_at(frame, name=None):
    call("set_frame", frame=frame)
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if name is None or chain.get("name") == name:
            return chain
    return {}


def a_session(model, motion):
    call("new_project")
    call("open_session", start=0)
    call("set_frame", frame=0)
    call("add_model", path=model)
    call("select_row", row="model:0")
    call("open_motion", path=motion)
    call("set_frame", frame=0)


def saved(where):
    with open(where, encoding="utf-8") as handle:
        return json.load(handle)


def bone_row(name):
    found = []

    def walk(node):
        if isinstance(node, dict):
            identity = node.get("identity") or ""
            if identity.startswith("bone:") and node.get("name") == name:
                found.append(identity)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(call("row_model")["data"])
    return found[0] if found else ""


def bone_keys(where):
    return saved(where)["scene"]["models"][0]["motion"]["bone_tracks"]


def ik_keys(where):
    return saved(where)["scene"]["models"][0]["motion"]["ik_tracks"]


out = {}

# A：模型自带的一条腿 IK，这份动作在帧 0 上把它关着。
a_session(__LEG__, __OFF__)
out["a_before"] = chain_at(0)
out["a_step_setup"] = call("push_checkpoint", label="setup")
out["a_state_before"] = state()
out["a_saved_before"] = call("save_project", path=__SAVED_BEFORE__)
out["a_key_on"] = call("ik_key", chain=out["a_before"].get("name"), frame=0, driven=True)
out["a_step_written"] = call("push_checkpoint", label="switch")
out["a_state_written"] = state()
out["a_after"] = chain_at(0)
out["a_saved_after"] = call("save_project", path=__SAVED_AFTER__)
out["a_bones_before"] = bone_keys(__SAVED_BEFORE__)
out["a_bones_after"] = bone_keys(__SAVED_AFTER__)
out["a_ik_before"] = ik_keys(__SAVED_BEFORE__)
out["a_ik_after"] = ik_keys(__SAVED_AFTER__)
out["a_key_again"] = call("ik_key", chain=out["a_before"].get("name"), frame=0, driven=True)
out["a_step_again"] = call("push_checkpoint", label="again")
out["a_state_noop"] = state()
out["a_saved_again"] = call("save_project", path=__SAVED_AGAIN__)
out["a_bones_again"] = bone_keys(__SAVED_AGAIN__)
out["a_ik_again"] = ik_keys(__SAVED_AGAIN__)
out["a_undo"] = call("undo")
out["a_undone"] = chain_at(0)
out["a_state_undone"] = state()

# B：合成的链。这条链上的骨没有 PMX IK，开关必须真的关掉这一帧的求解。
for preview in ("export", "real-time"):
    a_session(__ARMS__, __ARMS_MOTION__)
    call("set_preview", name=preview)
    call("set_frame", frame=10)
    out["b_build_" + preview] = call("build_controllers")
    out["b_value_" + preview] = call("set_controller_value", name="left_arm_ik", frame=10,
                                     position=[12, 14, 0])
    chain = chain_at(10, "left_arm_ik")
    out["b_chain_" + preview] = chain
    row = bone_row(chain.get("switch_bone") or "")
    out["b_row_" + preview] = row
    call("select_row", row=row)
    out["b_on_props_" + preview] = call("properties")
    out["b_on_half_" + preview] = call("derived_store")["data"]["ik_half"]
    out["b_off_key_" + preview] = call("ik_key", chain="left_arm_ik", frame=10, driven=False)
    out["b_off_props_" + preview] = call("properties")
    out["b_off_half_" + preview] = call("derived_store")["data"]["ik_half"]
    out["b_off_chain_" + preview] = chain_at(10, "left_arm_ik")
    out["b_on_key_" + preview] = call("ik_key", chain="left_arm_ik", frame=10, driven=True)
    out["b_on_again_props_" + preview] = call("properties")
    out["b_on_again_half_" + preview] = call("derived_store")["data"]["ik_half"]

# C：这个名字与一个从不存在的名字分不开。
out["gone"] = call("ik_takeover", chain=out["a_before"].get("name"), frame=0)
out["never"] = call(__NEVER__)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


class IkKeyDrivesAChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = PortOnAHostWithNoWindow(label="t492-ik-key")
        script = (SCRIPT.replace("__LEG__", repr(LEG)).replace("__OFF__", repr(OFF))
                  .replace("__ARMS__", repr(ARMS)).replace("__ARMS_MOTION__", repr(ARMS_MOTION))
                  .replace("__SAVED_BEFORE__", repr(SAVED_BEFORE)).replace("__SAVED_AFTER__", repr(SAVED_AFTER))
                  .replace("__SAVED_AGAIN__", repr(SAVED_AGAIN)).replace("__NEVER__", repr(NEVER))
                  .replace("__MARK__", repr(MARK)))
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

    def written(self, answer):
        self.assertTrue(answer.get("ok"), fold(answer))
        data = answer.get("data") or {}
        self.assertIs(data.get("written"), True, "这一笔应当落成: %s" % fold(data))
        return data

    def test_a_chain_that_was_off_is_driven_after_the_write(self):
        reading = self.read()
        before = reading["a_before"]
        self.assertIs(before.get("driven"), False, "这份动作在帧 0 上把这条链关着: %s" % fold(before))
        written = self.written(reading["a_key_on"])
        self.assertIs(written.get("driven"), True, "答复说这一帧现在驱动: %s" % fold(written))
        self.assertEqual(written.get("chain"), before.get("name"), "答复说的是这条链")
        self.assertIs(reading["a_after"].get("driven"), True,
                      "ik_chains 也说这一帧驱动: %s" % fold(reading["a_after"]))

    def test_writing_the_same_state_again_is_a_no_op(self):
        reading = self.read()
        before = reading["a_state_written"]
        again = reading["a_key_again"]
        self.assertTrue(again.get("ok"), fold(again))
        data = again.get("data") or {}
        self.assertIs(data.get("no_op"), True, "同一帧再写同一个状态是 no_op: %s" % fold(data))
        self.assertIs(data.get("written"), None, "no_op 不是一次落成: %s" % fold(data))
        self.assertIs(data.get("driven"), True)
        self.assertEqual(reading["a_state_noop"].get("edit_identity"), before.get("edit_identity"),
                         "no_op 的编辑数据逐字节不变")
        self.assertEqual(reading["a_state_noop"].get("undo_depth"), before.get("undo_depth"),
                         "no_op 不压撤销格")
        self.assertEqual(reading["a_state_noop"].get("undo_cursor"), before.get("undo_cursor"),
                         "no_op 不动撤销游标")
        step = reading["a_step_again"]
        self.assertIs((step.get("data") or {}).get("checkpoint"), False,
                      "no_op 之后压不出一格: %s" % fold(step))
        self.assertEqual(reading["a_bones_again"], reading["a_bones_after"],
                         "no_op 之后骨键还是那一份")
        self.assertEqual(reading["a_ik_again"], reading["a_ik_after"],
                         "no_op 之后 IK 段还是那一份")

    def test_switching_the_switch_off_stops_the_solve_in_both_previews(self):
        reading = self.read()
        for preview in ("export", "real-time"):
            on = reading["b_on_half_" + preview]
            off = reading["b_off_half_" + preview]
            again = reading["b_on_again_half_" + preview]
            self.assertTrue((reading["b_build_" + preview].get("data") or {}).get("written"),
                            "这条合成链先要被建出来: %s" % fold(reading["b_build_" + preview]))
            self.assertTrue(reading["b_row_" + preview], "这条链的开关骨要在行模型里找得到")
            self.assertEqual(on.get("solved"), 1, "%s: 开着的时候这条链解了一次: %s" % (preview, fold(on)))
            self.assertEqual(on.get("switched_off"), 0, "%s: 开着的时候没有链被关掉: %s" % (preview, fold(on)))
            self.assertTrue(self.written(reading["b_off_key_" + preview]))
            self.assertEqual(off.get("solved"), 0, "%s: 关掉之后这一帧不再解: %s" % (preview, fold(off)))
            self.assertEqual(off.get("switched_off"), 1,
                             "%s: 关掉之后求解说的是这条链的开关: %s" % (preview, fold(off)))
            self.assertIs(reading["b_off_chain_" + preview].get("driven"), False,
                          "%s: ik_chains 也说这一帧不驱动: %s" % (preview, fold(reading["b_off_chain_" + preview])))
            self.assertTrue(self.written(reading["b_on_key_" + preview]))
            self.assertEqual(again.get("solved"), 1, "%s: 开回来之后这一帧又解了: %s" % (preview, fold(again)))
            self.assertEqual(again.get("switched_off"), 0, "%s: 没有链被关掉了: %s" % (preview, fold(again)))
        export = (reading["b_on_half_export"], reading["b_off_half_export"])
        real_time = (reading["b_on_half_real-time"], reading["b_off_half_real-time"])
        for pair in ("solved", "switched_off", "controller_sourced", "constraints"):
            self.assertEqual(export[0].get(pair), real_time[0].get(pair),
                             "开着的时候两种预览给同一个答案: %s" % pair)
            self.assertEqual(export[1].get(pair), real_time[1].get(pair),
                             "关着的时候两种预览给同一个答案: %s" % pair)

    def test_one_call_is_one_undo_step(self):
        reading = self.read()
        setup = reading["a_state_before"]
        written = reading["a_state_written"]
        step = reading["a_step_written"]
        self.assertTrue((step.get("data") or {}).get("checkpoint"), "这一笔压成了一格: %s" % fold(step))
        self.assertEqual(step["data"].get("undo_depth"), (reading["a_step_setup"]["data"] or {}).get("undo_depth") + 1,
                         "这一步就是这一笔")
        self.assertNotEqual(written.get("edit_identity"), setup.get("edit_identity"))
        undone = reading["a_undo"]
        self.assertTrue(undone.get("ok"), fold(undone))
        self.assertIs(reading["a_undone"].get("driven"), False, "撤销之后开关回到写之前")
        self.assertEqual(reading["a_state_undone"].get("edit_identity"), setup.get("edit_identity"),
                         "撤销把编辑数据放回写之前那一格")
        self.assertEqual(reading["a_state_undone"].get("undo_cursor"),
                         (reading["a_undo"].get("data") or {}).get("undo_cursor"), "游标站在撤销之后那一格")

    def test_only_the_switch_moved_not_one_bone_key(self):
        reading = self.read()
        self.assertTrue(reading["a_saved_before"].get("ok"), fold(reading["a_saved_before"]))
        self.assertTrue(reading["a_saved_after"].get("ok"), fold(reading["a_saved_after"]))
        self.assertEqual(reading["a_bones_after"], reading["a_bones_before"],
                         "写开关之后那几根骨的键逐字节相同")
        self.assertNotEqual(reading["a_ik_after"], reading["a_ik_before"],
                            "变的是动作里那条 IK 段")

    def test_the_takeover_name_is_gone(self):
        reading = self.read()
        table = run_mmdm("--api-json")
        self.assertEqual(table.returncode, 0, fold(table.stderr))
        document = json.loads(table.stdout)
        names = [entry["name"] for entry in document["operators"]]
        self.assertNotIn("ik_takeover", names, "被删的名字不在表里")
        self.assertIn("ik_key", names, "新名字在表里")
        declared = [entry for entry in document["python_module"]["refusals"]
                    if entry["status"] == "UnknownOperator"]
        self.assertEqual(len(declared), 1, fold(document["python_module"]["refusals"]))
        never = reading["never"]
        gone = reading["gone"]
        self.assertIs(never.get("ok"), False, "一个从不存在的名字要报错")
        for answer in (never, gone):
            self.assertEqual(answer.get("exit_code"), declared[0]["exit_code"],
                             "这个拒绝就是表里声明的那一条: %s" % fold(answer))
            self.assertIn("unknown operator", (answer.get("text") or "").lower(), fold(answer))
        self.assertEqual(gone.get("exit_code"), never.get("exit_code"),
                         "被删的名字与一个从不存在的名字分不开")
        self.assertEqual(run_mmdm("ik_takeover").returncode, run_mmdm(NEVER).returncode,
                         "命令行里被删的名字与从不存在的名字同一个退出码")
        self.assertEqual(run_mmdm("ik_key").returncode, 3,
                         "仍然活着的算子名才是那个'这个名字是算子'的退出码")


if __name__ == "__main__":
    unittest.main(verbosity=2)
