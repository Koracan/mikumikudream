#!/usr/bin/env python3
"""How a criterion runs one operator and what the answer holds.

The one place in this tree that knows the shape a criterion reads. An operator is a function under mmdm.ops: a call
that answered hands back its data, a call whose name or parameters the language refused raises TypeError,
AttributeError or KeyError, and a call the operator judged no raises mmdm.OperatorError. call() takes the name as a
string and answers the three-key reading the criteria were written against, so a criterion that names its operator in
code and one that names it in a variable read one shape. observe() records the calls a script makes and hands back the
entry that runs the operators as they were, so what the criterion itself calls is not in the recording.
"""
import os
#  The operators are Python functions; the one callable in the module that is not one is the plumbing they all make.
import inspect

#: This file's own directory: the one path a prelude has to add, because the product's python starts with
#: the tree root as its cwd and tests/ is not on its sys.path.
TESTS = os.path.dirname(os.path.abspath(__file__))

#: The readout of one call that never ran: the language refused the name or the parameters before the operator was
#: entered.
NEVER_RAN = 2

#: The readout of one call the operator ran and judged no.
JUDGED_NO = 1

#: What the language raises for a call that never ran.
REFUSED_BY_THE_LANGUAGE = (TypeError, AttributeError, KeyError)

#: The operators as observe() found them, under the name each one answers to.
OBSERVED = {}


def prelude():
    return ("import sys\n"
            "sys.path.insert(0, %r)\n"
            "import operator_call_support\n"
            "from operator_call_support import call\n" % TESTS)


def call(op, **params):
    import mmdm
    return _the_reading(mmdm, lambda: getattr(mmdm.ops, op), params)


def observe(sink):
    """Record every call a script makes as {name, params, data}; answer the entry that runs the operators as they
    were."""
    import mmdm
    ops = mmdm.ops
    for name, held in list(vars(ops).items()):
        if name.startswith("__") or not inspect.isfunction(held):
            continue
        setattr(ops, name, _watched(name, OBSERVED.setdefault(name, held), sink))
    return _plain


def stop_observing():
    import mmdm
    for name, held in OBSERVED.items():
        setattr(mmdm.ops, name, held)


def _plain(op, **params):
    import mmdm
    return _the_reading(mmdm, lambda: OBSERVED[op], params)


def _the_reading(mmdm, find, params):
    try:
        data = find()(**params)
    except REFUSED_BY_THE_LANGUAGE as failure:
        return _refused(failure, NEVER_RAN)
    except mmdm.OperatorError as failure:
        return _refused(failure, JUDGED_NO)
    return {"ok": True, "data": data, "error": ""}


def _refused(failure, readout):
    sentence = str(failure)
    return {"ok": False, "data": None, "error": sentence, "text": sentence[:400], "exit_code": readout,
            "raised": type(failure).__name__}


def _watched(name, held, sink):
    def watched(*args, **params):
        data = held(*args, **params)
        sink({"name": name, "params": params, "data": data})
        return data
    return watched
