#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""开场那串调用只写这一处：开空工程、追加模型、点名它、可选装动作。

benchmark、包验收与判据都从这里取；door 给 (名字, 参数) 对，door_code 给一条调用，door_lines 给整串。
会话没有"刚加进来就是当前模型"这一格，所以装动作前必须先点名模型。
"""


def door(model, motion=None):
    calls = [("new_project", {}), ("add_model", {"path": model}), ("select_row", {"row": "model:0"})]
    if motion is not None:
        calls.append(("open_motion", {"path": motion}))
    return calls


def door_code(name, params):
    return "mmdm.ops.%s(%s)" % (name, _args(params))


def door_lines(model, motion=None):
    return "".join(door_code(name, params) + "\n" for name, params in door(model, motion))


def wait_for_the_export():
    """等待导出完成的那行脚本：按读数判完成，不按固定时长等。"""
    return "while not mmdm.ops.export_progress().get('finished'): pass\n"


def _args(params):
    return ", ".join("%s=%r" % (key, value) for key, value in sorted(params.items()))
