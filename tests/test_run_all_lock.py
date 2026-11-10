#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the whole-run lock
"""两份整跑共用 build/test-tmp/<module>/：实测第二份会删掉第一份的产物，所以第二份必须启动即点名拒绝。

判据只等可判事件，不取钟、不 sleep、不给任何时长参数：
- 第一趟整跑把「锁已拿到、产物已写好」写成一行自报，经它继承来的句柄 0 交给这条判据（判据阻塞读那根管子）；
- 第二趟整跑是一份进程，判据等它退出（communicate 阻塞），就它这一趟去判；
- 陈旧锁那一例的产物由那一趟整跑自己写，判据等它退出再读它写了什么。
事件真的不来时整块由 runner 的停滞检测收走并记未判定。
票 18 削过：「一份活 pid 的手放锁被按名拒绝」与「第二份整跑被拒」是同一件坏事的第二个输入（且它要手放一份锁）。重新立的条件：锁的读数里出现「谁持有它、它是怎么来的」。
"""
import json
import os
import socket
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_harness as harness  # noqa: E402

LOCK_RELATIVE = os.path.join("build", "test-tmp", "run-all.lock")
PRODUCTS_RELATIVE = os.path.join("build", "test-tmp", "lock-holder")

#   这一族的三份探头模块共用的那一半：读自己这一趟的锁、把读到的与自己的产物写下来、并经整跑继承来的句柄 0 自报。
_PROBE = r'''import json
import os
import socket
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PRODUCTS = os.path.join(REPO, "build", "test-tmp", "lock-holder")
SEEN = os.path.join(PRODUCTS, "lock-seen.json")
STAMP = os.path.join(PRODUCTS, "stamp")
LOCK = os.path.join(REPO, "build", "test-tmp", "run-all.lock")


def report(line):
    """这一行要交给外面那条判据：先走整跑继承来的句柄 0（判据在另一头阻塞读着），走不通才退回 stdout。"""
    body = (line + "\n").encode("ascii", "replace")
    if os.name == "nt":
        import ctypes
        import ctypes.wintypes
        import msvcrt
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.WriteFile.restype = ctypes.wintypes.BOOL
        kernel32.WriteFile.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.wintypes.DWORD,
                                       ctypes.POINTER(ctypes.wintypes.DWORD), ctypes.c_void_p)
        written = ctypes.wintypes.DWORD()
        if kernel32.WriteFile(ctypes.c_void_p(msvcrt.get_osfhandle(0)), body, len(body),
                              ctypes.byref(written), None):
            return
    else:
        try:
            os.write(0, body)
            return
        except OSError:
            pass
    print(line, flush=True)


def the_lock_this_run_holds():
    try:
        with open(LOCK, "r", encoding="utf-8") as handle:
            return json.loads(handle.read())
    except (OSError, ValueError):
        return None


def write_products():
    os.makedirs(PRODUCTS, exist_ok=True)
    with open(SEEN, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(the_lock_this_run_holds(), handle, ensure_ascii=False)
    with open(STAMP, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("%d\n" % os.getpid())


def hold_until_released(line):
    """产物与自报都写完之后才挂住这一趟：判据连上这句话里那个端口之前，它不会返回。"""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    report(line % listener.getsockname()[1])
    peer, _address = listener.accept()
    peer.recv(1)
    peer.close()
    listener.close()
'''

HOLD_MODULE = _PROBE + r'''

class HoldTest(unittest.TestCase):
    def test_the_run_holds_the_lock_until_the_criterion_lets_it_go(self):
        write_products()
        hold_until_released("[HOLDING] port=%d")
        self.assertTrue(True)
'''

CANARY_MODULE = r'''import os
import shutil
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PRODUCTS = os.path.join(REPO, "build", "test-tmp", "lock-holder")


class CanaryTest(unittest.TestCase):
    def test_a_second_run_that_was_let_through_smashes_this(self):
        shutil.rmtree(PRODUCTS, ignore_errors=True)
        self.assertTrue(True)
'''

RECORD_MODULE = _PROBE + r'''

class RecordTest(unittest.TestCase):
    def test_the_run_reads_the_lock_it_took_over(self):
        write_products()
        self.assertTrue(True)
'''

NESTING_MODULE = r'''import json
import os
import subprocess
import sys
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
    argv = [sys.executable, RUNNER, "--mmdm", EXE, "--pattern", "test_nested_target.py", "-j", "1"]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=REPO, env=env)
    return {"argv": argv, "dropped_the_marker": drop_marker, "rc": proc.returncode,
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
'''


def lock_path(repo):
    return os.path.join(repo, LOCK_RELATIVE)


def products(repo):
    return os.path.join(repo, PRODUCTS_RELATIVE)


def stamp(repo):
    return os.path.join(products(repo), "stamp")


def seen_path(repo):
    return os.path.join(products(repo), "lock-seen.json")


def result_files(repo):
    out = os.path.join(repo, "build", "test-results")
    return sorted(os.listdir(out)) if os.path.isdir(out) else []


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read().strip()


def read_json(path, what):
    if not os.path.isfile(path):
        raise AssertionError("%s was never written: %s (this run has ended, so it had its chance)"
                             % (what, path))
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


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


def start_holding(repo, *args):
    read_fd, write_fd = os.pipe()
    os.set_inheritable(write_fd, True)
    try:
        proc = harness.start(repo, *args, stdin=write_fd)
    finally:
        os.close(write_fd)
    return proc, read_fd


def event_line(read_fd, buffer):
    """等一行自报：阻塞在那根管子上，不取时间、不睡、不设界。"""
    while b"\n" not in buffer[0]:
        chunk = os.read(read_fd, 4096)
        if not chunk:
            raise AssertionError("the first run closed its report pipe without saying it holds the lock;"
                                 " it said %r" % (buffer[0],))
        buffer[0] += chunk
    line, _, buffer[0] = buffer[0].partition(b"\n")
    return line.decode("utf-8", "replace")


def reported_port(read_fd, buffer):
    while True:
        line = event_line(read_fd, buffer)
        if line.startswith("[HOLDING] "):
            fields = dict(chunk.split("=", 1) for chunk in line.split() if "=" in chunk)
            return int(fields["port"])


def release(port):
    peer = socket.create_connection(("127.0.0.1", port))
    try:
        peer.sendall(b"x")
    finally:
        peer.close()


class OneWholeRunPerCheckoutTest(unittest.TestCase):

    def test_a_second_independent_whole_run_is_refused_before_it_runs_a_single_module(self):
        repo = harness.make_repo("lock-second", {
            "test_zzz_hold.py": HOLD_MODULE,
            "test_aaa_canary.py": CANARY_MODULE,
        })
        first, read_fd = start_holding(repo, "-j", "2", "--pattern", "test_zzz_hold.py")
        self.addCleanup(os.close, read_fd)
        port = None
        try:
            port = reported_port(read_fd, [b""])
            holder = read_json(lock_path(repo), "the lock the first run holds")
            self.assertEqual(holder.get("pid"), first.pid,
                             "the lock has to name the run that took it: %s" % holder)
            owned = read_text(stamp(repo))
            before = result_files(repo)

            second = harness.start(repo, "-j", "2", "--pattern", "test_aaa_canary.py",
                                   stdin=subprocess.DEVNULL)
            rc, out, err = harness.finish(second)
            self.assertEqual(rc, 2, "a second whole run has to be refused by name:\n%s\n%s" % (out, err))
            self.assertIn(lock_path(repo), err, "the refusal has to name the lock file by path:\n%s" % err)
            self.assertIn(str(first.pid), err,
                          "the refusal has to name the pid that holds the lock (that is the run on %s):\n%s"
                          % (lock_path(repo), err))
            self.assertIsNone(harness.reading_from_text(out)["path"],
                              "a refused run is not a run: there must be no reading and no verdict line")
            self.assertEqual(read_text(stamp(repo)), owned,
                             "the refused run ran a module and deleted the first run's products in %s"
                             % products(repo))
            self.assertEqual(result_files(repo), before,
                             "a refused run must not write a result file")
            self.assertTrue(os.path.exists(lock_path(repo)),
                            "the refused run took the first run's lock: %s" % lock_path(repo))
        finally:
            if port is not None:
                release(port)
            rc, out, err = harness.finish(first)
        self.assertEqual(rc, 0, "the first run has to finish normally:\n%s\n%s" % (out, err))
        self.assertEqual(harness.reading_from_text(out)["records"][0].get("passed"), 1)
        self.assertFalse(os.path.exists(lock_path(repo)),
                         "a run that ends releases its own lock: %s" % lock_path(repo))


class TheHoldersDescendantsAreLetThroughTest(unittest.TestCase):

    def test_a_nested_whole_run_from_a_block_worker_is_not_refused(self):
        repo = harness.make_repo("lock-nested", {
            "test_nested_target.py": harness.trivial_module(cases=2),
            "test_zzz_nesting.py": NESTING_MODULE,
        })
        proc = harness.run(repo, "--pattern", "test_zzz_nesting.py", "-j", "2")
        report = os.path.join(repo, "build", "test-tmp", "nested-transcript.json")
        transcript = read_text(report) if os.path.isfile(report) else ""
        self.assertEqual(proc.returncode, 0,
                         "the module that runs a nested whole run has to stay green:\n%s\n%s\n"
                         "nested transcripts: %s" % (proc.stdout, proc.stderr, transcript))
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
        repo = harness.make_repo("lock-stale", {"test_zzz_record.py": RECORD_MODULE})
        path = hand_place_lock(repo, dead.pid, "hand-placed-stale")
        run = harness.start(repo, "-j", "1", "--pattern", "test_zzz_record.py")
        rc, out, err = harness.finish(run)
        self.assertEqual(rc, 0, "a stale lock must not stop the run:\n%s\n%s" % (out, err))
        self.assertEqual(harness.reading_from_text(out)["records"][0].get("passed"), 1)
        read = read_json(seen_path(repo), "the lock this run read")
        self.assertIsNotNone(read, "the run has to take a lock before it dispatches anything: %s"
                             % seen_path(repo))
        self.assertEqual(read["pid"], run.pid,
                         "the lock has to name the process that took it over, not the dead pid %d" % dead.pid)
        self.assertNotEqual(read["token"], "hand-placed-stale",
                            "taking over a stale lock means writing a new lock, not keeping the old one")
        self.assertFalse(os.path.exists(path), "the run releases the lock it took over")


if __name__ == "__main__":
    unittest.main(verbosity=2)
