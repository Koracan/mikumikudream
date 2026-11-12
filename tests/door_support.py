#!/usr/bin/env python3
"""The door a criterion opens its session through: an empty project, one model appended, a motion on it.

The order of those three calls lives in tools/door.py; this module only hands it to a criterion under the
name a criterion reads (door / door_script / door_calls), so a criterion writes one line and names no call
of its own.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TOOLS = os.path.join(_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

from door import door, door_lines as door_script, wait_for_the_export  # noqa: E402,F401


def call(the_operator, **params):
    """One operator call written as the argument list a script line takes: the name, then its parameters."""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def door_calls(model, motion=None):
    """The same order written as the argument list of one mmdm.invoke_operator call per line.

    That argument list is the shape the window probe's scripts take (operator name, then its parameters
    by name), so a criterion reads the same order here as it writes into a --script file.
    """
    return [", ".join(["%r" % name] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])
            for name, params in door(model, motion)]
