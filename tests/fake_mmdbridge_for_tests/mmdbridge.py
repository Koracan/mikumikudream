#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试替身（TEST DOUBLE）——**不是 MMDBridge 的代码**。

本文件是票 09 的测试为了在没有 MMD 的机器上跑通 scripts/mmd_oracle_collect.py 的**假 mmdbridge 模块**：
它只实现采集器用到的那几个函数，行为照着 MMDBridge 的真实签名与语义写
（D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:1255-1343、:1509-1585），
**MMDBridge 的源码一行都没有被复制进本仓库**，这里每一行都是为了测试自己写的。

为什么需要它：MMDBridge 是 MMD 的 GUI 插件（D3D9 的 Present hook），本仓库的 CI / 测试环境
驱动不了真实 MMD（见 assets/oracle/README.md 的"未执行项"）。替身让采集器的**代码路径**
（逐帧门控、转置、JSONL 形状、provenance.json）可以被真的跑一遍。

关键语义（与真 MMDBridge 一致）：
  * get_object_size() / get_bone_size(at) / get_bone_name(at, i) / get_bone_matrix(at, i)
  * get_bone_matrix 返回的是 **D3DMATRIX 摊平的 16 个 float**（行向量约定，平移在 12/13/14）
    —— d3d9.cpp:1327-1343 就是 for i in 0..3: for k in 0..3: push(mat.m[i][k])。
  * get_frame_number() 在导出期返回 int(time * ExportFPS)
  * messagebox() 什么都不弹，只记一行
"""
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
    """D3D 行向量约定（平移在最后一行）：身份旋转 + 一个已知的 90 度绕 Z 旋转。

    位置是帧号与骨序号的确定函数，测试据此反推转置是否正确。
    """
    x = 0.1 * frame
    y = 1.0 * bone_index
    z = -0.05 * frame
    if bone_index == 2:
        # 绕 Z 转 90 度：R_d3d = R^T（行向量约定）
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
