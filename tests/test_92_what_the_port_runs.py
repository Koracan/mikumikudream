#!/usr/bin/env python3

# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    BONE,
    EXECUTOR_BINDING,
    EXECUTOR_CALL,
    EXECUTOR_TYPE,
    MODEL,
    MOTION,
    OPEN_THE_FIXTURE,
    WIDGET_OP,
    Port,
    fold,
    operator_declarations,
    run_cli,
    setUpModule,              # noqa: F401
    sha256_file,
)




class TheOperatorAgreesWithTheCommandLineTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="operator")
        cls.product = os.path.join(cls.port.data, "product.vmd")
        cls.params = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                      "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        cls.cli = run_cli("motion_set_key",
                          *sum([["--" + k, v] for k, v in cls.params.items()], []))
        cls.cli_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None
        if os.path.isfile(cls.product):
            os.remove(cls.product)
        cls.response = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                          "params": cls.params})
        cls.port_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cli_lines(self):
        return [line for line in (self.cli.stdout or "").splitlines() if line.strip()]

    def port_lines(self):
        return [line for line in (self.response["text"] or "").splitlines() if line.strip()]

    def test_both_front_ends_ran_and_judged_the_same_thing(self):
        self.assertEqual(self.cli.returncode, 0, "the command line side did not run: %s" % fold(self.cli.stdout))
        self.assertEqual(self.response["exit_code"], 0,
                         "the exit code the port side gave is not the judged-yes one: %s" % self.response["refusal"])
        self.assertFalse(self.response["refused"], "the port side refused this one: %s"
                         % self.response["refusal"])

    def test_the_verdict_lines_are_word_for_word_the_same(self):
        self.assertTrue(self.cli_lines(), "the command line side printed not a single character: %s" % self.cli.stdout)
        self.assertEqual(self.cli_lines(), self.port_lines(),
                         "the two front ends do not give the verbatim identical verdict for the same argument combination")

    def test_the_product_bytes_are_the_same_bytes(self):
        self.assertIsNotNone(self.cli_bytes, "the command line side produced no product: %s" % fold(self.cli.stdout))
        self.assertIsNotNone(self.port_bytes, "the port side produced no product: %s"
                             % fold(self.response["text"]))
        self.assertEqual(self.cli_bytes, self.port_bytes,
                         "the two front ends produce different bytes for the same argument combination")

    def test_one_flipped_byte_in_the_product_is_red_and_names_the_hash(self):
        other = self.cli_bytes[:-1] + ("0" if self.cli_bytes[-1] != "0" else "1")
        problems = [] if other == self.cli_bytes else ["the product bytes differ: %s vs %s"
                                                        % (self.cli_bytes, other)]
        self.assertTrue(problems, "after swapping one byte the byte-for-byte criterion is still green => it spins on nothing")
        self.assertIn(self.cli_bytes, problems[0])




class TheScriptRunsInlineAndByPathTest(unittest.TestCase):

    CODE = "import mmdm\nmmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('state')['data']" % MODEL

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="script")
        cls.path = os.path.join(cls.port.data, "open-the-model.py")
        with open(cls.path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(cls.CODE)
        cls.inline = cls.port.ask_json({"op": "run_script", "script": cls.CODE})
        cls.by_path = cls.port.ask_json({"op": "run_script", "script_path": cls.path})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def judged_fields(self):
        return ("op", "exit_code", "refused", "refusal", "traceback", "text")

    def test_the_inline_form_really_opened_the_session(self):
        self.assertEqual(self.inline["exit_code"], 0,
                         "the inline-code run is not the judged-yes one: %s" % self.inline["refusal"])
        self.assertTrue(self.inline["state"]["has_model"],
                        "the inline code did not really open the session (did it run a different path?): %s"
                        % fold(self.inline["state"].get("model_path", "")))

    def test_both_forms_agree_field_by_field(self):
        for field in self.judged_fields():
            with self.subTest(field=field):
                self.assertEqual(self.inline[field], self.by_path[field],
                                 "the inline path and the file path do not give the same answer on %r" % field)

    def test_both_forms_left_the_same_session_state(self):
        for field in ("has_model", "model_path", "frame", "bones"):
            with self.subTest(field=field):
                self.assertEqual(self.inline["state"][field], self.by_path["state"][field],
                                 "the session readings after the two paths differ on %r" % field)

    def test_a_response_from_a_third_route_is_red(self):
        other = dict(self.by_path)
        other["exit_code"] = 1
        problems = [field for field in self.judged_fields()
                    if self.inline[field] != other[field]]
        self.assertTrue(problems, "two different responses were judged identical => it spins on nothing")
        self.assertIn("exit_code", problems)

    def test_a_script_path_that_does_not_exist_is_refused_by_name(self):
        response = self.port.ask_json({"op": "run_script",
                                       "script_path": os.path.join(self.port.data, "no-such.py")})
        self.assertTrue(response["refused"], "a script path that cannot be read is not a refusal: %s" % response["text"])
        self.assertEqual(response["exit_code"], 2, "the refusal must go through the one exit code map: %s"
                         % response["refusal"])
        self.assertIn("no-such.py", response["refusal"],
                      "the refusal does not name what was missing: %s" % response["refusal"])

    def test_the_port_captures_what_the_script_prints_and_restores_the_standard_output(self):
        marker = os.path.join(self.port.data, "stdout-restored.txt")
        if os.path.isfile(marker):
            os.remove(marker)
        code = ("import sys, io\n"
                "before, out = repr(sys.stdout), io.open(%r, %r, encoding=%r)\n"
                "print(%r)\n"
                "out.write(str(repr(sys.stdout) == before) + chr(10))\n"
                "out.write(str(repr(type(sys.__stdout__).__name__).find(%r) < 0) + chr(10))\n"
                "out.close()\n" % (marker, "w", "utf-8", "the-port-reads-what-the-script-printed",
                                   "ScriptStdout"))
        printed = "the-port-reads-what-the-script-printed"
        response = self.port.ask_json({"op": "run_script", "script": code})
        self.assertEqual(response["exit_code"], 0,
                         "the port did not run that script: %s" % fold(response["refusal"] or response["text"]))
        self.assertIn(printed, response["text"],
                      "the port's text cell is empty of what the script printed: %r" % response["text"])
        self.assertIn(printed, "\n".join(self.port.lines),
                      "the bytes print() wrote did not reach the real standard output of this window: %s"
                      % fold("\n".join(self.port.lines)))
        self.assertTrue(os.path.isfile(marker), "the script never reached its own marker file")
        with open(marker, encoding="utf-8") as handle:
            restored = handle.read()
        self.assertIn("True", restored,
                      "the standard output was not put back after that execution: %s" % restored)

    def test_the_port_still_separates_a_crash_and_now_the_text_is_what_was_printed(self):
        printed = "printed-before-the-crash-on-the-port"
        response = self.port.ask_json({"op": "run_script",
                                       "script": "print(%r)\nraise ValueError(%r)\n"
                                                 % (printed, "boom")})
        self.assertEqual(response["exit_code"], 1,
                         "a script that raised of its own accord is a judged-no run: %s"
                         % fold(response["refusal"]))
        self.assertFalse(response["refused"], "the script crashed, it was not refused: %s"
                         % fold(response["refusal"]))
        self.assertIs(response["ok"], False,
                      "a judged-no run has to read ok=false (that cell means 'this verdict is yes'): %r"
                      % response["ok"])
        self.assertIn("ValueError", response["traceback"],
                      "the traceback cell does not carry the crash: %s" % fold(response["traceback"]))
        self.assertIn(printed, response["text"],
                      "the text cell lost what the script printed before it crashed: %r" % response["text"])
        self.assertNotIn("ValueError", response["text"],
                         "the traceback is in the text cell although that cell is what was PRINTED: %r"
                         % response["text"])




def edit_step_problems(load_state, edit_state):
    problems = []
    before = load_state.get("undo_depth")
    after = edit_state.get("undo_depth")
    if after != before + 1:
        problems.append("the undo depth did not move by one step after the edit (depth %s -> %s)"
                        % (before, after))
    if edit_state.get("undo_cursor") != after:
        problems.append("the undo cursor is not at the top after the edit (cursor %s, depth %s)"
                        % (edit_state.get("undo_cursor"), after))
    return problems


def edit_visibility_problems(before_bones, after_bones, before_project, after_project):
    problems = []
    if after_bones == before_bones:
        problems.append("the bones of the edited frame are byte for byte the ones from before the edit => the "
                        "session was not re-evaluated after the edit (the frame cache and the world are what an "
                        "edit invalidates)")
    if after_project == before_project:
        problems.append("the session's own bytes are unchanged => the edit never reached the session")
    return problems


class ThePortsInvokeEditLandsOnTheOneUndoStackTest(unittest.TestCase):
    """撤销栈只在 begin/end_gesture 之间收 delta；事务外的 delta 记成 dangling，在下一次 begin 时丢掉"""

    EDIT_OPERATOR = "motion_set_key"
    READ_ONLY_OPERATOR = "inspect"
    EDIT_BONE = "\u5168\u3066\u306e\u89aa"
    EDIT_FRAME = 0

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="invoke-undo")
        cls.declarations = operator_declarations()
        cls.load = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})
        cls.before_project = cls.project_bytes("before")
        cls.before_bones = cls.bones_bytes("before")
        cls.read_only = cls.port.ask_json(cls.read_only_request())
        cls.after_read_only = cls.port.ask_json({"op": WIDGET_OP})
        cls.undo_with_nothing_to_undo = cls.undo_and_state()
        cls.edit = cls.port.ask_json(cls.edit_request())
        cls.after_edit_project = cls.project_bytes("after-edit")
        cls.after_edit_bones = cls.bones_bytes("after-edit")
        cls.undo = cls.undo_and_state()
        cls.after_undo_project = cls.project_bytes("after-undo")
        cls.after_undo_bones = cls.bones_bytes("after-undo")
        cls.read_only_again = cls.port.ask_json(cls.read_only_request())
        cls.after_read_only_again = cls.port.ask_json({"op": WIDGET_OP})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    @classmethod
    def edit_request(cls, bone=None, frame=None):
        return {"op": "run_operator", "operator": cls.EDIT_OPERATOR, "context": "invoke",
                "params": {"bone": cls.EDIT_BONE if bone is None else bone,
                           "frame": str(cls.EDIT_FRAME if frame is None else frame),
                           "translation": "1,2,3"}}

    @classmethod
    def read_only_request(cls):
        return {"op": "run_operator", "operator": cls.READ_ONLY_OPERATOR, "context": "execute",
                "params": {"model": MODEL, "motion": MOTION}}

    @classmethod
    def undo_and_state(cls):
        return cls.port.ask_json({"op": "run_script",
                                  "script": "import mmdm\nmmdm.invoke_operator('undo')['data']\nmmdm.invoke_operator('state')['data']"})

    @classmethod
    def project_bytes(cls, tag):
        path = os.path.join(cls.port.data, "invoke-undo-%s.mmdm" % tag)
        response = cls.port.ask_json({"op": "run_script",
                                      "script": "import mmdm\nmmdm.invoke_operator('save_project', path=%r)['data']" % path})
        assert response["exit_code"] == 0, "saving the session failed: %s" % fold(response["text"])
        return sha256_file(path)

    @classmethod
    def bones_bytes(cls, tag):
        path = os.path.join(cls.port.data, "invoke-undo-%s.jsonl" % tag)
        response = cls.port.ask_json({"op": "run_script",
                                      "script": "import mmdm\nmmdm.invoke_operator('dump_bones', output=%r)['data']" % path})
        assert response["exit_code"] == 0, "dumping the bones failed: %s" % fold(response["text"])
        return sha256_file(path)

    def test_the_two_operators_are_declared_the_way_this_criterion_needs(self):
        writing = self.declarations[self.EDIT_OPERATOR]
        reading = self.declarations[self.READ_ONLY_OPERATOR]
        self.assertTrue(writing["writes_edit_data"],
                        "%s is not declared as writing edit data => this criterion drives the wrong operator: %s"
                        % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertIn("session", writing["context_requirements"],
                      "%s does not declare that it needs the session => the invoke context is the wrong one: %s"
                      % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertFalse(reading["writes_edit_data"],
                         "%s is declared as writing edit data => it cannot stand for the read-only arm: %s"
                         % (self.READ_ONLY_OPERATOR, fold(json.dumps(reading, ensure_ascii=False))))

    def test_the_edit_really_ran(self):
        self.assertEqual(self.edit["exit_code"], 0,
                         "the edit did not run: %s" % fold(self.edit.get("refusal") or self.edit["text"]))
        self.assertFalse(self.edit["refused"], "the edit was refused: %s" % fold(self.edit["refusal"]))
        self.assertNotEqual(self.edit["state"].get("undo_depth"), None,
                            "the invoke answer carries no session readings to judge the stack with")

    def test_the_edit_landed_as_exactly_one_undo_step(self):
        problems = edit_step_problems(self.load["state"], self.edit["state"])
        self.assertFalse(problems, "\n".join(problems))

    def test_the_live_session_sees_the_edit(self):
        problems = edit_visibility_problems(self.before_bones, self.after_edit_bones,
                                            self.before_project, self.after_edit_project)
        self.assertFalse(problems, "\n".join(problems))

    def test_one_undo_brings_the_original_state_back(self):
        self.assertEqual(self.undo["exit_code"], 0, "the undo did not run: %s" % fold(self.undo["text"]))
        self.assertFalse(self.undo["refused"], "the undo was refused: %s" % fold(self.undo["refusal"]))
        state = self.undo["state"]
        self.assertEqual((state["undo_depth"], state["undo_cursor"]), (1, 0),
                         "one undo did not spend exactly the step the edit left behind: %s"
                         % fold(json.dumps(state, ensure_ascii=False)))
        self.assertEqual(self.after_undo_bones, self.before_bones,
                         "one undo did not bring the bones of that frame back byte for byte")
        self.assertEqual(self.after_undo_project, self.before_project,
                         "one undo did not bring the session's own bytes back")

    def test_an_operator_that_writes_no_edit_data_adds_no_history_entry(self):
        self.assertEqual(self.read_only["exit_code"], 0,
                         "%s did not run, so this arm proves nothing: %s"
                         % (self.READ_ONLY_OPERATOR, fold(self.read_only["text"])))
        self.assertFalse(self.read_only["refused"], "the read-only operator was refused: %s"
                         % fold(self.read_only["refusal"]))
        self.assertEqual((self.after_read_only["state"]["undo_depth"],
                          self.after_read_only["state"]["undo_cursor"]), (0, 0),
                         "an operator that writes no edit data left something on the undo stack")
        self.assertTrue(self.undo_with_nothing_to_undo["refused"],
                        "after a run that wrote nothing there was still something to undo: %s"
                        % fold(self.undo_with_nothing_to_undo["text"]))
        self.assertEqual(self.after_read_only_again["state"]["undo_depth"],
                         self.undo["state"]["undo_depth"],
                         "a second run that writes no edit data pushed another entry on the undo stack")
        self.assertEqual(self.after_read_only_again["state"]["undo_cursor"], 0,
                         "the cursor moved although nothing was written")

    def test_an_edit_that_left_no_undo_step_is_red(self):
        problems = edit_step_problems(self.load["state"], self.load["state"])
        self.assertTrue(problems, "an edit that left no undo step is still green => that criterion spins on nothing")

    def test_an_edit_that_changed_nothing_visible_is_red(self):
        problems = edit_visibility_problems(self.before_bones, self.before_bones,
                                            self.before_project, self.before_project)
        self.assertTrue(problems, "an edit that changed nothing visible is still green => that criterion spins "
                                  "on nothing")
        self.assertEqual(len(problems), 2, "both halves must speak: %s" % problems)
