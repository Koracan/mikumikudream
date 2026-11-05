#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 12）：删掉的是整个 TheAgreementCanGoRedTest（四条反证：翻转/丢掉一格、把一个额外声明者报反）与两处同一份对账在子集上重演（product 那一半、同一份 registry 对账）。重新立：留下的那一条答不出误咬，或某条事实只在被删的那一条上有红路。
票 12 削过（状态表、读数、帮助这一批）：出口那一格不再按文本里出现几次来数（"每个算子恰好一次"），改成解析 JSON 后逐条判「这个算子带着这一格」；同一份声明换一种同样正确的渲染（多一处点名、格挪进嵌套对象）不再红。重新立计数那一半的条件：出口把「这一格在几个地方被渲染」报成具名读数。
票 14：出口不再报「这条答案带不带数据」那一格（声明只剩形状）；这一份改成判那件仍然成立的事 —— 答案的形状在算子的声明上，Python 面按形状把数据那一半交出来，出口一条都不报那一格。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root   # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
UNIT = os.path.join(BUILD, "operator_answer_carries_data_test.exe")
UNIT_CHECKS = 11
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is operator_answer_carries_data_test,"
             " declared in the test tier of src/operators/CMakeLists.txt")
TMP = tmp_root.tmp_dir("t122-answer-carries-data")

INSTRUMENTS = ("answer_probe", "answer_probe_bad", "answer_probe_undeclared", "answer_probe_plain")
RETIRED_CELL = "answer_carries_data"
OPERATOR_FACE_CELLS = ("name", "summary", "visible", "readonly", "params")
DECL_PREFIX = "decl: "
TABLE_MARKER = "every entry's answer shape is read off the registry ("

EXPECTED_DECL_LINES = (
    "this criterion's own entries are in the registry now",
    "the entry whose answer carries data declares its shape on the operator itself",
    "an entry that declares no shape never hands the data half out",
    "a call assigns the whole result (another entry leaves no stale data half behind)",
    "the embedded interpreter ran the probe script cleanly",
    "the answer that declares the data half carries exactly one more cell than before",
    "that cell is the parsed object itself (its cells are indexable, not a text to parse again)",
    "an entry that declares nothing keeps today's cells exactly (no key, no empty value)",
    "the declaration decides, not the slot (a filled slot is not handed out without it)",
    "a declared answer whose text is not one JSON object is the same named refusal (ContextRefusedError, exit_code 2), and it is that one sentence word for word",
)


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def run_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    return proc, proc.stdout + proc.stderr


def ran_green(text):
    return [line.strip()[len("[ ok ] " + DECL_PREFIX):] for line in text.splitlines()
            if line.strip().startswith("[ ok ] " + DECL_PREFIX)]


def declared_table(text):
    """器械自报的那张表：每条算子的名字 → 它的答案形状（"none" = 没有数据那一半）。"""
    for line in text.splitlines():
        stripped = line.strip()
        for tag in ("[ ok ] ", "[FAIL] "):
            if not stripped.startswith(tag + DECL_PREFIX + TABLE_MARKER):
                continue
            body = stripped[len(tag) + len(DECL_PREFIX) + len(TABLE_MARKER):].rstrip(")")
            table = {}
            for token in body.split():
                name, sep, value = token.partition("=")
                if sep:
                    table[name] = value
            return table
    return None


class TheAnswerShapeIsOneDeclarationTest(unittest.TestCase):
    """答案的形状写在算子的声明上；Python 面按那一格决定要不要把数据那一半解析出来。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.green = ran_green(cls.text)
        cls.table = declared_table(cls.text)

    def assert_ran(self, needle):
        self.assertTrue(any(needle in line for line in self.green),
                        "the criterion never reached %r (it reads the lines the instrument prints):\n%s"
                        % (needle, fold(self.text)))

    def test_the_instrument_ran_every_check(self):
        print("[T122] the instrument's verdict: %s" % fold(self.text))
        self.assertEqual(self.proc.returncode, 0, self.text)
        self.assertIn("%d/%d 检查通过" % (UNIT_CHECKS, UNIT_CHECKS), self.text,
                      "the instrument ran %r checks and this criterion expects %d (fix whichever moved):\n%s"
                      % ([line for line in self.text.splitlines() if "检查通过" in line], UNIT_CHECKS,
                         fold(self.text)))
        for needle in EXPECTED_DECL_LINES:
            with self.subTest(check=needle):
                self.assert_ran(needle)

    def test_the_registry_names_a_shape_for_every_entry_this_instrument_owns(self):
        self.assertIsNotNone(self.table, "the instrument reported no registry declaration table:\n%s"
                             % fold(self.text))
        for name in INSTRUMENTS:
            with self.subTest(instrument=name):
                self.assertIn(name, self.table,
                              "the instrument's own entry %s is not in its registry table" % name)
            self.assertIn(self.table.get(name), ("none", "text"),
                          "the instrument's entry %s reports the shape %r, which is not one this criterion"
                          " knows" % (name, self.table.get(name)))
        self.assertEqual(self.table.get("answer_probe"), "text",
                         "the entry whose answer carries data declares the shape %r"
                         % (self.table.get("answer_probe"),))
        self.assertEqual(self.table.get("answer_probe_plain"), "none",
                         "the entry that declares nothing declares the shape %r"
                         % (self.table.get("answer_probe_plain"),))


class TheShippedExitReportsNoAnswerDataCellTest(unittest.TestCase):
    """出口的算子行只剩名字、摘要、可见性、只读与参数表：带不带数据由形状说，不由一格布尔说。"""

    @classmethod
    def setUpClass(cls):
        cls.exit_proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", cwd=ROOT)
        cls.payload = json.loads(cls.exit_proc.stdout)

    def test_the_exit_still_reports_the_face_of_every_operator(self):
        entries = self.payload.get("operators") or []
        self.assertTrue(entries, "the shipped exit reports no operator at all => this criterion judges nothing")
        missing = [str(entry.get("name", "")) for entry in entries
                   if any(cell not in entry for cell in OPERATOR_FACE_CELLS)]
        self.assertEqual(missing, [],
                         "the exit does not carry %r for these operators: %s"
                         % (list(OPERATOR_FACE_CELLS), missing))
        listed = sorted(str(entry.get("name", "")) for entry in entries)
        for name in INSTRUMENTS:
            with self.subTest(instrument=name):
                self.assertNotIn(name, listed)

    def test_no_operator_row_carries_the_answer_data_cell(self):
        entries = self.payload.get("operators") or []
        self.assertTrue(entries, "the shipped exit reports no operator at all => this criterion judges nothing")
        carried = [str(entry.get("name", "")) for entry in entries if RETIRED_CELL in entry]
        self.assertEqual(carried, [],
                         "the exit still reports %r for these operators %r: that cell says what the answer's"
                         " shape already says, and this version has no such cell" % (RETIRED_CELL, carried))


#  这一格判不了的事（2026-10，判据不读源码之后）：原来那条判据把器械打出来的那句拒绝当成针，
#  在 src/ 全树里数它在几个文件里出现过一次。它拦的是「同一句话在前端里又被抄了一份，两份从此各自漂移」。
#  这句话抄没抄是源码文本的事实，没有一条读数说得出它：两个前端把同一句打出来，无论是同一份实现
#  写的还是两份一模一样的副本写的。仍然守着的只有那一半 —— 器械自报的那条检查把 Python 前端收到的
#  拒绝句子与算子层算出来的那一句逐字比过（"that one sentence word for word"），所以一份**改过**的
#  副本会红；一份没改过的副本不会。


if __name__ == "__main__":
    unittest.main(verbosity=2)
