#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import ast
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

from test_59_window_wiring import gui_environment   # noqa: E402
from test_92_control_port import Port               # noqa: E402
import tmp_root                                     # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t127-answer-refused")

INJECTION = "MMDM_OPERATOR_ANSWER_REFUSAL"
DROP = "drop"
FORCE = "force"
INJECTIONS = (INJECTION,)

REFUSED = "refused"
EXIT_CODE = "exit_code"
REFUSAL = "refusal"
TEXT = "text"
OK = "ok"
LOG = "log"
DATA = "data"

CURSOR = "frame"
ACCOUNT_LINES = "account_lines"
UNDO_DEPTH = "undo_depth"
UNDO_CURSOR = "undo_cursor"
DIGEST_VALUE = "digest_value"

# 退出码 0 判过 / 1 跑了但判定否 / 2 拒绝 / 3 没有这条入口；期望值不是被测代码造出来的
JUDGED_NO = 1
REFUSED_CODE = 2

FAIL_MARK = "[FAIL] "

EDIT_SCOPE = "edit_data"
EXPORT_PREVIEW = "export"
OUT_OF_RANGE_FRAME = 99999
UNKNOWN_PREVIEW = "nonsense"

JUDGED_NO_OPERATOR = "motion_set_key"
JUDGED_NO_PARAMS = {"bone": "head", "frame": "0", "translation": "0,0,0"}


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def tail_of(answer):
    return " | answer: ok=%r refused=%r exit_code=%r refusal=%r text=%r" % (
        answer.get(OK), answer.get(REFUSED), answer.get(EXIT_CODE), answer.get(REFUSAL),
        fold(str(answer.get(TEXT)), 400))


def ask(port, request):
    return port.ask_json(request)


def run_operator(port, name, params, context="invoke"):
    return ask(port, {"op": "run_operator", "operator": name, "params": dict(params),
                      "context": context})


def run_script(port, code):
    return ask(port, {"op": "run_script", "script": "import mmdm\n" + code})


def printed_faces(answer):
    out = {}
    for line in (answer.get(TEXT) or "").splitlines():
        parts = line.split(" ")
        if len(parts) < 3 or parts[0] not in ("OP", "NO"):
            continue
        face, name = parts[0], parts[1]
        if len(parts) == 3:
            out[(face, name)] = (None, parts[2], None)
            continue
        text = ast.literal_eval(" ".join(parts[4:])) if len(parts) > 4 else None
        out[(face, name)] = (parts[2], parts[3], text)
    return out


def state_cells(port):
    answer = run_operator(port, "state", {})
    data = answer.get(DATA)
    if not isinstance(data, dict):
        raise AssertionError("the state operator answered no data cell: %s" % fold(json.dumps(answer)))
    return data


def account_lines_of(port):
    return state_cells(port).get(ACCOUNT_LINES)


def edit_digest(port):
    answer = run_operator(port, "digest",
                          {"scope": EDIT_SCOPE, "frame": "None", "start_frame": "None",
                           "preview": "None"})
    data = answer.get(DATA)
    value = data.get(DIGEST_VALUE) if isinstance(data, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise AssertionError("the edit-data digest was not computed: %s" % fold(json.dumps(answer)))
    return value


def open_a_session(port):
    opened = run_script(port, "mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
                        % (MODEL, MOTION))
    if opened.get("exit_code") != 0:
        raise AssertionError("the session could not be opened: %s" % fold(json.dumps(opened)))
    switched = run_operator(port, "set_preview", {"name": EXPORT_PREVIEW})
    if switched.get(EXIT_CODE) != 0:
        raise AssertionError("the export preview could not be entered: %s" % fold(json.dumps(switched)))
    return state_cells(port)


def refusal_cases(state):
    cursor = int(state[CURSOR])
    pinned = cursor + 100
    return (
        ("set_frame", {"frame": str(OUT_OF_RANGE_FRAME)}, str(OUT_OF_RANGE_FRAME)),
        ("set_preview", {"name": UNKNOWN_PREVIEW}, UNKNOWN_PREVIEW),
        ("reset_physics", {}, EXPORT_PREVIEW),
        ("digest", {"scope": EDIT_SCOPE, "frame": str(pinned), "start_frame": "None",
                    "preview": "None"}, str(pinned)),
        ("undo", {}, "undo"),
    )


def refused_problems(label, answer, needle):
    problems = []
    if answer.get(EXIT_CODE) != REFUSED_CODE:
        problems.append("%s: the run was refused and the answer carries exit_code=%r (a refusal means"
                        " nothing was done: %d)%s"
                        % (label, answer.get(EXIT_CODE), REFUSED_CODE, tail_of(answer)))
    if answer.get(REFUSED) is not True:
        problems.append("%s: the answer does not say refused=true (this run refused, so nothing was"
                        " done)%s" % (label, tail_of(answer)))
    if answer.get(OK) is not False:
        problems.append("%s: a refusal was reported as ok=%r (a refusal is never a yes)%s"
                        % (label, answer.get(OK), tail_of(answer)))
    refusal = str(answer.get(REFUSAL) or "")
    if not refusal.strip():
        problems.append("%s: the refusal names nothing (refusal=%r)%s"
                        % (label, answer.get(REFUSAL), tail_of(answer)))
    elif "\n" in refusal:
        problems.append("%s: the refusal is more than one line: %r" % (label, refusal))
    elif needle and needle not in refusal:
        problems.append("%s: the refusal does not name what it judged (%r is not in %r)"
                        % (label, needle, refusal))
    if str(answer.get(TEXT) or "") != refusal:
        problems.append("%s: the answer's text is not that one refusal sentence (%r vs %r)"
                        % (label, str(answer.get(TEXT)), refusal))
    log = answer.get(LOG)
    if not isinstance(log, list) or log != [FAIL_MARK + refusal]:
        problems.append("%s: the log is not exactly the one line of that refusal (%r vs %r)"
                        % (label, log, [FAIL_MARK + refusal]))
    return problems


def judged_no_problems(label, answer):
    problems = []
    if answer.get(EXIT_CODE) != JUDGED_NO:
        problems.append("%s: a run that judged no carries exit_code=%r (the code of 'it ran and the"
                        " judgement was no' is %d; 2 is the code of 'nothing was done')%s"
                        % (label, answer.get(EXIT_CODE), JUDGED_NO, tail_of(answer)))
    if answer.get(REFUSED) is not False:
        problems.append("%s: a run that judged no is marked refused=%r (that is the other bucket)%s"
                        % (label, answer.get(REFUSED), tail_of(answer)))
    if answer.get(OK) is not False:
        problems.append("%s: the judgement was no and the answer says ok=%r%s"
                        % (label, answer.get(OK), tail_of(answer)))
    return problems


def nothing_done_problems(label, before, after):
    problems = []
    if before["state"] != after["state"]:
        differing = sorted(key for key in set(before["state"]) | set(after["state"])
                           if before["state"].get(key) != after["state"].get(key))
        problems.append("%s: the refused runs moved the session state (cells that differ: %r; before=%r"
                        " after=%r)" % (label, differing, before["state"], after["state"]))
    if before["account"] != after["account"]:
        problems.append("%s: the refused runs touched the session account (its line count went %r -> %r)"
                        % (label, before["account"], after["account"]))
    if before["digest"] != after["digest"]:
        problems.append("%s: the refused runs moved one byte of the edit data (its content digest went"
                        " %s -> %s)" % (label, before["digest"], after["digest"]))
    return problems


def python_script(cases):
    lines = []
    for name, params, _needle in cases:
        kwargs = "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
        call = "mmdm.invoke_operator(%r%s)" % (name, kwargs)
        lines += [
            "try:",
            "    %s" % call,
            "    print('OP %s NOT-REFUSED')" % name,
            "except BaseException as exc:",
            "    print('OP %s %%s %%s %%r' %% (type(exc).__name__,"
            " getattr(exc, 'exit_code', '<none>'), str(exc)))" % name,
        ]
    kwargs = "".join(", %s=%r" % (key, value) for key, value in sorted(JUDGED_NO_PARAMS.items()))
    lines += [
        "try:",
        "    mmdm.execute_operator(%r%s)" % (JUDGED_NO_OPERATOR, kwargs),
        "    print('NO NOT-JUDGED-NO')",
        "except BaseException as exc:",
        "    print('NO %%s %%s %%s' %% (%r, type(exc).__name__, getattr(exc, 'exit_code', '<none>')))"
        % JUDGED_NO_OPERATOR,
    ]
    return "\n".join(lines) + "\n"


def refusal_classes():
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("%s --api-json is not green (rc=%d): %s"
                             % (MMDM, proc.returncode, fold(proc.stdout + proc.stderr)))
    payload = json.loads(proc.stdout)
    rows = (payload.get("python_module") or {}).get("refusals") or []
    if not rows:
        raise AssertionError("the exit declares no refusal class at all: %s" % fold(proc.stdout))
    return dict((str(row["exception"]), int(row["exit_code"])) for row in rows)


class TheRefusedRunIsARefusalTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.classes = refusal_classes()
        cls.port = Port(label="t127-refusals", env={INJECTION: ""})
        cls.state = open_a_session(cls.port)
        cls.cases = refusal_cases(cls.state)
        cls.judged_no = run_operator(cls.port, JUDGED_NO_OPERATOR, JUDGED_NO_PARAMS, context="execute")
        cls.before = {"state": cls.state, "account": account_lines_of(cls.port),
                      "digest": edit_digest(cls.port)}
        cls.answers = dict((name, run_operator(cls.port, name, params))
                           for name, params, _needle in cls.cases)
        cls.after_state = state_cells(cls.port)
        cls.after = {"state": cls.after_state, "account": account_lines_of(cls.port),
                     "digest": edit_digest(cls.port)}
        cls.faces_answer = run_script(cls.port, python_script(cls.cases))
        cls.faces = printed_faces(cls.faces_answer)
        cls.escape = run_script(cls.port, "mmdm.invoke_operator('set_frame', frame=%r)\n"
                                % str(OUT_OF_RANGE_FRAME))
        print("[T127] %s (execute): %s" % (JUDGED_NO_OPERATOR, fold(json.dumps(cls.judged_no), 600)))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_session_was_open_and_in_the_export_preview(self):
        self.assertEqual(self.state.get("preview"), EXPORT_PREVIEW,
                         "the session is not in the preview this criterion needs: %r"
                         % (self.state.get("preview"),))
        self.assertTrue(self.state.get("has_session"), self.state)
        for name, _params, _needle in self.cases:
            self.assertIn(name, self.answers, "no answer was read for %s" % name)

    def test_every_one_of_them_is_a_refusal(self):
        problems = []
        for name, _params, needle in self.cases:
            problems += refused_problems(name, self.answers[name], needle)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refused_runs_did_nothing(self):
        problems = nothing_done_problems("the five refusals", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.faces_answer.get(LOG), [],
                         "the five refusals added an account line: %s" % fold(json.dumps(self.faces_answer)))
        self.assertEqual(self.after_state.get(ACCOUNT_LINES), self.before["state"].get(ACCOUNT_LINES))
        self.assertEqual(self.after_state.get(UNDO_DEPTH), self.before["state"].get(UNDO_DEPTH))
        self.assertEqual(self.after_state.get(UNDO_CURSOR), self.before["state"].get(UNDO_CURSOR))
        self.assertEqual(self.after_state.get(CURSOR), self.before["state"].get(CURSOR))

    def test_a_run_that_judged_no_is_not_a_refusal(self):
        self.assertEqual(judged_no_problems(JUDGED_NO_OPERATOR, self.judged_no), [], "\n")
        self.assertTrue(self.answers["set_frame"].get(REFUSED),
                        "the control group: the refusal arm is not a refusal either => this pair judges"
                        " nothing")
        self.assertNotEqual(self.answers["set_frame"].get(EXIT_CODE), self.judged_no.get(EXIT_CODE),
                            "the two arms carry the same code => the pair cannot tell the buckets apart")

    def test_the_two_readers_can_tell_the_buckets_apart_when_they_are_fed_the_other_one(self):
        as_judged_no = dict(self.answers["set_frame"])
        as_judged_no[EXIT_CODE] = JUDGED_NO
        as_judged_no[REFUSED] = False
        problems = refused_problems("a refusal read as a judgement", as_judged_no,
                                    str(OUT_OF_RANGE_FRAME))
        self.assertTrue(problems, "a refusal folded into 'it ran and judged no' stayed green => this"
                                  " criterion cannot tell the two buckets apart")
        self.assertIn(EXIT_CODE, " ".join(problems))
        as_refused = dict(self.judged_no)
        as_refused[EXIT_CODE] = REFUSED_CODE
        as_refused[REFUSED] = True
        problems = judged_no_problems("a judgement read as a refusal", as_refused)
        self.assertTrue(problems, "a run that judged no reported as a refusal stayed green => this"
                                  " criterion cannot tell the two buckets apart")
        self.assertIn(REFUSED, " ".join(problems))

    def test_the_two_faces_were_both_reached(self):
        for name, _params, _needle in self.cases:
            with self.subTest(case=name):
                self.assertIn(("OP", name), self.faces, fold(repr(self.faces), 900))
                self.assertIn(name, self.answers, fold(repr(self.answers), 900))

    def test_each_of_them_is_the_same_code_and_the_same_one_sentence_on_both_faces(self):
        problems = []
        for name, _params, _needle in self.cases:
            _op_class, op_code, op_text = self.faces[("OP", name)]
            port_code = self.answers[name].get(EXIT_CODE)
            sentence = str(self.answers[name].get(REFUSAL) or "")
            if "NOT-REFUSED" in op_code:
                problems.append("%s: the script face did not refuse at all (%s)" % (name, op_code))
                continue
            if int(op_code) != REFUSED_CODE:
                problems.append("%s: the script face answered %s for this refusal (a refusal means"
                                " nothing was done: %d)" % (name, op_code, REFUSED_CODE))
            if port_code != REFUSED_CODE:
                problems.append("%s: the port face answered %r for this refusal (a refusal means nothing"
                                " was done: %d)" % (name, port_code, REFUSED_CODE))
            if port_code != int(op_code):
                problems.append("%s: the two faces answered different codes for one and the same refusal"
                                " (script face %s, port face %r)" % (name, op_code, port_code))
            if op_text != FAIL_MARK + sentence:
                problems.append("%s: the script face does not print the very line of that refusal"
                                " (%r vs %r)" % (name, op_text, FAIL_MARK + sentence))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_python_class_is_one_of_the_declared_refusal_classes(self):
        problems = []
        for name, _params, _needle in self.cases:
            class_name, code, _text = self.faces[("OP", name)]
            if class_name not in self.classes:
                problems.append("%s: the refusal raised %s, which the machine-readable exit does not"
                                " declare as a refusal class (%r)"
                                % (name, class_name, sorted(self.classes)))
                continue
            if int(code) != self.classes[class_name]:
                problems.append("%s: %s carries exit_code=%s and the exit declares %s for it"
                                % (name, class_name, code, self.classes[class_name]))
            if int(code) != REFUSED_CODE:
                problems.append("%s: the refusal's exit_code is %s (a refusal means nothing was done:"
                                " %d)" % (name, code, REFUSED_CODE))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_run_that_judged_no_is_a_runtime_error_without_an_exit_code(self):
        parts = self.faces.get(("NO", JUDGED_NO_OPERATOR))
        self.assertIsNotNone(parts, "the script printed no line for that judgement: %s"
                             % fold(repr(self.faces), 900))
        class_name, code = parts[0], parts[1]
        self.assertEqual(class_name, "RuntimeError",
                         "a run that judged no raised %s (it is neither one of the refusal classes nor a"
                         " judgement)" % class_name)
        self.assertNotIn(class_name, self.classes,
                         "a run that judged no raised %s, which the exit declares as a refusal class"
                         % class_name)
        self.assertEqual(code, "<none>",
                         "a run that judged no carries exit_code=%s: that is the refusal bucket's shape"
                         % code)

    def test_an_uncaught_refusal_ends_the_run_with_two(self):
        self.assertEqual(self.escape.get(EXIT_CODE), REFUSED_CODE,
                         "an uncaught refusal did not end the run with the refusal's code: %s"
                         % fold(json.dumps(self.escape))[:600])
        self.assertTrue(self.escape.get(REFUSED),
                        "the run answer does not say it was refused: %s"
                        % fold(json.dumps(self.escape))[:600])


class TheScriptEntryReportsTheRefusalCodeTest(unittest.TestCase):

    def test_an_uncaught_refusal_from_the_operator_face_exits_two(self):
        environment = gui_environment()
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "escape.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\nmmdm.invoke_operator('set_frame', frame=%r)\n"
                         % str(OUT_OF_RANGE_FRAME))
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "script-entry-data")
        for name in INJECTIONS + ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
            env.pop(name, None)
        proc = subprocess.run([environment.exe, "python", "--script", script,
                               "--model", MODEL, "--motion", MOTION],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
        print("[T127] the script entry with an escaped refusal -> rc=%d" % proc.returncode)
        self.assertEqual(proc.returncode, REFUSED_CODE,
                         "an uncaught refusal out of a script left this process with rc=%d (the refusal's"
                         " code is %d; 1 would say 'the script crashed on its own'):\n%s"
                         % (proc.returncode, REFUSED_CODE, fold(proc.stdout + proc.stderr)))
        self.assertIn(str(OUT_OF_RANGE_FRAME), proc.stdout + proc.stderr,
                      "the refusal that ended this run does not name the frame it judged:\n%s"
                      % fold(proc.stdout + proc.stderr))


class TheCounterProofTest(unittest.TestCase):

    def refusal_reading(self, port):
        open_a_session(port)
        return run_operator(port, "set_frame", {"frame": str(OUT_OF_RANGE_FRAME)}), \
            str(OUT_OF_RANGE_FRAME)

    def judged_no_reading(self, port):
        return run_operator(port, JUDGED_NO_OPERATOR, JUDGED_NO_PARAMS, context="execute")

    def test_dropping_the_cell_turns_the_refusal_red_and_names_it(self):
        port = Port(label="t127-drop", env={INJECTION: DROP})
        try:
            answer, needle = self.refusal_reading(port)
            print("[T127] $%s=%s -> %s" % (INJECTION, DROP, fold(json.dumps(answer), 500)))
            problems = refused_problems("the refusal ($%s=%s)" % (INJECTION, DROP), answer, needle)
            self.assertTrue(problems, "folding the answer's refusal cell away (the shape before this"
                                      " ticket) left the criterion green => it cannot tell the two"
                                      " buckets apart")
            joined = "\n".join(problems)
            self.assertIn(REFUSED, joined,
                          "when it goes red it has to name the cell that is missing: %s" % joined)
            self.assertIn(EXIT_CODE, joined,
                          "when it goes red it has to name the code it got: %s" % joined)
            self.assertEqual(judged_no_problems("the judgement ($%s=%s)" % (INJECTION, DROP),
                                                self.judged_no_reading(port)), [], "\n")
        finally:
            port.close()

    def test_forcing_a_judgement_to_be_a_refusal_turns_that_check_red_and_names_it(self):
        port = Port(label="t127-force", env={INJECTION: FORCE})
        try:
            answer = self.judged_no_reading(port)
            print("[T127] $%s=%s -> %s" % (INJECTION, FORCE, fold(json.dumps(answer), 500)))
            problems = judged_no_problems("the judgement ($%s=%s)" % (INJECTION, FORCE), answer)
            self.assertTrue(problems, "a run that judged no, injected as a refusal, left the criterion"
                                      " green => 'it ran and judged no' and 'nothing was done' have become"
                                      " one bucket")
            joined = "\n".join(problems)
            self.assertIn(REFUSED, joined,
                          "when it goes red it has to name the cell that changed: %s" % joined)
            self.assertIn(EXIT_CODE, joined,
                          "when it goes red it has to name the code it got: %s" % joined)
            refused, needle = self.refusal_reading(port)
            self.assertEqual(refused_problems("the refusal ($%s=%s)" % (INJECTION, FORCE), refused,
                                              needle), [], "\n")
        finally:
            port.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
