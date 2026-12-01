#!/usr/bin/env python3
"""审计钩子：判据打开并读取源码下的文件时整跑红，红里点名是谁读了什么。它只拦误读，不管恶意，也看不见另一个解释器里的进程读取。"""
import builtins
import io
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

_HERE = os.path.normcase(os.path.abspath(__file__))

ONE_SENTENCE = ("a judgement judges the product's behaviour, the readings the product reports and"
                " the bytes of its products, so it does not open the text it was written from"
                " -- this run is red because of this read")


class SourceRead(AssertionError):
    """Raised in place of the read: the case that opened the file goes red and says which file."""


class Watcher(object):

    def __init__(self, root, src_name="src"):
        self.root = os.path.abspath(root)
        self.src = os.path.normcase(os.path.join(self.root, src_name))
        self.lock = threading.Lock()
        self.found = []
        self.case = ""
        self.installed = False

    def note_case(self, name):
        with self.lock:
            self.case = name or ""

    def violations(self):
        with self.lock:
            return list(self.found)

    def under_src(self, path):
        if not isinstance(path, (str, bytes, os.PathLike)):
            return False
        try:
            full = os.path.normcase(os.path.abspath(os.fspath(path)))
        except (TypeError, ValueError):
            return False
        return full == self.src or full.startswith(self.src + os.sep)

    def reader(self):
        """The nearest frame inside this repository: the reading module, not the library it went through."""
        frame = sys._getframe(2)
        while frame is not None:
            name = os.path.abspath(frame.f_code.co_filename)
            if os.path.normcase(name) == _HERE:
                frame = frame.f_back
                continue
            relative = os.path.relpath(name, self.root)
            if not relative.startswith(".." + os.sep) and relative != "..":
                return relative.replace("\\", "/"), frame.f_lineno
            frame = frame.f_back
        return "(outside this repository)", 0

    def opened(self, path, how):
        if not self.under_src(path):
            return
        reader, line = self.reader()
        target = os.path.relpath(os.path.abspath(os.fspath(path)), self.root).replace("\\", "/")
        message = "%s:%d opened %s (%s): %s" % (reader, line, target, how, ONE_SENTENCE)
        with self.lock:
            if all(item["message"] != message for item in self.found):
                self.found.append({"reader": reader, "line": line, "file": target, "how": how,
                                   "case": self.case, "message": message})
        raise SourceRead(message)


def _hooked(watcher, how, original):
    def wrapper(file, *args, **kwargs):
        watcher.opened(_resolved(file, kwargs.get("dir_fd")), how)
        return original(file, *args, **kwargs)
    return wrapper


def _resolved(file, dir_fd):
    """带 dir_fd 的那一下里那个名字是相对那个目录的，不是相对这里的工作目录。"""
    if dir_fd is None or not isinstance(file, (str, bytes, os.PathLike)):
        return file
    try:
        base = os.readlink("/proc/self/fd/%d" % dir_fd)
    except OSError:
        return file
    return os.path.join(base, file)


def install(root=ROOT, watcher=None):
    """Install it into this interpreter once; a second call hands back the same watcher."""
    watcher = watcher or Watcher(root)
    if watcher.installed:
        return watcher
    opened = _hooked(watcher, "open", builtins.open)
    builtins.open = opened
    io.open = opened
    real_os_open = os.open
    os.open = _hooked(watcher, "os.open", real_os_open)
    watcher.installed = True
    return watcher
