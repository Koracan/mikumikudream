#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- a killed run takes the subtree it started with it
"""被杀的整跑不许留下窗口进程（本票）：块起的**整棵树**跟着整跑走。

现场（票面里那八行）：`tasklist` 里八个 `mmdm_gui.exe --port 0`，进程都还活着而**父进程全死了**，
跨两三个小时、跨两条整跑，每一次中断各留下一个。它们不只是脏：它**按住**
`<tree>/build/mmdm_gui.exe`，下一次 `mise run build` 于是以 `LNK1104` 失败，而一个没人打算在跑的
窗口也可能正好站在某条判据的路上 —— 那正是这一族要消掉的那类「机器状态决定判决」。

这一条判据做的事只有一件：起一块**真会开窗口**的臂（那扇窗口是产品自己那枚 GUI：
`build/mmdm_gui.exe --port 0`，判据等的是它**自己报出来**的那一行 `[PORT] listening=1 …`，
所以「那条臂真的开了一扇窗口」是被判出来的，不是被假设的），把整跑**杀掉**，然后看那棵树还在不在。
判的词只有两种**可判**结局，都不取时间、不设界、不重试：

  * 那一块（连同它起的窗口）跟着整跑走了 ⇒ **绿**：那根管子的写端全关了（写端拿在整跑与块手里，
    窗口那一头是 `DEVNULL`），而那个窗口号也从进程表里走掉了；
  * 有人活下来 ⇒ **红**：活下来的那一个**自己**在整跑死后把那句话写进那根管子（`[SURVIVED]`），
    判词据此点名 **pid + 命令行**。

红**不是等出来的**：一个不设界的等待后面接不上一句「等久了就算红」—— 那一行永远不来、写端又不
关时，收走这一块的是整跑自己那道停滞检测（整块记未判定），判据不自己造一个秒数。

反证有两条：①本模块自己带一条（把「把块挂上作业对象」那一步去掉，同一个场景必须红并点名）；
②把真源码里那一步改坏再跑这一条（判据原样不动）—— 两条走的是同一段代码。

这台机器上起不了窗口（没有 Qt 构建）时这一条**按纪律响亮跳过**（与别的窗口判据同一条规则），
而它判的那件事（块起的子树跟着整跑走）与窗口里画什么无关。
"""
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

import process_identity  # noqa: E402 —— 收自己起的东西只能按身份收（号 + 创建时间）
import run_all_subtree   # noqa: E402 —— 被核对的那一层（作业对象 + 退一步按身份走那棵树）
import run_all_harness as harness  # noqa: E402 —— 假仓库 + 真 runner 那条缝
import tmp_root          # noqa: E402 —— 本模块的临时落点（build/test-tmp/ 那一个根）
from test_59_window_wiring import gui_environment  # noqa: E402 —— 起一扇窗口要的环境只有一份实现
from test_133_the_first_windowless_host import process_image_name  # noqa: E402 —— 进程表那一眼只有一份

#: 那一枚「窗口」从哪来：交给块的那一格（假仓库里的块不猜路径）。
WINDOW_ENV = "MMDM_SELFTEST_WINDOW_EXE"
#: 产品自己报出控制端口的那一行（判据等的那个可判事件）。
WINDOW_IS_UP = "[PORT] listening=1"

#: 反证那一步的落点：源码里逐字唯一的那一行（把它改成「没挂上去」）。
INJECTION = ("            assigned = bool(_kernel32.AssignProcessToJobObject(self.job, handle))",
             "            assigned = False       # 反证：这一步没了（块没被挂上作业对象）")


def the_window(label):
    """这一条臂要的那扇窗口 + 起它要的那几格环境。-> dict（喂给整跑，块照它起窗口）

    「窗口」在这里是**真东西**：产品自己那枚 GUI，Qt 的 bin 在 PATH 上、平台插件用 offscreen ——
    与 tests/control_port_support.py 的 Port 逐格相同（那是这一族起窗口的唯一形状）。每一跑一个
    自己的数据根（端口文件落在那里，两条臂互不相干）。这台机器上起不了窗口时 gui_environment()
    按纪律响亮跳过（缺什么、找过哪些路径都在它的理由里）。
    """
    environment = gui_environment()
    #   **绝对路径**：这一格要交给别的进程用，而它的 cwd 不一定是树根（mise.toml 那一格缺省就是
    #   相对串 build/mmdm_gui.exe，照原样传下去，子进程那一边就是 ENOENT —— 现场里那句「系统找不到
    #   指定的文件」。这是判据自己该钉住的事，不是被测物的。）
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
    """那个号此刻在进程表里吗？（读的是本树那一层自己的枚举，不再起一个 tasklist）"""
    rows = run_all_subtree.process_table()
    if rows is None:
        raise AssertionError("the process table could not be read on this host")
    return any(row[0] == int(pid) for row in rows)


#: 等「那个号真的不在进程表里」这件事最多重读几次。**次数**，不是时长 —— 判据不读这台机器的钟
#: （ADR-0043），所以这个界不能写成秒。方向也是对的：机器越忙，一次枚举越慢，同样多次重读花掉的
#: 时间就越长，这个界也就**越宽**；负载只可能让它更容忍，不可能把它变成红。真漏下来的那一个永远
#: 等不到，照样红。这台机器上量过：一次枚举 265 毫秒（四百个进程）⇒ 四十次约十秒的给界。
GONE_READS = 40


def await_gone(pid, reads=GONE_READS):
    """等它**真的**不在进程表里。-> bool（还在 => False，判据据此红并点名）。

    「那个局面真的成立」等的是这件事**本身**，不是在某个瞬间去拍一张快照：块结束时窗口要跟着走，
    内核把那具尸体从进程表里抹掉是它自己的进度，机器一忙就慢一点。原来这里是在整跑退出的那一刹那
    直接读一次（assertFalse(listed(...))）—— 那是抢时间差，-j 14 下当场假红过一次
    （"the window outlived the block"，而 pid 只是还没被内核收走）。

    判的仍然是 listed()（本树那一层唯一的枚举）说出来的那句话：内核把那具尸体从表里抹掉是它自己的
    进度。为什么不用 process_identity.of() 当便宜的那一问：进程刚退出、句柄还没全关的时候它照样答
    "在"（实测：一个已经退出的孩子，它整整四秒都说在），拿它当门会把这件事判得**更**依赖时序。
    """
    for _ in range(reads):
        if not listed(pid):
            return True
    return not listed(pid)


def collect_by_identity(pid, what):
    """按身份收掉自己起的那一个（号 + 创建时间；号被回收过就一个字都不动）。-> (结局, 理由)"""
    return process_identity.collect(process_identity.of(pid, witness=what))


def read_event(read_fd, buffer):
    """从那根管子上读下**一个**事件：一行（有人写了）或 None（写端全关了 —— EOF）。"""
    while b"\n" not in buffer[0]:
        chunk = os.read(read_fd, 4096)
        if not chunk:
            return None
        buffer[0] += chunk
    line, _, buffer[0] = buffer[0].partition(b"\n")
    return line.decode("utf-8", "replace")


# ==================================== 那两条臂（假模块） ====================================

#: 这一块的用例：**真起一扇窗口**（产品自己那枚 GUI，等它自己报出控制端口），把凭据写进继承来的
#: 那根管子，然后按构造卡死（阻塞在一个没有对端的读上 —— 不取时间、不睡）。那个线程是**证词**：
#: 整跑死了而它还活着，就说明「收整棵」那一步没走到它这一支上。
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

#: 卡死的那一条臂（整跑被杀时它还在飞）。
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

#: 另一条臂：开了窗口就**正常结束**（这一块自己不卡死）—— 停在那里的是那个窗口，不是这一块。
THE_ARM_THAT_ENDS = _ARM_COMMON + r'''

class TheArmTest(unittest.TestCase):
    def test_the_arm_opens_a_window_and_leaves(self):
        a_window_that_came_up()
'''


# ==================================== 那几条缝 ====================================


class TheOutcome(object):
    """一次「起一块、杀整跑、看那棵树」的结局 + 它凭什么这么说。"""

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
        """红的判词：点名活下来的那几个（pid + 命令行），并说清凭据是什么。"""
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
    """起一块真会开窗口的臂、等它把凭据写下来、把整跑杀掉，然后读那根管子。-> TheOutcome

    管子是这一条判据唯一的信使，它**活过整跑**：写端拿在整跑与那一块手里（块从整跑那里继承），
    窗口那一头是 DEVNULL —— 所以「写端全关」这件事本身就等于「整跑与那一块都不在进程表里了」，
    而红那一条路的证词来自活下来的那一个**自己**写下的那一行。
    """
    module = THE_ARM.replace("@@WINDOW_ENV@@", WINDOW_ENV).replace("@@WINDOW_IS_UP@@", WINDOW_IS_UP)
    repo = harness.make_repo(name, {"test_aaa_the_arm.py": module},
                             edits=[INJECTION] if inject else [])
    #   退一步那条路（按身份走那棵树）在假仓库里也要能用：它要的是本仓那一份实现。
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(os.path.join(TOOLS, "process_identity.py"),
                    os.path.join(repo, "tools", "process_identity.py"))
    outcome = TheOutcome()
    read_fd, write_fd = os.pipe()
    os.set_inheritable(write_fd, True)
    try:
        proc = harness.start(repo, "-j", "1", env=the_window(label), stdin=write_fd)
    finally:
        os.close(write_fd)          # 自己不留写端：写端一关就是「他们都不在了」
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
        #   写端全关了 ⇒ 整跑与那一块都不在了；那只窗口也得从进程表里走掉（等的是这件事本身）。
        await_gone(outcome.window_pid)
    outcome.left = outcome.window_pid is not None and listed(outcome.window_pid)
    #   这一跑是判据自己起的：**红也不许在机器上留东西**（留下的那些正按住这棵树 build 目录里的
    #   exe）。判词里点过名的那些在这里按身份收掉；收这一步不改判定（left 上面已经记下来了）。
    outcome.took_them_away = collect_the_survivors(outcome)
    return outcome


def collect_the_survivors(outcome):
    """把这份结局里点过名的那些按身份收掉。-> list[str]（每一句点名收的是谁）

    判据只收**自己这一个跑留下的**：判词里那两串（block= / window=）是它自己那个块写下来的凭据。
    """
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
    """正控：整跑被杀 ⇒ 它起的那棵树（块 + 窗口）一起走。"""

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
    """反证：把「把块挂上作业对象」那一步去掉 ⇒ 同一个场景红，并点名活下来的那几个。"""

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
        #   红不等于可以在机器上留东西：判据自己那个跑留下的残骸由判据自己按身份收掉（留下的那些
        #   正按住这棵树 build 目录里的 exe），而这一条就是那件事的正控。
        self.assertTrue(outcome.took_them_away, message)
        self.assertEqual([chunk for chunk in outcome.took_them_away if chunk.endswith('collected')],
                         outcome.took_them_away, message)
        self.assertFalse(listed(outcome.window_pid), message)


class AWindowThisRunDidNotStartTest(unittest.TestCase):
    """不越界：不是这一趟起的窗口照旧活着（收的凭据只有「这棵树」这一个）。"""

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
    """另一半：块**自己结束**时那棵树也跟着走（挂不上作业对象时退一步按身份收）。"""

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
        #   挂不上去时不静默：块自己那行说「NOT HELD」，收尾那一行走退一步那条路并逐个点名。
        self.assertIn("[SUBTREE] NOT HELD", body, body)
        self.assertIn("[SUBTREE] by hand (pid ", blob, blob)
        self.assertIsNotNone(window, "the arm did not open a window: %s" % body)
        self.assertIs(came_up, True, "the arm's window never reported its control port: %s" % body)
        self.assertTrue(await_gone(window),
                        "nothing collected the window this block left behind: pid %d is still in the"
                        " process list after %d re-reads" % (window, GONE_READS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
