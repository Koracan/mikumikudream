#!/usr/bin/env python3
import argparse
import os
import shlex
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import window_ledger
from tools.package_docs import package_names

from run_all_collect import (
    COLD_START_COMMAND_SAMPLE,
    COMPARE_NOTE,
    DEFAULT_JOBS_CAP,
    DEFAULT_PATTERN,
    ENV_VALUE_PREVIEW,
    FAST_TIER_HINT,
    FOREIGN_ENV,
    FULL_TIER_HINT,
    FULL_TIER_ONLY,
    MODULES,
    NARROW_PATTERN_EXAMPLE,
    PACKAGE_CONSUMERS,
    PACK_COMMAND_ENV,
    PATTERN_SEPARATOR,
    PERF_TARGET_ENV,
    PERF_TARGETS_BY_TIER,
    REST_GROUP,
    RESULTS_DIRNAME,
    RUN_EXIT_NO_VERDICT,
    RUN_EXIT_OK,
    RUN_EXIT_PRODUCT_RED,
    RUN_EXIT_REFUSED,
    RUN_LOCK_ENV,
    RUN_LOCK_PATH,
    SCENE_DIRNAME,
    SELF_TEST_MODULE_MARK,
    SELF_TEST_ONLY,
    SELF_TIER_HINT,
    STAGE_MARK,
    STALL_TIMEOUT_ENV,
    TIERS,
    TIER_FAST,
    TIER_FULL,
    TIER_SCOPE,
    TIER_SELF,
    WINDOW_BINARY_NAME,
    WINDOW_COLD_START_BUDGETS,
    WINDOW_HOST_REASONS,
    WINDOWLESS_HOST_MODULES,
    WINDOW_MODULE_MARK,
    EnvironmentBoundarySuite,
    TimedTextResult,
    block_scene_paths,
    buckets_text,
    case_count,
    case_name,
    cpu_count,
    declared_self_test_modules,
    declared_window_modules,
    default_jobs,
    default_pattern_verdict,
    environment_boundary_reason,
    environment_delta,
    environment_value,
    first_case,
    guarded_suite,
    host_distribution_problems as host_distribution_table_problems,
    iter_cases,
    module_label,
    module_names,
    module_suite,
    normalize_pattern,
    pattern_segments,
    perf_target,
    perf_target_note,
    perf_target_text,
    read_tail,
    registry_problems,
    reports_scope,
    run_label,
    scene_dir,
    self_test_marker_comment_line,
    self_test_marker_entry,
    self_test_marker_entry_of,
    self_test_registry_problems,
    squash_lines,
    stall_timeout,
    stall_timeout_text,
    tail_lines,
    tier_modules,
    transcript_of,
    uncollected_buckets,
)
from run_all_graph import (
    BUILD_DESCRIPTION_NAMES,
    BUILD_DESCRIPTION_SUFFIXES,
    FOREIGN_WARNING,
    GRAPH_TIMEOUT_SECONDS,
    NINJA_ENV,
    NINJA_FALLBACKS,
    NINJA_STAMP,
    NON_BUILD_SUFFIXES,
    BuildGraph,
    can_be_started,
    check_binary_staleness,
    check_stale_binary,
    find_ninja,
    fmt_time,
    guarded_binaries,
    is_build_description,
    is_build_input,
    is_documentation,
    is_under,
    iter_source_files,
    newest_file,
    newest_source_file,
    ninja_node_path,
    ninja_stdout_lines,
)
from run_all_lock import RunLock, process_alive
from run_all_plan import (
    BLOCK_MODULE_MARK,
    BLOCK_PLAN_FUNCTION,
    DECLARATION_TOKENS,
    BlockDeclarationError,
    DeclaredMember,
    DeclarationWatch,
    as_declared_member,
    block,
    collected_case_names,
    declaration_candidates,
    declaration_of,
    declaration_scan,
    declared_block_modules,
    declared_function_line,
    marker_comment_line,
    method_owner,
    normalise_block,
    partition_digest,
    partition_problems,
    _tail_line,
    plan_blocks,
    plan_main,
    plan_worker,
    sources_digest,
)
from run_all_subtree import BlockSubtree, end_the_block
from run_all_report import (
    COUNTED_STATUSES,
    NOT_RUN_STATUS,
    RUN_VERDICT_GREEN,
    RUN_VERDICT_NO_VERDICT,
    RUN_VERDICT_NOTHING_RAN,
    RUN_VERDICT_PRODUCT_RED,
    WHOLE_MODULE_BLOCK_NAME,
    ResultRecorder,
    block_is_dead,
    block_lines,
    block_membership_diff,
    block_note,
    build_header,
    case_rows,
    classify,
    cold_start_budget,
    cold_start_over_budget,
    died_on_text,
    flat_reason,
    format_block_row,
    format_case_row,
    format_module_row,
    format_perf_row,
    format_run_row,
    format_stage_row,
    identity_cells,
    jsonl_path,
    module_account,
    module_lines,
    not_run_text,
    perf_rows,
    perf_run_row,
    reason_first_line,
    record_into,
    run_id_of,
    run_verdict,
    result_path,
    skip_census,
    stage_lines,
    stdout_summary,
    utc_stamp,
    verdict_label,
    worker_death_line,
    wrong_cases_note,
)
from run_all_worker import (
    WHOLE_MODULE_BLOCK,
    ForeignBinaryWatch,
    WindowColdStartCounter,
    count_main,
    count_worker,
    parse_shard,
    partition_drift,
    plan_items,
    read_report,
    suite_of,
    worker_main,
    write_report,
)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")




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


def packed_artifacts_verdict(plan, args):
    """校验便携构建产物的模块读的是另一套构建目录；这类模块在场时先在这里守住那些产物。"""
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
    stale, reason, detail = check_stale_binary(exe, os.path.join(ROOT, "src"), support.PORTABLE_EXE_DIR)
    for warning in detail.get("warnings", []):
        print(warning, file=sys.stderr)
    unproven = detail.get("unproven")
    if unproven and not args.allow_stale_binary:
        print("[UNKNOWN] this run judges the delivered artifacts, and the portable build it would judge cannot be"
              " tied to these sources: %s" % unproven, file=sys.stderr)
        print("[UNKNOWN] so not one case was judged here, and this is not a verdict about the product.", file=sys.stderr)
        return RUN_EXIT_NO_VERDICT
    if stale:
        if args.allow_stale_binary:
            print("[WARN] stale portable build: %s" % reason, file=sys.stderr)
        else:
            print("[FAIL] refusing to run the artifact criteria on a stale portable build: %s" % reason, file=sys.stderr)
            print("[FAIL] mise run portable-build rebuilds it; mise run test --tier full stages the package first.",
                  file=sys.stderr)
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

    def block_started(self, key, process):
        with self.lock:
            self.last_start = self.clock()
            self.live[key] = process

    def block_finished(self, key):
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
            note = ("no new block has started for %.1fs (the limit is %gs; $%s can override it)"
                    " => the whole run stopped making progress, so every block still running was killed"
                    " and every case in those blocks is undetermined"
                    % (waited, self.limit, STALL_TIMEOUT_ENV))
            killed = list(self.live.items())
            for key, _process in killed:
                self.killed[key] = note
            self.live = {}
        for _key, process in killed:
            try:
                end_the_block(process)
            except OSError:
                pass
        return note

    def guard(self):
        while not self.stopping.wait(self.poll):
            self.overdue()

    def stop(self):
        self.stopping.set()


class BlockProgress(object):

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


def run_one_block(watch, slot, item, index, total, plans, sources, args, mmdm, mmdm_gui, foreign, handoff,
                  run_token):
    name = item["module"]
    scene_path, transcript_path = block_scene_paths(slot, name, item["block"], run_token)
    # 规划只在父进程做一次，块只拿父进程规划依据的源码摘要。
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm, "--mmdm_gui", mmdm_gui,
            "--pattern", args.pattern or DEFAULT_PATTERN, "--tier", args.tier,
            "--_shard", "%d/%d" % (index, total),
            "--_module", name,
            "--_block", item["block"],
            "--_declared", "1" if item["declared"] else "0",
            "--_fp", (plans.get(name) or {}).get("digest") or "",
            "--_sources", sources,
            "--_report", scene_path, "--_run", run_token]
    if args.pattern is not None:
        argv.append("--_pattern-override")
    tree = BlockSubtree(index, name, item["block"], run_token)
    env = dict(os.environ)
    env["MMDM_EXE"] = mmdm
    # 只有开真窗口的模块才指向窗口程序；默认路径不在盘上就不设，让没有 Qt 构建的机器跳过而不是变红。
    if name in window_ledger.WINDOW_COLD_START_BUDGETS and (args.mmdm_gui is not None or os.path.isfile(mmdm_gui)):
        env["MMDM_GUI_EXE"] = mmdm_gui
    env.update(handoff or {})
    if foreign:
        env[FOREIGN_ENV] = os.pathsep.join(foreign)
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
            watch.block_started(index, proc)
            try:
                out, err = proc.communicate()
            finally:
                watch.block_finished(index)
            rc, captured = proc.returncode, (out or "") + (err or "")
    finally:
        for line in tree.release():
            print(line, file=sys.stderr)
    report = read_report(scene_path) or {}
    stall = watch.take_note(index)
    if stall and rc == 0 and report.get("status") == "done":
        stall = None
    dead = block_is_dead(rc, report)
    return {"module": name, "block": item["block"], "slot": slot, "rc": rc,
            "tail": _tail_line(captured), "output": tail_lines(captured),
            "report": report, "elapsed": time.time() - started, "pid": report.get("pid"),
            "transcript": transcript_path if os.path.isfile(transcript_path) else None,
            "transcript_tail": read_tail(transcript_path) if dead else [],
            "stalled": stall, "planned_cases": list(item["cases"]) if item["cases"] is not None else None}


def run_token():
    return "%d-%s" % (os.getpid(), os.urandom(4).hex())


def schedule(items, plans, sources, args, mmdm, mmdm_gui, foreign, jobs, handoff):
    if not items:
        return []
    token = run_token()
    watch = StallWatch(stall_timeout())
    progress = BlockProgress(len(items))
    guard = threading.Thread(target=watch.guard, name="stall-guard", daemon=True)
    guard.start()
    try:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = {}
            for index, item in enumerate(items, start=1):
                future = pool.submit(run_one_block, watch, index, item, index, len(items), plans,
                                     sources, args, mmdm, mmdm_gui, foreign, handoff, token)
                futures[future] = (index, item)
            results = [None] * len(items)
            for future in as_completed(futures):
                index, item = futures[future]
                results[index - 1] = future.result()
                progress.advance(item["module"])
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
    ap = argparse.ArgumentParser(description="the entry point that runs tests/modules/test_*.py as a whole: one result, three tiers, parallel")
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
    ap.add_argument("--allow-stale-binary", action="store_true",
                    help="let a stale binary through explicitly (refused by default; only for the cases where you clearly know what you are doing)")
    ap.add_argument("--tier", choices=TIERS, default=TIER_FAST,
                    help="fast = fast tier (the default); full = full tier (release / wrap-up);"
                         " self-test = the criteria that judge the repository's non-product half"
                         " (the test machine + the readings machine)")
    ap.add_argument("-j", "--jobs", type=int, default=None,
                    help="number of concurrent processes (default min(cpu_count, %d)); -j 1 is the serial escape hatch" % DEFAULT_JOBS_CAP)
    ap.add_argument("--verbose", action="store_true",
                    help="also print each module's verbosity=2 transcript on stdout (the evidence channel)")
    ap.add_argument("--_shard", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_report", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_count", nargs="*", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_plan", nargs="*", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_module", default=None,
                    help=argparse.SUPPRESS)
    ap.add_argument("--_block", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_declared", default="0", help=argparse.SUPPRESS)
    ap.add_argument("--_sources", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_run", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_fp", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_pattern-override", action="store_true", help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def cold_start_budget_problems():
    problems = []
    for name in sorted(WINDOW_COLD_START_BUDGETS):
        if not os.path.isfile(os.path.join(MODULES, name + ".py")):
            problems.append("%s: tests/modules/%s.py does not exist (every module in the budget table has to really exist)" % (name, name))
        budget, why = WINDOW_COLD_START_BUDGETS[name]
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            problems.append("%s: the budget must be a non-negative integer (got %r)" % (name, budget))
        if not str(why or "").strip():
            problems.append("%s: the reason is empty (every number has to say why it is that number)" % name)
    for name in declared_window_modules():
        if name not in WINDOW_COLD_START_BUDGETS:
            problems.append("%s: its source declares %s but it registers no window cold-start budget (however many windows it starts now, it will not go red)"
                            % (name, WINDOW_MODULE_MARK))
    problems.extend(host_distribution_problems())
    return problems


def host_distribution_problems():
    return host_distribution_table_problems(WINDOWLESS_HOST_MODULES, WINDOW_HOST_REASONS,
                                            WINDOW_COLD_START_BUDGETS)


def main(argv=None):
    args = parse_args(argv)
    args.pattern_given = args.pattern
    args.pattern = normalize_pattern(args.pattern)
    if args._count is not None:
        return count_main(args._count)
    if args._plan is not None:
        return plan_main(args._plan)
    if args._shard:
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
    problems.extend(cold_start_budget_problems())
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
    stale, stale_reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                     os.path.join(ROOT, "build"))
    for warning in detail.get("warnings", []):
        print(warning, file=sys.stderr)
    foreign = [os.path.abspath(check["binary"]) for check in detail.get("foreign", [])]
    unproven = detail.get("unproven")
    if unproven:
        if args.allow_stale_binary:
            print("[WARN] %s" % unproven, file=sys.stderr)
            print("[WARN] --allow-stale-binary was given, so this run was let through anyway; the"
                  " verdicts below are **not** the verdicts of the current sources.", file=sys.stderr)
        else:
            print("[UNKNOWN] this run produced no verdict: %s" % unproven, file=sys.stderr)
            print("[UNKNOWN] so not one case was judged here, and this is not a verdict about the"
                  " product: the runner's own code for 'no verdict was produced' is %d (the product-red"
                  " one is %d, a refusal is %d)" % (RUN_EXIT_NO_VERDICT, RUN_EXIT_PRODUCT_RED,
                                                    RUN_EXIT_REFUSED), file=sys.stderr)
            print("[INFO] ask again once the build graph can be asked (rebuild, or a quieter moment);"
                  " nothing here retries on its own.", file=sys.stderr)
            return RUN_EXIT_NO_VERDICT
    if stale:
        if args.allow_stale_binary:
            print("[WARN] stale binary: %s" % stale_reason, file=sys.stderr)
            print("[WARN] --allow-stale-binary was given, so a stale binary was let through; the verdicts below are **not** the verdicts of the current sources.",
                  file=sys.stderr)
        else:
            print("[FAIL] refusing to run the tests on a stale binary: %s" % stale_reason, file=sys.stderr)
            print("[FAIL] run mise run test (it runs mise run build first and then this script; if the build fails you will not get even one "
                  "Ran N tests line at all).", file=sys.stderr)
            print("[INFO] reach for --allow-stale-binary only when you really mean to.", file=sys.stderr)
            return RUN_EXIT_REFUSED

    os.environ["MMDM_EXE"] = mmdm
    mmdm_gui = os.path.abspath(args.mmdm_gui or os.path.join(ROOT, "build", package_names.GUI_BUILD_NAME))
    pattern = args.pattern or DEFAULT_PATTERN
    explicit = args.pattern is not None
    base = module_names(pattern) if explicit else tier_modules(pattern, args.tier)
    plan = list(base)
    plans = plan_blocks(base)
    items = plan_items(base, plans)
    sources = sources_digest(base)
    jobs = default_jobs() if args.jobs is None else args.jobs
    actual_jobs = max(1, min(jobs, len(items) or 1))

    buckets = uncollected_buckets(pattern, args.tier) if reports_scope(args) else []
    bucket_counts, _bucket_error = ({}, None) if not buckets else count_worker(
        [module for _name, modules, _hint in buckets for module in modules])

    prestage = pre_stage(plan)
    if prestage.get("fatal"):
        return short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs, stale)
    packed = packed_artifacts_verdict(plan, args)
    if packed is not None:
        return packed

    started = time.time()
    results = schedule(items, plans, sources, args, mmdm, mmdm_gui, foreign, actual_jobs,
                       prestage.get("env") or {})
    elapsed = time.time() - started

    entries = classify(results, plans)
    order = sorted(plan)
    counts, accounted = summarise(entries, order)
    collected = sum(len(entries[name]["cases"]) for name in order if name in entries)
    prestage_why = None if prestage.get("ran") else prestage.get("why")
    not_run = (not_run_text(entries, order, pattern, args.tier, bucket_counts, prestage_why)
               if reports_scope(args) else "")
    not_run_header = (not_run_text(entries, order, pattern, args.tier, bucket_counts, prestage_why,
                                   with_modules=True) if reports_scope(args) else "")
    path = result_path(run_label(args), jobs)
    header = build_header(args, mmdm, stale_reason, jobs, actual_jobs,
                          "%d cases (tier=%s; %d modules)" % (collected, run_label(args), len(plan)),
                          not_run_header, prestage,
                          verdict=run_verdict(counts),
                          run_id=run_id_of(path), stale_binary=bool(stale))
    perf = perf_rows(entries, order, perf_target(args.tier))
    perf_run = perf_run_row(entries, order, actual_jobs)
    recorder = record_into(ResultRecorder(header), entries, order, prestage, args,
                           actual_jobs, dict(counts, cases=accounted), elapsed, perf, perf_run)
    recorder.attach_transcripts([stage_lines(prestage, False)],
                                [module_lines(name, entries.get(name)) for name in order])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")

    failures, errors, unknowns = [], [], []
    for name in order:
        entry = entries.get(name)
        if entry is None:
            unknowns.append(("%s (whole module)" % name, "no block handed back a result"))
            continue
        if entry.get("cold_start_problems"):
            for problem in entry["cold_start_problems"]:
                unknowns.append(("%s (whole module)" % name, problem))
            continue
        if entry["status"] == "undeclared":
            for problem in entry["declaration_problems"]:
                unknowns.append(("%s (whole module)" % name, problem))
            continue
        for block in entry["blocks"]:
            if block["status"] == "drift":
                for problem in block["drift"]:
                    unknowns.append(("%s (block %s)" % (name, block["block"]), problem))
                continue
            if block["status"] in ("unknown", "mismatch", "unattributed"):
                note = block_note(block)
                for case in block["cases"]:
                    unknowns.append((case, note))
                continue
            if block["status"] == "foreign":
                continue
            failures.extend((verdict_label(item), item["reason"]) for item in block["failures"])
            errors.extend((verdict_label(item), item["reason"]) for item in block["errors"])

    out = stdout_summary(args, actual_jobs, jobs, len(items), len(base), counts, elapsed, path,
                         not_run, failures, errors, unknowns, len(perf))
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
        over = cold_start_over_budget(entry)
        if over:
            entry["cold_start_problems"] = over
        account = module_account(entry)
        accounted += len(account["rows"])
        for row in account["rows"]:
            if row["status"] in counts:
                counts[row["status"]] += 1
    return counts, accounted


def short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs, stale):
    print("[FAIL] the shared packaging prestage failed (rc=%s): short-circuiting the whole run, not a single module ran"
          % prestage.get("rc"), file=sys.stderr)
    print("[FAIL] the stage command is: %s" % prestage.get("command"), file=sys.stderr)
    for line in (prestage.get("output") or "").rstrip().splitlines()[-5:]:
        print("[FAIL]   %s" % line, file=sys.stderr)
    path = result_path(run_label(args), jobs)
    header = [("tier", run_label(args))]
    if args.pattern is not None:
        header.append(("tier-requested", args.tier))
    header += [("jobs", "%d (planned concurrency %d)" % (jobs, actual_jobs)),
               ("pattern", args.pattern or DEFAULT_PATTERN), ("exe", mmdm),
               ("exe-mtime", fmt_time(os.path.getmtime(mmdm))), ("stale", stale_reason),
               ("utc", utc_stamp()),
               ("perf-target", perf_target_text(args.tier)),
               ("stall-timeout", stall_timeout_text()),
               ("prestage", "failed => short-circuiting the whole run"), ("prestage-command", prestage.get("command")),
               ("verdict", RUN_VERDICT_NOTHING_RAN),
               ("collected", "0 cases (tier=%s; none of the %d modules ran)" % (run_label(args), len(plan)))]
    header += identity_cells(run_id_of(path), mmdm, bool(stale))
    if reports_scope(args):
        header.append(("not-run", "everything not run (the packaging prestage failed): %s" % prestage.get("command")))
    header.append(("compare", "nothing to compare this time: the prestage failed, not a single module ran"))
    recorder = ResultRecorder(header)
    recorder.record_run(tier=run_label(args), jobs=actual_jobs,
                        elapsed=float(prestage.get("elapsed") or 0.0), cases=0,
                        verdict=RUN_VERDICT_NOTHING_RAN,
                        passed=0, failed=0, errored=0, skipped=0, unknown=0)
    recorder.record_perf_run(**perf_run_row({}, [], actual_jobs))
    recorder.record_stage(name="package", ran=True, rc=prestage.get("rc"),
                          elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"), why=None)
    recorder.attach_transcripts([stage_lines(prestage, True)], [])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")
    print("[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
          % (run_label(args), actual_jobs, args.pattern or DEFAULT_PATTERN, prestage.get("elapsed") or 0.0, 0))
    print("[RESULT] passed 0, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file);"
          " not run everything (the packaging prestage failed: rc=%s); this run produced no verdict: not a"
          " single case was judged" % prestage.get("rc"))
    print("[FILE] %s (full result: one line per case [CASE], per-module [MODULE], whole-run [RUN], "
          "prestage [STAGE], and the tracebacks plus the per-item skip reasons, sorted by module name)" % path)
    print("[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line)" % jsonl_path(path))
    print("[ERROR] packaging prestage: rc=%s, command %s" % (prestage.get("rc"), prestage.get("command")))
    return RUN_EXIT_NO_VERDICT


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)


if __name__ == "__main__":
    sys.exit(main())
