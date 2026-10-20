#!/usr/bin/env python3
"""The audit hook: a case that opens a file under <repo>/src is red, and the red names who opened what.

The ban is absolute -- a judgement judges the product's behaviour, the readings the product reports
and the bytes of its products, never the text of the sources the product was written from -- so this
module holds no registry and no exemption list. It knows two things: where src/ is, and who opened
the file. It is installed by run_all_worker.worker_main, the fresh process every tier and every
--pattern narrow run passes through before a single case is collected.

Range, so nobody reads more into it than it does: it stops a slip, not malice. A subprocess a
judgement starts is not seen (the read happens in another interpreter), and running a module
directly instead of through the test machine's entry is out of range entirely.
"""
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
    """Where src/ is, who opened it, and the case that was running when somebody did."""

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
        watcher.opened(file, how)
        return original(file, *args, **kwargs)
    return wrapper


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
