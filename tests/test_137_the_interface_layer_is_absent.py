#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                        # noqa: E402
import test_128_two_python_exports as two_exports      # noqa: E402
import test_135_the_windowless_host_edits as windowless  # noqa: E402
from api_json_support import operator_face  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
TMP = tmp_root.tmp_dir("t137-absent-interface-layer")

ABSENT_LAYER_MARK = two_exports.LAYER_MARK
FACT_CARRIERS = {
    "src/operators/registry.cpp":
        "算子层那一句具名理由的**唯一**实现：这句话就是从这里出去的（名字由调用方给）",
    "src/gui/python_ui_module.cpp":
        "界面层那个 Python 出口自己的模块文档：它说的是这个前端没有窗口那一层时 import 会怎样"
        "（散文，不是拒绝句，也不进任何答案）",
}
FACT_SITES = {
    "src/cli/embedded_python_module.cpp": "界面层那个 Python 出口（import 期那一次）",
    "src/session/app_session.cpp": "用法文本（Help -> Usage 那条读数）",
    "src/session/app_session_load.cpp": "问人一个路径（对话框那一半）",
    "src/session/app_session_view.cpp": "上传账本（Viewport::uploads()）",
    "src/control/host_session_access.cpp":
        "宿主那一份会话访问里界面层那两条问法（问一句 / 要一个路径）的回落：没有视图时各报自己的名字",
}
ONE_SOURCE = "missing_interface_layer_reason("
THE_WINDOWS_OWN_NAMES = windowless.THE_WINDOWS_OWN_NAMES
UNKNOWN_OPERATOR_MARK = windowless.UNKNOWN_OPERATOR_MARK
REFUSED_CODE = 2
FAIL_MARK = "[FAIL] "
HOST_IMPORT_PROBE = ("print('BEFORE')\n"
                     "import mmdm_gui\n"
                     "print('AFTER')\n")
IMPORT_STOPPED_CODE = 1


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def source_files():
    found = []
    for base, _dirs, names in os.walk(os.path.join(ROOT, "src")):
        for name in names:
            if name.endswith((".cpp", ".h")):
                found.append(os.path.relpath(os.path.join(base, name), ROOT).replace("\\", "/"))
    return sorted(found)


def source_texts():
    return dict((rel, read(os.path.join(ROOT, rel.replace("/", os.sep)))) for rel in source_files())


def fold(text, limit=700):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def bare(line):
    text = (line or "").strip()
    return text[len(FAIL_MARK):] if text.startswith(FAIL_MARK) else text


def as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def write_file(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)




def carries_the_fact(text):
    return ABSENT_LAYER_MARK in (text or "")


def carrier_problems(carriers, texts):
    problems = []
    if not carriers:
        problems.append("no carrier is declared at all => this criterion judges nothing")
    for rel in sorted(carriers):
        if not str(carriers[rel] or "").strip():
            problems.append("%s: the reason is empty (every carrier of that sentence has to say why it"
                            " may carry it)" % rel)
        if rel not in texts:
            problems.append("%s: the declared carrier is not one of the files that were read" % rel)
        elif not carries_the_fact(texts[rel]):
            problems.append("%s: the declared carrier does not carry %r any more"
                            % (rel, ABSENT_LAYER_MARK))
    for rel in sorted(texts):
        if carries_the_fact(texts[rel]) and rel not in carriers:
            problems.append("%s: it carries %r and it is no declared carrier of that sentence (that"
                            " sentence has one source: the one in %s)"
                            % (rel, ABSENT_LAYER_MARK, sorted(FACT_CARRIERS)[0]))
    return problems


def site_problems(sites, texts):
    problems = []
    if len(sites) < 4:
        problems.append("only %d fallback(s) are declared => 'every fallback borrows it' judges nothing"
                        % len(sites))
    for rel in sorted(sites):
        text = texts.get(rel)
        if text is None:
            problems.append("%s: the declared fallback is not one of the files that were read" % rel)
            continue
        calls = text.count(ONE_SOURCE)
        if calls != 1:
            problems.append("%s (%s): it asks that one place %s%d time(s); every fallback asks it exactly"
                            " once" % (rel, sites[rel], ONE_SOURCE, calls))
        if carries_the_fact(text):
            problems.append("%s (%s): it carries %r itself, so that sentence has a second source"
                            % (rel, sites[rel], ABSENT_LAYER_MARK))
    return problems




def absent_exit_problems(returncode, stdout, stderr):
    return two_exports.import_refusal_problems(returncode, stdout, stderr)


def host_exit_problems(answer):
    problems = []
    if answer.get("refused"):
        problems.append("the whole request was refused on a host with no interface layer (exit_code=%r):"
                        " the refusal has to land on that one capability, not on the request: %s"
                        % (answer.get("exit_code"), fold(answer.get("refusal") or answer.get("text"))))
    code = as_int(answer.get("exit_code"), -1)
    if code != IMPORT_STOPPED_CODE:
        problems.append("a script whose import of the interface layer's exit failed answered exit_code=%r"
                        " (ran, judged no: %d): %s"
                        % (answer.get("exit_code"), IMPORT_STOPPED_CODE, fold(answer.get("text"))))
    text = answer.get("text") or ""
    if "BEFORE" not in text:
        problems.append("the script's first line did not run, so 'the import failed' cannot be told apart"
                        " from 'nothing ran': %s" % fold(text))
    if "AFTER" in text:
        problems.append("the line after that import ran: the failure is not at import time: %s" % fold(text))
    sentence = (text or "") + "\n" + (answer.get("traceback") or "")
    if two_exports.NOT_FOUND_MARK in sentence:
        problems.append("that failure says %r, which is the interpreter's own 'no such name' sentence: it"
                        " cannot tell a misspelled name from 'this version has no such layer': %s"
                        % (two_exports.NOT_FOUND_MARK, fold(sentence)))
    if "mmdm_gui" not in sentence:
        problems.append("that failure does not name the module that is not here: %s" % fold(sentence))
    if ABSENT_LAYER_MARK not in sentence:
        problems.append("that failure does not say which layer this front end has not got (the named fact"
                        " %r): %s" % (ABSENT_LAYER_MARK, fold(sentence)))
    return problems


def nothing_done_problems(before, after):
    problems = []
    if not before:
        problems.append("the session state was empty => 'nothing was done' judges nothing")
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            problems.append("a refusal moved the session's %r: %r -> %r"
                            % (key, before.get(key), after.get(key)))
    return problems


def path_taking_problems(with_path, without_path, after, required_param):
    problems = []
    if as_int(with_path.get("exit_code"), -1) != 0 or not with_path.get("ok"):
        problems.append("the action that takes a path did not run with an explicit path (exit=%r ok=%r):"
                        " %s" % (with_path.get("exit_code"), with_path.get("ok"),
                                 fold(with_path.get("refusal") or with_path.get("text") or "<nothing>")))
    if as_int(after.get("bones"), 0) < 1:
        problems.append("after that action the session still holds no model (bones=%r): 'the action really"
                        " ran' judges nothing" % after.get("bones"))
    code = as_int(without_path.get("exit_code"), -1)
    if code != REFUSED_CODE:
        problems.append("the same action without a path answered exit_code=%r (a refusal means nothing was"
                        " done: %d): %s"
                        % (without_path.get("exit_code"), REFUSED_CODE,
                           fold(without_path.get("refusal") or without_path.get("text") or "<nothing>")))
    sentence = without_path.get("refusal") or without_path.get("text") or ""
    if required_param and required_param not in sentence:
        problems.append("that refusal does not name the parameter this row declares as required (%r): %s"
                        % (required_param, fold(sentence)))
    return problems



CAPABILITY_PROBE = ("import mmdm\n"
                    "CASES = %r\n"
                    "for _name, _params in CASES:\n"
                    "    try:\n"
                    "        mmdm.invoke_operator(_name, **_params)\n"
                    "        print('RAN', _name, ':: 0 ::')\n"
                    "    except BaseException as exc:\n"
                    "        print('SAID', _name, '::', getattr(exc, 'exit_code', '<none>'), '::',"
                    " str(exc))\n")


def table_rows():
    return windowless.parse_rows()


def wanted_names():
    return sorted(THE_WINDOWS_OWN_NAMES)


def required_params_of(rows, name):
    if not any(item["name"] == name and item["face"] for item in rows):
        return []
    entry = operator_face().get(name)
    if entry is None:
        return []
    return [str(param.get("name", "")) for param in entry.get("params") or [] if param.get("required")]


class TheFrontEndWithNoInterfaceLayerReadings(object):

    cache = None

    @classmethod
    def readings(cls):
        if cls.cache is not None:
            return cls.cache
        os.makedirs(TMP, exist_ok=True)
        rows = table_rows()
        wants = wanted_names()
        if not wants:
            raise AssertionError("this criterion names no operator of the interface layer => it would"
                                 " spin on nothing")
        imported = run_mmdm("-b", "--python", write_file("import_probe.py",
                                                        "print('BEFORE')\n"
                                                        "import mmdm_gui\n"
                                                        "print('AFTER')\n"))
        probe = write_file("capability_probe.py",
                           CAPABILITY_PROBE % [[name, windowless.params_for(name)] for name in wants])
        cli = run_mmdm("-b", "--python", probe)
        cli_rows = {}
        for line in (cli.stdout or "").splitlines():
            parts = line.split(" :: ", 2)
            if len(parts) != 3 or not parts[0].startswith(("RAN ", "SAID ")):
                continue
            verdict, name = parts[0].split(" ", 1)
            cli_rows[name] = (0 if verdict == "RAN" else as_int(parts[1], -1), bare(parts[2]))
        host = windowless.WindowlessHost("t137-absent-interface-layer").start()
        try:
            control = host.action("state")
            before = windowless.state_of(control)
            refused = dict((name, host.action(name, windowless.params_for(name))) for name in wants)
            after = windowless.state_of(host.action("state"))
            script = host.ask({"op": "run_script", "script": HOST_IMPORT_PROBE})
            script_after = windowless.state_of(host.action("state"))
            with_path = host.action("open_model", {"path": MODEL})
            model_state = windowless.state_of(host.action("state"))
            without_path = host.action("open_model", {})
        finally:
            host.stop()
        cls.cache = {
            "rows": rows,
            "wanted_names": wants,
            "import": imported,
            "cli_rows": cli_rows,
            "control": control,
            "before": before,
            "refused": refused,
            "after": after,
            "run_script": script,
            "script_after": script_after,
            "with_path": with_path,
            "model_state": model_state,
            "without_path": without_path,
            "texts": source_texts(),
        }
        return cls.cache


class ThisFrontEndHasNoInterfaceLayerAtItsExitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        proc = cls.data["import"]
        print("[T137] import mmdm_gui on the command line front end: rc=%s :: %s"
              % (proc.returncode, fold(proc.stderr)))

    def test_the_import_fails_by_name_right_away_and_nothing_after_it_ran(self):
        proc = self.data["import"]
        problems = absent_exit_problems(proc.returncode, proc.stdout, proc.stderr)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(proc.returncode, 0, fold(proc.stdout + proc.stderr))

    def test_the_same_sentence_is_read_at_import_time_on_the_host_with_no_interface_layer(self):
        problems = host_exit_problems(self.data["run_script"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_import_failure_did_nothing(self):
        problems = nothing_done_problems(self.data["after"], self.data["script_after"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_control_arm_runs_where_the_row_only_needs_the_session(self):
        self.assertEqual(as_int(self.data["control"].get("exit_code"), -1), 0,
                         "the state row was refused on the host with no interface layer: %s"
                         % fold(self.data["control"].get("refusal") or ""))

    def test_the_interpreter_sentence_and_a_toothless_refusal_turn_it_red_and_name_it(self):
        problems = absent_exit_problems(1, "BEFORE\n", "ImportError: No module named 'mmdm_gui'\n")
        self.assertTrue(problems, "the interpreter's own no-such-name sentence passed for the named refusal")
        self.assertIn(two_exports.NOT_FOUND_MARK, "\n".join(problems))
        real = host_exit_problems(self.data["run_script"])
        self.assertEqual(real, [], "the control arm is red to begin with: %s" % real)
        interpreter_sentence = host_exit_problems(dict(self.data["run_script"],
                                                       traceback="ImportError: No module named 'mmdm_gui'\n"))
        self.assertTrue(interpreter_sentence, "the interpreter's own no-such-name sentence passed on the"
                                             " host face too")
        self.assertIn(two_exports.NOT_FOUND_MARK, "\n".join(interpreter_sentence))
        whole_request = host_exit_problems(dict(self.data["run_script"], refused=True, exit_code=2,
                                                refusal="control_port: refusing: op 'run_script' needs the"
                                                        " session access a script is bound to"))
        self.assertTrue(whole_request, "a whole-request refusal (the shape this ticket takes away) stayed"
                                      " green")
        self.assertIn("the whole request was refused", "\n".join(whole_request))
        ran_on = host_exit_problems(dict(self.data["run_script"], text="BEFORE\nAFTER\n"))
        self.assertTrue(ran_on, "a reading where the line after the import ran stayed green")
        self.assertIn("AFTER", "\n".join(ran_on))


class TheSentenceHasOneSourceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.texts = cls.data["texts"]
        carriers = [rel for rel in sorted(cls.texts) if carries_the_fact(cls.texts[rel])]
        print("[T137] %d of %d file(s) in src/ carry %r: %s"
              % (len(carriers), len(cls.texts), ABSENT_LAYER_MARK, carriers))

    def test_only_the_declared_carriers_carry_that_sentence(self):
        problems = carrier_problems(FACT_CARRIERS, self.texts)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_fallback_asks_that_one_place(self):
        problems = site_problems(FACT_SITES, self.texts)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_scan_covered_the_tree(self):
        self.assertGreaterEqual(len(self.texts), 150,
                                "only %d source file(s) were read: the scan missed whole directories"
                                % len(self.texts))
        for rel in sorted(FACT_SITES) + sorted(FACT_CARRIERS):
            self.assertIn(rel, self.texts, "%s was not in the scanned list" % rel)

    def test_a_second_copy_of_that_sentence_turns_it_red_and_names_the_file(self):
        victim = "src/session/app_session.h"
        texts = dict(self.texts)
        self.assertFalse(carries_the_fact(texts[victim]), "the victim already carries the sentence")
        texts[victim] = texts[victim] + "\n// " + ABSENT_LAYER_MARK + "\n"
        problems = carrier_problems(FACT_CARRIERS, texts)
        self.assertTrue(problems, "a second copy of that sentence stayed green")
        self.assertIn(victim, "\n".join(problems))
        self.assertNotIn(victim, FACT_CARRIERS)

    def test_a_fallback_that_stops_borrowing_it_turns_it_red_and_names_it(self):
        victim = sorted(FACT_SITES)[0]
        texts = dict(self.texts)
        patched = texts[victim].replace(ONE_SOURCE, "a_local_sentence(", 1)
        texts[victim] = patched + "\n// " + ABSENT_LAYER_MARK + "\n"
        self.assertNotEqual(texts[victim], self.texts[victim], "the counter-proof changed nothing")
        problems = site_problems(FACT_SITES, texts)
        self.assertTrue(problems, "a fallback that writes that sentence itself stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_an_empty_reason_turns_the_carrier_table_red_and_names_it(self):
        carriers = dict(FACT_CARRIERS)
        victim = sorted(carriers)[0]
        carriers[victim] = "   "
        problems = carrier_problems(carriers, self.texts)
        self.assertTrue(problems, "a carrier with an empty reason stayed green")
        self.assertIn(victim, "\n".join(problems))


def absence_problems(readings, rows):
    problems = []
    labels = sorted(set(label for row in readings for label in readings[row]))
    if len(labels) < 2:
        problems.append("only %d front end(s) were read => 'one code and one sentence everywhere' judges"
                        " nothing" % len(labels))
        return problems
    if not rows:
        problems.append("no name was read at all => this criterion judges nothing")
        return problems
    for row in sorted(rows):
        table = readings.get(row)
        if not table:
            problems.append("%s: this name was not read on any front end" % row)
            continue
        missing = [label for label in labels if label not in table]
        if missing:
            problems.append("%s: not read at %s" % (row, missing))
            continue
        codes = sorted(set(code for code, _sentence in table.values()))
        if codes != [REFUSED_CODE]:
            problems.append("%s: a name this version does not have is a refusal (exit code %d) on every"
                            " front end, and these answered %r"
                            % (row, REFUSED_CODE, dict((label, table[label][0])
                                                       for label in sorted(table))))
        sentences = sorted(set(sentence for _code, sentence in table.values()))
        if len(sentences) != 1:
            problems.append("%s: the front ends give different sentences: %r"
                            % (row, dict((label, fold(table[label][1], 200)) for label in sorted(table))))
            continue
        sentence = sentences[0]
        if not sentence:
            problems.append("%s: refused without one sentence naming it" % row)
            continue
        if UNKNOWN_OPERATOR_MARK not in sentence:
            problems.append("%s: that sentence does not say this version has no such operator: %r"
                            % (row, fold(sentence, 200)))
        if row not in sentence:
            problems.append("%s: that sentence does not name the entry the caller asked for: %r"
                            % (row, fold(sentence, 200)))
        if windowless.MISSING_WINDOW_MARK in sentence:
            problems.append("%s: that sentence says the window is missing, which is what a front end that"
                            " HAS the interface layer says: %r" % (row, fold(sentence, 200)))
    return problems


class TheSameRequestOnEveryFrontEndTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.rows = cls.data["wanted_names"]
        cls.readings = {}
        for row in cls.rows:
            cls.readings[row] = {
                "command-line-script": cls.data["cli_rows"].get(row, (-1, "<not read>")),
                "host-with-no-interface-layer": (
                    as_int(cls.data["refused"][row].get("exit_code"), -1),
                    cls.data["refused"][row].get("refusal") or ""),
            }
        print("[T137] %r at two front ends: %r"
              % (cls.rows, dict((row, dict((label, (code, fold(sentence, 120)))
                                           for label, (code, sentence) in sorted(table.items())))
                                for row, table in sorted(cls.readings.items()))))

    def test_the_names_this_criterion_asks_about_are_named_at_all(self):
        self.assertTrue(self.rows, "this criterion names no operator of the interface layer => it spins"
                                   " on nothing")
        others = [row["name"] for row in self.data["rows"]
                  if row["name"] not in THE_WINDOWS_OWN_NAMES]
        self.assertTrue(others, "the session declaration table came back empty => the two faces below"
                                " would judge nothing")

    def test_the_two_front_ends_give_one_code_and_one_sentence(self):
        problems = absence_problems(self.readings, self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refusals_did_nothing_to_the_session(self):
        problems = nothing_done_problems(self.data["before"], self.data["after"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_front_end_with_another_sentence_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["command-line-script"] = (broken[row]["command-line-script"][0],
                                              broken[row]["command-line-script"][1]
                                              + " (and this one words it differently)")
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "two different sentences on two front ends stayed green")
        self.assertIn(row, "\n".join(problems))

    def test_a_sentence_from_the_other_band_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        sentence = "%s: refusing: this entry needs a window to run in and this call carries no" \
                   " interactive context at all (ctx == nullptr), so nothing was done" % row
        broken[row]["host-with-no-interface-layer"] = (REFUSED_CODE, sentence)
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "the 'the window is missing' sentence passed for 'this version has no"
                                  " such operator'")
        self.assertIn(row, "\n".join(problems))

    def test_one_front_end_with_another_code_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["host-with-no-interface-layer"] = (1, broken[row]["host-with-no-interface-layer"][1])
        problems = absence_problems(broken, self.rows)
        self.assertTrue(problems, "two different codes on two front ends stayed green")
        self.assertIn(row, "\n".join(problems))

    def test_a_name_that_started_working_turns_it_red_and_names_it(self):
        broken = dict((row, dict(table)) for row, table in self.readings.items())
        row = sorted(broken)[0]
        broken[row]["host-with-no-interface-layer"] = (0, "")
        problems = absence_problems(broken, [row])
        self.assertTrue(problems, "a name that stopped being absent stayed green")
        self.assertIn(row, "\n".join(problems))


class ThePathTakingActionTakesItsOwnPathTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = TheFrontEndWithNoInterfaceLayerReadings.readings()
        cls.row = "open_model"
        cls.required = required_params_of(cls.data["rows"], cls.row)
        print("[T137] %s declares %r as required; with a path: exit=%s bones=%s"
              % (cls.row, cls.required, cls.data["with_path"].get("exit_code"),
                 cls.data["model_state"].get("bones")))

    def test_the_declaration_names_the_path_it_takes(self):
        self.assertEqual(self.required, ["path"],
                         "%s does not declare exactly one required parameter named 'path': %r"
                         % (self.row, self.required))

    def test_it_runs_with_an_explicit_path_and_refuses_without_one(self):
        wanted = "--" + self.required[0] if self.required else ""
        problems = path_taking_problems(self.data["with_path"], self.data["without_path"],
                                        self.data["model_state"], wanted)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_refusal_that_swallowed_the_path_turns_it_red_and_names_it(self):
        problems = path_taking_problems(dict(self.data["with_path"], exit_code=0, ok=True),
                                        dict(self.data["without_path"], exit_code=0, refused=False,
                                             refusal=""), self.data["model_state"], "--path")
        self.assertTrue(problems, "'the action ran without a path' stayed green")
        self.assertIn("--path", "\n".join(problems))

    def test_a_session_with_no_model_turns_the_control_arm_red(self):
        problems = path_taking_problems(self.data["with_path"], self.data["without_path"], {}, "--path")
        self.assertTrue(problems, "a session that holds no model stayed green on the control arm")
        self.assertIn("bones", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
