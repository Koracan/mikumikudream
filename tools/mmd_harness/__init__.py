# -*- coding: utf-8 -*-
"""无人值守驱动真实 MikuMikuDance 的库。

分层：
    win32.py         窗口与输入
    mmd.py           进程、菜单与对话框
    desktop_lock.py  桌面独占锁
    install.py       安装解析、采集器部署与逐字节还原
    vmd.py           VMD 骨键字节
    oracle.py        oracle.jsonl 读侧
    fixtures.py      合成夹具
    scale_motion.py  动作规模样本
    runner.py        单个 case 的完整流程
    __main__.py      命令行入口

命令：
    python -m mmd_harness doctor  --install <MMD 目录>
    python -m mmd_harness menu    --install <MMD 目录>
    python -m mmd_harness fixture --out <工作目录>
    python -m mmd_harness install-check --install <MMD 目录>
    python -m mmd_harness run --install <MMD> --case A --model X.pmx --motion Y.vmd --out D
    python -m mmd_harness oracle D/oracle.jsonl --bone 落下物 --axis y
    python -m mmd_harness lock-selftest
"""
__all__ = ["win32", "mmd", "desktop_lock", "install", "vmd", "oracle", "fixtures", "scale_motion", "runner"]
