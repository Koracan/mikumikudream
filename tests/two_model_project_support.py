#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两模型工程：产品自己存一份一模型的，再把那一段复制成第二份（同一份资产，两条实例）。

盘上没有任何一份"两模型的工程文件"：它只能由产品自己的存盘长出来。仓库里这条拼法被抄过好几遍
（tests/test_261 / test_268 / test_272 / test_280 / test_287 / test_288 各有一份），这一份是新的那一份：
benchmarks/two_models_one_move.py 用它。那几份私有的还没有统一过来（各自的 flag 与目标名不同，见
.scratch/preview-incremental/issues/02-a-two-model-bench-item.md 的 Report）。

"哪一段是模型对象"这件事不在这里：tests/test_248_a_multi_model_project_survives_the_round_trip.py 的
model_segments / with_another_identity 是唯一实现，这里只把它们的调用顺序写一遍。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402 —— 模型那一段的唯一读者
    model_segments, with_another_identity)

#: 第二份实例沿 x 挪开多少：两份叠在一起就分不出"这一拍动了哪一份"。
SHIFT = "2.5"
#: 复制出来的那一份必须换一个身份：工程按身份认模型，重号会被装载按名拒绝。
SECOND_IDENTITY = 2


def fold(text, limit=800):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def save_one_model_project(project, report, exe, model, motion, profile="none", frame_cache=False,
                           scrub="0", cwd=None):
    """产品自己存一份一模型工程 -> 那个路径（存盘的字节因此是"一模型工程"的唯一来源）。"""
    argv = [exe, "timeline_dump", "--model", model, "--motion", motion, "--profile", profile,
            "--scrub", scrub, "--output", report, "--project-save", project]
    if not frame_cache:
        argv.append("--no-frame-cache")
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=cwd or ROOT)
    if proc.returncode != 0 or not os.path.isfile(project):
        raise AssertionError("the product would not save the one-model project this setup needs (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return project


def two_instances_of(project, target, shift=SHIFT, identity=SECOND_IDENTITY):
    """同一份工程里放两份同样的模型：reference 一个字不改，只沿 x 挪开、只换身份。"""
    with open(project, encoding="utf-8") as handle:
        text = handle.read()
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

    sandbox = 这一趟自己的临时目录（存盘与报告都落在它下面：样本是证据，不是随包的资产）。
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
