#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换人建不起来的时候，原来那一份工程一格都不动。

两半都落在产品自报的读数与盘上的字节上：
一、state：一次失败的 open_project（文件不在 / 文件在但读不成）前后逐格相同 —— 当前模型、帧、选择、
   撤销栈、项目路径、保存点、脏不脏，一格都不许动。
二、dump_bones：同一帧的骨世界矩阵那份产物，失败前后逐字节相同（产品的求值器写的，不是判据拼的）。

反证从判据这一侧伪造：把失败之后那一份读数里的一格改掉、把产物里的一个字节翻掉，同一条比较必须变红，
并且红里点名那一格 / 那一处相差。产品里没有为了让判据变红的开关。

判不了什么：报文的措辞（只判它说没说"原来那一份还在"这件事由读数与字节回答，不判句子怎么写）；
窗口那一侧（钟与画面）不在这里 —— 这一条判的是没有界面层的宿主上那两格。

WINDOWLESS: 这一条只需要会话自己：两次启动都是 mmdm.exe python，一条窗口都不起。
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

import hashing  # noqa: E402
import swap_support  # noqa: E402
import tmp_root  # noqa: E402
from swap_support import fold, ran, run_plan  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "content-rich.vmd")
TMP = tmp_root.tmp_dir("t406-a-failed-swap-leaves-the-project")

BONE = 1


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def state_problems(before, after, label):
    """失败之后那一份读数与失败之前那一份逐格比。"""
    problems = []
    for cell in sorted(set(before) | set(after)):
        if cell not in after:
            problems.append("%s: the failed swap dropped the state cell %r (before it read %r, after the swap it is"
                            " not there at all): a swap that cannot be built must leave every cell as it was"
                            % (label, cell, before[cell]))
        elif cell not in before:
            problems.append("%s: the failed swap added the state cell %r (it reads %r): a swap that cannot be built"
                            " must leave every cell as it was" % (label, cell, after[cell]))
        elif before[cell] != after[cell]:
            problems.append("%s: the state cell %r reads %r after a swap that could not be built, and it read %r"
                            " before it: the project that was open must be untouched cell for cell (expected %r,"
                            " got %r)" % (label, cell, after[cell], before[cell], before[cell], after[cell]))
    return problems


def bytes_problems(before, after, label):
    """同一帧那份骨产物逐字节比；红了就点名差在第几处。"""
    if before == after:
        return []
    where = "the two products differ in length"
    if len(before) == len(after):
        at = next(at for at in range(len(before)) if before[at] != after[at])
        where = "the first difference is at byte %d (0x%02x -> 0x%02x)" % (at, before[at], after[at])
    return ["%s: the bone product written after a swap that could not be built is not the product written before it"
            " (%d vs %d bytes, sha256 %s vs %s, %s): the dump has to be the same bytes"
            % (label, len(before), len(after), hashing.sha256_bytes(before), hashing.sha256_bytes(after), where)]


class AFailedSwapLeavesTheProject(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.project = work("the-project.json")
        cls.broken = work("a-project-that-cannot-be-read.json")
        with open(cls.broken, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"format": "mmdm.project/3", "scene": ')
        cls.missing = os.path.join(TMP, "no-such-project.json")
        if os.path.isfile(cls.missing):
            os.remove(cls.missing)

        maker, made = run_plan(MMDM, [
            {"call": "add_model", "params": {"path": MODEL}, "say": "add_model"},
            {"call": "open_motion", "params": {"path": MOTION}, "say": "open_motion"},
            {"call": "save_project", "params": {"path": cls.project}, "say": "save_project"},
            {"call": "state", "say": "state"},
        ], name="t406-make.json")
        if maker.returncode != 0:
            raise AssertionError("the run that writes the project failed (rc=%d): %s"
                                 % (maker.returncode, fold(maker.stderr or maker.stdout)))
        ran(made, "add_model")
        ran(made, "open_motion")
        ran(made, "save_project")
        made_state = ran(made, "state")["data"]
        cls.end_frame = int(made_state["end_frame"])
        cls.start_frame = int(made_state["start_frame"])
        if cls.end_frame <= cls.start_frame + 1:
            raise AssertionError("the fixture pair gives the timeline the range [%d, %d] and this criterion needs a"
                                 " second frame inside it to stand on" % (cls.start_frame, cls.end_frame))
        cls.standing = cls.start_frame + 1
        cls.other = min(cls.end_frame, cls.standing + 1)

        cls.before_dump = work("bones-before.jsonl")
        cls.after_missing_dump = work("bones-after-missing.jsonl")
        cls.after_broken_dump = work("bones-after-broken.jsonl")
        cls.proc, cls.said = run_plan(MMDM, [
            {"call": "open_project", "params": {"path": cls.project}, "say": "open_the_project"},
            {"call": "set_frame", "params": {"frame": cls.other}, "say": "stand_on_a_frame"},
            {"call": "select_bone", "params": {"index": BONE}, "say": "select_the_bone"},
            {"call": "keypose", "params": {"bone": "None", "frame": cls.other}, "say": "write_a_key"},
            {"call": "state", "say": "state_before"},
            {"call": "dump_bones", "params": {"output": cls.before_dump}, "say": "dump_before"},
            {"call": "open_project", "params": {"path": cls.missing}, "say": "swap_to_a_missing_file"},
            {"call": "state", "say": "state_after_missing"},
            {"call": "dump_bones", "params": {"output": cls.after_missing_dump}, "say": "dump_after_missing"},
            {"call": "open_project", "params": {"path": cls.broken}, "say": "swap_to_a_file_that_cannot_be_read"},
            {"call": "state", "say": "state_after_broken"},
            {"call": "dump_bones", "params": {"output": cls.after_broken_dump}, "say": "dump_after_broken"},
        ], name="t406-swap.json")

    def test_1_the_premise_is_a_project_with_a_model_a_key_and_a_frame(self):
        if self.proc.returncode != 0:
            self.fail("the run that drives the failed swaps did not finish (rc=%d): %s"
                      % (self.proc.returncode, fold(self.proc.stderr or self.proc.stdout)))
        before = ran(self.said, "state_before")["data"]
        self.assertTrue(before.get("has_session"), "the premise is a session and it reads has_session=%r"
                        % (before.get("has_session"),))
        self.assertEqual(before.get("project_path"), self.project,
                         "the session stands on the project %r, not on the one the run opened (%r)"
                         % (before.get("project_path"), self.project))
        self.assertTrue(before.get("has_model"), "the premise is a project with a model and it reads has_model=%r"
                        % (before.get("has_model"),))
        self.assertGreaterEqual(int(before.get("undo_depth") or 0), 1,
                                "the premise is a project with one key in its undo stack and it reads undo_depth=%r"
                                % (before.get("undo_depth"),))
        self.assertEqual(int(before.get("frame")), self.other,
                         "the session stands on the frame the run asked for (%d) and reads frame=%r"
                         % (self.other, before.get("frame")))
        self.assertEqual(before.get("selected_bone"), BONE,
                         "the premise is a selected bone and the reading says selected_bone=%r"
                         % (before.get("selected_bone"),))
        self.assertTrue(before.get("dirty"), "the premise is a project with an unsaved key and it reads dirty=%r"
                        % (before.get("dirty"),))
        dumped = ran(self.said, "dump_before")["data"]
        self.assertGreaterEqual(int(dumped.get("bones") or 0), 1,
                                "the bone product the premise rests on holds no bone: %r" % (dumped,))
        self.assertTrue(os.path.isfile(self.before_dump),
                        "the product %r the run asked to write is not on disk" % (self.before_dump,))
        self.assertGreater(len(read_bytes(self.before_dump)), 0, "the bone product on disk is empty")

    def test_2_the_two_swaps_really_failed(self):
        for tag in ("swap_to_a_missing_file", "swap_to_a_file_that_cannot_be_read"):
            answer = self.said.get(tag)
            self.assertIsNotNone(answer, "the run never answered %r" % (tag,))
            self.assertFalse(answer.get("ok"),
                             "%r came out ok: this arm needs a swap that cannot be built (%s)"
                             % (tag, fold("\n".join(answer.get("log") or []) or answer.get("text"))))

    def test_3_every_state_cell_is_the_one_the_failed_swap_found(self):
        before = ran(self.said, "state_before")["data"]
        problems = []
        problems.extend(state_problems(before, ran(self.said, "state_after_missing")["data"],
                                       "the swap to a missing file"))
        problems.extend(state_problems(before, ran(self.said, "state_after_broken")["data"],
                                       "the swap to a file that cannot be read"))
        print("[T406] the state cells the failed swap found: %s"
              % json.dumps({cell: before.get(cell) for cell in ("project_path", "frame", "undo_depth", "dirty",
                                                                "selected_bone", "model_name")},
                           sort_keys=True))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_4_the_bone_product_is_the_same_bytes(self):
        before = read_bytes(self.before_dump)
        problems = []
        problems.extend(bytes_problems(before, read_bytes(self.after_missing_dump), "the swap to a missing file"))
        problems.extend(bytes_problems(before, read_bytes(self.after_broken_dump),
                                       "the swap to a file that cannot be read"))
        print("[T406] the bone product: %d bytes sha256=%s" % (len(before), hashing.sha256_bytes(before)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_5_a_cell_that_moved_after_the_failed_swap_turns_it_red(self):
        before = ran(self.said, "state_before")["data"]
        after = dict(ran(self.said, "state_after_missing")["data"])
        self.assertEqual(state_problems(before, after, "control"), [],
                         "the control arm is red to begin with: this comparison spins on nothing")
        after["frame"] = int(after["frame"]) + 1
        problems = state_problems(before, after, "a moved frame")
        self.assertTrue(problems, "a state cell that moved over a failed swap is still judged as fine")
        self.assertIn("frame", "\n".join(problems),
                      "the criterion went red without naming the cell that moved: %r" % (problems,))

    def test_6_a_byte_that_moved_in_the_product_turns_it_red(self):
        before = read_bytes(self.before_dump)
        self.assertEqual(bytes_problems(before, read_bytes(self.after_missing_dump), "control"), [],
                         "the control arm is red to begin with: this comparison spins on nothing")
        forged = bytearray(before)
        forged[len(forged) // 2] ^= 0xFF
        problems = bytes_problems(before, bytes(forged), "a flipped byte")
        self.assertTrue(problems, "a product byte that moved over a failed swap is still judged as fine")
        self.assertIn("byte", "\n".join(problems),
                      "the criterion went red without naming where the bytes differ: %r" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
