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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_lamb, require_miku  # noqa: E402
from api_json_support import entry_page_text  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t113-viewport-entries")
CLI = os.path.join(ROOT, "build", "mmdm.exe")

# 两个合法取值来自 session/preview_modes.h 那一份声明，不是被测代码自己造出来的
EXPORT = "export"
REAL_TIME = "real-time"
LEGAL = (EXPORT, REAL_TIME)
# 名字到世界起点的映射：期望值就是 start-frame 与 current-state 这两个起点本身
WORLD_START = {EXPORT: "start-frame", REAL_TIME: "current-state"}
BAD_NAME = "realtime"

PARAMETER = "preview"
GIZMO_ENTRIES = ("gizmo_probe", "gizmo_window")
TIMELINE_ENTRY = "timeline_window"

VIEWPORT_SCRIPT = ("pick:640,300",
                   "drag:translate_x:world:axis:0:600,150:700,150",
                   "hit:translate:640,300",
                   "keypose:\u30bb\u30f3\u30bf\u30fc:1")
SCRIPT_KINDS = ("pick", "drag", "keypose")

INJECTIONS = ("MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS")

PREVIEW_FACT = re.compile(r"\bpreview=(\S+)")
WORLD_START_FACT = re.compile(r"\bworld_start=(\S+)")
# --help 参数表那一行比名字、必填列、帮助句三样；列宽由本入口内最长的名字决定，不是含义
ROW = re.compile(r"^ {2}(?P<token>--[a-z][a-z0-9-]* <value>|--[a-z][a-z0-9-]* \(flag\))"
                 r" +(?P<state>required|optional)(?: {2}(?P<help>.*))?$")
SUMMARY_PREFIX = "[OK] gizmo dump:"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def run_gui(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing (the gizmo reading is an operator of the command line"
                                " program now); build it: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)




def run_viewport(tag, preview):
    path = os.path.join(TMP, tag + ".json")
    rm(path)
    argv = ["gizmo_dump", "--output", path, "--model", require_miku(), "--motion", require_lamb(),
            "--preview", preview]
    for op in VIEWPORT_SCRIPT:
        argv += ["--op", op]
    proc = run_cli(*argv)
    document = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    return proc, document


def document_facts(document):
    if not isinstance(document, dict):
        return ("", "")
    return (str(document.get("preview") or ""), str(document.get("world_start") or ""))


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if line.startswith(SUMMARY_PREFIX):
            return line
    return ""


def summary_facts(stdout):
    line = summary_line(stdout)
    preview = PREVIEW_FACT.search(line)
    start = WORLD_START_FACT.search(line)
    return (preview.group(1) if preview else "", start.group(1) if start else "")


def op_kinds(document):
    if not isinstance(document, dict):
        return []
    return [str(result.get("kind")) for result in (document.get("results") or [])
            if isinstance(result, dict)]


def every_op_ran(document):
    problems = []
    if not isinstance(document, dict):
        return ["the JSON report did not land (there is no account of the ops at all)"]
    results = document.get("results") or []
    if len(results) != len(VIEWPORT_SCRIPT):
        problems.append("this run carries %d op results while the script has %d ops"
                        % (len(results), len(VIEWPORT_SCRIPT)))
    for result in results:
        if not isinstance(result, dict) or not result.get("ok"):
            problems.append("the op %r did not run: %s"
                            % (result.get("kind") if isinstance(result, dict) else result,
                               fold(str(result.get("error") if isinstance(result, dict) else ""), 200)))
    return problems




def mode_problems(label, wanted, facts):
    problems = []
    got, start = facts
    if got != wanted:
        problems.append("%s: this run reports preview=%r while the entry was asked for %r" % (label, got, wanted))
    if start != WORLD_START[wanted]:
        problems.append("%s: the world starts at %r while the preview %r means %r"
                        % (label, start, wanted, WORLD_START[wanted]))
    return problems


def same_mode_problems(label, faces):
    problems = []
    seen = {}
    for where, facts in faces:
        if not facts[0] and not facts[1]:
            problems.append("%s: the %s carries no mode at all (neither cell)" % (label, where))
            continue
        seen.setdefault(tuple(facts), []).append(where)
    if len(seen) > 1:
        detail = "; ".join("preview/world_start=%s read by %s" % (list(facts), " / ".join(sorted(where)))
                           for facts, where in sorted(seen.items()))
        problems.append("%s: the faces disagree about which preview this run is in: %s" % (label, detail))
    return problems


def refusal_problems(label, blob, exit_code, stdout_empty, product_written, bad_name):
    problems = []
    if exit_code != 2:
        problems.append("%s: the refusal carries exit_code=%r (a refusal means nothing was done: 2)"
                        % (label, exit_code))
    for needle in (bad_name,) + LEGAL:
        if needle not in (blob or ""):
            problems.append("%s: the sentence does not name %r: %s" % (label, needle, fold(blob, 300)))
    if not stdout_empty:
        problems.append("%s: a refusal means nothing was done, yet stdout carries half a screen of output: %s"
                        % (label, fold(blob, 300)))
    if product_written:
        problems.append("%s: the refused run left a product behind (nothing was done)" % label)
    return problems


def first_difference(left, right):
    for index, pair in enumerate(zip(left, right)):
        if pair[0] != pair[1]:
            return index + 1
    return min(len(left), len(right)) + 1


def row_fields(row):
    match = ROW.match(row or "")
    if match is None:
        return None
    return (match.group("token"), match.group("state"), match.group("help") or "")


def param_row(entry_help, name):
    lines = (entry_help or "").split("\n")
    if "params:" not in lines:
        return ""
    for row in lines[lines.index("params:") + 1:]:
        if not row.strip():
            break
        if row.startswith("  --" + name + " "):
            return row.rstrip()
    return ""


def word_for_word_problems(label, reference_entry, reference_row, entry, row):
    problems = []
    if not reference_row:
        problems.append("%s: the entry %r renders no --%s row at all" % (label, reference_entry, PARAMETER))
    if not row:
        problems.append("%s: the entry %r renders no --%s row at all" % (label, entry, PARAMETER))
    if problems:
        return problems
    fields = (("the name", 0), ("requiredness", 1), ("the help sentence", 2))
    for what, index in fields:
        left = row_fields(reference_row)
        right = row_fields(row)
        if left is None or right is None:
            problems.append("%s: a row of the parameter table is not \"name ... state ... help\": %r vs %r"
                            % (label, reference_row, row))
            break
        if left[index] != right[index]:
            problems.append("%s: the entry %r renders %s of --%s as %r while %r renders %r"
                            " (from character %d onward it drifts)"
                            % (label, entry, what, PARAMETER, right[index], reference_entry, left[index],
                               first_difference(left[index], right[index])))
    return problems




class TheSameViewportScriptInBothModesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.arms = {}
        for name in LEGAL:
            cls.arms[name] = run_viewport("mode-" + name, name)
        for name in LEGAL:
            proc, document = cls.arms[name]
            print("[T113] --preview %s: rc=%d json=%s line=%s"
                  % (name, proc.returncode, document_facts(document),
                     summary_facts(proc.stdout)))

    def arm(self, name):
        return self.arms[name]

    def test_both_runs_finish_and_every_op_of_the_script_runs(self):
        for name in LEGAL:
            with self.subTest(preview=name):
                proc, document = self.arm(name)
                self.assertEqual(proc.returncode, 0,
                                 "the same viewport script did not run to the end under --preview %s (rc=%d): %s"
                                 % (name, proc.returncode, fold(text_of(proc))))
                problems = every_op_ran(document)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_script_really_picked_dragged_and_struck_a_key(self):
        for name in LEGAL:
            with self.subTest(preview=name):
                kinds = op_kinds(self.arm(name)[1])
                missing = [kind for kind in SCRIPT_KINDS if kind not in kinds]
                self.assertEqual(missing, [],
                                 "the run under --preview %s did not run %s (it ran %s)"
                                 % (name, missing, kinds))

    def test_each_run_reports_its_own_preview(self):
        for name in LEGAL:
            with self.subTest(preview=name):
                problems = mode_problems("the --preview %s run" % name, name,
                                         document_facts(self.arm(name)[1]))
                self.assertEqual(problems, [], "\n".join(problems))
        starts = sorted(document_facts(self.arm(name)[1])[1] for name in LEGAL)
        self.assertEqual(starts, sorted(WORLD_START.values()),
                         "the two modes report the same world start %s: the two runs are not two modes" % starts)

    def test_a_run_that_reports_the_other_preview_turns_that_criterion_red(self):
        control = mode_problems("the --preview %s run" % REAL_TIME, REAL_TIME,
                                document_facts(self.arm(REAL_TIME)[1]))
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        drifted = document_facts(self.arm(EXPORT)[1])
        problems = mode_problems("the --preview %s run" % REAL_TIME, REAL_TIME, drifted)
        self.assertTrue(problems, "a real-time run that reports the export preview is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(REAL_TIME, joined)
        self.assertIn(EXPORT, joined)

    def test_the_report_and_the_closing_line_read_the_same_mode(self):
        for name in LEGAL:
            with self.subTest(preview=name):
                proc, document = self.arm(name)
                faces = (("JSON report", document_facts(document)),
                         ("closing summary line", summary_facts(proc.stdout)))
                problems = same_mode_problems("the two faces of the --preview %s run" % name, faces)
                self.assertEqual(problems, [], "\n".join(problems))
                problems = mode_problems("the closing summary line of the --preview %s run" % name, name,
                                         summary_facts(proc.stdout))
                self.assertEqual(problems, [], "\n".join(problems))

    def test_a_closing_line_that_names_another_mode_turns_that_criterion_red(self):
        proc, document = self.arm(REAL_TIME)
        faces = (("JSON report", document_facts(document)),
                 ("closing summary line", summary_facts(proc.stdout)))
        control = same_mode_problems("the two faces", faces)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = same_mode_problems("the two faces",
                                      (("JSON report", document_facts(document)),
                                       ("closing summary line", (EXPORT, WORLD_START[EXPORT]))))
        self.assertTrue(problems, "a closing line that names the other preview is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(EXPORT, joined)
        self.assertIn(REAL_TIME, joined)


class AnUnknownNameIsRefusedByNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.product = os.path.join(TMP, "refused.json")
        rm(cls.product)
        argv = ["gizmo_dump", "--output", cls.product, "--model", require_miku(),
                "--motion", require_lamb(), "--preview", BAD_NAME]
        for op in VIEWPORT_SCRIPT:
            argv += ["--op", op]
        cls.proc = run_cli(*argv)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.left_a_product = os.path.isfile(cls.product)
        print("[T113] --preview %s: rc=%d text=%s" % (BAD_NAME, cls.proc.returncode, fold(cls.blob, 400)))

    def problems(self):
        return refusal_problems("the refused --preview name", self.blob, self.proc.returncode,
                                self.proc.stdout == "", self.left_a_product, BAD_NAME)

    def test_the_refusal_names_the_value_it_got_and_both_legal_names(self):
        problems = self.problems()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_nothing_was_done(self):
        self.assertEqual(self.proc.stdout, "",
                         "a refusal means nothing was done: stdout must not carry half a screen of output: %s"
                         % fold(self.proc.stdout, 300))
        self.assertFalse(self.left_a_product,
                         "the refused run left a product behind: %s" % self.product)

    def test_a_refusal_that_names_only_one_legal_name_turns_that_criterion_red(self):
        control = self.problems()
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        for victim in LEGAL:
            with self.subTest(missing=victim):
                problems = refusal_problems("the refused --preview name",
                                            self.blob.replace(victim, "<one of them>"),
                                            self.proc.returncode, True, False, BAD_NAME)
                self.assertTrue(problems,
                                "a refusal that does not name %r is still judged as fine" % victim)
                self.assertIn(victim, "\n".join(problems))
        fell_back = refusal_problems("the refused --preview name", self.blob, 0, True, True, BAD_NAME)
        self.assertTrue(fell_back, "an unknown name that was ACCEPTED (rc=0) is still judged as fine")
        self.assertIn("exit_code", "\n".join(fell_back))


class TheTwoFamiliesDeclareTheSameRowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.help = {}
        for name in (TIMELINE_ENTRY,) + GIZMO_ENTRIES:
            proc = run_gui("--help", name)
            if proc.returncode != 0:
                raise AssertionError("mmdm_gui --help %s is not green (rc=%d): %s"
                                     % (name, proc.returncode, fold(text_of(proc))))
            cls.help[name] = entry_page_text(proc, name)
        cls.reference_row = param_row(cls.help[TIMELINE_ENTRY], PARAMETER)
        if not cls.reference_row:
            raise AssertionError("the entry %r renders no --%s row at all: %s"
                                 % (TIMELINE_ENTRY, PARAMETER, fold(cls.help[TIMELINE_ENTRY])))
        print("[T113] %s renders: %r" % (TIMELINE_ENTRY, cls.reference_row))
        for name in GIZMO_ENTRIES:
            print("[T113] %s renders: %r" % (name, param_row(cls.help[name], PARAMETER)))

    def test_every_viewport_entry_renders_the_timeline_familys_row_word_for_word(self):
        for name in GIZMO_ENTRIES:
            with self.subTest(entry=name):
                problems = word_for_word_problems("the --%s row" % PARAMETER, TIMELINE_ENTRY,
                                                  self.reference_row, name,
                                                  param_row(self.help[name], PARAMETER))
                self.assertEqual(problems, [], "\n".join(problems))

    def test_a_row_that_drifted_by_one_word_turns_that_criterion_red(self):
        entry = GIZMO_ENTRIES[0]
        row = param_row(self.help[entry], PARAMETER)
        control = word_for_word_problems("the --%s row" % PARAMETER, TIMELINE_ENTRY,
                                         self.reference_row, entry, row)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        fields = row_fields(row)
        self.assertIsNotNone(fields, "the row of %r does not look like a row of a parameter table: %r"
                             % (entry, row))
        token, state, help_text = fields
        victim = "the" if "the" in help_text else help_text[:4]
        drifted = (token, state, help_text.replace(victim, "a", 1))
        self.assertNotEqual(drifted, fields, "this sample shows no change => the counter-evidence spins on nothing")
        problems = word_for_word_problems("the --%s row" % PARAMETER, TIMELINE_ENTRY, self.reference_row,
                                          entry, "  " + token + "  " + state + "  " + drifted[2])
        self.assertTrue(problems, "after swapping one word the word-for-word criterion is still green")
        joined = "\n".join(problems)
        self.assertIn(entry, joined)
        self.assertIn("help sentence", joined)
        self.assertIn("from character", joined)

    def test_a_missing_row_turns_that_criterion_red_and_names_the_entry(self):
        entry = GIZMO_ENTRIES[-1]
        problems = word_for_word_problems("the --%s row" % PARAMETER, TIMELINE_ENTRY, self.reference_row,
                                          entry, "")
        self.assertTrue(problems, "an entry that renders no --%s row at all is still judged as fine" % PARAMETER)
        self.assertIn(entry, "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
