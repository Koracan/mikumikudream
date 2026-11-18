#!/usr/bin/env python
#MISE description="Blender + mmd_tools 重放未改动的 PMX/VMD，与本仓逐帧 dump 对账（票 10 离线验收）"
"""比对的是**未改动**的 PMX 与塌陷过的 VMD：Blender 侧必须复现 MikuMikuDream 自己的逐帧骨骼世界矩阵。

    mise run blender_motion_check <pmx> <vmd> [start] [end] [scale] [tol] [exclude-bone-regex]

REST 参照的 dump 在**同一个 VMD 的第 0 帧**上取（两边都是）：于是 S = W(f)*W(rest)^-1 这个基线看到的
是同一个模型自带的 IK 初态（若产品从第 0 帧起 IK 就是关的，那是纯 FK 静止姿势；一份平的 rest dump 会让
mmd_tools 用自己的解算器去解模型 IK 而不是 MMD 的，然后把 S 污染掉 —— 实测 1.07e-02）。

退出码：0 绿 / 2 参数不齐 / 3 某一步没过 / 4 环境缺（blender / python / mmdm.exe）。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_TESTS = os.path.join(ROOT, "tests")
for _path in (os.path.join(ROOT, "tools"), _TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pinned_python  # noqa: E402 —— 比对脚本要跑在 pin 认的那个系列上
import tmp_root  # noqa: E402 —— 测试临时目录的唯一实现（tests/tmp_root.py），落点不再写第二份

DUMPER = os.path.join(ROOT, "tools", "blender_dump_bones.py")
#: 本仓那一半的逐帧 dump（命令行不再按名字跑算子，所以它是一段 `mmdm python` 脚本：开工程 → 逐帧
#: set_frame + dump_bones → 把那几份 JSONL 按帧序拼成一整份，与 blender 那半边逐帧对得上）。
DUMP_SCRIPT = """import os, sys
import mmdm

model, motion, start, end, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
here = os.path.dirname(os.path.abspath(__file__))
mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=model)
mmdm.invoke_operator("open_motion", path=motion)
with open(out, "w", encoding="utf-8", newline="\\n") as handle:
    for frame in range(start, end + 1):
        mmdm.invoke_operator("set_frame", frame=frame)
        part = os.path.join(here, "dump-%d.jsonl" % frame)
        mmdm.invoke_operator("dump_bones", output=part, format="json")
        with open(part, encoding="utf-8") as source:
            handle.write(source.read())
        os.remove(part)
"""
COMPARE = os.path.join(ROOT, "tools", "compare_bake_blender.py")
WORK = tmp_root.tmp_dir("blender-motion-check")
ENV_BLENDER = "MMDM_BLENDER_EXE"

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_STEP = 3
EXIT_ENV = 4

USAGE = "mise run blender_motion_check <pmx> <vmd> [start] [end] [scale] [tol] [exclude-bone-regex]"


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def main(argv):
    if len(argv) < 2:
        fail("usage: %s" % USAGE)
        return EXIT_USAGE
    blender = os.environ.get(ENV_BLENDER, "")
    mmdm = os.path.join(ROOT, "build", "mmdm.exe")
    if not blender or not os.path.isfile(blender):
        fail("blender not found: %s (set %s)" % (blender or "<unset>", ENV_BLENDER))
        return EXIT_ENV
    python, rc = pinned_python.check()
    if rc != 0 or python is None:
        return EXIT_ENV
    if not os.path.isfile(mmdm):
        fail("mmdm.exe not found: %s (run mise run build first)" % mmdm)
        return EXIT_ENV

    pmx, vmd = argv[0], argv[1]
    start = argv[2] if len(argv) > 2 else "0"
    end = argv[3] if len(argv) > 3 else "30"
    scale = argv[4] if len(argv) > 4 else "0.08"
    tol = argv[5] if len(argv) > 5 else "1e-4"
    exclude = argv[6] if len(argv) > 6 else ""
    os.makedirs(WORK, exist_ok=True)

    def step(args):
        return subprocess.run(args).returncode

    print("[INFO] ours: dump_bones rest (frame 0 of the same VMD) + pose")
    ours_rest = os.path.join(WORK, "ours-rest.jsonl")
    ours_pose = os.path.join(WORK, "ours-pose.jsonl")
    script = os.path.join(WORK, "dump-bones.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(DUMP_SCRIPT)
    if step([mmdm, "python", script, "--", pmx, vmd, "0", "0", ours_rest]) != 0:
        return EXIT_STEP
    if step([mmdm, "python", script, "--", pmx, vmd, start, end, ours_pose]) != 0:
        return EXIT_STEP

    print("[INFO] blender + mmd_tools: dump_bone world matrices (rest + pose)")
    blender_rest = os.path.join(WORK, "blender-rest.jsonl")
    blender_pose = os.path.join(WORK, "blender-pose.jsonl")
    for out, first, last in ((blender_rest, "0", "0"), (blender_pose, start, end)):
        if step([blender, "--background", "--python", DUMPER, "--",
                 "--pmx", pmx, "--vmd", vmd, "--out", out, "--start", first, "--end", last,
                 "--scale", scale]) != 0:
            return EXIT_STEP

    print("[INFO] compare (world matrices to deformation matrices, tolerance %s)" % tol)
    args = [python, COMPARE, "--ours-rest", ours_rest, "--ours-pose", ours_pose,
            "--blender-rest", blender_rest, "--blender-pose", blender_pose,
            "--tol", tol, "--scale", scale]
    if exclude:
        args += ["--exclude-bone", exclude]
    if step(args) != 0:
        return EXIT_STEP
    print("[OK] blender + mmd_tools reproduces the mmdm dump of %s (%s..%s)" % (vmd, start, end))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

