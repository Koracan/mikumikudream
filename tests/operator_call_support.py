#!/usr/bin/env python3
"""How a criterion runs one operator and what the answer holds.

The one place in this tree that knows the answer's shape: an answered call is {ok, data, error}, and a
refused one is {ok, data, error, text, exit_code, raised}, with the operator's own sentence. A criterion
reads the answer through call() in its own process, or hands the same call to a script the product runs
through prelude(). observe() records the calls a row or a plugin makes and returns the plain entry, so
what the criterion itself reads is not in the recording.
"""
import os

#: This file's own directory: the one path a prelude has to add, because the product's python starts with
#: the tree root as its cwd and tests/ is not on its sys.path.
TESTS = os.path.dirname(os.path.abspath(__file__))


def prelude():
    return ("import sys\n"
            "sys.path.insert(0, %r)\n"
            "import operator_call_support\n"
            "from operator_call_support import call\n" % TESTS)


def call(op, **params):
    import mmdm
    try:
        answer = mmdm.invoke_operator(op, **params)
    except BaseException as exc:
        held = getattr(exc, "result", None)
        sentence = (held or {}).get("error") if isinstance(held, dict) else None
        return {"ok": False, "data": None, "error": sentence or str(exc), "text": str(exc)[:400],
                "exit_code": getattr(exc, "exit_code", None), "raised": type(exc).__name__}
    return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}


def observe(sink):
    """Hand every call this process runs to sink as {name, params, data}; return the unwatched entry."""
    import mmdm
    inner = mmdm.invoke_operator

    def watched(name, **params):
        answer = inner(name, **params)
        sink({"name": name, "params": params, "data": answer.get("data")})
        return answer

    mmdm.invoke_operator = watched
    return inner
