#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bench 的 runner：把 `benchmarks/` 下声明的待测项**严格串行**地跑一遍，留一次跑的读数。

它就是里那条「安静括号」：待测项之间**不并行**（bench 自己就是那个括号，快档 / 全档的
调度一个字不动），**一条待测项一个子进程**，崩了只作废它自己。这个 runner 里没有任何一行是判决
（计时判据是别的票搬进来的事）：绝对量级的读数只记不判。

**前提是硬的、身份是软的**）：机器前提缺一格 ⇒ 这一跑**拒绝开始**（什么都不量、不进读数、
不写结果文件，判词点名缺的是哪一格、该给什么）；一条待测项自己的身份（逐字命令行 / 哪一份预览 /
世界从哪一帧起）缺了 ⇒ 那条读数**进文件但标 invalid** 并带上为什么，同跑其余照出。

**[ITEM] 那一行永远是一行** —— 红了也一样：invalid= 折成一行（换行折成 " | "，带长度上限），完整
traceback 走 [TRANSCRIPT] 块。一条待测项一行是这份文件的形状，而**红的那一跑**正是最需要按这个形状
读它的时候。交回读数的条目标 status=measured（invalid= 说这条读数能不能用）；一条读数都没交回的
（崩了 / 超时）标 status=void，它那一段的 start_ms / end_ms / elapsed 照旧在行里，它崩之前打印过
什么、抛在哪一帧，在转录块里读得到。

命令行（本文件就是唯一的入口；`mise run bench` 只是它的外壳，见 mise-tasks/bench.py）：

    --mmdm EXE      被量的那份二进制（它的 sha256 是文件头的一格前提）
    --results DIR   两份结果落在哪儿（默认 <repo>/build/bench-results）
    --label TEXT    结果文件名里那个标签（默认 bench）
    --cpu N         这一跑钉在第几个核上（默认 0；runner 钉自己，子进程继承亲和性；-1 = 不钉）
    --list          只列收集到的待测项就退出（不跑、不写文件）
    -h | --help     这段用法

退出码是** bench 自己那一段**（与测试入口的 0..6 不是一套语义：「前提缺」与「条目没读数」与
「登记表坏了」必须分得开）：

    0  绿：收齐了，每一条都有一条有效读数
    10 机器前提缺一项 ⇒ **拒绝跑**：什么也不量、不进读数、不写结果文件（判词逐格点名缺的是
       哪一格、该给什么）
    11 一条待测项没交回读数（它崩了 / 超时 / 答案里没有 duration_ms）⇒ 那一条作废（void），整跑红
    12 一条待测项的**身份**缺了或与它的声明对不上（逐字命令行 / 哪一份预览 / 世界从哪一帧起）
       ⇒ 那条读数标 invalid 并带上为什么，同跑其余照出
    13 声明登记表坏了（一条都没收到 / 名字重了 / 有标记没声明 / 有声明没标记）
    14 本 runner 自己的参数被点名拒绝
"""
import argparse
import fnmatch
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BENCH_DIR = os.path.join(ROOT, "benchmarks")
for _path in (HERE, ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import premises  # noqa: E402 —— 机器前提只有那一份实现
import registry  # noqa: E402 —— 待测项的声明与收集只有那一份实现
import report as bench_report  # noqa: E402 —— 两份产物同源的那一个记录器

#: 默认的被量二进制与默认的结果目录。参数默认值在这里只出现一次，判据与入口都不抄第二份。
DEFAULT_EXE = os.path.join(ROOT, "build", "mmdm.exe" if os.name == "nt" else "mmdm")
DEFAULT_RESULTS = os.path.join(ROOT, bench_report.RESULTS_DIRNAME)
DEFAULT_LABEL = "bench"

#: 一条待测项的子进程等多久（与 tests/run_all_collect.py 的 STALL_TIMEOUT_ENV / PERF_TARGET_ENV 同类：
#: 判据要能把它调小才测得了「超时」那一档，不许为了测它真等 15 分钟）。
ITEM_TIMEOUT_ENV = "MMDM_BENCH_ITEM_TIMEOUT"
ITEM_TIMEOUT_SECONDS = 900

#: 子进程交回读数的那一行（父进程只认这一行；与 tests/run_all_plan.py 的 [PLAN] 同一族）。
ITEM_LINE = "[BENCH-ITEM]"

EXIT_OK = 0
EXIT_PREMISE_MISSING = 10
EXIT_ITEM_VOID = 11
EXIT_ITEM_INVALID = 12
EXIT_REGISTRY_BROKEN = 13
EXIT_BAD_ARGUMENTS = 14

#: 这一段是入口（mise-tasks/bench.py）与本 runner 共用的**同一份声明**：入口把 10..14 原样转交，
#: 于是「前提缺 / 条目没读数 / 登记表坏了」在两条命令行上是同一个码。两处各自抄一份就会漂。
BENCH_EXIT_SEGMENT = ((EXIT_PREMISE_MISSING, "a machine premise is missing"),
                      (EXIT_ITEM_VOID, "a benchmark item handed back no reading"),
                      (EXIT_ITEM_INVALID, "an item's identity is missing or disagrees with its declaration"),
                      (EXIT_REGISTRY_BROKEN, "the declaration registry is broken"))

#: 这些前提键**每一跑都要在文件头里**（spec §二）：量不到一格就拒绝跑，一格都不许少。
#: cpu-model 不在表里 —— 它只帮读的人认机器，不是判据要的那一格。
#: exe / exe-sha256 是命令行那一份（--mmdm 那个），window-exe / window-exe-sha256 是窗口那一族
#: 真正被量的那一份：一份 sha 说不清"这些数是谁产的"（见 benchmarks/premises.py 的抬头）。
#: calibration 是这一跑**自己量**的那条标定读数（负载声明退场之后，前提里不再有要人写的一格）：
#: 它只记不判，量与不量得到由它自己的生产者回答。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake",
                "calibration", "exe", "exe-sha256", "window-exe", "window-exe-sha256")

#: 一条待测项的**身份**（答案对象里那四格，spec §二）：逐字命令行 + 哪一份预览 + 世界从哪一帧起。
#: 门的形状只有一条：**这四格在、且非空**。内容是待测项自己的话 —— 一条待测项可以一次跑两条臂，
#: 所以 preview 写成 "real-time + export"、world_frame 写成 "real-time 600 / export 600" 是合法的；
#: runner 不要求单值、不要求数值、不解析内容（逐格的机器面读数在 [READING] 行里）。
#: 缺一个或空串 ⇒ 那条读数进文件但标 invalid 并点出缺的是哪一格（不许当回归依据）。
IDENTITY_KEYS = (("command", "the verbatim command line it ran"),
                 ("preview", "which preview the reading was taken on"),
                 ("world_frame", "which frame of the world it was taken on"),
                 ("start_frame", "which frame the world started from"))

#: 一条读数**是**用哪一份二进制量出来的。可选的：窗口那一族填它（它才知道自己起的是哪个进程），
#: 没填就如实写 "-" —— 不许拿缺省那一份冒充"被量的那一份"。
GUEST_EXE_KEY = "guest_exe"

COMPARE_NOTE = ("nothing to compare this time: bench keeps absolute readings only and judges nothing"
                " against a stored baseline)")

USAGE = """usage: python benchmarks/run_bench.py [--mmdm EXE] [--results DIR] [--label TEXT] [--pattern GLOB] [--list]
   --mmdm EXE       the binary being measured; its sha256 is one premise in the file header
                    (default %s)
   --pattern GLOB   keep only the items the glob matches, written as the item's name, its module, its
                    module file, or module:name (e.g. one_call_cost, one_call_cost.py, 'one_*'): the
                    same narrowing tests get. A glob that matches nothing is refused by name, never
                    run as if it had kept something; leaving it out runs every collected item
   --results DIR    where the two result files land (default %s)
   --label TEXT     the label in the result file name (default %s)
   --list           list the collected benchmark items and exit (nothing runs, nothing is written)
   -h | --help      this text

 exit codes (bench's own segment, not the test entry's 0..6):
   %s
""" % (DEFAULT_EXE, DEFAULT_RESULTS, DEFAULT_LABEL,
       "\n   ".join("%-3d %s" % (code, text) for code, text in BENCH_EXIT_SEGMENT))


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def info(message):
    print("[INFO] " + message, flush=True)


def item_timeout():
    try:
        given = int(os.environ.get(ITEM_TIMEOUT_ENV, ITEM_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        return ITEM_TIMEOUT_SECONDS
    return given if given > 0 else ITEM_TIMEOUT_SECONDS


#: 只看用法，不跑、不写文件（与 mise-tasks/test.py 的 HELP_FLAGS 同族）。
HELP_FLAGS = ("-h", "--help", "/?")


def parse_arguments(argv):
    """-> (kind, payload): kind in {help, run, refuse}.

    --_item <module>:<name> is the hidden half: the parent collects, then hands one item to one
    child process, and the child runs exactly that item (same family as run_all.py's --_shard).
    """
    if any(token.lower() in HELP_FLAGS for token in argv):
        return "help", None
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--mmdm", default=None)
    ap.add_argument("--results", default=None)
    ap.add_argument("--label", default=None)
    ap.add_argument("--pattern", default=None)
    ap.add_argument("--cpu", type=int, default=0)
    ap.add_argument("--list", action="store_true", dest="list_only")
    ap.add_argument("--_item", default=None, dest="one_item")
    try:
        known, extras = ap.parse_known_args(argv)
    except SystemExit:
        return "refuse", ["an argument could not be parsed: %s" % " ".join(argv)]
    if extras:
        return "refuse", ["%r is not an argument of the bench runner (its whole surface is:"
                          " --mmdm EXE --results DIR --label TEXT --pattern GLOB --cpu N --list)"
                          % extras[0]]
    if known.list_only and (known.mmdm is not None or known.results is not None
                            or known.label is not None):
        return "refuse", ["--list only collects and reports the items: it takes no --mmdm /"
                          " --results / --label (nothing is measured, so there is nothing to name)"]
    return "run", known


def item_line(stdout):
    """子进程 stdout 里那一行 [BENCH-ITEM] -> dict（没有就是 None）。"""
    for line in (stdout or "").splitlines():
        if line.startswith(ITEM_LINE + " "):
            try:
                payload = json.loads(line[len(ITEM_LINE) + 1:])
            except ValueError as exc:
                return {"error": "the item child handed back an unreadable %s line (%s): %s"
                                 % (ITEM_LINE, exc, line.strip())}
            return payload if isinstance(payload, dict) else {"error": "the %s line is not an object"
                                                               % ITEM_LINE}
    return None


def run_one_item(entry):
    """一条待测项 = 一个子进程。-> 那一条的读数记录（父进程不 import 任何待测项模块）。"""
    argv = [sys.executable, os.path.join(HERE, "run_bench.py"),
            "--_item", "%s:%s" % (entry["module"], entry["name"])]
    started = time.time()
    start_ms = int(started * 1000)
    timed_out = False
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=item_timeout())
        rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired:
        timed_out, rc, stdout, stderr = True, None, "", ("the item child did not come back within"
                                                         " %d seconds" % item_timeout())
    except (OSError, subprocess.SubprocessError) as exc:
        rc, stdout, stderr = None, "", "cannot run it: %s: %s" % (type(exc).__name__, exc)
    ended = time.time()
    end_ms = int(ended * 1000)
    payload = item_line(stdout)
    record = {"item": entry["name"], "module": entry["module"], "why": entry["why"],
              "command": entry["command"], "declared_at": entry["where"],
              "pid": (payload or {}).get("pid"), "rc": rc,
              "start_ms": start_ms, "end_ms": end_ms, "elapsed": ended - started,
              "readings": 0, "status": "void", "invalid": "", "stdout_tail": _tail_line(stdout),
              "stderr_text": stderr[:STDERR_LIMIT], "guest_exe": "-", "preview": "-",
              "world_frame": "-", "start_frame": "-"}
    if timed_out:
        record["invalid"] = _fold("the item child timed out: %s" % stderr.strip())
        return record
    if payload is None:
        record["invalid"] = _fold("the item child handed back no %s line (rc=%s): %s"
                                  % (ITEM_LINE, rc, _tail_line(stderr) or "(no stderr)"))
        return record
    if payload.get("error"):
        record["invalid"] = _fold(payload["error"])
        return record
    record["pid"] = payload.get("pid")
    record["guest_exe"] = _guest_exe(payload)
    identity, absent = _identity(payload)
    for key, value in identity.items():
        if key != "command":
            record[key] = value
    if identity.get("command"):
        record["ran_command"] = str(identity["command"])
    readings = payload.get("readings")
    if not isinstance(readings, dict) or "duration_ms" not in readings:
        #   一条读数都没有 => 这条作废（void）。它连"读数"都算不上，所以身份那几格不在这里判。
        record["invalid"] = _fold("the item child handed back no duration_ms reading (it ran %r):"
                                  " %s" % (record.get("ran_command") or "-",
                                           payload.get("error") or _tail_line(stderr)
                                           or "(no reason given)"))
        return record
    #   交回了读数 => 这条读数**进文件**（它的那几个数照写）；身份有毛病只是让它被标 invalid。
    record["status"] = "measured"
    record["readings"] = len(readings)
    record["_readings"] = readings
    if absent:
        #   身份是**软**的：这条读数照进文件，但标 invalid 并带上为什么（spec §二）—— 它不许被
        #   当回归依据，而同跑里其余读数一条不少。
        key, what = absent
        record["invalid"] = _fold("missing-premise: the reading declares no %s (%s): an item's"
                                  " identity is those four cells, each present and non-empty, and"
                                  " the item child handed back %r => this reading may not be used"
                                  " as a regression reading" % (key, what, payload.get(key)))
        return record
    if str(record["ran_command"]) != str(entry["command"]):
        record["invalid"] = _fold("the command line it ran is not the one its declaration spells:"
                                  " ran %r, declared %r (%s) => this reading is invalid and may not"
                                  " be used as a regression reading"
                                  % (record["ran_command"], entry["command"], entry["where"]))
        return record
    return record


def _identity(payload):
    """一条待测项的身份（答案对象里那四格）。-> (有身份的几格, 缺的那一格或 None)

    缺的那一格 = (键, 它是什么)：那一句按这两样点名，读的人不必猜。判的只有"在不在、空不空"：
    值是什么形状由待测项自己说（两条臂一条读数也合法），**不许**在这里解析或拍平它。
    """
    present = {}
    for key, what in IDENTITY_KEYS:
        value = payload.get(key)
        if value is None or not str(value).strip():
            return present, (key, what)
        present[key] = value
    return present, None


def _guest_exe(payload):
    """这条读数是用哪一份二进制量出来的（可选那格）。没填就写 "-"：缺省那一份不许冒充它。"""
    value = payload.get(GUEST_EXE_KEY)
    return value.strip() if isinstance(value, str) and value.strip() else "-"


#: invalid= 那一格的长度上限：它必须是一行，而一行不能是一整段 traceback（完整的那一段在
#: [TRANSCRIPT] 块里）。超过就截断并指路。
INVALID_LIMIT = 400

#: 一条待测项的子进程 stderr 进 [TRANSCRIPT] 的上限（红了的时候它带着完整 traceback）。
STDERR_LIMIT = 4000


def _fold(text, limit=INVALID_LIMIT):
    """一段可能是多行的判词 -> **一行**：换行折成 " | "，连续空白收紧，再套长度上限。

    为什么必须折：结果文件的形状是"一条待测项一行"（[ITEM] 行），而**红的那一跑**正是最需要
    按这个形状读它的时候 —— 一整段 traceback 塞进 invalid= 会把那一行摊成十行。
    """
    parts = [part.strip() for part in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
             if part.strip()]
    folded = " | ".join(" ".join(part.split()) for part in parts)
    if len(folded) > limit:
        folded = folded[:limit] + "... (the whole thing is in the [TRANSCRIPT] block)"
    return folded


def _tail_line(text, lines=6):
    kept = [line for line in (text or "").splitlines() if line.strip()]
    return " | ".join(kept[-lines:])


def item_main(module_name, item_name):
    """子进程那一半：跑**一条**待测项，把它的读数逐字交回父进程。

    这里 import 待测项模块 —— 收集（父进程）不 import，跑（子进程）必须 import，与
    tests/run_all.py 的 worker 同一条纪律：崩了只毁掉这一个子进程。
    """
    try:
        module = __import__(module_name)
    except Exception as exc:  # noqa: BLE001 —— import 不了也是结论（点名它，不带崩父进程）
        _say({"item": item_name, "module": module_name, "pid": os.getpid(),
              "error": "cannot import the item module %s (%s: %s)"
                       % (module_name, type(exc).__name__, exc)})
        return EXIT_ITEM_VOID
    declared = getattr(module, registry.BENCH_ITEMS_NAME, None) or ()
    chosen = None
    for entry in declared:
        if isinstance(entry, dict) and entry.get("name") == item_name:
            chosen = entry
            break
    if chosen is None:
        _say({"item": item_name, "module": module_name, "pid": os.getpid(),
              "error": "%s declares no item named %r (it declares: %s)"
                       % (module_name, item_name,
                          ", ".join(str(item.get("name")) for item in declared
                                    if isinstance(item, dict)) or "(nothing)")})
        return EXIT_ITEM_VOID
    started = time.time()
    try:
        outcome = chosen["run"]()
    except Exception as exc:  # noqa: BLE001 —— 待测项崩了也是结论：只作废它自己
        import traceback
        #   完整的那一段走 **stderr**（父进程逐行放进 [TRANSCRIPT] 块）；交回父进程的那一句只留
        #   "谁、什么异常、它说的第一句" —— [ITEM] 行必须是一行，红了也一样。
        traceback.print_exc()
        _say({"item": item_name, "module": module_name, "pid": os.getpid(),
              "error": "%s raised %s: %s" % (item_name, type(exc).__name__, exc)})
        return EXIT_ITEM_VOID
    if not isinstance(outcome, dict):
        _say({"item": item_name, "module": module_name, "pid": os.getpid(),
              "error": "%s returned a %s, not the reading object this runner expects"
                       % (item_name, type(outcome).__name__)})
        return EXIT_ITEM_VOID
    #   这一条待测项自己的墙钟（起一个子进程、起窗口、装会话、发那一条命令）也是一条读数：
    #    守的「固定开销」量的正是它。它由 runner 在这里量，不要求待测项自己再量一遍。
    bracket_ms = (time.time() - started) * 1000.0
    if not isinstance(outcome.get("readings"), dict):
        outcome["readings"] = {}
    outcome["readings"]["bracket_ms"] = round(bracket_ms, 3)
    outcome.update({"item": item_name, "module": module_name, "pid": os.getpid(),
                    "bracket_ms": round(bracket_ms, 3)})
    _say(outcome)
    return EXIT_OK


def _say(payload):
    print(ITEM_LINE + " " + json.dumps(payload, ensure_ascii=False), flush=True)


#   The four spellings of one item a glob may name it by: the name it is declared with, its module, the
#   module file, and module:name (the same pair the hidden --_item takes).
def the_names_of(entry):
    return (entry["name"], entry["module"], entry["module"] + ".py", "%s:%s" % (entry["module"], entry["name"]))


def item_matches(pattern, entry):
    return any(fnmatch.fnmatchcase(candidate, pattern) for candidate in the_names_of(entry))


def keep_the_pattern(collected, pattern):
    """-> (留下的条目, 拒绝的话或空串)。一个都没留下是参数问题：不许把它当「跑了」交差。"""
    if not pattern:
        return collected, ""
    kept = [entry for entry in collected if item_matches(pattern, entry)]
    if kept:
        return kept, ""
    return [], ("--pattern %r matches no collected benchmark item (collected: %s)"
                % (pattern, ", ".join(entry["name"] for entry in collected)))


def list_main(collected, pattern=None):
    """收集到的待测项逐条列出来（不跑、不写文件）。-> 退出码。"""
    for entry in collected:
        print("[ITEM] %s (%s) -- %s" % (entry["name"], entry["module"], entry["why"]))
        print("[ITEM]   command: %s" % entry["command"])
        print("[ITEM]   declared at %s" % entry["where"])
    kept = "%d benchmark item(s)" % len(collected)
    if pattern:
        kept = "%d benchmark item(s) of the %r pattern" % (len(collected), pattern)
    print("[INFO] %s collected from %s"
          % (kept, os.path.join(ROOT, registry.BENCH_DIRNAME)))
    return EXIT_OK


def collect_items():
    """收集 + 登记表校验。-> (收集到的条目, 退出码)。"""
    collected, _items, problems = registry.collected_items(ROOT)
    problems = problems + registry.registry_problems(_items)
    if problems or not collected:
        for problem in problems:
            fail("the declaration registry is broken: %s" % problem)
        if not collected:
            fail("the declaration registry is broken: no benchmark item was collected at all"
                 " (%s declares nothing with a %s marker)"
                 % (os.path.join(ROOT, registry.BENCH_DIRNAME), registry.BENCH_ITEM_MARK))
        return [], EXIT_REGISTRY_BROKEN
    return collected, EXIT_OK


def whole_run(args):
    collected, rc = collect_items()
    if rc != EXIT_OK:
        return rc
    collected, refused = keep_the_pattern(collected, args.pattern)
    if refused:
        fail(refused)
        return EXIT_BAD_ARGUMENTS
    if args.pattern:
        info("--pattern %r keeps %d of the collected item(s)" % (args.pattern, len(collected)))
    exe = os.path.abspath(args.mmdm or DEFAULT_EXE)
    rows, absent = _premises(exe)
    if absent:
        #   前提是**硬**的）：缺一格就**拒绝开始** —— 什么都还没量，所以这一跑不进读数、
        #   不写结果文件；判词逐格点名「缺的是哪一格、该给什么」，退出码是 bench 自己那一段里的
        #   「前提缺」。
        for key, need in absent:
            fail("a machine premise is missing: %s cannot be measured for this run -- %s"
                 % (key, need))
        print("[INFO] nothing was measured and no result file was written: a run that is missing a"
              " machine premise is refused before the first item starts)")
        return EXIT_PREMISE_MISSING
    unwritten = [key for key in PREMISE_KEYS if key not in dict(premises.header(rows))]
    if unwritten:
        fail("the bench machine wrote no premise for: %s (a bench run's premises are written once"
             " and completely; see benchmarks/premises.py)" % ", ".join(unwritten))
        return EXIT_PREMISE_MISSING
    started = time.time()
    records = []
    #   严格串行：一条跑完才起下一条。这里没有线程池、没有并发上限 —— bench 自己就是那个安静括号。
    for entry in collected:
        info("bench item %s (%s): %s" % (entry["name"], entry["module"], entry["command"]))
        records.append(run_one_item(entry))
    elapsed = time.time() - started

    reading_rows = []
    for record in records:
        for key in sorted(record.get("_readings") or {}):
            reading_rows.append({"item": record["item"], "key": key,
                                 "value": record["_readings"][key]})
    #   有效读数 = 交了读数**且**身份没毛病的那些：invalid 的那几条不算有效（它们照进文件，
    #   但不许当回归依据）。
    usable = [record for record in records
              if record["status"] == "measured" and not record["invalid"]]
    header = _header(rows, collected, args)
    recorder = bench_report.BenchRecorder(header)
    recorder.record_run(items=len(records), measured=len(usable),
                        void=sum(1 for record in records if record["status"] == "void"),
                        invalid=sum(1 for record in records if record["invalid"]),
                        elapsed=elapsed)
    for record in records:
        recorder.record_item(**{key: value for key, value in record.items()
                                if not key.startswith("_")})
    for row in reading_rows:
        recorder.record_reading(**row)
    recorder.attach_transcripts([_transcript(record) for record in records])

    path = bench_report.result_path(args.results or DEFAULT_RESULTS, args.label or DEFAULT_LABEL)
    twin = bench_report.jsonl_path(path)
    bench_report.write_result(path, "\n".join(recorder.text_lines()) + "\n")
    bench_report.write_result(twin, "\n".join(recorder.jsonl_lines()) + "\n")

    for record in records:
        if record["status"] == "void":
            fail("bench item %s handed back no reading: %s" % (record["item"], record["invalid"]))
        elif record["invalid"]:
            fail("bench item %s is invalid: %s" % (record["item"], record["invalid"]))
    print("[INFO] %d item(s), %d measured, %d void, %d invalid, elapsed %.3fs"
          % (len(records), len(usable), sum(1 for record in records
                                             if record["status"] == "void"),
             sum(1 for record in records if record["invalid"]), elapsed))
    print("[FILE] %s (one bench run's readings: the machine premises in [HEADER], one [ITEM] line per"
          " benchmark item with the verbatim command line it ran and which binary its reading came"
          " from, one [IDENTITY] line with the preview and the world's frames, and that item's"
          " [READING] lines)" % path)
    print("[FILE] %s (machine readable: produced by the same recorder as the one above, one record per"
          " line)" % twin)
    if any(record["status"] == "void" for record in records):
        return EXIT_ITEM_VOID
    if any(record["invalid"] for record in records):
        return EXIT_ITEM_INVALID
    return EXIT_OK


def _premises(exe):
    """被量的二进制 + 机器前提（一次量全）。-> (每一格, [(缺的键, 该给什么)])。"""
    rows = premises.collect(exe)
    return rows, premises.missing(rows)


def _header(rows, collected, args):
    header = [("label", args.label or DEFAULT_LABEL),
              ("utc", bench_report.utc_stamp()),
              ("benchmarks", os.path.join(ROOT, registry.BENCH_DIRNAME)),
              ("collected", "%d item(s): %s" % (len(collected),
                                                ", ".join(entry["name"] for entry in collected))),
              ("pattern", args.pattern or "none: every collected item ran"),
              ("cpu", THE_PINNED_CORE),
              ("results", os.path.abspath(args.results or DEFAULT_RESULTS))]
    header += premises.header(rows)
    header += [("premises", "complete: every machine premise was measured for this run (a run that is"
                            " missing one is refused before it measures anything,)"),
               ("compare", COMPARE_NOTE)]
    return header


#: 转录块的行前缀。它与 [ITEM] / [READING] **不同族**（转录只在人读那一份里）：混进同一族会让
#: 「一条待测项一行」这条判据多数出一行，而判据读的正是行前缀，所以前缀形状也是契约。
TRANSCRIPT_PREFIX = "[TRANSCRIPT]"


def _transcript(record):
    lines = ["%s ----- %s / %s -----" % (TRANSCRIPT_PREFIX, record["module"], record["item"])]
    if record["invalid"]:
        lines.append("%s %s is %s" % (TRANSCRIPT_PREFIX, record["item"],
                                       "void (no reading)" if record["status"] == "void"
                                       else "invalid (it may not be used as a regression reading)"))
        lines.append("%s   %s" % (TRANSCRIPT_PREFIX, record["invalid"]))
    for chunk in (record.get("stderr_text") or "").splitlines():
        if chunk.strip():
            lines.append("%s   stderr: %s" % (TRANSCRIPT_PREFIX, chunk))
    if record["stdout_tail"]:
        lines.append("%s   stdout tail: %s" % (TRANSCRIPT_PREFIX, record["stdout_tail"]))
    return lines


#: 这一跑钉在哪个核上（runner 钉自己，一条待测项一个子进程，子进程继承亲和性）。读数里带着它，
#: 因为「同一跑里的读数之间可以比」这句话的前提正是它们都在同一个核上。
THE_PINNED_CORE = "none"


def pin_the_runner(cpu):
    """把自己钉在第 cpu 个核上；成功返回那个核的说明，钉不住返回 None。

    不钉的时候这台机器的读数会在两个档之间跳（no_op 自己就能差三倍），钉住之后同一跑里的每一条
    都落在同一个核上，比值才有意义。Windows 走 SetProcessAffinityMask，Linux 走 sched_setaffinity，
    两者都是**本进程**，所以子进程天然继承。
    """
    if cpu < 0:
        return "not pinned (--cpu -1)"
    if hasattr(os, "sched_setaffinity"):
        try:
            os.sched_setaffinity(0, {cpu})
        except OSError:
            return None
        return "%d" % cpu
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
    except (AttributeError, OSError):
        return None
    #   伪句柄与掩码都要显式声明：不声明的话 ctypes 按 32 位 int 传，(HANDLE)-1 会被截断。
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    kernel.SetProcessAffinityMask.restype = ctypes.c_int
    kernel.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                                              ctypes.POINTER(ctypes.c_size_t)]
    kernel.GetProcessAffinityMask.restype = ctypes.c_int
    try:
        if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(), ctypes.c_size_t(1 << cpu)):
            return None
        whole = ctypes.c_size_t(0)
        now = ctypes.c_size_t(0)
        if not kernel.GetProcessAffinityMask(kernel.GetCurrentProcess(), ctypes.byref(now),
                                             ctypes.byref(whole)):
            return None
        if now.value != (1 << cpu):
            return None
    except (AttributeError, OSError):
        return None
    return "%d" % cpu


def main(argv):
    kind, payload = parse_arguments(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "refuse":
        for line in payload:
            fail(line)
        return EXIT_BAD_ARGUMENTS
    if payload.one_item:
        module_name, _separator, item_name = payload.one_item.partition(":")
        return item_main(module_name, item_name)
    pinned = pin_the_runner(payload.cpu)
    if pinned is None:
        fail("--cpu %d: this run cannot be pinned to that core (%s), and a reading whose core moves"
             " between items is not a reading this bench hands back" % (payload.cpu, "it does not"
                                                                       " exist on this machine"))
        return EXIT_BAD_ARGUMENTS
    global THE_PINNED_CORE
    THE_PINNED_CORE = pinned
    if payload.one_item:
        collected, rc = collect_items()
        if rc != EXIT_OK:
            return rc
        collected, refused = keep_the_pattern(collected, payload.pattern)
        if refused:
            fail(refused)
            return EXIT_BAD_ARGUMENTS
        return list_main(collected, payload.pattern)
    return whole_run(payload)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
