#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用假的 mmdbridge 模块驱动 scripts/mmd_oracle_collect.py 走一遍「导出」流程。

复刻 MMDBridge 的调用方式（d3d9.cpp:1587-1633）：
  * 脚本以**整份文本**被 exec 到**同一个** globals 字典里（= __main__.__dict__），
    每个导出帧一次；
  * 脚本没有 argv、没有 __file__、没有 main() 入口。

用法：python run_fake_export.py <collector.py> <base_dir> <start> <end> <fps>
"""
import os
import sys


def main(argv):
    if len(argv) < 6:
        sys.stderr.write("usage: run_fake_export.py <collector.py> <base_dir> <start> <end> <fps>\n")
        return 2
    script_path, base_dir, start, end, fps = argv[1], argv[2], int(argv[3]), int(argv[4]), argv[5]

    os.environ["FAKE_MMD_BASE"] = base_dir
    os.environ["FAKE_MMD_START"] = str(start)
    os.environ["FAKE_MMD_END"] = str(end)
    os.environ["FAKE_MMD_FPS"] = str(fps)
    os.environ.setdefault("FAKE_MMD_MODEL", os.path.join(base_dir, "model.pmx"))

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mmdbridge  # noqa: E402  —— 就是本目录下的测试替身

    with open(script_path, "r", encoding="utf-8") as handle:
        source = handle.read()

    namespace = {}  # 等价于 MMDBridge 里那个跨帧保留的 __main__.__dict__
    for frame in range(start, end + 1):
        mmdbridge.set_frame(frame)
        exec(compile(source, script_path, "exec"), namespace)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
