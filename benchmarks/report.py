#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次 bench 的那一份记录器：人读一份、机读一份，**同源**。

形状照 tests/run_all_report.py 那个先例：两份产物由同一个记录器产出，只是换一种渲染（一个
一条记录一行）。不许两处各拼一份字符串 —— 两处一定会漂，而「这一条读数是多少」「它归哪一条
待测项」正是靠两份一致才答得出来。

    行          含义
    [HEADER]    一次跑的机器前提（写在最前面，一次写全；缺一格的跑**根本走不到这里**：它被拒了）
    [RUN]       整次跑的耗时、条目数、几个计数（measured = **有效**读数：invalid 的那几条不算）
    [ITEM]      **逐条待测项**：模块、逐字命令行、自己的进程与时段、这条读数**是哪一份二进制**
                量出来的（guest-exe）、它的那几个读数。**这一行永远是一行**（红了也一样）：
                invalid= 折成一行，完整 traceback 在 [TRANSCRIPT] 块里。status=measured 是
                "它交回了读数"（能不能用看 invalid=），status=void 是"一条读数都没交回"
                （崩了 / 超时；它那一段的 start_ms / end_ms / elapsed 照旧在行里）
    [IDENTITY]  该条目的**身份**：它真跑的那条逐字命令行 + 哪一份预览 + 世界从哪一帧起
                （缺的那几格写 "-"；缺身份的读数在 [ITEM] 的 invalid 里点名为什么）
    [READING]   该条目名下的一条读数（至少一条 duration_ms 是真的墙钟）
    [TRANSCRIPT] 逐条待测项的 stdout 尾部（只在人读那一份里）

绝对量级的读数**只记不判**（ADR-0037）：这里没有任何一行是判决，判据的形状留给后面的票
（只许同一次跑内的两臂之差）。
"""
import json
import os
import time

#: 结果文件住的目录名（在构建树根那一层；`mise run clean` 的白名单认它）。
RESULTS_DIRNAME = os.path.join("build", "bench-results")

#: 人读那一份的后缀（与 tests/run_all_report.py 的结果文件同一族：同一支笔 + 机读孪生）。
RESULT_SUFFIX = ".txt"


def utc_stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def result_path(results_dir, label, stamp=None):
    """`<结果目录>/<UTC>-<label>` —— 机读那一份只换后缀，于是两份一定指的是同一次跑。"""
    stamp = stamp or time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return os.path.abspath(os.path.join(results_dir, "%s-%s%s" % (stamp, label, RESULT_SUFFIX)))


def jsonl_path(path):
    """机器可读的那一份：与人读的那份**同一个记录器**产出，只是换一种渲染。"""
    return os.path.splitext(path)[0] + ".jsonl"


def format_run_row(row):
    return ("[RUN] items=%d measured=%d void=%d invalid=%d elapsed=%.3fs"
            % (row["items"], row["measured"], row["void"], row["invalid"], row["elapsed"]))


def shown(value):
    """0 与空串是**两样东西**：没声明的那几格写 "-"，而 0 帧就是 0（帧 0 是合法的那一帧）。"""
    return "-" if value is None or value == "" else value


def format_item_row(row):
    invalid = row.get("invalid") or "-"
    return ("[ITEM] item=%s module=%s command=%s pid=%s rc=%s start_ms=%s end_ms=%s"
            " elapsed=%.3fs readings=%d status=%s guest-exe=%s invalid=%s"
            % (row["item"], row["module"], row["command"], row["pid"], row["rc"],
               row["start_ms"], row["end_ms"], row["elapsed"], row["readings"], row["status"],
               shown(row.get("guest_exe")), invalid))


def format_identity_row(row):
    """一条待测项的身份：它**真跑**的那条逐字命令行 + 哪一份预览 + 世界从哪一帧起。"""
    return ("[IDENTITY] item=%s command=%s preview=%s world_frame=%s start_frame=%s"
            % (row["item"], shown(row.get("ran_command")), shown(row.get("preview")),
               shown(row.get("world_frame")), shown(row.get("start_frame"))))


def format_reading_row(row):
    return ("[READING] item=%s key=%s value=%s" % (row["item"], row["key"], row["value"]))


class BenchRecorder(object):
    """一次 bench 的一份记录器。**两份产物都由这里长出来。**"""

    def __init__(self, header):
        self.header = list(header)
        self.run_row = None
        self.items = []
        self.readings = []
        self.transcripts = []

    def record_run(self, **fields):
        self.run_row = fields

    def record_item(self, **fields):
        self.items.append(fields)

    def record_reading(self, **fields):
        self.readings.append(fields)

    def attach_transcripts(self, blocks):
        """逐条待测项的转录块（stdout 尾部、traceback）：只在人读那一份。"""
        self.transcripts = [list(blocks)]

    def text_lines(self):
        lines = ["[HEADER]"]
        lines += ["%s = %s" % (key, value) for key, value in self.header]
        lines.append("[RESULT-BEGIN]")
        if self.run_row is not None:
            lines.append(format_run_row(self.run_row))
        by_item = {}
        for row in self.readings:
            by_item.setdefault(row["item"], []).append(row)
        for row in self.items:
            lines.append(format_item_row(row))
            lines.append(format_identity_row(row))
            for reading in by_item.get(row["item"], []):
                lines.append(format_reading_row(reading))
        for block in self.transcripts:
            for chunk in block:
                lines.extend(chunk)
        lines.append("[RESULT-END]")
        return lines

    def jsonl_lines(self):
        lines = [json.dumps({"kind": "header",
                             "fields": {key: value for key, value in self.header}},
                            ensure_ascii=False)]
        if self.run_row is not None:
            lines.append(json.dumps(dict(kind="run", **self.run_row), ensure_ascii=False))
        for row in self.items:
            lines.append(json.dumps(dict(kind="item", **row), ensure_ascii=False))
        for row in self.readings:
            lines.append(json.dumps(dict(kind="reading", **row), ensure_ascii=False))
        return lines


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
