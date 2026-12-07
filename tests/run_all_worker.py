#!/usr/bin/env python3
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

from run_all_collect import (COLD_START_COMMAND_SAMPLE, DEFAULT_PATTERN, FOREIGN_ENV,
                             TimedTextResult, WINDOW_BINARY_NAMES, case_name, guarded_suite,
                             class_id, holder_cases, iter_cases, module_names, module_suite,
                             subtest_of, tier_modules, transcript_of)
import src_read_audit
from run_all_plan import (declaration_of, partition_digest, partition_problems, sources_digest)
from run_all_report import flat_reason, reason_first_line
from run_all_subtree import subtree_line, this_block_is_held

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)




class ForeignBinaryWatch(object):

    def __init__(self, binaries):
        self.binaries = [os.path.normcase(os.path.abspath(path)) for path in binaries]
        self.hits = []

    def note(self, argv):
        if isinstance(argv, (list, tuple)):
            if not argv or not isinstance(argv[0], str):
                return
            squashed = os.path.normcase(os.path.abspath(argv[0]))
        else:
            squashed = os.path.normcase(str(argv).strip().strip('"'))
        for path in self.binaries:
            if path not in self.hits and (squashed == path or path in squashed):
                self.hits.append(path)

    def install(self):
        # 换上的必须还是个类：标准库里有人 subclass subprocess.Popen（例如 asyncio），换成函数会让那些 import TypeError
        real = subprocess.Popen
        watch = self

        class Watched(real):
            def __init__(self, *args, **kwargs):
                watch.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Watched


class WindowColdStartCounter(object):

    def __init__(self):
        self.count = 0
        self.commands = []

    def note(self, argv):
        if not isinstance(argv, (list, tuple)) or not argv or not isinstance(argv[0], str):
            return
        if os.path.basename(argv[0]) not in WINDOW_BINARY_NAMES:
            return
        self.count += 1
        if len(self.commands) < COLD_START_COMMAND_SAMPLE:
            self.commands.append(" ".join(str(a) for a in argv))

    def install(self):
        real = subprocess.Popen
        watch = self

        class Counted(real):
            def __init__(self, *args, **kwargs):
                watch.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Counted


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
            self._note_problem("the block scene (%s)" % self.report_path, exc)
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
            self._note_problem("the block transcript (%s)" % self.transcript_path, exc)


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


def parse_shard(text):
    parts = (text or "").split("/")
    if len(parts) != 2:
        return None, None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None, None


WHOLE_MODULE_BLOCK = "whole-module"


def plan_items(base, plans):
    items = []
    for name in base:
        plan = plans.get(name) or {"items": [], "problems": [], "declared": False}
        if plan["declared"]:
            for entry in plan["items"]:
                items.append({"module": name, "block": entry["name"], "cases": list(entry["cases"]),
                              "declared": True})
        else:
            items.append({"module": name, "block": WHOLE_MODULE_BLOCK, "cases": None,
                          "declared": False})
    return items


def partition_drift(module_name, expected, outcome):
    mine = partition_digest(module_name, outcome["blocks"])
    if expected and mine != expected:
        return ["%s: the parent and this worker disagree about the block partition"
                " (parent digest %s, this worker %s): the declaration has to be pure and"
                " independent of run order, otherwise \"which cases this block runs\" is a coin flip"
                % (module_name, expected[:12], mine[:12])]
    problems = partition_problems(module_name, outcome["blocks"], outcome["cases"])
    return ["%s: this worker computed an unusable partition (%s)" % (module_name, problem)
            for problem in problems]


def audited_scene(scene, audit):
    """这一块跑的每一条用例都先报到审计钩子那里：被吞掉的红要能落到它当时在跑的那一条上。"""
    noted = scene.note_case

    def note_case(name):
        audit.note_case(name)
        noted(name)

    scene.note_case = note_case
    return scene


def swallowed_source_reads(audit, text, ran):
    """读源码的红若被读它的人自己吞了（没进这一块的文字），这里补一条失败，落在当时那条用例上。"""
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

    index, total = parse_shard(args._shard)
    if index is None or total is None or index < 1 or total < 1:
        print("[FAIL] --_shard has the shape i/n (i-th of n): %r" % (args._shard,), file=sys.stderr)
        return 2
    # 块自己那份现场要在下面任何一处可能死的地方之前开出来：死得看得见要的正是死之前已经写下的东西
    scene = audited_scene(SceneWriter(args._report, args._run), audit)
    scene.begin()
    pattern = args.pattern or DEFAULT_PATTERN
    base = module_names(pattern) if args._pattern_override else tier_modules(pattern, args.tier)
    if total < index:
        print("[FAIL] --_shard %d/%d is out of range (the parent handed out %d block(s))"
              % (index, total, total), file=sys.stderr)
        return 2
    name, block_name = (args._module or "").strip(), (args._block or "").strip()
    if not name or not block_name:
        print("[FAIL] this block was not told what to run (--_module %r, --_block %r): the parent names"
              " the item, the worker only checks it" % (args._module, args._block), file=sys.stderr)
        return 2
    if name not in base:
        print("[FAIL] --_module %s is not one of the %d module(s) this run collects"
              % (name, len(base)), file=sys.stderr)
        return 2
    sources = sources_digest(base)
    if sources != (args._sources or ""):
        print("[FAIL] the sources changed while the run was going: the plan the parent made came from %s,"
              " these sources are %s (somebody changed the modules in tests/modules/ while the run was in"
              " progress, so \"which cases this block runs\" is a coin flip)"
              % ((args._sources or "-")[:12], sources[:12]), file=sys.stderr)
        return 2
    declared = args._declared == "1"
    drift = []
    wanted = None
    if declared:
        outcome = declaration_of(name)
        drift = partition_drift(name, args._fp, outcome)
        mine = [entry for entry in outcome["blocks"] if entry["name"] == block_name]
        if not mine:
            drift.append("%s: the parent says this block is %r, and this worker's own declaration of that"
                         " module has no block with that name (blocks: %s)"
                         % (name, block_name, ", ".join(repr(entry["name"]) for entry in outcome["blocks"])
                            or "none"))
        else:
            wanted = set(mine[0]["cases"])
    foreign = [part for part in os.environ.get(FOREIGN_ENV, "").split(os.pathsep) if part]

    suite = module_suite(name)
    # 用例名要在跑之前取：unittest 跑完会把 suite 清成 [None, None, ...]，之后再遍历拿不到名字
    everything = list(iter_cases(suite))
    collected = [case_name(case) for case in everything]
    if wanted is not None:
        ran = [case for case in collected if case in wanted]
    else:
        ran = collected
    if drift:
        scene.start({"status": "drift", "drift": drift, "foreign": foreign,
                     "block": block_name, "module": name, "pid": os.getpid()})
        for problem in drift:
            print("[FAIL] %s" % problem, file=sys.stderr)
        return 2
    classes_of = {case_name(case): class_id(case) for case in everything}
    block_cases = [(case, classes_of.get(case, "")) for case in ran]
    payload = {"module": name, "block": block_name, "pid": os.getpid(), "status": "running",
               "cases": list(ran), "foreign": foreign}
    scene.start(payload)

    watch = ForeignBinaryWatch(foreign)
    if foreign:
        watch.install()
    cold = WindowColdStartCounter()
    cold.install()
    stream = scene.stream()
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        state, held_why = this_block_is_held()
        print(subtree_line(state, held_why), flush=True)
        result = unittest.TextTestRunner(verbosity=2, stream=stream,
                                         resultclass=scene_result(scene)).run(guarded_suite([suite_of(ran, suite)]))
    payload.update({
        "status": "done",
        "run": result.testsRun,
        "ok": result.wasSuccessful(),
        "failures": verdict_list(result.failures, reason_first_line, block_cases),
        "errors": verdict_list(result.errors, reason_first_line, block_cases),
        "skipped": verdict_list(result.skipped, flat_reason, block_cases),
        "not_judged": [record for test, exc in result.not_judged
                       for record in verdict_records(test, flat_reason(str(exc)), block_cases)],
        "case_times": [[case, result.elapsed_of(case)] for case in ran],
        "window_cold_starts": cold.count,
        "window_commands": list(cold.commands),
        "foreign_hits": list(watch.hits),
        "text": stream.getvalue(),
        "scene_problems": list(scene.problems),
    })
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


def count_main(names):
    counts = {}
    for name in names:
        try:
            counts[name] = len(list(iter_cases(module_suite(name))))
        except Exception as exc:      # noqa: BLE001
            counts[name] = None
            print("[WARN] cannot collect %s: %s" % (name, exc), file=sys.stderr)
    print("[COUNTS] " + json.dumps(counts, ensure_ascii=False))
    return 0


def count_worker(names):
    argv = [sys.executable, os.path.join(HERE, "run_all.py"), "--_count"] + list(names)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, "cannot be counted (%s)" % exc
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[COUNTS] "):
            try:
                return json.loads(line[len("[COUNTS] "):]), None
            except ValueError as exc:
                return {}, "cannot be counted (%s)" % exc
    return {}, "cannot be counted (rc=%s)" % proc.returncode
