#!/usr/bin/env python3
"""测试入口：按档位 / pattern 收集 tests/test_*.py，一个块一个进程地跑，汇总成一份结果。

这个文件是入口与整跑编排；构建图守卫、收集、块声明、worker、记录器、整跑锁各自住在
run_all_*.py 里。那些名字在这里原样再导出，所以 `import run_all` 看到的表面与拆分之前一样。

退出码（**票 load/03**；表的唯一实现在 run_all_collect 里，入口点 mise-tasks/test.py 读的也是它）：

    0  绿
    1  **产品被判为否**（有 fail / error）
    2  拒跑（名单坏了 / 陈旧二进制 / 锁被占 / 参数不对 / 默认 pattern）
    3  **这一次没有判定**：没有 fail / error 而有 unknown；问不到构建图；打包前置阶段失败短路
       （一个模块都没跑 —— 它也只**没有判定**，不借产品红那个码）

一次「没人判定过」与一次「判定为否」从前在码上长得一模一样（unknown 骑在 1 上），读码的人分不出
来；结果文件头部的 verdict = 那一格与这个码同源（run_verdict）。
"""
import argparse
import os
import shlex
import subprocess
import sys
import threading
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
    NARROW_PATTERN_EXAMPLE,
    PACKAGE_STAGE_CONSUMERS,
    PACKAGE_STAGE_ENV,
    PACKAGE_ZIP_ENV,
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
    clear_block_scene,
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
from run_all_subtree import BLOCK_JOB_ENV, BlockSubtree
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
        #   前置阶段**没有自己的界**（本票）：整跑只剩停滞检测一道界，那道界判的是块之间有没有
        #   新块启动 —— 打包是任何块启动之前的事，所以这里不设第二道墙钟界。
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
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


class StallWatch(object):
    """整跑里**唯一**那道防卡死的界：判「整跑有没有在推进」，不判「这一块花了多久」。

    计时器只有一个，**复位条件只有一条：一个新块启动**（那个块的进程真的起来的那一刻）。它不向块
    询问、不读块写的任何产物、也不给块单独计时 —— 监控面就这么小：没有任何新块启动已经满 limit 秒
    ⇒ 杀掉**当时所有还在运行的块**，并给每一块留下一句判词（调用方把整块记未判定）。

    为什么这个数与负载无关：它量的是「离上一次新块启动有多久」。机器一忙，块与块一起慢，而块与块
    之间的**启动**照样一次次把它清零；只有整跑真的不再推进（没有任何一块能跑完）时它才到界。

    clock / poll 是给自检档那条反证留的口子：判据要一个**不取真时钟**的驱动来钉「复位只看新块启动」
    这条规则本身（真接线由端到端那条反证钉）。缺省就是真钟与按 limit 算出来的轮询间隔。
    """

    def __init__(self, limit, clock=None, poll=None):
        self.limit = float(limit)
        self.clock = clock or time.monotonic
        self.poll = float(poll) if poll else max(0.05, min(1.0, self.limit / 10.0))
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.last_start = self.clock()
        self.live = {}        # 块 -> 那个块的进程
        self.killed = {}      # 块 -> 它为什么被杀（判词；交回一次就消掉）

    def block_started(self, key, process):
        """一个新块启动 —— **这是唯一的复位条件**。"""
        with self.lock:
            self.last_start = self.clock()
            self.live[key] = process

    def block_finished(self, key):
        with self.lock:
            self.live.pop(key, None)

    def take_note(self, key):
        """这一块是不是被这道界杀掉的；是就把判词交回去（读一次就消掉）。"""
        with self.lock:
            return self.killed.pop(key, None)

    def overdue(self):
        """到界了：杀掉**当时所有还在运行的块**并交回判词；没到界交回 None。

        没有还在运行的块时不判：没有块可杀，而「整跑还在不在推进」也无从谈起。
        """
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
                process.kill()
            except OSError:
                pass
        return note

    def guard(self):
        """看门线程：隔 poll 看一眼。

        这正是「机器那一半可以读时间，但读数不许变成判决」的那一半：它读到的两个时刻只用来判
        「有没有新块启动」，与任何一块自己的耗时无关。
        """
        while not self.stopping.wait(self.poll):
            self.overdue()

    def stop(self):
        self.stopping.set()


def run_one_block(watch, slot, item, index, total, plans, sources, args, mmdm, foreign, handoff, run_token):
    """派发**一个块**：一个块 = 一个进程（未声明的模块 = 一块，所以执行行为逐字不变）。

    这里**没有块级超时**：整跑只剩 watch 那一道具名的停滞检测。它到界时会把当时还在跑的块一起杀掉，
    被杀的那几块由它交回一句判词，调用方据此把整块记未判定。

    父进程这一侧只做两件事：**交给块它自己那两个落点**（唯一那个 scratch 根下的现场与转录），
    以及**在块结束之后把它们收回来**。它不向块问任何事 —— 「这块死在哪一例」是块**自己边跑边
    写下**的，所以即使它被硬杀，答案也在磁盘上。
    """
    name = item["module"]
    scene_path, transcript_path = block_scene_paths(slot, name, item["block"])
    #   派发之前把这块的落点清空：上一趟同名的那两个文件绝不能当成这一趟的现场。
    clear_block_scene(scene_path)
    #   --pattern 传**解析后的**那个（用户没给就是默认串），pattern 覆盖时多传一个隐藏参数。
    #   规划**只做一次**（就是父进程这一趟）：块这一侧只拿到「它自己是谁」与**父进程规划所依据的那批
    #   源码摘要**，不再把整个档的划分重算一遍（那件事每块 0.48 s，答案父进程已经有了 —— ADR-0027
    #   那一节）。sources 对不上，块自己会红并点名。
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm, "--pattern", args.pattern or DEFAULT_PATTERN, "--tier", args.tier,
            "--_shard", "%d/%d" % (index, total),
            "--_module", name,
            "--_block", item["block"],
            "--_declared", "1" if item["declared"] else "0",
            "--_fp", (plans.get(name) or {}).get("digest") or "",
            "--_sources", sources,
            "--_report", scene_path, "--_run", run_token]
    if args.pattern is not None:
        argv.append("--_pattern-override")
    #   这一块的**子树**（它 + 它起的窗口）从这里起归整跑管：作业对象的名字交给块，块自己按
    #   名字核对（见 run_all_subtree、tests/run_all_worker.py 那行 [SUBTREE] 自报）。
    tree = BlockSubtree(index, name, item["block"], run_token)
    env = dict(os.environ)
    env["MMDM_EXE"] = mmdm
    env[BLOCK_JOB_ENV] = tree.job_name
    # 前置阶段打好的包就这样交给子进程：子进程只读它，不再各打一份。
    env.update(handoff or {})
    if foreign:
        env[FOREIGN_ENV] = os.pathsep.join(foreign)
    started = time.time()
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        rc, captured = None, "cannot run it: %s" % exc
    else:
        #   块一起来就把它挂上去（并对核）：从这里往后它起的一切（窗口就在里面）都在这棵树里。
        #   挂不上不静默 —— 块自己那行 [SUBTREE] 与收尾那几行都会点名。
        tree.hold(proc)
        #   新块启动：停滞检测的**唯一**复位点就在这一句上（那个进程真的起来了）。
        watch.block_started(index, proc)
        try:
            out, err = proc.communicate()
        finally:
            watch.block_finished(index)
            #   **收整棵的唯一一处**（本票）：正常结束、被停滞检测杀掉、块自己崩掉、以及下面
            #   任何异常都从这一句出去；整跑自己被硬杀时这一句跑不到，那时走的是内核关句柄
            #   那一条路（整跑一死，它手里那个作业对象就没有句柄了 ⇒ 内核把这棵树一起收走）。
            for line in tree.release():
                print(line, file=sys.stderr)
        #   **两股输出都收**（今天只留 stderr 的最后一行、stdout 从来没用）：用例跑起来之后块的输
        #   出走它自己的转录，而**死在用例之外**的那些块（连清单都没交回来）就只剩这里这一份。
        rc, captured = proc.returncode, (out or "") + (err or "")
    report = read_report(scene_path) or {}
    stale_scene = None
    if report and report.get("run_token") != run_token:
        #   **指针不许撒谎**：磁盘上那一份不是这一趟写的（上一趟留下的 / 别的东西占着那个名字）。
        #   把它当成这一块的账就是一条**假绿** —— 那个块的用例会被拿着别人那一趟的判决算成通过。
        #   于是一律不认：这一块按「什么都没交回来」记（未判定），并把这件事**点名**。
        stale_scene = ("the scene on disk at %s was written by another run (its run token is %r, this"
                       " run's is %r) => it is not this block's account, so this block handed back nothing"
                       % (scene_path, report.get("run_token"), run_token))
        report = {}
    stall = watch.take_note(index)
    if stall and rc == 0 and report.get("status") == "done":
        #   它赶在刀落下之前交了账：那一块按它**自己**的账算，不留一句已经被证伪的判词。
        stall = None
    #   死掉的块：把它那一份现场**读回来**（转录的尾部 + 落点）。活着的块什么都不用读 —— 它的账
    #   在 report 里，而它的转录早就并进交回的那份 report 了。
    dead = block_is_dead(rc, report)
    return {"module": name, "block": item["block"], "slot": slot, "rc": rc,
            "tail": _tail_line(captured), "output": tail_lines(captured),
            "report": report, "elapsed": time.time() - started, "pid": report.get("pid"),
            "transcript": transcript_path if os.path.isfile(transcript_path) else None,
            "transcript_tail": read_tail(transcript_path) if dead else [],
            "stale_scene": stale_scene,
            "stalled": stall, "planned_cases": list(item["cases"]) if item["cases"] is not None else None}


def run_token():
    """这一趟整跑的**身份**：块写下的现场带着它，父进程只认带着它的那一份。

    为什么需要它：现场那个落点的名字是「序号 + 模块 + 块名」，同一个 checkout 里连着跑两趟就会撞上
    同一个名字；而块交回它那份账的**唯一**通道就是那个文件 —— 一份上一趟留下的现场被当成这一趟的账，
    就是一条**假绿**（那些用例会拿着别人那一趟的判决算成通过）。清空落点（clear_block_scene）是
    第一道防线，它挡不住「那个名字被别的东西按着、删不掉」的情形，所以这里再加一条**不靠文件操作
    成功**的判据：这份现场是不是**这一趟**写的。

    pid 让人一眼看得出是谁，随机那半截保证「同一个 pid 的两趟」也不会撞（进程号会被系统回收）。
    """
    return "%d-%s" % (os.getpid(), os.urandom(4).hex())


def schedule(items, plans, sources, args, mmdm, foreign, jobs, handoff):
    """块是同一个工作池里的任务：峰值并发仍然 <= -j，而块数由**声明**固定、不跟随 -j。

    动态领取（谁空谁领下一个）：提交次序 = 模块名 + 块序，结果按提交次序收，
    所以「完成次序」不会漏进任何产物。

    池子旁边只有一件事在看：**停滞检测** —— 整跑里唯一那道防卡死的界（没有第二道）。
    """
    if not items:
        return []
    token = run_token()
    watch = StallWatch(stall_timeout())
    guard = threading.Thread(target=watch.guard, name="stall-guard", daemon=True)
    guard.start()
    try:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = []
            for index, item in enumerate(items, start=1):
                futures.append((pool.submit(run_one_block, watch, index, item, index, len(items), plans,
                                            sources, args, mmdm, foreign, handoff, token), item))
            return [future.result() for future, _item in futures]
    finally:
        watch.stop()
        guard.join()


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
        return RUN_EXIT_REFUSED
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
    ap.add_argument("--_module", default=None,
                    help=argparse.SUPPRESS)   # 这一块是哪个模块的（父进程说，块自己核对它在这档的名单里）
    ap.add_argument("--_block", default=None, help=argparse.SUPPRESS)
    #   父进程把这一项当成「声明了块」还是「整模块一块」：声明坏了的模块照旧整块跑，块这一侧于是
    #   不必再问一遍它自己的声明（那一条裁决属于父进程）。
    ap.add_argument("--_declared", default="0", help=argparse.SUPPRESS)
    #   规划所依据的那批源码的摘要：块起来时自己再算一遍，对不上就红并点名（ADR-0027）。
    ap.add_argument("--_sources", default=None, help=argparse.SUPPRESS)
    #   这一趟整跑的身份：块把它写进自己那份现场，父进程只认带着它的那一份（见 run_token）。
    ap.add_argument("--_run", default=None, help=argparse.SUPPRESS)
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
    """判据的宿主分布那两张表的那条判定（表本身住在 window_ledger，形状与 registry_problems 同族）。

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
        return RUN_EXIT_REFUSED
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
        return RUN_EXIT_REFUSED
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
    #   **问不到构建图 ≠ 图不可用**（票 load/03）。这一跑的前提取不到：被测的 exe 是不是这次配置的
    #   产物、比不比它的构建输入旧。它既不是「证明陈旧」（下面那段：拒跑，rc=2），也不是「证明了
    #   新鲜」——不许静默走保守模式（守卫失去牙 = 可能假绿）。所以它是**具名的未判定**：一句自己的
    #   判词（理由 + 试过的每一条路径）+ 整跑自己那个「没产出判定」的码。
    #   --allow-stale-binary 是唯一放行的口子（与陈旧那一次同形：人明确说了「我知道我在干什么」）。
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
            #   拒跑是**第三种形状**（证明陈旧 / 名单坏了 / 锁被占 / 参数不对 / 默认 pattern），
            #   不是「没产出判定」：这一跑知道了一件事，只是它不许在这一跑里判产品。
            return RUN_EXIT_REFUSED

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
    #   规划所依据的那批源码（名字 + 字节数 + mtime）：每条块起来时自己再算一遍，对不上就红并点名。
    #   这就是「每块重算一遍整档划分」那道核对的替代品（ADR-0027：同一个问题，代价便宜一个数量级）。
    sources = sources_digest(base)
    jobs = default_jobs() if args.jobs is None else args.jobs
    actual_jobs = max(1, min(jobs, len(items) or 1))

    #   射程自报按模式分：自检档与 pattern 覆盖是显式窄跑，一个桶都不报（也就不必去数）。
    buckets = uncollected_buckets(pattern, args.tier) if reports_scope(args) else []
    bucket_counts, _bucket_error = ({}, None) if not buckets else count_worker(
        [module for _name, modules, _hint in buckets for module in modules])

    prestage = pre_stage(plan)
    if prestage.get("fatal"):
        return short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs, stale)

    started = time.time()
    #   一块一份现场（唯一那个 scratch 根下）**不在整跑结束时删掉**：它就是给「这一块怎么死的」
    #   留的现场，整跑只收它、不拥有它。
    results = schedule(items, plans, sources, args, mmdm, foreign, actual_jobs, prestage.get("env") or {})
    elapsed = time.time() - started

    entries = classify(results, plans)
    order = sorted(plan)
    counts, accounted = summarise(entries, order)
    #   头部那一格说的是**收集到的用例名**（它答的是「这一趟收了什么」）；[RUN] 的 cases= 说的是
    #   **这份账持有多少条**（它答的是「这一趟判了什么」）。两者只在一种情况下不同：有块连用例清单
    #   都没交回来 —— 那时账上多一条没有名字的未判定（票 load/03），而它没有名字可收。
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
                          #   **这一次产出了什么**（票 load/03）：与下面那个退出码同源（run_verdict）。
                          verdict=run_verdict(counts),
                          #   身份那几格：这一趟是谁（run_id 取自**真的写了那个文件**的那个路径，
                          #   不另算一遍 —— 另算一遍要再取一次 UTC 戳，跨过一秒就是另一趟的名字了）
                          #   与那份 exe 当时是不是陈旧的（散文那一格照旧在，这一格是它的机器形态）。
                          run_id=run_id_of(path), stale_binary=bool(stale))
    #   PERF 只是**记一笔**：这个列表不进 summarise()、不进 counts、不进退出码的任何一个分支。
    perf = perf_rows(entries, order, perf_target(args.tier))
    #   同一通道的第二个生产者：整趟的工作量与它在 -j 之下的下限（see perf_run_row）。它与上面那一行
    #   一样只是**记一笔**：不进 counts、不进退出码。
    perf_run = perf_run_row(entries, order, actual_jobs)
    recorder = record_into(ResultRecorder(header), entries, order, prestage, args,
                           actual_jobs, dict(counts, cases=accounted), elapsed, perf, perf_run)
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
    #   **整跑的退出码表**（唯一一份实现住在 run_all_collect：入口点 mise-tasks/test.py 读的就是它）。
    #   判决那一格（头部的 verdict =）与这个码**同源**（run_verdict）：
    #     * 有 fail / error ⇒ 产品被判为否（1）；
    #     * 没有 fail / error 而有 unknown ⇒ 这一次**没产出判定**（3）—— 以前它骑在 1 上，与一次
    #       产品红长得一模一样，读码的人分不出「没人判定过」与「判定为否」；
    #     * 都没有 ⇒ 绿（0）。
    verdict = run_verdict(counts)
    if verdict == RUN_VERDICT_PRODUCT_RED:
        return RUN_EXIT_PRODUCT_RED
    if verdict == RUN_VERDICT_NO_VERDICT:
        return RUN_EXIT_NO_VERDICT
    return RUN_EXIT_OK


def summarise(entries, order):
    """-> (五个计数, 这份账持有多少条)：**只看 module_account() 那一份账** —— [CASE] 行读的也是它。

    「按 [CASE] 行 grep 失败会漏」这件事只能有一个修法：**一处分账**。两边各数一遍一定会漂，
    而漂的就是「[RUN] 说 fail=1，文件里 2365 条 [CASE] 行却 0 条 status=fail」。

    第二个返回值是 [RUN] 的 cases=：它以前是「收集到的用例名之和」，那条路在「块连清单都没交回来」
    时记账不闭合（cases=0 而 unknown=1）。现在它就是**账上的行数** —— 每一条被数出来的判决都有
    它自己的一行（连丢掉清单的那一块也有，见 module_account），于是两者在结构上对得上。
    """
    #   判决的取值只有这一份（run_all_report.COUNTED_STATUSES）：计数与 [CASE] 行的 status= 同源。
    counts = {status: 0 for status in COUNTED_STATUSES}
    accounted = 0
    for name in order:
        entry = entries.get(name)
        if entry is None:
            #   今天不可达：classify 为每个计划过的模块都造一份账（module_that_handed_back_nothing）。
            #   真发生了也记一条未判定（整跑照旧红），只是那一趟 cases= 会与计数差一条 —— 所以这条
            #   路不许悄悄变成常态，它的不变量由 classify 那一侧保证。
            counts["unknown"] += 1
            continue
        over = cold_start_over_budget(entry)
        if over:
            #   冷启次数是被判出来的：超预算 ⇒ 这一模块的结论**作废**（整片记未判定），不是「记一笔」。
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
               #   短路那一跑产出了什么：一个模块都没跑、没判过任何东西（它自己的那个取值）。
               ("verdict", RUN_VERDICT_NOTHING_RAN),
               ("collected", "0 cases (tier=%s; none of the %d modules ran)" % (run_label(args), len(plan)))]
    #   身份那几格与正常那一趟**同一份实现**：短路写下的也是一份读数，它照样要说清自己是谁、
    #   在哪棵树的哪个 commit 上跑的（那几格缺了，读的人就只能去问那棵树今天是什么样子）。
    header += identity_cells(run_id_of(path), mmdm, bool(stale))
    #   射程自报按模式分：不报的模式下连这一格也不出现（短路的「全都没跑」不是射程自报，但也一样别留）。
    if reports_scope(args):
        header.append(("not-run", "everything not run (the packaging prestage failed): %s" % prestage.get("command")))
    header.append(("compare", "nothing to compare this time: the prestage failed, not a single module ran"))
    # 短路的那一次也要有**同样的形状**：整跑耗时、前置阶段耗时（它跑了，且失败了）都进文件。
    recorder = ResultRecorder(header)
    #   短路那一跑的判决值是**它自己的**一个取值（"nothing-ran"）：一个模块都没跑、没判过任何东西。
    #   它的退出码今天是 1（不进这一票的射程：那条判据不在本票的文件里），而这一格说的是事实。
    recorder.record_run(tier=run_label(args), jobs=actual_jobs,
                        elapsed=float(prestage.get("elapsed") or 0.0), cases=0,
                        verdict=RUN_VERDICT_NOTHING_RAN,
                        passed=0, failed=0, errored=0, skipped=0, unknown=0)
    #   短路的那一趟也有**同样的形状**：一块都没跑 ⇒ 工作量是 0、块数是 0（那一行照旧在）。
    recorder.record_perf_run(**perf_run_row({}, [], actual_jobs))
    recorder.record_stage(name="package", ran=True, rc=prestage.get("rc"),
                          elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"), why=None)
    recorder.attach_transcripts([stage_lines(prestage, True)], [])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")
    print("[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
          % (run_label(args), actual_jobs, args.pattern or DEFAULT_PATTERN, prestage.get("elapsed") or 0.0, 0))
    #   短路这一跑的 [RESULT] 也说「这一次没有判定」——与那个码、与文件头那一格（verdict = nothing-ran）
    #   说的是同一件事（票 load/03：一个只看这一行的人也不该读成「产品被判为否」）。
    print("[RESULT] passed 0, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file);"
          " not run everything (the packaging prestage failed: rc=%s); this run produced no verdict: not a"
          " single case was judged" % prestage.get("rc"))
    print("[FILE] %s (full result: one line per case [CASE], per-module [MODULE], whole-run [RUN], "
          "prestage [STAGE], and the tracebacks plus the per-item skip reasons, sorted by module name)" % path)
    print("[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line)" % jsonl_path(path))
    print("[ERROR] packaging prestage: rc=%s, command %s" % (prestage.get("rc"), prestage.get("command")))
    #   短路这一跑走的是**没产出判定**那个码（3），不是产品红那个（1）：前置阶段跑了、它失败了，
    #   而**没有一条用例被判定过**——文件头那一格说的也是事实（verdict = nothing-ran）。一次
    #   「没人判定过」与一次「判定为否」在码上分得开，正是这一票要的那件事；一个只看退出码的
    #   调用者不该被告知「产品红了」。它也不是拒跑（2）：这一跑**跑了**它的前置阶段，结论是
    #   「这一次没有判定」。
    return RUN_EXIT_NO_VERDICT


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)


if __name__ == "__main__":
    sys.exit(main())
