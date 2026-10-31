#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""宿主跑一段 Python 时自报的那几格：result 这一格、stderr 上的文字、以及「这一条是被打断的」这个事实。

判据读的是器械打出来的读数（每一段脚本的那一份执行记录），不打开 src/ 下的任何文件。反证都在读数上改一格：
把 result 里的值换掉、把 stderr 里那一行拿掉、把被打断的那一条改成普通崩溃、把两段之间的变量算成漏过去。
这一票判不了的是：那几格怎么上到线上（那是后面那一张票的事），以及旧答案逐字节不变（那条由既有的线判据判）。
"""
import copy
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "python_side_cells_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is python_side_cells_test,"
             " declared in src/cli/CMakeLists.txt")

CASE_MARK = "CASE "
CASES_MARK = "CASES "
CASES = ("result-values", "result-bare", "result-crash", "result-not-json", "stderr-text",
         "stderr-traceback", "fresh-first", "fresh-second", "interrupted-run", "plain-run")
TEXT_CELLS = ("text", "stderr", "result", "result_problem", "traceback")
FLAG_CELLS = ("ready", "ran", "refused", "interrupted")
TRACEBACK_HEAD = "Traceback (most recent call last)"
VALUE_KEYS = ("outer", "inner")
SET_TYPE = "set"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    return proc, proc.stdout


def readings(text):
    found = {}
    for line in (text or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith(CASE_MARK):
            continue
        name, _separator, body = stripped[len(CASE_MARK):].partition(" ")
        found[name] = json.loads(body)
    return found


def parsed_result(name, cell, problems):
    text = cell["result"]
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        problems.append("%s: the result cell is not one JSON text: %r" % (name, text))
        return None


def case_problems(name, cell):
    """一段脚本的那一份执行记录对不对：期望值来自这一批要的那三格的事实，不是实现的写法。"""
    problems = []
    for key in TEXT_CELLS + ("exit_code",) + FLAG_CELLS:
        if key not in cell:
            problems.append("%s: the execution record carries no %r cell at all" % (name, key))
    for key in TEXT_CELLS:
        if key in cell and not isinstance(cell[key], str):
            problems.append("%s: the %r cell is %r, and it is text" % (name, key, cell[key]))
    for key in FLAG_CELLS:
        if key in cell and not isinstance(cell[key], bool):
            problems.append("%s: the %r cell is %r, and it is true/false" % (name, key, cell[key]))
    if problems:
        return problems
    if not cell["ready"] or not cell["ran"]:
        problems.append("%s: the script never ran here (ready=%r ran=%r), so this case judges nothing"
                        % (name, cell["ready"], cell["ran"]))
        return problems
    result = parsed_result(name, cell, problems)

    if name == "result-values":
        wanted = {"answer": 42, "text": u"h\u00e9llo\n",
                  "nested": {"flag": True, "nothing": None, "big": 2 ** 70},
                  "items": [1, -0.5, False]}
        if result != wanted:
            problems.append("%s: the host hands back %r and the script had put %r in result"
                            % (name, result, wanted))
        if cell["result_problem"]:
            problems.append("%s: a value JSON can carry was reported as unwritable: %r"
                            % (name, cell["result_problem"]))
        if cell["text"] or cell["stderr"]:
            problems.append("%s: the script printed nothing, and the record has text=%r stderr=%r"
                            % (name, cell["text"], cell["stderr"]))
        if cell["exit_code"] != 0 or cell["refused"] or cell["traceback"]:
            problems.append("%s: the script did not throw and its verdict says otherwise (exit_code=%r"
                            " refused=%r)" % (name, cell["exit_code"], cell["refused"]))
    elif name == "result-bare":
        if result != {}:
            problems.append("%s: a script that touched nothing hands back %r and the first value of result"
                            " is the empty object" % (name, result))
        if cell["text"] != "{}\n":
            problems.append("%s: the expression this script is still prints its repr into the text (%r)"
                            % (name, cell["text"]))
    elif name == "result-crash":
        if result != {"ok": 1}:
            problems.append("%s: what the script put in result before it threw is gone (%r)" % (name, result))
        if not cell["traceback"] or "ValueError: after a value" not in cell["traceback"]:
            problems.append("%s: the traceback cell no longer carries the exception: %r"
                            % (name, cell["traceback"]))
        if TRACEBACK_HEAD not in cell["stderr"] or "ValueError: after a value" not in cell["stderr"]:
            problems.append("%s: the traceback does not land on stderr: %r" % (name, cell["stderr"]))
        if cell["text"]:
            problems.append("%s: the script printed nothing, and its stdout text is %r"
                            % (name, cell["text"]))
        if cell["exit_code"] != 1 or cell["refused"]:
            problems.append("%s: a script that threw keeps today's verdict (exit_code=%r refused=%r)"
                            % (name, cell["exit_code"], cell["refused"]))
    elif name == "result-not-json":
        if cell["result"]:
            problems.append("%s: a value JSON cannot carry still handed back a result cell: %r"
                            % (name, cell["result"]))
        if SET_TYPE not in cell["result_problem"]:
            problems.append("%s: the record does not name the type it choked on (%r)"
                            % (name, cell["result_problem"]))
        for key in VALUE_KEYS:
            if key not in cell["result_problem"]:
                problems.append("%s: the record does not name the key %r on the way to the value it choked"
                                " on (%r)" % (name, key, cell["result_problem"]))
        if cell["exit_code"] != 0 or cell["refused"]:
            problems.append("%s: the script itself did not throw, and its own verdict moved (exit_code=%r"
                            " refused=%r)" % (name, cell["exit_code"], cell["refused"]))
    elif name == "stderr-text":
        if cell["stderr"] != "ERR-ONE\n":
            problems.append("%s: what the script wrote to stderr is %r" % (name, cell["stderr"]))
        if cell["text"] != "OUT-ONE\n":
            problems.append("%s: what the script printed is %r" % (name, cell["text"]))
    elif name == "stderr-traceback":
        if not cell["stderr"].startswith("ERR-BEFORE\n"):
            problems.append("%s: what the script wrote to stderr before it threw is not at the front of the"
                            " record: %r" % (name, cell["stderr"]))
        if TRACEBACK_HEAD not in cell["stderr"] or "ValueError: boom" not in cell["stderr"]:
            problems.append("%s: the traceback does not land on stderr after that text: %r"
                            % (name, cell["stderr"]))
        if not cell["traceback"]:
            problems.append("%s: the traceback cell the ordinary answer carries is empty now" % name)
        if cell["text"]:
            problems.append("%s: the traceback leaked into the stdout text: %r" % (name, cell["text"]))
    elif name == "fresh-first":
        if cell["text"] != "ONE\n" or result != {"a": 1}:
            problems.append("%s: the first run of the pair did not report what it did (text=%r result=%r)"
                            % (name, cell["text"], result))
    elif name == "fresh-second":
        if cell["text"] != "TWO False {}\n":
            problems.append("%s: the second run sees what the first one left behind (text=%r, and its own"
                            " namespace would print TWO False {})" % (name, cell["text"]))
        if result != {}:
            problems.append("%s: it hands back %r instead of the empty object a new namespace starts with"
                            % (name, result))
    elif name == "interrupted-run":
        if not cell["interrupted"]:
            problems.append("%s: this run was interrupted and the record does not say so" % name)
        if "KeyboardInterrupt" not in cell["traceback"]:
            problems.append("%s: the interrupted run's traceback cell does not carry the interrupt: %r"
                            % (name, cell["traceback"]))
        if "KeyboardInterrupt" not in cell["stderr"]:
            problems.append("%s: the interrupt's traceback is not on stderr: %r" % (name, cell["stderr"]))
        if cell["text"] != "BEFORE\n":
            problems.append("%s: the run stopped before the line after the interrupted call (%r)"
                            % (name, cell["text"]))
        if cell["refused"]:
            problems.append("%s: an interrupted run is not a refusal by the host" % name)
    elif name == "plain-run":
        if cell["interrupted"]:
            problems.append("%s: a run nobody interrupted is reported as interrupted" % name)
        if cell["text"] != "PLAIN\n" or cell["traceback"] or cell["stderr"]:
            problems.append("%s: a plain run's cells are not what it did (text=%r traceback=%r stderr=%r)"
                            % (name, cell["text"], cell["traceback"], cell["stderr"]))
    else:
        problems.append("%s: this criterion judges no case of that name" % name)
    return problems


def problems(cases):
    found = []
    for name in CASES:
        if name not in cases:
            found.append("%s: the instrument reported no record for this case at all" % name)
            continue
        found.extend(case_problems(name, cases[name]))
    for name in sorted(set(cases) - set(CASES)):
        found.append("%s: the instrument reported a case this criterion does not judge" % name)
    return found


def read_the_records():
    proc, text = run_unit()
    if proc.returncode != 0:
        raise AssertionError("the instrument did not finish its cases (rc=%d): %s"
                             % (proc.returncode, fold(text + proc.stderr)))
    if (CASES_MARK + str(len(CASES))) not in text:
        raise AssertionError("the instrument did not report %d cases (%s): %s"
                             % (len(CASES), CASES_MARK + str(len(CASES)), fold(text)))
    return readings(text)


class TheThreeCellsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cases = read_the_records()
        cls.text = fold(json.dumps(cls.cases, sort_keys=True))

    def test_every_case_reports_the_three_cells_and_the_kill_fact(self):
        print("[T380] the records: %s" % self.text)
        found = problems(self.cases)
        self.assertEqual(found, [], "\n".join(found))

    def assertred(self, case, mutate):
        broken = copy.deepcopy(self.cases)
        mutate(broken[case])
        found = problems(broken)
        self.assertTrue(any(problem.startswith(case + ":") for problem in found),
                        "changing this one cell on %r left the criterion green: %s"
                        % (case, "\n".join(found) or "(no problem at all)"))

    def test_a_value_the_script_never_put_there_goes_red(self):
        self.assertred("result-values", lambda cell: cell.update(result=json.dumps({"answer": 41})))

    def test_a_result_that_names_the_wrong_type_goes_red(self):
        self.assertred("result-not-json",
                       lambda cell: cell.update(result_problem=cell["result_problem"].replace(SET_TYPE, "dict")))

    def test_a_missing_expression_repr_goes_red(self):
        self.assertred("result-bare", lambda cell: cell.update(text=""))

    def test_stderr_that_is_not_kept_goes_red(self):
        self.assertred("stderr-text", lambda cell: cell.update(stderr=""))

    def test_a_traceback_that_stays_off_stderr_goes_red(self):
        self.assertred("stderr-traceback", lambda cell: cell.update(stderr="ERR-BEFORE\n"))

    def test_a_leak_between_two_requests_goes_red(self):
        self.assertred("fresh-second", lambda cell: cell.update(text="TWO True {'a': 1}\n"))

    def test_a_lost_kill_fact_goes_red(self):
        self.assertred("interrupted-run", lambda cell: cell.update(interrupted=False))

    def test_a_kill_fact_invented_on_a_plain_run_goes_red(self):
        self.assertred("plain-run", lambda cell: cell.update(interrupted=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
