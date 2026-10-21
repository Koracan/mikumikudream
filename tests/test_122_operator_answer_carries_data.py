#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import copy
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

import instrument_self_report as instrument  # noqa: E402
import tmp_root   # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
UNIT = os.path.join(BUILD, "operator_answer_carries_data_test.exe")
UNIT_CHECKS = 11
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is operator_answer_carries_data_test,"
             " declared in the test tier of src/operators/CMakeLists.txt")
SESSION_UNIT = os.path.join(BUILD, "session_state_shape_test.exe")
SESSION_UNIT_HINT = ("build first (or set MMDM_BUILD): the target is session_state_shape_test,"
                     " declared in the test tier of src/operators/CMakeLists.txt")
TMP = tmp_root.tmp_dir("t122-answer-carries-data")

INSTRUMENTS = ("answer_probe", "answer_probe_bad", "answer_probe_undeclared")
DECLARING_INSTRUMENTS = ("answer_probe", "answer_probe_bad")
CELL = "answer_carries_data"
DECL_PREFIX = "decl: "
TABLE_MARKER = "every entry's answer carries data, read off the registry ("
API_BEGIN = "----- api-json of this process -----"
API_END = "----- end of api-json -----"

EXPECTED_DECL_LINES = (
    "this criterion's own three entries are in the registry now",
    "the entry whose answer carries data declares it on the operator itself",
    "an entry that does not declare the data half never hands it out",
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


def decl_lines(text):
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        for tag in ("[ ok ] ", "[FAIL] "):
            if stripped.startswith(tag + DECL_PREFIX):
                out.append(stripped[len(tag) + len(DECL_PREFIX):])
                break
    return out


def ran_green(text):
    return [line.strip()[len("[ ok ] " + DECL_PREFIX):] for line in text.splitlines()
            if line.strip().startswith("[ ok ] " + DECL_PREFIX)]


def declared_table(text):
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
                    table[name] = value == "1"
            return table
    return None


def api_json_block(text):
    start = text.index(API_BEGIN) + len(API_BEGIN)
    end = text.index(API_END, start)
    return json.loads(text[start:end])


def agreement_problems(label, rows, declared):
    problems = []
    reported = {}
    for entry in rows:
        name = str(entry.get("name", ""))
        if CELL not in entry:
            problems.append("%s: the operator %s carries no %s cell at all (the exit owes the declaration for"
                            " every operator)" % (label, name, CELL))
            continue
        value = entry[CELL]
        if not isinstance(value, bool):
            problems.append("%s: %s reports %s = %r, which is not true/false" % (label, name, CELL, value))
            continue
        reported[name] = value
    for name in sorted(set(reported) & set(declared)):
        if reported[name] != declared[name]:
            problems.append("%s: %s says the answer carries data = %r; the registry declaration says %r"
                            % (label, name, reported[name], declared[name]))
    for name in sorted(set(reported) - set(declared)):
        problems.append("%s: the exit lists %s and the registry declaration does not" % (label, name))
    for name in sorted(set(declared) - set(reported)):
        problems.append("%s: the registry declares %s and the exit does not list it" % (label, name))
    return problems


def declared_names(rows):
    return sorted(str(entry.get("name", "")) for entry in rows if entry.get(CELL) is True)


def session_action_faces():
    """会话声明表里带算子面的那些行：由器械自报，判据不打开 src/ 下的任何文件。"""
    if not os.path.isfile(SESSION_UNIT):
        raise AssertionError("%s was not built (%s)" % (SESSION_UNIT, SESSION_UNIT_HINT))
    reading = instrument.read(SESSION_UNIT, cwd=ROOT)
    return sorted(row["name"] for row in reading.session_decls() if row["face"] != NO_FACE)


#: 声明了数据那一半、却既不是会话动作也不是普通可见算子的那几条。三个方向一起判才拦得住真事：
#: 每一条要有理由；入口要报它；出口报的可见/内部那一格要与这里写的一致。少一条、多一条、或那一格
#: 变了都得有人重新决定 —— 不是把名单跟上就行。
NO_FACE = "-"

EXTRA_DECLARERS = (
    ("beat_schedule", False,
     "内部器械：答案是它这一次跑出来的排拍读数（不进算子清单，照样叫得到）"),
    ("physics_fast_path_probe", False,
     "内部器械：答案是同一次状态上两臂走出来的两格 digest 与相等与否（不进算子清单，照样叫得到）"),
    ("render_frame", True,
     "可见算子：答案带的是它写下的那份文件与画它的那个渲染器"),
)


def product_declarers():
    return sorted(list(session_action_faces()) + [name for name, _visible, _why in EXTRA_DECLARERS])


def extra_declarer_problems(rows):
    problems = []
    reported = dict((str(entry.get("name", "")), entry) for entry in rows)
    for name, visible, why in EXTRA_DECLARERS:
        if not str(why or "").strip():
            problems.append("%s is on the list of the ones that are neither a session action nor an operator"
                            " and says nothing about why" % name)
        entry = reported.get(name)
        if entry is None:
            problems.append("%s is on that list and the exit does not report it at all" % name)
        elif bool(entry.get("visible")) != visible:
            problems.append("%s is on that list as %s and the exit reports it as %s"
                            % (name, "visible" if visible else "internal",
                               "visible" if entry.get("visible") else "internal"))
    return problems


class TheAnswerCellIsOneDeclarationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.decl = decl_lines(cls.text)
        cls.green = ran_green(cls.text)
        cls.table = declared_table(cls.text)
        cls.payload = api_json_block(cls.text)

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

    def test_the_exit_reads_the_declaration_out_of_the_registry(self):
        self.assertIsNotNone(self.table, "the instrument reported no registry declaration table:\n%s"
                             % fold(self.text))
        problems = agreement_problems("the instrument's own exit", self.payload.get("operators") or [], self.table)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in INSTRUMENTS:
            with self.subTest(instrument=name):
                self.assertIn(name, self.table, "the instrument's own entry %s is not in its registry table" % name)
        self.assertEqual(declared_names(self.payload.get("operators") or []),
                         sorted(DECLARING_INSTRUMENTS + tuple(product_declarers())),
                         "the entries that declare the data half are neither this instrument's own three nor"
                         " the product's (the session actions + the ones EXTRA_DECLARERS registers)")
        problems = extra_declarer_problems(self.payload.get("operators") or [])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_product_declarers_are_the_session_actions(self):
        product = dict((name, value) for name, value in self.table.items() if name not in INSTRUMENTS)
        self.assertTrue(product, "the instrument's registry carries no product operator at all => this criterion"
                                 " would spin on nothing:\n%s" % fold(self.text))
        self.assertEqual([name for name, value in sorted(product.items()) if value], product_declarers(),
                         "the product operators that declare the data half are not the session actions +"
                         " EXTRA_DECLARERS (a VISIBLE operator that declared it without being any of those"
                         " would be exactly this diff)")
        self.assertTrue(session_action_faces(), "the declaration table declares no action face at all")


class TheShippedExitAgreesWithTheRegistryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.table = declared_table(cls.text)
        cls.product = dict((name, value) for name, value in (cls.table or {}).items() if name not in INSTRUMENTS)
        cls.exit_proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", cwd=ROOT)
        cls.payload = json.loads(cls.exit_proc.stdout)

    def test_the_two_sides_agree_operator_by_operator(self):
        self.assertEqual(self.exit_proc.returncode, 0, fold(self.exit_proc.stdout + self.exit_proc.stderr))
        problems = agreement_problems("mmdm --api-json", self.payload.get("operators") or [], self.product)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_shipped_exit_does_not_know_the_instruments(self):
        listed = sorted(str(entry.get("name", "")) for entry in self.payload.get("operators") or [])
        for name in INSTRUMENTS:
            with self.subTest(instrument=name):
                self.assertNotIn(name, listed)
        self.assertTrue(self.product, "the instrument's registry reported no product operator")

    def test_the_shipped_exit_reports_the_cell_for_every_operator(self):
        self.assertEqual(self.exit_proc.stdout.count("\"" + CELL + "\""), len(self.payload.get("operators") or []),
                         "the exit does not carry the %s cell exactly once per operator" % CELL)
        self.assertEqual(declared_names(self.payload.get("operators") or []), product_declarers(),
                         "the shipped exit's declaring set is not the product's (the session actions + the"
                         " internal instruments): either a visible operator declared the data half without"
                         " being a session action, or one of the two is missing")


class TheAgreementCanGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.table = declared_table(cls.text)
        cls.payload = api_json_block(cls.text)
        cls.rows = cls.payload.get("operators") or []

    def test_the_control_arm_is_silent(self):
        self.assertEqual(agreement_problems("the control arm", self.rows, self.table), [])

    def test_flipping_one_operators_cell_turns_it_red_and_names_it(self):
        rows = copy.deepcopy(self.rows)
        victim = next(entry for entry in rows if entry["name"] == "version")
        self.assertIs(victim[CELL], False, "the control group: version does not declare it => flipping it is a change")
        victim[CELL] = True
        problems = agreement_problems("the flipped exit", rows, self.table)
        self.assertTrue(problems, "one operator's cell was flipped and the criterion is still green => it spins on nothing")
        self.assertIn("version", "\n".join(problems))

    def test_an_extra_declarer_the_exit_reports_differently_turns_it_red_and_names_it(self):
        self.assertEqual(extra_declarer_problems(self.rows), [], "the control arm is red to begin with")
        doctored = copy.deepcopy(self.rows)
        victim = next(entry for entry in doctored if entry["name"] == "render_frame")
        victim["visible"] = not victim["visible"]
        problems = extra_declarer_problems(doctored)
        self.assertTrue(problems, "a registered exception the exit reports the other way stayed green")
        self.assertIn("render_frame", "\n".join(problems))

    def test_dropping_one_operators_cell_turns_it_red_and_names_it(self):
        rows = copy.deepcopy(self.rows)
        for entry in rows:
            if entry["name"] == "version":
                del entry[CELL]
                break
        else:
            self.fail("there is no version in the exit (the counter-evidence changed nothing)")
        problems = agreement_problems("the trimmed exit", rows, self.table)
        self.assertTrue(problems, "one operator's cell was dropped and the criterion is still green")
        self.assertIn("version", "\n".join(problems))


#  这一格判不了的事（2026-10，判据不读源码之后）：原来那条判据把器械打出来的那句拒绝当成针，
#  在 src/ 全树里数它在几个文件里出现过一次。它拦的是「同一句话在前端里又被抄了一份，两份从此各自漂移」。
#  这句话抄没抄是源码文本的事实，没有一条读数说得出它：两个前端把同一句打出来，无论是同一份实现
#  写的还是两份一模一样的副本写的。仍然守着的只有那一半 —— 器械自报的那条检查把 Python 前端收到的
#  拒绝句子与算子层算出来的那一句逐字比过（"that one sentence word for word"），所以一份**改过**的
#  副本会红；一份没改过的副本不会。


if __name__ == "__main__":
    unittest.main(verbosity=2)
if __name__ == "__main__":
    unittest.main(verbosity=2)
