#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两次调用拼出来的开场：开空工程 -> 追加一份模型 -> 点名它 -> （要动作时）在它身上装动作。

benchmark、便携包验收与判据都从这里取那串调用：顺序只写这一处，算子本身仍由产品那份算子表说。
两种写法都从这里出：door_codes 那一族给回（名字, 一行调用）的成对清单（benchmark 记下的命令行是这一种），
door_lines 那一族只写调用（判据脚本用的是这一种）。

为什么中间那一句点名模型：一份会话没有"刚加进来就是当前模型"这一格。当前模型是选择站着的那一个，
想让它站上就得点名它。所以"装动作"必须先说"装在哪一份模型上"——这句话就是那一格，不是第三处状态。
"""


def door(model, motion=None):
    calls = [("new_project", {}), ("add_model", {"path": model}), ("select_row", {"row": "model:0"})]
    if motion is not None:
        calls.append(("open_motion", {"path": motion}))
    return calls


def door_codes(model, motion=None):
    return [(name, "mmdm.invoke_operator(%r%s)" % (name, _params(params))) for name, params in door(model, motion)]


def door_script(model, motion=None):
    return "".join(code + "\n" for _name, code in door_codes(model, motion))


def door_lines(model, motion=None):
    return "".join("mmdm.invoke_operator(%r%s)\n" % (name, _params(params)) for name, params in door(model, motion))


def wait_for_the_export():
    """The line a script writes after it starts an export: the product lands when the reading says finished,
    which is a decidable event and not a duration."""
    return "while not mmdm.invoke_operator('export_progress')['data'].get('finished'): pass\n"


def _params(params):
    return "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
