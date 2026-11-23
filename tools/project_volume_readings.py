#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""同一份会话的体积读数：紧凑 JSON、压缩后、二进制三档字节数，以及键数。

这不是判据：没有任何判据读它，读数只落本地（默认 build/test-tmp/project-volume/volume.json，
被忽略规则挡住，mise run clean 会清掉，重跑本脚本即可再生）。会话由产品自己存成 text 与 binary
两份，「紧凑 JSON」是把文本那份按紧凑写法重新编码，「压缩后」是把这份紧凑 JSON 交给 zlib 的默认等级。

用法：
  <python> tools/project_volume_readings.py
  <python> tools/project_volume_readings.py --model PATH --motion PATH --camera PATH
  <python> tools/project_volume_readings.py --exe build/mmdm.exe --out DIR

退出码：0 = 读到并写下这一份读数；非 0 = 会话建不起来或存不下去（当场打印那一条拒绝）。
"""
import argparse
import json
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MARK = "[VOLUME] "
READING_NAME = "volume.json"
TEXT_NAME = "the-session.json"
BINARY_NAME = "the-session.mmdm"
SCRIPT_NAME = "the-session.py"

SCRIPT = r"""
import json

import mmdm


def call(name, **params):
    return mmdm.invoke_operator(name, **params).get("data")


call("new_project")
if __MODEL__:
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
if __MOTION__:
    call("open_motion", path=__MOTION__)
if __CAMERA__:
    call("open_camera", path=__CAMERA__)
state = call("state") or {}
rows = call("row_model") or {}
text = call("save_project", path=__TEXT__, encoding="text")
binary = call("save_project", path=__BINARY__, encoding="binary")
print(__MARK__ + json.dumps({"instances": state.get("instances"), "rows": rows.get("rows_total"),
                             "has_motion": state.get("has_motion"),
                             "text": text.get("outputs"), "binary": binary.get("outputs")}))
"""


def count_keys(node):
    if isinstance(node, dict):
        return len(node) + sum(count_keys(child) for child in node.values())
    if isinstance(node, list):
        return sum(count_keys(child) for child in node)
    return 0


def script_of(model, motion, camera, text_path, binary_path):
    body = SCRIPT
    for name, value in (("__MODEL__", repr(model)), ("__MOTION__", repr(motion)),
                        ("__CAMERA__", repr(camera)), ("__TEXT__", repr(text_path)),
                        ("__BINARY__", repr(binary_path)), ("__MARK__", repr(MARK))):
        body = body.replace(name, value)
    return body


def default_out():
    tests_dir = os.path.join(ROOT, "tests")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    import tmp_root
    return os.path.join(tmp_root.TEST_TMP, "project-volume")


def the_reading(out, model, motion, camera, exe):
    os.makedirs(out, exist_ok=True)
    text_path = os.path.join(out, TEXT_NAME)
    binary_path = os.path.join(out, BINARY_NAME)
    script_path = os.path.join(out, SCRIPT_NAME)
    with open(script_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_of(model, motion, camera, text_path, binary_path))
    done = subprocess.run([exe, "python", script_path], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise SystemExit("[VOLUME] the session did not run (rc=%d): %s"
                         % (done.returncode, (done.stderr or done.stdout).strip()[-1500:]))
    answer = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            answer = json.loads(line[len(MARK):])
    if answer is None:
        raise SystemExit("[VOLUME] the session printed no reading: %s"
                         % (done.stderr or done.stdout).strip()[-1500:])

    with open(text_path, "rb") as handle:
        text = handle.read()
    document = json.loads(text.decode("utf-8"))
    compact = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    packed = zlib.compress(compact)
    return {"session": {"model": model, "motion": motion, "camera": camera,
                        "instances": answer.get("instances"), "rows": answer.get("rows"),
                        "has_motion": answer.get("has_motion")},
            "bytes": {"text": len(text), "compact_json": len(compact),
                      "compressed": len(packed), "binary": os.path.getsize(binary_path)},
            "keys": count_keys(document),
            "zlib_level": "Z_DEFAULT_COMPRESSION",
            "writer": {"text": (answer.get("text") or [{}])[0].get("sha256"),
                       "binary": (answer.get("binary") or [{}])[0].get("sha256")}}


def main(argv):
    parser = argparse.ArgumentParser(description="the volume readings of one session in three sizes")
    parser.add_argument("--exe", default=os.path.join(ROOT, "build", "mmdm.exe"),
                        help="the executable that saves the two files (default: the dev build)")
    parser.add_argument("--out", default=None, help="the directory the reading lands in (default: under build/)")
    parser.add_argument("--model", default=os.path.join(FIXTURES, "structure-groups.pmx"),
                        help="the model of the session (an empty string skips it)")
    parser.add_argument("--motion", default=os.path.join(FIXTURES, "structure-groups.vmd"),
                        help="the motion of the session (an empty string skips it)")
    parser.add_argument("--camera", default=os.path.join(FIXTURES, "camera-only.vmd"),
                        help="the camera motion of the session (an empty string skips it)")
    args = parser.parse_args(argv)
    if not os.path.isfile(args.exe):
        raise SystemExit("[VOLUME] no executable at %r: run mise run build first" % args.exe)
    for path in (args.model, args.motion, args.camera):
        if path and not os.path.isfile(path):
            raise SystemExit("[VOLUME] no such file: %r" % path)
    out = os.path.abspath(args.out or default_out())
    reading = the_reading(out, args.model, args.motion, args.camera, args.exe)
    path = os.path.join(out, READING_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(reading, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    session = reading["session"]
    print("%ssession: %s instance(s), %s row(s), has_motion %s"
          % (MARK, session["instances"], session["rows"], session["has_motion"]))
    for name in ("text", "compact_json", "compressed", "binary"):
        print("%s%-12s %d bytes" % (MARK, name, reading["bytes"][name]))
    print("%s%-12s %d" % (MARK, "keys", reading["keys"]))
    print("%s%-12s %s" % (MARK, "reading", path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
