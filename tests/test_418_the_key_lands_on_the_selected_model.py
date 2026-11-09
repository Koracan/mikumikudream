#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：按名字写一个键，落在选择站着的那一份模型上。

借条不再从会话快照里抄几格（帧、选择、当前模型），改读会话自己那一格；这一条判的是那次改动的外面：
两份模型、选择站到第二份上、一条不带 --model 的 motion_set_key，答案自己那一行点名 model=1，
存盘之后盘上那份工程里第二份的动作才有这个键，第一份一个键都没有。

反证只改判据这一侧的读数：把答案那一行里的 model=1 换成 model=0，第一条判词必红；
把盘上两份动作对调，第二条判词必红。产品那一侧的反证是把借条上的下标换成常数 0（一行），两条都红。

判不了什么：不判借条上还有没有别的格（那是票 02 与 16 的形状）；不判一帧的姿态与画面。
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
from control_port_support import run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = 1
FRAME = 0
MOVED = "1,0,0"
TMP = tmp_root.tmp_dir("t418-the-key-lands-on-the-selected-model")
PROJECT = os.path.join(TMP, "two-models.project.json")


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
def call(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    return {"ok": bool(answer.get("ok")), "log": list(answer.get("log") or []), "data": answer.get("data") or {}}


door = [call("new_project"), call("add_model", path=__MODEL__), call("add_model", path=__MODEL__)]
state = call("state")["data"]
door.append(call("select_bone", index=__BONE__, model=state["model_order"][1]))
state = call("state")["data"]
bone = state.get("selected_bone_name") or ""
written = call("motion_set_key", bone=bone, frame=__FRAME__, translation=__MOVED__)
saved = call("save_project", path=__PROJECT__)
result = {
    "door_ok": all(one["ok"] for one in door),
    "door_log": [line for one in door for line in one["log"]],
    "model_index": state.get("model_index"),
    "bone": bone,
    "written": written,
    "saved_ok": bool(saved["ok"]),
}
'''

CODE = (SCRIPT
        .replace("__MODEL__", repr(MODEL))
        .replace("__BONE__", str(BONE))
        .replace("__FRAME__", str(FRAME))
        .replace("__MOVED__", repr(MOVED))
        .replace("__PROJECT__", repr(PROJECT)))

_ARM = []


def the_arm():
    if _ARM:
        return _ARM[0]
    os.makedirs(TMP, exist_ok=True)
    if os.path.isfile(PROJECT):
        os.remove(PROJECT)
    port = PortOnAHostWithNoWindow(label="t418-selected-model")
    try:
        arm = ran(run(port, CODE), "the one script")
    finally:
        port.close()
    with open(PROJECT, encoding="utf-8") as handle:
        arm["document"] = json.load(handle)
    _ARM.append(arm)
    return arm


def the_bone_tracks(document, which):
    motion = (document.get("scene", {}).get("models") or [{}])[which].get("motion") or {}
    return motion.get("bone_tracks") or []


def the_keys_at(document, which, bone, frame):
    keys = []
    for track in the_bone_tracks(document, which):
        if track.get("name") != bone:
            continue
        keys += [key for key in (track.get("keys") or []) if key.get("frame") == frame]
    return keys


def problems(arm):
    out = []
    if not arm["door_ok"]:
        out.append("the door that gets to two models did not run: %s" % fold(" | ".join(arm["door_log"])))
        return out
    if arm["bone"] == "":
        out.append("the premise did not hold: no bone was selected, so there is no name to write")
        return out
    if arm["model_index"] != 1:
        out.append("the premise did not hold: the selection stands on model %r, not the second one"
                   % (arm["model_index"],))
        return out
    if not arm["written"]["ok"]:
        out.append("the key this criterion is about was refused: %s"
                   % fold(" | ".join(arm["written"]["log"])))
        return out
    named = [line for line in arm["written"]["log"] if "model=" in line]
    if not named:
        out.append("the answer does not name the model it wrote on: %s"
                   % fold(" | ".join(arm["written"]["log"])))
    elif "model=1" not in named[0]:
        out.append("the answer names %r, and the selection stood on the second model"
                   % (named[0].strip(),))
    if not arm["saved_ok"]:
        out.append("the project was not saved, so the bytes could not be read")
        return out
    document = arm["document"]
    models = document.get("scene", {}).get("models") or []
    if len(models) != 2:
        out.append("the saved project holds %d model(s), not the two this criterion opened"
                   % (len(models),))
        return out
    first = the_keys_at(document, 0, arm["bone"], FRAME)
    second = the_keys_at(document, 1, arm["bone"], FRAME)
    if first:
        out.append("the first model's motion carries a key on bone %r at frame %d: the write landed on the model the"
                   " selection does not stand on" % (arm["bone"], FRAME))
    if len(second) != 1:
        out.append("the second model's motion carries %d key(s) on bone %r at frame %d, not the one this criterion"
                   " wrote" % (len(second), arm["bone"], FRAME))
    elif [float(cell) for cell in second[0].get("translation") or []] != [1.0, 0.0, 0.0]:
        out.append("the key on the second model carries the translation %r, not the one this criterion wrote"
                   % (second[0].get("translation"),))
    return out


class TheKeyLandsOnTheSelectedModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_key_lands_on_the_model_the_selection_stands_on(self):
        self.assertEqual(problems(self.arm), [], "\n".join(problems(self.arm)))
        print("[T418] A: model_index=%r bone=%r named=%r" % (
            self.arm["model_index"], self.arm["bone"],
            [line for line in self.arm["written"]["log"] if "model=" in line][:1]))

    def test_the_first_model_got_no_key(self):
        self.assertEqual(the_keys_at(self.arm["document"], 0, self.arm["bone"], FRAME), [],
                         "the first model's motion carries a key the selection never named")
        print("[T418] B: first model bone tracks=%d second model bone tracks=%d"
              % (len(the_bone_tracks(self.arm["document"], 0)),
                 len(the_bone_tracks(self.arm["document"], 1))))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，判据必须红并点名。"""

    def setUp(self):
        self.assertFalse(problems(the_arm()), "the control arm is not green: %s" % problems(the_arm()))

    def test_an_answer_that_names_the_other_model_is_red(self):
        arm = dict(the_arm())
        arm["written"] = dict(arm["written"])
        arm["written"]["log"] = [line.replace("model=1", "model=0") for line in arm["written"]["log"]]
        red = problems(arm)
        self.assertTrue(red, "an answer that names model=0 is judged as the write on the second model")
        self.assertIn("model=0", " | ".join(red))
        print("[T418] C: %s" % red[0][:240])

    def test_a_project_whose_two_motions_are_swapped_is_red(self):
        arm = dict(the_arm())
        document = json.loads(json.dumps(arm["document"]))
        models = document["scene"]["models"]
        models[0]["motion"], models[1]["motion"] = models[1]["motion"], models[0]["motion"]
        arm["document"] = document
        red = problems(arm)
        self.assertTrue(red, "a project whose two motions are swapped is judged as the write on the second model")
        self.assertIn("the first model", " | ".join(red))
        print("[T418] D: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main()
