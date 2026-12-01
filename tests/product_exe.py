#!/usr/bin/env python3
"""产品那两个入口与器械可执行文件在本机叫什么、从哪找：名字后缀只有 tools/package_docs/package_names.py 一份。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.package_docs import package_names  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")


def cli(explicit=None):
    return explicit or os.environ.get("MMDM_EXE") or os.path.join(BUILD, package_names.CLI_BUILD_NAME)


def gui(explicit=None):
    return explicit or os.environ.get("MMDM_GUI_EXE") or os.path.join(BUILD, package_names.GUI_BUILD_NAME)


def unit(name):
    """一个器械可执行文件的名：CMake 目标名加平台后缀（Windows 带 .exe，Linux 不带）。"""
    return os.path.join(BUILD, name + package_names.EXE_SUFFIX)
