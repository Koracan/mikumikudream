#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两次调用拼出来的开场：开空工程 -> 追加一份模型 -> （要动作时）在它身上装动作。

benchmark 与便携包验收都从这里取那串调用：顺序只写这一处，算子本身仍由产品那份算子表说。
"""


def door(model, motion=None):
    calls = [("new_project", {}), ("import_model", {"path": model})]
    if motion is not None:
        calls.append(("open_motion", {"path": motion}))
    return calls


def door_codes(model, motion=None):
    return [(name, "mmdm.invoke_operator(%r%s)['data']" % (name, _params(params)))
            for name, params in door(model, motion)]


def door_script(model, motion=None):
    return "".join(code + "\n" for _name, code in door_codes(model, motion))


def _params(params):
    return "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
