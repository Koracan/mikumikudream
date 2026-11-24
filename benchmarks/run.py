#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time
import traceback

BENCHMARKS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BENCHMARKS)
for _path in (ROOT, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.common import hashing  # noqa: E402
import item  # noqa: E402
import premises  # noqa: E402
import record  # noqa: E402

CLI_NAME = "mmdm.exe" if os.name == "nt" else "mmdm"
GUI_NAME = "mmdm_gui.exe" if os.name == "nt" else "mmdm_gui"
DEFAULT_RESULTS = os.path.join(ROOT, "build", "bench-results")
ITEM_TIMEOUT_SECONDS = 600
STDERR_TAIL_LIMIT = 2000
EXIT_OK = 0
EXIT_USAGE = 2
HELP_FLAGS = ("-h", "--help", "/?")
VALUE_FLAGS = {"--mmdm": "mmdm", "--mmdm-gui": "mmdm_gui", "--cpu": "cpu",
               "--cpu-gui": "cpu_gui", "--label": "label", "--results": "results"}
BARE_FLAGS = {"--no-build": "no_build", "--list": "list_only"}

USAGE = """usage: mise run bench <name> [--key value | --key=value]...
       mise run bench --list
       mise run bench -h | --help

Runs exactly one item. The name is required; every other --key value is a parameter that item
declares in PARAMS, converted to the type of its default.

runner flags (eaten before the item sees them):
  --mmdm EXE        the cli binary to measure (default <repo>/build/%(cli)s)
  --mmdm-gui EXE    the gui binary to measure (default <repo>/build/%(gui)s)
  --cpu N           core the cli item is pinned to (default 0; -1 = not pinned)
  --cpu-gui N       core the gui item is pinned to (default -1 = not pinned)
  --label TEXT      label in the result file name (default the item name)
  --results DIR     result directory (default <repo>/build/bench-results)
  --no-build        accepted for the task wrapper; this runner never builds
  --list            list the items, their surface, why and declared parameters, then exit
  -h | --help       this text

exit codes: 0 the run finished (even when the item crashed or timed out) / 2 usage or premise
""" % {"cli": CLI_NAME, "gui": GUI_NAME}


def fail(message):
    print("[USAGE] " + message, file=sys.stderr)


def item_timeout():
    try:
        value = int(os.environ.get("MMDM_BENCH_ITEM_TIMEOUT", ITEM_TIMEOUT_SECONDS))
    except (TypeError, ValueError):
        return ITEM_TIMEOUT_SECONDS
    return value if value > 0 else ITEM_TIMEOUT_SECONDS


def _runner_flag(token):
    lowered = token.lower()
    if lowered in BARE_FLAGS:
        return BARE_FLAGS[lowered], None
    for flag, key in VALUE_FLAGS.items():
        if lowered == flag:
            return key, None
        if lowered.startswith(flag + "="):
            return key, token[len(flag) + 1:]
    return None


def _parse_child(argv):
    item_path = None
    params = "{}"
    index = 0
    while index < len(argv):
        token = argv[index]
        lowered = token.lower()
        if lowered == "--_item":
            if index + 1 >= len(argv):
                return "refuse", ["--_item takes a value"]
            item_path = argv[index + 1]
            index += 2
        elif lowered.startswith("--_item="):
            item_path = token[len("--_item="):]
            index += 1
        elif lowered == "--params":
            if index + 1 >= len(argv):
                return "refuse", ["--params takes a value"]
            params = argv[index + 1]
            index += 2
        elif lowered.startswith("--params="):
            params = token[len("--params="):]
            index += 1
        else:
            return "refuse", ["%r is not an argument of the item child" % token]
    if not item_path:
        return "refuse", ["--_item takes the item module path"]
    return "child", {"item": item_path, "params": params}


def parse(argv):
    if any(token == "--_item" or token.startswith("--_item=") for token in argv):
        return _parse_child(argv)
    payload = {"argv": list(argv), "mmdm": None, "mmdm_gui": None, "cpu": 0, "cpu_gui": -1,
               "label": None, "results": None, "no_build": False, "list_only": False,
               "name": None, "pairs": []}
    index = 0
    while index < len(argv):
        token = argv[index]
        if token.lower() in HELP_FLAGS:
            return "help", None
        matched = _runner_flag(token)
        if matched is not None:
            key, inline = matched
            if key in ("list_only", "no_build"):
                if inline is not None:
                    return "refuse", ["%s takes no value" % token]
                payload[key] = True
                index += 1
                continue
            if inline is None:
                if index + 1 >= len(argv):
                    return "refuse", ["%s takes a value" % token]
                inline = argv[index + 1]
                index += 2
            else:
                index += 1
            if key in ("cpu", "cpu_gui"):
                try:
                    inline = int(inline, 10)
                except ValueError:
                    return "refuse", ["%s takes an integer, not %r" % (token, inline)]
            payload[key] = inline
            continue
        if token.startswith("--"):
            if payload["name"] is None:
                return "refuse", ["the item name comes first: mise run bench <name> [--key value]...",
                                  "  runner flags may sit on either side of the name"]
            body = token[2:]
            if "=" in body:
                key, value = body.split("=", 1)
                index += 1
            else:
                key = body
                if index + 1 >= len(argv):
                    return "refuse", ["--%s takes a value" % key]
                value = argv[index + 1]
                index += 2
            if not key:
                return "refuse", ["%r does not name a parameter" % token]
            payload["pairs"].append((key, value))
            continue
        if token.startswith("-") and token != "-":
            return "refuse", ["%r is not a runner flag" % token]
        if payload["name"] is not None:
            return "refuse", ["one run measures exactly one item: %r is a second name" % token]
        payload["name"] = token
        index += 1
    if payload["list_only"]:
        if payload["name"] is not None or payload["pairs"]:
            return "refuse", ["--list takes no item name and no item parameters"]
        return "list", None
    if payload["name"] is None:
        return "refuse", ["a name is required (one run measures exactly one item)",
                          "  list the items: mise run bench --list"]
    return "run", payload


def _param_text(params):
    if not params:
        return "none"
    return ", ".join("--%s %s=%r" % (key, type(default).__name__, default)
                     for key, default in params.items())


def _convert(raw, default):
    if isinstance(default, bool):
        lowered = raw.strip().lower()
        if lowered in ("1", "true", "yes", "on"):
            return True
        if lowered in ("0", "false", "no", "off"):
            return False
        raise ValueError("takes a bool, not %r" % raw)
    if isinstance(default, int):
        try:
            return int(raw, 10)
        except ValueError:
            raise ValueError("takes an int, not %r" % raw)
    if isinstance(default, float):
        try:
            return float(raw)
        except ValueError:
            raise ValueError("takes a float, not %r" % raw)
    return raw


def _item_params(entry, pairs):
    values = dict(entry.params)
    seen = set()
    for key, raw in pairs:
        if key not in entry.params:
            return None, ["--%s is not a parameter of %s" % (key, entry.name),
                          "  it declares: %s" % _param_text(entry.params)]
        if key in seen:
            return None, ["--%s is given more than once" % key]
        seen.add(key)
        try:
            values[key] = _convert(raw, entry.params[key])
        except ValueError as exc:
            return None, ["--%s %s" % (key, exc)]
    return values, []


def _pin_windows(core):
    if core >= 64 or core >= (os.cpu_count() or 0):
        return False
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
    except (AttributeError, OSError):
        return False
    #   Explicit argtypes matter: without them ctypes passes the pseudo-handle as a 32-bit int
    #   and truncates (HANDLE)-1, so the pin silently addresses the wrong handle.
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    kernel.SetProcessAffinityMask.restype = ctypes.c_int
    kernel.GetProcessAffinityMask.argtypes = [ctypes.c_void_p,
                                              ctypes.POINTER(ctypes.c_size_t),
                                              ctypes.POINTER(ctypes.c_size_t)]
    kernel.GetProcessAffinityMask.restype = ctypes.c_int
    handle = kernel.GetCurrentProcess()
    if not kernel.SetProcessAffinityMask(handle, ctypes.c_size_t(1 << core)):
        return False
    current = ctypes.c_size_t(0)
    system = ctypes.c_size_t(0)
    if not kernel.GetProcessAffinityMask(handle, ctypes.byref(current), ctypes.byref(system)):
        return False
    return current.value == (1 << core)


def pin(core):
    if hasattr(os, "sched_setaffinity"):
        try:
            os.sched_setaffinity(0, {core})
            return os.sched_getaffinity(0) == {core}
        except (AttributeError, OSError):
            return False
    if os.name == "nt":
        return _pin_windows(core)
    return False


def _slug(text):
    cleaned = "".join(char if (char.isalnum() or char in "._-") else "_" for char in str(text))
    return cleaned.strip(" .") or "run"


def _fold(*parts):
    #   stderr_tail is one line of at most 2000 characters: a traceback that keeps its newlines
    #   would turn the item record into a block.
    pieces = []
    for part in parts:
        for line in str(part or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            line = " ".join(line.split())
            if line:
                pieces.append(line)
    return " | ".join(pieces)[:STDERR_TAIL_LIMIT]


def _child_payload(stdout):
    mark = item.RESULT_MARK + " "
    for line in (stdout or "").splitlines():
        if line.startswith(mark):
            try:
                value = json.loads(line[len(mark):])
            except ValueError as exc:
                return None, "the BENCH-RESULT line is not JSON (%s)" % exc
            if not isinstance(value, dict):
                return None, "the BENCH-RESULT line is not a JSON object"
            return value, ""
    return None, "the item child printed no BENCH-RESULT line"


def _payload_problems(payload):
    arms = payload.get("arms") or {}
    readings = payload.get("readings") or {}
    if not isinstance(arms, dict):
        return ["arms is not a JSON object"]
    if not isinstance(readings, dict):
        return ["readings is not a JSON object"]
    problems = []
    for arm_name, arm in arms.items():
        label = "arm %r" % (arm_name,)
        if not isinstance(arm_name, str) or not arm_name:
            problems.append("%s has an empty name" % label)
        if not isinstance(arm, dict):
            problems.append("%s is not a JSON object" % label)
            continue
        if not isinstance(arm.get("unit"), str) or not arm.get("unit"):
            problems.append("%s has no unit string" % label)
        if not isinstance(arm.get("note", ""), str):
            problems.append("%s note is not a string" % label)
        target = arm.get("target_upper")
        if target is not None and (isinstance(target, bool)
                                   or not isinstance(target, (int, float))):
            problems.append("%s target_upper is not a number or null" % label)
        rounds = arm.get("rounds") or []
        if not isinstance(rounds, list):
            problems.append("%s rounds is not a list" % label)
            continue
        for index, row in enumerate(rounds):
            where = "%s round %d" % (label, index)
            if not isinstance(row, dict):
                problems.append("%s is not a JSON object" % where)
                continue
            if not isinstance(row.get("round"), int) or isinstance(row.get("round"), bool):
                problems.append("%s has no integer round" % where)
            if not isinstance(row.get("calls"), int) or isinstance(row.get("calls"), bool):
                problems.append("%s has no integer calls" % where)
            values = row.get("values")
            if not isinstance(values, list):
                problems.append("%s has no values list" % where)
                continue
            if not all(isinstance(value, (int, float)) and not isinstance(value, bool)
                       for value in values):
                problems.append("%s values contains a non-number" % where)
    for key in readings:
        if not isinstance(key, str) or not key:
            problems.append("a reading key is not a non-empty string")
    return problems


def _crashed(entry, child, pid, start_ms, end_ms, code, reason):
    row = {"kind": "item", "item": entry.name, "surface": entry.surface,
           "module": entry.module, "command": subprocess.list2cmdline(child),
           "pid": pid, "start_ms": start_ms, "end_ms": end_ms, "status": "crashed",
           "exit_code": code, "stderr_tail": _fold(reason)}
    return {"item": row, "arms": [], "rounds": [], "readings": []}


def _run_child(entry, params, cli, gui):
    child = [sys.executable, os.path.abspath(__file__), "--_item", entry.module,
             "--params", json.dumps(params, ensure_ascii=False)]
    environment = os.environ.copy()
    #   The child command line keeps exactly the two frozen flags; the binaries travel in the
    #   environment so the item record shows the shape the protocol names.
    environment["MMDM_BENCH_CLI"] = cli
    environment["MMDM_BENCH_GUI"] = gui
    timeout = item_timeout()
    start_ms = int(time.time() * 1000)
    try:
        proc = subprocess.Popen(child, cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace")
    except OSError as exc:
        return _crashed(entry, child, None, start_ms, int(time.time() * 1000), -1,
                        "cannot start the item child (%s)" % exc)
    pid = proc.pid
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        try:
            stdout, stderr = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = "", ""
        code = -1
    stdout, stderr = stdout or "", stderr or ""
    end_ms = int(time.time() * 1000)
    payload, reason = _child_payload(stdout)
    if timed_out:
        status = "timeout"
        tail = _fold("the item child did not finish within %d seconds" % timeout, stderr)
    elif payload is None:
        status = "crashed"
        tail = _fold(reason, stderr)
    elif code != 0:
        status = "crashed"
        tail = _fold("the item child exited %s after printing BENCH-RESULT" % code, stderr)
    else:
        problems = _payload_problems(payload)
        status = "crashed" if problems else "measured"
        tail = _fold("; ".join(problems), stderr) if problems else _fold(stderr)
    item_row = {"kind": "item", "item": entry.name, "surface": entry.surface,
                "module": entry.module, "command": subprocess.list2cmdline(child),
                "pid": pid, "start_ms": start_ms, "end_ms": end_ms, "status": status,
                "exit_code": code, "stderr_tail": tail}
    if status != "measured":
        return {"item": item_row, "arms": [], "rounds": [], "readings": []}
    arms = payload.get("arms") or {}
    readings = payload.get("readings") or {}
    arm_rows, round_rows = [], []
    for arm_name, arm in arms.items():
        arm_rows.append({"kind": "arm", "item": entry.name, "arm": arm_name,
                         "unit": arm.get("unit"), "note": arm.get("note", ""),
                         "target_upper": arm.get("target_upper")})
        for row in arm.get("rounds") or []:
            round_rows.append({"kind": "round", "item": entry.name, "arm": arm_name,
                               "round": row.get("round"), "calls": row.get("calls"),
                               "values": row.get("values")})
    reading_rows = [{"kind": "reading", "item": entry.name, "key": str(key), "value": value}
                    for key, value in readings.items()]
    return {"item": item_row, "arms": arm_rows, "rounds": round_rows, "readings": reading_rows}


def list_items():
    items, problems = item.collect(ROOT)
    if problems:
        for text in problems:
            fail(text)
        return EXIT_USAGE
    if not items:
        print("no items under %s" % os.path.join("benchmarks", item.ITEMS_DIRNAME))
        return EXIT_OK
    for entry in items:
        print("%s  surface=%s  module=%s  params: %s"
              % (entry.name, entry.surface, entry.module, _param_text(entry.params)))
        print("  " + entry.why)
    return EXIT_OK


def run_item(options):
    items, problems = item.collect(ROOT)
    if problems:
        for text in problems:
            fail(text)
        return EXIT_USAGE
    entry = item.by_name(items, options["name"])
    if entry is None:
        fail("%r is not an item of this tree" % options["name"])
        if items:
            print("  it declares: %s" % ", ".join(row.name for row in items), file=sys.stderr)
        else:
            print("  %s holds no item at all"
                  % os.path.join("benchmarks", item.ITEMS_DIRNAME), file=sys.stderr)
        return EXIT_USAGE
    params, problems = _item_params(entry, options["pairs"])
    if problems:
        for text in problems:
            fail(text)
        return EXIT_USAGE
    cli = os.path.abspath(options["mmdm"] or os.path.join(ROOT, "build", CLI_NAME))
    gui = os.path.abspath(options["mmdm_gui"] or os.path.join(ROOT, "build", GUI_NAME))
    chosen = cli if entry.surface == "cli" else gui
    if not os.path.isfile(chosen):
        flag = "--mmdm" if entry.surface == "cli" else "--mmdm-gui"
        fail("%s: the %s binary does not exist: %s" % (flag, entry.surface, chosen))
        print("  build it (mise run build) or name one with %s" % flag, file=sys.stderr)
        return EXIT_USAGE
    core = options["cpu"] if entry.surface == "cli" else options["cpu_gui"]
    core_flag = "--cpu" if entry.surface == "cli" else "--cpu-gui"
    if core < -1:
        fail("%s %d: the only negative value is -1 (not pinned)" % (core_flag, core))
        return EXIT_USAGE
    if core >= 0 and not pin(core):
        fail("%s %d: this process cannot be pinned to that core (it does not exist on this"
             " machine, or the pin did not read back)" % (core_flag, core))
        return EXIT_USAGE
    try:
        sha256 = hashing.sha256_file(chosen)
        size = os.path.getsize(chosen)
    except OSError as exc:
        fail("%s: cannot read the binary (%s)" % (chosen, exc))
        return EXIT_USAGE
    label = options["label"] if options["label"] is not None else entry.name
    results = os.path.abspath(options["results"] or DEFAULT_RESULTS)
    now = time.gmtime()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", now)
    utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", now)
    #   The file name carries no colons: a colon is illegal in a Windows path, and the readable
    #   UTC form with them belongs in the run record instead.
    path = os.path.join(results, "%s-%s.jsonl" % (stamp, _slug(label)))
    try:
        writer = record.Writer(path)
    except OSError as exc:
        fail("cannot create the result file in %s (%s)" % (results, exc))
        return EXIT_USAGE
    with writer:
        writer.write({"kind": "run", "format": record.FORMAT, "utc": utc, "label": label,
                      "argv": [sys.executable, os.path.abspath(__file__)] + options["argv"],
                      "item": entry.name, "params": params, "cpu": options["cpu"],
                      "cpu_gui": options["cpu_gui"]})
        for key, value in premises.collect(options["cpu"], options["cpu_gui"]):
            writer.write({"kind": "premise", "key": key, "value": value})
        writer.write({"kind": "binary", "surface": entry.surface, "path": chosen,
                      "sha256": sha256, "bytes": size})
        outcome = _run_child(entry, params, cli, gui)
        writer.write(outcome["item"])
        for row in outcome["arms"]:
            writer.write(row)
        for row in outcome["rounds"]:
            writer.write(row)
        for row in outcome["readings"]:
            writer.write(row)
    print("[BENCH] %s %s -> %s"
          % (entry.name, outcome["item"]["status"], writer.path), flush=True)
    return EXIT_OK


def main(argv):
    kind, payload = parse(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "refuse":
        for line in payload:
            fail(line)
        return EXIT_USAGE
    if kind == "child":
        return child_main(payload)
    if kind == "list":
        return list_items()
    return run_item(payload)


def child_main(payload):
    try:
        params = json.loads(payload["params"])
    except ValueError as exc:
        fail("--params is not JSON: %s" % exc)
        return EXIT_USAGE
    if not isinstance(params, dict):
        fail("--params is not a JSON object")
        return EXIT_USAGE
    os.environ["MMDM_BENCH_PARAMS"] = json.dumps(params, ensure_ascii=False)
    try:
        return item.run_one(payload["item"])
    except Exception:
        traceback.print_exc()
        return EXIT_USAGE


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        traceback.print_exc()
        fail("the bench runner itself failed; no reading was produced")
        sys.exit(EXIT_USAGE)
