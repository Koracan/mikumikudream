#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from test_13_gui_shell import gui_environment         # noqa: E402
from test_92_control_port import Port                 # noqa: E402

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t121-digest-operator")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

DIGEST_COMMAND = "digest"
SCOPE_CELL = "digest_scope"
VALUE_CELL = "digest_value"
FRAME_CELL = "digest_frame"
DIGEST_CELLS = (SCOPE_CELL, VALUE_CELL, FRAME_CELL)
DIGEST_OPERATOR = "content_digest"
EDIT_SCOPE = "edit_data"
VIEWPORT_SCOPE = "viewport_batch"
FRAME_SCOPE = "frame"
SCOPES = (EDIT_SCOPE, VIEWPORT_SCOPE, FRAME_SCOPE)
FRAME_SCOPES = (VIEWPORT_SCOPE, FRAME_SCOPE)

PHASES_OP = "phases"
DIGEST_PHASE = "edit_digest"
CALLS_KEY = "calls"

WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789
OTHER_FRAME = 999
OTHER_PREVIEW = "real-time"
UNKNOWN_SCOPE = "everything"
CONSOLE_MARK = "CONSOLE-DIGEST "
ANSWER_MARK = "ANSWER"


def setUpModule():
    os.makedirs(TMP, exist_ok=True)


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def digest_scope_code(scope):
    return ("mmdm.invoke_operator('%s', scope=%r, frame='None', start_frame='None', preview='None')['data']"
            % (DIGEST_COMMAND, scope))


def write_script(name, lines):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(line + "\n" for line in lines))
    return path


def case_problems(label, scope, answer, frame=None, wanted=None):
    if not isinstance(answer, dict):
        return ["%s (%s): the answer is not an object: %r" % (label, scope, answer)]
    problems = []
    value = answer.get(VALUE_CELL)
    if not isinstance(value, str) or not value:
        problems.append("%s (%s): the answer carries no %s (or an empty one): %r"
                        % (label, scope, VALUE_CELL, value))
    elif not HEX64.match(value):
        problems.append("%s (%s): %s is not 64 lowercase hex digits: %r" % (label, scope, VALUE_CELL, value))
    elif wanted is not None and value != wanted:
        problems.append("%s (%s): the digest of that scope is not the value today's producer hands over"
                        " for the same bytes: %s != %s" % (label, scope, value, wanted))
    reported = answer.get(SCOPE_CELL)
    if reported != scope:
        problems.append("%s (%s): the answer says the digest is of the scope %r: %r"
                        % (label, scope, SCOPE_CELL, reported))
    if scope in FRAME_SCOPES and frame is not None and answer.get(FRAME_CELL) != frame:
        problems.append("%s (%s): the answer says this digest is about %r, and the session stands on frame %r"
                        % (label, scope, answer.get(FRAME_CELL), frame))
    if scope == EDIT_SCOPE and FRAME_CELL in answer:
        problems.append("%s (%s): the answer carries a %s for the whole edit data, which is not about one"
                        " frame: %r" % (label, scope, FRAME_CELL, answer.get(FRAME_CELL)))
    return problems


def count_problems(label, wanted, delta):
    reading = delta.get(DIGEST_PHASE)
    if not isinstance(reading, dict):
        return ["%s: this bracket carries no %r reading: %r" % (label, DIGEST_PHASE, delta)]
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return ["%s: %r is not a call count: %r" % (label, DIGEST_PHASE, reading)]
    if calls != wanted:
        return ["%s: the edit-data digest was computed %d time(s) inside this bracket; the contract says %d"
                " for this shape (a digest is computed on request only - never as a side effect of another"
                " command): %s" % (label, calls, wanted, json.dumps(reading))]
    return []


def phase_delta(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)}
    return delta


class TheDigestOperatorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t121-digest")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.answers = {}
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion),
                            ("warm frame", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME),
                            ("select a bone", "mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))

        other = cls.readings_from_the_other_front_end(cls.model, cls.motion)
        cls.today = {
            EDIT_SCOPE: other["edit_data"],
            VIEWPORT_SCOPE: cls.answer_object("mmdm.invoke_operator('appearance')['data']").get("upload_batch_sha256"),
            FRAME_SCOPE: other["frame"],
        }
        for scope in SCOPES:
            cls.answers[scope] = cls.answer_object(digest_scope_code(scope))
        cls.answers["twice"] = cls.answer_object(digest_scope_code(FRAME_SCOPE))
        cls.operator_entry = cls.ask({"op": "run_operator", "context": "invoke",
                                      "operator": DIGEST_OPERATOR,
                                      "params": {"scope": EDIT_SCOPE}})
        cls.brackets = {
            "a command that changed nothing": cls.bracket(
                "a command that changed nothing",
                "mmdm.invoke_operator('select_bone', index=%d)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']" % (READ_BRACKET_BONE, WARM_FRAME)),
            "the digest request": cls.bracket("the digest request", digest_scope_code(EDIT_SCOPE)),
        }
        cls.before_edit = {scope: cls.answer_object(digest_scope_code(scope)) for scope in SCOPES}
        cls.edit = cls.run_script("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE))
        cls.after_edit = {scope: cls.answer_object(digest_scope_code(scope)) for scope in SCOPES}
        cls.unknown_scope = cls.refused_script(digest_scope_code(UNKNOWN_SCOPE))
        cls.pinned_frame = cls.refused_script(
            "mmdm.invoke_operator('%s', scope=%r, frame=%r, start_frame='None', preview='None')['data']"
            % (DIGEST_COMMAND, FRAME_SCOPE, str(OTHER_FRAME)))
        cls.pinned_preview = cls.refused_script(
            "mmdm.invoke_operator('%s', scope=%r, frame='None', start_frame='None', preview=%r)['data']"
            % (DIGEST_COMMAND, EDIT_SCOPE, OTHER_PREVIEW))
        cls.ordinary = cls.answer_object("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.console = cls.console_face(cls.model, cls.motion)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def answer_object(cls, code):
        answer = cls.run_script("import json\nprint(%r, json.dumps(%s, sort_keys=True))"
                                % (ANSWER_MARK, code))
        if not answer.get("ok"):
            raise AssertionError("the command did not run: %s" % fold(json.dumps(answer)))
        return cls.printed(answer, ANSWER_MARK)

    @classmethod
    def refused_script(cls, code):
        lines = ["import mmdm", "try:", "    " + code,
                 "    print('ACCEPTED')",
                 "except mmdm.ContextRefusedError as exc:",
                 "    print('REFUSED %d %s' % (exc.exit_code, exc))"]
        return cls.run_script("\n".join(lines))

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP})
        return block.get(PHASES_OP) if isinstance(block.get(PHASES_OP), dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        record = {"label": label, "code": code, "answer": answer, "delta": phase_delta(before, after)}
        print("[T121] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T121]   edit_digest delta = %s" % json.dumps(record["delta"].get(DIGEST_PHASE)))
        return record

    @classmethod
    def readings_from_the_other_front_end(cls, model, motion):
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, "frame-%d.json" % WARM_FRAME)
        if os.path.isfile(path):
            os.remove(path)
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        proc = subprocess.run([CLI, "timeline_dump", "--output", path, "--model", model,
                               "--motion", motion, "--scrub", str(WARM_FRAME)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
        if proc.returncode != 0 or not os.path.isfile(path):
            raise AssertionError("what this repository hands over today could not be read"
                                 " (timeline_dump rc=%d): %s" % (proc.returncode, fold(proc.stdout + proc.stderr)))
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        hits = [request for request in data["requests"] if request["frame"] == WARM_FRAME]
        if not hits:
            raise AssertionError("the timeline dump carries no request for frame %d" % WARM_FRAME)
        return {"edit_data": data.get("edit_before_sha256"),
                "frame": hits[-1]["frames"]["digest"]}

    @classmethod
    def console_face(cls, model, motion):
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "probe")
        #   这段代码跑在那个窗口自己的控制台面板里（一次执行，面板的命名空间跨语句留住），判的仍是
        #   "控制台这条路算出的摘要与脚本那条路算出的相同"。
        code = "; ".join(
            ["import mmdm",
             "mmdm.invoke_operator('open_model', path=%r)['data']" % model.replace("\\", "/"),
             "mmdm.invoke_operator('open_motion', path=%r)['data']" % motion.replace("\\", "/"),
             "mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME,
             "print(%r + mmdm.invoke_operator('%s', scope=%r, frame='None',"
             " start_frame='None', preview='None')['data']['%s'])"
             % (CONSOLE_MARK, DIGEST_COMMAND, FRAME_SCOPE, VALUE_CELL)])
        script = write_script("console-face.py",
                              ["mmdm.invoke_operator('console', code=%r)['data']" % code])
        argv = [environment.exe, "window_probe", "--script", script]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env, cwd=ROOT)
        # 探针那几行里既有打印的行也有回显的代码行（代码里就带那个标记），所以只认跟着 64 位十六进制的那几次
        values = re.findall(re.escape(CONSOLE_MARK) + r"([0-9a-f]{64})", proc.stdout)
        return {"returncode": proc.returncode, "values": values,
                "tail": [line for line in proc.stdout.splitlines() if line.startswith("[STEP]")][-2:]}


    def test_the_three_scopes_are_the_values_today_produces(self):
        print("[T121] the values today's producers hand over: %s" % json.dumps(self.today, sort_keys=True))
        problems = []
        for scope in SCOPES:
            print("[T121] %-15s digest=%s matches_today=%s"
                  % (scope, self.answers[scope].get(VALUE_CELL),
                     self.answers[scope].get(VALUE_CELL) == self.today[scope]))
            problems += case_problems("the named request", scope, self.answers[scope],
                                      frame=WARM_FRAME, wanted=self.today[scope])
        self.assertEqual(problems, [], "\n".join(problems))
        for scope, value in sorted(self.today.items()):
            self.assertIsNotNone(value, "today's producer %s handed over nothing at all" % scope)
            self.assertRegex(str(value), HEX64, "today's producer %s handed over %r" % (scope, value))

    def test_the_same_request_twice_is_bit_for_bit_the_same(self):
        first = self.answers[FRAME_SCOPE].get(VALUE_CELL)
        second = self.answers["twice"].get(VALUE_CELL)
        print("[T121] two identical requests: %s / %s" % (first, second))
        self.assertRegex(str(first), HEX64)
        self.assertEqual(first, second, "two identical requests to the same session gave two different"
                                        " content digests, so the value is not a function of the bytes")

    def test_one_changed_byte_changes_every_scope(self):
        problems = []
        for scope in SCOPES:
            before = self.before_edit[scope].get(VALUE_CELL)
            after = self.after_edit[scope].get(VALUE_CELL)
            print("[T121] %-15s before=%s after=%s" % (scope, before, after))
            if not self.edit.get("ok"):
                problems.append("the edit this criterion needs did not happen: %s" % fold(self.edit.get("text")))
                break
            if before == after:
                problems.append("(%s): the digest of that scope did not change after a real edit, so it does"
                                " not cover the bytes it claims to (before == after == %r)" % (scope, before))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_pin_the_session_does_not_say_is_refused_by_name(self):
        for label, answer, needle in (("a frame the session does not stand on", self.pinned_frame,
                                       str(OTHER_FRAME)),
                                      ("a preview the session is not in", self.pinned_preview,
                                       OTHER_PREVIEW)):
            text = fold(answer.get("text"))
            print("[T121] %s -> %s" % (label, text))
            self.assertIn("REFUSED 2", answer.get("text") or "",
                          "a context pin this session does not say was not refused (rc=2): %s" % text)
            self.assertIn(needle, text, "the refusal does not name the value that did not match: %s" % text)
        for answer in (self.pinned_frame, self.pinned_preview):
            self.assertNotIn("ACCEPTED", answer.get("text") or "",
                             "a refused request still ran through: %s" % fold(json.dumps(answer)))

    def test_an_unknown_scope_is_refused_and_the_closed_set_is_named(self):
        text = fold(self.unknown_scope.get("text"))
        print("[T121] an unknown scope -> %s" % text)
        self.assertIn("REFUSED 2", self.unknown_scope.get("text") or "",
                      "an unknown scope was not refused (rc=2): %s" % text)
        self.assertIn(UNKNOWN_SCOPE, text, "the refusal does not name the value it refused: %s" % text)
        for scope in SCOPES:
            self.assertIn(scope, text, "the refusal does not list the legal scope %r: %s" % (scope, text))

    def test_the_phase_ledger_counts_it_inside_that_bracket_only(self):
        ordinary = self.brackets["a command that changed nothing"]
        named = self.brackets["the digest request"]
        for label, record in (("a command that changed nothing", ordinary), ("the digest request", named)):
            self.assertTrue(record["answer"].get("ok"), "%s did not run: %s"
                            % (label, fold(json.dumps(record["answer"]))))
        problems = count_problems(ordinary["label"], 0, ordinary["delta"])
        problems += count_problems(named["label"], 1, named["delta"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_operator_entry_computes_the_same_value(self):
        print("[T121] run_operator %s -> ok=%r refused=%r text=%s"
              % (DIGEST_OPERATOR, self.operator_entry.get("ok"), self.operator_entry.get("refused"),
                 fold(self.operator_entry.get("text"))))
        self.assertTrue(self.operator_entry.get("ok"),
                        "the operator entry did not run: %s" % fold(json.dumps(self.operator_entry)))
        value = self.answers[EDIT_SCOPE].get(VALUE_CELL)
        self.assertIn(str(value), self.operator_entry.get("text") or "",
                      "the operator entry ran but did not name the digest the script face computed")

    def test_the_console_face_computes_the_same_value(self):
        value = self.answers[FRAME_SCOPE].get(VALUE_CELL)
        print("[T121] console face rc=%d values=%s" % (self.console["returncode"], self.console["values"]))
        self.assertEqual(self.console["returncode"], 0, "the window probe went red: %s" % self.console["tail"])
        self.assertTrue(self.console["values"], "the console face printed no digest at all: %s"
                                                % self.console["tail"])
        self.assertEqual(self.console["values"][-1], value,
                         "the digest operator read through the console computed another value (%r) than the"
                         " same operator read through the script face (%r)" % (self.console["values"][-1], value))

    def test_the_ordinary_answer_carries_none_of_those_cells(self):
        keys = sorted(self.ordinary.keys())
        print("[T121] the ordinary answer's cells: %s" % keys)
        for cell in DIGEST_CELLS:
            self.assertNotIn(cell, keys, "an ordinary command's answer carries %r, so the digest leaks out of"
                                         " the request that named it" % cell)

    def test_the_criteria_go_red_when_a_scope_answers_nothing(self):
        for scope in SCOPES:
            control = case_problems("the named request", scope, self.answers[scope],
                                    frame=WARM_FRAME, wanted=self.today[scope])
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        good = str(self.answers[EDIT_SCOPE].get(VALUE_CELL))
        broken = {
            "the value is empty": {SCOPE_CELL: EDIT_SCOPE, VALUE_CELL: ""},
            "the value cell is missing": {SCOPE_CELL: EDIT_SCOPE},
            "the value is not a sha256": {SCOPE_CELL: EDIT_SCOPE, VALUE_CELL: good[:63]},
            "the value is another scope's": {SCOPE_CELL: EDIT_SCOPE, VALUE_CELL: self.today[FRAME_SCOPE]},
            "the scope cell is another scope": {SCOPE_CELL: FRAME_SCOPE, VALUE_CELL: good},
            "the frame cell is missing": {SCOPE_CELL: FRAME_SCOPE, VALUE_CELL: good},
        }
        for label, answer in sorted(broken.items()):
            problems = case_problems("the named request", EDIT_SCOPE, answer,
                                     frame=WARM_FRAME, wanted=self.today[EDIT_SCOPE])
            self.assertTrue(problems, "%s: a reading with %s is still judged as fine => this criterion spins on"
                                      " nothing" % (label, label))
            self.assertIn(EDIT_SCOPE, "\n".join(problems),
                          "when it goes red it has to name the scope it judged: %s" % problems)
        for label, wanted, reading in (("the digest request", 1, {DIGEST_PHASE: {CALLS_KEY: 0}}),
                                       ("a command that changed nothing", 0, {DIGEST_PHASE: {CALLS_KEY: 1}})):
            problems = count_problems(label, wanted, reading)
            self.assertTrue(problems, "%s: a bracket reading %r is still judged as fine" % (label, reading))
            self.assertIn(label, "\n".join(problems), "it has to name the bracket it judged: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
