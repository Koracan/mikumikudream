#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""这一棵树自己的旧孤儿窗口：程序在本树 build/ 下、命令行恰好 --port 0、父进程已不在。

只认这一棵树、只认那一种测试形状、只认父进程已不在的；按身份收，不按映像名杀，也不做 broad taskkill。
这一层只读进程表；动手在 collect()，由调用方决定是否执行。看不见就如实说看不见。

退出码：0 看过了（没给 --apply 就不动进程）/ 1 看不见 / 2 用法错 / 3 有点名的窗口没收掉。
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.toolchain import build_dir_holders
from tools.common import process_identity

#: 测试形状只有这两个 token，相邻且仅此两个才算。
PORT_FLAG = "--port"
PORT_PROBE = "0"

ORPHAN_MARK = "[ORPHAN]"
#: 映像在本树 build/ 下但身份读不到的，也如实报出来。
UNCLEAR_MARK = "[WARN]"

def split_command_line(text):
    """命令行 -> token 表：空白分列，引号内照收；反斜杠不是转义，所以不用 shlex。"""
    tokens, current, quoted = [], [], False
    for char in text:
        if char == '"':
            quoted = not quoted
            continue
        if not quoted and char in " \t":
            if current:
                tokens.append("".join(current))
                current = []
            continue
        current.append(char)
    if current:
        tokens.append("".join(current))
    return tokens


def normal(path):
    return os.path.normcase(os.path.abspath(path))


def inside(path, roots):
    where = normal(path)
    for root in roots:
        wanted = normal(root)
        if where == wanted or where.startswith(wanted.rstrip(os.sep) + os.sep):
            return True
    return False


def resolves_to(token, build_dirs):
    """可执行文件 token -> 归一绝对路径；相对串按各 build 树的根解，解不进就返回 None。"""
    if os.path.isabs(token):
        return normal(token) if inside(token, build_dirs) else None
    for build in build_dirs:
        candidate = os.path.join(os.path.dirname(normal(build)), token)
        if inside(candidate, build_dirs):
            return normal(candidate)
    return None


class Window(object):

    __slots__ = ("record", "parent", "image", "command", "why_orphan")

    def __init__(self, record, parent, image, command, why_orphan):
        self.record = record
        self.parent = parent
        self.image = image
        self.command = command
        self.why_orphan = why_orphan

    def described(self):
        """报告里一条：pid + 命令行，括号里是判成孤儿的理由。"""
        return "pid %d -- %s (%s)" % (self.record.pid, self.command, self.why_orphan)


def parent_verdict(parent, created, listed):
    """父进程还在不在 -> (已不在?, 判词)；创建时间读不到时当作还活着。"""
    parent = int(parent)
    if parent not in listed:
        return True, "its parent (pid %d) is not in the process list any more" % parent
    holder = process_identity.of(parent, witness="pid %d was named as this window's parent by the process"
                                                " table" % parent)
    if holder is None:
        return False, "pid %d is in the process list and its own creation time could not be read" % parent
    if holder.created > created:
        return True, ("pid %d is in the process list, but it was created after this window, so that number"
                      " was recycled and this window's parent is gone" % parent)
    return False, "its parent (pid %d) is still in the process list" % parent


def look(build_dirs, rows=None):
    """-> (判成孤儿的窗口表, 说不清的, 看不见的理由)。"""
    build_dirs = [os.path.abspath(path) for path in build_dirs]
    if not build_dirs:
        return [], [], "no build directory was given, so there is nothing to look at"
    rows = build_dir_holders.rows() if rows is None else rows
    if rows is None:
        return [], [], "this host's process table could not be read here"
    listed = set(int(row[0]) for row in rows)
    mine = os.getpid()
    windows, unclear = [], []
    for pid, parent, image, command in rows:
        pid = int(pid)
        # 自己不算：这一层的命令行里就写着那些 build 目录。
        if pid == mine or not image or not inside(image, build_dirs):
            continue
        if command is None:
            unclear.append("pid %d runs out of this tree (%s) but its command line could not be read, so it"
                           " was left alone" % (pid, image))
            continue
        tokens = split_command_line(command)
        resolved = resolves_to(tokens[0], build_dirs) if tokens else None
        if resolved is None or resolved != normal(image):
            continue
        if tokens[1:] != [PORT_FLAG, PORT_PROBE]:
            continue
        record = process_identity.of(pid, witness="the process table names pid %d as %s with the command"
                                                  " line %s" % (pid, image, command))
        if record is None:
            unclear.append("pid %d runs out of this tree with the test window shape, but it could not be"
                           " identified on its own handle, so it was left alone" % pid)
            continue
        gone, why = parent_verdict(parent, record.created, listed)
        if not gone:
            continue
        windows.append(Window(record, parent, image, command, why))
    windows.sort(key=lambda window: window.record.pid)
    return windows, unclear, None


def collect(windows):
    """逐条按身份收；收不动一条记 UNKNOWN，其余照收。-> [(窗口, 结局, 理由)]"""
    account = []
    for window in windows:
        try:
            outcome, reason = process_identity.collect(window.record)
        except Exception as exc:            # noqa: BLE001
            outcome, reason = (process_identity.UNKNOWN,
                               "this one could not be collected here (%s)" % exc)
        account.append((window, outcome, reason))
    return account


def main(argv):
    parser = argparse.ArgumentParser(description="collect this tree's own orphan windows: the test-shaped"
                                                 " ones (a program under its build/ started with exactly"
                                                 " --port 0, whose parent is gone)",
                                     add_help=True)
    parser.add_argument("--build-dir", action="append", default=[], required=True,
                        help="one of this tree's build directories (repeatable)")
    parser.add_argument("--apply", action="store_true",
                        help="really collect them, by identity (without this flag nothing is touched); a"
                             " test-shaped orphan window is one whose command line is exactly"
                             " \"<program> --port 0\", whose program (and image) is a file under one of"
                             " these build directories, and whose parent is gone")
    args = parser.parse_args(argv)
    windows, unclear, why = look(args.build_dir)
    if why:
        print("[ORPHAN] could not look: %s" % why)
        return 1
    for line in unclear:
        print("%s %s" % (UNCLEAR_MARK, line))
    for window in windows:
        print("%s %s" % (ORPHAN_MARK, window.described()))
    if not args.apply:
        print("%s %d test-shaped orphan window(s) of this tree (plan only: none was collected)"
              % (ORPHAN_MARK, len(windows)))
        return 0
    left = 0
    for window, outcome, reason in collect(windows):
        print("%s pid %d %s: %s" % (ORPHAN_MARK, window.record.pid, outcome, reason))
        if outcome == process_identity.UNKNOWN:
            left += 1
    print("%s %d test-shaped orphan window(s) of this tree, %d collected, %d not collected"
          % (ORPHAN_MARK, len(windows), len(windows) - left, left))
    return 3 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
