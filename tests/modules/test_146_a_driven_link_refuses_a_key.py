#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：被驱动的链上骨拒绝一条带旋转的键。

写门对两个来源用同一判定：模型自带的 PMX IK 与本工具生成的手臂链。链开着的帧上，给链上骨写旋转键被具名拒绝，
拒绝点名那条链与它的目标，并说出这一帧关掉它的那一次调用；按那句话关掉之后，同一个写落地。平移键与只写曲线的
键不被拒绝，因为它们对那一格的旋转什么也没说。规划期点名重叠：两条链都够到同一根骨的，以及一条链的目标站在
另一条链的链上骨子树里的。打包脚本的批量预检在落第一条之前就问同一个算子，于是它拒绝的正是写门会拒绝的。
"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t4146-a-driven-link-refuses-a-key")
SPECS = os.path.join(ROOT, "fixtures", "specs")
PLUGINS = os.path.join(ROOT, "plugins")
MMDM = product_exe.cli()
MARK = "[T146] "

ARM = "\u5de6\u8155"
ELBOW = "\u5de6\u3072\u3058"
KNEE = "\u5de6\u3072\u3056"
LEG_IK = "\u5de6\u8db3\uff29\uff2b"
#: 够到左ひざ的第二条链，与目标站在这台机器生成的手臂链子树里的那条派生链。
BLOCK = "\u30d6\u30ed\u30c3\u30af"
ARM_ROOT = "\u8155\u5143"
TWIST = "\u5de6\u8155\u6369"
WRIST = "\u5de6\u624b\u9996"
ARM_CHAIN = "left_arm_ik"
ROTATION = [0.0, 0.0, -0.3, 0.953939]
OTHER_ROTATION = [0.0, 0.0, -0.2, 0.979796]
FRAME = 40
MOVED_TO = 45

SCRIPT = """
import json
import os
import sys

import mmdm


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "error": answer_error(held, exc)}


def answer_error(held, exc):
    if isinstance(held, dict) and held.get("error"):
        return held["error"]
    return str(exc)


def opened(model, motion):
    call("new_project")
    call("add_model", path=model)
    call("open_motion", path=motion)
    call("set_frame", frame=0)


def driving(name, frame):
    return call("ik_driving", name=name, frame=frame)["data"] or {}


def bone_key(name, frame):
    return (call("motion_key", name=name, frame=frame)["data"] or {})


out = {}
call("generate_fixtures", **{"spec-dir": __SPECS__, "output-dir": __OUT__})
ARMS = os.path.join(__OUT__, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(__OUT__, "arms-without-ik.vmd")
OVERLAPPING = os.path.join(__OUT__, "overlapping-ik.pmx")
OVERLAPPING_MOTION = os.path.join(__OUT__, "overlapping-ik.vmd")

# 一、生成链：目标有值而开关没写过（= 开）的帧上，链上骨的旋转键被具名拒绝。
opened(ARMS, ARMS_MOTION)
out["idle_arm"] = driving(__ARM__, __FRAME__)
out["goal_write"] = call("motion_set_key", name=__ARM_CHAIN__, frame=0, translation=[2.0, 6.0, 0.0])
out["driven_arm"] = driving(__ARM__, __FRAME__)
out["driven_elbow"] = driving(__ELBOW__, __FRAME__)
out["driven_twist"] = driving(__TWIST__, __FRAME__)
out["driven_wrist"] = driving(__WRIST__, __FRAME__)
out["arm_rotation_refused"] = call("motion_set_key", name=__ARM__, frame=__FRAME__, rotation=__ROTATION__)
out["elbow_rotation_refused"] = call("motion_set_key", name=__ELBOW__, frame=__FRAME__,
                                     rotation=__OTHER_ROTATION__)
out["arm_translation_lands"] = call("motion_set_key", name=__ARM__, frame=__FRAME__,
                                    translation=[1.6, 10.0, 0.0])
out["arm_key_after_a_translation"] = bone_key(__ARM__, __FRAME__)
out["switch_off"] = call("ik_key", chain=__ARM_CHAIN__, frame=__FRAME__, driven=False)
out["arm_driving_after_the_switch_off"] = driving(__ARM__, __FRAME__)
out["arm_rotation_after_the_switch_off"] = call("motion_set_key", name=__ARM__, frame=__FRAME__,
                                                rotation=__ROTATION__)
out["arm_key_after_the_rotation"] = bone_key(__ARM__, __FRAME__)
out["one_frame_later"] = driving(__ARM__, __FRAME__ + 1)

# 二、模型自带的 IK：同一条保护，话术指向同一次调用。
out["knee_refused"] = call("motion_set_key", name=__KNEE__, frame=__FRAME__, rotation=__ROTATION__)
out["leg_switch_off"] = call("ik_key", chain=__LEG_IK__, frame=__FRAME__, driven=False)
out["knee_after_the_switch_off"] = call("motion_set_key", name=__KNEE__, frame=__FRAME__, rotation=__ROTATION__)

# 三、规划期点名重叠：两条派生链够到同一根骨，以及一条派生链的目标站在生成链的链上骨子树里。
opened(OVERLAPPING, OVERLAPPING_MOTION)
reading = call("ik_chains")["data"] or {}
out["overlap_lines"] = reading.get("refused") or []
out["overlap_chains"] = sorted(chain.get("name") for chain in reading.get("chains") or [])

# 四、打包脚本的批量预检：落第一条之前就问同一个算子。
sys.path.insert(0, __PLUGINS__)
from keyedit import key_keys


def row_of(bone):
    for row in (call("row_model")["data"] or {}).get("rows") or []:
        if row.get("kind") == "bone" and row.get("name") == bone:
            return row["identity"]
    return ""


def a_landing(frame):
    row = row_of(__ARM__)
    read = call("motion_key", name=__ARM__, frame=0)["data"] or {}
    return key_keys.at(key_keys.a_key("bone", __ARM__, state_identity(), row, 0, read), frame)


def state_identity():
    return (call("state")["data"] or {}).get("model_identity") or ""


def prechecked(landing):
    try:
        key_keys.ik_locks(landing)
        return {"refused": False}
    except key_keys.Refused as refused:
        return {"refused": True, "error": str(refused)}


opened(ARMS, ARMS_MOTION)
out["precheck_without_a_goal"] = prechecked([a_landing(__MOVED_TO__)])
out["landing_without_a_goal"] = key_keys.land([a_landing(__MOVED_TO__)])
out["arm_key_after_the_landing"] = bone_key(__ARM__, __MOVED_TO__)
opened(ARMS, ARMS_MOTION)
call("motion_set_key", name=__ARM_CHAIN__, frame=0, translation=[2.0, 6.0, 0.0])
out["precheck_with_a_goal"] = prechecked([a_landing(__MOVED_TO__)])
out["arm_key_at_the_old_frame_after_the_refusal"] = bone_key(__ARM__, 0)
out["arm_key_at_the_new_frame_after_the_refusal"] = bone_key(__ARM__, __MOVED_TO__)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=1200):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def script_of():
    body = (SCRIPT.replace("__SPECS__", repr(SPECS)).replace("__OUT__", repr(os.path.join(TMP, "fixtures")))
            .replace("__ARM_CHAIN__", repr(ARM_CHAIN)).replace("__ARM__", repr(ARM))
            .replace("__ELBOW__", repr(ELBOW)).replace("__KNEE__", repr(KNEE))
            .replace("__LEG_IK__", repr(LEG_IK)).replace("__ROTATION__", repr(ROTATION))
            .replace("__OTHER_ROTATION__", repr(OTHER_ROTATION)).replace("__PLUGINS__", repr(PLUGINS))
            .replace("__TWIST__", repr(TWIST)).replace("__WRIST__", repr(WRIST))
            .replace("__FRAME__", str(FRAME)).replace("__MOVED_TO__", str(MOVED_TO))
            .replace("__MARK__", repr(MARK)))
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "a-driven-link-refuses-a-key.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


class ADrivenLinkRefusesAKeyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.done = subprocess.run([MMDM, "python", script_of()], capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
        cls.reading = None
        for line in (cls.done.stdout or "").splitlines():
            if line.startswith(MARK):
                cls.reading = json.loads(line[len(MARK):])

    def read(self):
        self.assertEqual(self.done.returncode, 0,
                         "跑脚本这一趟红了: " + fold((self.done.stdout or "") + (self.done.stderr or "")))
        self.assertIsNotNone(self.reading, "脚本没有打出读数: " + fold((self.done.stdout or "")))
        return self.reading

    def test_a_generated_chains_link_refuses_a_rotation_key_by_name(self):
        reading = self.read()
        self.assertIs(reading["idle_arm"].get("driven"), False,
                      "这条动作还没写过目标，所以这一帧没有链接管这根骨: %s" % fold(reading["idle_arm"]))
        self.assertIs(reading["driven_arm"].get("driven"), True, fold(reading["driven_arm"]))
        self.assertEqual(reading["driven_arm"].get("chain"), ARM_CHAIN, fold(reading["driven_arm"]))
        self.assertIs(reading["driven_arm"].get("from_the_model"), False,
                      "生成链不是模型自带的: %s" % fold(reading["driven_arm"]))
        self.assertEqual(reading["driven_elbow"].get("chain"), ARM_CHAIN,
                         "肘也是链上骨: %s" % fold(reading["driven_elbow"]))
        for bone, answer in (("arm", "arm_rotation_refused"), ("elbow", "elbow_rotation_refused")):
            refused = reading[answer]
            self.assertIs(refused.get("ok"), False, "%s 的旋转键没有被拒绝: %s" % (bone, fold(refused)))
            self.assertIn(ARM_CHAIN, refused.get("error") or "",
                          "%s 的拒绝没有点名那条链: %s" % (bone, fold(refused)))
            self.assertIn("arm_ik.left", refused.get("error") or "",
                          "%s 的拒绝没有点名那条约束: %s" % (bone, fold(refused)))
            self.assertIn("driven=false", refused.get("error") or "",
                          "%s 的拒绝没有说出关掉它的那一次调用: %s" % (bone, fold(refused)))
        self.assertIs(reading["arm_translation_lands"].get("ok"), True,
                      "平移键对那一格的旋转什么也没说，它该落地: %s" % fold(reading["arm_translation_lands"]))
        self.assertIs(reading["arm_key_after_a_translation"].get("found"), True,
                      fold(reading["arm_key_after_a_translation"]))
        for bone in ("driven_twist", "driven_wrist"):  # TWIST and WRIST are not links of that chain
            self.assertIs(reading[bone].get("driven"), False,
                          "捩り骨与末端手腕不是链上骨: %s" % fold(reading[bone]))

    def test_the_chain_switched_off_at_that_frame_lets_the_same_write_land(self):
        reading = self.read()
        self.assertIs(reading["switch_off"].get("ok"), True, fold(reading["switch_off"]))
        self.assertIs(reading["arm_driving_after_the_switch_off"].get("driven"), False,
                      "关掉之后这一帧不再由那条链产出: %s" % fold(reading["arm_driving_after_the_switch_off"]))
        landed = reading["arm_rotation_after_the_switch_off"]
        self.assertIs(landed.get("ok"), True, "按拒绝里那句话关掉之后，同一个写要落地: %s" % fold(landed))
        key = reading["arm_key_after_the_rotation"]
        self.assertIs(key.get("found"), True, fold(key))
        self.assertEqual([round(float(one), 6) for one in key.get("rotation") or []],
                         [round(float(one), 6) for one in ROTATION], fold(key))
        self.assertIs(reading["one_frame_later"].get("driven"), False,
                      "关掉的那条记录一直算到下一条记录: %s" % fold(reading["one_frame_later"]))

    def test_the_models_own_chain_refuses_the_same_key_and_names_its_switch(self):
        reading = self.read()
        refused = reading["knee_refused"]
        self.assertIs(refused.get("ok"), False, "模型自带 IK 的链上骨仍被拒绝: %s" % fold(refused))
        self.assertIn(LEG_IK, refused.get("error") or "", fold(refused))
        self.assertIn("driven=false", refused.get("error") or "", fold(refused))
        self.assertIs(reading["leg_switch_off"].get("ok"), True, fold(reading["leg_switch_off"]))
        landed = reading["knee_after_the_switch_off"]
        self.assertIs(landed.get("ok"), True, "关掉模型自带的那条链之后，同一个写要落地: %s" % fold(landed))

    def test_the_plan_names_the_chains_that_reach_one_bone(self):
        reading = self.read()
        lines = reading["overlap_lines"]
        self.assertTrue([line for line in lines if KNEE in line and BLOCK in line and LEG_IK in line],
                        "两条够到同一根骨的链没有被点名: %r" % (lines,))
        self.assertTrue([line for line in lines if "arm_ik.left" in line and ARM_ROOT in line],
                        "目标站在生成链子树里的那条派生链没有被点名: %r" % (lines,))
        self.assertIn(ARM_ROOT, reading["overlap_chains"], "被点名的链仍在读数里: %r" % (reading["overlap_chains"],))

    def test_the_batch_precheck_refuses_before_the_first_key_lands(self):
        reading = self.read()
        idle = reading["precheck_without_a_goal"]
        self.assertIs(idle.get("refused"), False,
                      "没有目标值时那条链不解算，预检不该拦下这一批: %s" % fold(idle))
        self.assertIs(reading["arm_key_after_the_landing"].get("found"), True,
                      "预检放行的那一批该落地: %s" % fold(reading["arm_key_after_the_landing"]))
        refused = reading["precheck_with_a_goal"]
        self.assertIs(refused.get("refused"), True,
                      "链开着的帧上，这一批要在落第一条之前被拒绝: %s" % fold(refused))
        self.assertIn(ARM_CHAIN, refused.get("error") or "", "%s" % fold(refused))
        self.assertIs(reading["arm_key_at_the_old_frame_after_the_refusal"].get("found"), True,
                      "被拒绝的那一批把键挪走了: %s" % fold(reading["arm_key_at_the_old_frame_after_the_refusal"]))
        self.assertIs(reading["arm_key_at_the_new_frame_after_the_refusal"].get("found"), False,
                      "被拒绝的那一批落下了一条键: %s" % fold(reading["arm_key_at_the_new_frame_after_the_refusal"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
