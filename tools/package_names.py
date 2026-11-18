#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那两个产物叫什么（唯一来源）。

打包与判据、生成的文档、README 散文都从这里取名字；名字按平台不同：Windows 入口带 .exe，
GUI 在包内叫 MikuMikuDream。
"""
import os

IS_WINDOWS = os.name == "nt"

EXE_SUFFIX = ".exe" if IS_WINDOWS else ""

CLI_BUILD_NAME = "mmdm" + EXE_SUFFIX
GUI_BUILD_NAME = "mmdm_gui" + EXE_SUFFIX
CLI_PACKAGE_NAME = "mmdm" + EXE_SUFFIX
GUI_PACKAGE_NAME = "MikuMikuDream" + EXE_SUFFIX
#: (构建名, 包名)，顺序就是复制顺序。
EXE_MAP = ((CLI_BUILD_NAME, CLI_PACKAGE_NAME), (GUI_BUILD_NAME, GUI_PACKAGE_NAME))

CLI_TOKEN = "%cli"
GUI_TOKEN = "%gui"


def fill_names(text):
    """只换这两个格子，别的 % 原样不动。"""
    if not text:
        return text
    return text.replace(CLI_TOKEN, CLI_PACKAGE_NAME).replace(GUI_TOKEN, GUI_PACKAGE_NAME)
