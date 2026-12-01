#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收尾只许收自己起的那个进程：号是号，身份是身份。

按号收会在号被回收后打到别人刚起的进程上。这里先记下进程自己的创建时间，收之前重读一遍；
变了就一个字都不动。动手落在同一个把柄上：Windows 上是它自己的句柄，POSIX 上是一个钉住
那个号之后才读到的创建时间。
"""
import ctypes
import ctypes.wintypes
import os
import signal

#: 收进程与读创建时间各要的一种权利。
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

#: 调用方按值分结局；只有 COLLECTED 表示动了手。
COLLECTED = "collected"
GONE = "gone"
SOMEONE_ELSE = "someone-else"
UNKNOWN = "unknown"

_IS_WINDOWS = os.name == "nt"
_IS_POSIX = os.name == "posix"

TH32CS_SNAPPROCESS = 0x00000002
MAX_PATH = 260

wintypes = ctypes.wintypes


class _ProcessEntry32W(ctypes.Structure):

    _fields_ = [("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * MAX_PATH)]


if _IS_WINDOWS:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _kernel32.GetProcessTimes.restype = wintypes.BOOL
    _kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME),
                                          ctypes.POINTER(wintypes.FILETIME),
                                          ctypes.POINTER(wintypes.FILETIME),
                                          ctypes.POINTER(wintypes.FILETIME))
    _kernel32.TerminateProcess.restype = wintypes.BOOL
    _kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    _kernel32.Process32FirstW.restype = wintypes.BOOL
    _kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    _kernel32.Process32NextW.restype = wintypes.BOOL
    _kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
else:
    _kernel32 = None


class Record(object):
    """进程凭据：号 + 自己句柄上读到的创建时间 + witness。"""

    __slots__ = ("pid", "created", "witness")

    def __init__(self, pid, created, witness=""):
        self.pid = int(pid)
        self.created = int(created)
        self.witness = witness

    def described(self):
        return "pid %d created %d (%s)" % (self.pid, self.created, self.witness or "no witness given")


def _open(pid, access):
    """打开那个号 -> 句柄或 None（不在表里或不许碰）。"""
    if _kernel32 is None:
        return None
    handle = _kernel32.OpenProcess(access, False, int(pid))
    return handle or None


def _close(handle):
    if handle:
        _kernel32.CloseHandle(handle)


def _created(handle):
    """句柄上读到的创建时间，100 ns 一格；读不到是 None。"""
    made, gone, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                               wintypes.FILETIME(), wintypes.FILETIME())
    if not _kernel32.GetProcessTimes(handle, ctypes.byref(made), ctypes.byref(gone),
                                     ctypes.byref(kernel), ctypes.byref(user)):
        return None
    return (int(made.dwHighDateTime) << 32) | int(made.dwLowDateTime)


def _proc_stat(pid):
    """/proc 里那一行 -> (父号, 创建时间)；这个号不在表里就是 None。"""
    try:
        with open("/proc/%d/stat" % int(pid), "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except (OSError, ValueError):
        return None
    # 第 3 格（进程名）自带括号、里面还可能有空格与括号，所以从最后一个 ')' 之后数：
    # 那之后的第一格是状态，第二格是父号，第二十格是 starttime。
    fields = text[text.rfind(")") + 2:].split()
    try:
        return int(fields[1]), int(fields[19])
    except (IndexError, ValueError):
        return None


def of(pid, witness=""):
    """在 witness 报出号的那一刻记下它；号由进程自己报出。-> Record 或 None"""
    if _IS_POSIX:
        fields = _proc_stat(pid)
        return None if fields is None else Record(pid, fields[1], witness)
    if _kernel32 is None:
        return None
    handle = _open(pid, PROCESS_QUERY_LIMITED_INFORMATION)
    if handle is None:
        return None
    try:
        created = _created(handle)
        if created is None:
            return None
        return Record(pid, created, witness)
    finally:
        _close(handle)


def table():
    """这一刻的进程表 -> [(号, 父号)]；这张表读不到就是 None。"""
    if _IS_WINDOWS:
        return _windows_table()
    if not _IS_POSIX:
        return None
    try:
        names = os.listdir("/proc")
    except OSError:
        return None
    rows = []
    for name in names:
        if not name.isdigit():
            continue
        fields = _proc_stat(name)
        if fields is not None:
            rows.append((int(name), fields[0]))
    return rows


def _windows_table():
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


def collect(record):
    """收掉凭据上的那一个；只有 COLLECTED 表示动了手。-> (结局, 理由)"""
    if record is None:
        return UNKNOWN, "nothing was recorded for this host, so there is no id to prove and nothing was collected"
    if _IS_POSIX:
        return _collect_on_posix(record)
    if _kernel32 is None:
        return UNKNOWN, "this road needs a process handle and this host has none"
    handle = _open(record.pid, PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION)
    if handle is None:
        return GONE, "pid %d is not in the process list any more, so nothing was collected" % record.pid
    try:
        created = _created(handle)
        if created is None:
            return UNKNOWN, "pid %d could not be identified on its own handle, so nothing was collected" % record.pid
        if created != record.created:
            return (SOMEONE_ELSE,
                    "pid %d now belongs to another process (its creation time is %d while the process this "
                    "record is about was created %d; the record was %r): the number was recycled, and that "
                    "process was left alone" % (record.pid, created, record.created, record.described()))
        if not _kernel32.TerminateProcess(handle, 1):
            return (UNKNOWN, "pid %d could not be terminated (Win32 error %d), so nothing was collected"
                    % (record.pid, ctypes.get_last_error()))
    finally:
        _close(handle)
    return COLLECTED, "pid %d was collected through its own handle" % record.pid


def _collect_on_posix(record):
    """先钉住那个号（pidfd）再读它的创建时间：读到的与记下的一样，才把信号送到那个把柄上。"""
    try:
        handle = os.pidfd_open(record.pid)
    except ProcessLookupError:
        return GONE, "pid %d is not in the process list any more, so nothing was collected" % record.pid
    except (AttributeError, OSError) as exc:
        return (UNKNOWN, "pid %d could not be pinned on this host (%s), so nothing was collected"
                % (record.pid, exc))
    try:
        fields = _proc_stat(record.pid)
        if fields is None:
            return GONE, "pid %d is not in the process list any more, so nothing was collected" % record.pid
        if fields[1] != record.created:
            return (SOMEONE_ELSE,
                    "pid %d now belongs to another process (its creation time is %d while the process this "
                    "record is about was created %d; the record was %r): the number was recycled, and that "
                    "process was left alone" % (record.pid, fields[1], record.created, record.described()))
        try:
            signal.pidfd_send_signal(handle, signal.SIGKILL)
        except ProcessLookupError:
            return GONE, "pid %d ended between the check and the signal, so nothing was collected" % record.pid
        except OSError as exc:
            return (UNKNOWN, "pid %d could not be terminated (%s), so nothing was collected"
                    % (record.pid, exc))
    finally:
        os.close(handle)
    return COLLECTED, "pid %d was collected through the handle that proved it was the one recorded" % record.pid
