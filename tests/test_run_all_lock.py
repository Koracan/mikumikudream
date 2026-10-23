#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the whole-run lock
"""两份整跑共用 build/test-tmp/<module>/：实测第二份会删掉第一份的产物，所以第二份必须启动即点名拒绝。
原来嵌套那一跑还判 [RESULT] passed / already holds this checkout 两句 stdout 散文；现在只判两跑的退出码
（0 放行 / 2 拒跑）与「拒跑没有写出读数」，放行那一跑只从它自己的 [FILE] 指针去读读数。
"""
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_harness as harness  # noqa: E402

LOCK_RELATIVE = os.path.join("build", "test-tmp", "run-all.lock")

HOLDER_MODULE = r"""import json
import os
import shutil
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PRODUCTS = os.path.join(REPO, "build", "test-tmp", "lock-holder")
STAMP = os.path.join(PRODUCTS, "stamp")
LOCK_SEEN = os.path.join(PRODUCTS, "lock-seen.json")
RELEASE = os.path.join(REPO, "build", "test-tmp", "release-the-holder")
HOLD_SECONDS = 90.0


class HolderProbeTest(unittest.TestCase):
    def test_holds_the_checkout(self):
        #   第二份整跑进来就会把这一整个目录删掉（所以 stamp 一旦变了，就说明它跑到了模块）。
        shutil.rmtree(PRODUCTS, ignore_errors=True)
        os.makedirs(PRODUCTS)
        with open(STAMP, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("%d\n" % os.getpid())
        try:
            with open(os.path.join(REPO, "build", "test-tmp", "run-all.lock"), "r",
                      encoding="utf-8") as handle:
                seen = json.loads(handle.read())
        except (OSError, ValueError):
            seen = None
        with open(LOCK_SEEN, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(seen, handle, ensure_ascii=False)
        deadline = time.time() + HOLD_SECONDS
        while not os.path.exists(RELEASE) and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(True)
"""

NESTING_MODULE = r"""import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RUNNER = os.path.join(HERE, "run_all.py")
EXE = os.path.join(REPO, "build", "mmdm.exe")
LOCK_ENV = "MMDM_TEST_RUN_LOCK"
REPORT = os.path.join(REPO, "build", "test-tmp", "nested-transcript.json")


def nested(drop_marker):
    env = dict(os.environ)
    if drop_marker:
        env.pop(LOCK_ENV, None)
    argv = [sys.executable, RUNNER, "--mmdm", EXE, "--pattern", "test_nested_target.py",
            "-j", "1"]
    started = time.time()
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=REPO, env=env, timeout=600)
    return {"argv": argv, "dropped_the_marker": drop_marker, "rc": proc.returncode,
            "elapsed": round(time.time() - started, 3),
            "stdout": proc.stdout, "stderr": proc.stderr}


class NestedRunTest(unittest.TestCase):
    def test_a_nested_whole_run_is_told_apart_from_an_independent_one(self):
        inherited = nested(drop_marker=False)
        independent = nested(drop_marker=True)
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"inherited": inherited, "independent": independent}, handle,
                      ensure_ascii=False, indent=2)
        #   1) 持锁者的后代（判据自己起的那种嵌套整跑）必须放行：它与外层整跑共用这个 checkout。
        self.assertEqual(inherited["rc"], 0, inherited["stdout"] + inherited["stderr"])
        #   2) 逐字一样的一条命令，只是摘掉「我属于这次运行」那个标记 ⇒ 点名拒绝。
        self.assertEqual(independent["rc"], 2, independent["stdout"] + independent["stderr"])
"""


def lock_path(repo):
    return os.path.join(repo, LOCK_RELATIVE)


def products(repo):
    return os.path.join(repo, "build", "test-tmp", "lock-holder")


def stamp(repo):
    return os.path.join(products(repo), "stamp")


def release(repo):
    return os.path.join(repo, "build", "test-tmp", "release-the-holder")


def result_files(repo):
    out = os.path.join(repo, "build", "test-results")
    return sorted(os.listdir(out)) if os.path.isdir(out) else []


def wait_for(path, timeout=180.0, what=None):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.exists(path):
            return True
        time.sleep(0.05)
    raise AssertionError("%s never showed up within %.0fs: %s" % (what or "the thing", timeout, path))


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read().strip()


def hand_place_lock(repo, pid, token):
    path = lock_path(repo)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"pid": pid, "token": token, "started": "2026-10-05T00:00:00Z",
                   "argv": ["hand-placed"]}, handle, ensure_ascii=False)
    return path


def a_pid_that_is_not_running():
    """Windows 上只要还有句柄指着那个进程对象，它的 pid 就不会被回收给别人。"""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc


class OneWholeRunPerCheckoutTest(unittest.TestCase):

    def test_a_second_independent_whole_run_is_refused_before_it_runs_a_single_module(self):
        repo = harness.make_repo("lock-second", {
            "test_aaa_holder.py": HOLDER_MODULE,
            "test_bbb_quick.py": harness.trivial_module(cases=1),
        })
        first = harness.start(repo, "-j", "2")
        try:
            wait_for(stamp(repo), what="the first run's products")
            self.assertTrue(os.path.exists(lock_path(repo)),
                            "the first run has to take the lock while it is running: %s" % lock_path(repo))
            owned = read_text(stamp(repo))
            before = result_files(repo)

            second = harness.start(repo, "-j", "2")
            rc, out, err = harness.finish(second)
            self.assertEqual(rc, 2, "a second whole run has to be refused by name:\n%s\n%s" % (out, err))
            self.assertIn(lock_path(repo), err, "the refusal has to name the lock file by path:\n%s" % err)
            self.assertIn(str(first.pid), err,
                          "the refusal has to name the pid that holds the lock (that is the run on %s):\n%s"
                          % (lock_path(repo), err))
            self.assertIsNone(harness.reading_from_text(out)["path"],
                              "a refused run is not a run: there must be no reading and no verdict line")
            self.assertEqual(read_text(stamp(repo)), owned,
                             "the refused run touched the first run's products directory")
            self.assertEqual(result_files(repo), before,
                             "a refused run must not write a result file")
        finally:
            open(release(repo), "w").close()
            rc, out, err = harness.finish(first)
        self.assertEqual(rc, 0, "the first run has to finish normally:\n%s\n%s" % (out, err))
        self.assertEqual(harness.reading_from_text(out)["records"][0].get("passed"), 2)
        self.assertFalse(os.path.exists(lock_path(repo)),
                         "a run that ends releases its own lock: %s" % lock_path(repo))


class TheHoldersDescendantsAreLetThroughTest(unittest.TestCase):

    def test_a_nested_whole_run_from_a_block_worker_is_not_refused(self):
        repo = harness.make_repo("lock-nested", {
            "test_nested_target.py": harness.trivial_module(cases=2),
            "test_zzz_nesting.py": NESTING_MODULE,
        })
        proc = harness.run(repo, "-j", "2")
        report = os.path.join(repo, "build", "test-tmp", "nested-transcript.json")
        transcript = ""
        if os.path.isfile(report):
            transcript = read_text(report)
        self.assertEqual(proc.returncode, 0,
                         "the module that runs a nested whole run has to stay green:\n%s\n%s\nnested transcripts: %s"
                         % (proc.stdout, proc.stderr, transcript))
        self.assertTrue(transcript, "the nested runs did not happen at all (no transcript was written)")
        seen = json.loads(transcript)
        inherited, independent = seen["inherited"], seen["independent"]
        self.assertEqual(inherited["argv"], independent["argv"],
                         "the two nested runs have to be the same command line: only the marker differs")
        self.assertEqual(inherited["rc"], 0,
                         "a whole run started by the holder's own descendant must not be refused:\n%s\n%s"
                         % (inherited["stdout"], inherited["stderr"]))
        self.assertEqual(independent["rc"], 2,
                         "the same command without the marker is an independent whole run => refused:\n%s\n%s"
                         % (independent["stdout"], independent["stderr"]))
        self.assertTrue(harness.reading_from_text(inherited["stdout"])["path"],
                        "a nested run that was let through has to leave its own reading")
        self.assertIsNone(harness.reading_from_text(independent["stdout"])["path"],
                          "a refused nested run must not write a reading")
        self.assertIn(lock_path(repo), independent["stderr"])


class StaleLockTest(unittest.TestCase):

    def test_a_lock_whose_pid_is_gone_is_taken_over_and_the_run_is_green(self):
        dead = a_pid_that_is_not_running()
        repo = harness.make_repo("lock-stale", {
            "test_aaa_holder.py": HOLDER_MODULE,
            "test_bbb_quick.py": harness.trivial_module(cases=1),
        })
        path = hand_place_lock(repo, dead.pid, "hand-placed-stale")
        run = harness.start(repo, "-j", "2")
        try:
            wait_for(stamp(repo), what="the products of the run that took the stale lock over")
            seen = json.loads(read_text(os.path.join(products(repo), "lock-seen.json")))
            self.assertIsNotNone(seen, "the run has to take a lock before it dispatches anything")
            self.assertEqual(seen["pid"], run.pid,
                             "the lock has to name the process that took it over, not the dead pid %d" % dead.pid)
            self.assertNotEqual(seen["token"], "hand-placed-stale",
                                "taking over a stale lock means writing a new lock, not keeping the old one")
        finally:
            open(release(repo), "w").close()
            rc, out, err = harness.finish(run)
        self.assertEqual(rc, 0, "a stale lock must not stop the run:\n%s\n%s" % (out, err))
        self.assertEqual(harness.reading_from_text(out)["records"][0].get("passed"), 2)
        self.assertFalse(os.path.exists(path), "the run releases the lock it took over")

    def test_a_lock_held_by_a_live_pid_is_refused_by_name(self):
        repo = harness.make_repo("lock-live", {
            "test_aaa_holder.py": HOLDER_MODULE,
            "test_bbb_quick.py": harness.trivial_module(cases=1),
        })
        alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        try:
            path = hand_place_lock(repo, alive.pid, "hand-placed-live")
            before = result_files(repo)
            proc = harness.run(repo, "-j", "2")
            self.assertEqual(proc.returncode, 2,
                             "a live pid on the lock is the refusal case:\n%s\n%s" % (proc.stdout, proc.stderr))
            self.assertIn(path, proc.stderr, "the refusal has to name the lock file by path")
            self.assertIn(str(alive.pid), proc.stderr,
                          "the refusal has to name the pid that holds it")
            self.assertIsNone(harness.reading_from_text(proc.stdout)["path"],
                              "a refused run is not a run")
            self.assertFalse(os.path.exists(products(repo)),
                             "the refusal has to happen before a single module runs (that module writes here)")
            self.assertEqual(result_files(repo), before, "a refused run must not write a result file")
        finally:
            open(release(repo), "w").close()
            alive.kill()
            alive.wait()


if __name__ == "__main__":
    unittest.main(verbosity=2)
