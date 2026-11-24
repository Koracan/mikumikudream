#!/usr/bin/env python3
"""给判据开会话的那扇门：空工程、追加一份模型、挂一段运动。模块只按判据读的名字交出调用序列。"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TOOLS = os.path.join(_ROOT, "tools")
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from tools.session.door import door, door_lines as door_script, wait_for_the_export  # noqa: E402,F401


def call(the_operator, **params):
    """One operator call written as the argument list a script line takes: the name, then its parameters."""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def door_calls(model, motion=None):
    return [", ".join(["%r" % name] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])
            for name, params in door(model, motion)]
