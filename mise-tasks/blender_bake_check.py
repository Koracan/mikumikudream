#!/usr/bin/env python
#MISE description="Blender 无头 + mmd_tools 导出骨骼世界矩阵（烘焙验收用）"
"""把骨骼世界矩阵导出成 jsonl：

    mise run blender_bake_check <pmx> <vmd|rest> <out.jsonl> [start] [end] [scale]

退出码：0 绿 / 1 blender 不在 / 2 参数不齐（用法见判词）/ 别的 = Blender 自己的码，原样透出。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DUMPER = os.path.join(HERE, "blender_dump_bones.py")
ENV_BLENDER = "MMDM_BLENDER_EXE"

EXIT_NO_BLENDER = 1
EXIT_USAGE = 2


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main(argv):
    blender = os.environ.get(ENV_BLENDER, "")
    if not blender or not os.path.isfile(blender):
        fail("blender not found: %s (set %s)" % (blender or "<unset>", ENV_BLENDER))
        return EXIT_NO_BLENDER
    if len(argv) < 3:
        fail("usage: mise run blender_bake_check <pmx> <vmd|rest> <out.jsonl> [start] [end] [scale]")
        return EXIT_USAGE
    pmx, motion, out = argv[0], argv[1], argv[2]
    start = argv[3] if len(argv) > 3 else "0"
    end = argv[4] if len(argv) > 4 else "0"
    scale = argv[5] if len(argv) > 5 else "0.08"
    args = [blender, "--background", "--python", DUMPER, "--",
            "--pmx", pmx, "--out", out, "--start", start, "--end", end, "--scale", scale]
    if motion.lower() != "rest":
        args += ["--vmd", motion]
    return subprocess.run(args).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

