#!/usr/bin/env python3
"""测试入口：按档位 / pattern 收集 tests/test_*.py，一个块一个进程地跑，汇总成一份结果。

这个文件是入口与整跑编排；构建图守卫、收集、块声明、worker、记录器、整跑锁各自住在
run_all_*.py 里。那些名字在这里原样再导出，所以 `import run_all` 看到的表面与拆分之前一样。
"""
import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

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
    LOAD_ENV,
    NARROW_PATTERN_EXAMPLE,
    PACKAGE_STAGE_CONSUMERS,
    PACKAGE_STAGE_ENV,
    PACKAGE_ZIP_ENV,
    PACK_COMMAND_ENV,
    PATTERN_SEPARATOR,
    PERF_TARGET_ENV,
    PERF_TARGET_SECONDS,
    REST_GROUP,
    RESULTS_DIRNAME,
    RUN_LOCK_ENV,
    RUN_LOCK_PATH,
    SELF_TEST_MODULE_MARK,
    SELF_TEST_ONLY,
    SELF_TIER_HINT,
    STAGE_MARK,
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
    WORKER_TIMEOUT_ENV,
    WORKER_TIMEOUT_SECONDS,
    EnvironmentBoundarySuite,
    TimedTextResult,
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
    perf_target_text,
    registry_problems,
    reports_scope,
    run_label,
    self_test_marker_comment_line,
    self_test_marker_entry,
    self_test_marker_entry_of,
    self_test_registry_problems,
    tier_modules,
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
    SOURCE_DIR_OWNERS,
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
    PLAN_TIMEOUT_ENV,
    PLAN_TIMEOUT_SECONDS,
    BlockDeclarationError,
    DeclaredMember,
    DeclarationWatch,
    as_declared_member,
    block,
    collected_case_names,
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
)
from run_all_report import (
    COUNTED_STATUSES,
    NOT_RUN_STATUS,
    ResultRecorder,
    block_lines,
    block_membership_diff,
    block_note,
    build_header,
    case_rows,
    classify,
    cold_start_budget,
    cold_start_over_budget,
    flat_reason,
    format_block_row,
    format_case_row,
    format_module_row,
    format_perf_row,
    format_run_row,
    format_stage_row,
    jsonl_path,
    load_premise,
    module_account,
    module_lines,
    not_run_text,
    perf_rows,
    reason_first_line,
    record_into,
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


# ==================================== 共享前置阶段：打包只发生一次 ====================================


def pre_stage(modules):
    """返回 {ran, fatal, command, output, why, env}；fatal=True 表示整跑短路。"""
    consumers = [name for name in modules if name in PACKAGE_STAGE_CONSUMERS]
    if not consumers:
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "this run has no module that needs packaged artifacts", "env": {}}
    override = os.environ.get(PACK_COMMAND_ENV)
    if override:
        return _run_stage(shlex.split(override), override, None)
    try:
        sys.path.insert(0, TOOLS)
        sys.path.insert(0, HERE)
        import portable_support as support      # noqa: E402
        ok, why = support.package_prerequisites()
        if not ok:
            return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                    "why": why, "env": {}}
        argv = support.pack_argv()
    except Exception as exc:      # noqa: BLE001 —— 拿不到打包实现也是结论（按名报）
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "cannot reach the packaging implementation (%s)" % exc, "env": {}}
    return _run_stage(argv, " ".join(argv), support.package_paths)


def _run_stage(argv, command, paths_call):
    started = time.time()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=WORKER_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ran": True, "fatal": True, "command": command, "rc": None,
                "output": "cannot run it: %s" % exc, "elapsed": time.time() - started, "env": {}}
    outcome = {"ran": True, "fatal": proc.returncode != 0, "command": command,
               "rc": proc.returncode, "output": (proc.stdout or "") + (proc.stderr or ""),
               "elapsed": time.time() - started, "env": {}}
    if proc.returncode == 0 and paths_call is not None:
        zip_path, stage = paths_call()
        outcome["env"] = {PACKAGE_ZIP_ENV: zip_path, PACKAGE_STAGE_ENV: stage}
        outcome["products"] = [zip_path, stage]
    return outcome


def run_one_block(slot, item, index, total, plans, args, mmdm, report_path, foreign, handoff):
    """派发**一个块**：一个块 = 一个进程（未声明的模块 = 一块，所以执行行为逐字不变）。"""
    name = item["module"]
    #   --pattern 传**解析后的**那个（用户没给就是默认串），pattern 覆盖时多传一个隐藏参数：
    #   父子算出来的块数必须一致，否则既有代码会当场报 the plans do not line up。
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm, "--pattern", args.pattern or DEFAULT_PATTERN, "--tier", args.tier,
            "--_shard", "%d/%d" % (index, total),
            "--_block", item["block"],
            "--_fp", (plans.get(name) or {}).get("digest") or "",
            "--_report", report_path]
    if args.pattern is not None:
        argv.append("--_pattern-override")
    env = dict(os.environ)
    env["MMDM_EXE"] = mmdm
    # 前置阶段打好的包就这样交给子进程：子进程只读它，不再各打一份。
    env.update(handoff or {})
    if foreign:
        env[FOREIGN_ENV] = os.pathsep.join(foreign)
    timeout = int(os.environ.get(WORKER_TIMEOUT_ENV, WORKER_TIMEOUT_SECONDS))
    started = time.time()
    timed_out = False
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, env=env, timeout=timeout)
        rc, tail = proc.returncode, _tail_line(proc.stderr)
    except subprocess.TimeoutExpired:
        timed_out, rc, tail = True, None, "timed out (limit %s seconds)" % timeout
    except (OSError, subprocess.SubprocessError) as exc:
        rc, tail = None, "cannot run it: %s" % exc
    report = read_report(report_path) or {}
    return {"module": name, "block": item["block"], "slot": slot, "rc": rc, "timed_out": timed_out,
            "tail": tail, "report": report, "elapsed": time.time() - started, "pid": report.get("pid"),
            "planned_cases": list(item["cases"]) if item["cases"] is not None else None}


def schedule(items, plans, args, mmdm, tmp_dir, foreign, jobs, handoff):
    """块是同一个工作池里的任务：峰值并发仍然 <= -j，而块数由**声明**固定、不跟随 -j。

    动态领取（谁空谁领下一个）：提交次序 = 模块名 + 块序，结果按提交次序收，
    所以「完成次序」不会漏进任何产物。
    """
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = []
        for index, item in enumerate(items, start=1):
            report_path = os.path.join(tmp_dir, "%03d.json" % index)
            futures.append((pool.submit(run_one_block, index, item, index, len(items), plans, args,
                                        mmdm, report_path, foreign, handoff), item))
        return [future.result() for future, _item in futures]


def list_main(args):
    #   pattern 覆盖时收集所有匹配的模块（跨三档），否则按档位收集。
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
        return 2
    #   射程自报按模式分：自检档与 pattern 覆盖不报 ⇒ 一行桶都不打。
    if reports_scope(args):
        for name, bucket, hint in uncollected_buckets(pattern, args.tier):
            print("[INFO] %d more modules belong to the %s tier (not collected this time): %s;"
                  " run them with: %s"
                  % (len(bucket), name, ", ".join(bucket) or "(the registry is empty)", hint))
    return 0


def parse_args(argv):
    ap = argparse.ArgumentParser(description="the entry point that runs tests/test_*.py as a whole: one result, three tiers, parallel")
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="the mmdm executable under test (default <repo>/build/mmdm.exe)")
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
    ap.add_argument("--_block", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_fp", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_pattern-override", action="store_true", help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def cold_start_budget_problems():
    """窗口冷启预算表：模块真实存在、预算是非负整数、理由非空。

    「没人维护的清单」是这张表唯一的失败模式，所以形状与那两张名单一样由这里钉住；
    它判的是表（形状），模块自己的冷启次数由 worker 数出来、这里在 summarise 里比。
    """
    problems = []
    for name in sorted(WINDOW_COLD_START_BUDGETS):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the budget table has to really exist)" % (name, name))
        budget, why = WINDOW_COLD_START_BUDGETS[name]
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            problems.append("%s: the budget must be a non-negative integer (got %r)" % (name, budget))
        if not str(why or "").strip():
            problems.append("%s: the reason is empty (every number has to say why it is that number)" % name)
    #   **反向那一半**：某个模块源码里声明了「本模块起窗口」，却没登记预算 ⇒ 它不受任何约束 ⇒
    #   「冷启次数是被判出来的」这句话对它是假的。这是这张表唯一会静默腐烂的方向，所以它要被判。
    for name in declared_window_modules():
        if name not in WINDOW_COLD_START_BUDGETS:
            problems.append("%s: its source declares %s but it registers no window cold-start budget (however many windows it starts now, it will not go red)"
                            % (name, WINDOW_MODULE_MARK))
    #   判据的**宿主分布**（票 08 的迁移清单）与这张表是同一件事的两面：留下哪些 / 改走哪些，两边逐键
    #   对账、理由逐条非空。它挂在同一条判定上，于是整跑开头（rc=2）与那台判据机器都收它。
    problems.extend(host_distribution_problems())
    return problems


def host_distribution_problems():
    """判据的宿主分布那两张表的那条判定（表本身住在 run_all_collect，形状与 registry_problems 同族）。

    这里再包一层是因为**那两张表在这一层也被再绑一次**（与 WINDOW_COLD_START_BUDGETS 一个道理）：
    判据替换掉 run_all 上这个名字，喂一份坏掉的两张表给这条判定，它的红与绿就判得出来（见
    tests/test_run_all_cold_start_budget.py 那几条反证）。
    """
    return host_distribution_table_problems(WINDOWLESS_HOST_MODULES, WINDOW_HOST_REASONS,
                                            WINDOW_COLD_START_BUDGETS)


def main(argv=None):
    args = parse_args(argv)
    #   归一化**只在这里做一次**（实现住在 run_all_collect.normalize_pattern）：收集（父进程与
    #   每个 worker 子进程）、打出来的 pattern、结果文件里那一格从此读的都是同一个串。用户敲的
    #   原始串留着，只给判词用（--pattern test_* 与 --pattern test_*.py 要说出两件不同的话）。
    args.pattern_given = args.pattern
    args.pattern = normalize_pattern(args.pattern)
    if args._count is not None:
        return count_main(args._count)
    if args._plan is not None:
        return plan_main(args._plan)
    if args._shard:
        return worker_main(args)
    #   锁在这里放，也就是**任何模块都没跑之前**：第二份整跑要在跑第一个模块之前就被点名拒绝
    #   （跑了一半才停 = 两份已经在踩同一个 build/test-tmp/<module>/ 了）。
    lock = RunLock()
    if not lock.acquire():
        return 2
    try:
        return whole_run(args)
    finally:
        lock.release()


def whole_run(args):
    #   参数问题先判：显式写出默认那个 pattern 串等于一条隐蔽的「跑一切」（收集集由档位决定），
    #   在**任何模块跑之前**就拒掉（连 --list 与名单检查都在它之后）—— 与入口点
    #   mise-tasks/test.py 的 refuse_default_pattern() 同一口气（那边 rc=6，这里 rc=2），
    #   判词文案也只有一份（run_all_collect.default_pattern_verdict），只有「在哪判」这一句不同。
    #   判的是**归一化之后**那一个：--pattern test_* 与 --pattern test_*.py 是同一个串。
    if args.pattern is not None and args.pattern == DEFAULT_PATTERN:
        for line in default_pattern_verdict(args.pattern_given, args.pattern, "before any module runs"):
            print("[FAIL] " + line, file=sys.stderr)
        return 2
    #   自检登记表与模块源码里那句 SELF-TEST-MODULE: 标记**双向**判（漏登记 / 多登记 / 被测入口为空
    #   都红并点名）：它管的是「哪些模块算自检」这件事本身，所以也在任何模块跑之前。
    problems = self_test_registry_problems()
    #   名单判据跟着 TIER_SCOPE 走：表里出现过的每一张**不重复**的表都跑一次，
    #   FULL_TIER_ONLY 于是被自动覆盖；票 02 往表里加东西时也自动进判据。
    seen_tables = []
    for _name, groups, _hint in TIER_SCOPE:
        for group in groups:
            if group == REST_GROUP:
                continue          # rest 不是一张表：它是「不在任何具名表里」那些模块的补集
            if all(group is not seen for seen in seen_tables):
                seen_tables.append(group)
                problems.extend(registry_problems(group))
    problems.extend(registry_problems(PACKAGE_STAGE_CONSUMERS))
    problems.extend(cold_start_budget_problems())
    if problems:
        for problem in problems:
            print("[FAIL] the registry is broken: %s" % problem, file=sys.stderr)
        return 2
    if args.jobs is not None and args.jobs < 1:
        print("[FAIL] --jobs has to be at least 1 (-j 1 is the serial escape hatch): %r" % (args.jobs,), file=sys.stderr)
        return 2
    if not os.path.isdir(HERE):
        print("[FAIL] the tests directory does not exist: %s" % HERE, file=sys.stderr)
        return 2
    if args.list:
        return list_main(args)

    mmdm = os.path.abspath(args.mmdm)
    if not os.path.isfile(mmdm):
        print("[FAIL] mmdm not found: %s (run mise run build first)" % mmdm, file=sys.stderr)
        return 2
    stale, stale_reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                     os.path.join(ROOT, "build"))
    for warning in detail.get("warnings", []):
        print(warning, file=sys.stderr)
    foreign = [os.path.abspath(check["binary"]) for check in detail.get("foreign", [])]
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
            return 2

    os.environ["MMDM_EXE"] = mmdm
    #   pattern 覆盖：显式给出 pattern 时档位机制被取消（收集所有匹配的模块，跨三档），档位退化成
    #   「建什么的旋钮」；没给就是默认串，收集集由档位决定。
    pattern = args.pattern or DEFAULT_PATTERN
    explicit = args.pattern is not None
    base = module_names(pattern) if explicit else tier_modules(pattern, args.tier)
    plan = list(base)
    #   规划：问那些**说了**要划块的模块（规划在子进程里做，父进程不 import 任何测试模块）。
    #   块数由声明固定，**不跟随 -j**：-j 只决定工作池有多大。
    plans = plan_blocks(base)
    items = plan_items(base, plans)
    jobs = default_jobs() if args.jobs is None else args.jobs
    actual_jobs = max(1, min(jobs, len(items) or 1))

    #   射程自报按模式分：自检档与 pattern 覆盖是显式窄跑，一个桶都不报（也就不必去数）。
    buckets = uncollected_buckets(pattern, args.tier) if reports_scope(args) else []
    bucket_counts, _bucket_error = ({}, None) if not buckets else count_worker(
        [module for _name, modules, _hint in buckets for module in modules])

    prestage = pre_stage(plan)
    if prestage.get("fatal"):
        return short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs)

    started = time.time()
    tmp_dir = tempfile.mkdtemp(prefix="mmdm-run-all-")
    try:
        results = schedule(items, plans, args, mmdm, tmp_dir, foreign, actual_jobs,
                           prestage.get("env") or {})
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    elapsed = time.time() - started

    entries = classify(results, plans)
    order = sorted(plan)
    counts = summarise(entries, order)
    collected = sum(len(entries[name]["cases"]) for name in order if name in entries)
    prestage_why = None if prestage.get("ran") else prestage.get("why")
    not_run = (not_run_text(entries, order, pattern, args.tier, bucket_counts, prestage_why)
               if reports_scope(args) else "")
    not_run_header = (not_run_text(entries, order, pattern, args.tier, bucket_counts, prestage_why,
                                   with_modules=True) if reports_scope(args) else "")
    path = result_path(run_label(args), jobs)
    header = build_header(args, mmdm, stale_reason, jobs, actual_jobs,
                          "%d cases (tier=%s; %d modules)" % (collected, run_label(args), len(plan)),
                          not_run_header, prestage)
    #   PERF 只是**记一笔**：这个列表不进 summarise()、不进 counts、不进退出码的任何一个分支。
    perf = perf_rows(entries, order, perf_target())
    recorder = record_into(ResultRecorder(header), entries, order, prestage, args,
                           actual_jobs, dict(counts, cases=collected), elapsed, perf)
    # 给人看的那份与机器可读的那份都出自这一个记录器 —— 两处各拼一份字符串一定会漂。
    # 人读的那份 = 记录器的前几段（[HEADER] / [RUN] / [STAGE] / [MODULE] / [CASE]）+ 逐模块转录块。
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
            #   声明坏了 => 整个模块记未判定：用例照跑（一条不少），但结论作废并点名是哪一条。
            for problem in entry["declaration_problems"]:
                unknowns.append(("%s (whole module)" % name, problem))
            continue
        for block in entry["blocks"]:
            if block["status"] == "drift":
                for problem in block["drift"]:
                    unknowns.append(("%s (block %s)" % (name, block["block"]), problem))
                continue
            if block["status"] in ("unknown", "mismatch", "unattributed"):
                #   点名读的是 block_note() —— 与转录里的逐条点名、[CASE] 行上的 reason 同源。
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
    if counts["fail"] or counts["error"] or counts["unknown"]:
        return 1
    return 0


def summarise(entries, order):
    """五个计数**只**从 module_account() 那一份账里数出来 —— [CASE] 行读的也是它。

    「按 [CASE] 行 grep 失败会漏」这件事只能有一个修法：**一处分账**。两边各数一遍一定会漂，
    而漂的就是「[RUN] 说 fail=1，文件里 2365 条 [CASE] 行却 0 条 status=fail」。
    """
    #   判决的取值只有这一份（run_all_report.COUNTED_STATUSES）：计数与 [CASE] 行的 status= 同源。
    counts = {status: 0 for status in COUNTED_STATUSES}
    for name in order:
        entry = entries.get(name)
        if entry is None:
            #   一块结果都没交回来：这个模块**一条用例的名字都没有**，没有行能承载它 ⇒ 记一条
            #   未判定（整跑照旧红），不然它会悄悄绿掉。
            counts["unknown"] += 1
            continue
        over = cold_start_over_budget(entry)
        if over:
            #   冷启次数是被判出来的：超预算 ⇒ 这一模块的结论**作废**（整片记未判定），不是「记一笔」。
            entry["cold_start_problems"] = over
        account = module_account(entry)
        for row in account["rows"]:
            if row["status"] in counts:
                counts[row["status"]] += 1
        #   结论作废、却连一条用例的名字都没有的那几块：没有行能承载，单独记一条未判定。
        counts["unknown"] += account["orphans"]
    return counts


def short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs):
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
               ("utc", utc_stamp()), ("load", load_premise()),
               ("perf-target", perf_target_text()),
               ("prestage", "failed => short-circuiting the whole run"), ("prestage-command", prestage.get("command")),
               ("collected", "0 cases (tier=%s; none of the %d modules ran)" % (run_label(args), len(plan)))]
    #   射程自报按模式分：不报的模式下连这一格也不出现（短路的「全都没跑」不是射程自报，但也一样别留）。
    if reports_scope(args):
        header.append(("not-run", "everything not run (the packaging prestage failed): %s" % prestage.get("command")))
    header.append(("compare", "nothing to compare this time: the prestage failed, not a single module ran"))
    # 短路的那一次也要有**同样的形状**：整跑耗时、前置阶段耗时（它跑了，且失败了）都进文件。
    recorder = ResultRecorder(header)
    recorder.record_run(tier=run_label(args), jobs=actual_jobs,
                        elapsed=float(prestage.get("elapsed") or 0.0), cases=0,
                        passed=0, failed=0, errored=0, skipped=0, unknown=0)
    recorder.record_stage(name="package", ran=True, rc=prestage.get("rc"),
                          elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"), why=None)
    recorder.attach_transcripts([stage_lines(prestage, True)], [])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")
    print("[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
          % (run_label(args), actual_jobs, args.pattern or DEFAULT_PATTERN, prestage.get("elapsed") or 0.0, 0))
    print("[RESULT] passed 0, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file);"
          " not run everything (the packaging prestage failed: rc=%s)" % prestage.get("rc"))
    print("[FILE] %s (full result: one line per case [CASE], per-module [MODULE], whole-run [RUN], "
          "prestage [STAGE], and the tracebacks plus the per-item skip reasons, sorted by module name)" % path)
    print("[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line)" % jsonl_path(path))
    print("[ERROR] packaging prestage: rc=%s, command %s" % (prestage.get("rc"), prestage.get("command")))
    return 1


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)


if __name__ == "__main__":
    sys.exit(main())
