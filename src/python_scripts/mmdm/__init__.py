import sys as _sys

if "_mmdm" in _sys.builtin_module_names:
    from _mmdm import OperatorError, ops
    from ._callback import callback

    _sys.modules[ops.__name__] = ops
