#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""起始帧成为可写的一格：算子判据走一台无窗口宿主。"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                               # noqa: E402
from control_port_support import run_code                     # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

TMP = tmp_root.tmp_dir("t483-the-start-frame-becomes-writable")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "\u652f\u70b9"
#: 键都在起始帧之前、之中与之后：最大有键帧因此是 100，起始帧改到 50 之后 0 与 40 落在它之前。
KEYS = (0, 40, 100)
START = 50
#: 可表示的最大帧号与它之外的一格：FrameIndex 是有符号 32 位。
MOST = 2147483647
BEYOND = 2147483648
MARK = "[T483] "

CALLS = """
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


def timeline():
    return call("timeline")["data"] or {}


def state():
    return call("state")["data"] or {}


def readings():
    held = state()
    line = timeline()
    return {"start": line.get("start_frame"), "frame": held.get("frame"),
            "state_start": held.get("start_frame"), "max": line.get("max_key_frame"),
            "state_max": held.get("max_key_frame"), "identity": held.get("edit_identity")}


def a_key(frame):
    return call("motion_set_key", name=__BONE__, frame=frame, translation=[0.1, 0.0, 0.0])


def a_session():
    call("new_project")
    call("new_project")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    for frame in __KEYS__:
        a_key(frame)


def saved(where):
    with open(where, encoding="utf-8") as handle:
        return json.load(handle)
"""

DOOR = CALLS + """
out = {}
a_session()
# 脚本自己的调用要到收尾才关那一步：先把键压成一格，再把起始帧那一笔压成一格，撤销才有东西可退。
call("push_checkpoint", label="keys")
out["before"] = readings()
out["raise"] = call("set_start_frame", frame=__START__)
call("push_checkpoint", label="start")
out["raised"] = readings()
out["save"] = call("save_project", path=__P_SAVED__, encoding="text")
document = saved(__P_SAVED__)
out["saved_start"] = document["project"]["scene"]["timeline"].get("start")
track = document["project"]["scene"]["models"][0]["motion"]["bone_tracks"][0]
out["saved_keys"] = [key.get("frame") for key in track["keys"]]

out["undo"] = call("undo")
out["undone"] = readings()

before_refusals = readings()
out["negative"] = call("set_start_frame", frame=-1)
out["negative_after"] = readings()
out["beyond"] = call("set_start_frame", frame=__BEYOND__)
out["beyond_after"] = readings()
out["refusals_before"] = before_refusals

out["raise_again"] = call("set_start_frame", frame=__START__)
out["again"] = readings()
out["save_again"] = call("save_project", path=__P_AGAIN__, encoding="text")
out["reopen"] = call("open_project", path=__P_AGAIN__)
out["reopened"] = readings()
out["reopened_saved_start"] = saved(__P_AGAIN__)["project"]["scene"]["timeline"].get("start")

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

def script_of(text, saved_name):
    body = text.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(BONE))
    body = body.replace("__KEYS__", repr(list(KEYS))).replace("__START__", str(START))
    body = body.replace("__BEYOND__", str(BEYOND)).replace("__MARK__", repr(MARK))
    body = body.replace("__P_SAVED__", repr(os.path.join(TMP, saved_name)))
    body = body.replace("__P_AGAIN__", repr(os.path.join(TMP, "again-" + saved_name)))
    return body


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


_ARMS = {}


def the_door_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    host = PortOnAHostWithNoWindow(label="t483-door")
    try:
        block = ran(host, script_of(DOOR, "door.mmdm.json"), "the door arm")
    finally:
        host.close()
    _ARMS["run"] = block
    return block


def raise_problems(door):
    problems = []
    if (door.get("raise") or {}).get("ok") is not True:
        problems.append("把起始帧改到第 %d 帧被拒绝了：%r" % (START, fold(str(door.get("raise")))))
        return problems
    raised = door.get("raised") or {}
    if raised.get("start") != START or raised.get("state_start") != START:
        problems.append("改完之后起始帧读作 %r（状态里 %r），而它改的就是第 %d 帧"
                        % (raised.get("start"), raised.get("state_start"), START))
    if raised.get("frame") != START:
        problems.append("起始帧改到第 %d 帧之后，当前帧是 %r，而不是被夹到第 %d 帧"
                        % (START, raised.get("frame"), START))
    if raised.get("max") != KEYS[-1]:
        problems.append("改完之后最大有键帧读作 %r，而键没有动过（最大的键仍在第 %d 帧）"
                        % (raised.get("max"), KEYS[-1]))
    if (door.get("save") or {}).get("ok") is not True:
        problems.append("存盘被拒绝了：%r" % (fold(str(door.get("save"))),))
    elif door.get("saved_start") != START:
        problems.append("存下来的工程里时间轴起始帧是 %r，而它改的就是第 %d 帧" % (door.get("saved_start"), START))
    if list(door.get("saved_keys") or []) != list(KEYS):
        problems.append("存下来的工程里那根骨的键是 %r，而改起始帧不该删掉任何键（原先是 %r）"
                        % (door.get("saved_keys"), list(KEYS)))
    return problems


def undo_problems(door):
    problems = []
    undone = door.get("undone") or {}
    if (door.get("undo") or {}).get("ok") is not True:
        problems.append("撤销起始帧那一步被拒绝了：%r" % (fold(str(door.get("undo"))),))
        return problems
    if undone.get("start") != 0:
        problems.append("撤销一次之后起始帧是 %r，而不是回到 0" % (undone.get("start"),))
    if undone.get("frame") != START:
        problems.append("撤销一次之后当前帧退到了 %r，而它该停在第 %d 帧（撤销只回编辑数据）"
                        % (undone.get("frame"), START))
    if undone.get("max") != KEYS[-1]:
        problems.append("撤销之后最大有键帧读作 %r，而键没有动过" % (undone.get("max"),))
    return problems


def refusal_problems(door):
    problems = []
    before = door.get("refusals_before") or {}
    for name, asked in (("negative", -1), ("beyond", BEYOND)):
        answer = door.get(name) or {}
        if answer.get("ok") is not False:
            problems.append("把起始帧给到 %d，这一问被接受了：%r" % (asked, fold(str(answer.get("data")))))
        after = door.get(name + "_after") or {}
        if after != before:
            problems.append("起始帧给到 %d 被拒绝之后，读数从 %r 变成了 %r：拒绝时一个值都不该改"
                            % (asked, before, after))
    return problems


def reopen_problems(door):
    problems = []
    reopened = door.get("reopened") or {}
    if (door.get("raise_again") or {}).get("ok") is not True:
        problems.append("第二次把起始帧改到第 %d 帧被拒绝了" % START)
    if (door.get("reopen") or {}).get("ok") is not True:
        problems.append("存回去的工程读不回来：%r" % (fold(str(door.get("reopen"))),))
        return problems
    if reopened.get("start") != START or reopened.get("state_start") != START:
        problems.append("读回来的起始帧是 %r（状态里 %r），而存下去的是第 %d 帧"
                        % (reopened.get("start"), reopened.get("state_start"), START))
    if door.get("reopened_saved_start") != START:
        problems.append("第二次存下来的工程里时间轴起始帧是 %r" % (door.get("reopened_saved_start"),))
    return problems


class TheStartFrameIsWritableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_door_arm()

    def test_raising_the_start_frame_brings_the_cursor_along(self):
        problems = raise_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] raised: %r keys=%r" % (self.door["raised"], self.door["saved_keys"]))

    def test_one_undo_takes_back_the_start_frame_and_leaves_the_cursor(self):
        problems = undo_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] undone: %r" % (self.door["undone"],))

    def test_a_frame_outside_the_range_is_refused_and_moves_nothing(self):
        problems = refusal_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] refusals: negative=%r beyond=%r"
              % (fold(str(self.door["negative"].get("text")))[:80],
                 fold(str(self.door["beyond"].get("text")))[:80]))

    def test_the_start_frame_survives_a_save_and_a_reopen(self):
        problems = reopen_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] reopened: %r saved=%r" % (self.door["reopened"].get("start"),
                                                self.door["reopened_saved_start"]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def test_a_cursor_that_stays_behind_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["raised"]["frame"] = 0
        problems = raise_problems(door)
        self.assertTrue(problems, "起始帧改高、当前帧却停在原处的读数被接受了")
        self.assertIn("夹到", " ".join(problems))
        print("[T483] counter-proof (a cursor left behind): %s" % problems[0][:200])

    def test_an_undo_that_takes_the_cursor_back_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["undone"]["frame"] = 0
        problems = undo_problems(door)
        self.assertTrue(problems, "撤销把当前帧也退回去的读数被接受了")
        self.assertIn("撤销只回编辑数据", " ".join(problems))
        print("[T483] counter-proof (an undo that moves the cursor): %s" % problems[0][:200])

    def test_a_refusal_that_changes_a_value_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["beyond_after"]["start"] = BEYOND
        problems = refusal_problems(door)
        self.assertTrue(problems, "拒绝时改了值的读数被接受了")
        self.assertIn("一个值都不该改", " ".join(problems))
        print("[T483] counter-proof (a refusal that writes): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
