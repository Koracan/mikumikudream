#!/usr/bin/env python3
"""源码文本的四条卫生：注释里不许出现票号与文档指针，字符串字面量里不许出现 CJK，算子链路与读数装配上不许用
加号拼文本，闭集的文本取值不许在实现里写第二遍。

  <python> source_hygiene.py --staged [路径...]
  <python> source_hygiene.py --all [路径...]

不带选项时参数就是要点名的文件。退出码 0 = 干净；1 = 有命中（stdout 每行一条 path:line: 规则: 文本）；
2 = 跑不起来（参数互斥、没有 git、读不到文件），空输出与"什么都没读到"在读数上分不开，所以扫到的文件少于
下限就红。raw string 的正文四条都不看：那是数据，不在这些规则管的东西里；注释里的中文不管。

前两条判整棵 src/。规格文本是数据：它写出的名字归它自己，CJK 在那里是正事。后两条各有一张目录表：加号那条护着
已经迁干净的目录，闭集那条护着取值清单由名字表生成的目录。两张表各自推进，今天不一样长。仪器（自检与样机）
不在任何一张表里。

text-plus 判两种词法：加号紧挨着字符串或字符字面量（含加号在一行末、字面量在下一行的断行写法），以及 += 的
右边从字面量起头。它不判紧挨着的两个字面量——那是拼接，不是加号；也不判 operator+ 之类身边没有字面量的加号，
因为那不加文本；注释与 raw string 里的加号不是代码里的加号。

closed-set-literal 判两种词法：从 kX(params) 取来的局部量又拿去和字面量比较，以及参数声明（kX.required 或
kX.optional）的花括号取值清单里直接写字符串字面量。它不拿名字表里的词去比对整棵树：同一个词在不同地方是两件事，
"camera" 既是行类别、又是算子名、又是相机来源，那种判据分不开事实，会变噪音。所以它只认这两种带上了第二遍拼法的
形状。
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
SOURCE_SUFFIXES = (".c", ".cpp", ".cppm", ".h", ".hpp", ".vert", ".frag")

#: 唯一允许写 CJK 字面量的文件；表里多一行就是又开了一个洞。
ALLOWED_FILES = ("src/mmd/names.h",)

#: 扫到的文件少于这个数就红，免得扫了个空也算干净。
MIN_FILES_ALL = 50

#: 加号那条规则护着的目录：一片迁干净，就把那一片写进这里。
TEXT_PLUS_DIRS = (
    "src/bake/",
    "src/cli/",
    "src/core/",
    "src/cpu_render/",
    "src/eval/",
    "src/format/",
    "src/gpu_render/",
    "src/gui/",
    "src/host/",
    "src/io/",
    "src/launcher/",
    "src/operators/",
    "src/physics/",
    "src/report/",
    "src/runtime/",
    "src/session/",
)

#: 仪器是拿来看诊断的程序，不是产物：两条规则都不看它们。目录表按前缀命中，所以一条仪器路径若落在
#: 某张表的前缀底下，就得在这里点名，否则表会把它一并吞掉。
INSTRUMENT_DIRS = ("src/io/selftest/",)

#: 闭集那条规则护着的目录：取值清单从名字表来的地方。
CLOSED_SET_DIRS = ("src/operators/", "src/session/", "src/gui/")

BOUNDARY_DIRS = tuple(sorted(set(TEXT_PLUS_DIRS) | set(CLOSED_SET_DIRS)))

MIN_BOUNDARY_FILES_ALL = 20

BOUND_FROM_PARAM = re.compile(
    r"\b(?:const\s+)?(?:auto|std::string|std::string_view)\s+(\w+)\s*[\{=(]\s*"
    r"(k[A-Z]\w*)\s*\(\s*[\w.>-]+\s*\)")

DECLARED_PARAM = re.compile(r"\bk[A-Z]\w*\s*\.\s*(?:required|optional)\s*\(")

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
    return path.startswith("src/") and path.endswith(SOURCE_SUFFIXES)


def guarded(path, dirs):
    """这条规则管不管这个文件：目录表按前缀命中，仪器永远不在里面。"""
    return path.startswith(dirs) and not path.startswith(INSTRUMENT_DIRS)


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
    if guarded(path, BOUNDARY_DIRS):
        out.extend(boundary_problems(path, text))
    return out


def boundary_problems(path, text):
    spans = list(segments(text))
    view = code_view(text, spans)
    out = _plus_signs(text, view, spans) if guarded(path, TEXT_PLUS_DIRS) else []
    return out + (_second_spellings(text, view) if guarded(path, CLOSED_SET_DIRS) else [])


def code_view(text, spans):
    out = list(text)
    for kind, start, end in spans:
        if kind in (COMMENT, RAWSTRING):
            for at in range(start, end):
                if out[at] != "\n":
                    out[at] = " "
        elif kind in (STRING, CHAR):
            closed = end - start > 1 and text[end - 1] == text[start]
            for at in range(start + 1, end - 1 if closed else end):
                out[at] = " "
    return "".join(out)


def _after_space(view, at):
    while at < len(view) and view[at] in " \t\r\n":
        at += 1
    return at


def _before_space(view, at):
    while at >= 0 and view[at] in " \t\r\n":
        at -= 1
    return at


def _compact(text, start, end):
    return " ".join(text[start:end].split())


def _plus_signs(text, view, spans):
    opened = {start: end for kind, start, end in spans if kind in (STRING, CHAR)}
    closed = {end - 1: start for kind, start, end in spans if kind in (STRING, CHAR)}
    out = []
    told = set()
    for at, ch in enumerate(view):
        if ch != "+":
            continue
        appending = at + 1 < len(view) and view[at + 1] == "="
        right = opened.get(_after_space(view, at + 2 if appending else at + 1))
        left = closed.get(_before_space(view, at - 1))
        if right is None and left is None:
            continue
        line = line_of(text, at)
        if line in told:
            continue
        told.add(line)
        out.append((line, "text-plus",
                    _compact(text, at if left is None else left, at + 1 if right is None else right)))
    return out


def _second_spellings(text, view):
    out = []
    for found in BOUND_FROM_PARAM.finditer(view):
        bound = found.group(1)
        stop = view.find("\n}", found.end())
        scope = view[found.end():len(view) if stop < 0 else stop]
        for pattern in (r"\b" + bound + r"\b\s*[!=]=\s*\"\s*\"",
                        r"\"\s*\"\s*[!=]=\s*" + bound + r"\b"):
            for compare in re.finditer(pattern, scope):
                at = found.end() + compare.start()
                out.append((line_of(text, at), "closed-set-literal",
                            _compact(text, at, found.end() + compare.end()) + " (" + found.group(2) + ")"))
    for found in DECLARED_PARAM.finditer(view):
        for start, end in _argument_spans(view, found.end() - 1)[1:]:
            if not view[start:end].strip().startswith("{") or '"' not in view[start:end]:
                continue
            out.append((line_of(text, start), "closed-set-literal", "values " + _compact(text, start, end)))
    return out


def _argument_spans(view, open_at):
    spans = []
    depth = 0
    start = open_at + 1
    at = open_at
    while at < len(view):
        ch = view[at]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                spans.append((start, at))
                return spans
        elif ch == "," and depth == 1:
            spans.append((start, at))
            start = at + 1
        at += 1
    return spans


def git(*args, binary=False):
    return subprocess.run(("git",) + args, cwd=ROOT, capture_output=True, text=not binary)


def read_worktree(path):
    with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def read_staged(paths):
    if not paths:
        return {}
    request = "".join(":" + path + "\n" for path in paths).encode("utf-8")
    proc = subprocess.run(("git", "cat-file", "--batch"), cwd=ROOT, input=request, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("git cat-file --batch failed: %s" % proc.stderr.decode("utf-8", "replace").strip())
    data = proc.stdout
    at = 0
    out = {}
    for path in paths:
        line_end = data.find(b"\n", at)
        if line_end < 0:
            raise RuntimeError("cannot read the staged blob of %s: short cat-file answer" % path)
        header = data[at:line_end]
        at = line_end + 1
        parts = header.split(b" ")
        if len(parts) != 3 or parts[1] != b"blob":
            raise RuntimeError("cannot read the staged blob of %s: %s" % (path, header.decode("utf-8", "replace")))
        size = int(parts[2])
        out[path] = data[at:at + size].decode("utf-8", "replace")
        at += size + 1
    return out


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
        boundary = [path for path in sources if guarded(path, BOUNDARY_DIRS)]
        empty = []
        if whole_tree and len(sources) < MIN_FILES_ALL:
            empty.append("only %d source file(s) under src/ were found (this tree is not that small): "
                         "a scan that read nothing is not a clean tree" % len(sources))
        if whole_tree and len(boundary) < MIN_BOUNDARY_FILES_ALL:
            empty.append("only %d source file(s) under %s were found (the operator chain and the readings"
                         " assembly are more than that): a scan that read nothing is not a clean tree"
                         % (len(boundary), " or ".join(BOUNDARY_DIRS)))
        if empty:
            raise RuntimeError("; ".join(empty))
        staged_text = read_staged(scope) if mode == "staged" else {}
        hits = []
        for path in scope:
            text = staged_text[path] if mode == "staged" else read_worktree(path)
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
