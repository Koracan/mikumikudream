#!/usr/bin/env python3
import argparse
import os
import shlex
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.package_docs import package_names  # noqa: E402

from run_all_collect import (  # noqa: E402
    DEFAULT_JOBS_CAP,
    DEFAULT_PATTERN,
    FULL_TIER_ONLY,
    NARROW_PATTERN_EXAMPLE,
    PACKAGE_CONSUMERS,
    PACK_COMMAND_ENV,
    REST_GROUP,
    RUN_EXIT_NO_VERDICT,
    RUN_EXIT_OK,
    RUN_EXIT_PRODUCT_RED,
    RUN_EXIT_REFUSED,
    SELF_TEST_ONLY,
    STALL_TIMEOUT_ENV,
    TIERS,
    TIER_FAST,
    TIER_SCOPE,
    default_jobs,
    default_pattern_verdict,
    iter_cases,
    module_names,
    module_scene_paths,
    module_suite,
    normalize_pattern,
    read_tail,
    registry_problems,
    reports_scope,
    run_label,
    self_test_registry_problems,
    stall_timeout,
    tail_lines,
    tier_modules,
    uncollected_buckets,
)
from run_all_lock import RunLock, process_alive
from run_all_report import (
    COUNTED_STATUSES,
    RUN_VERDICT_NO_VERDICT,
    RUN_VERDICT_PRODUCT_RED,
    ResultRecorder,
    VOID_STATUSES,
    build_header,
    classify,
    module_account,
    module_is_dead,
    module_note,
    not_run_text,
    record_into,
    result_file_line,
    result_path,
    run_id_of,
    run_verdict,
    skip_census,
    stdout_summary,
    verdict_label,
)
from run_all_subtree import ModuleSubtree, end_the_module
from run_all_worker import read_report, worker_main  # noqa: E402


def pre_stage(modules):
    consumers = [name for name in modules if name in PACKAGE_CONSUMERS]
    if not consumers:
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "this run has no module that needs packaged artifacts", "env": {}}
    override = os.environ.get(PACK_COMMAND_ENV)
    if override:
        return _run_stage(shlex.split(override), override, None)
    try:
        sys.path.insert(0, ROOT)
        sys.path.insert(0, HERE)
        import portable_support as support      # noqa: E402
        ok, why = support.package_prerequisites()
        if not ok:
            return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                    "why": why, "env": {}}
        argv = support.pack_argv()
    except Exception as exc:      # noqa: BLE001
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "cannot reach the packaging implementation (%s)" % exc, "env": {}}
    return _run_stage(argv, " ".join(argv), support.prepare_handoff)


def packed_artifacts_verdict(plan):
    consumers = [name for name in plan if name in PACKAGE_CONSUMERS]
    if not consumers:
        return None
    try:
        sys.path.insert(0, ROOT)
        sys.path.insert(0, HERE)
        import portable_support as support      # noqa: E402
    except Exception as exc:      # noqa: BLE001
        print("[FAIL] this run judges the delivered artifacts, but the packaging implementation is out of reach (%s):"
              " %s" % (exc, ", ".join(sorted(consumers))), file=sys.stderr)
        return RUN_EXIT_REFUSED
    exe = os.path.join(support.PORTABLE_EXE_DIR, support.common.CLI_BUILD_NAME)
    if not os.path.isfile(exe):
        print("[FAIL] this run judges the bytes of the delivered artifacts, and the portable build is not there: %s"
              % exe, file=sys.stderr)
        print("[FAIL] mise run portable-build puts it there; mise run test --tier full stages the package first."
              " The modules that need it: %s" % ", ".join(sorted(consumers)), file=sys.stderr)
        return RUN_EXIT_REFUSED
    return None


def _run_stage(argv, command, handoff_call):
    started = time.time()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ran": True, "fatal": True, "command": command, "rc": None,
                "output": "cannot run it: %s" % exc, "elapsed": time.time() - started, "env": {}}
    outcome = {"ran": True, "fatal": proc.returncode != 0, "command": command,
               "rc": proc.returncode, "output": (proc.stdout or "") + (proc.stderr or ""),
               "elapsed": time.time() - started, "env": {}}
    if proc.returncode == 0 and handoff_call is not None:
        try:
            env, products = handoff_call()
        except Exception as exc:      # noqa: BLE001
            outcome["fatal"] = True
            outcome["output"] += "\ncannot unpack the packed archive: %s" % exc
            return outcome
        outcome["env"] = dict(env)
        outcome["products"] = list(products)
    return outcome


class StallWatch(object):

    def __init__(self, limit, clock=None, poll=None):
        self.limit = float(limit)
        self.clock = clock or time.monotonic
        self.poll = float(poll) if poll else max(0.05, min(1.0, self.limit / 10.0))
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.last_start = self.clock()
        self.live = {}
        self.killed = {}

    def module_started(self, key, process):
        with self.lock:
            self.last_start = self.clock()
            self.live[key] = process

    def module_finished(self, key):
        with self.lock:
            self.live.pop(key, None)

    def take_note(self, key):
        with self.lock:
            return self.killed.pop(key, None)

    def overdue(self):
        with self.lock:
            waited = self.clock() - self.last_start
            if waited < self.limit or not self.live:
                return None
            note = ("no new module has started for %.1fs (the limit is %gs; $%s can override it)"
                    " => the whole run stopped making progress, so every module still running was killed"
                    " and every case in those modules is undetermined"
                    % (waited, self.limit, STALL_TIMEOUT_ENV))
            killed = list(self.live.items())
            for key, _process in killed:
                self.killed[key] = note
            self.live = {}
        for _key, process in killed:
            try:
                end_the_module(process)
            except OSError:
                pass
        return note

    def guard(self):
        while not self.stopping.wait(self.poll):
            self.overdue()

    def stop(self):
        self.stopping.set()


class RunProgress(object):

    def __init__(self, total, stream=None, clock=None):
        self.total = total
        self.stream = stream if stream is not None else sys.stderr
        self.clock = clock or time.monotonic
        self.started = self.clock()
        self.done = 0
        self.width = 0
        self.active = bool(getattr(self.stream, "isatty", lambda: False)())

    def advance(self, label):
        self.done += 1
        if not self.active:
            return
        columns = self.columns()
        percent = 100 * self.done // self.total
        head = "[test] %3d%% [" % percent
        tail = "] %d/%d %.1fs " % (self.done, self.total, self.clock() - self.started)
        bar = max(1, min(20, columns - 1 - len(head) - len(tail)))
        label = label[:max(0, columns - 1 - len(head) - len(tail) - bar)]
        filled = bar * self.done // self.total
        text = (head + "#" * filled + "-" * (bar - filled) + tail + label)[:max(1, columns - 1)]
        self.stream.write("\r" + text + " " * max(0, self.width - len(text)))
        self.stream.flush()
        self.width = len(text)

    def columns(self):
        try:
            columns = os.get_terminal_size(self.stream.fileno()).columns
        except (AttributeError, OSError, ValueError):
            return 80
        return columns if columns > 0 else 80

    def close(self):
        if not self.active:
            return
        self.stream.write("\n")
        self.stream.flush()
        self.active = False


def _tail_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def run_one_module(watch, slot, name, args, mmdm, mmdm_gui, handoff, run_token):
    scene_path, transcript_path = module_scene_paths(slot, name, run_token)
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm,
            "--_module", name,
            "--_report", scene_path, "--_run", run_token]
    tree = ModuleSubtree(slot, name, run_token)
    env = dict(os.environ)
    env["MMDM_EXE"] = mmdm
    if args.mmdm_gui is not None or os.path.isfile(mmdm_gui):
        env["MMDM_GUI_EXE"] = mmdm_gui
    env.update(handoff or {})
    env, spawn = tree.prepare(env)
    started = time.time()
    try:
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                    encoding="utf-8", errors="replace", cwd=ROOT, env=env, **spawn)
        except (OSError, subprocess.SubprocessError) as exc:
            rc, captured = None, "cannot run it: %s" % exc
        else:
            tree.spawned()
            tree.hold(proc)
            watch.module_started(slot, proc)
            try:
                out, err = proc.communicate()
            finally:
                watch.module_finished(slot)
            rc, captured = proc.returncode, (out or "") + (err or "")
    finally:
        for line in tree.release():
            print(line, file=sys.stderr)
    report = read_report(scene_path) or {}
    stall = watch.take_note(slot)
    if stall and rc == 0 and report.get("status") == "done":
        stall = None
    dead = module_is_dead(rc, report)
    return {"module": name, "slot": slot, "rc": rc,
            "tail": _tail_line(captured), "output": tail_lines(captured),
            "report": report, "elapsed": time.time() - started, "pid": report.get("pid"),
            "transcript": transcript_path if os.path.isfile(transcript_path) else None,
            "transcript_tail": read_tail(transcript_path) if dead else [],
            "stalled": stall}


def run_token():
    return "%d-%s" % (os.getpid(), os.urandom(4).hex())


def schedule(names, args, mmdm, mmdm_gui, jobs, handoff):
    if not names:
        return []
    token = run_token()
    watch = StallWatch(stall_timeout())
    progress = RunProgress(len(names))
    guard = threading.Thread(target=watch.guard, name="stall-guard", daemon=True)
    guard.start()
    try:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = {}
            for index, name in enumerate(names, start=1):
                future = pool.submit(run_one_module, watch, index, name, args, mmdm, mmdm_gui,
                                     handoff, token)
                futures[future] = (index, name)
            results = [None] * len(names)
            for future in as_completed(futures):
                index, name = futures[future]
                results[index - 1] = future.result()
                progress.advance(name)
            return results
    finally:
        progress.close()
        watch.stop()
        guard.join()


def list_main(args):
    pattern = args.pattern or DEFAULT_PATTERN
    modules = module_names(pattern) if args.pattern is not None else tier_modules(pattern, args.tier)
    names = []
    total = 0
    for name in modules:
        suite = module_suite(name)
        total += suite.countTestCases()
        for case in iter_cases(suite):
            names.append(str(case))
    for name in names:
        print(name)
    print("[INFO] %d cases (tier=%s; %d modules)" % (len(names), run_label(args), len(modules)))
    if len(names) != total:
        print("[FAIL] the --list count and countTestCases() disagree: listed %d lines, countTestCases()=%d"
              % (len(names), total), file=sys.stderr)
        return RUN_EXIT_REFUSED
    if reports_scope(args):
        for name, bucket, hint in uncollected_buckets(pattern, args.tier):
            print("[INFO] %d more modules belong to the %s tier (not collected this time): %s;"
                  " run them with: %s"
                  % (len(bucket), name, ", ".join(bucket) or "(the registry is empty)", hint))
    return 0


def parse_args(argv):
    ap = argparse.ArgumentParser(description="the entry point that runs tests/modules/test_*.py: one result, three tiers, parallel")
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", package_names.CLI_BUILD_NAME),
                    help="the mmdm executable under test (default <repo>/build/%s)"
                         % package_names.CLI_BUILD_NAME)
    ap.add_argument("--mmdm_gui", default=None,
                    help="the window executable the modules that open a real window start, handed to them as"
                         " $MMDM_GUI_EXE (default <repo>/build/%s, the product one; nothing else is"
                         " redirected)" % package_names.GUI_BUILD_NAME)
    ap.add_argument("--pattern", default=None,
                    help="which test modules to collect (a segment without a suffix gets .py filled in, and"
                         " | unions several globs; default: the tier decides; writing out the default"
                         " pattern test_*.py is refused)")
    ap.add_argument("--list", action="store_true", help="only list the collected cases, do not run them")
    ap.add_argument("--tier", choices=TIERS, default=TIER_FAST,
                    help="fast = fast tier (the default); full = full tier (release / wrap-up);"
                         " self-test = the criteria that judge the repository's non-product half"
                         " (the test machine + the readings machine)")
    ap.add_argument("-j", "--jobs", type=int, default=None,
                    help="number of concurrent processes (default min(cpu_count, %d)); -j 1 is the serial escape hatch" % DEFAULT_JOBS_CAP)
    ap.add_argument("--verbose", action="store_true",
                    help="also print each module's verbosity=2 transcript on stdout (the evidence channel)")
    ap.add_argument("--_report", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_module", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_run", default=None, help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    args.pattern_given = args.pattern
    args.pattern = normalize_pattern(args.pattern)
    if args._module:
        return worker_main(args)
    lock = RunLock()
    if not lock.acquire():
        return RUN_EXIT_REFUSED
    try:
        return whole_run(args)
    finally:
        lock.release()


def whole_run(args):
    if args.pattern is not None and args.pattern == DEFAULT_PATTERN:
        for line in default_pattern_verdict(args.pattern_given, args.pattern, "before any module runs"):
            print("[FAIL] " + line, file=sys.stderr)
        return RUN_EXIT_REFUSED
    problems = self_test_registry_problems()
    seen_tables = []
    for _name, groups, _hint in TIER_SCOPE:
        for group in groups:
            if group == REST_GROUP:
                continue
            if all(group is not seen for seen in seen_tables):
                seen_tables.append(group)
                problems.extend(registry_problems(group))
    problems.extend(registry_problems(PACKAGE_CONSUMERS))
    if problems:
        for problem in problems:
            print("[FAIL] the registry is broken: %s" % problem, file=sys.stderr)
        return RUN_EXIT_REFUSED
    if args.jobs is not None and args.jobs < 1:
        print("[FAIL] --jobs has to be at least 1 (-j 1 is the serial escape hatch): %r" % (args.jobs,), file=sys.stderr)
        return RUN_EXIT_REFUSED
    if not os.path.isdir(HERE):
        print("[FAIL] the tests directory does not exist: %s" % HERE, file=sys.stderr)
        return RUN_EXIT_REFUSED
    if args.list:
        return list_main(args)

    mmdm = os.path.abspath(args.mmdm)
    if not os.path.isfile(mmdm):
        print("[FAIL] mmdm not found: %s (run mise run build first)" % mmdm, file=sys.stderr)
        return RUN_EXIT_REFUSED

    os.environ["MMDM_EXE"] = mmdm
    mmdm_gui = os.path.abspath(args.mmdm_gui or os.path.join(ROOT, "build", package_names.GUI_BUILD_NAME))
    pattern = args.pattern or DEFAULT_PATTERN
    explicit = args.pattern is not None
    base = module_names(pattern) if explicit else tier_modules(pattern, args.tier)
    plan = list(base)
    jobs = default_jobs() if args.jobs is None else args.jobs
    actual_jobs = max(1, min(jobs, len(plan) or 1))

    prestage = pre_stage(plan)
    if prestage.get("fatal"):
        return short_circuit(args, mmdm, prestage, plan, jobs, actual_jobs)
    packed = packed_artifacts_verdict(plan)
    if packed is not None:
        return packed

    started = time.time()
    results = schedule(plan, args, mmdm, mmdm_gui, actual_jobs, prestage.get("env") or {})
    elapsed = time.time() - started

    entries = classify(results)
    order = sorted(plan)
    counts, accounted = summarise(entries, order)
    collected = sum(len(entries[name]["cases"]) for name in order if name in entries)
    prestage_why = None if prestage.get("ran") else prestage.get("why")
    not_run = (not_run_text(pattern, args.tier, prestage_why)
               if reports_scope(args) else "")
    path = result_path(run_label(args), jobs)
    header = build_header(args, mmdm, jobs, actual_jobs,
                          "%d cases (tier=%s; %d modules)" % (collected, run_label(args), len(plan)),
                          run_verdict(counts), run_id_of(path))
    recorder = record_into(ResultRecorder(header), entries, order, prestage, args,
                           actual_jobs, dict(counts, cases=accounted), elapsed)
    write_result(path, "\n".join(recorder.jsonl_lines()) + "\n")

    failures, errors, unknowns = [], [], []
    for name in order:
        entry = entries.get(name)
        if entry is None:
            unknowns.append(("%s (whole module)" % name, "no worker handed back a result"))
            continue
        if entry["status"] in VOID_STATUSES:
            note = module_note(entry)
            if entry["cases"]:
                for case in entry["cases"]:
                    unknowns.append((case, note))
            else:
                unknowns.append(("%s (whole module)" % name, note))
            continue
        failures.extend((verdict_label(item), item["reason"]) for item in entry["failures"])
        errors.extend((verdict_label(item), item["reason"]) for item in entry["errors"])

    out = stdout_summary(args, actual_jobs, jobs, len(plan), len(plan), counts, elapsed, path,
                         not_run, failures, errors, unknowns)
    if args.verbose:
        for name in order:
            entry = entries.get(name)
            if entry is None:
                continue
            print("===== %s =====" % name)
            print(entry["text"].rstrip("\n"))
            for line in skip_census(entry["skipped"]):
                print(line)
    for line in out:
        print(line)
    verdict = run_verdict(counts)
    if verdict == RUN_VERDICT_PRODUCT_RED:
        return RUN_EXIT_PRODUCT_RED
    if verdict == RUN_VERDICT_NO_VERDICT:
        return RUN_EXIT_NO_VERDICT
    return RUN_EXIT_OK


def summarise(entries, order):
    counts = {status: 0 for status in COUNTED_STATUSES}
    accounted = 0
    for name in order:
        entry = entries.get(name)
        if entry is None:
            counts["unknown"] += 1
            continue
        account = module_account(entry)
        accounted += len(account["rows"])
        for row in account["rows"]:
            if row["status"] in counts:
                counts[row["status"]] += 1
    return counts, accounted


def short_circuit(args, mmdm, prestage, plan, jobs, actual_jobs):
    print("[FAIL] the shared packaging prestage failed (rc=%s): short-circuiting the whole run, not a single module ran"
          % prestage.get("rc"), file=sys.stderr)
    print("[FAIL] the stage command is: %s" % prestage.get("command"), file=sys.stderr)
    for line in (prestage.get("output") or "").rstrip().splitlines()[-5:]:
        print("[FAIL]   %s" % line, file=sys.stderr)
    path = result_path(run_label(args), jobs)
    header = build_header(args, mmdm, jobs, actual_jobs,
                          "0 cases (tier=%s; none of the %d modules ran)" % (run_label(args), len(plan)),
                          RUN_VERDICT_NO_VERDICT, run_id_of(path))
    recorder = ResultRecorder(header)
    recorder.record_run(tier=run_label(args), jobs=actual_jobs,
                        elapsed=float(prestage.get("elapsed") or 0.0), cases=0,
                        passed=0, failed=0, errored=0, skipped=0, unknown=0)
    recorder.record_stage(name="package", ran=True, rc=prestage.get("rc"),
                          elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"), why=None)
    write_result(path, "\n".join(recorder.jsonl_lines()) + "\n")
    print("[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs"
          % (run_label(args), actual_jobs, args.pattern or DEFAULT_PATTERN, prestage.get("elapsed") or 0.0))
    print("[RESULT] passed 0, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file);"
          " not run everything (the packaging prestage failed: rc=%s); this run produced no verdict: not a"
          " single case was judged" % prestage.get("rc"))
    print(result_file_line(path))
    print("[ERROR] packaging prestage: rc=%s, command %s" % (prestage.get("rc"), prestage.get("command")))
    return RUN_EXIT_NO_VERDICT


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)


if __name__ == "__main__":
    sys.exit(main())
