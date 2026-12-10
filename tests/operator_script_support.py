"""从命令行跑一条算子的脚本：名字与参数交给脚本，它按算子的结论退出（0 成了 / 1 跑了但判定否 / 2 名字或参数没通过），答案的 data 写到 stdout，算子的句子只在 stderr 留一句。"""
import json
import os
import subprocess

import tmp_root

TMP = tmp_root.tmp_dir("operator-script")

SCRIPT = (
    "import json, sys\n"
    "import mmdm\n"
    "try:\n"
    "    data = getattr(mmdm.ops, sys.argv[1])(**json.loads(sys.argv[2]))\n"
    "except mmdm.OperatorError as failure:\n"
    "    sys.stderr.write(str(failure) + chr(10))\n"
    "    sys.exit(1)\n"
    "except (TypeError, AttributeError, KeyError) as failure:\n"
    "    sys.stderr.write(str(failure) + chr(10))\n"
    "    sys.exit(2)\n"
    "print(json.dumps(data, ensure_ascii=False, sort_keys=True))\n"
)


def script_path():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "operator-call-%d.py" % os.getpid())
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    return path


def command(exe, name, params=None):
    return [exe, "python", script_path(), "--", name,
            json.dumps(dict(params or {}), ensure_ascii=False, sort_keys=True)]


def run(exe, name, params=None, **kwargs):
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("text", True)
    kwargs.setdefault("encoding", "utf-8")
    kwargs.setdefault("errors", "replace")
    return subprocess.run(command(exe, name, params), **kwargs)
