# -*- coding: utf-8 -*-
"""桌面独占锁：真鼠标/键盘落到的是屏幕像素上任何一个窗口，所以「要有真输入的那一段」必须独占。

两个 ticket（08 / 09）各自发明了一次同一把锁，这是那两处的**唯一实现**。

协议（每一步都在日志里说清楚，别让它变成一条不能验证的规矩）：

  * 锁文件 C:\\Users\\korac\\Blender\\mmd-desktop.lock，内容 "<pid> <UTC ISO8601>"，
    用 O_CREAT|O_EXCL **独占创建** —— 创建成功就是拿到了；
  * 拿不到就**退避重试**（2s 起、×1.5、上限 30s），**不抢**；
  * 只有同时满足「时间戳比现在早 **20 分钟以上**」**且**「tasklist 里没有任何
    MikuMikuDance*.exe」才当成**陈旧锁**接管，而且**接管要说出来**（日志 + 返回值里的 stolen）；
  * 释放：删文件（release()），runner 把它放在 finally 里，绝不留锁在场；
  * 时间戳的比较用 calendar.timegm 按 **UTC** 算 —— 拿本地时间减 UTC 时间戳会算出 8 小时的
    假年龄，那会让人把一把活锁当陈旧的抢掉（另一个 ticket 踩过）。
"""
import calendar
import os
import subprocess
import time

LOCK_PATH = r"C:\Users\korac\Blender\mmd-desktop.lock"
STALE_SECONDS = 20 * 60
MMD_IMAGE_FILTER = "MikuMikuDance*.exe"

BACKOFF_MIN = 2.0
BACKOFF_FACTOR = 1.5
BACKOFF_MAX = 30.0


def parse_stamp(text):
    """(owner, stamp, age_seconds)。解析不了 ⇒ age=None（**绝不**当成陈旧）。"""
    try:
        owner, stamp = str(text).split()[:2]
        age = time.time() - calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))
        return owner, stamp, age
    except Exception:
        return "?", "?", None


def mmd_running(ignore_pids=()):
    """有没有 MikuMikuDance 在跑？**问不出来就当成「在跑」**（宁可等，不抢）。"""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + MMD_IMAGE_FILTER],
                             capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return True
    if "MikuMikuDance" not in out or "No tasks" in out:
        return False
    if not ignore_pids:
        return True
    # tasklist 只给映像名，给不出「剩下的那些是不是我们自己的」；有 ignore_pids 时按 pid 列一遍。
    try:
        detail = subprocess.run(["tasklist", "/FO", "CSV", "/NH"],
                                capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return True
    skip = set(str(p) for p in ignore_pids)
    for line in detail.splitlines():
        cells = [c.strip('"') for c in line.split('","')]
        if len(cells) >= 2 and cells[0].startswith("MikuMikuDance") and cells[1] not in skip:
            return True
    return False


class DesktopLock(object):
    """拿不到就等；不抢；迟早要么拿到（可能是接管陈旧锁）要么明确放弃。"""

    def __init__(self, path=LOCK_PATH, stale_seconds=STALE_SECONDS, log=None):
        self.path = path
        self.stale_seconds = stale_seconds
        self.log = log or (lambda msg: None)
        self.held = False
        self.waits = 0
        self.stolen = None            # 接管过陈旧锁时记 (owner, stamp, age)
        self.waited_seconds = 0.0
        self.holder = None            # 放弃时对方是谁：(owner, stamp, age)

    # ---- 观测 -------------------------------------------------------------
    def peek(self):
        """现在锁在谁手里？(owner, stamp, age)；没有锁就 None。"""
        if not os.path.exists(self.path):
            return None
        try:
            with open(self.path, encoding="utf-8", errors="replace") as handle:
                return parse_stamp(handle.read())
        except OSError:
            return ("?", "?", None)

    # ---- 拿 / 放 -----------------------------------------------------------
    def _try_create(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        try:
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            os.write(fd, ("%d %s\n" % (os.getpid(), stamp)).encode("utf-8"))
        finally:
            os.close(fd)
        return True

    def acquire(self, timeout=900.0, ignore_pids=()):
        """最多等 timeout 秒。返回 True/False；两条路径都把话说清楚（日志 + 计数字段）。"""
        started = time.time()
        delay = BACKOFF_MIN
        while True:
            if self._try_create():
                self.held = True
                self.log("the desktop lock was acquired (after %d waits / %.1fs%s)"
                         % (self.waits, self.waited_seconds,
                            ", it took over a stale lock" if self.stolen else ""))
                return True
            owner, stamp, age = parse_stamp(
                open(self.path, encoding="utf-8", errors="replace").read()
                if os.path.exists(self.path) else "")
            self.holder = (owner, stamp, age)
            if age is not None and age > self.stale_seconds and not mmd_running(ignore_pids):
                self.log("the desktop lock looks stale (owner=%s, stamp=%s, age=%.0fs > %ds)"
                         "and no MikuMikuDance is running at all: **take it over**"
                         % (owner, stamp, age, self.stale_seconds))
                self.stolen = (owner, stamp, age)
                try:
                    os.remove(self.path)
                except OSError:
                    pass
                continue
            if time.time() - started > timeout:
                self.log("waited %.0fs for the desktop lock and still could not get it (owner=%s since %s, age=%s)"
                         ": giving up, no real input at all" % (time.time() - started, owner, stamp,
                                                    "?" if age is None else "%.0fs" % age))
                return False
            self.waits += 1
            if self.waits <= 3 or self.waits % 6 == 0:
                self.log("someone else holds the desktop lock (owner=%s since %s): backing off %.1fs and retrying, not stealing it"
                         % (owner, stamp, delay))
            time.sleep(delay)
            self.waited_seconds += delay
            delay = min(delay * BACKOFF_FACTOR, BACKOFF_MAX)

    def release(self, log=None):
        """删锁。**幂等**：没拿到 / 已经被删掉都不抛。"""
        say = log or self.log
        if not self.held:
            return False
        owner, stamp, _age = self.peek() or (None, None, None)
        try:
            os.remove(self.path)
        except OSError:
            self.held = False
            return False
        self.held = False
        say("the desktop lock was released (the lock file holds our pid=%d, stamp=%s)" % (os.getpid(), stamp))
        return True

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError("the desktop lock is not available, refusing to do real input (owner=%s)" % (self.holder,))
        return self

    def __exit__(self, *exc):
        self.release()
        return False

    def report(self):
        """进 run.json 的那一小块。"""
        return {"path": self.path, "acquired": bool(self.held), "waits": self.waits,
                "waited_seconds": round(self.waited_seconds, 1),
                "stale_seconds": self.stale_seconds,
                "stolen": None if not self.stolen else
                {"owner": self.stolen[0], "stamp": self.stolen[1],
                 "age_seconds": round(self.stolen[2], 1)},
                "holder": None if not self.holder else
                {"owner": self.holder[0], "stamp": self.holder[1],
                 "age_seconds": None if self.holder[2] is None else round(self.holder[2], 1)}}
