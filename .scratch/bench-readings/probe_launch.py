#!/usr/bin/env python3
# Scratch probe (not a judgment): how long is "spawn -> the control port answers"
# for one mmdm_gui window, and how much does load inflate it?
# It uses the SAME harness that 49 of the 50 window blocks use: tests/test_92_control_port.py::Port,
# whose __init__ blocks until the port line appears (that is the "ready" moment).
import json
import os
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_92_control_port import Port   # noqa: E402

def one(label):
    began = time.perf_counter()
    port = Port(label=label)
    ready = time.perf_counter() - began
    ok = port.port is not None
    began = time.perf_counter()
    port.close()
    stopped = time.perf_counter() - began
    return {"ready_s": round(ready, 3), "stop_s": round(stopped, 3), "up": ok}

def busy(n):
    return [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(n)]

def main():
    out = {"cpu_count": os.cpu_count(), "quiet": [], "loaded": []}
    for i in range(4):
        out["quiet"].append(one("probe-quiet-%d" % i))
    load = busy(11)
    try:
        for i in range(4):
            out["loaded"].append(one("probe-load-%d" % i))
    finally:
        for p in load:
            p.kill()
    for key in ("quiet", "loaded"):
        out[key + "_median_ready"] = round(statistics.median(r["ready_s"] for r in out[key]), 3)
        out[key + "_median_stop"] = round(statistics.median(r["stop_s"] for r in out[key]), 3)
    print(json.dumps(out, indent=1))

main()
