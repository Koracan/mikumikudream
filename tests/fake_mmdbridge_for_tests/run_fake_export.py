#!/usr/bin/env python3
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
    import mmdbridge  # noqa: E402

    with open(script_path, "r", encoding="utf-8") as handle:
        source = handle.read()

    namespace = {}
    for frame in range(start, end + 1):
        mmdbridge.set_frame(frame)
        exec(compile(source, script_path, "exec"), namespace)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
