#!/usr/bin/env python3
import math
import os

BONES = ["ルート", "リンク0", "リンク1"]

_state = {"frame": 0}


def set_frame(frame):
    _state["frame"] = int(frame)


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _float_env(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def get_object_size():
    return 1


def get_object_filename(at):
    if at != 0:
        return ""
    return os.environ.get("FAKE_MMD_MODEL", "")


def get_bone_size(at):
    return len(BONES) if at == 0 else 0


def get_bone_name(at, bone_index):
    if at != 0 or not (0 <= bone_index < len(BONES)):
        return ""
    return BONES[bone_index]


def _world_matrix(bone_index, frame):
    x = 0.1 * frame
    y = 1.0 * bone_index
    z = -0.05 * frame
    if bone_index == 2:
        rotation = [0.0, 1.0, 0.0, 0.0,
                    -1.0, 0.0, 0.0, 0.0,
                    0.0, 0.0, 1.0, 0.0]
    else:
        rotation = [1.0, 0.0, 0.0, 0.0,
                    0.0, 1.0, 0.0, 0.0,
                    0.0, 0.0, 1.0, 0.0]
    return rotation + [x, y, z, 1.0]


def get_bone_matrix(at, bone_index):
    if at != 0 or not (0 <= bone_index < len(BONES)):
        return []
    return [float(value) for value in _world_matrix(bone_index, _state["frame"])]


def get_frame_number():
    return _state["frame"]


def get_start_frame():
    return _int_env("FAKE_MMD_START", 0)


def get_end_frame():
    return _int_env("FAKE_MMD_END", 2)


def get_export_fps():
    return _float_env("FAKE_MMD_FPS", 30.0)


def get_base_path():
    return os.environ.get("FAKE_MMD_BASE", os.getcwd())


def get_hwnd():
    return 0


def messagebox(message, title="MMDBridge"):
    sys_stderr = __import__("sys").stderr
    if sys_stderr is not None:
        sys_stderr.write("[fake-mmdbridge messagebox] %s\n" % (message,))
