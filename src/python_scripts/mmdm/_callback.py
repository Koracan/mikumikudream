from functools import wraps

from _mmdm import _close_a_scope, _open_a_scope, _report_a_command_failure


class _Scope:
    def __enter__(self):
        self._held = _open_a_scope()

    def __exit__(self, kind, value, trace):
        held = self._held
        self._held = None
        _close_a_scope(held, kind is not None)


def callback(function, *, on_failure=_report_a_command_failure):
    @wraps(function)
    def run(*args, **kwargs):
        try:
            with _Scope():
                return function(*args, **kwargs)
        except Exception as failure:
            on_failure(failure)
            return None

    return run
