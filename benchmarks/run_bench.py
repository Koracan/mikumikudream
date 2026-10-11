#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bench 的 runner：把 `benchmarks/` 下声明的待测项**严格串行**地跑一遍，留一次跑的读数。

它就是 ADR-0037 里那条「安静括号」：待测项之间**不并行**（bench 自己就是那个括号，快档 / 全档的
调度一个字不动），**一条待测项一个子进程**，崩了只作废它自己。这一票不搬任何计时判据过来
（那是后面的票），所以这里**没有任何一行是判决**：绝对量级的读数只记不判。

命令行（本文件就是唯一的入口；`mise run bench` 只是它的外壳，见 mise-tasks/bench.py）：

    --mmdm EXE      被量的那份二进制（它的 sha256 是文件头的一格前提）
    --results DIR   两份结果落在哪儿（默认 <repo>/build/bench-results）
    --label TEXT    结果文件名里那个标签（默认 bench）
    --list          只列收集到的待测项就退出（不跑、不写文件）
    -h | --help     这段用法

退出码是** bench 自己那一段**（与测试入口的 0..6 不是一套语义：「前提缺」与「条目没读数」与
「登记表坏了」必须分得开）：

    0  绿：收齐了，每一条都有一条有效读数
    10 机器前提缺一项（**保留**：下一票才「缺一项就拒绝跑」，这一票只把前提一次写全）
    11 一条待测项没交回读数（它崩了 / 超时 / 答案里没有 duration_ms）⇒ 那一条作废，整跑红
    12 一条待测项的**身份**与它的声明对不上（跑的逐字命令行不是声明里那一个）⇒ 那条读数标 invalid
    13 声明登记表坏了（一条都没收到 / 名字重了 / 有标记没声明 / 有声明没标记）
    14 本 runner 自己的参数被点名拒绝
"""
import argparse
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

#: 一条待测项的子进程等多久（与 tests/run_all_collect.py 的 WORKER_TIMEOUT_ENV 同类：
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
                      (EXIT_ITEM_INVALID, "an item's identity disagrees with its declaration"),
                      (EXIT_REGISTRY_BROKEN, "the declaration registry is broken"))

#: 这些前提键**每一跑都要在文件头里**（spec §二）。这一票不拿它们卡门，但一个都不能少写。
PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake", "load")

COMPARE_NOTE = ("nothing to compare this time: bench keeps absolute readings only and judges nothing"
                " against a stored baseline (ADR-0037)")

USAGE = """usage: python benchmarks/run_bench.py [--mmdm EXE] [--results DIR] [--label TEXT] [--list]
   --mmdm EXE       the binary being measured; its sha256 is one premise in the file header
                    (default %s)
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
    ap.add_argument("--list", action="store_true", dest="list_only")
    ap.add_argument("--_item", default=None, dest="one_item")
    try:
        known, extras = ap.parse_known_args(argv)
    except SystemExit:
        return "refuse", ["an argument could not be parsed: %s" % " ".join(argv)]
    if extras:
        return "refuse", ["%r is not an argument of the bench runner (its whole surface is:"
                          " --mmdm EXE --results DIR --label TEXT --list)" % extras[0]]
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
              "stderr_tail": _tail_line(stderr)}
    if timed_out:
        record["invalid"] = "the item child timed out: %s" % stderr.strip()
        return record
    if payload is None:
        record["invalid"] = ("the item child handed back no %s line (rc=%s): %s"
                             % (ITEM_LINE, rc, _tail_line(stderr) or "(no stderr)"))
        return record
    if payload.get("error"):
        record["invalid"] = payload["error"]
        return record
    record["pid"] = payload.get("pid")
    command = payload.get("command")
    if not command or not str(command).strip():
        record["invalid"] = ("the item child reported no command line it ran (an item's identity"
                             " carries the verbatim command line)")
        return record
    record["ran_command"] = str(command)
    readings = payload.get("readings")
    if not isinstance(readings, dict) or "duration_ms" not in readings:
        record["invalid"] = ("the item child handed back no duration_ms reading (it ran %r): %s"
                             % (record["ran_command"],
                                payload.get("error") or _tail_line(stderr) or "(no reason given)"))
        return record
    if str(record["ran_command"]) != str(entry["command"]):
        record["invalid"] = ("the command line it ran is not the one its declaration spells: ran %r,"
                             " declared %r (%s) => this reading is invalid and may not be used as"
                             " a regression reading"
                             % (record["ran_command"], entry["command"], entry["where"]))
        return record
    record["status"] = "measured"
    record["readings"] = len(readings)
    record["_readings"] = readings
    return record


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
        _say({"item": item_name, "module": module_name, "pid": os.getpid(),
              "error": "%s raised %s: %s\n%s" % (item_name, type(exc).__name__, exc,
                                                  traceback.format_exc())})
        return EXIT_ITEM_VOID
    if not isinstance(outcome, dict):
        _say({"item": item_name, "module": module_name, "pid": os.getpid(),
              "error": "%s returned a %s, not the reading object this runner expects"
                       % (item_name, type(outcome).__name__)})
        return EXIT_ITEM_VOID
    #   这一条待测项自己的墙钟（起一个子进程、起窗口、装会话、发那一条命令）也是一条读数：
    #   ADR-0037 守的「固定开销」量的正是它。它由 runner 在这里量，不要求待测项自己再量一遍。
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


def list_main(collected):
    """收集到的待测项逐条列出来（不跑、不写文件）。-> 退出码。"""
    for entry in collected:
        print("[ITEM] %s (%s) -- %s" % (entry["name"], entry["module"], entry["why"]))
        print("[ITEM]   command: %s" % entry["command"])
        print("[ITEM]   declared at %s" % entry["where"])
    print("[INFO] %d benchmark item(s) collected from %s"
          % (len(collected), os.path.join(ROOT, registry.BENCH_DIRNAME)))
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
    exe = os.path.abspath(args.mmdm or DEFAULT_EXE)
    premises_ok, premises = _exe_and_premises(exe)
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
    measured = [record for record in records if record["status"] == "measured"]
    header = _header(exe, premises, premises_ok, collected, args)
    #   前提是**一次写全**的：文件头少了一格就是 bench 自己坏了（不是机器坏了），所以这里红，
    #   用「前提缺」那一个码。这一票**不**拿机器本身的状态卡门（load= 没声明、机器刚才睡过、
    #   注册表不说频率都不拒跑）—— 那是下一票的事。
    missing = [key for key in PREMISE_KEYS if key not in dict(header)]
    if missing:
        fail("the bench machine wrote no premise for: %s (a bench run's premises are written"
             " once and completely; see benchmarks/premises.py)" % ", ".join(missing))
        return EXIT_PREMISE_MISSING
    recorder = bench_report.BenchRecorder(header)
    recorder.record_run(items=len(records), measured=len(measured),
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
          % (len(records), len(measured), sum(1 for record in records
                                             if record["status"] == "void"),
             sum(1 for record in records if record["invalid"]), elapsed))
    print("[FILE] %s (one bench run's readings: the machine premises in [HEADER], one [ITEM] line per"
          " benchmark item with its verbatim command line, and that item's [READING] lines)"
          % path)
    print("[FILE] %s (machine readable: produced by the same recorder as the one above, one record per"
          " line)" % twin)
    if any(record["status"] == "void" for record in records):
        return EXIT_ITEM_VOID
    if any(record["invalid"] for record in records):
        return EXIT_ITEM_INVALID
    return EXIT_OK


def _exe_and_premises(exe):
    """被量的二进制 + 机器前提（一次写全）。-> (前提齐了吗, [(键, 值)])。"""
    rows = list(premises.collect(exe))
    sha_ok, sha = premises.exe_premise(exe)
    return sha_ok, rows + [("exe", exe), ("exe-sha256", sha)]


def _header(exe, premises, premises_ok, collected, args):
    header = [("label", args.label or DEFAULT_LABEL),
              ("utc", bench_report.utc_stamp()),
              ("benchmarks", os.path.join(ROOT, registry.BENCH_DIRNAME)),
              ("collected", "%d item(s): %s" % (len(collected),
                                                ", ".join(entry["name"] for entry in collected))),
              ("results", os.path.abspath(args.results or DEFAULT_RESULTS))]
    header += list(premises)
    header += [("premises", "written once and complete; this ticket does not gate on them (the next one"
                            " refuses a run that is missing one)" if premises_ok
                 else "INCOMPLETE: the measured binary is not on disk (see exe-sha256)"),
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
    if record["stderr_tail"]:
        lines.append("%s   stderr tail: %s" % (TRANSCRIPT_PREFIX, record["stderr_tail"]))
    if record["stdout_tail"]:
        lines.append("%s   stdout tail: %s" % (TRANSCRIPT_PREFIX, record["stdout_tail"]))
    return lines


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
    if payload.list_only:
        collected, rc = collect_items()
        return list_main(collected) if rc == EXIT_OK else rc
    return whole_run(payload)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
