#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两模型工程：产品自己存一份一模型的，再把那一段复制成第二份（同一份资产，两条实例）。

盘上没有任何一份"两模型的工程文件"：它只能由产品自己的存盘长出来。存盘走会话那条路（无窗口宿主上的
save_project，与窗口和脚本走的是同一条），第二份由这段文本手术从那一份里拼出来，拼法只此一处。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door_script  # noqa: E402

#: 第二份实例沿 x 挪开多少：两份叠在一起就分不出"这一拍动了哪一份"。
SHIFT = "2.5"
#: 复制出来的那一份必须换一个身份：工程按身份认模型，重号会被装载按名拒绝。
SECOND_IDENTITY = 2

IDENTITY = re.compile(r'"identity": (\d+)')


def fold(text, limit=800):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def model_segments(path):
    """scene.models 数组里每一个模型对象的字节切片（按花括号深度切，字符串里的括号不算）。"""
    text = read_text(path)
    marker = '"models": ['
    at = text.find(marker)
    if at < 0:
        raise AssertionError("the project file %s has no scene.models array" % path)
    out = []
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for pos in range(at + len(marker), len(text)):
        ch = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = pos
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(text[start:pos + 1])
        elif ch == "]" and depth == 0:
            break
    return out


def with_another_identity(segment, identity):
    """把一段模型的身份换成给定的数：复制出来的那一份不许与原件共享身份（装载按名拒绝重号）。

    没有身份那一段照原样回来：本函数只负责"换一个号"，"这一段有没有号"由读它的判据点名。"""
    found = IDENTITY.search(segment)
    if found is None:
        return segment
    return segment[:found.start(1)] + str(identity) + segment[found.end(1):]


def save_one_model_project(project, report, exe, model, motion, profile="none", frame_cache=False,
                           scrub="0", cwd=None):
    """产品自己存一份一模型工程 -> 那个路径（存盘的字节因此是"一模型工程"的唯一来源）。

    report / profile / frame_cache / scrub / exe / cwd 是上一个无窗口驱动留下的调用形状：这一次存盘
    走的是会话自己的门，用不上它们，留着只为调用方那一行不再变。
    """
    #   这一段 import 在函数里：宿主那一侧的模块反过来要 window_ledger 与窗口模块，
    #   放模块顶上会让"谁先被 import"决定成败。
    from control_port_support import run_code
    from windowless_host_support import PortOnAHostWithNoWindow

    os.makedirs(os.path.dirname(project) or ".", exist_ok=True)
    if os.path.isfile(project):
        os.remove(project)
    label = "two-model-project-" + re.sub(r"[^A-Za-z0-9]+", "-", os.path.basename(project))[:40]
    host = PortOnAHostWithNoWindow(label)
    try:
        if not host.port:
            raise AssertionError("the background host published no control port, so the one-model project"
                                 " this setup needs cannot be saved")
        code = door_script(model, motion) + "mmdm.invoke_operator('save_project', path=%r)['data']\n" % project
        answer = run_code(host.port, "import mmdm\n" + code)
        if answer.get("status") != "ok" or not os.path.isfile(project):
            raise AssertionError("the product would not save the one-model project this setup needs: %s"
                                 % fold(str(answer.get("message") or answer.get("result"))))
    finally:
        host.close()
    return project


def two_instances_of(project, target, shift=SHIFT, identity=SECOND_IDENTITY):
    """同一份工程里放两份同样的模型：reference 一个字不改，只沿 x 挪开、只换身份。"""
    text = read_text(project)
    segments = model_segments(project)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (project, len(segments)))
    segment = segments[0]
    shifted = segment.replace('"translation": [0, 0, 0]', '"translation": [%s, 0, 0]' % shift, 1)
    if shifted == segment:
        raise AssertionError("the copied model segment did not move: the two instances would sit on top of each"
                             " other and an arm could not tell them apart")
    renamed = with_another_identity(shifted, identity)
    if renamed == shifted:
        raise AssertionError("the copied model segment carries no identity to change: two instances sharing one"
                             " number are not two instances (the load refuses them by name)")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + renamed + text[end:])
    return target


def two_instance_project(target, exe, model, motion, sandbox, profile="none", frame_cache=False):
    """一步到位：产品存一份一模型工程，再把它那一份模型拼成第二份 -> 两模型工程的路径。

    sandbox = 这一趟自己的临时目录（存盘落在它下面：样本是证据，不是随包的资产）。
    """
    os.makedirs(sandbox, exist_ok=True)
    one = os.path.join(sandbox, "one-model.project.json")
    report = os.path.join(sandbox, "one-model.timeline.json")
    for path in (one, report, target):
        if os.path.isfile(path):
            os.remove(path)
    save_one_model_project(one, report, exe, model, motion, profile=profile, frame_cache=frame_cache,
                           cwd=ROOT)
    return two_instances_of(one, target)
