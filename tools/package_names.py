#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那两个产物叫什么（**唯一来源**）。

这个答案有三处读者：打包与判据（tools/portable_common.py 从它取那几个名字）、包内那几份**生成**的文档
（散文里点名的地方要从这里回填 —— 一份 Linux 包的文档写着 `mmdm.exe` 就是把读者指到不存在的文件），
以及 README 的散文（同一个 `%cli` / `%gui` 格子）。三条路各写一份名字的话，迟早有一处漂。

名字为什么按平台不同：Windows 上入口必须带 `.exe`（双击与命令行都认它）；这个平台的入口没有扩展名，
而 GUI 那个仍然叫 MikuMikuDream（用户双击的是它）。
"""
import os

IS_WINDOWS = os.name == "nt"

#: 一个可执行文件在这个平台上的后缀。
EXE_SUFFIX = ".exe" if IS_WINDOWS else ""

#: 构建目录里的名字（CMake 产物名）。
CLI_BUILD_NAME = "mmdm" + EXE_SUFFIX
GUI_BUILD_NAME = "mmdm_gui" + EXE_SUFFIX
#: 包内的名字：CLI 保持 mmdm；GUI 改成**一个显而易见的入口** MikuMikuDream（用户故事 2）。
CLI_PACKAGE_NAME = "mmdm" + EXE_SUFFIX
GUI_PACKAGE_NAME = "MikuMikuDream" + EXE_SUFFIX
#: (构建目录里的名字, 包里的名字)，顺序 = 复制顺序。
EXE_MAP = ((CLI_BUILD_NAME, CLI_PACKAGE_NAME), (GUI_BUILD_NAME, GUI_PACKAGE_NAME))

#: 散文里点名的两个格子（与 README 那几张表用的是同一对 token）。
CLI_TOKEN = "%cli"
GUI_TOKEN = "%gui"


def fill_names(text):
    """把散文里的那两个格子换成这个名字（别的 % 一个都不动）。"""
    if not text:
        return text
    return text.replace(CLI_TOKEN, CLI_PACKAGE_NAME).replace(GUI_TOKEN, GUI_PACKAGE_NAME)
