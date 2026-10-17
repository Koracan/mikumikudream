#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建失败时**点名**是谁按着这棵树 build 目录里的产物。

现场：一整跑被中断（Ctrl-C / 被杀）之后，它起过的窗口还在跑，而它**按住**
`<tree>/build/mmdm_gui.exe` —— 下一次 `mise run build` 于是以
`LINK : fatal error LNK1104: 无法打开文件"mmdm_gui.exe"` 失败。那句话只说了"打不开"，
它没说**是谁**按着：于是下一个人先怀疑源码坏了（lead 今天就撞上：kill 掉八个孤儿之后 [OK]）。

这个工具只做一件事：把"此刻有哪些进程**能**按着这份产物"如实列出来 —— 判的是**事实**，
不是嫌疑：

  * 映像路径就在这个 build 目录里的进程（一个正在跑的 `build/mmdm_gui.exe` 正是这样按住自己的；
    别的树的那一枚在**别的目录**里，所以不会被点到这里来）；
  * 命令行里点名了这个目录（或者其中一个产物的）进程 —— 起它的那一个人留下了字据。

**不猜是哪一扇文件、也不动任何东西**：它只报它看得见的（pid + 映像路径 + 命令行），
没有谁在跑就说"没看见"，看不见就说"看不见"（退出码 1，理由写出来）。

退出码：0 = 看过了（报告在 stdout）/ 1 = 看不见（理由在 stdout）/ 2 = 用法错。
"""
import argparse
import ctypes
import ctypes.wintypes
import os
import sys

_IS_WINDOWS = os.name == "nt"
MAX_PATH = 32768            # QueryFullProcessImageNameW 收的是长路径
TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

if _IS_WINDOWS:
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
    _kernel32.OpenProcess.restype = ctypes.c_void_p
    _kernel32.OpenProcess.argtypes = (ctypes.wintypes.DWORD, ctypes.wintypes.BOOL,
                                      ctypes.wintypes.DWORD)
    _kernel32.CloseHandle.restype = ctypes.wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
    _kernel32.QueryFullProcessImageNameW.restype = ctypes.wintypes.BOOL
    _kernel32.QueryFullProcessImageNameW.argtypes = (ctypes.c_void_p, ctypes.wintypes.DWORD,
                                                     ctypes.c_wchar_p,
                                                     ctypes.POINTER(ctypes.wintypes.DWORD))
    _kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    _kernel32.CreateToolhelp32Snapshot.argtypes = (ctypes.wintypes.DWORD, ctypes.wintypes.DWORD)
    _kernel32.Process32FirstW.restype = ctypes.wintypes.BOOL
    _kernel32.Process32FirstW.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    _kernel32.Process32NextW.restype = ctypes.wintypes.BOOL
    _kernel32.Process32NextW.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    _ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    _ntdll.NtQueryInformationProcess.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                                 ctypes.wintypes.ULONG,
                                                 ctypes.POINTER(ctypes.wintypes.ULONG))
else:
    _kernel32 = None
    _ntdll = None

#: 命令行那一格（NtQueryInformationProcess 的 ProcessCommandLineInformation）。
_COMMAND_LINE = 60

#: 最多打印几条。这份报告会跟着构建失败那一句话一起被人读，所以它是**有界**的：
#: 前几条点名（pid + 映像路径 + 命令行），其余只报个数。
HOLDER_SAMPLE = 8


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
                ("szExeFile", ctypes.c_wchar * 260)]


class _UnicodeString(ctypes.Structure):
    _fields_ = [("Length", ctypes.wintypes.USHORT), ("MaximumLength", ctypes.wintypes.USHORT),
                ("Buffer", ctypes.c_void_p)]


def process_table():
    """此刻进程表里的 (号, 父号) 两列。-> list[(pid, ppid)] | None（看不见 / 这台机器上没有进程表）

    父号是**给别人用的**：收旧孤儿窗口那一层（`tools/build_dir_orphans.py`）要判"这个窗口的父进程
    还在不在"，而这一列只有进程表说得出来 —— 它不去猜、也不另读一遍这台机器。
    """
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


def image_path(handle):
    """那个句柄上那个进程的**映像路径**（读不到 -> ""）。"""
    size = ctypes.wintypes.DWORD(MAX_PATH)
    buffer = ctypes.create_unicode_buffer(MAX_PATH)
    if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        return ""
    return buffer.value


def command_line(handle):
    """那个进程的命令行（这台宿主不许我读 -> None；读得到但它是空的 -> ""）。"""
    needed = ctypes.wintypes.ULONG()
    _ntdll.NtQueryInformationProcess(handle, _COMMAND_LINE, None, 0, ctypes.byref(needed))
    size = max(int(needed.value), 4096)
    buffer = ctypes.create_string_buffer(size)
    status = _ntdll.NtQueryInformationProcess(handle, _COMMAND_LINE, buffer, size,
                                              ctypes.byref(needed))
    if status != 0:
        return None
    text = ctypes.cast(buffer, ctypes.POINTER(_UnicodeString)).contents
    if not text.Buffer or not text.Length:
        return ""
    return ctypes.wstring_at(text.Buffer, text.Length // 2)


def rows():
    """此刻能看见的进程：(号, 父号, 映像路径, 命令行 or None)。-> list | None（看不见）"""
    if _kernel32 is None:
        return None
    table = process_table()
    if table is None:
        return None
    found = []
    for pid, parent in table:
        handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            continue
        try:
            found.append((pid, parent, image_path(handle), command_line(handle)))
        finally:
            _kernel32.CloseHandle(handle)
    return found


def names_it(text, wanted):
    """这段文本（映像路径或命令行）里点到了这个目录 / 这一条路径吗？（大小写与分隔符不敏感）"""
    if not text:
        return False
    squashed = os.path.normcase(text).replace("/", "\\")
    for one in wanted:
        if one and os.path.normcase(os.path.abspath(one)).replace("/", "\\") in squashed:
            return True
    return False


def holders(build_dir, paths):
    """看得见的那几条"能按着这些产物"的进程。-> (list[str], 看不见的理由 or None)"""
    if _kernel32 is None:
        return [], "this host is not Windows, so its process table cannot be read here"
    found = rows()
    if found is None:
        return [], "the process table could not be read on this host"
    wanted = [build_dir] + list(paths)
    lines = []
    me = os.getpid()
    for pid, _parent, image, command in found:
        #   自己不算：这一句命令行里就写着这个目录（那份报告不能把自己也点成嫌疑人）。
        if pid == me:
            continue
        if names_it(image, wanted) or names_it(command, wanted):
            lines.append("[HOLDER] pid=%d image=%s command=%s"
                         % (pid, image or "(unreadable)", command if command is not None else "(unreadable)"))
    return lines, None


def main(argv):
    parser = argparse.ArgumentParser(description="name the processes that can be holding this build "
                                                 "directory's products")
    parser.add_argument("--build-dir", required=True,
                        help="the build directory whose products the build could not open")
    parser.add_argument("--path", action="append", default=[],
                        help="one product path to look for as well (repeatable)")
    args = parser.parse_args(argv)
    build_dir = os.path.abspath(args.build_dir)
    lines, why = holders(build_dir, [os.path.abspath(path) for path in args.path])
    if why:
        print("[HOLDERS] could not look: %s" % why)
        return 1
    for line in lines[:HOLDER_SAMPLE]:
        print(line)
    if len(lines) > HOLDER_SAMPLE:
        print("[HOLDERS] and %d more can be holding it (not listed here; the first %d are above)"
              % (len(lines) - HOLDER_SAMPLE, HOLDER_SAMPLE))
    if lines:
        print("[HOLDERS] %d process(es) this host can see can be holding %s"
              % (len(lines), build_dir))
    else:
        print("[HOLDERS] nothing this host can see is running out of %s" % build_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
