#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""收尾只许收**自己起的那个进程**：号是号，身份是身份。

按号收（`taskkill /F /PID <号>` 与 `os.kill(pid, …)` 都是这一种）不是收尾，是**碰运气**：进程
退出之后那个号会被立刻回收，下一个起进程的人拿到它 —— 于是那一枪落在**别人刚起的**那个进程上。
号回收得有多快：负载下起进程，几十次之内就能撞上刚刚退出的那批号里的一个（实测读数见票面）；
一台正在答请求的宿主被这样收掉之后，那条答案再也到不了（客户端读到的是连接被强制关闭）。

所以这里的收法只有一条：**先把身份记下来，再按身份收**。

  * 号只在"找到那个对象"时用一次，而且**用它的那一刻**必须能说出凭什么认为这个号指的是它
    （调用方给的 witness：这几处用的都是**宿主自己**在它自己那根管子上报出来的那句 `pid=`，
    父进程原样转印，见 src/cli/session_host.cpp）；
  * 记下来的是**它自己的创建时间** —— 在它自己的句柄上读到的（`GetProcessTimes`）；
  * 收之前重新打开那个号，把创建时间再读一遍：不同 ⇒ 这个号现在是**别人**的（被回收了），
    **一个字都不动**；
  * 动手落在**同一个句柄**上（`TerminateProcess`）。句柄指名的是一个进程**对象**，不是号 ——
    对象一旦不是它，这一枪就发不出去；号被回收多少次都改不了这一点。

一层剩下的窗口在这里点名（不从别处猜）：从"看到 witness"到"打开句柄"之间，那一台得**刚刚**
退出、号**立刻**被重新发出去、而且新进程**恰好**也在同一刻被创建 —— 本机实测那一串要 58 次起
进程才轮得上一次，而这个窗口是一个函数调用的宽度。它关不掉的原因很实在：句柄只由**起它的那个
人**手里有（`CreateProcess` 的返回），跨进程拿不到；这里能做的就是不再把号当身份。
"""
import ctypes
import os

#: 收它（TerminateProcess）与读它自己那份创建时间（GetProcessTimes）各要的一种权利。
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

#: 四种结局都在这里点名，调用方按**值**分（不读措辞）：收了 / 它早走了 / 号已经是别人的了 /
#: 读不到（含"根本没有凭据"）。只有第一个意味着**动了手**。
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
    """我起的那个进程的凭据：它的号 + **它自己的创建时间** + 凭什么认为那个号是它的。"""

    __slots__ = ("pid", "created", "witness")

    def __init__(self, pid, created, witness=""):
        self.pid = int(pid)
        self.created = int(created)
        self.witness = witness

    def described(self):
        """报账与判词里点名用（一句话说清这份凭据记的是什么）。"""
        return "pid %d created %d (%s)" % (self.pid, self.created, self.witness or "no witness given")


def _open(pid, access):
    """打开那个号 -> 句柄（打不开 = 它不在进程表里 / 不许我碰，都是 None）。"""
    if _kernel32 is None:
        return None
    handle = _kernel32.OpenProcess(access, False, int(pid))
    return handle or None


def _close(handle):
    if handle:
        _kernel32.CloseHandle(handle)


def _created(handle):
    """那份句柄上读到的创建时间（100 ns 一格的那个整数）；读不到 -> None。"""
    made, gone, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                               wintypes.FILETIME(), wintypes.FILETIME())
    if not _kernel32.GetProcessTimes(handle, ctypes.byref(made), ctypes.byref(gone),
                                     ctypes.byref(kernel), ctypes.byref(user)):
        return None
    return (int(made.dwHighDateTime) << 32) | int(made.dwLowDateTime)


def of(pid, witness=""):
    """把一个**现在**由 witness 担保是它自己的进程记下来。-> Record | None（它已经不在了）

    调用方在**它自己报出那个号的那一刻**调用这里：`--session start` 印出来的那一行里的 pid
    就是宿主自己写的（它自己那根管子上那句 `[SESSION] host … pid=<它自己>`，父进程原样转印），
    所以"这个号指的是我起的那一台"这句话是**它自己**说的，不是别人转述的。
    """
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
    """把这份凭据上那一个收掉。-> (结局, 一句英文理由)

    结局是 COLLECTED / GONE / SOMEONE_ELSE / UNKNOWN 之一 —— 只有 COLLECTED 才意味着**动了手**，
    其余三种都什么都没做（前两种是"没事可做"，第三种是"那个号已经被别人接手了"）。
    """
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
