#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: mise run bench -- the bench entry point and its runner CLI (the bench machine face)
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
MISE_TASKS = os.path.join(ROOT, "mise-tasks")
BENCH = os.path.join(ROOT, "benchmarks")
for _path in (TOOLS, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402
import tmp_root  # noqa: E402
from run_all import block  # noqa: E402
from test_13_gui_shell import EXE_ENV as GUI_EXE_ENV  # noqa: E402
from test_13_gui_shell import QT_ARCH, QT_ENV, QT_VERSION  # noqa: E402

PYTHON = sys.executable
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))

BENCH_RUNNER_PARTS = ("registry.py", "report.py", "premises.py", "run_bench.py")
WINDOW_PARTS = ("test_13_gui_shell.py",)
TOOL_PARTS = ("dsh_root.py",)
ENTRY_PARTS = (os.path.join("tools", "pinned_python.py"),
              os.path.join("tools", "verify_python_pin.py"),
              os.path.join("tools", "hashing.py"))
WINDOW_SUPPORT_PARTS = ("tmp_root.py",)

TMP = tmp_root.tmp_dir("bench-machine-face")

PREMISE_KEYS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake",
                "calibration", "exe", "exe-sha256", "window-exe", "window-exe-sha256")
ITEM_ROW = re.compile(r"^\[ITEM\] item=(?P<item>\S+) module=(?P<module>\S+) "
                      r"command=(?P<command>.*?) pid=(?P<pid>\S+) rc=(?P<rc>\S+) "
                      r"start_ms=(?P<start>\d+) end_ms=(?P<end>\d+) "
                      r"elapsed=(?P<elapsed>[0-9.]+)s readings=(?P<readings>\d+) "
                      r"status=(?P<status>\S+) guest-exe=(?P<guest>\S+) invalid=(?P<invalid>.*)$",
                      re.M)
# 身份那几格是待测项自己的话、可能带空格，所以每一格读到下一个格名之前
IDENTITY_ROW = re.compile(r"^\[IDENTITY\] item=(?P<item>\S+) command=(?P<command>.*?) "
                          r"preview=(?P<preview>.*?) world_frame=(?P<world_frame>.*?) "
                          r"start_frame=(?P<start_frame>.*)$", re.M)
READING_ROW = re.compile(r"^\[READING\] item=(?P<item>\S+) key=(?P<key>\S+) "
                        r"value=(?P<value>.*)$", re.M)
RUN_ROW = re.compile(r"^\[RUN\] items=(?P<items>\d+) measured=(?P<measured>\d+) "
                      r"void=(?P<void>\d+) invalid=(?P<invalid>\d+) "
                      r"elapsed=(?P<elapsed>[0-9.]+)s$", re.M)
SHA256_ROW = re.compile(r"^[0-9a-f]{64}$")

PROBE_MODULE = "import time\n\nfrom registry import bench_item\n\n\ndef read_only_first():\n    \"\"\"A read-only probe: the first item (this module is a fixture, not a product command).\"\"\"\n    start = time.time()\n    time.sleep(0.4)\n    return {\"command\": \"bench-probe --read-only --tag first\",\n            \"preview\": \"export\",\n            \"world_frame\": 0,\n            \"start_frame\": 0,\n            \"guest_exe\": \"bench-probe-guest.exe\",\n            \"readings\": {\"duration_ms\": 1}}\n\n\ndef read_only_second():\n    \"\"\"A read-only probe: the second item (this module is a fixture, not a product command).\"\"\"\n    start = time.time()\n    time.sleep(0.4)\n    return {\"command\": \"bench-probe --read-only --tag second\",\n            \"preview\": \"realtime\",\n            \"world_frame\": 12,\n            \"start_frame\": 3,\n            \"guest_exe\": \"bench-probe-guest.exe\",\n            \"readings\": {\"duration_ms\": 1}}\n\n\n# BENCH-ITEM: probe_first -- one read-only probe on the fake bench tree\n# BENCH-ITEM: probe_second -- one read-only probe on the fake bench tree\nBENCH_ITEMS = (\n    bench_item(\"probe_first\", \"a read-only probe: the first item\",\n               \"bench-probe --read-only --tag first\", read_only_first),\n    bench_item(\"probe_second\", \"a read-only probe: the second item\",\n               \"bench-probe --read-only --tag second\", read_only_second),\n)\n"

ONE_ITEM_MODULE = ("\n".join(["BENCH_ITEMS = (",
                                '    bench_item("probe_first", "a read-only probe: the first item",',
                                '               "bench-probe --read-only --tag first", read_only_first),',
                                ")"]) + "\n")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def make_fake_bench(name):
    repo = os.path.join(TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    for part in ("", "benchmarks", "tests", "tools", "mise-tasks"):
        os.makedirs(os.path.join(repo, part), exist_ok=True)
    for part in BENCH_RUNNER_PARTS:
        shutil.copyfile(os.path.join(BENCH, part), os.path.join(repo, "benchmarks", part))
    shutil.copyfile(os.path.join(MISE_TASKS, "bench.py"),
                    os.path.join(repo, "mise-tasks", "bench.py"))
    for part in ENTRY_PARTS:
        shutil.copyfile(os.path.join(ROOT, part), os.path.join(repo, part))
    for part in WINDOW_SUPPORT_PARTS:
        shutil.copyfile(os.path.join(HERE, part), os.path.join(repo, "tests", part))
    for part in WINDOW_PARTS:
        shutil.copyfile(os.path.join(HERE, part), os.path.join(repo, "tests", part))
    for part in TOOL_PARTS:
        shutil.copyfile(os.path.join(ROOT, "tools", part), os.path.join(repo, "tools", part))
    write(os.path.join(repo, "benchmarks", "probe_items.py"), PROBE_MODULE)
    write(os.path.join(repo, "build", "mmdm.exe"), "not a real exe; only its sha is read\n")
    write(os.path.join(repo, "build", "mmdm_gui.exe"),
          "not a real window either; only its sha is read\n")
    # 假树里摆一个空的 Qt bin 目录，这一格就不依赖跑它的那台机器装没装 Qt
    os.makedirs(os.path.join(repo, ".dsh", "qt", QT_VERSION, QT_ARCH, "bin"), exist_ok=True)
    return repo


def bench_env(repo, extra=None):
    env = dict(os.environ)
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    env[GUI_EXE_ENV] = os.path.join(repo, "build", "mmdm_gui.exe")
    env[QT_ENV] = os.path.join(repo, ".dsh", "qt", QT_VERSION, QT_ARCH)
    for key, value in (extra or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def without_the_window_binary(repo):
    path = os.path.join(repo, "build", "mmdm_gui.exe")
    if not os.path.isfile(path):
        raise AssertionError("the fixture no longer writes the window binary this criterion removes"
                             " (%s)" % path)
    os.remove(path)
    return {GUI_EXE_ENV: None}


PREMISE_CELLS = ("platform", "cpu-count", "cpu-frequency", "power-policy", "machine-awake",
                 "calibration", "exe", "exe-sha256", "window-exe", "window-exe-sha256")
BROKEN_VALUE = "cannot be measured (the fixture broke this cell)"
BROKEN_NEED = "give this fixture the cell it cannot measure"


def break_premise_cell(repo, key):
    path = os.path.join(repo, "benchmarks", "premises.py")
    prefix = '        _cell("%s", ' % key
    lines = read(path).splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.startswith(prefix):
            lines[index] = '        _cell("%s", (False, "%s", "%s")),\n' % (key, BROKEN_VALUE,
                                                                             BROKEN_NEED)
            write(path, "".join(lines))
            return
    raise AssertionError("the premises no longer carry a cell named %r (no line starts with %r in"
                         " %s)" % (key, prefix, path))


IDENTITY_DROPS = (("command", '    return {"command": "bench-probe --read-only --tag second",',
                   '    return {"command": "",'),
                  ("preview", '            "preview": "realtime",\n', ""),
                  ("world_frame", '            "world_frame": 12,\n', ""),
                  ("start_frame", '            "start_frame": 3,\n', ""))


IDENTITY_BLANKS = (("command", '    return {"command": "bench-probe --read-only --tag second",',
                    '    return {"command": "   ",'),
                   ("preview", '            "preview": "realtime",\n',
                    '            "preview": "   ",\n'),
                   ("world_frame", '            "world_frame": 12,\n',
                    '            "world_frame": "   ",\n'),
                   ("start_frame", '            "start_frame": 3,\n',
                    '            "start_frame": "   ",\n'))


BOOM = '''    raise RuntimeError("the fixture blew up on purpose: first line\\n"
                       "second line of the message")
'''


def raise_in_item(repo):
    path = os.path.join(repo, "benchmarks", "probe_items.py")
    text = read(path)
    needle = '    return {"command": "bench-probe --read-only --tag second",'
    if needle not in text:
        raise AssertionError("the fixture no longer hands back a second reading where this criterion"
                             " looks in %s" % path)
    write(path, text.replace(needle, BOOM + needle, 1))


def replace_identity(repo, old, new):
    path = os.path.join(repo, "benchmarks", "probe_items.py")
    text = read(path)
    if old not in text:
        raise AssertionError("the fixture no longer declares the identity line %r where this"
                             " criterion looks in %s" % (old, path))
    write(path, text.replace(old, new, 1))


def sha256_of(path):
    return hashing.sha256_file(path)


def result_files(results_dir):
    if not os.path.isdir(results_dir):
        return []
    return sorted(os.listdir(results_dir))


def run_runner(repo, *args, **kwargs):
    proc = subprocess.run([PYTHON, os.path.join("benchmarks", "run_bench.py"), *args],
                          cwd=repo, env=bench_env(repo, kwargs.pop("env", None)),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=kwargs.pop("timeout", 300))
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_entry(repo, *args, **kwargs):
    proc = subprocess.run([PYTHON, os.path.join("mise-tasks", "bench.py"), *args], cwd=repo,
                          env=bench_env(repo, kwargs.pop("env", None)), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=kwargs.pop("timeout", 600))
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def result_paths(out):
    return [line[len("[FILE] "):].split(" (")[0].strip() for line in out.splitlines()
            if line.startswith("[FILE] ")]




def result_body(body):
    if "[RESULT-BEGIN]" not in (body or ""):
        return ""
    return body.split("[RESULT-BEGIN]", 1)[1].split("[RESULT-END]", 1)[0]


def item_rows(body):
    rows = []
    for line in result_body(body).splitlines():
        if not line.startswith("[ITEM] "):
            continue
        match = ITEM_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def header_fields(body):
    fields, in_header = {}, False
    for line in (body or "").splitlines():
        if line == "[HEADER]":
            in_header = True
            continue
        if not in_header:
            continue
        if line == "[RESULT-BEGIN]":
            break
        key, _, value = line.partition(" = ")
        fields[key] = value
    return fields


# runner 的退出码表唯一实现在 benchmarks/run_bench.py，这里是读它、不抄一份
EXIT_CODES = {}


def bench_exit(name):
    if not EXIT_CODES:
        sys.path.insert(0, BENCH)
        try:
            import run_bench
            EXIT_CODES.update({key: value for key, value in vars(run_bench).items()
                              if key.startswith("EXIT_")})
        finally:
            sys.path.remove(BENCH)
    return EXIT_CODES[name]


def bench_segment():
    if not hasattr(bench_segment, "_table"):
        sys.path.insert(0, BENCH)
        try:
            import run_bench
            bench_segment._table = list(run_bench.BENCH_EXIT_SEGMENT)
        finally:
            sys.path.remove(BENCH)
    return bench_segment._table


class TheEntryPointArgumentRoutingTest(unittest.TestCase):

    def test_a_build_argument_is_refused_by_name_and_names_the_build_command(self):
        repo = make_fake_bench("entry-build-arg")
        rc, out = run_entry(repo, "-DMMDM_PORTABLE_BUILD=ON")
        self.assertEqual(rc, 6, out)
        self.assertIn("-DMMDM_PORTABLE_BUILD=ON", out,
                      "the verdict has to name the argument that was refused: %s" % out)
        self.assertIn("is a build argument", out,
                      "what this one needs is that it is a build argument, go to that command: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out,
                      "the verdict has to name the command that argument really belongs to: %s" % out)
        self.assertNotIn("is not an argument", out,
                         "a build argument must not be judged an unknown name: %s" % out)
        self.assertNotIn("[OK] bench", out, "having refused it, it ran bench anyway: %s" % out)

    def test_a_build_argument_next_to_a_runner_argument_is_still_refused_by_name(self):
        repo = make_fake_bench("entry-build-arg-mixed")
        rc, out = run_entry(repo, "--no-build", "-DMMDM_GUI_OFF=1")
        self.assertEqual(rc, 6, out)
        self.assertNotIn("is not an argument", out,
                         "even mixed in it still has to be judged a build parameter: %s" % out)
        self.assertIn("mise run build -- -DNAME=VALUE", out)
        self.assertNotIn("[OK] bench", out)

    def test_own_exe_implies_no_build_and_says_so(self):
        repo = make_fake_bench("entry-own-exe")
        own = os.path.join(repo, "elsewhere", "my-mmdm.exe")
        write(own, "not a real exe; the runner never measures it here\n")
        rc, out = run_entry(repo, "--mmdm", own)
        self.assertEqual(rc, 0, out)
        self.assertIn("--no-build", out,
                      "the rule implied by --mmdm has to print a line of its own: %s" % out)
        self.assertIn("--mmdm %s" % own, out, out)
        rc2, out2 = run_entry(repo, "--mmdm", own, "--list")
        self.assertEqual(rc2, bench_exit("EXIT_BAD_ARGUMENTS"), out2)
        self.assertIn("--list only collects", out2)

    def test_a_flag_without_its_value_is_refused_by_name(self):
        repo = make_fake_bench("entry-novalue")
        rc, out = run_entry(repo, "--mmdm")
        self.assertEqual(rc, 6, out)
        self.assertIn("takes a value", out)
        self.assertIn("--mmdm", out)
        self.assertNotIn("[OK] bench", out)

    def test_an_unknown_argument_is_refused_by_name(self):
        repo = make_fake_bench("entry-unknown")
        rc, out = run_entry(repo, "--fast")
        self.assertEqual(rc, 6, out)
        self.assertIn("--fast", out)
        self.assertIn("not an argument of mise run bench", out)
        self.assertIn("--no-build", out,
                      "the verdict has to list the task argument too: %s" % out)
        self.assertNotIn("[OK] bench", out)

    def test_the_bench_exit_segment_is_declared_in_both_places(self):
        entry_text = read(os.path.join(MISE_TASKS, "bench.py"))
        for code, meaning in bench_segment():
            self.assertIn(str(code), entry_text,
                          "the entry point does not name bench exit code %d (%s)" % (code, meaning))
            self.assertIn(meaning, entry_text,
                          "the entry point does not say what bench exit code %d means" % code)
        self.assertIn("10..14", entry_text,
                      "the entry point has to report the bench segment as one segment: %s" % entry_text)


class TheRunnerResultFileTest(unittest.TestCase):

    def test_one_run_leaves_both_files_with_the_premises_and_the_readings(self):
        repo = make_fake_bench("runner-result-file")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        paths = result_paths(out)
        self.assertEqual(len(paths), 2,
                         "one run leaves two files (text + machine readable twin): %s" % out)
        text_path, jsonl_path = paths
        self.assertTrue(text_path.endswith(".txt"), text_path)
        self.assertTrue(jsonl_path.endswith(".jsonl"), jsonl_path)
        self.assertEqual(os.path.splitext(text_path)[0], os.path.splitext(jsonl_path)[0],
                         "the two files have to share a stem, so they name the same run")
        body = read(text_path)
        header = header_fields(body)
        for key in PREMISE_KEYS:
            self.assertIn(key, header, "the file header carries no premise for %s: %s" % (key, body))
        self.assertIn("exe-sha256", header,
                      "the header has to name exactly which binary was measured: %s" % body)
        self.assertRegex(header.get("exe-sha256", ""), SHA256_ROW, header.get("exe-sha256"))
        rows = item_rows(body)
        self.assertEqual([row["item"] for row in rows], ["probe_first", "probe_second"],
                         "one [ITEM] line per collected item: %s" % body)
        for row in rows:
            self.assertNotIn("raw", row,
                             "this [ITEM] line is not shaped the way the result file says: %s"
                             % row.get("raw"))
            self.assertIn("bench-probe --read-only --tag", row["command"],
                          "every item carries the verbatim command line it ran: %s" % row)
            self.assertEqual(row["status"], "measured", row)
        readings = READING_ROW.findall(result_body(body))
        read_items = {row[0] for row in readings}
        self.assertEqual(read_items, {"probe_first", "probe_second"},
                         "every collected item has to own at least one reading: %s" % body)
        keys = {row[1] for row in readings}
        self.assertIn("duration_ms", keys,
                      "at least one real reading: the wall clock of the read-only command: %s" % body)
        run = RUN_ROW.search(body)
        self.assertIsNotNone(run, "the file has no [RUN] line: %s" % body)
        self.assertEqual(run.group("measured"), "2", run.group(0))
        self.assertEqual(run.group("items"), "2", run.group(0))
        records = [json.loads(line) for line in read(jsonl_path).splitlines() if line.strip()]
        header_record = [item for item in records if item.get("kind") == "header"]
        self.assertEqual(len(header_record), 1, records)
        self.assertEqual(header_record[0]["fields"], header,
                         "the machine readable twin and the text file disagree on the premises")
        item_records = [item for item in records if item.get("kind") == "item"]
        self.assertEqual([item["item"] for item in item_records],
                         ["probe_first", "probe_second"], records)
        reading_records = [item for item in records if item.get("kind") == "reading"]
        self.assertTrue(any(item["key"] == "duration_ms" for item in reading_records),
                        reading_records)

    def test_a_run_whose_item_blew_up_is_still_read_one_row_per_item(self):
        repo = make_fake_bench("item-raises")
        raise_in_item(repo)
        rc, out = run_runner(repo)
        self.assertEqual(rc, bench_exit("EXIT_ITEM_VOID"), out)
        text_path, _twin = result_paths(out)
        body = read(text_path)
        rows = item_rows(body)
        self.assertEqual([row["item"] for row in rows], ["probe_first", "probe_second"],
                         "a red run still has to read as one row per item: %s" % body)
        for row in rows:
            self.assertNotIn("raw", row,
                             "this [ITEM] line is not shaped the way the file says: %r"
                             % row.get("raw"))
        broken = rows[1]
        self.assertEqual(broken["status"], "void", broken)
        self.assertIn("RuntimeError", broken["invalid"], broken)
        self.assertIn("first line", broken["invalid"], broken)
        self.assertNotIn("\n", broken["invalid"],
                         "invalid= has to be folded into one line: %r" % broken["invalid"])
        self.assertIn("Traceback (most recent call last)", body, body)
        self.assertIn("RuntimeError: the fixture blew up on purpose", body, body)
        self.assertEqual((rows[0]["status"], rows[0]["invalid"]), ("measured", "-"), rows[0])

    def test_a_run_without_the_reading_lines_is_red_and_names_them(self):
        repo = make_fake_bench("runner-no-reading")
        broken = os.path.join(repo, "benchmarks", "run_bench.py")
        text = read(broken)
        needle = "    for row in reading_rows:"
        self.assertIn(needle, text,
                      "the runner no longer writes the [READING] rows where this criterion looks")
        write(broken, text.replace(needle, "    for row in []:", 1))
        _rc, out = run_runner(repo)
        body = read(result_paths(out)[0])
        rows = [row for row in READING_ROW.finditer(result_body(body))]
        self.assertEqual(rows, [],
                         "the faked run left reading rows behind: %s" % body)


class TheCollectionIsSerialTest(unittest.TestCase):

    def test_collection_collects_two_items_and_they_did_not_run_in_parallel(self):
        repo = make_fake_bench("serial-two-items")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        listed = [line for line in out.splitlines() if line.startswith("[INFO] bench item ")]
        self.assertEqual(len(listed), 2,
                         "the run reported something other than two items: %s" % out)
        rows = item_rows(read(result_paths(out)[0]))
        self.assertEqual(len(rows), 2,
                         "the result file holds something other than two items: %s" % out)
        pids = {row["pid"] for row in rows}
        self.assertEqual(len(pids), 2,
                         "one item is one subprocess: these two items ran in %d process(es): %s"
                         % (len(pids), rows))
        ordered = sorted(rows, key=lambda row: int(row["start"]))
        for earlier, later in zip(ordered, ordered[1:]):
            self.assertGreaterEqual(int(later["start"]), int(earlier["end"]),
                                    "%s started before %s ended: the two benchmark items ran in"
                                    " parallel (bench is the quiet bracket)"
                                    % (later["item"], earlier["item"]))

    def test_a_parallel_run_is_red_and_names_the_overlap(self):
        repo = make_fake_bench("serial-parallel")
        broken = os.path.join(repo, "benchmarks", "run_bench.py")
        text = read(broken)
        needle = "        records.append(run_one_item(entry))"
        self.assertIn(needle, text,
                      "the runner no longer has the serial loop this criterion judges")
        loop = ("\n".join(["        import concurrent.futures as _pool_module",
                           "        with _pool_module.ThreadPoolExecutor(max_workers=2) as _pool:",
                           "            records = list(_pool.map(run_one_item, collected))"]))
        write(broken, text.replace(needle, loop, 1))
        _rc, out = run_runner(repo)
        rows = item_rows(read(result_paths(out)[0]))
        ordered = sorted(rows, key=lambda row: int(row["start"]))
        overlapping = [(earlier["item"], later["item"]) for earlier, later
                       in zip(ordered, ordered[1:]) if int(later["start"]) < int(earlier["end"])]
        self.assertTrue(overlapping,
                        "the faked runner still ran its two items one after the other, so this"
                        " falsification proves nothing: %s" % rows)

    def test_a_module_that_declares_one_item_collects_one(self):
        repo = make_fake_bench("serial-one-item")
        probe = os.path.join(repo, "benchmarks", "probe_items.py")
        text = read(probe)
        marker = "# BENCH-ITEM: probe_second -- one read-only probe on the fake bench tree"
        self.assertIn(marker, text, "the fixture no longer declares the second item")
        single = text.replace(marker, "", 1)
        single = single[:single.index("BENCH_ITEMS = (")] + ONE_ITEM_MODULE
        write(probe, single)
        rc, out = run_runner(repo, "--list")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 benchmark item(s) collected", out)


class TheRunnerCliRefusalTest(unittest.TestCase):

    def test_an_unknown_argument_is_refused_by_name(self):
        repo = make_fake_bench("runner-unknown")
        rc, out = run_runner(repo, "--jobs", "2")
        self.assertEqual(rc, bench_exit("EXIT_BAD_ARGUMENTS"), out)
        self.assertIn("--jobs", out, out)
        self.assertIn("is not an argument of the bench runner", out)
        self.assertIn("--mmdm EXE", out,
                      "the verdict has to show the whole runner surface: %s" % out)

    def test_list_takes_no_measured_binary(self):
        repo = make_fake_bench("runner-list-mmdm")
        rc, out = run_runner(repo, "--list", "--mmdm", "no-such.exe")
        self.assertEqual(rc, bench_exit("EXIT_BAD_ARGUMENTS"), out)
        self.assertIn("--list only collects", out)

    def test_a_missing_premise_row_is_red_and_names_the_premise(self):
        repo = make_fake_bench("runner-missing-premise")
        results = os.path.join(repo, "out")
        broken = os.path.join(repo, "benchmarks", "premises.py")
        text = read(broken)
        needle = '        _cell("machine-awake", awake_cell()),'
        self.assertIn(needle, text,
                      "the premises no longer carry machine-awake where this criterion looks")
        write(broken, text.replace(needle + "\n", "", 1))
        rc, out = run_runner(repo, "--results", results)
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("machine-awake", out,
                      "the red has to name which premise is missing: %s" % out)
        self.assertEqual(result_files(results), [],
                         "a run that could not write its premises may not write a result file"
                         " either: %s" % result_files(results))


class TheMachinePremiseIsHardTest(unittest.TestCase):

    def test_every_cell_measuring_is_green_and_one_cell_that_cannot_is_refused_by_name(self):
        repo = make_fake_bench("premise-window-missing")
        green, refused = os.path.join(repo, "out-green"), os.path.join(repo, "out-refused")
        rc, out = run_runner(repo, "--results", green)
        self.assertEqual(rc, 0, "with every cell measurable this run is green: %s" % out)
        self.assertEqual(len(result_files(green)), 2,
                         "a green run leaves its two files: %s" % result_files(green))

        rc, out = run_runner(repo, "--results", refused, env=without_the_window_binary(repo))
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("window-exe cannot be measured for this run", out,
                      "the red has to name the cell that cannot be measured: %s" % out)
        self.assertIn(GUI_EXE_ENV, out, "the red has to say what to give for it: %s" % out)
        self.assertEqual(result_files(refused), [],
                         "a refused run wrote a result file anyway: %s" % result_files(refused))
        self.assertIn("no result file was written", out,
                      "the refusal has to say that it left no reading behind: %s" % out)
        self.assertNotIn("[FILE] ", out, "it refused and reported a result file anyway: %s" % out)
        self.assertNotIn("bench item ", out, "it refused and started measuring anyway: %s" % out)

    def test_a_binary_that_is_not_on_disk_is_a_missing_premise(self):
        repo = make_fake_bench("premise-no-binary")
        results = os.path.join(repo, "out")
        rc, out = run_runner(repo, "--mmdm", os.path.join(repo, "build", "no-such.exe"),
                             "--results", results)
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("exe-sha256 cannot be measured for this run", out, out)
        self.assertIn("--mmdm", out, "the red has to name the escape hatch: %s" % out)
        self.assertEqual(result_files(results), [], result_files(results))

    def test_every_machine_premise_that_cannot_be_measured_refuses_by_name(self):
        for key in PREMISE_CELLS:
            with self.subTest(cell=key):
                repo = make_fake_bench("premise-" + key)
                results = os.path.join(repo, "out")
                break_premise_cell(repo, key)
                rc, out = run_runner(repo, "--results", results)
                self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
                self.assertIn("%s cannot be measured for this run" % key, out, out)
                self.assertIn(BROKEN_NEED, out,
                              "the red has to say what to give for %r: %s" % (key, out))
                self.assertEqual(result_files(results), [], result_files(results))

    def test_the_entry_point_passes_the_missing_premise_refusal_through(self):
        repo = make_fake_bench("entry-premise-window")
        rc, out = run_entry(repo, "--no-build", env=without_the_window_binary(repo))
        self.assertEqual(rc, bench_exit("EXIT_PREMISE_MISSING"), out)
        self.assertIn("window-exe cannot be measured for this run", out, out)
        self.assertNotIn("[OK] bench", out)


class TheItemIdentityIsSoftTest(unittest.TestCase):

    def test_a_complete_run_and_a_run_with_one_invalid_reading_read_differently(self):
        clean = make_fake_bench("identity-clean")
        rc, out = run_runner(clean)
        self.assertEqual(rc, 0, out)
        clean_text, _clean_twin = result_paths(out)
        clean_body = read(clean_text)
        self.assertEqual(RUN_ROW.search(clean_body).group("invalid"), "0", clean_body)
        self.assertNotIn("missing-premise", clean_body, clean_body)
        self.assertEqual([row["invalid"] for row in item_rows(clean_body)], ["-", "-"], clean_body)

        broken = make_fake_bench("identity-one-missing")
        replace_identity(broken, *[drop[1:] for drop in IDENTITY_DROPS if drop[0] == "preview"][0])
        rc2, out2 = run_runner(broken)
        self.assertEqual(rc2, bench_exit("EXIT_ITEM_INVALID"), out2)
        broken_text, broken_twin = result_paths(out2)
        broken_body = read(broken_text)
        rows = item_rows(broken_body)
        self.assertEqual([row["item"] for row in rows], ["probe_first", "probe_second"], broken_body)
        self.assertEqual(rows[0]["status"], "measured", rows[0])
        self.assertEqual(rows[0]["invalid"], "-", rows[0])
        self.assertTrue(rows[1]["invalid"].startswith("missing-premise"),
                        "the reading without an identity has to be marked invalid: %s" % rows[1])
        self.assertIn("preview", rows[1]["invalid"],
                      "the invalid line has to name the cell that is missing: %s" % rows[1])
        run = RUN_ROW.search(broken_body)
        self.assertEqual((run.group("items"), run.group("measured"), run.group("invalid")),
                         ("2", "1", "1"),
                         "one complete run and one invalid reading are two different things: %s"
                         % run.group(0))
        self.assertEqual(sorted({row[0] for row in READING_ROW.findall(result_body(broken_body))}),
                         ["probe_first", "probe_second"], broken_body)
        self.assertTrue(os.path.isfile(broken_twin), broken_twin)

    def test_each_identity_cell_that_is_dropped_is_named_in_that_reading(self):
        for key, old, new in IDENTITY_DROPS:
            with self.subTest(cell=key):
                repo = make_fake_bench("identity-drop-" + key)
                replace_identity(repo, old, new)
                rc, out = run_runner(repo)
                self.assertEqual(rc, bench_exit("EXIT_ITEM_INVALID"), out)
                rows = item_rows(read(result_paths(out)[0]))
                broken = [row for row in rows if row["item"] == "probe_second"][0]
                self.assertTrue(broken["invalid"].startswith("missing-premise"), broken)
                self.assertIn(key, broken["invalid"], broken)
                untouched = [row for row in rows if row["item"] == "probe_first"][0]
                self.assertEqual((untouched["status"], untouched["invalid"]), ("measured", "-"),
                                 untouched)

    def test_an_identity_cell_that_is_only_blank_is_as_missing_as_an_absent_one(self):
        for key, old, new in IDENTITY_BLANKS:
            with self.subTest(cell=key):
                repo = make_fake_bench("identity-blank-" + key)
                replace_identity(repo, old, new)
                rc, out = run_runner(repo)
                self.assertEqual(rc, bench_exit("EXIT_ITEM_INVALID"), out)
                rows = item_rows(read(result_paths(out)[0]))
                broken = [row for row in rows if row["item"] == "probe_second"][0]
                self.assertTrue(broken["invalid"].startswith("missing-premise"), broken)
                self.assertIn(key, broken["invalid"], broken)

    def test_a_two_arm_identity_is_a_legal_shape_and_stays_valid(self):
        repo = make_fake_bench("identity-two-arms")
        replace_identity(repo, '            "preview": "export",\n',
                         '            "preview": "real-time + export (one offscreen window each, in'
                         ' this one run)",\n')
        replace_identity(repo, '            "world_frame": 0,\n',
                         '            "world_frame": "real-time 600 / export 600",\n')
        replace_identity(repo, '            "start_frame": 0,\n',
                         '            "start_frame": "real-time 0 / export 0",\n')
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, "a two-arm identity is a legal shape (ticket 04), so this run is"
                                " green: %s" % out)
        text_path, twin_path = result_paths(out)
        rows = item_rows(read(text_path))
        self.assertEqual([(row["status"], row["invalid"]) for row in rows],
                         [("measured", "-"), ("measured", "-")], rows)
        body = read(text_path)
        self.assertIn("real-time + export (one offscreen window each, in this one run)", body, body)
        self.assertIn("real-time 600 / export 600", body, body)
        records = [json.loads(line) for line in read(twin_path).splitlines() if line.strip()]
        items = [item for item in records if item.get("kind") == "item"]
        self.assertEqual(items[0]["world_frame"], "real-time 600 / export 600", items[0])

    def test_each_item_line_says_which_binary_its_reading_came_from_and_what_its_identity_is(self):
        repo = make_fake_bench("identity-declared")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        text_path, twin_path = result_paths(out)
        body = read(text_path)
        rows = item_rows(body)
        self.assertEqual([row["guest"] for row in rows],
                         ["bench-probe-guest.exe", "bench-probe-guest.exe"],
                         "every item line has to say which binary its reading came from: %s" % body)
        identities = IDENTITY_ROW.findall(result_body(body))
        self.assertEqual([row[:4] for row in identities],
                         [("probe_first", "bench-probe --read-only --tag first", "export", "0"),
                          ("probe_second", "bench-probe --read-only --tag second", "realtime", "12")],
                         "the identity rows have to carry the command line it ran, the preview and"
                         " the world's frames: %s" % identities)
        records = [json.loads(line) for line in read(twin_path).splitlines() if line.strip()]
        items = [item for item in records if item.get("kind") == "item"]
        self.assertEqual([(item["preview"], item["world_frame"], item["start_frame"])
                          for item in items],
                         [("export", 0, 0), ("realtime", 12, 3)],
                         "the machine readable twin carries the same identity: %s" % items)

    def test_the_header_names_both_binaries_with_their_own_sha256(self):
        repo = make_fake_bench("premise-both-binaries")
        rc, out = run_runner(repo)
        self.assertEqual(rc, 0, out)
        header = header_fields(read(result_paths(out)[0]))
        for key in PREMISE_KEYS:
            self.assertIn(key, header, "the header carries no premise for %s: %s" % (key, header))
        cli = os.path.join(repo, "build", "mmdm.exe")
        window = os.path.join(repo, "build", "mmdm_gui.exe")
        self.assertEqual(header["exe"], cli, header)
        self.assertEqual(header["exe-sha256"], sha256_of(cli), header)
        self.assertEqual(header["window-exe"], window, header)
        self.assertEqual(header["window-exe-sha256"], sha256_of(window), header)
        self.assertNotEqual(header["exe-sha256"], header["window-exe-sha256"],
                            "two binaries are two files: one sha cannot stand for both: %s" % header)

# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("the-entry-point-arguments",
              "入口的参数与退出码那 6 条：每条各造一棵自己的假树（entry-build-arg / -mixed / "
              "own-exe / novalue / unknown / 退出码那一张表读的是源码），跑完就完，与另外五块不相交。",
              TheEntryPointArgumentRoutingTest.test_a_build_argument_is_refused_by_name_and_names_the_build_command,
              TheEntryPointArgumentRoutingTest.test_a_build_argument_next_to_a_runner_argument_is_still_refused_by_name,
              TheEntryPointArgumentRoutingTest.test_own_exe_implies_no_build_and_says_so,
              TheEntryPointArgumentRoutingTest.test_a_flag_without_its_value_is_refused_by_name,
              TheEntryPointArgumentRoutingTest.test_an_unknown_argument_is_refused_by_name,
              TheEntryPointArgumentRoutingTest.test_the_bench_exit_segment_is_declared_in_both_places),

        block("the-two-products-of-one-run",
              "一次跑留下的那两份读数那 3 条：runner-result-file / item-raises / runner-no-reading 各是"
              "自己那棵树，读的是那棵树自己写下的两份文件，与另外五块不相交。",
              TheRunnerResultFileTest.test_one_run_leaves_both_files_with_the_premises_and_the_readings,
              TheRunnerResultFileTest.test_a_run_whose_item_blew_up_is_still_read_one_row_per_item,
              TheRunnerResultFileTest.test_a_run_without_the_reading_lines_is_red_and_names_them),

        block("the-collection-is-serial",
              "收集那 3 条：serial-two-items / serial-parallel / serial-one-item 三棵自己的树，判的是那"
              "一次跑里两条待测项的时间窗有没有重叠 —— 那只在**它自己那次跑**里成立，与另外五块不相交。",
              TheCollectionIsSerialTest.test_collection_collects_two_items_and_they_did_not_run_in_parallel,
              TheCollectionIsSerialTest.test_a_parallel_run_is_red_and_names_the_overlap,
              TheCollectionIsSerialTest.test_a_module_that_declares_one_item_collects_one),

        block("the-runner-refusals",
              "runner 自己那几个具名拒绝（不认识的那个参数 / --list 不收被量二进制 / 缺一行前提）："
              "各一棵自己的树，与另外五块不相交。",
              TheRunnerCliRefusalTest.test_an_unknown_argument_is_refused_by_name,
              TheRunnerCliRefusalTest.test_list_takes_no_measured_binary,
              TheRunnerCliRefusalTest.test_a_missing_premise_row_is_red_and_names_the_premise),

        block("the-machine-premise-is-hard",
              "机器前提是硬的那 4 条：缺窗口那一份二进制、被量二进制不在盘上、逐格各自弄坏一次、以及"
              "入口把那条拒绝原样转交 —— 每条都在自己那棵树上把**那一格**弄坏（premise-<格名> 各一棵），"
              "彼此不相交，也不碰另外五块的树。这是两块最贵之一：它把同一条命令跑了十来遍。",
              TheMachinePremiseIsHardTest.test_every_cell_measuring_is_green_and_one_cell_that_cannot_is_refused_by_name,
              TheMachinePremiseIsHardTest.test_a_binary_that_is_not_on_disk_is_a_missing_premise,
              TheMachinePremiseIsHardTest.test_every_machine_premise_that_cannot_be_measured_refuses_by_name,
              TheMachinePremiseIsHardTest.test_the_entry_point_passes_the_missing_premise_refusal_through),

        block("the-item-identity-is-soft",
              "待测项身份是软的那 6 条：identity-clean / -one-missing / -drop-<格> / -blank-<格> / "
              "-two-arms / -declared，加上两份二进制各自的 sha256 那一棵 —— 每一条都在自己那棵树上"
              "缺或改一格，与另外五块不相交。",
              TheItemIdentityIsSoftTest.test_a_complete_run_and_a_run_with_one_invalid_reading_read_differently,
              TheItemIdentityIsSoftTest.test_each_identity_cell_that_is_dropped_is_named_in_that_reading,
              TheItemIdentityIsSoftTest.test_an_identity_cell_that_is_only_blank_is_as_missing_as_an_absent_one,
              TheItemIdentityIsSoftTest.test_a_two_arm_identity_is_a_legal_shape_and_stays_valid,
              TheItemIdentityIsSoftTest.test_each_item_line_says_which_binary_its_reading_came_from_and_what_its_identity_is,
              TheItemIdentityIsSoftTest.test_the_header_names_both_binaries_with_their_own_sha256),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
