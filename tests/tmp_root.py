#!/usr/bin/env python3
import atexit
import os
import shutil
import stat

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TEST_TMP = os.path.join(ROOT, "build", "test-tmp")


def tmp_dir(name):
    return os.path.join(TEST_TMP, name)


OUTSIDE_ROOTS = []
OUTSIDE_STAMP = "%d" % os.getpid()


def outside_tmp_dir(name):
    base = os.environ.get("TEMP") or os.path.join(ROOT, "build")
    path = os.path.join(base, "%s-%s" % (name, OUTSIDE_STAMP))
    bump = 1
    while os.path.exists(path):   # 同名目录可能是旧跑留下的（pid 被复用），换一个名字，不碰它。
        path = os.path.join(base, "%s-%s-%d" % (name, OUTSIDE_STAMP, bump))
        bump += 1
    OUTSIDE_ROOTS.append(path)
    return path


def _remove_tree(path):
    if not os.path.isdir(path):
        return
    for base, dirs, names in os.walk(path):
        for name in list(names) + list(dirs):
            try:
                os.chmod(os.path.join(base, name), stat.S_IWRITE)
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


def _remove_outside_roots():
    for path in OUTSIDE_ROOTS:
        _remove_tree(path)


atexit.register(_remove_outside_roots)
