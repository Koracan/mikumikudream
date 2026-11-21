#!/usr/bin/env python3
"""源码文本的两条卫生：注释里不许出现票号与文档指针，字符串字面量里不许出现 CJK。

  <python> source_hygiene.py --staged [路径...]
  <python> source_hygiene.py --all [路径...]

不带选项时参数就是要点名的文件。退出码 0 = 干净；1 = 有命中（stdout 每行一条 path:line: 规则: 文本）；
2 = 跑不起来（参数互斥、没有 git、读不到文件），空输出与"什么都没读到"在读数上分不开。
raw string 的正文两条都不看：那是数据，不在这两条规则管的东西里；注释里的中文不管。
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

#: 参与规则的后缀：.c 与 .hpp 也算。着色器源（.vert / .frag）按文件扫，不靠 C++ 的 raw string 把它们藏起来：
#: 两条规则对它们都成立，而它们的注释是中文——中文注释合法，纳入不花任何代价。
SOURCE_SUFFIXES = (".c", ".cpp", ".h", ".hpp", ".vert", ".frag")

#: 规格文本不是源码，但里面的字面量同样按词法判。
SPEC_ROOT = "fixtures/specs"
SPEC_SUFFIXES = (".spec",)

#: 唯一允许写 CJK 字面量的文件；表里多一行就是又开了一个洞。
ALLOWED_FILES = ("src/mmd/names.h",)

#: 扫到的文件少于这个数就红，免得扫了个空也算干净。
MIN_FILES_ALL = 50

#: 规格那一片的下界：目录搬走或后缀改名时，读数不许悄悄变成"干净"。
MIN_SPEC_FILES_ALL = 1

#: 仓里 CJK 的唯一定义：哪一个码点算中日韩，只有这一处说。
CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u2eff\u3000-\u303f\u3040-\u30ff\u3100-\u318f"
    "\u31f0-\u31ff\u3200-\u32ff\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f"
    "\uac00-\ud7af\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef\U00020000-\U0002fa1f]")

MARK = re.compile(
    "\u7968\\s*[0-9A-Za-z/]*|ADR[-\\s]*[0-9]*|docs/|[.]scratch|\u00a7\\s*[0-9]+"
    "|GLOSSARY(-MAP)?[.]md|\u672c\u8f6e|\u4e0a\u4e00\u8f6e|\u5f53\u5e74|\u5f53\u65f6|\u90a3\u4e00\u8f6e")

CODE, COMMENT, STRING, RAWSTRING, CHAR = "code", "comment", "string", "rawstring", "char"


def in_scope(path):

    if path.startswith("src/") and path.endswith(SOURCE_SUFFIXES):
        return True
    return path.startswith(SPEC_ROOT + "/") and path.endswith(SPEC_SUFFIXES)


def segments(text):
    """-> (kind, start, end)；没在行内收尾的字面量停在行尾，只影响这一行的判定。"""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            end = text.find("\n", i)
            end = n if end < 0 else end
            yield COMMENT, i, end
            i = end
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            yield COMMENT, i, end
            i = end
            continue
        raw = _raw_string_end(text, i)
        if raw is not None:
            yield RAWSTRING, i, raw
            i = raw
            continue
        if ch in "\"'":
            end = _literal_end(text, i, ch)
            yield (STRING if ch == '"' else CHAR), i, end
            i = end
            continue
        start = i
        i = _code_end(text, i)
        if i == start:
            i += 1
        yield CODE, start, i


def _raw_string_end(text, i):
    if text[i] != "R" or i + 1 >= len(text) or text[i + 1] != '"':
        return None
    if i and (text[i - 1].isalnum() or text[i - 1] == "_"):
        return None
    open_at = text.find("(", i + 2)
    if open_at < 0:
        return None
    delim = text[i + 2:open_at]
    if '"' in delim or len(delim) > 16:
        return None
    close = ")" + delim + '"'
    end = text.find(close, open_at + 1)
    return len(text) if end < 0 else end + len(close)


def _literal_end(text, i, quote):
    j, n = i + 1, len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == quote:
            return j + 1
        if c == "\n":
            return j
        j += 1
    return n


def _code_end(text, i):
    n = len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            return i
        if c == "/" and i + 1 < n and text[i + 1] in "/*":
            return i
        if _raw_string_end(text, i) is not None:
            return i
        i += 1
    return i


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def problems_of(path, text):
    """一条文件的几条规则的命中：(行号, 规则名, 文本)。"""
    out = []
    exempt = path in ALLOWED_FILES
    for kind, start, end in segments(text):
        body = text[start:end]
        if kind == COMMENT:
            for match in MARK.finditer(body):
                out.append((line_of(text, start + match.start()), "comment", match.group(0)))
        elif kind == STRING and not exempt:
            match = CJK.search(body)
            if match:
                window = body[max(0, match.start() - 12):match.start() + 13].replace("\n", " ")
                out.append((line_of(text, start + match.start()), "cjk-literal", window))
    return out


def git(*args, binary=False):
    return subprocess.run(("git",) + args, cwd=ROOT, capture_output=True, text=not binary)


def read_worktree(path):
    with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def read_staged(path):
    proc = git("cat-file", "blob", ":" + path, binary=True)
    if proc.returncode != 0:
        raise RuntimeError("cannot read the staged blob of %s: %s" % (path, proc.stderr.decode("utf-8", "replace")))
    return proc.stdout.decode("utf-8", "replace")


def files_from_git(mode):
    args = ("diff", "--cached", "--name-only", "--diff-filter=ACMR") if mode == "staged" else ("ls-files", "--cached", "--others", "--exclude-standard")
    proc = git(*args)
    if proc.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), proc.stderr.strip()))
    return proc.stdout.splitlines()


def main(argv):
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--staged", action="store_true", help="这次提交里 src/ 的文件（读暂存 blob）")
    parser.add_argument("--all", action="store_true", help="src/ 下被追踪与新增的全部文件（读工作树）")
    parser.add_argument("paths", nargs="*", help="显式点名的文件（不给 --staged / --all 时用）")
    args = parser.parse_args(argv)
    if args.staged and args.all:
        print("[lint] --staged 与 --all 只能给一个", file=sys.stderr)
        return 2
    mode = "staged" if args.staged else ("all" if args.all else "")

    try:
        wanted = args.paths if args.paths else (files_from_git(mode) if mode else [])
        scope = [path for path in wanted
                 if in_scope(path) and (mode == "staged" or os.path.isfile(os.path.join(ROOT, path)))]
        whole_tree = mode == "all" and not args.paths
        sources = [path for path in scope if path.startswith("src/")]
        specs = [path for path in scope if path.startswith(SPEC_ROOT + "/")]
        if whole_tree and len(sources) < MIN_FILES_ALL:
            raise RuntimeError("only %d source file(s) under src/ were found (this tree is not that small): "
                               "a scan that read nothing is not a clean tree" % len(sources))
        if whole_tree and len(specs) < MIN_SPEC_FILES_ALL:
            raise RuntimeError("only %d spec file(s) under %s/ were found (the spec directory is part of this "
                               "repository): a scan that read nothing is not a clean tree"
                               % (len(specs), SPEC_ROOT))
        hits = []
        for path in scope:
            text = read_staged(path) if mode == "staged" else read_worktree(path)
            for line, rule, detail in problems_of(path, text):
                hits.append("%s:%d: %s: %s" % (path, line, rule, detail))
    except (OSError, RuntimeError) as error:
        print("[lint] %s" % error, file=sys.stderr)
        return 2

    if not hits:
        return 0
    print("[lint] %d hit(s) in %d file(s):" % (len(hits), len({hit.split(":", 1)[0] for hit in hits})),
          file=sys.stderr)
    for hit in hits:
        print(hit)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
