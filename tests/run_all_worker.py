#!/usr/bin/env python3
import contextlib
import io
import json
import os
import sys
import unittest

from run_all_collect import (TimedTextResult, case_name, guarded_suite, class_id,
                             holder_cases, iter_cases, module_suite, subtest_of,
                             transcript_of)
import src_read_audit
from run_all_report import flat_reason, reason_first_line
from run_all_subtree import subtree_line, this_module_is_held

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def write_report(path, payload):
    if not path:
        return
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False))
        handle.flush()


def read_report(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


class TranscriptStream(object):

    def __init__(self, handle=None, path=None):
        self._memory = io.StringIO()
        self._handle = handle
        self.path = path

    def write(self, text):
        if not isinstance(text, str):
            text = str(text)
        self._memory.write(text)
        if self._handle is not None:
            self._handle.write(text)
            self._handle.flush()
        return len(text)

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        if self._handle is not None:
            self._handle.flush()

    def getvalue(self):
        return self._memory.getvalue()

    def isatty(self):
        return False


class SceneWriter(object):

    def __init__(self, report_path, token=None):
        self.report_path = report_path
        self.transcript_path = transcript_of(report_path) if report_path else None
        self.token = token
        self.base = {}
        self._handle = None
        self.problems = []

    def begin(self):
        if not self.report_path:
            return
        self._open_transcript()
        self.base = {"run_token": self.token}
        self.rewrite(status="starting", pid=os.getpid())

    def start(self, payload):
        self.base = dict(payload, run_token=self.token)
        self.rewrite()

    def note_case(self, name):
        if not self.base:
            return
        self.rewrite(case=name)

    def finish(self, payload):
        self.base = dict(payload, run_token=self.token)
        self.rewrite()

    def rewrite(self, **fields):
        try:
            write_report(self.report_path, dict(self.base, **fields))
            return True
        except OSError as exc:
            self._note_problem("the worker scene (%s)" % self.report_path, exc)
            return False

    def _note_problem(self, what, exc):
        note = "%s could not be written: %s: %s" % (what, type(exc).__name__, exc)
        if note in self.problems:
            return
        self.problems.append(note)
        if sys.__stderr__ is not None:
            try:
                sys.__stderr__.write("[WARN] %s\n" % note)
                sys.__stderr__.flush()
            except (OSError, ValueError):
                pass

    def stream(self):
        return TranscriptStream(self._handle, self.transcript_path)

    def close(self):
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def _open_transcript(self):
        if not self.transcript_path:
            return
        parent = os.path.dirname(self.transcript_path)
        try:
            if parent:
                os.makedirs(parent, exist_ok=True)
            self._handle = open(self.transcript_path, "w", encoding="utf-8", newline="\n")
        except OSError as exc:
            self._handle = None
            self._note_problem("the worker transcript (%s)" % self.transcript_path, exc)


def scene_result(scene):

    class _SceneResult(TimedTextResult):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.scene = scene

        def startTest(self, test):
            super().startTest(test)
            self.scene.note_case(case_name(test))

    return _SceneResult


def verdict_record(case, subtest, reason):
    return {"case": case, "subtest": subtest, "reason": reason}


def verdict_records(case, reason, cases):
    owners = holder_cases(case, cases)
    if owners is not None:
        return [verdict_record(owner, "", reason) for owner in owners]
    subtest = subtest_of(case)
    if subtest is not None:
        return [verdict_record(subtest[0], subtest[1], reason)]
    return [verdict_record(case_name(case), "", reason)]


def verdict_list(items, reason_of, cases):
    return [record for item, payload in items
            for record in verdict_records(item, reason_of(payload), cases)]


def audited_scene(scene, audit):
    noted = scene.note_case

    def note_case(name):
        audit.note_case(name)
        noted(name)

    scene.note_case = note_case
    return scene


def swallowed_source_reads(audit, text, ran):
    records = []
    for item in audit.violations():
        if item["message"] in (text or ""):
            continue
        case = item["case"] or (ran[0] if ran else "")
        if not case:
            continue
        records.append({"case": case, "subtest": "", "reason": item["message"]})
    return records


def worker_main(args):
    audit = src_read_audit.install(ROOT)
    scene = audited_scene(SceneWriter(args._report, args._run), audit)
    scene.begin()
    name = (args._module or "").strip()
    if not name:
        print("[FAIL] this worker was not told what to run (--_module %r): the parent names it"
              % (args._module,), file=sys.stderr)
        return 2
    suite = module_suite(name)
    everything = list(iter_cases(suite))
    ran = [case_name(case) for case in everything]
    classes_of = {case_name(case): class_id(case) for case in everything}
    module_cases = [(case, classes_of.get(case, "")) for case in ran]
    scene.start({"module": name, "pid": os.getpid(), "status": "running", "cases": list(ran)})
    stream = scene.stream()
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        state, held_why = this_module_is_held()
        print(subtree_line(state, held_why), flush=True)
        result = unittest.TextTestRunner(verbosity=2, stream=stream,
                                         resultclass=scene_result(scene)).run(guarded_suite([suite_of(ran, suite)]))
    payload = {
        "module": name,
        "pid": os.getpid(),
        "status": "done",
        "cases": list(ran),
        "run": result.testsRun,
        "ok": result.wasSuccessful(),
        "failures": verdict_list(result.failures, reason_first_line, module_cases),
        "errors": verdict_list(result.errors, reason_first_line, module_cases),
        "skipped": verdict_list(result.skipped, flat_reason, module_cases),
        "not_judged": [record for test, exc in result.not_judged
                       for record in verdict_records(test, flat_reason(str(exc)), module_cases)],
        "case_times": [[case, result.elapsed_of(case)] for case in ran],
        "text": stream.getvalue(),
        "scene_problems": list(scene.problems),
    }
    payload["failures"] = payload["failures"] + swallowed_source_reads(audit, payload["text"], ran)
    scene.finish(payload)
    scene.close()
    return 0


def suite_of(case_names, suite):
    wanted = set(case_names)
    kept = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            inner = suite_of(case_names, item)
            if inner.countTestCases():
                kept.addTest(inner)
        elif case_name(item) in wanted:
            kept.addTest(item)
    return kept
