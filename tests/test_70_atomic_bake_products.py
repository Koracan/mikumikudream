#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import ctypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_59_window_wiring import run_raw, text_of  # noqa: E402
import ground_truth as gt  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_PRODUCT = "single-joint-pendulum_baked.vmd"
REAL_PRODUCT = "miku_baked.vmd"

TMP = tmp_root.tmp_dir("t70-atomic-bake")

#  这一族的调用点：探针收的是一份脚本（一条一条算子调用），不再是一串 --op 动词。
THE_SCRIPTS = tmp_root.tmp_dir("the-window-probe-scripts")

STEP_LINE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")


def one_call(name, **params):
    return (name, params)


def the_fixtures_opened(model=FIXTURE_MODEL, motion=FIXTURE_MOTION):
    return (one_call("open_model", path=model), one_call("open_motion", path=motion))


def script_source(calls, catching=True):
    """一份脚本：catching=True 时每条调用都被接住（探针只印事实，判据自己比对）；
    catching=False 时每条调用都照旧跑完、跑完再按"有没有拒绝"收尾，于是这一跑不以绿收场。"""
    lines = ["import mmdm", "import sys", "", "REFUSED = []", ""]
    if catching:
        lines += ["def call(name, **params):", "    try:",
                  "        mmdm.invoke_operator(name, **params)", "    except Exception:", "        pass", ""]
    else:
        lines += ["def call(name, **params):", "    try:",
                  "        answer = mmdm.invoke_operator(name, **params)", "    except Exception as problem:",
                  "        REFUSED.append((name, str(problem)))", "        return",
                  "    if not (answer or {}).get('ok', True):",
                  "        REFUSED.append((name, (answer or {}).get('message')))", ""]
    for name, params in calls:
        rendered = "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
        lines.append("call(%r%s)" % (name, rendered))
    if not catching:
        lines += ["", "if REFUSED:", "    print('the script was refused: %r' % (REFUSED,))", "    sys.exit(1)"]
    return "\n".join(lines) + "\n"


def script_path(source):
    os.makedirs(THE_SCRIPTS, exist_ok=True)
    path = os.path.join(THE_SCRIPTS, "calls-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def run_probe(*calls, **kwargs):
    env = kwargs.pop("env", None) or {}
    catching = kwargs.pop("catching", True)
    if kwargs:
        raise TypeError("run_probe got unexpected keyword arguments: %r" % (kwargs,))
    return run_raw("python", "--profile", "none", "--script", script_path(script_source(calls, catching)), env=env)


def steps(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = STEP_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["state_fields"] = {m.group("key"): m.group("value").strip("'")
                                      for m in STATE_FIELD.finditer(fields["state"])}
            out.append(fields)
    return out


def one_step(proc, index):
    for step in steps(proc):
        if int(step["index"]) == index:
            return step
    raise AssertionError("the probe printed no [STEP] line for op #%d:\n%s" % (index, text_of(proc)))

SCRATCH_PREFIX = "mmdm-export-baked-vmd-"
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SYSTEM_CODE = re.compile(r"(system error code|Win32 error|win32 error|errno)[^0-9]{0,4}\d+")

# MMDM_EXPORT_PROGRESS=stdout 是产品的自报出口：不设它时产品逐字不变
REPORT_SEAM = "MMDM_EXPORT_PROGRESS"
REPORT_MODE = "stdout"
# [PROGRESS] export event=<n> frame=<done>/<total>；[COMMIT] export event=rename path=… bytes=… sha256=… events=…
PROGRESS_EVENT = re.compile(r"^\[PROGRESS\] export event=(?P<index>\d+) (?P<detail>\S.*)$")
COMMIT_EVENT = re.compile(r"^\[COMMIT\] export event=(?P<event>\S+) path=(?P<path>.+?) bytes=(?P<bytes>\d+) "
                          r"sha256=(?P<sha256>[0-9a-f]{64}) events=(?P<events>\d+)$")

START = "start"
COMMIT = "commit"
SCRATCH_SAMPLE_EVERY = 50

OBSERVED_ABSENT = "absent"
OBSERVED_UNREADABLE = "unreadable"
OBSERVED_BYTES = "bytes"

VERDICT_ABSENT = "absent"
VERDICT_UNREADABLE = "unreadable"
VERDICT_FINAL = "final"
VERDICT_NOT_FINAL = "not-final"

# 改名那一刻 Windows 会拒绝打开目标路径：读不到是环境给的，要数出来并设上界
UNREADABLE_LIMIT = 20
UNREADABLE_RUN_LIMIT = 5

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_PROFILES_DIR")


def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def tail(text, limit=4000):
    return (text or "")[-limit:]


def one_line(text, limit=200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def same_path(path):
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def observe_product(path, with_blob=False):
    try:
        with open(path, "rb") as handle:
            blob = handle.read()
    except FileNotFoundError:
        return (OBSERVED_ABSENT, None)
    except OSError as error:
        return (OBSERVED_UNREADABLE, str(error))
    payload = (len(blob), hashing.sha256_bytes(blob))
    if with_blob:
        return (OBSERVED_BYTES, payload + (blob,))
    return (OBSERVED_BYTES, payload)


def classify_observation(observation, final_sha):
    kind, payload = observation
    if kind == OBSERVED_ABSENT:
        return VERDICT_ABSENT
    if kind == OBSERVED_UNREADABLE:
        return VERDICT_UNREADABLE
    return VERDICT_FINAL if payload[1] == final_sha else VERDICT_NOT_FINAL


def unreadable_account(observations):
    account = {"unreadable": 0, "longest_unreadable_run": 0}
    run = 0
    for _, observation in observations:
        if observation[0] == OBSERVED_UNREADABLE:
            run += 1
            account["unreadable"] += 1
            account["longest_unreadable_run"] = max(account["longest_unreadable_run"], run)
        else:
            run = 0
    return account


def unreadable_excuse(unreadable, longest_unreadable_run):
    if unreadable <= UNREADABLE_LIMIT and longest_unreadable_run <= UNREADABLE_RUN_LIMIT:
        return ""
    return ("产物长时间读不回来：%d 次读不到（上界 %d）、最长连续 %d 次（上界 %d）"
            % (unreadable, UNREADABLE_LIMIT, longest_unreadable_run, UNREADABLE_RUN_LIMIT))


def tally_observations(observations, final_sha):
    account = dict(unreadable_account(observations))
    account.update({"states": [], "not_final": [], "read": 0, "absent": 0})
    seen = set()
    for marker, observation in observations:
        verdict = classify_observation(observation, final_sha)
        if verdict == VERDICT_ABSENT:
            account["absent"] += 1
            continue
        if verdict == VERDICT_UNREADABLE:
            continue
        account["read"] += 1
        size, digest = observation[1][:2]
        if (size, digest) in seen:
            continue
        seen.add((size, digest))
        account["states"].append((marker, size, digest))
        if verdict == VERDICT_NOT_FINAL:
            account["not_final"].append((marker, size, digest))
    return account


def read_once(path, with_blob=False):
    observation = observe_product(path, with_blob)
    kind, payload = observation
    if kind == OBSERVED_BYTES:
        return observation
    if kind == OBSERVED_ABSENT:
        raise AssertionError("reading the product back once: %s is NOT on disk at all" % path)
    raise AssertionError("reading the product back once: %s could not be read (%s) -- this criterion reads"
                         " once and names what it saw, it does not retry (a retry loop is what makes a"
                         " verdict depend on how busy this machine is)" % (path, payload))


def read_once_text(path):
    return read_once(path, with_blob=True)[1][2].decode("utf-8")


def digest_on_disk(path):
    return read_once(path)[1][1]


def progress_event(line):
    match = PROGRESS_EVENT.match(line.strip())
    return match.groupdict() if match is not None else None


def commit_event(line):
    match = COMMIT_EVENT.match(line.strip())
    return match.groupdict() if match is not None else None


def commit_of(commits, path):
    wanted = same_path(path)
    for row in commits:
        if same_path(row["path"]) == wanted:
            return row
    return None


def commit_line(text, path):
    rows = [row for row in (commit_event(line) for line in (text or "").splitlines()) if row is not None]
    return commit_of(rows, path)


def strip_own_report(text):
    return "".join(line for line in (text or "").splitlines(True)
                   if not line.startswith("[PROGRESS] export ") and not line.startswith("[COMMIT] export "))


def work(name):
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(os.path.dirname(path) or TMP, exist_ok=True)
    return path


def work_dir(name):
    path = work(name)
    os.makedirs(path, exist_ok=True)
    return path


def cli_exe():
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def probe_env(extra=None):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    env[REPORT_SEAM] = REPORT_MODE
    for name, value in (extra or {}).items():
        env[name] = value
    return env


def gui_argv(calls, profile="none"):
    return ["python", "--profile", profile, "--script", script_path(script_source(calls))]


def start_gui_probe(cwd, calls, profile="none", extra_env=None):
    return subprocess.Popen([gui_environment().exe] + gui_argv(calls, profile), cwd=cwd,
                            env=probe_env(extra_env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")


def probe_text(proc):
    return "".join(proc.reader.lines)


def probe_steps(proc):
    return steps(types.SimpleNamespace(stdout=probe_text(proc)))


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None)
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=probe_env(extra), cwd=ROOT)


def cli_bake(model, motion, out_dir, env=None):
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    return run_cli("bake", "--model", model, "--motion", motion, "--output-dir", out_dir,
                   "--physics", "off", env=env)


def repo_relative(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def scratch_names(root):
    try:
        entries = os.listdir(root)
    except OSError:
        return set()
    return set(name for name in entries if name.startswith(SCRATCH_PREFIX))


class Drain(threading.Thread):

    def __init__(self, stream, log_path=None):
        threading.Thread.__init__(self)
        self.daemon = True
        self.stream = stream
        self.handle = open(log_path, "w", encoding="utf-8") if log_path else None
        self.lines = []

    def take(self, line):
        self.lines.append(line)
        if self.handle is not None:
            self.handle.write(line)
            self.handle.flush()

    def run(self):
        for line in self.stream:
            self.take(line)

    @property
    def text(self):
        return "".join(self.lines)


class ProductWatcher(Drain):

    def __init__(self, stream, product, scratch_root=None, log_path=None):
        Drain.__init__(self, stream, log_path)
        self.product = product
        self.scratch_root = scratch_root
        self.events = []
        self.looks = []
        self.commits = []
        self.scratch_seen = set()
        self.scratch_simultaneous_max = 0

    def look(self, marker):
        observation = observe_product(self.product)
        self.looks.append((marker, observation))
        return observation

    def sample_scratch(self):
        names = scratch_names(self.scratch_root)
        self.scratch_seen |= names
        self.scratch_simultaneous_max = max(self.scratch_simultaneous_max, len(names))

    def take(self, line):
        Drain.take(self, line)
        event = progress_event(line)
        if event is not None:
            self.events.append(event)
            self.look(int(event["index"]))
            if self.scratch_root is not None and len(self.events) % SCRATCH_SAMPLE_EVERY == 0:
                self.sample_scratch()
            return
        commit = commit_event(line)
        if commit is not None:
            self.commits.append(commit)
            if same_path(commit["path"]) == same_path(self.product):
                self.look(COMMIT)
                if self.scratch_root is not None:
                    self.sample_scratch()

    def run(self):
        self.look(START)
        if self.scratch_root is not None:
            self.sample_scratch()
        Drain.run(self)


def the_reading(watcher, path):
    reading = {"path": path,
               "events": [int(event["index"]) for event in watcher.events],
               "looks": list(watcher.looks),
               "commit": commit_of(watcher.commits, path),
               "disk": None,
               "disk_note": "",
               "report_tail": ""}
    try:
        reading["disk"] = read_once(path)[1][:2]
    except AssertionError as error:
        reading["disk_note"] = str(error)
    return reading


COMMIT_MISSING = "the premise did not hold: that event was never reported"
DIGEST_NOT_THIS_RUN = "this digest is not this run's"


def watched_path_problems(reading, path):
    problems = []
    commit = reading["commit"]
    events = reading["events"]
    looks = reading["looks"]
    if commit is None:
        return ["%s -- the export reported no commit event (the one rename) for %s. Without it no criterion"
                " can tell 'the product was installed by one rename' from 'something is on that path'; the"
                " export's own report of its progress is in the run's stdout: %s"
                % (COMMIT_MISSING, path, one_line(reading.get("report_tail", "")))]
    if not looks:
        problems.append("this criterion never looked at the product path at all: it consumed %d progress"
                        " event(s) of the export's own report and took not one look at %s -- a verdict from"
                        " no look judges nothing" % (len(events), path))
    if events != list(range(1, len(events) + 1)):
        problems.append("the export's own numbering of its progress events is not 1..N without a gap or a"
                        " repeat: %s -- an event the export never let out leaves this criterion without"
                        " its witness (it watched %d event(s))" % (short_list(events), len(events)))
    per_event = [marker for marker, _ in looks if isinstance(marker, int)]
    if per_event != events:
        problems.append("this criterion looked at the product path %d time(s) while the export reported %d"
                        " progress event(s): one look per reported event is what makes 'I watched every one"
                        " of those events without missing one' true" % (len(per_event), len(events)))
    if int(commit["events"]) != len(events):
        problems.append("the export's commit line says it reported %s progress event(s), %d of them reached"
                        " this criterion: the product's own count and what it let out do not agree"
                        % (commit["events"], len(events)))
    if looks and looks[0][1][0] != OBSERVED_ABSENT:
        problems.append("the premise did not hold: %s was not empty before the export reported anything"
                        " (the first look saw %s)" % (path, describe_observation(looks[0][1])))
    account = tally_observations(looks, commit["sha256"])
    if account["not_final"]:
        problems.append("the poll saw a product that exists but is not the final bytes: %s (the export"
                        " reported sha256=%s for that path)"
                        % (short_list(account["not_final"]), commit["sha256"]))
    disk = reading["disk"]
    if disk is None:
        problems.append("the path the export reported it installed could not be read back at all: %s"
                        % one_line(reading.get("disk_note", "")))
    elif (int(commit["bytes"]), commit["sha256"]) != (disk[0], disk[1]):
        problems.append("%s: the export reported %s byte(s) sha256=%s for %s, the bytes on that path are"
                        " %d byte(s) sha256=%s" % (DIGEST_NOT_THIS_RUN, commit["bytes"], commit["sha256"],
                                                   path, disk[0], disk[1]))
    excuse = unreadable_excuse(account["unreadable"], account["longest_unreadable_run"])
    if excuse:
        problems.append("%s: %s" % (path, excuse))
    return problems


def describe_observation(observation):
    kind, payload = observation
    if kind == OBSERVED_ABSENT:
        return "absent"
    if kind == OBSERVED_UNREADABLE:
        return "unreadable (%s)" % one_line(payload, 80)
    return "%d bytes sha256=%s" % (payload[0], payload[1][:16])


def short_list(items, limit=12):
    items = list(items)
    if len(items) <= limit:
        return str(items)
    return "%s ... (%d in all)" % (str(items[:limit]), len(items))


def reading_line(reading):
    commit = reading["commit"] or {}
    account = tally_observations(reading["looks"], commit.get("sha256") or "")
    chain = " -> ".join(state[2][:8] for state in account["states"]) or "(never read at all)"
    disk = reading["disk"]
    return ("the export numbered %d progress event(s) and this criterion looked %d time(s) (one look per"
            " event, plus the start and the commit); the commit names %s %s with sha256=%s; absent %d times /"
            " present %d times (read %d / unreadable at this instant %d, longest run %d, limit %d / run"
            " limit %d); %d distinct scene(s), %d non-final scene(s); disk: %s; scene chain: %s"
            % (len(reading["events"]), len([m for m, _ in reading["looks"] if isinstance(m, int)]),
               commit.get("event"), commit.get("path"), commit.get("sha256", ""), account["absent"],
               account["read"] + account["unreadable"], account["read"], account["unreadable"],
               account["longest_unreadable_run"], UNREADABLE_LIMIT, UNREADABLE_RUN_LIMIT,
               len(account["states"]), len(account["not_final"]),
               ("(unreadable)" if disk is None else "%d bytes sha256=%s" % (disk[0], disk[1][:16])), chain))


class ObservationClassifierTest(unittest.TestCase):

    FINAL_SHA = "f" * 64
    OTHER_SHA = "0" * 64
    DENIED = "Permission denied（errno 13）"
    SIZE = 4096

    def constructed(self):
        return [
            (START, (OBSERVED_ABSENT, None)),
            (1, (OBSERVED_UNREADABLE, self.DENIED)),
            (2, (OBSERVED_UNREADABLE, self.DENIED)),
            (3, (OBSERVED_BYTES, (self.SIZE, self.OTHER_SHA))),
            (4, (OBSERVED_BYTES, (self.SIZE, self.FINAL_SHA))),
            (5, (OBSERVED_UNREADABLE, self.DENIED)),
            (6, (OBSERVED_BYTES, (self.SIZE, self.FINAL_SHA))),
        ]

    def test_every_observation_gets_one_of_the_three_verdicts(self):
        verdicts = [classify_observation(observation, self.FINAL_SHA)
                    for _, observation in self.constructed()]
        self.assertEqual(verdicts, [VERDICT_ABSENT, VERDICT_UNREADABLE, VERDICT_UNREADABLE,
                                    VERDICT_NOT_FINAL, VERDICT_FINAL, VERDICT_UNREADABLE,
                                    VERDICT_FINAL],
                         "if it judges cannot-be-read-at-this-instant as a half-written-product-was-read (or the other way round), the verdict flips with the machine load")

    def test_the_tally_keeps_unreadable_out_of_the_not_final_states(self):
        account = tally_observations(self.constructed(), self.FINAL_SHA)
        self.assertEqual(account["not_final"], [(3, self.SIZE, self.OTHER_SHA)],
                         "'unreadable' was counted into the 'read a half-written product' column: %s" % account["not_final"])
        self.assertEqual(account["states"], [(3, self.SIZE, self.OTHER_SHA),
                                             (4, self.SIZE, self.FINAL_SHA)])
        self.assertEqual(account["unreadable"], 3)
        self.assertEqual(account["longest_unreadable_run"], 2)
        self.assertEqual(account["read"], 3)
        self.assertEqual(account["absent"], 1)

    def test_a_product_that_never_comes_back_is_red_by_its_own_name(self):
        forever = [(index, (OBSERVED_UNREADABLE, self.DENIED))
                   for index in range(UNREADABLE_LIMIT + 1)]
        self.assertIn("产物长时间读不回来", unreadable_excuse(**unreadable_account(forever)))
        self.assertEqual(unreadable_excuse(1, 1), "", "one or two instants of unreadability must not turn this criterion red")

    def test_a_long_run_of_unreadable_is_red_even_below_the_total_limit(self):
        stuck = [(index, (OBSERVED_UNREADABLE, self.DENIED))
                 for index in range(UNREADABLE_RUN_LIMIT + 1)]
        account = unreadable_account(stuck)
        self.assertEqual(account["unreadable"], UNREADABLE_RUN_LIMIT + 1)
        self.assertIn("产物长时间读不回来", unreadable_excuse(**account))

    def test_the_read_back_is_one_read(self):
        path = work("read-once/one-read.vmd")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = b"read back once, no retry"
        with open(path, "wb") as handle:
            handle.write(payload)
        calls = []
        original = observe_product

        def counting(observed_path, with_blob=False):
            calls.append(observed_path)
            return original(observed_path, with_blob)

        globals()["observe_product"] = counting
        try:
            size, digest = read_once(path)[1][:2]
        finally:
            globals()["observe_product"] = original
        self.assertEqual(calls, [path],
                         "the read back looked %d time(s) at %s: it is a retry loop again" % (len(calls), path))
        self.assertEqual((size, digest), (len(payload), hashing.sha256_bytes(payload)),
                         "what came back is not that batch of bytes")


class TheExportsOwnReportTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out_dir = work_dir("report-same-target")
        cls.seamed = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.out_dir, env={REPORT_SEAM: REPORT_MODE})
        cls.plain = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.out_dir, env={REPORT_SEAM: ""})
        cls.product = os.path.join(cls.out_dir, FIXTURE_PRODUCT)

    @staticmethod
    def events_of(blob):
        return [int(match.group("index"))
                for match in (PROGRESS_EVENT.match(line.strip()) for line in blob.splitlines())
                if match is not None]

    def test_with_the_seam_the_export_reports_every_event_and_its_commit(self):
        blob = text_of(self.seamed)
        self.assertEqual(self.seamed.returncode, 0, blob)
        events = self.events_of(blob)
        commit = commit_line(blob, self.product)
        self.assertEqual(events, list(range(1, len(events) + 1)),
                         "the export numbered its progress events %s: not 1..N without a gap" % short_list(events))
        self.assertGreater(len(events), 2,
                           "the export reported %d progress event(s) for a 41-frame fixture bake: that is not"
                           " the whole run" % len(events))
        self.assertIsNotNone(commit, "%s -- the export reported no commit event (the one rename) for %s:\n%s"
                             % (COMMIT_MISSING, self.product, tail(blob)))
        self.assertEqual(commit["event"], "rename",
                         "the commit event is not named as the one rename: %s" % commit)
        self.assertEqual(int(commit["events"]), len(events),
                         "the commit line says %s progress event(s) were reported, %d lines are on stdout"
                         % (commit["events"], len(events)))
        disk = digest_on_disk(self.product)
        self.assertEqual(commit["sha256"], disk,
                         "%s: the export reported sha256=%s for %s, the bytes on that path are sha256=%s"
                         % (DIGEST_NOT_THIS_RUN, commit["sha256"], self.product, disk))
        print("[T70] with $%s=%s: %d progress event(s), the commit names %s with sha256=%s"
              % (REPORT_SEAM, REPORT_MODE, len(events), commit["path"], commit["sha256"][:16]))

    def test_without_the_seam_not_one_line_and_the_answer_is_byte_for_byte_the_same(self):
        plain = text_of(self.plain)
        self.assertEqual(self.plain.returncode, 0, plain)
        self.assertNotIn("[PROGRESS] export", plain,
                         "the seam was not set and the export wrote progress lines anyway:\n%s" % tail(plain))
        self.assertNotIn("[COMMIT] export", plain,
                         "the seam was not set and the export wrote its commit line anyway:\n%s" % tail(plain))
        self.assertEqual(self.plain.stdout, strip_own_report(self.seamed.stdout),
                         "the seam changed the answer (not only the window):\n  without: %r\n  cleared: %r"
                         % (tail(self.plain.stdout, 1200), tail(strip_own_report(self.seamed.stdout), 1200)))
        commit = commit_line(text_of(self.seamed), self.product)
        self.assertIsNotNone(commit, COMMIT_MISSING)
        self.assertEqual(digest_on_disk(self.product), commit["sha256"],
                         "%s: the product the seam-on run reported is not the bytes on disk" % DIGEST_NOT_THIS_RUN)


class TheExportsOwnAccountTest(unittest.TestCase):

    PATH = "C:/somewhere-out/out.vmd"
    FINAL_SHA = "f" * 64

    def healthy(self):
        commit = {"event": "rename", "path": self.PATH, "bytes": "4096", "sha256": self.FINAL_SHA,
                  "events": "3"}
        looks = [(START, (OBSERVED_ABSENT, None)),
                 (1, (OBSERVED_ABSENT, None)),
                 (2, (OBSERVED_ABSENT, None)),
                 (3, (OBSERVED_BYTES, (4096, self.FINAL_SHA))),
                 (COMMIT, (OBSERVED_BYTES, (4096, self.FINAL_SHA)))]
        return {"path": self.PATH, "events": [1, 2, 3], "looks": looks, "commit": commit,
                "disk": (4096, self.FINAL_SHA), "disk_note": "", "report_tail": ""}

    def test_a_healthy_reading_is_empty(self):
        self.assertEqual(watched_path_problems(self.healthy(), self.PATH), [],
                         "the judgement is red on a reading where nothing is wrong (it is not a judgement at all)")

    def test_a_commit_that_was_never_reported_names_the_missing_event(self):
        reading = self.healthy()
        reading["commit"] = None
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(problems, "no commit event was reported and the judgement is still green: it has no teeth")
        self.assertTrue(all(COMMIT_MISSING in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertEqual(reading["events"], [1, 2, 3])

    def test_a_digest_that_is_not_this_runs_names_the_digest(self):
        reading = self.healthy()
        reading["disk"] = (4096, "0" * 64)
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(problems, "the bytes on disk are not the reported ones and the judgement is green")
        self.assertTrue(any(DIGEST_NOT_THIS_RUN in line for line in problems),
                        "that red does not name the digest: %s" % "\n".join(problems))

    def test_an_event_that_never_came_out_is_named(self):
        reading = self.healthy()
        reading["events"] = [1, 3]
        reading["looks"] = [(START, (OBSERVED_ABSENT, None)), (1, (OBSERVED_ABSENT, None)),
                            (3, (OBSERVED_BYTES, (4096, self.FINAL_SHA))),
                            (COMMIT, (OBSERVED_BYTES, (4096, self.FINAL_SHA)))]
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(any("numbering" in line for line in problems),
                        "an event the export never let out is not named: %s" % "\n".join(problems))

    def test_a_start_that_was_not_empty_names_the_premise(self):
        reading = self.healthy()
        reading["looks"] = [(START, (OBSERVED_BYTES, (4096, "1" * 64)))] + reading["looks"][1:]
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(any("was not empty before the export reported anything" in line for line in problems),
                        "a start that was not empty is not named as a premise: %s" % "\n".join(problems))

    def test_a_look_that_read_something_else_is_named(self):
        reading = self.healthy()
        reading["looks"] = [(START, (OBSERVED_ABSENT, None)),
                            (1, (OBSERVED_BYTES, (1234, "1" * 64))),
                            (2, (OBSERVED_ABSENT, None)),
                            (3, (OBSERVED_BYTES, (4096, self.FINAL_SHA))),
                            (COMMIT, (OBSERVED_BYTES, (4096, self.FINAL_SHA)))]
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(any("is not the final bytes" in line for line in problems),
                        "a half-written product that was really seen is not named: %s" % "\n".join(problems))

    def test_a_reading_that_was_never_taken_is_named(self):
        reading = self.healthy()
        reading["events"] = []
        reading["looks"] = []
        problems = watched_path_problems(reading, self.PATH)
        self.assertTrue(problems, "a reading with no look at all is green: the judgement judges nothing")
        self.assertTrue(any("never looked at the product path at all" in line for line in problems),
                        "that red does not name that no look was ever taken: %s" % "\n".join(problems))


class ProductLandsAtomicallyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reference_dir = work_dir("fixture-reference")
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.reference_dir)
        cls.reference_product = os.path.join(cls.reference_dir, FIXTURE_PRODUCT)
        cls.reference_commit = commit_line(text_of(cls.cli), cls.reference_product)
        cls.reference_sha = cls.reference_commit["sha256"] if cls.reference_commit else ""

    def test_the_reference_bake_is_green(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        self.assertIsNotNone(self.reference_commit,
                             "%s -- the fixture bake reported no commit event (the one rename) for %s:\n%s"
                             % (COMMIT_MISSING, self.reference_product, tail(text_of(self.cli))))
        self.assertRegex(self.reference_sha, SHA256, text_of(self.cli))

    def test_the_manifest_carries_the_digest_of_the_product_that_is_on_disk(self):
        document = read_once_text(os.path.join(self.reference_dir, "manifest.json"))
        self.assertIn(self.reference_sha, document,
                      "the manifest cell and the digest the export reported it wrote are not the same batch"
                      " of bytes:\n%s" % document[:4000])
        disk = read_once(self.reference_product)[1][:2]
        self.assertEqual((disk[0], disk[1]),
                         (int(self.reference_commit["bytes"]), self.reference_commit["sha256"]),
                         "%s: the export reported %s byte(s) sha256=%s for %s, the bytes on that path are"
                         " %d byte(s) sha256=%s" % (DIGEST_NOT_THIS_RUN, self.reference_commit["bytes"],
                                                    self.reference_commit["sha256"], self.reference_product,
                                                    disk[0], disk[1]))

    def test_a_product_somebody_else_holds_open_is_never_read_back(self):
        out_dir = work_dir("held-open-out")
        product = os.path.join(out_dir, FIXTURE_PRODUCT)
        token = hold_open(product)
        try:
            proc = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                           "--output-dir", out_dir, "--physics", "off")
        finally:
            release(token)
        blob = text_of(proc)
        verdict = locked_product_verdict(proc, blob, product, self.reference_sha)
        self.assertTrue(verdict["ok"], "%s\n%s" % (verdict["why"], blob))
        print("[T70] with the product held open exclusively: rc=%s; verdict=%s" % (proc.returncode, verdict["why"]))

    def test_a_failing_operator_that_names_nothing_is_a_named_defect(self):
        os.makedirs(TMP, exist_ok=True)
        model = os.path.join(TMP, "clobbered-model.pmx")
        shutil.copy2(absolute(FIXTURE_MODEL), model)
        relative_model = os.path.relpath(model, ROOT).replace(os.sep, "/")
        product = work("clobbered.vmd")
        proc = run_probe(one_call("open_model", path=relative_model), one_call("open_motion", path=FIXTURE_MOTION),
                         one_call("save_project", path=relative_model),
                         one_call("export_baked_vmd", path=product), catching=False)
        blob = text_of(proc)
        step = steps(proc)[-1]
        self.assertEqual(step["op"], "export_baked_vmd path=" + product, step["raw"])
        self.assertEqual(step["ok"], "0", "the operator failed, the action has to be ok=0: %s" % step["raw"])
        self.assertEqual(step["status"], "refused", step["raw"])
        self.assertNotEqual(proc.returncode, 0, blob)
        message = step["message"]
        self.assertIn("problem is empty", message, "an empty problem was not stated as a defect: %s" % message)
        self.assertIn("the last failure line", message, "the operator's own [FAIL] line was not laid out: %s" % message)
        self.assertIn(relative_model, message.replace(os.sep, "/"),
                      "the naming text does not carry that model that cannot be read back: %s" % message)
        self.assertNotIn("（内部错误）", message,
                         "an unnamed failure got rendered as an internal error again: %s" % message)
        self.assertFalse(os.path.exists(absolute(product)), "the failure left half a product behind: %s" % product)


class TwoProcessesOneRelativeTargetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.temp_root = tempfile.gettempdir()
        cls.scratch_before = scratch_names(cls.temp_root)
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.model_abs = absolute(cls.model)
        cls.motion_abs = absolute(cls.motion)

        cls.materialized = work("real/session-motion.vmd")
        os.makedirs(os.path.dirname(absolute(cls.materialized)), exist_ok=True)
        cls.materialize = subprocess.run(
            [os.path.join(ROOT, "build", "mmdm.exe"), "timeline_dump", "--output", absolute(TMP + "/real/materialize.json"),
             "--model", cls.model, "--motion", cls.motion, "--profile", "none", "--scrub", "0",
             "--project-write-motion", cls.materialized],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=probe_env(),
            cwd=ROOT)
        if cls.materialize.returncode != 0:
            raise AssertionError("could not materialize the motion bytes the CLI command needs:\n%s" % text_of(cls.materialize))

        cls.roots = [work_dir("root-a"), work_dir("root-b")]
        cls.products = [os.path.join(root, "out.vmd") for root in cls.roots]

        cls.cli_dir = absolute(TMP + "/real-cli-out")
        shutil.rmtree(cls.cli_dir, ignore_errors=True)
        os.makedirs(cls.cli_dir, exist_ok=True)
        cls.cli_product = os.path.join(cls.cli_dir, REAL_PRODUCT)
        # 算子那次写：字节先落暂存名、收尾那一次改名建正式名；GUI 那条路是 .part + 改名
        cls.cli = subprocess.Popen(
            [cli_exe(), "bake", "--model", cls.model, "--motion", cls.materialized,
             "--output-dir", cls.cli_dir, "--physics", "off"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env=probe_env(), cwd=ROOT)
        cls.watcher = ProductWatcher(cls.cli.stdout, cls.cli_product, cls.temp_root,
                                     os.path.join(TMP, "cli-report.log"))
        cls.cli.reader = cls.watcher
        cls.probes = []
        for index, root in enumerate(cls.roots):
            proc = start_gui_probe(root, [one_call("open_model", path=cls.model_abs),
                                          one_call("open_motion", path=cls.motion_abs),
                                          one_call("export_baked_vmd", path="out.vmd")])
            cls.probes.append(proc)
            proc.reader = Drain(proc.stdout, os.path.join(TMP, "probe-%d.log" % index))
        cls.gui_watcher = ProductWatcher(cls.probes[0].stdout, cls.products[0], None,
                                         os.path.join(TMP, "probe-0.log"))
        cls.probes[0].reader = cls.gui_watcher
        for thread in (cls.watcher, cls.probes[1].reader, cls.gui_watcher):
            thread.start()
        cls.cli.wait()
        for proc in cls.probes:
            proc.wait()
        for thread in (cls.watcher, cls.probes[1].reader, cls.gui_watcher):
            thread.join()
        for reader in (cls.watcher, cls.probes[1].reader, cls.gui_watcher):
            if reader.handle is not None:
                reader.handle.close()
        for proc in (cls.cli, *cls.probes):
            if proc.stdout is not None:
                proc.stdout.close()
        cls.cli_report = commit_of(cls.watcher.commits, cls.cli_product)
        cls.cli_sha = cls.cli_report["sha256"] if cls.cli_report else ""
        cls.cli_size = int(cls.cli_report["bytes"]) if cls.cli_report else 0

    def test_the_cli_reference_is_green_and_pins_the_bytes(self):
        self.assertEqual(self.cli.returncode, 0,
                         "the CLI command did not run:\n%s" % tail(self.watcher.text))
        self.assertIsNotNone(self.cli_report,
                             "%s -- the CLI command reported no commit event (the one rename) for %s, so this"
                             " module has no product to pin the other two runs against:\n%s"
                             % (COMMIT_MISSING, self.cli_product, tail(self.watcher.text)))
        self.assertRegex(self.cli_sha, SHA256, tail(self.watcher.text))
        print("[T70] CLI reference product %s %d bytes sha256=%s (the export's own report of what it installed)"
              % (self.cli_product, self.cli_size, self.cli_sha))

    def test_the_two_runs_ask_for_one_and_the_same_relative_target(self):
        targets = [probe_steps(proc)[-1]["op"] for proc in self.probes]
        self.assertEqual(targets, ["export_baked_vmd path=out.vmd"] * 2, targets)
        self.assertEqual(len(set(os.path.abspath(root) for root in self.roots)), 2,
                         "the two working directories have to be two: %s" % self.roots)
        self.assertEqual(sorted(os.path.normcase(os.path.normpath(os.path.dirname(product)))
                                for product in self.products),
                         sorted(os.path.normcase(os.path.normpath(root)) for root in self.roots),
                         "the products did not land in their own working directories: %s" % self.products)

    def test_both_processes_succeed_on_the_same_relative_target(self):
        self.assertTrue(self.cli_sha,
                        "the CLI command reported no digest at all, so 'the same bytes' judges nothing")
        for index, proc in enumerate(self.probes):
            blob = probe_text(proc)
            self.assertEqual(proc.returncode, 0, "the %d-th process did not run:\n%s" % (index, blob))
            step = probe_steps(proc)[-1]
            self.assertEqual(step["ok"], "1", "the export of the %d-th process is not green: %s" % (index, step["raw"]))
            self.assertEqual(step["status"], "ok", step["raw"])
            self.assertTrue(os.path.isfile(self.products[index]),
                            "the product of the %d-th process is not on disk: %s" % (index, self.products[index]))
            reported = commit_line(blob, self.products[index])
            self.assertIsNotNone(reported,
                                 "%s -- the %d-th process reported no commit event (the one rename) for %s:\n%s"
                                 % (COMMIT_MISSING, index, self.products[index], tail(blob)))
            self.assertEqual(reported["sha256"], self.cli_sha,
                             "the %d-th process reports a different batch of bytes than the CLI command"
                             " (%s vs %s): each run reports the digest it installed"
                             % (index, reported["sha256"], self.cli_sha))
            self.assertEqual(digest_on_disk(self.products[index]), self.cli_sha,
                             "the product of the %d-th process is not byte-for-byte the one of the CLI command" % index)

    def test_the_two_runs_do_not_share_a_scratch_directory(self):
        fresh = self.watcher.scratch_seen - self.scratch_before
        self.assertGreaterEqual(
            len(fresh), 2,
            "the two exports (both with the repo-relative target 'out.vmd', two working directories) created only %d scratch"
            " directories in that window: %s -- the name carries no process identity, so the two processes delete each other's scene" % (len(fresh), sorted(fresh)))
        self.assertGreaterEqual(
            self.watcher.scratch_simultaneous_max, 2,
            "every single sample saw only one scratch directory (%s): the two exports are sharing one directory"
            % sorted(self.watcher.scratch_seen))
        print("[T70] %d scratch directories appeared in the window (this run created %d, at most %d at once in one sample): %s"
              % (len(self.watcher.scratch_seen), len(fresh), self.watcher.scratch_simultaneous_max,
                 sorted(fresh)))

    def test_the_poller_never_saw_a_complete_but_not_final_product(self):
        for watcher, path in ((self.watcher, self.cli_product), (self.gui_watcher, self.products[0])):
            reading = the_reading(watcher, path)
            reading["report_tail"] = watcher.text or ""
            print("[T70] %s: %s" % (path, reading_line(reading)))
            problems = watched_path_problems(reading, path)
            self.assertEqual(problems, [], "\n".join(problems))


def hold_open(path):
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    handle = kernel32.CreateFileW(path, 0x40000000, 0x00000002 | 0x00000004, None, 4, 0, None)
    if handle is None or handle == (1 << 64) - 1:
        raise AssertionError("cannot hold %r: Win32 error code %d" % (path, ctypes.get_last_error()))
    return (kernel32, handle)


def release(token):
    kernel32, handle = token
    kernel32.CloseHandle(handle)


def locked_product_verdict(proc, blob, product, reference_sha):
    normalized = blob.replace(os.sep, "/")
    if proc.returncode == 0:
        if not os.path.isfile(product):
            return {"ok": False, "why": "it reported green, but that product is not on disk: %r" % product}
        try:
            digest = digest_on_disk(product)
        except AssertionError as error:
            return {"ok": False, "why": str(error)}
        if digest == reference_sha:
            return {"ok": True, "why": "it still succeeded, and the bytes are identical to the reference"}
        return {"ok": False, "why": "it reported green, but the copy on disk differs from the reference: %r" % product}
    reasons = []
    if "for hashing" in blob:
        reasons.append("the failure happened at the step 'reopening the product to compute its digest'")
    if "re-read the baked" in blob:
        reasons.append("the failure happened at the step 'reopening the product to read it' (the operator already holds those bytes)")
    if product.replace(os.sep, "/") not in normalized:
        reasons.append("the naming text does not carry that file: %r" % product)
    if not SYSTEM_CODE.search(blob):
        reasons.append("no reason from the system layer was given (error code / errno)")
    if "renaming" not in blob or "install the baked VMD" not in blob:
        reasons.append("it did not name the step 'renaming the staged file into the product'")
    return {"ok": not reasons, "why": "; ".join(reasons) or "it named which step, which file, and why"}


if __name__ == "__main__":
    unittest.main(verbosity=2)
