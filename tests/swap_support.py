#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换人那条路的驱动：把一串算子交给脚本那一面跑，按 tag 把每条答案印成机读行。

一次换人 = 一条 open_project / new_project 调用。这里只负责开一台没有界面层的宿主、按计划跑、
把每条答案的 data 与那几行 log 原样交回来；怎么判由各条判据自己说。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("swap-support")

DRIVER = '''import json
import sys

import mmdm

with open(sys.argv[1], encoding="utf-8") as handle:
    plan = json.load(handle)

for step in plan:
    name = step["call"]
    params = dict(step.get("params") or {})
    tag = step.get("say")
    try:
        answer = mmdm.invoke_operator(name, **params)
        said = {"ok": bool(answer.get("ok")), "data": answer.get("data"), "log": list(answer.get("log") or [])}
    except BaseException as exc:
        said = {"ok": False,
                "exit_code": getattr(exc, "exit_code", None),
                "log": list((getattr(exc, "result", None) or {}).get("log") or []),
                "text": str(exc)}
    if tag:
        sys.stdout.write(json.dumps({"tag": tag, "payload": said}, sort_keys=True) + chr(10))
        sys.stdout.flush()
'''


def driver_path():
    """这一段脚本按进程一份：两档里同时跑的模块各自写自己那一份，谁也不改别人手里的那一份。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "swap_driver-%d.py" % os.getpid())
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(DRIVER)
    return path


def run_plan(mmdm, plan, name="plan.json"):
    """按这一份计划跑一趟；答回来的那一份里，每个 say 的 tag 指向它那条答案。"""
    os.makedirs(TMP, exist_ok=True)
    plan_path = os.path.join(TMP, name)
    with open(plan_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(plan, handle, ensure_ascii=False)
    proc = subprocess.run([mmdm, "python", driver_path(), "--", plan_path], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    said = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            seen = json.loads(line)
        except ValueError:
            continue
        if isinstance(seen, dict) and "tag" in seen:
            said[seen["tag"]] = seen["payload"]
    return proc, said


def fold(text, limit=700):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def ran(said, tag):
    answer = said.get(tag)
    if answer is None:
        raise AssertionError("the run never answered %r: the driver printed no line for it" % tag)
    if not answer.get("ok"):
        raise AssertionError("%r did not run: %s" % (tag, fold("\n".join(answer.get("log") or []) or answer.get("text"))))
    return answer
