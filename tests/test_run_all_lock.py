#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the whole-run lock
"""整跑锁（票 05）：同一 checkout 里只允许一份整跑。

为什么这把锁要有判据：两份整跑共用一份 build/test-tmp/<module>/，实测第二份会把第一份的产物
删掉 ⇒ 一条判据假红 + 那个模块的冷启计数少一次。所以「第二份整跑」必须**启动即被点名拒绝**。

两种「第二份」必须分得开，锁就是照这个分的：

* 别的 shell / 别的 agent 起的整跑（环境里没有「我属于这次运行」的标记）⇒ 拒绝；
* 持锁者**自己**起的嵌套整跑 —— 判据就是这么用的，tests/test_run_all_skip_path.py 在同一个
  checkout 里起第二份 run_all.py，它必须绿 ⇒ 放行。

判据只从「跑 runner 的那个进程」这条缝看：stdout、退出码、盘上的东西。「拒绝发生在跑任何模块
之前」这一条拿**盘上的产物**当证据（第一份整跑写下的 stamp 不许被第二份擦掉 —— 那个假模块开头
就把自己的产物目录整个删掉，所以 stamp 一旦变了就说明第二份真的跑进了模块），不拿打印当判据。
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

#: 锁文件该在哪儿：临时目录里，每份 checkout 一把（这是期望值的来源：票面，不是被测实现的常量）。
LOCK_RELATIVE = os.path.join("build", "test-tmp", "run-all.lock")

#: 一个会**占住**整跑的假模块：它先把自己那份产物目录整个删掉再写上自己的 pid（两份整跑共用这
#: 一个目录 —— 这就是票 05 要防的那件事的最小复现），然后一直等到 judge 放它走（背后有上限，
#: judge 挂死时整跑不会永远不结束）。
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

#: 一个在**块 worker 里**起嵌套整跑的假模块：同一条命令起两次，一次带着「我属于这次运行」那个
#: 标记（持锁者的后代 ⇒ 放行），一次把标记摘掉（另一个 shell 起的整跑就是这个形状 ⇒ 拒绝）。
#: 两次的原始输出都落进 build/test-tmp/nested-transcript.json，好让判据从外面也读得到。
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
        self.assertIn("[RESULT] passed", inherited["stdout"])
        #   2) 逐字一样的一条命令，只是摘掉「我属于这次运行」那个标记 ⇒ 点名拒绝。
        self.assertEqual(independent["rc"], 2, independent["stdout"] + independent["stderr"])
        self.assertIn("already holds this checkout", independent["stderr"])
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
    """手动放一把锁（判据的反证那一臂）：pid 是**真的**由调用方给的，token 是调用方编的。"""
    path = lock_path(repo)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"pid": pid, "token": token, "started": "2026-10-05T00:00:00Z",
                   "argv": ["hand-placed"]}, handle, ensure_ascii=False)
    return path


def a_pid_that_is_not_running():
    """一个**真的不在**的 pid。返回那个 Popen 对象本身：调用方攥着它，句柄就一直在。

    攥着句柄是刻意的 —— Windows 上只要还有句柄指着那个进程对象，它的 pid 就不会被回收给别人，
    所以「刚死就撞上一个活人」这件事不会发生；而进程本身已经退出（wait 过了），所以它是死的。
    """
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc


class OneWholeRunPerCheckoutTest(unittest.TestCase):
    """第二份独立整跑启动即被拒绝；第一份照常跑完；结束时不留下锁。"""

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
            self.assertNotIn("[RESULT]", out, "a refused run is not a run: there must be no verdict line")
            self.assertNotIn("[FILE]", out, "a refused run must not leave a result file behind")
            self.assertNotIn("[MODULE]", out + err, "not one module may have been dispatched")
            #   「跑任何模块之前」的**盘上**证据：第一份的产物没被动过（那个假模块开头就把这个
            #   目录整个删掉，所以 stamp 一旦变了就说明第二份真的跑进了模块）。
            self.assertEqual(read_text(stamp(repo)), owned,
                             "the refused run touched the first run's products directory")
            self.assertEqual(result_files(repo), before,
                             "a refused run must not write a result file")
        finally:
            #   放它走 + 一定收掉这份整跑：判据红在半路的时候也不许把一个整跑留在后台占着 checkout。
            open(release(repo), "w").close()
            rc, out, err = harness.finish(first)
        self.assertEqual(rc, 0, "the first run has to finish normally:\n%s\n%s" % (out, err))
        self.assertIn("passed 2", harness.result_line_text(out))
        self.assertFalse(os.path.exists(lock_path(repo)),
                         "a run that ends releases its own lock: %s" % lock_path(repo))


class TheHoldersDescendantsAreLetThroughTest(unittest.TestCase):
    """持锁者自己起的嵌套整跑放行；摘掉标记的同一条命令被拒绝（同一份夹具里两半都有）。"""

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
        self.assertIn(lock_path(repo), independent["stderr"])


class StaleLockTest(unittest.TestCase):
    """陈旧锁（pid 已经不在）被接管；一把活着的 pid 锁被点名拒绝。"""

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
        self.assertIn("passed 2", harness.result_line_text(out))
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
            self.assertNotIn("[RESULT]", proc.stdout, "a refused run is not a run")
            self.assertFalse(os.path.exists(products(repo)),
                             "the refusal has to happen before a single module runs (that module writes here)")
            self.assertEqual(result_files(repo), before, "a refused run must not write a result file")
        finally:
            open(release(repo), "w").close()   # 锁要是哪天不生效了，那个占着 checkout 的模块也得被放走
            alive.kill()
            alive.wait()


if __name__ == "__main__":
    unittest.main(verbosity=2)
