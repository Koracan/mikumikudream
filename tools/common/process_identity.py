#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收尾只许收自己起的那个进程：号是号，身份是身份。

按号收会在号被回收后打到别人刚起的进程上。这里先记下进程自己句柄上的创建时间，
收之前重读一遍；变了就一个字都不动。动手落在同一个句柄上（TerminateProcess）。
"""
import ctypes
import os

#: 收进程与读创建时间各要的一种权利。
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

#: 调用方按值分结局；只有 COLLECTED 表示动了手。
COLLECTED = "collected"
GONE = "gone"
SOMEONE_ELSE = "someone-else"
UNKNOWN = "unknown"

_IS_WINDOWS = os.name == "nt"

if _IS_WINDOWS:
    import ctypes.wintypes as wintypes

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


def of(pid, witness=""):
    """在 witness 报出号的那一刻记下它；号由进程自己报出。-> Record 或 None"""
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


def collect(record):
    """收掉凭据上的那一个；只有 COLLECTED 表示动了手。-> (结局, 理由)"""
    if record is None:
        return UNKNOWN, "nothing was recorded for this host, so there is no id to prove and nothing was collected"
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
