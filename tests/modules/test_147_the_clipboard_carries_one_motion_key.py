#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: Run clipboard actions in a single session and check undo between requests.
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t147-the-clipboard-carries-one-motion-key")
MARK = "[T147] "
SPECS = os.path.join(ROOT, "assets", "specs")
FIXTURES = os.path.join(TMP, "fixtures")
PLUGINS = os.path.join(ROOT, "plugins")

GOAL = "left_arm_ik"
ARM = "\u5de6\u8155"
CENTER = "\u30bb\u30f3\u30bf\u30fc"
FRAME = 3
OTHER_FRAME = 10
PASTED_TO = 21
CENTER_PASTED_TO = PASTED_TO + OTHER_FRAME - FRAME
MOVED_BY = 7
DRIVEN_FRAME = 40
COPIED = [0.5, 1.0, 0.25]
ELSEWHERE = [9.0, 9.0, 9.0]
CENTER_AT = [0.0, 8.0, 1.5]
FURTHER = [1.5, 2.0, 0.5]
ROTATION = [0.0, 0.0, -0.3, 0.953939]

SCENE = "the scene"
ONTO = "one controller key onto another frame"
UNDONE = "the undo hands the frame back"
MIXED = "a mixed selection"
MIXED_UNDONE = "the undo of a mixed paste"
CUT = "a cut, a paste and a delete on a controller key"
COPIED_OUT = "a controller key copied out of another model"
ELSEWHERE_MODEL = "the paste into that other model"
DRIVEN = "a scene whose generated chain drives the arm"
PRECHECK = "the precheck on that driven link"
STALE = "the selection also holds a deleted key"
PACKAGED = "the packaged plugin carries a controller key like a bone key"

PRELUDE = operator_call_support.prelude() + r'''
import json
import os
import sys


_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
for _path in (_scripts, __PLUGINS__):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from mmdm_edit import keys
from mmdm_edit.key_writes import Refused, selection_state
from keyedit import key_actions


MARK = __MARK__
SPECS = __SPECS__
FIXTURES = __FIXTURES__
GOAL = __GOAL__
ARM = __ARM__
CENTER = __CENTER__


def state():
    return call("state")["data"]


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def row_of(kind, name):
    for one in rows():
        if one["kind"] == kind and one["name"] == name:
            return one
    return {}


def key(name, frame, model=None):
    params = {"name": name, "frame": frame}
    if model is not None:
        params["model"] = model
    return call("motion_key", **params)["data"] or {}


def a_scene():
    call("new_project")
    call("add_model", path=os.path.join(FIXTURES, "arms-without-ik.pmx"))
    call("set_frame", frame=0)
    call("open_motion", path=os.path.join(FIXTURES, "arms-without-ik.vmd"))
    return state()["model_identity"]


def select_key(row, frame):
    return call("_select_key", row=row, frame=frame, mode="replace")


def a_key_written(name, frame, translation):
    return call("motion_set_key", name=name, frame=frame, translation=translation,
                rotation=[0.0, 0.0, 0.0, 1.0])


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))
'''

REQUESTS = (
    (SCENE,
     'call("_generate_fixtures", **{"spec_dir": SPECS, "output_dir": FIXTURES})\n'
     'model = a_scene()\n'
     'a_key_written(GOAL, __FRAME__, __COPIED__)\n'
     'a_key_written(GOAL, __OTHER_FRAME__, __ELSEWHERE__)\n'
     'a_key_written(CENTER, __OTHER_FRAME__, __CENTER_AT__)\n'
     'say(model=model, model_name=state()["model_name"], fixtures=sorted(os.listdir(FIXTURES)),\n'
     '    goal_row=row_of("controller", GOAL), center_row=row_of("bone", CENTER),\n'
     '    goal_at=key(GOAL, __FRAME__), other_at=key(GOAL, __OTHER_FRAME__),\n'
     '    center_at=key(CENTER, __OTHER_FRAME__), depth=state()["undo_depth"])\n'),
    (ONTO,
     'select_key(row_of("controller", GOAL)["identity"], __FRAME__)\n'
     'call("set_frame", frame=__FRAME__)\n'
     'copied = keys.copy_keys()\n'
     'call("set_frame", frame=__OTHER_FRAME__)\n'
     'pasted = keys.paste_keys()\n'
     'say(copied=copied, pasted=pasted, pasted_to=key(GOAL, __OTHER_FRAME__),\n'
     '    kept=key(GOAL, __FRAME__), depth=state()["undo_depth"], cursor=state()["undo_cursor"])\n'),
    (UNDONE,
     'before = {"depth": state()["undo_depth"], "cursor": state()["undo_cursor"],\n'
     '          "at": key(GOAL, __OTHER_FRAME__), "kept": key(GOAL, __FRAME__)}\n'
     'undone = call("undo")\n'
     'say(before=before, undone=undone["ok"], after_at=key(GOAL, __OTHER_FRAME__),\n'
     '    after_kept=key(GOAL, __FRAME__), depth=state()["undo_depth"], cursor=state()["undo_cursor"])\n'),
    (MIXED,
     'call("clear_key_selection")\n'
     'call("_select_key", row=row_of("controller", GOAL)["identity"], frame=__FRAME__, mode="add")\n'
     'call("_select_key", row=row_of("bone", CENTER)["identity"], frame=__OTHER_FRAME__, mode="add")\n'
     'call("set_frame", frame=__FRAME__ - 1)\n'
     'copied = keys.copy_keys()\n'
     'call("set_frame", frame=__PASTED_TO__ - 1)\n'
     'pasted = keys.paste_keys()\n'
     'say(copied=copied, pasted=pasted, goal_at=key(GOAL, __PASTED_TO__),\n'
     '    center_at=key(CENTER, __CENTER_PASTED_TO__), depth=state()["undo_depth"], cursor=state()["undo_cursor"],\n'
     '    selected=selection_state()[0])\n'),
    (MIXED_UNDONE,
     'before = {"depth": state()["undo_depth"], "cursor": state()["undo_cursor"],\n'
     '          "goal": key(GOAL, __PASTED_TO__), "center": key(CENTER, __CENTER_PASTED_TO__)}\n'
     'call("undo")\n'
     'say(before=before, after_goal=key(GOAL, __PASTED_TO__), after_center=key(CENTER, __CENTER_PASTED_TO__),\n'
     '    kept_goal=key(GOAL, __FRAME__), kept_center=key(CENTER, __OTHER_FRAME__),\n'
     '    depth=state()["undo_depth"], cursor=state()["undo_cursor"])\n'),
    (CUT,
     'select_key(row_of("controller", GOAL)["identity"], __FRAME__)\n'
     'call("set_frame", frame=__FRAME__)\n'
     'cut = keys.cut_keys()\n'
     'gone = key(GOAL, __FRAME__)\n'
     'back = keys.paste_keys()\n'
     'restored = key(GOAL, __FRAME__)\n'
     'select_key(row_of("controller", GOAL)["identity"], __FRAME__)\n'
     'deleted = call("_delete_key")\n'
     'say(cut=cut, gone=gone, pasted=back, restored=restored, deleted=deleted,\n'
     '    after_delete=key(GOAL, __FRAME__), row_after=row_of("controller", GOAL))\n'),
    (STALE,
     'row = row_of("controller", GOAL)["identity"]\n'
     'call("_select_key", row=row, frame=__OTHER_FRAME__, mode="add")\n'
     'center = row_of("bone", CENTER)["identity"]\n'
     'call("_select_key", row=center, frame=__OTHER_FRAME__, mode="add")\n'
     'call("_select_key", row=center, frame=__OTHER_FRAME__, mode="remove")\n'
     'before = selection_state()\n'
     'refusals = []\n'
     'for action in (keys.cut_keys, lambda: key_actions.move_keys(__MOVED_BY__)):\n'
     '    try:\n'
     '        action()\n'
     '    except Refused as refused:\n'
     '        refusals.append(str(refused))\n'
     'say(before=before, after=selection_state(), refusals=refusals,\n'
     '    valid=key(GOAL, __OTHER_FRAME__), row=row, center=center)\n'),
    (COPIED_OUT,
     'a_scene()\n'
     'call("add_model", path=os.path.join(FIXTURES, "arms-without-ik.pmx"))\n'
     'call("select_row", row="model:0")\n'
     'a_key_written(GOAL, __FRAME__, __COPIED__)\n'
     'call("set_frame", frame=__FRAME__)\n'
     'select_key(row_of("controller", GOAL)["identity"], __FRAME__)\n'
     'copied = keys.copy_keys()\n'
     'say(order=[one["identity"] for one in state()["models"]], model_name=state()["model_name"],\n'
     '    copied=copied)\n'),
    (ELSEWHERE_MODEL,
     'first = state()["models"][0]["identity"]\n'
     'call("select_row", row="model:1")\n'
     'second = state()["model_identity"]\n'
     'call("set_frame", frame=__FRAME__)\n'
     'try:\n'
     '    pasted = {"refused": False, "result": keys.paste_keys()}\n'
     'except Refused as refused:\n'
     '    pasted = {"refused": True, "error": str(refused)}\n'
     'say(first=first, second=second, pasted=pasted, landed_here=key(GOAL, __FRAME__, model=second),\n'
     '    still_there=key(GOAL, __FRAME__, model=first))\n'),
    (DRIVEN,
     'a_scene()\n'
     'a_key_written(GOAL, 0, [2.0, 6.0, 0.0])\n'
     'say(driving=call("_ik_driving", name=ARM, frame=__DRIVEN_FRAME__)["data"], arm_row=row_of("bone", ARM),\n'
     '    arm_at=key(ARM, 0))\n'),
    (PRECHECK,
     'select_key(row_of("bone", ARM)["identity"], 0)\n'
     'call("set_frame", frame=0)\n'
     'copied = keys.copy_keys()\n'
     'call("set_frame", frame=__DRIVEN_FRAME__)\n'
     'try:\n'
     '    pasted = {"refused": False, "result": keys.paste_keys()}\n'
     'except Refused as refused:\n'
     '    pasted = {"refused": True, "error": str(refused)}\n'
     'gate = call("motion_set_key", name=ARM, frame=__DRIVEN_FRAME__, rotation=__ROTATION__)\n'
     'say(copied=copied, pasted=pasted, gate=gate,\n'
     '    arm_at_the_frame=key(ARM, __DRIVEN_FRAME__), arm_at_the_old_frame=key(ARM, 0))\n'),
    (PACKAGED,
     'a_scene()\n'
     'a_key_written(GOAL, __FRAME__, __COPIED__)\n'
     'a_key_written(GOAL, 30, __FURTHER__)\n'
     'select_key(row_of("controller", GOAL)["identity"], __FRAME__)\n'
     'moved = key_actions.move_keys(__MOVED_BY__)\n'
     'after_move = {"at": key(GOAL, __FRAME__ + __MOVED_BY__), "left": key(GOAL, __FRAME__)}\n'
     'call("clear_key_selection")\n'
     'call("_select_key", row=row_of("controller", GOAL)["identity"], frame=__FRAME__ + __MOVED_BY__, mode="add")\n'
     'call("_select_key", row=row_of("controller", GOAL)["identity"], frame=30, mode="add")\n'
     'turned = key_actions.reverse_keys()\n'
     'say(moved=moved, after_move=after_move, turned=turned,\n'
     '    frames=row_of("controller", GOAL)["key_frames"],\n'
     '    at_the_top=key(GOAL, 30), at_the_bottom=key(GOAL, __FRAME__ + __MOVED_BY__))\n'),
)

_READING = []


def _blocks_of(answer, label):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (label, json.dumps(answer, ensure_ascii=False)[-1400:]))
    blocks = [json.loads(line[len(MARK):]) for line in (answer.get("stdout") or "").splitlines()
              if line.startswith(MARK)]
    if not blocks:
        raise AssertionError("%s printed no reading: %s" % (label, (answer.get("stderr") or "")[-1400:]))
    return blocks


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__SPECS__", repr(SPECS))
               .replace("__FIXTURES__", repr(FIXTURES)).replace("__PLUGINS__", repr(PLUGINS))
               .replace("__GOAL__", repr(GOAL)).replace("__ARM__", repr(ARM))
               .replace("__CENTER__", repr(CENTER)))
    seen = {}
    with Port(label="t147-the-clipboard-carries-one-motion-key", env={"MMDM_DATA_DIR": exe_dir}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % " / ".join(port.lines[-20:]))
        for label, code in REQUESTS:
            body = (code.replace("__FRAME__", str(FRAME)).replace("__OTHER_FRAME__", str(OTHER_FRAME))
                    .replace("__PASTED_TO__", str(PASTED_TO)).replace("__CENTER_PASTED_TO__", str(CENTER_PASTED_TO))
                    .replace("__MOVED_BY__", str(MOVED_BY))
                    .replace("__DRIVEN_FRAME__", str(DRIVEN_FRAME))
                    .replace("__COPIED__", repr(COPIED)).replace("__ELSEWHERE__", repr(ELSEWHERE))
                    .replace("__CENTER_AT__", repr(CENTER_AT)).replace("__FURTHER__", repr(FURTHER))
                    .replace("__ROTATION__", repr(ROTATION)))
            for block in _blocks_of(run_code(port.port, prelude + "\n" + body), label):
                seen[label] = block
    _READING.append(seen)
    return seen


def _fold(value, limit=1200):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def _numbers(values):
    return [round(float(one), 5) for one in values or []]


def _written(key):
    return _numbers(key.get("translation"))


class TheClipboardCarriesOneMotionKeyTest(unittest.TestCase):

    def test_a_controller_key_is_copied_and_pasted_onto_another_frame(self):
        reading = the_reading()
        scene = reading[SCENE]
        goal = scene["goal_row"]
        self.assertEqual(goal.get("kind"), "controller",
                         "这一行不是控制器行: %s" % _fold(goal))
        self.assertEqual(goal.get("name"), GOAL, _fold(goal))
        self.assertEqual(goal.get("key_frames"), [FRAME, OTHER_FRAME],
                         "控制器的键没有落在控制器自己那一行上: %s" % _fold(goal))
        self.assertEqual(_written(scene["goal_at"]), COPIED, _fold(scene["goal_at"]))
        self.assertEqual(_written(scene["other_at"]), ELSEWHERE, _fold(scene["other_at"]))

        onto = reading[ONTO]
        self.assertEqual(onto["pasted"]["frames"], [OTHER_FRAME, OTHER_FRAME])
        self.assertEqual(_written(onto["pasted_to"]), COPIED,
                         "落下的目标值不是剪贴板带过去的那一份: %s" % _fold(onto["pasted_to"]))
        self.assertEqual(_written(onto["kept"]), COPIED, "源帧的那条键被搬走了: %s" % _fold(onto["kept"]))

        undone = reading[UNDONE]
        self.assertEqual(undone["before"]["cursor"], onto["cursor"] + 1,
                         "一次粘贴不是一格: 游标 %r -> %r" % (onto["cursor"], undone["before"]["cursor"]))
        self.assertEqual(_written(undone["before"]["at"]), COPIED,
                         "粘贴在这一次请求结束时就没了: %s" % _fold(undone["before"]["at"]))
        self.assertEqual(undone["undone"], True, _fold(undone))
        self.assertEqual(_written(undone["after_at"]), ELSEWHERE,
                         "撤销没有把那一帧原来的值还回来: %s" % _fold(undone["after_at"]))
        self.assertEqual(_written(undone["after_kept"]), COPIED, _fold(undone["after_kept"]))
        self.assertEqual(undone["depth"], undone["before"]["depth"],
                         "撤销改动了历史本身的长度: %r -> %r" % (undone["before"]["depth"], undone["depth"]))
        self.assertEqual(undone["cursor"], undone["before"]["cursor"] - 1,
                         "撤销没有把游标退一格: %r -> %r" % (undone["before"]["cursor"], undone["cursor"]))
        print("%s controller key %r -> frame %d: %r -> %r" % (MARK, COPIED, OTHER_FRAME, ELSEWHERE, COPIED))

    def test_a_mixed_selection_lands_as_one_step(self):
        reading = the_reading()
        mixed = reading[MIXED]
        self.assertEqual(mixed["copied"]["anchor"], FRAME - 1)
        self.assertEqual(mixed["pasted"]["frames"], [PASTED_TO, CENTER_PASTED_TO])
        self.assertEqual(_written(mixed["goal_at"]), COPIED, _fold(mixed["goal_at"]))
        self.assertEqual(_written(mixed["center_at"]), CENTER_AT, _fold(mixed["center_at"]))
        self.assertEqual(sorted(frame for _, frame in mixed["selected"]), [PASTED_TO, CENTER_PASTED_TO])

        undone = reading[MIXED_UNDONE]
        self.assertEqual(undone["before"]["cursor"], mixed["cursor"] + 1,
                         "一次混选粘贴不是一格: 游标 %r -> %r" % (mixed["cursor"], undone["before"]["cursor"]))
        self.assertEqual(_written(undone["before"]["center"]), CENTER_AT, _fold(undone["before"]))
        self.assertIs(undone["after_goal"].get("found"), False,
                      "撤销之后控制器键还落在粘贴的那一帧上: %s" % _fold(undone["after_goal"]))
        self.assertIs(undone["after_center"].get("found"), False,
                      "撤销之后骨键还落在粘贴的那一帧上: %s" % _fold(undone["after_center"]))
        self.assertEqual(_written(undone["kept_goal"]), COPIED, _fold(undone["kept_goal"]))
        self.assertEqual(_written(undone["kept_center"]), CENTER_AT, _fold(undone["kept_center"]))
        self.assertEqual(undone["cursor"], undone["before"]["cursor"] - 1, _fold(undone))
        print("%s mixed %r and %r -> frame %d in one step" % (MARK, COPIED, CENTER_AT, PASTED_TO))

    def test_a_paste_into_another_model_is_refused_by_name(self):
        reading = the_reading()
        copied = reading[COPIED_OUT]
        self.assertEqual(len(copied["order"]), 2, "这里没有两个模型: %r" % (copied["order"],))
        self.assertEqual(copied["copied"]["keys"], 1)

        refused = reading[ELSEWHERE_MODEL]
        self.assertIs(refused["pasted"].get("refused"), True,
                      "跨模型粘贴控制器键没有被拒绝: %s" % _fold(refused["pasted"]))
        error = refused["pasted"].get("error") or ""
        self.assertIn(refused["first"], error,
                      "拒绝没有点名剪贴板来源的那个模型 %r: %s" % (refused["first"], _fold(error)))
        self.assertIn(refused["second"], error,
                      "拒绝没有点名站着的这个模型 %r: %s" % (refused["second"], _fold(error)))
        self.assertIn(copied["model_name"], error,
                      "拒绝没有点名模型的名字 %r: %s" % (copied["model_name"], _fold(error)))
        self.assertNotEqual(refused["first"], refused["second"], "两个模型的身份是同一个: %s" % _fold(refused))
        self.assertIs(refused["landed_here"].get("found"), False,
                      "拒绝之前已经落下了一条键: %s" % _fold(refused["landed_here"]))
        self.assertIs(refused["still_there"].get("found"), True,
                      "拒绝把来源模型的那条键带走了: %s" % _fold(refused["still_there"]))
        print("%s cross-model refusal: %s" % (MARK, _fold(error)))

    def test_the_built_in_scripts_and_the_packaged_plugin_carry_one_kind(self):
        reading = the_reading()
        cut = reading[CUT]
        self.assertEqual(cut["cut"]["deleted"], 1)
        self.assertIs(cut["gone"].get("found"), False, "剪切没有把那条控制器键拿走: %s" % _fold(cut["gone"]))
        self.assertEqual(_written(cut["restored"]), COPIED, _fold(cut["restored"]))
        self.assertIs(cut["deleted"].get("ok"), True, _fold(cut["deleted"]))
        self.assertEqual(cut["deleted"]["data"].get("keys"), 1,
                         "删除的宾语的个数不是一条键: %s" % _fold(cut["deleted"]))
        self.assertIs(cut["after_delete"].get("found"), False,
                      "删除没有拿走那条控制器键: %s" % _fold(cut["after_delete"]))
        self.assertEqual(cut["row_after"].get("key_frames"), [OTHER_FRAME],
                         "删除动了同一条轨上的另一条键: %s" % _fold(cut["row_after"]))

        packaged = reading[PACKAGED]
        self.assertEqual(packaged["moved"].get("keys"), 1, _fold(packaged["moved"]))
        self.assertEqual(packaged["moved"].get("written"), 1, _fold(packaged["moved"]))
        self.assertEqual(_written(packaged["after_move"]["at"]), COPIED,
                         "插件移动之后的目标值不是原来那一份: %s" % _fold(packaged["after_move"]))
        self.assertIs(packaged["after_move"]["left"].get("found"), False,
                      "插件移动之后旧帧上的键还在: %s" % _fold(packaged["after_move"]))
        self.assertEqual(packaged["turned"].get("written"), 2, _fold(packaged["turned"]))
        self.assertEqual(packaged["frames"], [FRAME + MOVED_BY, 30], _fold(packaged["frames"]))
        self.assertEqual(_written(packaged["at_the_top"]), COPIED,
                         "反转之后落点上不是另一条键的值: %s" % _fold(packaged["at_the_top"]))
        self.assertEqual(_written(packaged["at_the_bottom"]), FURTHER,
                         "反转之后落点上不是另一条键的值: %s" % _fold(packaged["at_the_bottom"]))

    def test_stale_selection_refuses_the_whole_batch(self):
        stale = the_reading()[STALE]
        held, anchor, main = stale["before"]
        self.assertCountEqual(held, [[stale["row"], FRAME], [stale["row"], OTHER_FRAME]])
        self.assertEqual(anchor, [stale["center"], OTHER_FRAME])
        self.assertEqual(main, [stale["row"], OTHER_FRAME])
        self.assertEqual(stale["after"], stale["before"])
        self.assertEqual(len(stale["refusals"]), 2)
        self.assertEqual(_written(stale["valid"]), ELSEWHERE)

    def test_the_precheck_on_a_driven_link_is_the_write_gates_rule(self):
        reading = the_reading()
        driven = reading[DRIVEN]
        self.assertIs(driven["driving"].get("driven"), True,
                      "这一帧没有链接管这根骨，预检无从谈起: %s" % _fold(driven["driving"]))
        chain = driven["driving"]["chain"]
        self.assertEqual(driven["driving"]["frame"], DRIVEN_FRAME, _fold(driven["driving"]))
        self.assertIs(driven["arm_at"].get("found"), True, _fold(driven["arm_at"]))

        precheck = reading[PRECHECK]
        self.assertIs(precheck["pasted"].get("refused"), True,
                      "被驱动链上的骨键预检没有拦下这一批: %s" % _fold(precheck["pasted"]))
        refusal = precheck["pasted"].get("error") or ""
        gate = precheck["gate"].get("error") or ""
        self.assertIn(chain, refusal, "预检的拒绝没有点名那条链 %r: %s" % (chain, _fold(refusal)))
        self.assertIn(chain, gate, "写门的拒绝没有点名那条链 %r: %s" % (chain, _fold(gate)))
        for sentence, which in ((refusal, "预检"), (gate, "写门")):
            self.assertIn("frame %d" % DRIVEN_FRAME, sentence,
                          "%s的拒绝没有说出同一帧 %d: %s" % (which, DRIVEN_FRAME, _fold(sentence)))
        self.assertIs(precheck["arm_at_the_frame"].get("found"), False,
                      "被拒绝的那一批落下了一条键: %s" % _fold(precheck["arm_at_the_frame"]))
        self.assertIs(precheck["arm_at_the_old_frame"].get("found"), True,
                      "被拒绝的那一批把旧帧上的键搬走了: %s" % _fold(precheck["arm_at_the_old_frame"]))
        print("%s precheck and gate name %r at frame %d: %s" % (MARK, chain, DRIVEN_FRAME, _fold(refusal)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
