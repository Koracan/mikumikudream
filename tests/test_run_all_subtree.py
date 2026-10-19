#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- a killed run takes the subtree it started with it
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import process_identity  # noqa: E402
import run_all_subtree   # noqa: E402
import run_all_harness as harness  # noqa: E402
import tmp_root          # noqa: E402
from test_59_window_wiring import gui_environment  # noqa: E402
from test_133_the_first_windowless_host import process_image_name  # noqa: E402

WINDOW_ENV = "MMDM_SELFTEST_WINDOW_EXE"
WINDOW_IS_UP = "[PORT] listening=1"

INJECTION = ("            assigned = bool(_kernel32.AssignProcessToJobObject(self.job, handle))",
             "            assigned = False       # 反证：这一步没了（块没被挂上作业对象）")


def the_window(label):
    environment = gui_environment()
    # 绝对路径：这一格要交给别的进程，mise.toml 那一格缺省是相对串 build/mmdm_gui.exe，原样传就是 ENOENT
    exe = os.path.abspath(environment.exe)
    qt_bin = os.path.abspath(environment.qt_bin)
    if not os.path.isfile(exe):
        raise AssertionError("the window program is not a file: %s" % exe)
    data = os.path.join(tmp_root.tmp_dir("t15-killed-run"), label)
    shutil.rmtree(data, ignore_errors=True)
    os.makedirs(data)
    return {WINDOW_ENV: exe,
            "MMDM_DATA_DIR": os.path.abspath(data),
            "QT_QPA_PLATFORM": "offscreen",
            "PATH": qt_bin + os.pathsep + os.environ.get("PATH", "")}


def listed(pid):
    rows = run_all_subtree.process_table()
    if rows is None:
        raise AssertionError("the process table could not be read on this host")
    return any(row[0] == int(pid) for row in rows)


# 重读次数不是时长：本机量过一次枚举 265 毫秒（四百个进程），四十次约十秒的界
GONE_READS = 40


def await_gone(pid, reads=GONE_READS):
    """等它真的不在进程表里；process_identity.of() 对已退出的孩子实测四秒仍答在，不当门"""
    for _ in range(reads):
        if not listed(pid):
            return True
    return not listed(pid)


def collect_by_identity(pid, what):
    return process_identity.collect(process_identity.of(pid, witness=what))


def read_event(read_fd, buffer):
    while b"\n" not in buffer[0]:
        chunk = os.read(read_fd, 4096)
        if not chunk:
            return None
        buffer[0] += chunk
    line, _, buffer[0] = buffer[0].partition(b"\n")
    return line.decode("utf-8", "replace")



_ARM_COMMON = r'''import ctypes
import msvcrt
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_subtree

WINDOW = os.environ["@@WINDOW_ENV@@"]
WINDOW_ARGV = [WINDOW, "--port", "0"]
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.WriteFile.restype = ctypes.wintypes.BOOL
kernel32.WriteFile.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.wintypes.DWORD,
                               ctypes.POINTER(ctypes.wintypes.DWORD), ctypes.c_void_p)


def report(line):
    """把那句话交出去：先走父进程那根管子（handle 0 = 整跑继承来的那一根），没有管子就走 stdout。

    整跑被杀那一族要的正是那根管子（它**活过整跑**）；而块自己正常结束的那一族没有管子，
    它的话走 stdout —— 那一条落进这一块自己的转录（于是落进结果文件）。不取时间，也不睡。
    """
    body = (line + "\n").encode("ascii", "replace")
    written = ctypes.wintypes.DWORD()
    if kernel32.WriteFile(ctypes.c_void_p(msvcrt.get_osfhandle(0)), body, len(body),
                          ctypes.byref(written), None):
        return
    print(line, flush=True)


def a_window_that_came_up():
    """起那扇窗口并**等它自己报出控制端口**（产品那行 `[PORT] listening=1`，不取时间、不设界）。

    等的是产品自己的话：这条臂于是真的开起了一扇窗口（没起来时那一行会写着 came-up=False，
    判据据此红，而不是把一个从没活过的进程号当成现场）。
    """
    window = subprocess.Popen(WINDOW_ARGV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                              errors="replace")
    came_up = False
    for line in window.stdout:
        if "@@WINDOW_IS_UP@@" in line:
            came_up = True
            break
    report("[ARM] window=%d came-up=%s window-command=%s"
           % (window.pid, came_up, subprocess.list2cmdline(WINDOW_ARGV)))
    return window
'''

THE_ARM = _ARM_COMMON + r'''

def the_run_is_gone(pid):
    """等**整跑**死掉：我拿它的句柄等它 —— 等一个可判事件，不取时间、不设界。"""
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = (ctypes.wintypes.DWORD, ctypes.wintypes.BOOL,
                                     ctypes.wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = ctypes.wintypes.DWORD
    kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.wintypes.DWORD)
    handle = kernel32.OpenProcess(0x00100000, False, pid)     # PROCESS_SYNCHRONIZE
    if not handle:
        return
    kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)


def still_there(pid):
    """那个窗口此刻还在进程表里吗？（与判据那一边同一份枚举）"""
    rows = run_all_subtree.process_table() or []
    return any(row[0] == pid for row in rows)


def testify(run_pid, window_pid):
    the_run_is_gone(run_pid)
    window = "window=%d window-command=%s" % (window_pid, subprocess.list2cmdline(WINDOW_ARGV)) \
        if still_there(window_pid) else "window=gone"
    report("[SURVIVED] block=%d block-command=%s %s"
           % (os.getpid(), subprocess.list2cmdline([sys.executable] + sys.argv), window))


class TheArmTest(unittest.TestCase):
    def test_the_arm_opens_a_window(self):
        state, why = run_all_subtree.this_block_is_held()
        report("[HELD] %s %s" % (state, why))
        window = a_window_that_came_up()
        import threading
        witness = threading.Thread(target=testify, args=(os.getppid(), window.pid))
        witness.daemon = True
        witness.start()
        #   卡死：阻塞在一个**没有对端的读**上（对端连上了却一个字节也不送），于是这一块再也
        #   返回不了 —— 收它的只能是被杀那一条路。
        import socket
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        peer = socket.socket()
        peer.connect(listener.getsockname())
        conn, _ = listener.accept()
        conn.recv(1)
'''

THE_ARM_THAT_ENDS = _ARM_COMMON + r'''

class TheArmTest(unittest.TestCase):
    def test_the_arm_opens_a_window_and_leaves(self):
        a_window_that_came_up()
'''




class TheOutcome(object):

    def __init__(self):
        self.lines = []
        self.held = None
        self.window_pid = None
        self.window_command = ""
        self.came_up = None
        self.survived = ""
        self.eof = False
        self.left = None
        self.took_them_away = []

    def message(self):
        parts = ["the run was killed, and what the run started was still there afterwards:"]
        if self.survived:
            parts.append("it said so itself: %s" % self.survived)
        if self.held is False:
            parts.append("that block said its own subtree was NOT held (the run never got it under a"
                         " job), so nothing could take it with the run")
        if self.window_pid is not None and self.left:
            parts.append("pid %d (%s) is still in the process list" % (self.window_pid,
                                                                      self.window_command))
        parts.append("raw: %r" % (self.lines,))
        return " ".join(parts)


def killed_run(name, label, inject=False):
    module = THE_ARM.replace("@@WINDOW_ENV@@", WINDOW_ENV).replace("@@WINDOW_IS_UP@@", WINDOW_IS_UP)
    repo = harness.make_repo(name, {"test_aaa_the_arm.py": module},
                             edits=[INJECTION] if inject else [])
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(os.path.join(TOOLS, "process_identity.py"),
                    os.path.join(repo, "tools", "process_identity.py"))
    outcome = TheOutcome()
    read_fd, write_fd = os.pipe()
    os.set_inheritable(write_fd, True)
    try:
        proc = harness.start(repo, "-j", "1", env=the_window(label), stdin=write_fd)
    finally:
        os.close(write_fd)
    buffer = [b""]
    try:
        while outcome.window_pid is None or outcome.held is None:
            line = read_event(read_fd, buffer)
            if line is None:
                break
            outcome.lines.append(line)
            if line.startswith("[HELD] "):
                outcome.held = line[len("[HELD] "):].split(" ", 1)[0] == "True"
            elif line.startswith("[ARM] "):
                outcome.window_pid = int(line.split("window=", 1)[1].split(" ", 1)[0])
                outcome.came_up = line.split("came-up=", 1)[1].split(" ", 1)[0] == "True"
                outcome.window_command = line.split("window-command=", 1)[1].strip()
        proc.kill()
        proc.wait()
        while True:
            line = read_event(read_fd, buffer)
            if line is None:
                outcome.eof = True
                break
            outcome.lines.append(line)
            if line.startswith("[SURVIVED] "):
                outcome.survived = line[len("[SURVIVED] "):]
                break
    finally:
        os.close(read_fd)
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()
        if proc.poll() is None:
            proc.kill()
    if outcome.eof and not outcome.survived and outcome.window_pid is not None:
        await_gone(outcome.window_pid)
    outcome.left = outcome.window_pid is not None and listed(outcome.window_pid)
    outcome.took_them_away = collect_the_survivors(outcome)
    return outcome


def collect_the_survivors(outcome):
    taken = []
    for chunk in outcome.survived.split():
        if chunk.startswith(("block=", "window=")) and chunk.split("=", 1)[1].isdigit():
            pid = int(chunk.split("=", 1)[1])
            verdict, _reason = collect_by_identity(pid, "a process this criterion's own killed run started")
            taken.append("pid %d %s" % (pid, verdict))
    if outcome.window_pid:
        await_gone(outcome.window_pid)
    return taken


class AKilledRunLeavesNoWindowTest(unittest.TestCase):

    def test_a_killed_run_leaves_no_window_behind(self):
        outcome = killed_run("holds", "holds")
        self.assertTrue(outcome.lines, "the arm said nothing at all: %r" % (outcome.lines,))
        self.assertIs(outcome.held, True,
                      "the run did not get this block's subtree under a job, so this criterion would"
                      " have been vacuous: %s" % outcome.message())
        self.assertIsNotNone(outcome.window_pid, "the arm did not say which window it opened: %r"
                             % (outcome.lines,))
        self.assertIs(outcome.came_up, True,
                      "the arm's window never reported its control port, so this criterion would have"
                      " judged a process that never lived: %s" % outcome.message())
        self.assertTrue(outcome.came_up, outcome.message())
        self.assertTrue(outcome.eof and not outcome.survived, outcome.message())
        self.assertFalse(outcome.left, outcome.message())


class TheReverseProofTest(unittest.TestCase):

    def test_with_the_hold_removed_the_same_scenario_names_the_survivors(self):
        outcome = killed_run("no-hold", "no-hold", inject=True)
        self.assertIs(outcome.held, False,
                      "the injection has to show up as 'not held': %s" % outcome.message())
        self.assertTrue(outcome.survived, "nothing said it had survived: %r" % (outcome.lines,))
        message = outcome.message()
        self.assertIn("block=", outcome.survived, message)
        self.assertIn("block-command=", outcome.survived, message)
        self.assertIn("window=", outcome.survived, message)
        self.assertIn("window-command=", outcome.survived, message)
        self.assertTrue(outcome.left, message)
        self.assertTrue(outcome.took_them_away, message)
        self.assertEqual([chunk for chunk in outcome.took_them_away if chunk.endswith('collected')],
                         outcome.took_them_away, message)
        self.assertFalse(listed(outcome.window_pid), message)


class AWindowThisRunDidNotStartTest(unittest.TestCase):

    def test_a_window_this_run_did_not_start_survives(self):
        env = the_window("not-ours")
        mine = subprocess.Popen([env[WINDOW_ENV], "--port", "0"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace", env=dict(os.environ, **env))
        try:
            for line in mine.stdout:
                if WINDOW_IS_UP in line:
                    break
            self.assertTrue(process_image_name(mine.pid),
                            "the criterion's own window never showed up (no %s line either)"
                            % WINDOW_IS_UP)
            outcome = killed_run("not-ours", "not-ours")
            self.assertTrue(outcome.eof and not outcome.survived, outcome.message())
            self.assertIsNone(mine.poll(), "the run collected a window it never started: %s"
                              % outcome.message())
            self.assertTrue(listed(mine.pid),
                            "a window no one in this run started disappeared with it")
            self.assertIsNotNone(process_identity.of(mine.pid, witness="the criterion's own window"),
                                 "the number is not that process any more")
        finally:
            collect_by_identity(mine.pid, "the window this criterion started itself")
            mine.wait()
            if mine.stdout is not None:
                mine.stdout.close()
        self.assertTrue(await_gone(mine.pid),
                        "the criterion has to take its own window away again: pid %d is still in the"
                        " process list after %d re-reads" % (mine.pid, GONE_READS))


class ABlockThatEndsTest(unittest.TestCase):

    def _an_ending_run(self, name, label, inject):
        module = (THE_ARM_THAT_ENDS.replace("@@WINDOW_ENV@@", WINDOW_ENV)
                  .replace("@@WINDOW_IS_UP@@", WINDOW_IS_UP))
        repo = harness.make_repo(name, {"test_aaa_the_arm.py": module},
                                 edits=[INJECTION] if inject else [])
        os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
        shutil.copyfile(os.path.join(TOOLS, "process_identity.py"),
                        os.path.join(repo, "tools", "process_identity.py"))
        proc = harness.run(repo, "-j", "1", env=the_window(label))
        blob = proc.stdout + proc.stderr
        body = harness.result_body(proc)
        window, came_up = None, None
        for line in body.splitlines():
            if "[ARM] window=" in line:
                window = int(line.split("window=", 1)[1].split(" ", 1)[0])
                came_up = line.split("came-up=", 1)[1].split(" ", 1)[0] == "True"
        return proc, blob, body, window, came_up

    def test_the_window_goes_when_the_block_that_started_it_ends(self):
        proc, blob, body, window, came_up = self._an_ending_run("ends", "ends", inject=False)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIsNotNone(window, "the arm did not open a window: %s" % body)
        self.assertIs(came_up, True, "the arm's window never reported its control port: %s" % body)
        self.assertIn("[SUBTREE] held:", body,
                      "the hold has to be in place for this arm to mean anything: %s" % body)
        self.assertTrue(await_gone(window),
                        "the window outlived the block that started it: pid %d is still in the"
                        " process list after %d re-reads" % (window, GONE_READS))

    def test_with_the_hold_removed_the_tree_is_collected_by_identity(self):
        proc, blob, body, window, came_up = self._an_ending_run("ends-no-hold", "ends-no-hold",
                                                               inject=True)
        self.assertIn("[SUBTREE] NOT HELD", body, body)
        self.assertIn("[SUBTREE] by hand (pid ", blob, blob)
        self.assertIsNotNone(window, "the arm did not open a window: %s" % body)
        self.assertIs(came_up, True, "the arm's window never reported its control port: %s" % body)
        self.assertTrue(await_gone(window),
                        "nothing collected the window this block left behind: pid %d is still in the"
                        " process list after %d re-reads" % (window, GONE_READS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
