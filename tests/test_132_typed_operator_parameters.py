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

from test_59_window_wiring import gui_environment   # noqa: E402
from test_92_control_port import Port               # noqa: E402
import hashing                                      # noqa: E402
import tmp_root                                     # noqa: E402

from api_json_support import FedReading             # noqa: E402
from api_json_support import SHORT_READING_MARK     # noqa: E402
from api_json_support import ShortReading           # noqa: E402
from api_json_support import help_reading           # noqa: E402
from api_json_support import require_well_formed    # noqa: E402
from api_json_support import short_reading_report   # noqa: E402
from api_json_support import short_readings         # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t132-typed-params")

TYPE_NAMES = ("text", "integer", "number", "switch", "integers", "numbers")

SWITCH_SPELLINGS = ("on", "1", "true", "yes", "off", "0", "false", "no")
SWITCH_OTHER_TEXTS = ("ON", "TRUE", "Yes", "Off", "maybe", "2", "", " on")

# 闸按「拼错的参数名 -> 必填 -> 每一格的形状」这个次序问，所以必填那一格空着就不是在判形状
SWITCH_PROBE_FILLERS = {
    "abc_selftest": {"output": os.path.join(TMP, "flip-winding.abc"),
                     "expected-file": os.path.join(TMP, "no-such-expected.json"),
                     "model": os.path.join(TMP, "no-such-model.pmx")},
    "bake": {"model": os.path.join(TMP, "no-such-model.pmx")},
    "collapse": {"model": os.path.join(TMP, "no-such-model.pmx"),
                 "motion": os.path.join(TMP, "no-such-motion.vmd"),
                 "output": os.path.join(TMP, "collapse-out.vmd")},
    "eval_probe": {"model": os.path.join(TMP, "no-such-model.pmx")},
    "internal_ik": {"model": os.path.join(TMP, "no-such-model.pmx"), "chain": "hip,knee", "end": "ankle"},
    "physics_probe": {"model": os.path.join(TMP, "no-such-model.pmx")},
    "render_display": {},
    "render_frame": {"model": os.path.join(TMP, "no-such-model.pmx"),
                     "output": os.path.join(TMP, "one-switch-reading.png")},
    "report": {"artifacts": os.path.join(TMP, "no-such-manifest.json")},
    "timeline_dump": {"output": os.path.join(TMP, "timeline-dump.json")},
}

CASE_OPERATOR = "motion_set_key"
CASE_PARAMS = {"bone": "head", "frame": "abc"}
CASE_PARAM = "frame"

# 拒绝那一行的标记与两档的码：0 判过 / 1 跑了但判定否 / 2 拒绝 / 3 没有这条入口
FAIL_MARK = "[FAIL] "
REFUSED_CODE = 2
INVALID_PARAMS_CLASS = "InvalidParamsError"


def setUpModule():
    os.makedirs(TMP, exist_ok=True)


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())[:limit]


def run_mmdm(*argv):
    return subprocess.run([MMDM] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def run_gui(*argv):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([environment.exe] + list(argv), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=env)


def write_script(name, body, root=TMP):
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def bare(line):
    text = (line or "").strip()
    return text[len(FAIL_MARK):] if text.startswith(FAIL_MARK) else text


def fail_line_of(blob):
    for line in reversed((blob or "").splitlines()):
        if FAIL_MARK in line:
            return line[line.index(FAIL_MARK):]
    return ""


def exception_line_of(blob):
    answer = ""
    for line in (blob or "").splitlines():
        head, sep, tail = line.partition(": ")
        if sep and head.endswith(("Error", "Exception")) and FAIL_MARK in tail:
            answer = tail.strip()
    return answer


def api_payload():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s --api-json is not green (rc=%d): %s"
                             % (MMDM, proc.returncode, fold(proc.stdout + proc.stderr)))
    return json.loads(proc.stdout)


def declared_params(payload):
    table = {}
    for entry in payload.get("operators") or []:
        for param in entry.get("params") or []:
            table[(str(entry.get("name")), str(param.get("name")))] = (
                str(param.get("type")), bool(param.get("required")))
    return table


PARAM_OBJECT_KEYS = ("help", "name", "required", "type", "values", "ways")


def param_object_problems(payload):
    problems, seen = [], 0
    for entry in payload.get("operators") or []:
        for param in entry.get("params") or []:
            seen += 1
            label = "%s --%s" % (entry.get("name"), param.get("name"))
            cells = tuple(sorted(param))
            if cells != PARAM_OBJECT_KEYS:
                extra = sorted(set(cells) - set(PARAM_OBJECT_KEYS))
                missing = sorted(set(PARAM_OBJECT_KEYS) - set(cells))
                problems.append("%s carries the cells %r (%d extra %r, %d missing %r); one parameter"
                                " object is exactly %r"
                                % (label, cells, len(extra), extra, len(missing), missing,
                                   list(PARAM_OBJECT_KEYS)))
            if not str(param.get("type") or "").strip():
                problems.append("%s carries no type: nothing then says what value it takes, and this"
                                " version has no 'takes a value' cell to fall back on" % label)
    if not seen:
        problems.append("the exit reports not one parameter object => this criterion judges nothing")
    return problems


def help_param_table(text):
    table, seen = {}, False
    for line in text.splitlines():
        if line.strip() == "params:":
            seen = True
            continue
        if not seen:
            continue
        parts = line.split()
        if len(parts) < 4 or not parts[0].startswith("--"):
            continue
        if parts[1] not in ("<value>", "(flag)") or parts[2] not in ("required", "optional"):
            continue
        table[parts[0][2:]] = (parts[2] == "required", parts[1] == "<value>", parts[3])
    return table




def cli_reading():
    argv = []
    for key, value in sorted(CASE_PARAMS.items()):
        argv += ["--%s" % key, value]
    proc = run_mmdm(CASE_OPERATOR, *argv)
    return proc.returncode, bare(fail_line_of(proc.stdout + proc.stderr))


def python_export_reading():
    script = write_script("uncaught_param_refusal.py",
                          "import mmdm\n"
                          "mmdm.execute_operator(%r%s)\n"
                          % (CASE_OPERATOR,
                             "".join(", %s=%r" % (key, value)
                                     for key, value in sorted(CASE_PARAMS.items()))))
    proc = run_mmdm("-b", "--python", script)
    return proc.returncode, bare(exception_line_of(proc.stdout + proc.stderr))


def window_script_probe():
    script = write_script("window_param_refusal.py", window_param_refusal_script())
    return run_gui("python", "--script", script)


def window_script_reading(proc):
    return proc.returncode, bare(exception_line_of(proc.stdout + proc.stderr))


def python_refusal_reading(code, root=TMP):
    script = write_script("caught_probe.py",
                          "import mmdm\n"
                          "try:\n"
                          "    %s\n"
                          "    print('RESULT ran')\n"
                          "except BaseException as exc:\n"
                          "    print('RESULT', type(exc).__name__, getattr(exc, 'exit_code', '<none>'),"
                          " '<<<', str(exc), '>>>')\n" % code, root)
    proc = run_mmdm("-b", "--python", script)
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        if parts[1] == "ran":
            return "ran", "<none>", ""
        text = tail[:tail.rindex(">>>")] if ">>>" in tail else tail
        return parts[1], parts[2], bare(text)
    raise AssertionError("the probe printed no RESULT line: %s" % fold(proc.stdout + proc.stderr))


def port_reading(port, context):
    answer = port.ask_json({"op": "run_operator", "operator": CASE_OPERATOR,
                            "params": dict(CASE_PARAMS), "context": context})
    return int(answer.get("exit_code", -1)), bare(str(answer.get("refusal") or "")), answer


def run_script_in(port, code):
    return port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})


def session_state(port):
    answer = port.ask_json({"op": "run_operator", "operator": "state", "params": {},
                            "context": "invoke"})
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("the state operator answered no data cell: %s" % fold(json.dumps(answer)))
    return data


def edit_digest(port):
    answer = port.ask_json({"op": "run_operator", "operator": "digest", "context": "invoke",
                            "params": {"scope": "edit_data", "frame": "None", "start_frame": "None",
                                       "preview": "None"}})
    data = answer.get("data")
    value = data.get("digest_value") if isinstance(data, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise AssertionError("the edit-data digest was not computed: %s" % fold(json.dumps(answer)))
    return value


def run_in_script(port, code):
    answer = run_script_in(port, "try:\n"
                                 "    %s\n"
                                 "    print('RESULT ran')\n"
                                 "except BaseException as exc:\n"
                                 "    print('RESULT', type(exc).__name__, getattr(exc, 'exit_code',"
                                 " '<none>'), '<<<', str(exc), '>>>')\n" % code)
    for line in (answer.get("text") or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        if parts[1] == "ran":
            return "ran", "<none>", ""
        text = tail[:tail.rindex(">>>")] if ">>>" in tail else tail
        return parts[1], parts[2], bare(text)
    raise AssertionError("the script printed no RESULT line: %s" % fold(json.dumps(answer), 700))




def switch_probe_cases(switch_params):
    cases, keys = [], {}
    for operator, param in sorted(switch_params):
        if operator not in SWITCH_PROBE_FILLERS:
            raise AssertionError(
                "no probe args are registered for %s --%s: the gate asks for a missing required argument"
                " before it ever looks at this one, so the reading would judge nothing" % (operator, param))
        for text in SWITCH_SPELLINGS + SWITCH_OTHER_TEXTS:
            params = dict(SWITCH_PROBE_FILLERS[operator], **{param: text})
            keys[len(cases)] = (operator, param, text)
            cases.append((operator, params))
    return cases, keys


def switch_gate_readings(switch_params, root=TMP):
    cases, keys = switch_probe_cases(switch_params)
    body = ["import mmdm", "CASES = []"]
    for operator, params in cases:
        body.append("CASES.append((%r, %r))" % (operator, params))
    body += [
        "for index, (operator, params) in enumerate(CASES):",
        "    try:",
        "        mmdm.execute_operator(operator, **params)",
        "        print('RESULT', index, 'ran', '0', '<<<', '', '>>>')",
        "    except BaseException as exc:",
        "        print('RESULT', index, type(exc).__name__, getattr(exc, 'exit_code', '<none>'),",
        "              '<<<', str(exc), '>>>')",
    ]
    script = write_script("switch-gate.py", "\n".join(body) + "\n", root)
    proc = run_mmdm("-b", "--python", script)
    answers = {}
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        answers[int(parts[1])] = (parts[2], parts[3],
                                  bare(tail[:tail.rindex(">>>")] if ">>>" in tail else tail))
    if len(answers) != len(cases):
        raise AssertionError("the gate probe answered %d of %d call(s) (rc=%d): %s"
                             % (len(answers), len(cases), proc.returncode, fold(proc.stdout + proc.stderr)))
    table = {}
    for index, (operator, param, text) in keys.items():
        name, code, sentence = answers[index]
        verdict = "refused" if name == INVALID_PARAMS_CLASS else "taken"
        table.setdefault((operator, param), {})[text] = (verdict, code, sentence)
    return table




def same_conclusion_problems(readings, param, type_name):
    problems = []
    labels = sorted(readings)
    if len(labels) < 2:
        problems.append("only %d front end(s) were read => 'one conclusion everywhere' judges nothing"
                        % len(labels))
        return problems
    for label in labels:
        code, sentence = readings[label]
        if code != REFUSED_CODE:
            problems.append("%s: this value is refused with %d at every front end, this one answered %r"
                            " (%s)" % (label, REFUSED_CODE, code, sentence or "<no sentence>"))
            continue
        if not sentence:
            problems.append("%s: refused without one sentence naming it" % label)
            continue
        for needle in ("--" + param, type_name):
            if needle not in sentence:
                problems.append("%s: the refusal does not name %r (%r)" % (label, needle, sentence))
    codes = sorted(set(readings[label][0] for label in labels))
    if len(codes) != 1:
        problems.append("the front ends give different codes for one input: %r"
                        % dict((label, readings[label][0]) for label in labels))
    sentences = sorted(set(readings[label][1] for label in labels))
    if len(sentences) != 1:
        problems.append("the front ends give different sentences for one input: %r"
                        % dict((label, fold(readings[label][1], 200)) for label in labels))
    return problems


def kind_refusal_problems(name, code_text, sentence, param, type_name):
    problems = []
    if name != INVALID_PARAMS_CLASS:
        problems.append("a value whose kind the declaration does not take has to be refused as"
                        " %s (the class of 'validate_params refused the call'), got %r"
                        % (INVALID_PARAMS_CLASS, name))
    if code_text != str(REFUSED_CODE):
        problems.append("that refusal carries exit_code=%r (a refusal means nothing was done: %d)"
                        % (code_text, REFUSED_CODE))
    for needle in ("--" + param, type_name):
        if needle not in (sentence or ""):
            problems.append("the refusal does not name %r (%r)" % (needle, sentence))
    return problems


def help_vs_exit_problems(declared, helped):
    problems = []
    if not declared:
        problems.append("the exit declares no parameter => this reconciliation judges nothing")
    for (operator, param), (type_name, required) in sorted(declared.items()):
        row = helped.get(operator, {}).get(param)
        if row is None:
            problems.append("the help of %s does not render the parameter %s at all" % (operator, param))
            continue
        if row[2] != type_name:
            problems.append("the help of %s renders --%s as %r and the exit declares %r"
                            % (operator, param, row[2], type_name))
        if not row[1]:
            problems.append("the help of %s renders --%s without a value, and every parameter takes one"
                            % (operator, param))
        if row[0] != required:
            problems.append("the help of %s renders --%s as (required=%r) and the exit declares (required=%r)"
                            % (operator, param, row[0], required))
    for operator in sorted(helped):
        for param in sorted(helped[operator]):
            if (operator, param) not in declared:
                problems.append("the help of %s renders --%s and the exit declares no such parameter"
                                % (operator, param))
    return problems


def type_name_problems(declared):
    problems = []
    if not declared:
        problems.append("the exit declares no parameter at all => this criterion judges nothing")
    for (operator, param), row in sorted(declared.items()):
        if row[0] not in TYPE_NAMES:
            problems.append("%s --%s carries type %r, which is not one of %r"
                            % (operator, param, row[0], list(TYPE_NAMES)))
    return problems


def sha256_of(path):
    return hashing.sha256_file(path)




def switch_writeback_readings(root=TMP):
    script = write_script("switch-writeback.py",
                          "import mmdm, os\n"
                          "ROOT = %r\n"
                          "TMP = %r\n"
                          "for label, value in (('false', False), ('true', True)):\n"
                          "    answer = mmdm.execute_operator(\n"
                          "        'collapse',\n"
                          "        model=os.path.join(ROOT, 'assets', 'fixtures', 'single-leg-ik.pmx'),\n"
                          "        motion=os.path.join(ROOT, 'assets', 'fixtures', 'single-leg-ik.vmd'),\n"
                          "        output=os.path.join(TMP, 'writeback-' + label + '.vmd'),\n"
                          "        pmx_ik_fold=value)\n"
                          "    line = [row for row in answer['log'] if 'pmx_ik_fold=' in row]\n"
                          "    print('RESULT', label, line[0].rsplit('pmx_ik_fold=', 1)[1].strip()"
                          " if line else '<no line>')\n" % (ROOT, root), root)
    proc = run_mmdm("-b", "--python", script)
    readings = {}
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        parts = line.split()
        readings[parts[1]] = parts[2] if len(parts) > 2 else "<nothing>"
    if sorted(readings) != ["false", "true"]:
        raise AssertionError("the write-back probe answered %r (rc=%d): %s"
                             % (readings, proc.returncode, fold(proc.stdout + proc.stderr)))
    return readings


def switch_writeback_problems(readings):
    problems = []
    if len(readings) < 2:
        problems.append("only %d branch(es) were read => this criterion judges nothing" % len(readings))
    for native, want in (("false", "off"), ("true", "on")):
        got = readings.get(native, "<not read>")
        if got != want:
            problems.append("a bool %s handed to a switch parameter was written out as %r, and this type writes"
                            " that branch as %r" % (native, got, want))
    return problems




SWITCH_FRONT_OPERATOR = "collapse"
SWITCH_FRONT_PARAM = "pmx_ik_fold"
SWITCH_FRONT_TAKEN = ("1", "None")
SWITCH_FRONT_REFUSED = "maybe"
SWITCH_FRONT_TEXTS = SWITCH_FRONT_TAKEN + (SWITCH_FRONT_REFUSED,)
SWITCH_FRONT_EXPECTATIONS = {"1": "taken", "None": "taken", "maybe": "refused"}
SWITCH_FRONT_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
SWITCH_FRONT_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")


def switch_front_params(tag, text):
    return {"model": SWITCH_FRONT_MODEL, "motion": SWITCH_FRONT_MOTION,
            "output": os.path.join(TMP, "front-%s.vmd" % tag), SWITCH_FRONT_PARAM: text}


def switch_front_script_body(prefix):
    body = ["import mmdm", "CASES = []"]
    for text in SWITCH_FRONT_TEXTS:
        body.append("CASES.append((%r, %r))" % (text, switch_front_params(prefix + "-" + text, text)))
    body += [
        "for index, (text, params) in enumerate(CASES):",
        "    try:",
        "        answer = mmdm.execute_operator(%r, **params)" % SWITCH_FRONT_OPERATOR,
        "        print('RESULT', index, 'ran', 0 if answer.get('ok') else 1, '<<<', '', '>>>')",
        "    except BaseException as exc:",
        "        result = getattr(exc, 'result', None)",
        "        code = getattr(exc, 'exit_code', None)",
        "        if code is None:",
        "            code = 0 if (isinstance(result, dict) and result.get('ok')) else 1",
        "        print('RESULT', index, type(exc).__name__, code, '<<<', str(exc), '>>>')",
    ]
    return "\n".join(body) + "\n"


def window_param_refusal_script():
    return switch_front_script_body("window") + \
        "mmdm.invoke_operator(%r%s)\n" % (CASE_OPERATOR,
                                           "".join(", %s=%r" % (key, value)
                                                   for key, value in sorted(CASE_PARAMS.items())))


def switch_front_readings(lines):
    rows = {}
    for line in (lines or "").splitlines():
        if not line.startswith("RESULT "):
            continue
        head, _, tail = line.partition("<<<")
        parts = head.split()
        index = int(parts[1])
        if index in rows:
            continue
        sentence = "" if parts[2] == "ran" else bare(tail[:tail.rindex(">>>")] if ">>>" in tail else tail)
        rows[index] = (int(parts[3]) if parts[3].lstrip("-").isdigit() else -1, sentence)
    return dict((SWITCH_FRONT_TEXTS[index], rows[index]) for index in sorted(rows)
                if 0 <= index < len(SWITCH_FRONT_TEXTS))


def cli_switch_front_readings():
    readings = {}
    for text in SWITCH_FRONT_TEXTS:
        params = switch_front_params("cli-" + text, text)
        argv = []
        for key in sorted(params):
            argv += ["--" + key, params[key]]
        proc = run_mmdm(SWITCH_FRONT_OPERATOR, *argv)
        readings[text] = (proc.returncode, bare(fail_line_of(proc.stdout + proc.stderr)))
    return readings


def python_export_switch_front_readings():
    proc = run_mmdm("-b", "--python", write_script("switch-front-export.py", switch_front_script_body("export")))
    readings = switch_front_readings(proc.stdout)
    if len(readings) != len(SWITCH_FRONT_TEXTS):
        raise AssertionError("the script entry answered %d of %d call(s) (rc=%d): %s"
                             % (len(readings), len(SWITCH_FRONT_TEXTS), proc.returncode,
                                fold(proc.stdout + proc.stderr)))
    return readings


def port_switch_front_readings(port):
    readings = {}
    for text in SWITCH_FRONT_TEXTS:
        answer = port.ask_json({"op": "run_operator", "operator": SWITCH_FRONT_OPERATOR,
                                "params": switch_front_params("port-" + text, text), "context": "execute"})
        readings[text] = (int(answer.get("exit_code", -1)), bare(str(answer.get("refusal") or "")))
    return readings


def switch_front_problems(readings, param, type_name):
    problems = []
    labels = sorted(readings)
    if len(labels) < 4:
        problems.append("only %d front end(s) were read => 'one conclusion at four front ends' judges nothing"
                        % len(labels))
        return problems
    for text in SWITCH_FRONT_TEXTS:
        rows = dict((label, readings[label].get(text)) for label in labels)
        unread = sorted(label for label, row in rows.items() if row is None)
        if unread:
            problems.append("%r was not read at %s" % (text, unread))
            continue
        codes = sorted(set(row[0] for row in rows.values()))
        if len(codes) != 1:
            problems.append("the four front ends give different codes for %r: %r"
                            % (text, dict((label, rows[label][0]) for label in labels)))
        sentences = sorted(set(row[1] for row in rows.values()))
        if len(sentences) != 1:
            problems.append("the four front ends give different sentences for %r: %r"
                            % (text, dict((label, fold(rows[label][1], 160)) for label in labels)))
        code, sentence = rows[labels[0]]
        if SWITCH_FRONT_EXPECTATIONS[text] == "taken":
            if code != 0 or sentence:
                problems.append("--%s %r is one of the spellings this type takes, so every front end has to take"
                                " it and the run has to reach its end (code 0, no refusal at all); they answered"
                                " %r with %r" % (param, text, code, fold(sentence, 200) or "<no sentence>"))
            continue
        if code != REFUSED_CODE:
            problems.append("--%s %r is not one of the spellings this type takes: every front end has to refuse"
                            " it with %d, and they answered %r (%s)"
                            % (param, text, REFUSED_CODE, code, fold(sentence, 200) or "<no sentence>"))
            continue
        for needle in ("--" + param, type_name):
            if needle not in sentence:
                problems.append("refusing --%s %r does not name %r (%r)"
                                % (param, text, needle, fold(sentence, 200) or "<no sentence>"))
    return problems


def switch_gate_problems(readings, type_name):
    problems = []
    if not readings:
        problems.append("no parameter is declared as a switch => this criterion judges nothing")
    for operator, param in sorted(readings):
        table = readings[(operator, param)]
        unread = [text for text in SWITCH_SPELLINGS + SWITCH_OTHER_TEXTS if text not in table]
        if unread:
            problems.append("%s --%s: %d text(s) were not read at all (%r)"
                            % (operator, param, len(unread), unread[:4]))
        for text in SWITCH_SPELLINGS:
            verdict, code, sentence = table.get(text, ("<not read>", "<none>", ""))
            if verdict != "taken":
                problems.append("%s --%s: %r is one of the spellings this type takes, and the gate answered"
                                " %s/%s (%s)" % (operator, param, text, verdict, code,
                                                 fold(sentence, 160) or "<no sentence>"))
        for text in SWITCH_OTHER_TEXTS:
            verdict, code, sentence = table.get(text, ("<not read>", "<none>", ""))
            if verdict != "refused":
                problems.append("%s --%s: %r is not one of the spellings this type takes, and the gate answered"
                                " %s/%s instead of refusing it with %d (%s)"
                                % (operator, param, text, verdict, code, REFUSED_CODE,
                                   fold(sentence, 160) or "<no sentence>"))
                continue
            if code != str(REFUSED_CODE):
                problems.append("%s --%s: refusing %r carries exit_code=%r (a refusal means nothing was done: %d)"
                                % (operator, param, text, code, REFUSED_CODE))
            if ("--" + param) not in sentence:
                problems.append("%s --%s: refusing %r does not name the parameter (%r)"
                                % (operator, param, text, fold(sentence, 200)))
            if type_name not in sentence:
                problems.append("%s --%s: refusing %r does not name the type %r (%r)"
                                % (operator, param, text, type_name, fold(sentence, 200)))
            absent = [spelling for spelling in SWITCH_SPELLINGS if spelling not in sentence]
            if absent:
                problems.append("%s --%s: refusing %r does not report every spelling of this type: it never"
                                " reports %r (%r)" % (operator, param, text, absent, fold(sentence, 200)))
    return problems


class TheFourFrontEndsAgreeOnOneIllShapedValueTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.declared = declared_params(api_payload())
        cls.type_name = cls.declared[(CASE_OPERATOR, CASE_PARAM)][0]
        cls.switch_type_name = cls.declared.get((SWITCH_FRONT_OPERATOR, SWITCH_FRONT_PARAM),
                                                ("<not declared>",))[0]
        cls.cli = cli_reading()
        cls.python_export = python_export_reading()
        cls.window_proc = window_script_probe()
        cls.window_script = window_script_reading(cls.window_proc)
        cls.window_switch = switch_front_readings(cls.window_proc.stdout)
        cls.port = Port(label="t132-typed-params", env={})
        opened = run_script_in(cls.port,
                               "mmdm.invoke_operator('open_model', path=%r)\n"
                               "mmdm.invoke_operator('open_motion', path=%r)\n"
                               % (os.path.join(FIXTURES, "chain-pinned.pmx"),
                                  os.path.join(FIXTURES, "chain-pinned.vmd")))
        cls.session_opened = opened.get("exit_code") == 0
        cls.before = {"state": session_state(cls.port), "digest": edit_digest(cls.port)}
        cls.port_execute = port_reading(cls.port, "execute")
        cls.port_invoke = port_reading(cls.port, "invoke")
        cls.window_invoke = run_in_script(
            cls.port, "mmdm.invoke_operator(%r%s)"
            % (CASE_OPERATOR, "".join(", %s=%r" % (key, value)
                                      for key, value in sorted(CASE_PARAMS.items()))))
        cls.after = {"state": session_state(cls.port), "digest": edit_digest(cls.port)}
        readings = {"cli": cls.cli, "python-export": cls.python_export,
                    "window-script": cls.window_script, "port": cls.port_execute[:2]}
        print("[T132] one ill-shaped value (%s --%s %r) at four front ends: %r"
              % (CASE_OPERATOR, CASE_PARAM, CASE_PARAMS[CASE_PARAM],
                 dict((label, (code, fold(sentence, 160))) for label, (code, sentence)
                      in sorted(readings.items()))))
        cls.switch_readings = {"cli": cli_switch_front_readings(),
                               "python-export": python_export_switch_front_readings(),
                               "window-script": cls.window_switch,
                               "port": port_switch_front_readings(cls.port)}
        print("[T132] one switch value (%s --%s) x %r at four front ends: %r"
              % (SWITCH_FRONT_OPERATOR, SWITCH_FRONT_PARAM, list(SWITCH_FRONT_TEXTS),
                 dict((label, dict((text, (code, fold(sentence, 60)))
                                   for text, (code, sentence) in sorted(rows.items())))
                      for label, rows in sorted(cls.switch_readings.items()))))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_four_readings_are_four_front_ends(self):
        self.assertEqual(self.cli[0], REFUSED_CODE, fold(str(self.cli), 300))
        self.assertEqual(self.window_script[0], REFUSED_CODE, fold(str(self.window_script), 300))
        self.assertEqual(self.python_export[0], REFUSED_CODE, fold(str(self.python_export), 300))
        self.assertTrue(self.port_execute[2], "the port gave no answer envelope")
        self.assertTrue(self.session_opened,
                        "'nothing was done' has to be read on a session that is really there")

    def test_the_four_front_ends_give_one_conclusion(self):
        readings = {"cli": self.cli, "python-export": self.python_export,
                    "window-script": self.window_script, "port": self.port_execute[:2]}
        problems = same_conclusion_problems(readings, CASE_PARAM, self.type_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_type_is_asked_before_the_execution_path_is_picked(self):
        execute = self.port_execute[:2]
        invoke = self.port_invoke[:2]
        self.assertEqual(execute, invoke,
                         "the same value is answered differently on the two execution paths (the type has"
                         " to be asked before the path is picked): %r vs %r" % (execute, invoke))
        self.assertEqual(self.window_invoke[0], INVALID_PARAMS_CLASS, fold(str(self.window_invoke), 300))
        self.assertEqual(self.window_invoke[1], str(REFUSED_CODE), fold(str(self.window_invoke), 300))
        self.assertEqual(self.window_invoke[2], invoke[1],
                         "the window's script entry answered %r and the port answered %r"
                         % (self.window_invoke[2], invoke[1]))

    def test_a_refused_value_did_nothing(self):
        # dirty 那一格会被端口在调用前开的事务推高（一条请求 = 一步撤销），判编辑数据有没有动要看内容摘要
        ignored = ("dirty",)
        problems = []
        cells = sorted(key for key in set(self.before["state"]) | set(self.after["state"])
                       if key not in ignored)
        if any(self.before["state"].get(key) != self.after["state"].get(key) for key in cells):
            differing = sorted(key for key in cells
                               if self.before["state"].get(key) != self.after["state"].get(key))
            problems.append("the refused runs moved the session state (cells that differ: %r)" % differing)
        if self.before["digest"] != self.after["digest"]:
            problems.append("the refused runs changed the edit data (%r -> %r)"
                            % (self.before["digest"], self.after["digest"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_switch_family_reads_a_parameter_the_declaration_calls_a_switch(self):
        self.assertEqual(self.switch_type_name, "switch",
                         "%s --%s is declared %r: this family only judges a parameter the declaration"
                         " calls a switch" % (SWITCH_FRONT_OPERATOR, SWITCH_FRONT_PARAM,
                                              self.switch_type_name))

    def test_a_switch_value_gets_one_conclusion_at_the_four_front_ends(self):
        problems = switch_front_problems(self.switch_readings, SWITCH_FRONT_PARAM, self.switch_type_name)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_letting_the_implementation_judge_the_spelling_turns_it_red(self):
        self.assertEqual(switch_front_problems(self.switch_readings, SWITCH_FRONT_PARAM, self.switch_type_name),
                         [], "the positive control is not green => this counter-evidence proves nothing")
        for text in SWITCH_FRONT_TAKEN:
            broken = dict((label, dict(rows)) for label, rows in self.switch_readings.items())
            label = sorted(broken)[0]
            broken[label][text] = (1, "--%s must be 'on' or 'off', got '%s'" % (SWITCH_FRONT_PARAM, text))
            problems = switch_front_problems(broken, SWITCH_FRONT_PARAM, self.switch_type_name)
            self.assertTrue(problems, "%r read the way this ticket deletes stayed green" % text)
            self.assertIn("--" + SWITCH_FRONT_PARAM, " ".join(problems))
            self.assertIn(text, " ".join(problems))

    def test_one_front_end_answering_with_a_conversion_turns_it_red(self):
        readings = {"cli": self.cli, "python-export": self.python_export,
                    "window-script": self.window_script, "port": self.port_execute[:2]}
        self.assertEqual(same_conclusion_problems(readings, CASE_PARAM, self.type_name), [],
                         "the positive control is not green => this counter-evidence proves nothing")
        quiet = dict((label, (0, "--%s taken as written" % CASE_PARAM)) for label in readings)
        problems = same_conclusion_problems(quiet, CASE_PARAM, self.type_name)
        self.assertTrue(problems, "front ends that accepted the value silently stayed green")
        self.assertIn("cli", " ".join(problems))
        self.assertIn(str(REFUSED_CODE), " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
