#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建失败时点名是谁按着这棵树的 build 产物。

只报看得见的事实：映像路径就在该 build 目录里的进程，或命令行点名了该目录的进程。
不猜是哪一扇文件、不动任何进程。退出码：0 看过了 / 1 看不见 / 2 用法错。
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

_COMMAND_LINE = 60

#: 报告最多打印几条（构建失败时随错误信息一起读）。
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
    """-> list[(pid, ppid)] | None；父号给 build_dir_orphans 判父进程是否还在。"""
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
    size = ctypes.wintypes.DWORD(MAX_PATH)
    buffer = ctypes.create_unicode_buffer(MAX_PATH)
    if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        return ""
    return buffer.value


def command_line(handle):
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
    if not text:
        return False
    squashed = os.path.normcase(text).replace("/", "\\")
    for one in wanted:
        if one and os.path.normcase(os.path.abspath(one)).replace("/", "\\") in squashed:
            return True
    return False


def holders(build_dir, paths):
    if _kernel32 is None:
        return [], "this host is not Windows, so its process table cannot be read here"
    found = rows()
    if found is None:
        return [], "the process table could not be read on this host"
    wanted = [build_dir] + list(paths)
    lines = []
    me = os.getpid()
    for pid, _parent, image, command in found:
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
