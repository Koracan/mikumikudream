# -*- coding: utf-8 -*-
"""tools/mmd_harness —— 无人值守驱动真实 MikuMikuDance 的**唯一实现**。

这个世界里曾经有三份各自重写的东西（票 08 的 .scratch/physics-preroll/mmd_drive.py +
run_08_mmd_flag.py，票 09 的 .dsh/mmd-probe/mmdwin.py + mmd_drive.py + run_one.py）。
这里把它们合成一份，并且**每一层都写成可调用的库**，不是一个一次性脚本：

    win32.py          ctypes + user32/kernel32/gdi32：DPI、找窗、菜单、真鼠标键盘、归属检查、拖放
    mmd.py            MMD 专属：启动、命令 id、对话框、帧号框、播放
    desktop_lock.py   桌面独占锁（真输入之前必须拿到；不许抢；陈旧锁的两条判据）
    install.py        MMD 安装：解析（**不猜路径**）、部署采集器、逐字节还原 + 哈希证据表
    vmd.py            VMD 骨键字节（含插值块第 63 字节）
    oracle.py         oracle.jsonl 读侧：逐帧骨世界矩阵 + 两个常用查询
    fixtures.py       合成夹具（1 根骨 + 1 颗动态刚体的最小 PMX + 打了键的 VMD）
    scale_motion.py   动作侧的倍数样本（同一帧域上 1×/2×/4× 的键数；每个键的值都不同）
    runner.py         一个 case 从头跑到尾 -> run.json
    __main__.py       命令行入口

命令行（都在下面的 README 里，带例子）：

    python -m mmd_harness doctor  --install <MMD 目录>
    python -m mmd_harness menu    --install <MMD 目录>          # 重新读一遍菜单 id
    python -m mmd_harness fixture --out <工作目录>
    python -m mmd_harness install-check --install <MMD 目录>    # 只验「装了能逐字节还回去」
    python -m mmd_harness run     --install <MMD> --case A --model X.pmx --motion Y.vmd --out D
    python -m mmd_harness oracle  D/oracle.jsonl --bone 落下物 --axis y
    python -m mmd_harness lock-selftest

这一层不会自己去找一个「大概能用」的安装 
  显式给了（--install / $MMDM_MMD_INSTALL）却用不了 ⇒ RED，不回落；
  什么都没给 ⇒ 按 install.SEARCH 找一遍，一条都没找到就指名拒绝。
"""
__all__ = ["win32", "mmd", "desktop_lock", "install", "vmd", "oracle", "fixtures", "scale_motion", "runner"]
