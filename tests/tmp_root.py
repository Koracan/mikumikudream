#!/usr/bin/env python3
import atexit
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.common import removal  # noqa: E402

TEST_TMP = os.path.join(ROOT, ".tmp", "test-tmp")


def tmp_dir(name):
    return os.path.join(TEST_TMP, name)


OUTSIDE_ROOTS = []
OUTSIDE_STAMP = "%d" % os.getpid()


def outside_tmp_dir(name):
    base = tempfile.gettempdir()
    path = os.path.join(base, "%s-%s" % (name, OUTSIDE_STAMP))
    bump = 1
    while os.path.exists(path):   # 同名目录可能是旧跑留下的（pid 被复用），换一个名字，不碰它。
        path = os.path.join(base, "%s-%s-%d" % (name, OUTSIDE_STAMP, bump))
        bump += 1
    OUTSIDE_ROOTS.append(path)
    return path


def remove_tree(path):
    removal.remove_path(path)


def _remove_outside_roots():
    for path in OUTSIDE_ROOTS:
        try:
            remove_tree(path)
        except OSError:
            pass


atexit.register(_remove_outside_roots)
