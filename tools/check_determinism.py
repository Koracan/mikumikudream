#!/usr/bin/env python3
"""确定性比较器（票 08）：同一个命令在**两个独立目录**里各跑一次，逐文件比 sha256。

为什么需要它：plan §6.1 的硬要求 1 是「同一输入 + 同一二进制连跑两次 -> manifest 与全部产物逐位相同」。
把这条要求做成一个**可复用**的工具，票 06/07/09 都能直接用，而不是每张票各写一遍目录对比。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器；脚本内部一律用 sys.executable）：

    <python> tools/check_determinism.py --workdir <绝对路径> -- <命令...>

约定：
  * 命令里可以写 {out}（该次运行的目录的绝对路径）与 {run}（1 或 2）；也可以不写，
    因为两次运行的工作目录（cwd）**就是**各自的 run 目录。
  * {out}/run1 与 {out}/run2 在开始前会被清空重建；运行后默认保留，便于人肉查看（--clean 收尾删除）。
  * 逐文件比 sha256。**唯一**的豁免：--stamp 写出的时间戳字段（默认 generated_at_utc）。对 .json 文件，
    去掉该字段后重新规范化序列化再比；只有「除该字段外逐位相同」才算通过，其它任何差异都报 FAIL。
    豁免是有意的：plan §6.1 硬要求 1 明确说 generated_at_utc 不参与确定性比较。
  * 打印差异清单；rc 0 = 逐文件相同（或只差豁免字段），rc 1 = 有差异 / 命令本身失败，rc 2 = 用法错误。

反证（一个不会失败的检查不是证据）：tests/test_08_manifest.py 里用两个反例钉住它会真的报失败——
（a）输出带纳秒时间戳的文件；（b）同一份 manifest 写两次但--stamp 字段**不在**豁免清单里。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

DEFAULT_IGNORED_FIELDS = ("generated_at_utc",)


sha256_of = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def walk_files(root):
    """返回 {相对路径(正斜杠): 绝对路径}，按相对路径排序（输出才稳定）。"""
    found = {}
    for base, _dirs, files in os.walk(root):
        for name in files:
            absolute = os.path.join(base, name)
            relative = os.path.relpath(absolute, root).replace(os.sep, "/")
            found[relative] = absolute
    return dict(sorted(found.items()))


def drop_fields(value, fields):
    """递归去掉 JSON 里的豁免字段（写侧只在顶层写 generated_at_utc，但递归更稳）。"""
    if isinstance(value, dict):
        return {k: drop_fields(v, fields) for k, v in value.items() if k not in fields}
    if isinstance(value, list):
        return [drop_fields(v, fields) for v in value]
    return value


def canonical_json(path, fields):
    with open(path, "r", encoding="utf-8") as handle:
        parsed = json.load(handle)
    return json.dumps(drop_fields(parsed, fields), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def has_ignored_field(path, fields):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            parsed = json.load(handle)
    except (ValueError, UnicodeDecodeError, OSError):
        return False
    if not isinstance(parsed, dict):
        return False
    return any(field in parsed for field in fields)


def run_once(command, run_dir, run_number):
    rendered = [token.replace("{out}", run_dir).replace("{run}", str(run_number)) for token in command]
    process = subprocess.run(rendered, cwd=run_dir, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    return rendered, process


def main(argv=None):
    parser = argparse.ArgumentParser(description="run a command twice and compare every output file by sha256")
    parser.add_argument("--workdir", required=True, help="absolute directory that will hold run1/ and run2/")
    parser.add_argument("--ignore-json-field", action="append", default=None,
                        help="JSON field exempted from the comparison (default: generated_at_utc; repeatable)")
    parser.add_argument("--no-ignore-json-fields", action="store_true",
                        help="compare JSON files byte for byte (no exemption at all)")
    parser.add_argument("--clean", action="store_true", help="delete run1/run2 after a successful comparison")
    parser.add_argument("--timeout", type=float, default=900.0, help="per-run timeout in seconds")
    parser.add_argument("command", nargs=argparse.REMAINDER,
                        help="-- <command...> ; {out} and {run} are substituted per run")
    args = parser.parse_args(argv)

    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("[FAIL] no command given; usage: check_determinism.py --workdir <dir> -- <command...>",
              file=sys.stderr)
        return 2
    if not os.path.isabs(args.workdir):
        print("[FAIL] --workdir must be an absolute path (got %r)" % args.workdir, file=sys.stderr)
        return 2

    if args.no_ignore_json_fields:
        ignored = ()
    elif args.ignore_json_field:
        ignored = tuple(args.ignore_json_field)
    else:
        ignored = DEFAULT_IGNORED_FIELDS

    run_dirs = [os.path.join(args.workdir, "run1"), os.path.join(args.workdir, "run2")]
    for run_dir in run_dirs:
        shutil.rmtree(run_dir, ignore_errors=True)
        os.makedirs(run_dir)

    for index, run_dir in enumerate(run_dirs, start=1):
        rendered, process = run_once(command, run_dir, index)
        if process.returncode != 0:
            print("[FAIL] run %d exited with code %d: %s" % (index, process.returncode, " ".join(rendered)))
            print("       stdout: %s" % process.stdout.strip()[:2000])
            print("       stderr: %s" % process.stderr.strip()[:2000])
            return 1
        print("[INFO] run %d ok: %s (cwd %s)" % (index, " ".join(rendered), run_dir))

    tree_a = walk_files(run_dirs[0])
    tree_b = walk_files(run_dirs[1])

    differences = []
    ignored_notes = []
    identical = 0

    for relative in sorted(set(tree_a) | set(tree_b)):
        path_a = tree_a.get(relative)
        path_b = tree_b.get(relative)
        if path_a is None or path_b is None:
            side = "run2 only" if path_a is None else "run1 only"
            differences.append("%s: %s" % (relative, side))
            continue

        digest_a = sha256_of(path_a)
        digest_b = sha256_of(path_b)
        if digest_a == digest_b:
            identical += 1
            print("[OK]   %s sha256=%s" % (relative, digest_a))
            continue

        if ignored and relative.lower().endswith(".json"):
            try:
                canonical_a = canonical_json(path_a, ignored)
                canonical_b = canonical_json(path_b, ignored)
            except (ValueError, UnicodeDecodeError, OSError) as error:
                differences.append("%s: sha256 %s != %s (and it is not readable as JSON: %s)"
                                   % (relative, digest_a, digest_b, error))
                continue
            if canonical_a == canonical_b and has_ignored_field(path_a, ignored):
                identical += 1
                ignored_notes.append("%s: differs only in %s" % (relative, ", ".join(ignored)))
                print("[OK]   %s differs only in ignored JSON field(s) %s" % (relative, ", ".join(ignored)))
                continue
            differences.append("%s: sha256 %s != %s (no ignored JSON field can explain it)"
                               % (relative, digest_a, digest_b))
            continue

        differences.append("%s: sha256 %s != %s" % (relative, digest_a, digest_b))

    for note in ignored_notes:
        print("[INFO] %s (exempted: plan 6.1 requirement 1)" % note)

    if differences:
        print("[FAIL] %d file(s) differ between the two runs:" % len(differences))
        for line in differences:
            print("       %s" % line)
        return 1

    print("[OK] deterministic: %d file(s) identical (%d exempted field note(s))" % (identical, len(ignored_notes)))
    if args.clean:
        for run_dir in run_dirs:
            shutil.rmtree(run_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
