"""一条算子从命令行够到的那条路：这一段脚本，加上模块里那一条 invoke_operator。

这一版命令行不再按名字跑算子，所以"跑一条算子看它的答案"这件事只剩一条形状：把名字与参数交给
这一段脚本，它按算子的结论退出（0 成了 / 1 跑了但判定否 / 2 拒绝），并把答案的每一行写到 stdout
（拒绝那一档只在 stderr 上留那一句，和原来命令行那一侧一样）。
"""
import json
import os
import subprocess

import tmp_root

TMP = tmp_root.tmp_dir("operator-script")

SCRIPT = (
    "import json, sys\n"
    "import mmdm\n"
    "try:\n"
    "    answer = mmdm.invoke_operator(sys.argv[1], **json.loads(sys.argv[2]))\n"
    "except BaseException as exc:\n"
    "    code = getattr(exc, 'exit_code', None)\n"
    "    if not isinstance(code, int):\n"
    "        for line in ((getattr(exc, 'result', None) or {}).get('log') or []):\n"
    "            print(line)\n"
    "        code = 1\n"
    "    sys.stderr.write(str(exc) + chr(10))\n"
    "    sys.exit(code)\n"
    "for line in answer['log']:\n"
    "    print(line)\n"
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
