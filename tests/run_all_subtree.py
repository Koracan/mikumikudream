#!/usr/bin/env python3
import ctypes
import ctypes.wintypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

BLOCK_JOB_ENV = "MMDM_TEST_BLOCK_JOB"

NO_JOB_HOST = "this host has no job objects, so a block's subtree cannot be held against an abrupt kill"

SUBTREE_LINE = "[SUBTREE]"

_IS_WINDOWS = os.name == "nt"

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
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    _kernel32.Process32FirstW.restype = wintypes.BOOL
    _kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    _kernel32.Process32NextW.restype = wintypes.BOOL
    _kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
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
TH32CS_SNAPPROCESS = 0x00000002
MAX_PATH = 260


class _ProcessEntry32W(ctypes.Structure):

    _fields_ = [("dwSize", ctypes.wintypes.DWORD),
                ("cntUsage", ctypes.wintypes.DWORD),
                ("th32ProcessID", ctypes.wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", ctypes.wintypes.DWORD),
                ("cntThreads", ctypes.wintypes.DWORD),
                ("th32ParentProcessID", ctypes.wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * MAX_PATH)]


def _last_error():
    if _kernel32 is None:
        return "no kernel32 on this host"
    return "Win32 error %d" % ctypes.get_last_error()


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
    if _kernel32 is None:
        return None
    snapshot = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        return None
    rows = []
    try:
        entry = _ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(_ProcessEntry32W)
        ok = _kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            rows.append((int(entry.th32ProcessID), int(entry.th32ParentProcessID)))
            ok = _kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _kernel32.CloseHandle(snapshot)
    return rows


def created_on(handle):
    """那份句柄上读到的创建时间（100 ns 一格的那个整数）；读不到 -> None。"""
    made, gone, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                                wintypes.FILETIME(), wintypes.FILETIME())
    if not _kernel32.GetProcessTimes(handle, ctypes.byref(made), ctypes.byref(gone),
                                     ctypes.byref(kernel), ctypes.byref(user)):
        return None
    return (int(made.dwHighDateTime) << 32) | int(made.dwLowDateTime)


#: watch() 的四种结局，调用方按**值**分（与 tools/process_identity.py 那四个刻意的同形）
WATCHED = "watched"            #: 句柄在手里：那份句柄被触发就是"它结束了"
GONE = "gone"                  #: 那个号上已经没有进程了（OpenProcess 的 ERROR_INVALID_PARAMETER）
SOMEONE_ELSE = "someone-else"  #: 号上还有进程，但创建时间对不上：它原来指的那个早就结束了
UNKNOWN = "unknown"            #: 拿不到句柄，也说不清为什么（不许我碰之类）


def watch(pid, created=None):
    """趁它还在，拿住它**自己的句柄** -> (handle, 结局)。

    "它还在不在"要判的是一件事件（这个进程对象结束了），判据自己打开的那份句柄就是这个事件的
    载体：句柄收着，号不会被回收给别人，进程表那一刻写着什么与它无关。结局分四种，因为
    "已经不在"（可以据此下结论）与"不许我碰"（下不了结论）不是同一件事：
    WATCHED 拿到句柄 / GONE 那个号上没有进程 / SOMEONE_ELSE 号被回收成了别人 / UNKNOWN 说不清。
    created 给了就在**同一个句柄**上核一次创建时间：对不上就是 SOMEONE_ELSE。
    """
    if _kernel32 is None:
        return None, UNKNOWN
    handle = _kernel32.OpenProcess(PROCESS_SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION,
                                   False, int(pid))
    if not handle:
        return None, (GONE if ctypes.get_last_error() == ERROR_INVALID_PARAMETER else UNKNOWN)
    if created is not None and created_on(handle) != int(created):
        _kernel32.CloseHandle(handle)
        return None, SOMEONE_ELSE
    return handle, WATCHED


def wait_for_the_end(handle):
    """等那份句柄被触发 —— 那是"这个进程结束了"这件事本身，不是某一刻的进程表，也不取时间。

    不设界：那个事件没来（产品真的把它留下了）时，这一块由 runner 那道停滞检测收走并记未判定，
    不由这里随手写一个秒数（ADR-0043：判据不读负载）。
    """
    _kernel32.WaitForSingleObject(handle, INFINITE)


def stop_watching(handle):
    if handle:
        _kernel32.CloseHandle(handle)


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
    try:
        import process_identity
    except ImportError as exc:
        return [by_hand_line(root_pid, why, "the identity collector is not reachable here (%s)" % exc)]
    if process_table() is None:
        return [by_hand_line(root_pid, why, "this host's process table could not be read")]
    account = []
    for pid in descendants(root_pid):
        try:
            record = process_identity.of(pid, witness="%s (pid %d)" % (why, pid))
            outcome, reason = process_identity.collect(record)
        except Exception as exc:        # noqa: BLE001
            outcome, reason = "unknown", "this one could not be collected here (%s)" % exc
        account.append("[pid %d] %s: %s" % (pid, outcome, reason))
    return account


def by_hand_line(root_pid, why, ending):
    return "%s by hand (pid %d): %s; %s" % (SUBTREE_LINE, root_pid, why, ending)


def this_block_is_held():
    name = os.environ.get(BLOCK_JOB_ENV)
    if _kernel32 is None:
        return None, NO_JOB_HOST
    if not name:
        return None, ("$%s was not given, so this block cannot check whether the run holds its"
                      " subtree" % BLOCK_JOB_ENV)
    job = _open_job(name)
    if not job:
        return False, ("the job object the run made for this block is not on this machine any more:"
                       " this block's subtree is not held, so a window it starts could outlive the run")
    try:
        state = _in_job(job, _kernel32.GetCurrentProcess())
    finally:
        _kernel32.CloseHandle(job)
    if state:
        return True, ("this block's subtree is held by the run (a job object the run made, with"
                      " KILL_ON_JOB_CLOSE set)")
    return False, ("this block is not in the job the run made for it: a window it starts could outlive"
                   " the run")


def subtree_line(state, why):
    if state is True:
        return "%s held: %s" % (SUBTREE_LINE, why)
    if state is False:
        return "%s NOT HELD: %s" % (SUBTREE_LINE, why)
    return "%s cannot check: %s" % (SUBTREE_LINE, why)


class BlockSubtree(object):

    def __init__(self, slot, name, block, token):
        self.job_name = "Local\\mmdm-tree-%s-%d-%s" % (token, int(slot), block)
        self.slot = slot
        self.name = name
        self.block = block
        self.job = None
        self.pid = None
        self.held = False
        self.why = ""

    def hold(self, process):
        self.pid = int(process.pid)
        if _kernel32 is None:
            self.why = NO_JOB_HOST
            return False
        self.job = _make_job(self.job_name)
        if not self.job:
            self.why = ("the run could not make a job object (%s), so this block's subtree is not held"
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
                        " block's subtree is not held" % (self.pid, _last_error(), assigned))
            _kernel32.CloseHandle(self.job)
            self.job = None
            return False
        self.held = True
        return True

    def release(self):
        if self.job:
            _kernel32.CloseHandle(self.job)
            self.job = None
            if self.held:
                return []
        if self.pid is None:
            return []
        why = self.why or "the run never got this block's subtree under a job"
        try:
            account = collect_the_tree(self.pid, why)
        except Exception as exc:        # noqa: BLE001
            account = [by_hand_line(self.pid, why, "the fallback itself failed (%s)" % exc)]
        if not account:
            account = [by_hand_line(self.pid, why, "nothing of it was left to collect")]
        return ["%s by hand (pid %d): %s" % (SUBTREE_LINE, self.pid, why)] + account
