#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每条会话命令的耗时与相位分布：一份可复跑的基准（取证工具，不是判据）。

这里跑的是**真资产**与一份与那次试用**同形状**的 268 条命令脚本（同帧、同骨、同算式）。它做四件事：

1. 把那份脚本写到 --out（--script-name 决定文件名，--script-path 指向一份已经在那儿的），
   --script-only 只做这一步就退：不起窗口、不出读数 —— 验收就是这样把新 API 那一份留在真资产旁边、
   与那次试用那份并存的；
2. **一条会话命令一条控制端口请求**地跑完，每条命令前后各读一次那条按需的相位读数（op=phases），
   记下 duration_ms / queue.waited_ms 与两次读的差；
3. 把全部读数写成一份 JSON，并按 kind 打一张汇总表（条数 / 和 / 均值 / 最大，以及每一相的毫秒和）；
4. --once：整个脚本作为**一条** run_script 请求跑一遍（那次试用与验收的那个形状），量它的总墙钟，
   请求前后各读一次相位累计，答案里那一份 state 说明这 268 条真的跑完了。

为什么读数只取自这条缝：duration_ms 是**产品自己**在窗口线程上记的那一段，queue.waited_ms 是端口
线程记的等的那一段，而相位累计是产品在旁边自己数的 —— 三者都出自**一次真跑**，这里一个都不自己算。

相位读数的口径是**两次读的差**（本仓既有的成对读数形状）：读数只按**名字**取，不按位置；所以这里
不假设那八个相位的顺序，也不假设一共只有八个键 —— 它按名字相减，名字不认识的照原样报出来。

它**不进测试**：tests/ 里没有任何一条用例调它，它也不住在 tests/ 下。跑在验收与开发时。

机器前提：数字都在**醒着的机器**上量；同一份 JSON 里记着跑它的这台机器（平台 / 核数），换机器
读到的差异首先应当读成前提差异。
"""
import argparse
import glob
import json
import math
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import dsh_root        # noqa: E402 —— .dsh/<子路径> 寻址的唯一实现
import hashing         # noqa: E402 —— 文件 sha256 的唯一实现
import verify_qt       # noqa: E402 —— Qt 安装根寻址的唯一实现

#: 那份脚本在 --out 里的名字（与那次试用里那份文件同名，形状也是它的形状）。
SCRIPT_NAME = "complex_edits.py"
#: 读数写成的 JSON 的名字。
READINGS_NAME = "per-command-baseline.json"
#: --once 那一跑读数写成的 JSON 的名字（与逐条那一份分开，两次跑互不覆盖）。
ONCE_READINGS_NAME = "one-request-baseline.json"
#: 一个请求最多等多久（真资产上单条命令可以是秒级）。
DEFAULT_TIMEOUT_S = 1800.0
#: 相位读数里那两格的名字（产品那边两条读数都报，这里一条不自己造）。
CALLS_KEY = "calls"
MS_KEY = "ms"


# ============================ 那份 268 条命令的脚本 ============================


def plan_complex():
    """那次试用那 268 条命令，按顺序（同帧、同骨、同算式）。

    返回 [{"code", "frame", "kind"}]：code 是交给会话的那一行调用，frame 是这一条命令站在的帧
    （None = 它不切帧），kind 是分相汇总用来分组的那个稳定名。
    """
    cmds = []

    def add(code, frame, kind):
        cmds.append({"code": code, "frame": frame, "kind": kind})

    def sel(i):
        add("mmdm.invoke_operator('select_bone', index=%d)['data']" % i, None, "select_bone")

    def fr(f):
        add("mmdm.invoke_operator('set_frame', frame=%d)['data']" % f, f, "set_frame")

    def ed(c, v):
        add("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (c, float(v)), None, "edit_pose")

    def key(f):
        add("mmdm.invoke_operator('keypose', bone=None, frame=%d)['data']" % f, f, "keypose")

    sel(2)
    for frame in range(0, 61, 10):
        fr(frame)
        ed("py", 5.0 * math.sin(frame * 0.2))
        ed("rz", 0.1 * math.sin(frame * 0.15))
        key(frame)
    sel(1)
    for frame in range(0, 81, 20):
        fr(frame)
        ed("py", 15.0 * abs(math.sin(frame * 0.1)))
        key(frame)
    sel(0)
    for frame in range(0, 101, 20):
        fr(frame)
        ed("px", 10.0 * math.cos(frame * 0.06))
        ed("py", 10.0 * math.sin(frame * 0.06))
        key(frame)
    fr(300)
    sel(0)
    ed("rx", 0.3)
    key(300)
    sel(1)
    ed("py", 20.0)
    key(300)
    sel(2)
    ed("rz", 0.5)
    key(300)
    sel(2)
    for frame in range(400, 501, 20):
        fr(frame)
        t = (frame - 400) * 0.05
        ed("px", 8.0 * math.cos(t))
        ed("py", 8.0 * math.sin(t))
        ed("pz", frame * 0.01)
        key(frame)
    for bone in range(6):
        sel(bone)
        for frame in range(600, 701, 20):
            fr(frame)
            ed("py", 3.0 * math.sin((frame - 600) * 0.1 + bone * 0.5))
            key(frame)
    sel(0)
    for frame in range(800, 901, 20):
        fr(frame)
        t = (frame - 800) * 0.08
        ed("rx", 0.5 * math.sin(t))
        ed("ry", 0.3 * math.cos(t * 1.3))
        ed("rz", 0.2 * math.sin(t * 0.7))
        key(frame)
    fr(1000)
    sel(0)
    ed("rx", 0.8)
    ed("rz", 0.4)
    key(1000)
    sel(1)
    ed("py", 30.0)
    ed("pz", 10.0)
    key(1000)
    sel(2)
    ed("rz", 1.0)
    key(1000)
    return cmds


def script_text(cmds):
    """同一份计划写成一份可直接交给会话的 Python 脚本（与那次试用那份同一个骨架）。"""
    lines = ["import math", "import json", "import mmdm", "",
             'print("=== Complex Multi-Bone Edit Script (equivalent shape) ===")',
             "state = mmdm.invoke_operator('state')['data']",
             "print('Model: %s, Bones: %s' % (state['model_name'], state['bones']))"]
    lines += [item["code"] for item in cmds]
    lines += ["state = mmdm.invoke_operator('state')['data']",
              "print('Undo depth: %s' % state['undo_depth'])",
              "print('Commands executed: %s' % state['commands'])",
              'print("All edits completed!")']
    return "\n".join(lines) + "\n"


# ============================ 控制端口那条缝 ============================


def qt_bin_dir():
    """把 Qt 的 bin 目录找出来（没有就返回 None，由调用方的 PATH 自己负责）。

    优先读显式覆盖 $MMDM_QT_ROOT（那是权威），否则问 Qt 的定位器。窗口程序自己找不到 Qt6 的
    DLL 时**一个字都不打印**就退出（rc=127），所以这一步不能猜。
    """
    explicit = os.environ.get("MMDM_QT_ROOT")
    roots = []
    if explicit:
        roots.append(explicit)
    auto, _label = verify_qt.qt_root_auto()
    if auto:
        roots.append(auto)
    for root in roots:
        candidate = os.path.join(root, "bin")
        if os.path.isfile(os.path.join(candidate, "Qt6Core.dll")):
            return candidate
    return None


def default_asset(sub, name):
    parts = sub + (name,)
    found = dsh_root.dsh_root(parts, exists=os.path.isfile)
    return found or ""


def exchange(port, payload, read_timeout):
    """一条连接一条请求一条响应：请求以 NUL 结尾，**不半关**（响应也以 NUL 结尾）。"""
    sock = socket.create_connection(("127.0.0.1", port), timeout=read_timeout)
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return b"".join(chunks)


class Port(object):
    """起一个窗口、在它自己那个数据根上说话。注入一律清掉：这份读数不许继承本机的开关。"""

    INJECTIONS = ("MMDM_CONTROL_PORT_MODAL", "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_UI_LANG",
                  "MMDM_UI_LANG_CLICKS", "MMDM_FILE_DIALOG_ANSWERS", "MMDM_DATA_MODE",
                  "MMDM_SESSION_STATE_JSON")

    def __init__(self, gui, data_dir, timeout=DEFAULT_TIMEOUT_S, wait_s=120.0):
        self.gui = gui
        self.data = data_dir
        self.timeout = timeout
        shutil.rmtree(self.data, ignore_errors=True)
        os.makedirs(self.data, exist_ok=True)
        env = dict(os.environ)
        for name in self.INJECTIONS:
            env.pop(name, None)
        env.pop("MMDM_DATA_DIR", None)
        qt_bin = qt_bin_dir()
        if qt_bin:
            env["PATH"] = qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = self.data
        self.lines = []
        self.proc = subprocess.Popen([gui, "--port", "0"], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=REPO_ROOT, env=env, text=True,
                                     encoding="utf-8", errors="replace", bufsize=1)
        threading.Thread(target=self._pump, daemon=True).start()
        self.port = None
        published = os.path.join(self.data, "config", "control-port.json")
        deadline = time.time() + wait_s
        while time.time() < deadline:
            if os.path.isfile(published):
                try:
                    with open(published, encoding="utf-8") as handle:
                        self.port = int(json.load(handle)["port"])
                    break
                except (ValueError, KeyError, OSError):
                    pass
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        if self.port is None:
            raise SystemExit("the window never reported a port (it exited with %r); its first lines:\n%s"
                             % (self.proc.poll(), "\n".join(self.lines[:20])))

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\n"))

    def ask(self, request):
        began = time.time()
        body = exchange(self.port, json.dumps(request).encode("utf-8"), self.timeout)
        wall_ms = (time.time() - began) * 1000.0
        try:
            document = json.loads(body.rstrip(b"\x00").decode("utf-8"))
        except ValueError as exc:
            document = {"parse_error": str(exc),
                        "raw_head": body[:300].decode("utf-8", "replace")}
        document["_wall_ms"] = round(wall_ms, 1)
        return document

    def run(self, code):
        return self.ask({"op": "run_script", "script": "import mmdm\n" + code})

    def phases(self):
        """那一条按需的只读请求：八相各被跑过几次、一共多少毫秒（累计值）。"""
        answer = self.ask({"op": "phases"})
        block = answer.get("phases")
        return block if isinstance(block, dict) else {}

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        return self.lines


def phase_delta(before, after):
    """两次累计读数之差：按**名字**相减，不假设顺序，也不假设只有八个键。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        calls = int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)
        ms = float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0)
        delta[name] = {CALLS_KEY: calls, MS_KEY: round(ms, 6)}
    return delta


def phase_sums(rows):
    """一组命令的相位和（毫秒）：先把每条命令的差加起来，再按名字合。"""
    sums = {}
    for row in rows:
        for name, reading in (row.get("phases") or {}).items():
            sums[name] = sums.get(name, 0.0) + float(reading.get(MS_KEY) or 0.0)
    return {name: round(value, 3) for name, value in sorted(sums.items())}


# ============================ 汇总 ============================


def by_kind(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row["kind"], []).append(row)
    summary = {}
    for kind, group in sorted(groups.items()):
        durations = [int(row.get("duration_ms") or 0) for row in group]
        summary[kind] = {
            "count": len(group),
            "sum_duration_ms": sum(durations),
            "mean_duration_ms": round(sum(durations) / float(len(durations)), 3),
            "max_duration_ms": max(durations),
            "sum_waited_ms": sum(int(row.get("waited_ms") or 0) for row in group),
            "phase_sums_ms": phase_sums(group),
        }
    return summary


def print_summary(rows, summary, phase_totals):
    print("[BASELINE] %d commands" % len(rows))
    header = "%-12s %5s %11s %10s %9s %11s" % ("kind", "count", "sum_ms", "mean_ms", "max_ms", "waited_ms")
    print(header)
    print("-" * len(header))
    for kind, entry in summary.items():
        print("%-12s %5d %11d %10.2f %9d %11d"
              % (kind, entry["count"], entry["sum_duration_ms"], entry["mean_duration_ms"],
                 entry["max_duration_ms"], entry["sum_waited_ms"]))
    print("-" * len(header))
    print("%-12s %5d %11d" % ("ALL", len(rows), sum(int(r.get("duration_ms") or 0) for r in rows)))
    print("[BASELINE] phase sums over those commands (ms):")
    for name, value in sorted(phase_totals.items()):
        print("    %-24s %12.3f" % (name, value))


def premise_text():
    """机器前提（两种模式写进 JSON 的同一句）：数字随机器与负载移动，读的是两次跑之间的差。"""
    return ("measured on an awake machine: %s, %s, %d cpus (numbers move with the machine and with load -"
            " read a difference across two runs, not an absolute)"
            % (platform.platform(), platform.machine(), os.cpu_count() or 0))


def script_facts(path):
    """那份脚本的两个事实（票面要记的两格）：sha256 与行数。"""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    return hashing.sha256_file(path), len(text.splitlines())


# ============================ main ============================


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="write the 268-command script and run it against the real fixtures: one control-port"
                    " request per session command (each command's duration_ms and phase delta), or the whole"
                    " script as ONE run_script request (--once), or just the script file (--script-only)")
    parser.add_argument("--gui", default=os.path.join(REPO_ROOT, "build", "mmdm_gui.exe"),
                        help="the window binary to drive (default: build/mmdm_gui.exe)")
    parser.add_argument("--model", default=None,
                        help="the PMX to open (default: the locator's .dsh/tda/miku.pmx)")
    parser.add_argument("--motion", default=None,
                        help="the VMD to open (default: the locator's .dsh/lamb/lamb-long.vmd)")
    parser.add_argument("--out", required=True, help="the directory the script and the readings land in")
    parser.add_argument("--script-name", default=SCRIPT_NAME,
                        help="the file name the script lands under inside --out (default: %s; a name of its own"
                             " lets a new-API copy sit beside the trial's original without overwriting it)" % SCRIPT_NAME)
    parser.add_argument("--script-path", default=None,
                        help="an existing script file to use instead of writing one into --out (the run then reads"
                             " exactly that file, so the readings name the artifact they came from)")
    parser.add_argument("--script-only", action="store_true",
                        help="write the script and stop: no window, no readings (how the acceptance run leaves the"
                             " script beside the real assets)")
    parser.add_argument("--once", action="store_true",
                        help="run the whole script as ONE run_script request (the trial's shape) instead of one"
                             " request per session command")
    parser.add_argument("--from", dest="first", type=int, default=0,
                        help="start at this command index (default 0; the script file always holds all of them)")
    parser.add_argument("--to", dest="last", type=int, default=None,
                        help="stop before this command index (default: the end)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S,
                        help="how long one request may take (default %d s)" % int(DEFAULT_TIMEOUT_S))
    return parser.parse_args(argv)


def run_once(args, cmds, script_path, script_sha256, script_lines, model, motion):
    """整个脚本作为**一条** run_script 请求跑一遍（那次试用与验收的形状），量它的总墙钟。

    读数只有四个来源，一个都不自己造：这一次请求的墙钟（这里量的）、答案自己的 duration_ms /
    queue.waited_ms、答案里那一份 state（commands / undo_depth 说明这 268 条真的跑完了）、以及那条按需的
    phases 读数（请求前后各读一次，差就是这一跑的分相分布）。

    老二进制上没有 phases 那条 op：它的拒绝照原样记进 JSON（读不到就说读不到，不拿 0 冒充）。
    """
    out = os.path.abspath(args.out)
    started = time.time()
    document = {
        "tool": "per-command-baseline",
        "mode": "once",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "premise": premise_text(),
        "gui": os.path.abspath(args.gui),
        "model": os.path.abspath(model),
        "motion": os.path.abspath(motion),
        "script": script_path,
        "script_sha256": script_sha256,
        "script_lines": script_lines,
        "plan_commands": len(cmds),
        "setup": [],
        "phases_before": {},
        "phases_after": {},
        "phases_delta": {},
        "phases_before_answer": {},
        "answer": {},
    }
    port = None
    try:
        port = Port(args.gui, os.path.join(out, "data"), timeout=args.timeout)
        document["window_lines_at_start"] = port.lines[-3:]
        for code, kind in (("mmdm.invoke_operator('open_model', path=%r)['data']" % model, "open_model"),
                           ("mmdm.invoke_operator('open_motion', path=%r)['data']" % motion, "open_motion")):
            answer = port.run(code)
            document["setup"].append({"kind": kind, "code": code,
                                      "duration_ms": answer.get("duration_ms"),
                                      "waited_ms": (answer.get("queue") or {}).get("waited_ms"),
                                      "ok": answer.get("ok"), "refused": answer.get("refused"),
                                      "text": (answer.get("text") or "")[:400]})
            if not answer.get("ok"):
                raise SystemExit("%s failed: %s" % (kind, json.dumps(answer)[:1200]))

        before_answer = port.ask({"op": "phases"})
        before = before_answer.get("phases")
        before = before if isinstance(before, dict) else {}
        document["phases_before"] = before
        document["phases_before_answer"] = {
            "ok": before_answer.get("ok"),
            "refused": before_answer.get("refused"),
            "refusal": before_answer.get("refusal") or before_answer.get("problem") or "",
        }

        began = time.time()
        answer = port.ask({"op": "run_script", "script_path": script_path})
        wall_s = time.time() - began
        after = port.phases()
        document["phases_after"] = after
        document["phases_delta"] = phase_delta(before, after)
        document["answer"] = {
            "ok": answer.get("ok"),
            "refused": answer.get("refused"),
            "exit_code": answer.get("exit_code"),
            "duration_ms": answer.get("duration_ms"),
            "waited_ms": (answer.get("queue") or {}).get("waited_ms"),
            "wall_s": round(wall_s, 3),
            "state": answer.get("state"),
            "text": answer.get("text") or "",
            "traceback": answer.get("traceback") or "",
            "refusal": answer.get("refusal") or "",
        }
        if not answer.get("ok"):
            document["answer"]["problem"] = json.dumps(answer)[:2000]
    finally:
        if port is not None:
            document["window_lines_at_end"] = port.close()[-5:]

    document["elapsed_s"] = round(time.time() - started, 1)
    readings_path = os.path.join(out, ONCE_READINGS_NAME)
    with open(readings_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=1)
        handle.write("\n")

    answer = document["answer"]
    state = answer.get("state") if isinstance(answer.get("state"), dict) else {}
    #   原始秒数先打，别的话都在它后面。
    print("[BASELINE] one request: wall_s %.3f" % (answer.get("wall_s") or 0.0))
    print("[BASELINE] duration_ms %s  queue.waited_ms %s  ok %s  exit_code %s"
          % (answer.get("duration_ms"), answer.get("waited_ms"), answer.get("ok"), answer.get("exit_code")))
    print("[BASELINE] state.commands %s  state.undo_depth %s"
          % (state.get("commands"), state.get("undo_depth")))
    print("[BASELINE] phases before the request: %s"
          % ("read" if document["phases_before"] else
             "the op answered with no block (%s)" % (document["phases_before_answer"].get("refusal") or "no refusal")))
    for name, reading in sorted(document["phases_delta"].items()):
        print("[BASELINE]   %-24s calls=%-6d ms=%.3f" % (name, reading[CALLS_KEY], reading[MS_KEY]))
    if answer.get("traceback"):
        print("[BASELINE] traceback %s" % answer["traceback"].strip().replace("\n", " | ")[:400])
    print("[BASELINE] script      %s" % script_path)
    print("[BASELINE] readings    %s" % readings_path)
    print("[BASELINE] premise     %s" % document["premise"])
    print("[BASELINE] elapsed_s   %.1f" % document["elapsed_s"])
    return 0 if answer.get("ok") else 1


def main(argv=None):
    args = parse_args(argv)

    cmds = plan_complex()
    first = max(0, args.first)
    last = len(cmds) if args.last is None else min(len(cmds), args.last)
    if first > last:
        raise SystemExit("--from %d is past --to %d (the plan holds %d commands)" % (first, last, len(cmds)))

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    if args.script_path:
        script_path = os.path.abspath(args.script_path)
        if not os.path.isfile(script_path):
            raise SystemExit("--script-path does not name a file that exists (%r)" % script_path)
        wrote_script = False
    else:
        script_path = os.path.join(out, args.script_name)
        with open(script_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(script_text(cmds))
        wrote_script = True
    script_sha256, script_lines = script_facts(script_path)

    if args.script_only:
        #   只写脚本：不起窗口、不出读数 —— 验收把这份脚本留在真资产旁边，与那次试用那份并存。
        print("[BASELINE] script      %s" % script_path)
        print("[BASELINE] script_sha256 %s" % script_sha256)
        print("[BASELINE] script_lines %d" % script_lines)
        print("[BASELINE] commands    %d" % len(cmds))
        print("[BASELINE] wrote       %s" % ("yes" if wrote_script else "no (--script-path)"))
        return 0

    model = args.model or default_asset(("tda",), "miku.pmx")
    motion = args.motion or default_asset(("lamb",), "lamb-long.vmd")
    if not os.path.isfile(args.gui):
        raise SystemExit("there is no window binary at '%s' (build it first: mise run build)" % args.gui)
    for label, path in (("--model", model), ("--motion", motion)):
        if not path or not os.path.isfile(path):
            raise SystemExit("%s does not name a file that exists (%r); pass it explicitly" % (label, path))

    if args.once:
        return run_once(args, cmds, script_path, script_sha256, script_lines, model, motion)

    readings_path = os.path.join(out, READINGS_NAME)

    started = time.time()
    started_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started))
    document = {
        "tool": "per-command-baseline",
        "mode": "per-command",
        "started_utc": started_utc,
        "premise": premise_text(),
        "gui": os.path.abspath(args.gui),
        "model": os.path.abspath(model),
        "motion": os.path.abspath(motion),
        "script": script_path,
        "script_sha256": script_sha256,
        "script_lines": script_lines,
        "plan_commands": len(cmds),
        "ran_from": first,
        "ran_to": last,
        "commands": [],
        "setup": [],
    }

    port = None
    try:
        port = Port(args.gui, os.path.join(out, "data"), timeout=args.timeout)
        document["window_lines_at_start"] = port.lines[-3:]
        for code, kind in (("mmdm.invoke_operator('open_model', path=%r)['data']" % model, "open_model"),
                           ("mmdm.invoke_operator('open_motion', path=%r)['data']" % motion, "open_motion")):
            answer = port.run(code)
            document["setup"].append({"kind": kind, "code": code,
                                      "duration_ms": answer.get("duration_ms"),
                                      "waited_ms": (answer.get("queue") or {}).get("waited_ms"),
                                      "ok": answer.get("ok"), "refused": answer.get("refused"),
                                      "text": (answer.get("text") or "")[:400]})
            if not answer.get("ok"):
                raise SystemExit("%s failed: %s" % (kind, json.dumps(answer)[:1200]))

        for index in range(first, last):
            item = cmds[index]
            before = port.phases()
            answer = port.run(item["code"])
            after = port.phases()
            row = {
                "index": index,
                "kind": item["kind"],
                "frame": item["frame"],
                "code": item["code"],
                "duration_ms": answer.get("duration_ms"),
                "waited_ms": (answer.get("queue") or {}).get("waited_ms"),
                "wall_ms": answer.get("_wall_ms"),
                "ok": answer.get("ok"),
                "refused": answer.get("refused"),
                "phases": phase_delta(before, after),
            }
            document["commands"].append(row)
            if not answer.get("ok") or answer.get("parse_error"):
                row["problem"] = json.dumps(answer)[:800]
            if (index - first) % 20 == 0:
                print("[BASELINE] %d/%d %s duration_ms=%s" % (index, last, item["kind"],
                                                              row["duration_ms"]), file=sys.stderr)
    finally:
        if port is not None:
            document["window_lines_at_end"] = port.close()[-5:]

    rows = document["commands"]
    summary = by_kind(rows)
    totals = phase_sums(rows)
    document["elapsed_s"] = round(time.time() - started, 1)
    document["sum_duration_ms"] = sum(int(row.get("duration_ms") or 0) for row in rows)
    document["sum_waited_ms"] = sum(int(row.get("waited_ms") or 0) for row in rows)
    document["phase_sums_ms"] = totals
    document["by_kind"] = summary
    document["failed_commands"] = [row["index"] for row in rows if not row.get("ok")]
    with open(readings_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=1)
        handle.write("\n")
    print_summary(rows, summary, totals)
    print("[BASELINE] script      %s" % script_path)
    print("[BASELINE] readings    %s" % readings_path)
    print("[BASELINE] premise     %s" % document["premise"])
    print("[BASELINE] elapsed_s   %.1f" % document["elapsed_s"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
