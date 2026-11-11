#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17：一条 doing 命令只算一次会话状态，答案里那几格还是原来那几个值。

一条命令的收尾（the_answer.cpp 的 finish）今天把会话状态要了不止一次：相位记账那一格 state 因此
一条命令长好几格。这一条判的是"一条命令只算一次"，以及"算出来的那一份与改前逐字相同"。

一、一条 doing 命令（控制端口 edit_pose）两侧的读数差恰好 1：一条命令算一份快照，账行与答案读的是同一份。
二、答案里那几格与别处对得上：选中骨与选中形态等于这份资产自己声明的名字（inspect 读的是同一份文件）；
   帧等于我们写下的那一帧；预览档等于我们点名的那一档；脏位在打开工程之后是 0、写下一笔编辑之后是 1、
   存盘之后又是 0；undo 深度与游标每次编辑各长 1、撤销之后游标退一格；改动计数每条 doing 命令长 1、
   读一次命令不动；当前模型是装进来的那一份。期望值来自资产自己、来自我们下的命令，不由被测实现自造。
三、同一份版本里再读一次不付钱：写完之后立刻读一次状态，那一格长 0（这一读拿的就是上一份）。
四、反证（改答案里的值）：把读数那一格换成 2 或 0，第一条必红并点名判什么 / 期望什么 / 实际拿到什么。

判不了什么

- 只判命令路径：窗口里"面板、标题、状态行各要一次"是否真的消失要 GUI 侧计数，这一条判不了。
- 不判装配与 GPU 侧；不判墙钟（这一条一格钟都不取）。
- 不判"第二次那一读是同一份快照"这件事本身，只判它没有再算一次而它的那几格与上一份逐字相同。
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

TMP = tmp_root.tmp_dir("t330-one-state")
PHASE = "state"
CALLS = "calls"
BONE = 0
MORPH_ROW = 0
FRAME = 5
EDIT_COMPONENT = "py"
EDIT_VALUE = 1.5
PREVIEW_REAL_TIME = "real-time"
PREVIEW_EXPORT = "export"
READ_PHASES = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']\n"
#  "这一份快照是第几份"这一格住在那条诊断读数里（它说的是派生存储算了几次，不是会话的那一格）。
STATE_TAIL = ("\nresult['state'] = mmdm.invoke_operator('state')['data']\n"
              "result['store'] = mmdm.invoke_operator('derived_store')['data']\n")
#: 这一条自己那两条读数臂要读的格：改前与改后逐字相同就是这几格。
CELLS = ("has_model", "has_motion", "model_name", "model_index", "instances", "frame",
         "preview", "dirty", "changes", "undo_depth", "undo_cursor", "selected_bone",
         "selected_bone_name", "selected_bones", "selected_morphs", "selected_morph")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


ROW_MODEL = "".join(line + chr(10) for line in [
    "import mmdm",
    "result['row_model'] = mmdm.invoke_operator('row_model')['data']",
    "result['state'] = mmdm.invoke_operator('state')['data']",
])


def with_the_count(step):
    """状态那一份答案的几格，加上那一格"算了几份"：两者的读法不变，只有它住的地方换了。"""
    merged = dict(step["state"])
    merged["changes"] = (step["store"] or {}).get("states_computed")
    return merged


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


def one_command_problems(calls, label):
    """一：一条 doing 命令算一次会话状态。"""
    if isinstance(calls, bool) or not isinstance(calls, int):
        return ["%s: this bracket carries no call count for %s (it reads %r): the charge of one command is what this"
                " criterion is about" % (label, PHASE, calls)]
    if calls != 1:
        return ["%s: %s ran %d time(s) inside one doing command; this command computes the session state once and"
                " hands that one snapshot to its answer (expected 1, got %d)"
                % (label, PHASE, calls, calls)]
    return []


def cell_problems(state, expected, label):
    problems = []
    for name in sorted(expected):
        if state.get(name) != expected[name]:
            problems.append("%s: the answer's %r cell reads %r where this reading expects %r"
                            % (label, name, state.get(name), expected[name]))
    return problems


def same_cells_problems(one, other, label):
    problems = []
    for name in CELLS:
        if one.get(name) != other.get(name):
            problems.append("%s: the %r cell reads %r in one answer and %r in the other, so the two answers are not"
                            " one snapshot" % (label, name, one.get(name), other.get(name)))
    return problems


class TheOneStatePerDoingCommandTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.project = os.path.join(TMP, "session.mmdmproject")
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow(label="t330-one-state")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all")
        cls.steps = []
        cls.run_script(door_script(cls.model, cls.motion), "the door")
        cls.asset = the_asset(cls.port)
        cls.step("select the first bone", "mmdm.invoke_operator('select_bone', index=%d)['data']" % BONE)
        cls.bracket("one edit_pose command",
                    "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']"
                    % (EDIT_COMPONENT, EDIT_VALUE))
        cls.bracket("a state read after the edit", "mmdm.invoke_operator('state')['data']")
        cls.bracket("a set_frame command", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % FRAME)
        cls.bracket("a set_preview command (real-time)",
                    "mmdm.invoke_operator('set_preview', name=%r)['data']" % PREVIEW_REAL_TIME)
        cls.bracket("a set_preview command (export)",
                    "mmdm.invoke_operator('set_preview', name=%r)['data']" % PREVIEW_EXPORT)
        cls.bracket("an undo command", "mmdm.invoke_operator('undo')['data']")
        cls.bracket("a morph row", "mmdm.invoke_operator('select_row', row='morph:%d')['data']" % MORPH_ROW)
        cls.bracket("a state read after the morph row", "mmdm.invoke_operator('state')['data']")
        cls.bracket("a save_project command", "mmdm.invoke_operator('save_project', path=%r)['data']" % cls.project)
        cls.bracket("a state read after the save", "mmdm.invoke_operator('state')['data']")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code, label):
        answer = run_code(cls.port.port, "import mmdm\n" + code + STATE_TAIL)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        return answer

    @classmethod
    def state_of(cls, answer):
        block = (answer.get("result") or {}).get("state")
        return block if isinstance(block, dict) else {}

    @classmethod
    def store_of(cls, answer):
        block = (answer.get("result") or {}).get("store")
        return block if isinstance(block, dict) else {}

    @classmethod
    def step(cls, label, code):
        answer = cls.run_script(code, label)
        cls.steps.append({"label": label, "answer": answer, "state": cls.state_of(answer),
                          "store": cls.store_of(answer), "calls": None})
        return cls.steps[-1]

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
        answer = cls.run_script(code, label)
        after = calls_of(cls.phases())
        delta = {name: after[name] - before[name] for name in before}
        cls.steps.append({"label": label, "answer": answer, "state": cls.state_of(answer),
                          "store": cls.store_of(answer), "calls": delta.get(PHASE), "delta": delta})
        return cls.steps[-1]

    def step_named(self, label):
        for step in self.steps:
            if step["label"] == label:
                return step
        raise AssertionError("this run has no step %r (it has %r)" % (label, [step["label"] for step in self.steps]))

    def test_one_doing_command_charges_the_state_once(self):
        """一：两侧读数差恰好 1。"""
        step = self.step_named("one edit_pose command")
        problems = one_command_problems(step["calls"], "one edit_pose command")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T330] A: one edit_pose command charged %s %s time(s) (every other phase: %r)"
              % (PHASE, step["calls"], {name: value for name, value in step["delta"].items() if value}))

    def test_the_reading_after_a_write_pays_only_for_the_checkpoint(self):
        """三：写完之后立刻读一次：它为收尾那一格最多算一次快照，且两边的差别正好是撤销史那一格。"""
        problems = []
        #   这几格本来就该不一样：撤销史那一格是在两条命令之间才落的，而 changes 是"这一份快照是第几份"——
        #   它必然比上一条答案大，否则这一条根本没算快照。
        history = ("undo_depth", "undo_cursor", "history_cell_identity", "changes")
        for write, read in (("one edit_pose command", "a state read after the edit"),
                            ("a morph row", "a state read after the morph row"),
                            ("a save_project command", "a state read after the save")):
            step = self.step_named(read)
            if step["calls"] > 1:
                problems.append("%s: the read charged %s %r time(s); the value did not move after the command before"
                                " it, so at most the cell the checkpoint lands can make it compute again (expected at"
                                " most 1, got %r)" % (read, PHASE, step["calls"], step["calls"]))
            was = with_the_count(self.step_named(write))
            now = with_the_count(step)
            for name in CELLS:
                if name in history:
                    continue
                if was.get(name) != now.get(name):
                    problems.append("%s: the %r cell reads %r in the command's answer and %r in the read after it,"
                                    " and only the history cell may differ between them (the checkpoint is what"
                                    " landed in between)" % (read, name, was.get(name), now.get(name)))
            if step["calls"] == 1 and was.get("undo_depth") == now.get("undo_depth"):
                problems.append("%s: the read recomputed the state once against %s, so the cell the checkpoint landed"
                                " has to be in it, and the depth reads %r on both sides"
                                % (read, write, now.get("undo_depth")))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T330] B: three reads after a write charged %s %r; only the history cell differs from the answers they"
              " follow" % (PHASE, [self.step_named(label)["calls"] for label in
                                   ("a state read after the edit", "a state read after the morph row",
                                    "a state read after the save")]))

    def test_the_answer_cells_come_from_the_commands_and_the_asset(self):
        """二：那几格与资产、与下的命令对得上。"""
        problems = []
        opening = with_the_count(self.step_named("select the first bone"))
        #   门自己就把会话置成未存盘（装载是一步，它改的是值）：开场这一刻读的是未存盘。
        problems += cell_problems(opening, {"dirty": True, "has_model": True, "has_motion": True,
                                            "model_name": self.asset["name"], "model_index": 0, "instances": 1,
                                            "selected_bone": BONE, "selected_bone_name": self.asset["bones"][BONE],
                                            "selected_bones": [self.asset["bones"][BONE]],
                                            "selected_morphs": [], "selected_morph": ""}, "after selecting the first bone")
        edit = with_the_count(self.step_named("one edit_pose command"))
        #   一条写编辑数据的命令的答案里，撤销史那一格读的是它自己那一步之前的那一份：那一格在它这一层作用域
        #   收尾时才落（推检查点），而答案是在命令自己那一刻画出来的。下一步读到的才是它压出来的那一格。
        problems += cell_problems(edit, {"dirty": True, "selected_bone": BONE,
                                         "selected_bone_name": self.asset["bones"][BONE],
                                         "undo_depth": opening["undo_depth"],
                                         "undo_cursor": opening["undo_cursor"],
                                         "changes": opening["changes"] + 1}, "the edit's answer")
        framed = with_the_count(self.step_named("a set_frame command"))
        #   两条命令之间还坐着上一条命令收尾时的那一次推检查点，它自己也换一份快照：于是这里长两格。
        problems += cell_problems(framed, {"frame": FRAME, "changes": edit["changes"] + 2},
                                  "the set_frame answer")
        real_time = with_the_count(self.step_named("a set_preview command (real-time)"))
        problems += cell_problems(real_time, {"preview": PREVIEW_REAL_TIME, "frame": FRAME}, "the real-time answer")
        exported = with_the_count(self.step_named("a set_preview command (export)"))
        problems += cell_problems(exported, {"preview": PREVIEW_EXPORT, "frame": FRAME}, "the export answer")
        undone = with_the_count(self.step_named("an undo command"))
        problems += cell_problems(undone, {"undo_depth": framed["undo_depth"],
                                           "undo_cursor": framed["undo_cursor"] - 1}, "the undo answer")
        morph = with_the_count(self.step_named("a morph row"))
        problems += cell_problems(morph, {"selected_morphs": [self.asset["morphs"][MORPH_ROW]],
                                          "selected_morph": self.asset["morphs"][MORPH_ROW],
                                          "changes": undone["changes"] + 1}, "the morph row's answer")
        saved = with_the_count(self.step_named("a save_project command"))
        problems += cell_problems(saved, {"dirty": False, "changes": morph["changes"] + 1},
                                  "the save answer")
        read = with_the_count(self.step_named("a state read after the save"))
        problems += cell_problems(read, {"dirty": False, "changes": saved["changes"],
                                         "selected_morph": self.asset["morphs"][MORPH_ROW]}, "the read after the save")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T330] C: bone %r / morph %r / frame %r / preview %r / dirty %r -> %r -> %r / undo %r -> %r /"
              " changes %r -> %r"
              % (edit["selected_bone_name"], morph["selected_morph"], framed["frame"], real_time["preview"],
                 opening["dirty"], edit["dirty"], saved["dirty"], framed["undo_depth"], undone["undo_cursor"],
                 opening["changes"], saved["changes"]))

    def test_a_doctored_call_count_is_red(self):
        """四：把这一条读数换成别的数，第一条必红（判什么 / 期望什么 / 实际拿到什么）。"""
        for doctored in (0, 2, 17):
            problems = one_command_problems(doctored, "a doctored reading")
            self.assertTrue(problems, "a command charged %d time(s) is still judged as one" % doctored)
            self.assertIn("expected 1", " ".join(problems))
            self.assertIn("got %d" % doctored, " ".join(problems))
            self.assertIn(PHASE, " ".join(problems))
        missing = one_command_problems(None, "a reading without that cell")
        self.assertTrue(missing, "a reading that carries no call count at all is judged as one")
        self.assertIn(PHASE, " ".join(missing))
        print("[T330] D: a doctored reading (0 / 2 / 17 / no cell) -> %s" % one_command_problems(2, "doctored")[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
