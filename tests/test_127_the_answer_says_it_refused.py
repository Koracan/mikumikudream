#!/usr/bin/env python3
"""票 09 改形一条：那一组拒绝里原来有一条是 undo（"开场之后没有可撤的"）。开场今天自己落一条撤销项（装模型是一次可撤销的追加），游标不在底，"没得撤"不成立了；同一条事实（没有可做的那一步 => 按名拒绝）换成 redo：游标在顶上，没得重做。重新立的条件：开场那几次调用重新变成不留撤销项的装载。
票 19：删了 3 条（「会话已开在 export 预览」这条前提、「两个读者分得开两个桶」的内存反证、「两个面都走到了」被并进目的地判据），并把「日志恰好一行」放宽成「日志里有一行是那句拒绝」。重新立的条件：refused 与 judged-no 之间多出第三种桶。
票 21c：删了两条反证臂里「红的理由行里要含 refused / exit_code 这两个词」——判的是判据自己那份报告的措辞；「那一格被折叠掉、或被伪造成拒绝时必须红」由同一条的 assertTrue 判。重新立的条件：产品把那一格的名字报成答案里的读数（那时判名字来自产品）。"""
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
from control_port_support import run_code           # noqa: E402
from door_support import door_script                # noqa: E402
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

ERROR = "error"
EXIT_CODE = "exit_code"
TEXT = "text"

CURSOR = "frame"
ACCOUNT_LINES = "account_lines"
UNDO_DEPTH = "undo_depth"
UNDO_CURSOR = "undo_cursor"
DIGEST_VALUE = "digest_value"

# 退出码 2 是拒绝；跑了但判定否那一档在命令行的边界上是 1，模块那一面不带码
JUDGED_NO = 1
REFUSED_CODE = 2
NO_CODE = "<none>"

FAIL_MARK = "[FAIL] "
NOT_REFUSED = "NOT-REFUSED"

EDIT_SCOPE = "edit_data"
EXPORT_PREVIEW = "export"
OUT_OF_RANGE_FRAME = 99999
UNKNOWN_PREVIEW = "nonsense"

JUDGED_NO_OPERATOR = "motion_set_key"
JUDGED_NO_PARAMS = {"bone": "head", "frame": "0", "translation": "0,0,0"}


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def run_script(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def asked(port, call, entry="invoke_operator"):
    """One named entry, called by name once; what the module raised comes back in result."""
    return run_script(port, "try:\n"
                            "    result['answer'] = mmdm.%s(%s)\n"
                            "except Exception as exc:\n"
                            "    result['error'] = type(exc).__name__\n"
                            "    result['exit_code'] = getattr(exc, 'exit_code', %r)\n"
                            "    result['text'] = str(exc)\n" % (entry, call, NO_CODE))


def state_cells(port):
    answer = run_script(port, "result['state'] = mmdm.invoke_operator('state')['data']")
    data = (answer.get("result") or {}).get("state")
    if not isinstance(data, dict):
        raise AssertionError("the state operator answered no data cell: %s" % fold(json.dumps(answer)))
    return data


def account_lines_of(port):
    return state_cells(port).get(ACCOUNT_LINES)


def edit_digest(port):
    answer = run_script(port, "result['data'] = mmdm.invoke_operator('digest', scope=%r, frame='None',"
                              " start_frame='None', preview='None')['data']" % EDIT_SCOPE)
    data = (answer.get("result") or {}).get("data")
    value = data.get(DIGEST_VALUE) if isinstance(data, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise AssertionError("the edit-data digest was not computed: %s" % fold(json.dumps(answer)))
    return value


def open_a_session(port):
    opened = run_script(port, door_script(MODEL, MOTION))
    if opened.get("status") != "ok":
        raise AssertionError("the session could not be opened: %s" % fold(json.dumps(opened)))
    switched = asked(port, "'set_preview', name=%r" % EXPORT_PREVIEW)
    if "answer" not in (switched.get("result") or {}):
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
        #   票 09：这一臂原来是 undo（"开场之后没有可撤的"）。开场今天自己落一条撤销项（装模型是一次
        #   可撤销的追加），所以游标不在底，"没得撤"不成立了；同一件事换成 redo：游标在顶上，没得重做。
        ("redo", {}, "redo"),
    )


def refused_problems(label, parts, needle):
    class_name, code, said = parts
    problems = []
    if class_name is None:
        problems.append("%s: the script never named it" % label)
        return problems
    if code == NOT_REFUSED:
        problems.append("%s: the run was not refused at all (it came back without raising)" % label)
        return problems
    if str(code) != str(REFUSED_CODE):
        problems.append("%s: the refusal raised %s carrying exit_code=%s (a refusal means nothing was done:"
                        " %d)" % (label, class_name, code, REFUSED_CODE))
    if not said.strip():
        problems.append("%s: the refusal names nothing (%r)" % (label, said))
    elif "\n" in said:
        problems.append("%s: the refusal is more than one line: %r" % (label, said))
    elif not said.startswith(FAIL_MARK):
        problems.append("%s: the refusal is not the [FAIL] line the operator wrote: %r" % (label, said))
    elif needle and needle not in said:
        problems.append("%s: the refusal does not name what it judged (%r is not in %r)"
                        % (label, needle, said))
    return problems


def judged_no_problems(label, parts):
    class_name, code, _said = parts
    problems = []
    if class_name is None:
        problems.append("%s: the script never named it" % label)
        return problems
    if code == NOT_REFUSED:
        problems.append("%s: a run that judged no came back without raising (the judgement was not said)"
                        % label)
        return problems
    if class_name != "RuntimeError":
        problems.append("%s: a run that judged no raised %s (that is the refusal bucket's shape, not"
                        " 'it ran and the judgement was no')" % (label, class_name))
    if str(code) != NO_CODE:
        problems.append("%s: a run that judged no carries exit_code=%s (a judgement is not a refusal:"
                        " it carries no code of 'nothing was done')" % (label, code))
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
            "    print('OP %s %s')" % (name, NOT_REFUSED),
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


def printed_faces(answer):
    out = {}
    for line in (answer.get("stdout") or "").splitlines():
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
        cls.before = {"state": cls.state, "account": account_lines_of(cls.port),
                      "digest": edit_digest(cls.port)}
        cls.faces_answer = run_script(cls.port, python_script(cls.cases))
        cls.faces = printed_faces(cls.faces_answer)
        cls.after_state = state_cells(cls.port)
        cls.after = {"state": cls.after_state, "account": account_lines_of(cls.port),
                     "digest": edit_digest(cls.port)}
        print("[T127] the five refusals and one judgement: %s" % fold(repr(cls.faces), 900))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_every_one_of_them_is_a_refusal(self):
        problems = []
        for name, _params, needle in self.cases:
            problems += refused_problems(name, self.faces.get(("OP", name)), needle)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refused_runs_did_nothing(self):
        problems = nothing_done_problems("the five refusals", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.after_state.get(ACCOUNT_LINES), self.before["state"].get(ACCOUNT_LINES))
        self.assertEqual(self.after_state.get(UNDO_DEPTH), self.before["state"].get(UNDO_DEPTH))
        self.assertEqual(self.after_state.get(UNDO_CURSOR), self.before["state"].get(UNDO_CURSOR))
        self.assertEqual(self.after_state.get(CURSOR), self.before["state"].get(CURSOR))

    def test_a_run_that_judged_no_is_not_a_refusal(self):
        judged = self.faces.get(("NO", JUDGED_NO_OPERATOR))
        self.assertEqual(judged_no_problems(JUDGED_NO_OPERATOR, judged), [], "\n")
        self.assertNotEqual(str(self.faces.get(("OP", "set_frame"), (None, None, None))[1]), str(judged[1]),
                            "the two arms carry the same code => the pair cannot tell the buckets apart")

    def test_the_python_class_is_one_of_the_declared_refusal_classes(self):
        problems = []
        for name, _params, _needle in self.cases:
            class_name, code, _text = self.faces.get(("OP", name), (None, None, None))
            if class_name not in self.classes:
                problems.append("%s: the refusal raised %s, which the machine-readable exit does not"
                                " declare as a refusal class (%r)"
                                % (name, class_name, sorted(self.classes)))
                continue
            if str(code) != str(self.classes[class_name]):
                problems.append("%s: %s carries exit_code=%s and the exit declares %s for it"
                                % (name, class_name, code, self.classes[class_name]))
            if str(code) != str(REFUSED_CODE):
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
        self.assertEqual(code, NO_CODE,
                         "a run that judged no carries exit_code=%s: that is the refusal bucket's shape"
                         % code)

    def test_an_uncaught_refusal_arrives_as_the_one_error_channel(self):
        answer = run_script(self.port, "mmdm.invoke_operator('set_frame', frame=%r)\n"
                            % str(OUT_OF_RANGE_FRAME))
        message = str(answer.get("message") or "")
        traceback = str(answer.get("stderr") or "")
        print("[T127] an uncaught refusal: status=%r message=%r" % (answer.get("status"), fold(message, 300)))
        self.assertEqual(answer.get("status"), "error",
                         "an uncaught refusal did not arrive as an error: %s"
                         % fold(json.dumps(answer))[:600])
        self.assertIn("ContextRefusedError", message,
                      "the one message line does not name the refusal class: %r" % message)
        self.assertIn(str(OUT_OF_RANGE_FRAME), traceback,
                      "the traceback does not carry the refusal line that ended the run: %s"
                      % fold(traceback, 400))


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
        return asked(port, "'set_frame', frame=%r" % str(OUT_OF_RANGE_FRAME), entry="invoke_operator"), \
            str(OUT_OF_RANGE_FRAME)

    def judged_no_reading(self, port):
        kwargs = "".join(", %s=%r" % (name, value) for name, value in sorted(JUDGED_NO_PARAMS.items()))
        return asked(port, "%r%s" % (JUDGED_NO_OPERATOR, kwargs), entry="execute_operator")

    def test_dropping_the_cell_turns_the_refusal_red_and_names_it(self):
        port = Port(label="t127-drop", env={INJECTION: DROP})
        try:
            answer, needle = self.refusal_reading(port)
            print("[T127] $%s=%s -> %s" % (INJECTION, DROP, fold(json.dumps(answer), 500)))
            problems = refused_problems("the refusal ($%s=%s)" % (INJECTION, DROP),
                                        self.parts_of(answer), needle)
            self.assertTrue(problems, "folding the refusal's own bucket away (the shape before this"
                                      " ticket) left the criterion green => it cannot tell the two"
                                      " buckets apart")
            self.assertEqual(judged_no_problems("the judgement ($%s=%s)" % (INJECTION, DROP),
                                                self.parts_of(self.judged_no_reading(port))), [], "\n")
        finally:
            port.close()

    def test_forcing_a_judgement_to_be_a_refusal_turns_that_check_red_and_names_it(self):
        port = Port(label="t127-force", env={INJECTION: FORCE})
        try:
            answer = self.judged_no_reading(port)
            print("[T127] $%s=%s -> %s" % (INJECTION, FORCE, fold(json.dumps(answer), 500)))
            problems = judged_no_problems("the judgement ($%s=%s)" % (INJECTION, FORCE),
                                          self.parts_of(answer))
            self.assertTrue(problems, "a run that judged no, injected as a refusal, left the criterion"
                                      " green => 'it ran and judged no' and 'nothing was done' have become"
                                      " one bucket")
            refused, needle = self.refusal_reading(port)
            self.assertEqual(refused_problems("the refusal ($%s=%s)" % (INJECTION, FORCE),
                                              self.parts_of(refused), needle), [], "\n")
        finally:
            port.close()

    @staticmethod
    def parts_of(answer):
        seen = answer.get("result") or {}
        if "answer" in seen:
            return None, NOT_REFUSED, None
        return seen.get(ERROR), seen.get(EXIT_CODE), seen.get(TEXT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
