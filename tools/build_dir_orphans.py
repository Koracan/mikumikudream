#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""这一棵树自己的**旧孤儿窗口**：程序就在这棵树的 build/ 下、命令行恰好 `--port 0`、而父进程已经不在。

现场（整跑被中断：Ctrl-C / 被杀 / 崩）：它起过的窗口还活着，父进程全死了，而那个窗口**按住**
`<tree>/build/mmdm_gui.exe` —— 下一次 `mise run build` 于是以 LNK1104 失败（构建现在会点名是谁
按着，但按着的那一个仍然得有人收）。它不只是脏：机器上躺着一个没人打算在跑的窗口，本身就是
「机器状态决定判决」那一类。

**四条边界**（这是一件动手的事，所以每一条都要能说出来）：

  1. **只认这一棵树**：命令行里那个可执行文件的**路径**（abspath 比，**从不按映像名**）落在调用方
     给的 build 目录里，而且那个进程自己那份**映像路径**是**同一个文件**；
  2. **只认测试形状**：命令行**恰好**是 `--port 0`、再无别的参数（用户的会话带项目文件 / 具名端口 /
     别的开关 ⇒ 一个字都不碰）；
  3. **只认父进程已经不在的**：父号不在进程表里，或者那个号已经由**另一个**进程接着（它比这个窗口
     **晚**创建 ⇒ 号被回收了，真正的父进程早走了）。父进程还在的、判不出来的，一律不碰；
  4. **按身份收**：`tools/process_identity.py`（号 + 它自己句柄上读到的创建时间）逐个收 ——
     **从不按映像名杀、从不 broad taskkill**；号被回收过的那一枪发不出去（那正是这一层要的）。

这一层只**读**进程表判形状（一个进程都不动）；动手那一步是 `collect()`，由调用方决定要不要
（`mise run clean` 默认只打计划，`--apply` 才收）。看不见就如实说看不见（`look()` 的后两格），
不静默降级：**"看不见"不许变成"不存在"**。

相对路径按**那一棵树的根**解（`cd <tree>` 之后 `build/mmdm_gui.exe --port 0` 指的是同一个文件）；
按别的工作目录解出来的相对串因此不算这一棵树的 —— 宁可漏收，不可错收。

退出码：0 = 看过了（报告在 stdout；没给 `--apply` 就一个进程都没动）/ 1 = 看不见（理由在 stdout）/
2 = 用法错 / 3 = 给了 `--apply` 而有点名的窗口**没收掉**（其余照收）。
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import build_dir_holders  # noqa: E402 —— 读这台机器的进程表只有那一份实现（只读，一个进程都不动）
import process_identity  # noqa: E402 —— 按身份收只有那一份实现（号 + 它自己那份创建时间）

#: 测试形状的那两个 token（探端口的那一种窗口：`<产物> --port 0`）。**相邻、且仅此两个**才算。
PORT_FLAG = "--port"
PORT_PROBE = "0"

#: 报告走的具名通道（人与判据都读它；每一条窗口一行）。
ORPHAN_MARK = "[ORPHAN]"
#: 说不清的那几条（映像在本树 build/ 下、但命令行读不到 / 身份读不到）：如实报出来，不静默漏掉。
UNCLEAR_MARK = "[WARN]"

def split_command_line(text):
    """命令行 -> token 表。-> list[str]

    Windows 的规矩：空白分列，双引号里的字面照收（引号自己不是内容）；**反斜杠不当转义**
    （路径里全是它），所以不是 shlex。这一层要判的只是"第一个 token 是哪一个文件、后面跟的是不是
    恰好 `--port 0`"。
    """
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
    """比路径用的那一种写法（绝对 + 大小写与分隔符归一）。"""
    return os.path.normcase(os.path.abspath(path))


def inside(path, roots):
    """这个路径落在那几个根里的某一个里吗？"""
    where = normal(path)
    for root in roots:
        wanted = normal(root)
        if where == wanted or where.startswith(wanted.rstrip(os.sep) + os.sep):
            return True
    return False


def resolves_to(token, build_dirs):
    """命令行里那颗可执行文件 -> 归一后的绝对路径；**解不进**任何一棵 build 树 -> None。

    绝对路径照原样；相对串按它可能是的那一棵树的根解（build/ 的父亲 = `cd <tree>` 之后那个工作
    目录）。一个都解不进那些 build 目录 ⇒ 它是**别的**工作目录下的相对串，不是这一棵树的。
    """
    if os.path.isabs(token):
        return normal(token) if inside(token, build_dirs) else None
    for build in build_dirs:
        candidate = os.path.join(os.path.dirname(normal(build)), token)
        if inside(candidate, build_dirs):
            return normal(candidate)
    return None


class Window(object):
    """一条**判成孤儿**的窗口：要收的那个对象（凭据）+ 凭什么判成它（判词与命令行）。"""

    __slots__ = ("record", "parent", "image", "command", "why_orphan")

    def __init__(self, record, parent, image, command, why_orphan):
        self.record = record
        self.parent = parent
        self.image = image
        self.command = command
        self.why_orphan = why_orphan

    def described(self):
        """报告里那一条：**pid + 命令行**（这一票要求点名的两个数），括号里说它凭什么算孤儿。"""
        return "pid %d -- %s (%s)" % (self.record.pid, self.command, self.why_orphan)


def parent_verdict(parent, created, listed):
    """那个窗口的父进程还在不在 -> (已经不在?, 一句英文判词)。

    两个事实说了算：父号在不在进程表里；在的话，那个号的持有者是不是**比这个窗口晚**创建
    （晚 ⇒ 这个号已经被回收，真正的父进程早走了）。持有者的创建时间**读不到时当作还活着** ——
    判不出来就不动手，而这件事由第二格的判词说出来。
    """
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
    """此刻这一棵树自己的测试形状孤儿窗口 -> (窗口表, 说不清的, 看不见的理由)。

    * 窗口表：判成孤儿的（每条带凭据与判词），按号排序；
    * 说不清的：映像就在本树 build/ 下、但命令行或身份读不到的 —— 如实报出来，不静默漏掉；
    * 看不见的理由：这台机器的进程表读不出来时的那句话（那时前两格都是空的）。
    """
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
        #   自己不算：这一层的命令行里就写着那些 build 目录（这份报告不能把自己点成一条窗口）。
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
    """逐条按身份收 -> [(窗口, 结局, 一句英文理由)]（结局的取值就是 process_identity 那四个）。

    收不动一个**也不许把这一趟带崩**：那一条按 UNKNOWN 记账（调用方据此给非零码），其余照收。
    """
    account = []
    for window in windows:
        try:
            outcome, reason = process_identity.collect(window.record)
        except Exception as exc:            # noqa: BLE001 —— 收不掉一个也是一个结局（按名报）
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
