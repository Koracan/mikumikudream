"""从命令行跑一条算子的脚本：名字与参数交给脚本，它按算子的结论退出（0 成了 / 1 跑了但判定否 / 2 拒绝），答案的 data 写到 stdout，error 只在 stderr 留一句。"""
import json
import os
import subprocess

import tmp_root

TMP = tmp_root.tmp_dir("operator-script")

SCRIPT = (
    "import json, sys\n"
    "import mmdm\n"
    "def say(answer):\n"
    "    print(json.dumps(answer['data'], ensure_ascii=False, sort_keys=True))\n"
    "    if answer['error']:\n"
    "        sys.stderr.write(answer['error'] + chr(10))\n"
    "try:\n"
    "    answer = mmdm.invoke_operator(sys.argv[1], **json.loads(sys.argv[2]))\n"
    "except BaseException as exc:\n"
    "    code = getattr(exc, 'exit_code', None)\n"
    "    result = getattr(exc, 'result', None)\n"
    "    if isinstance(result, dict):\n"
    "        say(result)\n"
    "    else:\n"
    "        sys.stderr.write(str(exc) + chr(10))\n"
    "    sys.exit(code if isinstance(code, int) else 1)\n"
    "say(answer)\n"
    "sys.exit(0 if answer['ok'] else 1)\n"
)

def script_path():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "invoke_operator-%d.py" % os.getpid())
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
