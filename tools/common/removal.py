#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""删掉一棵可能挡路的树：Windows 的只读是文件属性，POSIX 的权限位是另一回事。

只把 stat.S_IWRITE 放回去在 Windows 上够用，在 POSIX 上等于把权限位改成 0200：目录少了 r 列不出
内容、少了 x 连子项都进不去，于是这棵树从此既删不掉也写不进。解锁要给文件读写位、给目录再给穿过位，
并且自顶向下——先解开自己，才列得出自己的子项。健康的树不碰，直接交给 shutil。
"""
import os
import shutil
import stat

READ_WRITE = stat.S_IREAD | stat.S_IWRITE
READ_WRITE_WALK = READ_WRITE | stat.S_IEXEC


def remove_path(path):
    """删文件或整棵树；只读挡路就解锁重来一次，仍然删不掉才抛出第一次的错。"""
    tree = os.path.isdir(path) and not os.path.islink(path)
    try:
        _delete(path, tree)
    except FileNotFoundError:
        return
    except OSError as first:
        _unlock_tree(path)
        try:
            _delete(path, tree)
        except OSError:
            pass
        if os.path.lexists(path):
            raise first


def _delete(path, tree):
    if tree:
        shutil.rmtree(path)
    else:
        os.remove(path)


def _unlock(path):
    try:
        os.chmod(path, READ_WRITE_WALK if os.path.isdir(path) else READ_WRITE)
    except OSError:
        pass


def _unlock_tree(path):
    _unlock(path)
    for base, dirs, names in os.walk(path):
        for name in dirs + names:
            _unlock(os.path.join(base, name))
