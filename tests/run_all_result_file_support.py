#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402
import tmp_root           # noqa: E402


FAILING = '''import unittest


class FailingProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.fail("deliberately red: this case is supposed to fail")

    def test_case_1(self):
        self.assertTrue(True)
'''


HEADER_KEYS = ("tier", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc", "verdict",
               "run_id", "checkout", "exe_mtime", "cpu_count", "stale_binary")

HEADER_KEYS_NOBODY_HANDS_IN = ("load",)


CASE_ROW = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                      r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) "
                        r"blocks=(?P<blocks>\d+) window_cold_starts=(?P<cold>\d+) "
                        r"window_cold_start_budget=(?P<budget>\S+)$")


BLOCK_ROW = re.compile(r"^\[BLOCK\] module=(?P<module>\S+) block=(?P<block>\S+) pid=(?P<pid>\S+) "
                       r"rc=(?P<rc>\S+) elapsed=(?P<elapsed>\S+) cases=(?P<cases>\d+)$")
DEATH_ROW = re.compile(r"^\[BLOCK-DEATH\] module=(?P<module>\S+) block=(?P<block>\S+) rc=(?P<rc>\S+) "
                       r"died_on=(?P<died_on>\S+) output=(?P<output>.*) transcript=(?P<transcript>.*)$")


def case_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[CASE] "):
            continue
        match = CASE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def module_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[MODULE] "):
            continue
        match = MODULE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def block_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK] "):
            continue
        match = BLOCK_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def scratch_root_for(repo):
    return os.path.join(repo, "build", os.path.basename(tmp_root.TEST_TMP))


def scene_landing_for(repo, module, index=1):
    scene, transcript = run_all.block_scene_paths(index, module, run_all.WHOLE_MODULE_BLOCK)
    directory = os.path.join(scratch_root_for(repo), os.path.basename(run_all.scene_dir()))
    os.makedirs(directory, exist_ok=True)
    return (directory,
            os.path.join(directory, os.path.basename(scene)),
            os.path.join(directory, os.path.basename(transcript)))


def death_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK-DEATH] "):
            continue
        match = DEATH_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def death_row_of(body, module):
    return [row for row in death_rows(body) if row.get("module") == module]


def case_row_problems(rows, expected_total):
    problems = []
    if len(rows) != expected_total:
        problems.append("the file holds %d [CASE] lines while %d cases were collected (a case needs exactly one line)"
                        % (len(rows), expected_total))
    for row in rows:
        if "raw" in row:
            problems.append("this line is not shaped like [CASE] module=... case=... status=... elapsed=...: %s" % row["raw"])
            continue
        if not row.get("elapsed"):
            problems.append("%s / %s: the elapsed field is empty" % (row["module"], row["case"]))
    return problems


def records_of(proc):
    path = run_all.jsonl_path(harness.result_path(proc))
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().splitlines()]


def consumer_modules():
    return {name + ".py": 'import unittest\n\n\nclass P(unittest.TestCase):\n'
                           '    def test_p(self):\n        self.assertTrue(True)\n'
            for name in run_all.PACKAGE_STAGE_CONSUMERS}


CRASHING_CASE = '''import os
import unittest


class CrashProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        os._exit(3)
'''


def header_keys(body):
    keys = []
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            keys.append(line.split(" = ", 1)[0].strip())
    return keys


def header_verdict(body):
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if line.startswith("verdict = "):
            return line.split(" = ", 1)[1].strip()
    return ""


def header_cell_problems(body):
    keys = header_keys(body)
    problems = []
    for key in HEADER_KEYS:
        if key not in keys:
            problems.append("the file header carries no %s cell" % key)
    for key in HEADER_KEYS_NOBODY_HANDS_IN:
        if key in keys:
            problems.append("the file header still carries a hand-written %s cell: a tier run must not"
                            " ask anyone whether this machine was busy" % key)
    return problems


FAKE_GIT_COMMITTER = ("-c", "user.email=fixture@example.invalid", "-c", "user.name=fixture",
                      "-c", "commit.gpgsign=false")


def make_the_exe_older_than_the_sources(repo):
    exe = os.path.join(repo, "build", "mmdm.exe")
    os.utime(exe, (harness.OLD - 600.0, harness.OLD - 600.0))
    return exe


def run_git(repo, *args):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    assert proc.returncode == 0, "the fixture own git could not run (%s): %s" % (args, proc.stderr)
    return proc.stdout


def cells_of(body):
    cells = {}
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            key, value = line.split(" = ", 1)
            cells[key.strip()] = value
    return cells


def prepare_a_tree_that_can_be_asked(repo, dirty=False):
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "tools", "hashing.py"), os.path.join(repo, "tools", "hashing.py"))
    with open(os.path.join(repo, "marker.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("a tracked file, so this tree has something to be dirty about\n")
    with open(os.path.join(repo, ".gitignore"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("build/\n__pycache__/\n")
    run_git(repo, "init", "-q")
    run_git(repo, "add", "-A")
    run_git(repo, *FAKE_GIT_COMMITTER, "commit", "-q", "-m", "the fixture commit")
    if dirty:
        with open(os.path.join(repo, "marker.txt"), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("an uncommitted line\n")
    return {"head": run_git(repo, "rev-parse", "--short", "HEAD").strip(),
            "branch": run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()}


BLOCK_TAIL_FIXED = (
    '                                  log_tail=block["log_tail"] or "-",',
    '                                  log_tail="-",   # 反证臂：这一格不再读现场')

