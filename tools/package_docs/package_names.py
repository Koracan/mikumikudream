#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那几个程序叫什么（唯一来源）。

打包与判据、生成的文档、README 散文都从这里取名字；名字按平台不同：Windows 入口带 .exe。
Windows 的包里是四个程序：命令行、窗口本体、双击入口、mcp 客户端 —— 双击入口另起了一个产品名，窗口本体不改名。
Linux 没有「双击带出一个控制台窗口」这件事，因此那里没有双击入口，窗口本体自己就叫那个产品名；mcp 客户端在 mcp/ 子目录里。
"""
import os

IS_WINDOWS = os.name == "nt"

EXE_SUFFIX = ".exe" if IS_WINDOWS else ""

CLI_BUILD_NAME = "mmdm" + EXE_SUFFIX
GUI_BUILD_NAME = "mmdm_gui" + EXE_SUFFIX
MCP_DIR = "mcp"
MCP_BUILD_NAME = MCP_DIR + "/mmdm-mcp" + EXE_SUFFIX
#: 这个平台上没有双击入口就是空串。
LAUNCHER_BUILD_NAME = ("mmdm_launcher" + EXE_SUFFIX) if IS_WINDOWS else ""

CLI_PACKAGE_NAME = "mmdm" + EXE_SUFFIX
GUI_PACKAGE_NAME = GUI_BUILD_NAME if IS_WINDOWS else "MikuMikuDream"
MCP_PACKAGE_NAME = MCP_BUILD_NAME
LAUNCHER_PACKAGE_NAME = ("MikuMikuDream" + EXE_SUFFIX) if IS_WINDOWS else ""

#: 用户双击的那个文件：Windows 是只负责起窗口的那一个，Linux 就是窗口本体。
DOUBLE_CLICK_BUILD_NAME = LAUNCHER_BUILD_NAME or GUI_BUILD_NAME
DOUBLE_CLICK_PACKAGE_NAME = LAUNCHER_PACKAGE_NAME or GUI_PACKAGE_NAME

#: (构建名, 包名)，顺序就是复制顺序；没有双击入口的平台少一对。
EXE_MAP = tuple(pair for pair in ((CLI_BUILD_NAME, CLI_PACKAGE_NAME),
                                 (GUI_BUILD_NAME, GUI_PACKAGE_NAME),
                                 (LAUNCHER_BUILD_NAME, LAUNCHER_PACKAGE_NAME),
                                 (MCP_BUILD_NAME, MCP_PACKAGE_NAME)) if pair[1])

CLI_TOKEN = "%cli"
GUI_TOKEN = "%gui"
LAUNCHER_TOKEN = "%launcher"


def fill_names(text):
    """只换这三个格子，别的 % 原样不动。"""
    if not text:
        return text
    return (text.replace(CLI_TOKEN, CLI_PACKAGE_NAME)
            .replace(GUI_TOKEN, GUI_PACKAGE_NAME)
            .replace(LAUNCHER_TOKEN, DOUBLE_CLICK_PACKAGE_NAME))
