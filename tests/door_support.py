#!/usr/bin/env python3
"""The door a criterion opens its session through: an empty project, one model appended, a motion on it.

Opening a session and putting a model in it are three operator calls: open an empty project, append one
model to the pool, and (when the criterion needs one) land a motion on the model the session now stands
on. Each of those calls is its own fact elsewhere; this module only writes the three of them down once,
in the order the door means, so that a criterion writes one line and names no call of its own.
"""


def door(model, motion=None):
    """The calls this door makes, in order: one (name, params) pair per call."""
    calls = [("new_project", {}), ("import_model", {"path": model})]
    if motion is not None:
        calls.append(("open_motion", {"path": motion}))
    return calls


def door_script(model, motion=None):
    """The same door as script text: one call per line, every line ending in a newline."""
    return "".join("mmdm.invoke_operator(%r%s)\n" % (name, _params(params))
                   for name, params in door(model, motion))


def _params(params):
    return "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
