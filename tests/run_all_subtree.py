#!/usr/bin/env python3
import ctypes
import ctypes.wintypes
import os
import select
import signal
import stat
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

MODULE_JOB_ENV = "MMDM_TEST_MODULE_JOB"
MODULE_PIPE_ENV = "MMDM_TEST_MODULE_PIPE"

NO_JOB_HOST = "this host has no job objects, so a module's subtree cannot be held against an abrupt kill"

SUBTREE_LINE = "[SUBTREE]"

_IS_WINDOWS = os.name == "nt"
_IS_POSIX = os.name == "posix"

wintypes = ctypes.wintypes

if _IS_WINDOWS:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                  wintypes.DWORD)
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel32.OpenJobObjectW.restype = wintypes.HANDLE
    _kernel32.OpenJobObjectW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    _kernel32.IsProcessInJob.restype = wintypes.BOOL
    _kernel32.IsProcessInJob.argtypes = (wintypes.HANDLE, wintypes.HANDLE,
                                         ctypes.POINTER(wintypes.BOOL))
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.GetCurrentProcess.argtypes = ()
    _kernel32.WaitForSingleObject.restype = wintypes.DWORD
    _kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    _kernel32.GetProcessTimes.restype = wintypes.BOOL
    _kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME),
                                          ctypes.POINTER(wintypes.FILETIME),
                                          ctypes.POINTER(wintypes.FILETIME),
                                          ctypes.POINTER(wintypes.FILETIME))
else:
    _kernel32 = None

JOB_OBJECT_QUERY = 0x0004
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
PROCESS_SYNCHRONIZE = 0x00100000
INFINITE = 0xFFFFFFFF
#: OpenProcess 对一个不存在的号答的就是它 —— 与"不许我碰"（ERROR_ACCESS_DENIED）要分开
ERROR_INVALID_PARAMETER = 87
# KILL_ON_JOB_CLOSE 一关句柄就收掉整棵树；除此之外不设别的限额（这不是沙箱，是收尾）
KILL_ON_JOB_CLOSE = 0x2000
JobObjectExtendedLimitInformation = 9
# x64 的 JOBOBJECT_EXTENDED_LIMIT_INFORMATION 里 LimitFlags 在偏移 16、整块 144 字节，所以用原始缓冲
_LIMIT_FLAGS_AT = 16
_EXTENDED_SIZE = 144


def _last_error():
    if _kernel32 is None:
        return "no kernel32 on this host"
    return "Win32 error %d" % ctypes.get_last_error()


def _identity():
    """进程身份那一份实现；这棵树里没有它就是 None（假树里只搬了整跑用得到的那几个）。"""
    try:
        from tools.common import process_identity
    except ImportError:
        return None
    return process_identity


def _make_job(name):
    if _kernel32 is None:
        return None
    handle = _kernel32.CreateJobObjectW(None, name)
    if not handle:
        return None
    buffer = ctypes.create_string_buffer(_EXTENDED_SIZE)
    flags = wintypes.DWORD(KILL_ON_JOB_CLOSE)
    ctypes.memmove(ctypes.byref(buffer, _LIMIT_FLAGS_AT), ctypes.byref(flags), ctypes.sizeof(flags))
    if not _kernel32.SetInformationJobObject(handle, JobObjectExtendedLimitInformation,
                                             ctypes.byref(buffer), _EXTENDED_SIZE):
        _kernel32.CloseHandle(handle)
        return None
    return handle


def _open_job(name):
    if _kernel32 is None:
        return None
    return _kernel32.OpenJobObjectW(JOB_OBJECT_QUERY, False, name) or None


def _in_job(job, process_handle):
    if _kernel32 is None or not job or not process_handle:
        return None
    yes = wintypes.BOOL()
    if not _kernel32.IsProcessInJob(process_handle, job, ctypes.byref(yes)):
        return None
    return bool(yes.value)


def process_table():
    """这一刻的进程表 -> [(号, 父号)]；这张表读不到就是 None。"""
    identity = _identity()
    return None if identity is None else identity.table()


def created_on(handle):
    """那份句柄上读到的创建时间（100 ns 一格的那个整数）；读不到 -> None。"""
    if _kernel32 is None:
        return None
    made, gone, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                                wintypes.FILETIME(), wintypes.FILETIME())
    if not _kernel32.GetProcessTimes(handle, ctypes.byref(made), ctypes.byref(gone),
                                     ctypes.byref(kernel), ctypes.byref(user)):
        return None
    return (int(made.dwHighDateTime) << 32) | int(made.dwLowDateTime)


#: watch() 的四种结局按值区分。
WATCHED = "watched"
GONE = "gone"
SOMEONE_ELSE = "someone-else"
UNKNOWN = "unknown"


def watch(pid, created=None):
    """拿住进程自己的句柄 -> (handle, 结局)：句柄保住号不被回收，四种结局区分「已不在」与「不许我碰」。created 在同一句柄上核创建时间，不符就是 SOMEONE_ELSE。"""
    if _kernel32 is not None:
        handle = _kernel32.OpenProcess(PROCESS_SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION,
                                       False, int(pid))
        if not handle:
            return None, (GONE if ctypes.get_last_error() == ERROR_INVALID_PARAMETER else UNKNOWN)
        if created is not None and created_on(handle) != int(created):
            _kernel32.CloseHandle(handle)
            return None, SOMEONE_ELSE
        return handle, WATCHED
    try:
        handle = os.pidfd_open(int(pid))
    except ProcessLookupError:
        return None, GONE
    except (AttributeError, OSError, ValueError):
        return None, UNKNOWN
    if created is not None:
        identity = _identity()
        record = identity.of(int(pid)) if identity is not None else None
        if record is None:
            stop_watching(handle)
            return None, UNKNOWN
        if record.created != int(created):
            stop_watching(handle)
            return None, SOMEONE_ELSE
    return handle, WATCHED


def wait_for_the_end(handle):
    """等句柄被触发，即进程结束这件事本身，不取时间也不读进程表。不设界：事件不来时由 runner 的停滞检测收走。"""
    if _kernel32 is not None:
        _kernel32.WaitForSingleObject(handle, INFINITE)
        return
    poller = select.poll()
    poller.register(handle, select.POLLIN)
    poller.poll()


def stop_watching(handle):
    if handle is None:
        return
    if _kernel32 is not None:
        _kernel32.CloseHandle(handle)
        return
    os.close(handle)


def descendants(root_pid, table=None):
    rows = process_table() if table is None else table
    if rows is None:
        return []
    children = {}
    for pid, parent in rows:
        children.setdefault(parent, []).append(pid)
    walked, frontier = [], [int(root_pid)]
    while frontier:
        pid = frontier.pop()
        for child in children.get(pid, []):
            if child in walked or child == int(root_pid):
                continue
            walked.append(child)
            frontier.append(child)
    return list(reversed(walked))


def collect_the_tree(root_pid, why):
    identity = _identity()
    if identity is None:
        return [by_hand_line(root_pid, why,
                             "the identity collector is not in this tree, so there is no road to these"
                             " processes at all")]
    if process_table() is None:
        return [by_hand_line(root_pid, why, "this host's process table could not be read")]
    account = []
    for pid in descendants(root_pid):
        try:
            record = identity.of(pid, witness="%s (pid %d)" % (why, pid))
            outcome, reason = identity.collect(record)
        except Exception as exc:        # noqa: BLE001
            outcome, reason = "unknown", "this one could not be collected here (%s)" % exc
        account.append("[pid %d] %s: %s" % (pid, outcome, reason))
    return account


def by_hand_line(root_pid, why, ending):
    return "%s by hand (pid %d): %s; %s" % (SUBTREE_LINE, root_pid, why, ending)


def this_module_is_held():
    """这一个模块此刻是不是被整跑拿住 -> (True / False / None, 理由)；拿住了就当场把那条路挂上。"""
    if _IS_POSIX:
        return _held_by_a_session()
    return _held_by_a_job()


def _held_by_a_job():
    name = os.environ.get(MODULE_JOB_ENV)
    if _kernel32 is None:
        return None, NO_JOB_HOST
    if not name:
        return None, ("$%s was not given, so this module cannot check whether the run holds its"
                      " subtree" % MODULE_JOB_ENV)
    job = _open_job(name)
    if not job:
        return False, ("the job object the run made for this module is not on this machine any more:"
                       " this module's subtree is not held, so a window it starts could outlive the run")
    try:
        state = _in_job(job, _kernel32.GetCurrentProcess())
    finally:
        _kernel32.CloseHandle(job)
    if state:
        return True, ("this module's subtree is held by the run (a job object the run made, with"
                      " KILL_ON_JOB_CLOSE set)")
    return False, ("this module is not in the job the run made for it: a window it starts could outlive"
                   " the run")


def _held_by_a_session():
    given = os.environ.get(MODULE_PIPE_ENV)
    if not given:
        return None, ("$%s was not given, so this module has nothing that would end it with the run"
                      % MODULE_PIPE_ENV)
    try:
        handle = int(given)
        mode = os.fstat(handle).st_mode
    except (TypeError, ValueError):
        return None, ("$%s holds %r, which is not a number, so this module has nothing that would end it"
                      " with the run" % (MODULE_PIPE_ENV, given))
    except OSError:
        return False, ("the pipe the run made for this module is not open here any more: this module's"
                       " subtree is not held, so a window it starts could outlive the run")
    if not stat.S_ISFIFO(mode):
        return False, ("$%s names something that is not the pipe the run made for this module: this"
                       " module's subtree is not held, so a window it starts could outlive the run"
                       % MODULE_PIPE_ENV)
    session = os.getsid(0)
    if session != os.getpid():
        return False, ("this module does not lead its own session (session %d does), so ending that session"
                       " would end more than this module: this module's subtree is not held, so a window it"
                       " starts could outlive the run" % session)
    end_with_the_run(handle)
    return True, ("this module leads its own session, and the run holds the only open writing end of the"
                  " pipe that ends it (the kernel closes that end when the run dies, whoever kills it)")


_WATCHING = []


def end_with_the_run(handle):
    """整跑那一头一关（它被硬杀也一样），这一个会话统统收掉：模块起的窗口不该留在机器上。"""
    if _WATCHING:
        return

    def watch():
        try:
            while os.read(handle, 1):
                pass
        except OSError:
            #   读坏了不等于整跑没了（那一头关了给的是 EOF，不是错），这一条路就不动手。
            return
        try:
            os.killpg(0, signal.SIGKILL)
        except OSError:
            pass

    thread = threading.Thread(target=watch, name="run-gone", daemon=True)
    thread.start()
    _WATCHING.append(thread)


def end_the_module(process):
    """结束一个模块，连同它起的那些：Windows 上它们挂在同一个作业对象上，POSIX 上它们是同一个会话。"""
    pid = getattr(process, "pid", None)
    if _kernel32 is None and pid is not None:
        try:
            os.killpg(int(pid), signal.SIGKILL)
            return
        except OSError:
            pass
    process.kill()


def subtree_line(state, why):
    if state is True:
        return "%s held: %s" % (SUBTREE_LINE, why)
    if state is False:
        return "%s NOT HELD: %s" % (SUBTREE_LINE, why)
    return "%s cannot check: %s" % (SUBTREE_LINE, why)


class ModuleSubtree(object):

    def __init__(self, slot, name, token):
        self.job_name = "Local\\mmdm-tree-%s-%d-%s" % (token, int(slot), name)
        self.slot = slot
        self.name = name
        self.job = None
        self.death_read = None
        self.death_write = None
        self.pin = None
        self.pid = None
        self.held = False
        self.why = ""

    def prepare(self, env):
        """启动模块之前把「这一个模块怎么被拿住」交出去：模块的环境与 Popen 的那几项。-> (环境, 项)"""
        if _kernel32 is not None:
            env[MODULE_JOB_ENV] = self.job_name
            return env, {}
        self.death_read, self.death_write = os.pipe()
        env[MODULE_PIPE_ENV] = str(self.death_read)
        return env, {"pass_fds": (self.death_read,), "start_new_session": True}

    def spawned(self):
        """模块已经起来了：管子的读端已在它那里，这一边只留写端（那一端一关就是「整跑没了」）。"""
        if self.death_read is not None:
            os.close(self.death_read)
            self.death_read = None

    def hold(self, process):
        self.pid = int(process.pid)
        if _IS_POSIX:
            return self._hold_the_session()
        if _kernel32 is None:
            self.why = NO_JOB_HOST
            return False
        self.job = _make_job(self.job_name)
        if not self.job:
            self.why = ("the run could not make a job object (%s), so this module's subtree is not held"
                        % _last_error())
            return False
        handle = _kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE
                                       | PROCESS_QUERY_LIMITED_INFORMATION, False, self.pid)
        if not handle:
            self.why = "pid %d could not be opened to be put in its job (%s)" % (self.pid, _last_error())
            return False
        try:
            assigned = bool(_kernel32.AssignProcessToJobObject(self.job, handle))
            state = _in_job(self.job, handle)
        finally:
            _kernel32.CloseHandle(handle)
        if not assigned or state is not True:
            self.why = ("pid %d is not in the run's job (%s; the assignment returned %s), so this"
                        " module's subtree is not held" % (self.pid, _last_error(), assigned))
            _kernel32.CloseHandle(self.job)
            self.job = None
            return False
        self.held = True
        return True

    def _hold_the_session(self):
        """模块是它自己那个会话的头，这一边只拿着管子写端；谁杀了整跑，内核都替它关掉那一端。"""
        if self.death_write is None:
            self.why = "the run made no pipe for this module, so nothing could end its subtree with it"
            return False
        #   先把号钉住再看它在哪个会话：之后读到的那一份一定还是这个模块，收尾那一下也打不到别人身上。
        try:
            self.pin = os.pidfd_open(self.pid)
        except ProcessLookupError:
            self.why = ("pid %d ended before the run could hold it, so nothing here could take its"
                        " subtree with the run" % self.pid)
            return False
        except OSError as exc:
            self.why = ("pid %d could not be pinned (%s), so the sweep that ends this module's subtree"
                        " could land on a number that was reused" % (self.pid, exc))
            return False
        try:
            leader = os.getsid(self.pid)
        except OSError as exc:
            self.why = ("pid %d could not be asked which session it is in (%s), so this module's subtree"
                        " is not held" % (self.pid, exc))
            return False
        if leader != self.pid:
            self.why = ("pid %d does not lead its own session (%d does), so ending that session would end"
                        " more than this module: this module's subtree is not held" % (self.pid, leader))
            return False
        self.held = True
        return True

    def release(self):
        if _kernel32 is None:
            return self._release_the_session()
        if self.job:
            _kernel32.CloseHandle(self.job)
            self.job = None
            if self.held:
                return []
        if self.pid is None:
            return []
        return self._by_hand("the run never got this module's subtree under a job")

    def _release_the_session(self):
        """放掉这一个模块：管子写端一关，模块自己那一下就把会话收掉；这一边再补一下，它已经来不及时不至于留下人来。"""
        if self.death_write is not None:
            try:
                os.close(self.death_write)
            finally:
                self.death_write = None
        if self.pid is None:
            self._unpin()
            return []
        if self.held:
            try:
                os.killpg(self.pid, signal.SIGKILL)
            except OSError:
                pass
            self._unpin()
            return []
        self._unpin()
        return self._by_hand("the run never got this module's subtree under a session of its own")

    def _unpin(self):
        if self.pin is not None:
            try:
                os.close(self.pin)
            finally:
                self.pin = None

    def _by_hand(self, why):
        why = self.why or why
        try:
            account = collect_the_tree(self.pid, why)
        except Exception as exc:        # noqa: BLE001
            account = [by_hand_line(self.pid, why, "the fallback itself failed (%s)" % exc)]
        if not account:
            account = [by_hand_line(self.pid, why, "nothing of it was left to collect")]
        return ["%s by hand (pid %d): %s" % (SUBTREE_LINE, self.pid, why)] + account
