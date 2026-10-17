# -*- coding: utf-8 -*-
"""转发壳：票 08 的配方（run_08_mmd_flag.py）还能照旧 import 这个名字。

**家已经搬走了**：窗口 / 输入 / 桌面锁 / 安装还原 / VMD 字节的唯一实现现在住在
`tools/mmd_harness/`（README 与命令行入口都在那儿）。这里只把票 08 用到的那批名字转发过去，
一行实现都没有 —— 改行为请改 `tools/mmd_harness/`，改这里不会有任何效果。

三处与旧版**有意**的差别（见 tools/mmd_harness/README.md）：

  * `shot()` 不再用 Pillow（那是个新依赖），改成 GDI 抓屏手写 BMP；文件名会被改成 `.bmp`，
    因为写出来的东西真的是 BMP。
  * `DesktopLock.acquire(log)` 这个旧签名在这里保留（子类里转发），库里的签名是
    `acquire(timeout=..., ignore_pids=...)`。
  * MMD 的窗口/输入层不再 import-time 就声明 DPI 感知之外多做任何事；行为与旧版一致。
"""
import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_TOOLS = os.path.join(_REPO, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

from mmd_harness.win32 import *                      # noqa: F401,F403
from mmd_harness.win32 import u32, k32, g32, w, struct, DPI_METHOD   # noqa: F401
from mmd_harness.mmd import (                        # noqa: F401
    MMD, MENU, MMD_CLASS, CLASS_DIALOG, MmdError, FRAME_EDIT, FRAME_GO, PLAY_BUTTON,
    AVI_START, AVI_END, AVI_FPS, PHYSICS_IDS, SAVE_EDIT, IME_PARKING_EDIT)
from mmd_harness.desktop_lock import DesktopLock as _DesktopLock, LOCK_PATH   # noqa: F401
from mmd_harness.desktop_lock import STALE_SECONDS as LOCK_STALE_SECONDS      # noqa: F401

#: 旧名字（票 08 的脚本这么叫它们）。
_text = text
_cls = class_name
_pid = pid_of
shot = screenshot_bmp


class DesktopLock(_DesktopLock):
    """票 08 的签名：`lock.acquire(log, timeout)` / `lock.release(log)`。"""

    def acquire(self, log=None, timeout=900.0, ignore_pids=()):
        if log is not None:
            self.log = log
        return _DesktopLock.acquire(self, timeout=timeout, ignore_pids=ignore_pids)
