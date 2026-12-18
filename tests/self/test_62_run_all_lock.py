#!/usr/bin/env python3
"""第二份整跑必须启动即拒绝：两份共用临时目录时它会删掉第一份的产物。"""
import json
import os
import socket
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import run_all_harness as harness  # noqa: E402

LOCK_RELATIVE = os.path.join(".tmp", "test-tmp", "run-all.lock")
PRODUCTS_RELATIVE = os.path.join(".tmp", "test-tmp", "lock-holder")

# 三份探头共用这一半：读自己的锁、写下读数，经继承的句柄 0 自报。
_PROBE = r'''import json
import os
import socket
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PRODUCTS = os.path.join(REPO, ".tmp", "test-tmp", "lock-holder")
SEEN = os.path.join(PRODUCTS, "lock-seen.json")
STAMP = os.path.join(PRODUCTS, "stamp")
LOCK = os.path.join(REPO, ".tmp", "test-tmp", "run-all.lock")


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


def hold_until_released():
    """产物与自报都写完之后才挂住这一趟：判据连上这句话里那个端口之前，它不会返回。"""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    report("[HOLDING] port=%d" % listener.getsockname()[1])
    peer, _address = listener.accept()
    peer.recv(1)
    peer.close()
    listener.close()
'''

HOLD_MODULE = _PROBE + r'''

class HoldTest(unittest.TestCase):
    def test_the_run_holds_the_lock_until_the_criterion_lets_it_go(self):
        write_products()
        hold_until_released()
        self.assertTrue(True)
'''

CANARY_MODULE = r'''import os
import shutil
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PRODUCTS = os.path.join(REPO, ".tmp", "test-tmp", "lock-holder")


class CanaryTest(unittest.TestCase):
    def test_a_second_run_that_was_let_through_smashes_this(self):
        shutil.rmtree(PRODUCTS, ignore_errors=True)
        self.assertTrue(True)
'''

def lock_path(repo):
    return os.path.join(repo, LOCK_RELATIVE)


def products(repo):
    return os.path.join(repo, PRODUCTS_RELATIVE)


def stamp(repo):
    return os.path.join(products(repo), "stamp")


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
