#!/usr/bin/env python3
"""The door a criterion opens its session through: an empty project, one model appended, a motion on it.

The order of those three calls lives in tools/door.py; this module only hands it to a criterion under the
name a criterion reads (door / door_script), so a criterion writes one line and names no call of its own.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TOOLS = os.path.join(_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

from door import door, door_lines as door_script  # noqa: E402,F401
