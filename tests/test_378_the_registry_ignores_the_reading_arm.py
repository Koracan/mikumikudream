#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""注册表不再读那条注入：把它的名字连同一条读数的名字放进环境里，出口里的算子面一格都不动。

mmdm.exe --api-json 只读注册表、不起窗口，所以这一条两跑都很便宜：一次不带任何东西，一次带着
$MMDM_OPERATOR_READING_ARM=<某一条读数的名字>。判两件事：

一、两次交出来的算子面是同一个：同一个名字集合，每条算子的 ways / readonly / 参数表逐格相同，而且那一跑
   里 readonly 为真的算子不止一条（这一条不许空转）。产品也不为那条名字打一行字。
二、反证：把那一份出口里某一条改会话的算子的 readonly 翻成真（或把一条只读的翻成假），同一个判读必须红并
   点名那条算子。

判的是产品自报的那份出口，不读 src/ 下的任何文本；不取钟、不 sleep。
"""
import json
import os
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

MMDM = os.path.join(ROOT, "build", "mmdm.exe")
API_EXIT = "--api-json"
OPERATORS_KEY = "operators"
READING_ARM = "MMDM_OPERATOR_READING_ARM"
NAME, WAYS, READONLY, PARAMS = "name", "ways", "readonly", "params"


def the_face(arm=None):
    """一次 --api-json -> (算子面, 这一跑的全部输出)。arm 是那条名字的取值。"""
    env = dict(os.environ)
    for name in (READING_ARM, "MMDM_DATA_DIR", "MMDM_DATA_MODE", "MMDM_UI_LANG", "QT_QPA_PLATFORM"):
        env.pop(name, None)
    if arm is not None:
        env[READING_ARM] = arm
    proc = subprocess.run([MMDM, API_EXIT], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)
    blob = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        raise AssertionError("%s %s answered rc=%d: %s" % (MMDM, API_EXIT, proc.returncode, blob[-3000:]))
    payload = json.loads(proc.stdout or "{}")
    entries = payload.get(OPERATORS_KEY)
    if not isinstance(entries, list) or not entries:
        raise AssertionError("that exit reports %r under %r: not one operator means this criterion spins on"
                             " nothing" % (type(entries).__name__, OPERATORS_KEY))
    return entries, blob


def cells_of(entries):
    """算子面 -> {名字: (ways, readonly, 参数表)}；参数表按名字 / 类型 / 必填 / 取值比对。"""
    cells = {}
    for entry in entries:
        params = tuple((str(param.get("name")), str(param.get("type")), param.get("required"),
                        tuple(str(value) for value in (param.get("values") or [])))
                       for param in (entry.get(PARAMS) or []))
        cells[str(entry.get(NAME))] = (tuple(entry.get(WAYS) or []), entry.get(READONLY), params)
    return cells


def the_readings(cells):
    return sorted(name for name, (_ways, reading, _params) in cells.items() if reading is True)


def face_problems(plain, changed):
    """同一份算子面 -> [点名的行]（空 = 一格都没动）。"""
    problems = []
    only_plain = sorted(set(plain) - set(changed))
    only_changed = sorted(set(changed) - set(plain))
    if only_plain:
        problems.append("the second run has no operator %r at all (the first one has it)" % only_plain)
    if only_changed:
        problems.append("the second run has an operator %r the first one does not" % only_changed)
    for name in sorted(set(plain) & set(changed)):
        here, there = plain[name], changed[name]
        if here[1] != there[1]:
            problems.append("the operator %r reports %r in one run and %r in the other: whether a call changes"
                            " the session is the operator's own declaration, and no name in the environment"
                            " decides it" % (name, here[1], there[1]))
        if here[0] != there[0]:
            problems.append("the operator %r reports the ways %r in one run and %r in the other"
                            % (name, list(here[0]), list(there[0])))
        if here[2] != there[2]:
            problems.append("the operator %r reports another parameter table in the second run (%r vs %r)"
                            % (name, list(here[2]), list(there[2])))
    if not the_readings(changed):
        problems.append("not one operator is declared a reading in the second run: this criterion would spin on"
                        " nothing")
    return problems


def named_problems(blob):
    """产品不许为那条名字打一行字 -> [点名的行]。"""
    return ["this run names %s: %s" % (READING_ARM, line.strip()[:200])
            for line in (blob or "").splitlines() if READING_ARM in line]


def one_reading_flipped(cells):
    """把一条改会话的算子的 readonly 翻成真：那一格是"改不改会话"的分界，翻过来就该有人叫。"""
    readings = set(the_readings(cells))
    for name in sorted(cells):
        if name in readings:
            continue
        ways, reading, params = cells[name]
        doctored = dict(cells)
        doctored[name] = (ways, not reading, params)
        return doctored, name
    return dict(cells), ""


class TheRegistryIgnoresTheReadingArmTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plain_entries, cls.plain_blob = the_face()
        cls.plain = cells_of(cls.plain_entries)
        readings = the_readings(cls.plain)
        if not readings:
            raise AssertionError("this version declares not one reading at all: the arm this criterion sets has"
                                 " no name to carry")
        cls.victim = readings[0]
        cls.armed_entries, cls.armed_blob = the_face(arm=cls.victim)

    def test_the_operator_face_does_not_move(self):
        problems = face_problems(self.plain, cells_of(self.armed_entries))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(named_problems(self.armed_blob), [],
                         "the product still names that switch: %s" % named_problems(self.armed_blob))
        print("[T378] %d operator(s), %d of them readings; $%s=%s moved not one cell"
              % (len(self.plain), len(the_readings(self.plain)), READING_ARM, self.victim))

    def test_a_flipped_reading_cell_goes_red_and_names_the_operator(self):
        self.assertEqual(face_problems(self.plain, self.plain), [],
                         "the arm this counter-proof doctors is red to begin with")
        doctored, name = one_reading_flipped(self.plain)
        self.assertNotEqual(doctored, self.plain,
                            "the doctored face is the very same face: nothing was filled wrong")
        problems = face_problems(self.plain, doctored)
        self.assertTrue(problems, "the operator %r was reported with the other readonly cell and the comparison"
                                  " went green" % name)
        named = "\n".join(problems)
        self.assertIn(repr(name), named, "the red has to name the operator it found: %s" % named[:800])
        print("[T378] counter-proof arm (the reading cell of %r flipped): red as it must be -- %s"
              % (name, named[:700]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
