#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""一次调用是"读"还是"做"：声明里那一格与窗口那一处唯一的调用点上的判词。

射程：产品自己报的三样 —— 机读出口里每个算子的 a_reading 那一格、窗口程序那条 Python 出口上
每一次算子调用自己的结论（拒绝或放行）、以及会话状态那一份文档的 account_lines 那一格。它不读
src/ 下的任何文本，不取时间，也不看这台机器当时有多忙。

四条，每条都带一条会失败的路径：

一、出口逐算子都带 a_reading 且它是个布尔，并且真 / 假两支都非空（一支空 = 这条判据空转）。
   名字从出口读；把某一格抽掉或换成字符串，判读必须红并点名。
二、走窗口那条路：出口里每一条**无参数**的 invoke 算子各调一次，读数那几条必须没被"一次调用
   一行账"那条判词拒绝、且会话账那一格不动；动作那几条必须没被拒绝、且会话账那一格动 0 到 1 行。
   一条算子被更早的那道门拒了（这一趟没有真窗口、没有会话）就记成"这一趟没判到它"，连同产品
   自己那句话说清；这一趟至少要判到一条读数与一条动作，否则这条判据红。
   带必填参数的那几条（digest 是其中一条读数）这一族臂够不到，它们的行为由 test_107 / test_121 判。
三、反证一：让一条动作算子这一次一行账都不落（$MMDM_OPERATOR_NO_ACCOUNTING）→ 它当场被拒绝，
   红里点名这条算子、它被声明成什么、实际落了几个格、哪一侧。
四、反证二：把一条读数的那一格翻成"做"（$MMDM_OPERATOR_READING_ARM）→ 它当场被拒绝，同样点名。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t183-a-call-is-a-reading-or-a-doing")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

OPERATORS_KEY = "operators"
WAYS_KEY = "ways"
READING_CELL = "a_reading"
COUNT_CELL = "account_lines"
SESSION_CELL = "has_session"
INVOKE = "invoke"

#: 反证用的两格注入：它们自己那一声 [WARN] 说明这是 TEST INJECTION。
NO_ACCOUNTING_ENV = "MMDM_OPERATOR_NO_ACCOUNTING"
READING_ARM_ENV = "MMDM_OPERATOR_READING_ARM"

ARM_LINE = re.compile(r"^ARM (?P<name>\S+) reading=(?P<reading>[01]) "
                      r"before=(?P<before>-|-?\d+) after=(?P<after>-|-?\d+) "
                      r"said=(?P<said>.*)$")


def run_gui(*argv, **kwargs):
    """这一族的唯一启动点：窗口程序的一个进程（离屏平台，不建真窗口）。"""
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in (NO_ACCOUNTING_ENV, READING_ARM_ENV):
        env.pop(name, None)
    env.update(extra)
    return __import__("subprocess").run([environment.exe, *argv], capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def write_script(name, source):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def the_operator_face():
    proc = run_gui("--api-json")
    if proc.returncode != 0:
        raise AssertionError("the window program's machine-readable exit answered rc=%s: %s"
                             % (proc.returncode, fold(text_of(proc))))
    payload = json.loads(proc.stdout or "{}")
    operators = payload.get(OPERATORS_KEY)
    if not isinstance(operators, list) or not operators:
        raise AssertionError("that exit reports %r under %r: not one operator means this criterion spins on"
                             " nothing" % (type(operators).__name__, OPERATORS_KEY))
    return payload


def reading_cell_problems(payload):
    """-> (点名的行, 声明成读数的名字, 声明成动作的名字)。空 = 每一格都在、都是布尔、两支都非空。"""
    operators = payload.get(OPERATORS_KEY)
    if not isinstance(operators, list) or not operators:
        return (["the exit reports no operator at all (this criterion would spin on nothing)"], [], [])
    problems, readings, doings = [], [], []
    for entry in operators:
        name = str(entry.get("name", "?"))
        if READING_CELL not in entry:
            problems.append("the operator %s carries no %r cell: a reader of this exit cannot tell whether a"
                            " call to it is a reading or a doing" % (name, READING_CELL))
            continue
        cell = entry[READING_CELL]
        if not isinstance(cell, bool):
            problems.append("the operator %s reports %r for %r, and that cell is a yes/no (got %r)"
                            % (name, cell, READING_CELL, type(cell).__name__))
            continue
        (readings if cell else doings).append(name)
    if not readings:
        problems.append("not one operator is declared a reading: a cell that is false everywhere would read the"
                        " same as a cell that was never written")
    if not doings:
        problems.append("not one operator is declared a doing: the two branches of this cell have to be real")
    return (problems, sorted(readings), sorted(doings))


def the_arms(payload):
    """出口里每一条无参数的 invoke 算子：这一族胳膊够得到的那些。"""
    arms = []
    for entry in payload.get(OPERATORS_KEY) or []:
        if INVOKE not in (entry.get(WAYS_KEY) or []):
            continue
        if entry.get("params"):
            continue
        name = str(entry.get("name") or "")
        if name and READING_CELL in entry and isinstance(entry[READING_CELL], bool):
            arms.append((name, bool(entry[READING_CELL])))
    return arms


PROBE_HEAD = ("import mmdm\n"
              "MODEL = %r\n"
              "MOTION = %r\n")


def probe_source(arms):
    parts = [PROBE_HEAD % (FIXTURE_MODEL, FIXTURE_MOTION)]
    parts.append("ARMS = %r" % (list(arms),))
    parts.append("""
def cell():
    document = mmdm.invoke_operator("state")["data"]
    return document


def reopen_if_the_session_is_gone():
    document = cell()
    if not document.get("has_session"):
        mmdm.invoke_operator("open_model", path=MODEL)
        mmdm.invoke_operator("open_motion", path=MOTION)


for name, declared in ARMS:
    reopen_if_the_session_is_gone()
    before = cell().get("account_lines")
    said = "-"
    try:
        mmdm.invoke_operator(name)
    except BaseException as exc:
        said = type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")
    after = cell().get("account_lines") if mmdm.invoke_operator("state")["data"].get("has_session") else None
    print("ARM %s reading=%d before=%s after=%s said=%s"
          % (name, 1 if declared else 0,
             "-" if before is None else before, "-" if after is None else after, said))
""")
    return "\n".join(parts)


def arm_readings(proc):
    """那条脚本印出来的每一臂 -> {名字: 一格}；缺行 = 那一臂没有读数。"""
    rows = {}
    for line in (proc.stdout or "").splitlines():
        match = ARM_LINE.match(line.strip())
        if match is None:
            continue
        fields = match.groupdict()
        rows[fields["name"]] = {
            "reading": fields["reading"] == "1",
            "before": None if fields["before"] == "-" else int(fields["before"]),
            "after": None if fields["after"] == "-" else int(fields["after"]),
            "said": "" if fields["said"] == "-" else fields["said"].strip(),
        }
    return rows


def one_line_refusal(said, name):
    """这一句是不是"一次调用一行账"那条判词给的：它点名这条算子，并说清它落了几个格、哪一侧。"""
    if not said:
        return False
    return ("'%s'" % name) in said and "accounting line" in said


def arm_problems(rows, arms):
    """-> (点名的行, 判到的读数条数, 判到的动作条数)。

    "判到" = 产品真的跑了这一臂。被更早那道门拒了的，连产品自己那句话记成一行读数（不是失败：
    这一趟没有真窗口 / 没有会话，那不是这条判据判的东西），并打印出来。
    """
    problems, judged_readings, judged_doings, skipped = [], 0, 0, []
    for name, declared in arms:
        row = rows.get(name)
        if row is None:
            problems.append("the script printed no ARM line for %s: a call nobody read is not judged" % name)
            continue
        if row["said"]:
            if one_line_refusal(row["said"], name):
                problems.append("the operator %s is declared %s and the window's own one-line judgment refused"
                                " this call: %s"
                                % (name, "a reading" if declared else "a doing", row["said"]))
            else:
                skipped.append("%s (%s)" % (name, row["said"]))
            continue
        if declared:
            judged_readings += 1
            if row["before"] is not None and row["after"] is not None and row["after"] != row["before"]:
                problems.append("the operator %s is declared a reading, and the session account grew from %d to"
                                " %d line(s) across that one call: a reading writes not one accounting line"
                                % (name, row["before"], row["after"]))
        else:
            judged_doings += 1
            if row["before"] is not None and row["after"] is not None:
                grew = row["after"] - row["before"]
                if grew < 0 or grew > 1:
                    problems.append("the operator %s is declared a doing, and the session account grew by %d"
                                    " line(s) across that one call (one call is exactly one accounting line)"
                                    % (name, grew))
    if judged_readings == 0:
        problems.append("not one declared reading was really run in this launch, so the reading branch of this"
                        " criterion judged nothing")
    if judged_doings == 0:
        problems.append("not one declared doing was really run in this launch, so the doing branch of this"
                        " criterion judged nothing")
    return problems, judged_readings, judged_doings, skipped


class Readings(object):

    cache = None

    @classmethod
    def take(cls):
        if cls.cache is not None:
            return cls.cache
        payload = the_operator_face()
        problems, readings, doings = reading_cell_problems(payload)
        arms = the_arms(payload)
        plain = run_gui("python", "--script", write_script("plain.py", probe_source(arms)),
                        "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION)
        rows = arm_readings(plain)
        arm_lines, judged_readings, judged_doings, skipped = arm_problems(rows, arms)
        #   两条反证：一条动作算子这一次不落账、一条读数这一趟被声明成"做"。它们各要一个自己的进程
        #   （那两格是开机读一次的环境），但这两件可以同乘一个进程。
        victim_doing = next((name for name, declared in arms
                             if not declared and name in rows and not rows[name]["said"]), "")
        victim_reading = next((name for name, declared in arms
                               if declared and name in rows and not rows[name]["said"]), "")
        injected = None
        if victim_doing and victim_reading:
            injected_arms = [(victim_doing, False), (victim_reading, True)]
            env = {NO_ACCOUNTING_ENV: victim_doing, READING_ARM_ENV: victim_reading}
            injected_proc = run_gui("python", "--script",
                                    write_script("injected.py", probe_source(injected_arms)),
                                    "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION, env=env)
            injected = {"proc": injected_proc, "rows": arm_readings(injected_proc),
                        "doing": victim_doing, "reading": victim_reading}
        cls.cache = {"payload": payload, "problems": problems, "readings": readings,
                     "doings": doings, "arms": arms, "rows": rows, "proc": plain,
                     "arm_lines": arm_lines, "judged_readings": judged_readings,
                     "judged_doings": judged_doings, "skipped": skipped, "injected": injected}
        return cls.cache


class TheReadingCellTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = Readings.take()

    def test_the_exit_ran(self):
        self.assertTrue(self.readings["payload"], "the machine-readable exit answered nothing")

    def test_every_operator_says_whether_this_call_is_a_reading(self):
        problems = self.readings["problems"]
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T183] %d operator(s) declare %r: %d reading(s), %d doing(s)"
              % (len(self.readings["readings"]) + len(self.readings["doings"]), READING_CELL,
                 len(self.readings["readings"]), len(self.readings["doings"])))
        print("[T183] the readings: %s" % json.dumps(self.readings["readings"]))

    def test_a_missing_or_non_boolean_cell_is_red_and_names_the_operator(self):
        payload = json.loads(json.dumps(self.readings["payload"]))
        control, _readings, _doings = reading_cell_problems(payload)
        self.assertEqual(control, [], "the control arm (this run's own exit) is not green: %s" % control)
        victim = payload[OPERATORS_KEY][0]["name"]
        payload[OPERATORS_KEY][0].pop(READING_CELL, None)
        problems, _readings, _doings = reading_cell_problems(payload)
        self.assertTrue(problems, "an operator whose cell was dropped went green => this criterion spins on"
                                  " nothing")
        self.assertIn(victim, "\n".join(problems))
        payload = json.loads(json.dumps(self.readings["payload"]))
        payload[OPERATORS_KEY][0][READING_CELL] = "false"
        problems, _readings, _doings = reading_cell_problems(payload)
        self.assertTrue(problems, "a cell that is a string went green => that cell is read as a yes/no")
        self.assertIn(payload[OPERATORS_KEY][0]["name"], "\n".join(problems))
        print("[T183] counter-proof arm: red as it must be -- %s" % "; ".join(problems))


class OneCallIsOneAccountingLineTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = Readings.take()

    def test_the_script_ran_on_that_window(self):
        proc = self.readings["proc"]
        self.assertEqual(proc.returncode, 0, fold(text_of(proc)))
        self.assertTrue(self.readings["rows"], "the script printed no ARM line at all:\n%s" % fold(text_of(proc)))

    def test_a_reading_writes_no_line_and_a_doing_writes_exactly_one(self):
        problems = self.readings["arm_lines"]
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T183] judged through the window: %d reading call(s) and %d doing call(s); %d arm(s) were not run"
              " by this launch" % (self.readings["judged_readings"], self.readings["judged_doings"],
                                   len(self.readings["skipped"])))
        for line in self.readings["skipped"]:
            print("[T183]   not judged (the product did not run it): %s" % line)

    def test_a_counter_proof_that_makes_a_doing_lose_its_line(self):
        injected = self.readings["injected"]
        self.assertIsNotNone(injected, "this launch judged no doing and no reading, so the counter-proof has"
                                       " nothing to break")
        row = injected["rows"].get(injected["doing"])
        self.assertIsNotNone(row, "the injected launch printed no ARM line for %s:\n%s"
                             % (injected["doing"], fold(text_of(injected["proc"]))))
        self.assertTrue(one_line_refusal(row["said"], injected["doing"]),
                        "a doing whose one accounting line was taken away was NOT refused by its own"
                        " declaration: %r (the product said %r)"
                        % (injected["doing"], row["said"]))
        for wanted in ("'%s'" % injected["doing"], "a doing", "0 accounting line"):
            self.assertIn(wanted, row["said"],
                          "when it goes red it has to name what it judged, what the operator is declared as and"
                          " how many lines landed: %s" % row["said"])
        print("[T183] counter-proof arm: red as it must be -- %s" % row["said"])

    def test_a_counter_proof_that_declares_a_reading_as_a_doing(self):
        injected = self.readings["injected"]
        self.assertIsNotNone(injected, "this launch judged no reading, so the counter-proof has nothing to break")
        row = injected["rows"].get(injected["reading"])
        self.assertIsNotNone(row, "the injected launch printed no ARM line for %s:\n%s"
                             % (injected["reading"], fold(text_of(injected["proc"]))))
        self.assertTrue(one_line_refusal(row["said"], injected["reading"]),
                        "a reading whose cell was flipped to 'a doing' was NOT refused: %r (the product said %r)"
                        % (injected["reading"], row["said"]))
        for wanted in ("'%s'" % injected["reading"], "a doing", "0 accounting line"):
            self.assertIn(wanted, row["said"],
                          "when it goes red it has to name what it judged: %s" % row["said"])
        print("[T183] counter-proof arm: red as it must be -- %s" % row["said"])

    def test_the_judging_function_goes_red_on_every_broken_shape(self):
        arms = list(self.readings["arms"])
        reading = next((name for name, declared in arms if declared), "")
        doing = next((name for name, declared in arms if not declared), "")
        if not reading or not doing:
            self.fail("the exit declared no parameterless reading or no parameterless doing, so the judging"
                      " function cannot be exercised on both branches")
        everything = [(reading, True), (doing, False)]
        healthy = {reading: {"reading": True, "before": 3, "after": 3, "said": ""},
                   doing: {"reading": False, "before": 3, "after": 4, "said": ""}}
        control, _r, _d, _s = arm_problems(healthy, everything)
        self.assertEqual(control, [], "the control arm of the judging function is not green: %s" % control)
        broken_reading = dict(healthy)
        broken_reading[reading] = {"reading": True, "before": 3, "after": 4, "said": ""}
        problems, _r, _d, _s = arm_problems(broken_reading, everything)
        self.assertTrue(problems, "a reading that moved the session account went green")
        self.assertIn(reading, "\n".join(problems))
        broken_doing = dict(healthy)
        broken_doing[doing] = {"reading": False, "before": 3, "after": 5, "said": ""}
        problems, _r, _d, _s = arm_problems(broken_doing, everything)
        self.assertIn(doing, "\n".join(problems),
                      "a doing that wrote two accounting lines went green: %s" % problems)
        refused_doing = dict(healthy)
        refused_doing[doing] = {"reading": False, "before": 3, "after": 3,
                                "said": "ContextRefusedError: [FAIL] operator '%s' is declared a doing: it"
                                        " changes something and writes exactly one accounting line, and this"
                                        " call wrote 0 accounting line(s) (0 in the session's account, 0 in the"
                                        " front-end record)" % doing}
        problems, _r, _d, _s = arm_problems(refused_doing, everything)
        self.assertIn(doing, "\n".join(problems),
                      "the doing arm names what the product refused: %s" % problems)
        print("[T183] counter-proof arm: red as it must be -- %s" % "; ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
