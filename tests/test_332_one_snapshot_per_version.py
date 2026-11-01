#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17：每个写点推进同一个版本号 —— 一份版本只算一次快照。

会话状态那一份快照按版本命中；这一条判的是"版本号由哪些写点推进"：帧、选择、形态行、撤销、编辑、
存盘、预览档各推进一次，于是每一条这样的命令只付一次快照，而它自己那一份答案里读到的是新值。
读一次状态不推进版本：那种命令一格都不付。判据按"这一次读数与上一份逐字不同"来判，
不是按"产品今天把哪几个字段写进了键"来判。

一、读一条状态不付钱：两次读之间什么都没有动，那一格长 0，而那几格与上一份逐字相同。
二、每个写点推进一次：七种写法各一条命令，每条命令的 state_and_log 恰好长 1（这一份版本只算一次），
   而它答案里那一格是新值（帧 / 选中骨 / 选中形态 / 撤销游标 / 脏位两向 / 预览档）。
三、反证（改答案里的值）：把某一条的读数换成 0 或 2、或把那一格换成上一份的值，第二条必红并点名
   判什么 / 期望什么 / 实际拿到什么。

判不了什么

- 不判窗口里"面板、标题、状态行各要一次"是否真的消失（那要 GUI 侧计数）；只判命令路径。
- 不判别的写点没有漏（比如"当前模型换了"）：这一条点名的是这七种，漏掉的那种要它自己的判据。
- 不判墙钟。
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

import ground_truth                                       # noqa: E402
import tmp_root                                           # noqa: E402
from control_port_support import run_code                  # noqa: E402
from door_support import door_script                      # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402

TMP = tmp_root.tmp_dir("t332-one-snapshot-per-version")
PHASE = "state_and_log"
CALLS = "calls"
FRAME = 11
BONE = 2
MORPH_ROW = 0
PREVIEW_REAL_TIME = "real-time"
READ_PHASES = "import mmdm\nresult = mmdm.execute_operator('phases')['data']\n"
STATE_TAIL = "\nresult['state'] = mmdm.invoke_operator('state')['data']\n"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


ROW_MODEL = "".join(line + chr(10) for line in [
    "import mmdm",
    "result['row_model'] = mmdm.invoke_operator('row_model')['data']",
    "result['state'] = mmdm.invoke_operator('state')['data']",
])


def names_of(rows, kind):
    picked = [row for row in rows if row.get("kind") == kind]
    picked.sort(key=lambda row: int(str(row.get("identity", ":0")).rsplit(":", 1)[1]))
    return [row.get("name") for row in picked]


def the_asset(port):
    """这份资产自己声明的名字：会话自己的读数（骨行、形态行与状态里的模型名）。"""
    seen = run_code(port.port, ROW_MODEL).get("result") or {}
    rows = (seen.get("row_model") or {}).get("rows") or []
    return {"name": (seen.get("state") or {}).get("model_name"),
            "bones": names_of(rows, "bone"), "morphs": names_of(rows, "morph")}


def calls_of(block):
    return {name: int((block.get(name) or {}).get(CALLS) or 0) for name in sorted(block)}


def one_snapshot_problems(calls, label):
    """二：一个写点把版本推进一次，于是这一条命令只算一次快照。"""
    if isinstance(calls, bool) or not isinstance(calls, int):
        return ["%s: this bracket carries no call count for %s (it reads %r): how many snapshots one command makes"
                " is what this criterion is about" % (label, PHASE, calls)]
    if calls != 1:
        return ["%s: %s ran %d time(s) inside one command that moved one version; one version is one snapshot"
                " (expected 1, got %d)" % (label, PHASE, calls, calls)]
    return []


def no_snapshot_problems(calls, label):
    """一：读一条状态不推进版本，于是它一格都不付。"""
    if isinstance(calls, bool) or not isinstance(calls, int):
        return ["%s: this bracket carries no call count for %s (it reads %r)" % (label, PHASE, calls)]
    if calls != 0:
        return ["%s: %s ran %d time(s) inside a read that moved nothing; the snapshot the version already has is"
                " the one it answers with (expected 0, got %d)" % (label, PHASE, calls, calls)]
    return []


def the_new_value_problems(state, cell, expected, label):
    got = state.get(cell)
    if got != expected:
        return ["%s: the answer's %r cell reads %r where this reading expects %r: this command moved that fact, so"
                " the snapshot it hands back is the one made after it" % (label, cell, got, expected)]
    return []


class TheOneSnapshotPerVersionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.project = os.path.join(TMP, "session.mmmproject")
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow(label="t332-one-snapshot")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all")
        cls.steps = []
        cls.bracket("the door", door_script(cls.model, cls.motion))
        cls.asset = the_asset(cls.port)
        cls.bracket("a state read after the door", "mmdm.invoke_operator('state')['data']")
        cls.bracket("a second state read", "mmdm.invoke_operator('state')['data']")
        cls.bracket("a set_frame command", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME)
        cls.bracket("a select_bone command", "mmdm.invoke_operator('select_bone', index=%d)['data']" % BONE)
        cls.bracket("an edit_pose command",
                    "mmdm.invoke_operator('edit_pose', component='py', value=2.25)['data']")
        cls.bracket("an undo command", "mmdm.invoke_operator('undo')['data']")
        cls.bracket("a morph row", "mmdm.invoke_operator('select_row', row='morph:%d')['data']" % MORPH_ROW)
        cls.bracket("a save_project command", "mmdm.invoke_operator('save_project', path=%r)['data']" % cls.project)
        cls.bracket("a set_preview command", "mmdm.invoke_operator('set_preview', name=%r)['data']" % PREVIEW_REAL_TIME)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def phases(cls):
        answer = run_code(cls.port.port, READ_PHASES)
        if answer.get("status") != "ok":
            raise AssertionError("the phase table did not run: %s" % fold(answer.get("message")))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = calls_of(cls.phases())
        answer = run_code(cls.port.port, "import mmdm\n" + code + STATE_TAIL)
        after = calls_of(cls.phases())
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        state = (answer.get("result") or {}).get("state")
        delta = {name: after[name] - before[name] for name in before}
        cls.steps.append({"label": label, "state": state if isinstance(state, dict) else {},
                          "calls": delta.get(PHASE)})
        return cls.steps[-1]

    def step_named(self, label):
        for step in self.steps:
            if step["label"] == label:
                return step
        raise AssertionError("this run has no step %r (it has %r)" % (label, [step["label"] for step in self.steps]))

    def test_a_read_moves_nothing_and_pays_for_nothing(self):
        """一：两次读之间什么都没有动。"""
        first = self.step_named("a state read after the door")
        second = self.step_named("a second state read")
        problems = no_snapshot_problems(first["calls"], "a state read after the door")
        problems += no_snapshot_problems(second["calls"], "a second state read")
        for cell in ("selected_bone", "selected_morph", "dirty", "account_lines", "frame", "preview",
                     "undo_depth", "undo_cursor", "model_name"):
            if first["state"].get(cell) != second["state"].get(cell):
                problems.append("the two reads of one version disagree on %r (%r / %r)"
                                % (cell, first["state"].get(cell), second["state"].get(cell)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T332] A: two reads of one version charged %s %r and %r"
              % (PHASE, first["calls"], second["calls"]))

    def test_every_write_point_moves_the_version_once(self):
        """二：七种写法各推进一次版本，那一条命令只算一次快照，答案里那一格是新值。"""
        framed = self.step_named("a set_frame command")
        boned = self.step_named("a select_bone command")
        morphed = self.step_named("a morph row")
        edited = self.step_named("an edit_pose command")
        undone = self.step_named("an undo command")
        saved = self.step_named("a save_project command")
        previewed = self.step_named("a set_preview command")
        problems = []
        for step in (framed, boned, morphed, edited, undone, saved, previewed):
            problems += one_snapshot_problems(step["calls"], step["label"])
        problems += the_new_value_problems(framed["state"], "frame", FRAME, "a set_frame command")
        problems += the_new_value_problems(boned["state"], "selected_bone_name", self.asset["bones"][BONE],
                                          "a select_bone command")
        problems += the_new_value_problems(morphed["state"], "selected_morph", self.asset["morphs"][MORPH_ROW],
                                          "a morph row")
        problems += the_new_value_problems(edited["state"], "dirty", True, "an edit_pose command")
        problems += the_new_value_problems(undone["state"], "undo_cursor", edited["state"].get("undo_depth", 0) - 1,
                                          "an undo command")
        problems += the_new_value_problems(saved["state"], "dirty", False, "a save_project command")
        problems += the_new_value_problems(previewed["state"], "preview", PREVIEW_REAL_TIME, "a set_preview command")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T332] B: %s"
              % ", ".join("%s=%r" % (step["label"].split(" ", 1)[1], step["calls"])
                          for step in (framed, boned, morphed, edited, undone, saved, previewed)))
        print("[T332] C: frame %r / bone %r / morph %r / dirty %r -> %r / undo cursor %r / preview %r"
              % (framed["state"].get("frame"), boned["state"].get("selected_bone_name"),
                 morphed["state"].get("selected_morph"), edited["state"].get("dirty"), saved["state"].get("dirty"),
                 undone["state"].get("undo_cursor"), previewed["state"].get("preview")))

    def test_a_doctored_reading_is_red(self):
        """三：把读数或那一格换成别的值，第二条必红。"""
        for doctored in (0, 2, 9):
            problems = one_snapshot_problems(doctored, "a doctored reading")
            self.assertTrue(problems, "a command charged %d time(s) is still judged as one snapshot" % doctored)
            self.assertIn("expected 1", " ".join(problems))
            self.assertIn("got %d" % doctored, " ".join(problems))
            self.assertIn(PHASE, " ".join(problems))
        stale = one_snapshot_problems(1, "a doctored reading")
        self.assertEqual(stale, [], "one snapshot is judged as more than one")
        self.assertTrue(no_snapshot_problems(1, "a doctored read"), "a read that pays for a snapshot is judged as free")
        self.assertIn("got 1", " ".join(no_snapshot_problems(1, "a doctored read")))
        value = the_new_value_problems({"frame": 0}, "frame", FRAME, "a doctored answer")
        self.assertTrue(value, "an answer that still carries the previous frame is judged as the new one")
        self.assertIn("frame", " ".join(value))
        self.assertIn("expects 11", " ".join(value))
        self.assertIn("reads 0", " ".join(value))
        print("[T332] D: doctored %s | %s" % (one_snapshot_problems(2, "doctored")[0][:150],
                                              value[0][:150]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
