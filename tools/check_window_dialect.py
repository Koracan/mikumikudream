#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The window-op verb dialect and the probe's own entry are gone: this tool reports the shapes that say so.

保险起见先说清楚它为什么是一个工具而不是一条判据：判据不许打开 src/ 下的文本（test-disciplines §7），
而"那套符号一个不剩"正是源码逐字的事实。装成工具、判据读工具的结论，是仓库里已经有的形状
（tools/check_cjk_literals.py、tools/check_recorded_bytes_eol.py 都是这么做的）。

它判三件事，各自点名 file:line：

1. 调用点：tests/ tools/ scripts/ mise-tasks/ 与 docs/ 里没有一处把 --op 交给 python 这个入口
   （唯一能驱动一扇窗口的入口，它的参数面里没有 --op）。
   Python 的认法：同一个表达式里同时点着那个入口（字面量或它那个模块级常量）与 "--op" 字面量；
   或者给一个"装这个入口 argv 的列表"追加 "--op"。docs 的认法是同一行里同时出现两者。
2. 调用点：没有一处把退役的入口名 window_probe 交给一次调用 —— 它已经不在入口表里，拿它来调用只会
   拿到"没有这个入口"。认法与上一条同形：那个名字（字面量或模块级常量）出现在一次调用的参数里。
3. 源码：src/ 下没有那套符号与那两个文件。

每一处命中要么被 EXEMPTIONS 具名认领（并写出理由），要么就是红。EXEMPTIONS 双向判：一条今天什么都
不覆盖的豁免也是红（陈旧的通行证）。

用法：python tools/check_window_dialect.py [--root <tree>]
   rc=0 干净；rc=1 有命中；rc=2 扫不了（参数不对 / 树不在）
"""
import argparse
import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 唯一能驱动一扇窗口的那个入口（它的参数面里没有 --op：那套动词串已经退役）。
THE_ENTRY = "python"
RETIRED_INPUT = "--op"
#: 退役的入口名：它从入口表里消失了，把它的名字交给一次调用只会拿到"没有这个入口"。
REMOVED_ENTRY = "window_probe"

#: 扫描面：报文件清单的人与读它的人看的是同一份（--surface 把它印出来）。
CALL_SITE_ROOTS = ("tests", "tools", "benchmarks", "scripts", "mise-tasks", "docs")
SOURCE_ROOT = "src"
#: 这一份自己不是调用点：这两个名字是它判的题目，它当然要把它们写下来。
SELF = "tools/check_window_dialect.py"

#: 那套方言在源码里的全部名字。
DIALECT_NAMES = ("WindowOpKind", "WindowOp", "parse_window_op", "window_op_grammar", "run_window_op",
                 "check_window_op", "run_the_operations_through_the_window")
DIALECT_FILES = ("src/gui/window_op_dialect.h", "src/gui/window_op_dialect.cpp")
DIALECT_NAME = re.compile(r"\b(" + "|".join(DIALECT_NAMES) + r")\b")

#: 每一处豁免：谁（文件 + 函数；模块级写 "<module>"）可以真的把 --op 或那个退役的入口名交出去，以及为什么。
EXEMPTIONS = {
    ("tests/test_59_window_wiring.py",
     "FailurePathsTest.test_the_retired_dialect_is_refused_by_name"):
        "the refusal arm: --op is handed in on purpose, to prove the entry refuses it by name",
    ("tests/test_87_gui_entries.py",
     "TheInjectionVerbsLiveBehindAnInternalEntryTest.test_the_retired_input_is_refused_by_name_and_points_at_the_one_input"):
        "the refusal arm: --op is handed in on purpose, to prove the entry refuses it by name",
    ("tests/test_186_the_probe_takes_a_script.py",
     "TheEntryHelpFollowsTheInputTest.test_the_retired_input_is_refused_by_name"):
        "the refusal arm: --op is handed in on purpose, to prove the entry refuses it by name",
    ("tests/test_188_the_probe_is_the_python_entry.py",
     "TheRemovedEntryNameIsNotAnEntryTest.setUpClass"):
        "the refusal arm: the removed entry name is handed in on purpose, to prove the front end answers"
        " 'no entry named' instead of running something",
    ("tests/test_184_the_window_takes_input_and_acts.py",
     "TheWindowDoesTheSameThingAsBeforeTest.arm_problems"):
        "the baseline arm: the frozen binary from before this change only speaks the old entry name and --op",
    ("tests/test_184_the_window_takes_input_and_acts.py",
     "TheWindowDoesTheSameThingAsBeforeTest.test_the_named_refusals_end_the_same_way"):
        "the baseline arm of the refusals: the frozen binary only speaks the old entry name and --op",
    ("tests/test_186_the_probe_takes_a_script.py", "run_the_frozen_op_arm"):
        "the baseline arm: the frozen binary from before this change only speaks the old entry name and --op",
}


class ScanFailed(Exception):
    pass


def python_files(root):
    for base in CALL_SITE_ROOTS:
        folder = os.path.join(root, base)
        if not os.path.isdir(folder):
            continue
        for walked, _folders, names in os.walk(folder):
            for name in sorted(names):
                if name.endswith(".py"):
                    yield os.path.join(walked, name)


def markdown_files(root):
    for base in CALL_SITE_ROOTS:
        folder = os.path.join(root, base)
        if not os.path.isdir(folder):
            continue
        for walked, _folders, names in os.walk(folder):
            for name in sorted(names):
                if name.endswith(".md"):
                    yield os.path.join(walked, name)


def assigned_names(tree, word):
    """模块级上被赋成某个入口名的常量（PROBE_ENTRY = "python" 这种）。"""
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not isinstance(node.value, ast.Constant) or node.value.value != word:
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                names.add(target.id)
    return names


def mentions(node, word, constants):
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and child.value == word:
            return True
        if isinstance(child, ast.Name) and child.id in constants:
            return True
    return False


def op_literals(node):
    return [child for child in ast.walk(node)
            if isinstance(child, ast.Constant) and child.value == RETIRED_INPUT]


def is_a_judgement(call):
    """判词里的那个字符串说的是"拒绝里不许出现 --op"，那不是把 --op 交出去。"""
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr.startswith("assert"):
        return True
    return isinstance(func, ast.Name) and func.id.startswith("assert")


def function_hits(nodes, entry_names, removed_names):
    """一个作用域里的命中：[(line, what)]。nodes 是这个作用域自己的语句（不进嵌套的 def / class）。"""
    hits = []
    entry_argv = set()
    for node in nodes:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Tuple)) and \
                mentions(node.value, THE_ENTRY, entry_names):
            entry_argv.update(target.id for target in node.targets if isinstance(target, ast.Name))
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Tuple)) and \
                mentions(node.value, REMOVED_ENTRY, removed_names):
            hits.append((node.lineno, "an argv that hands the removed entry name %s in" % REMOVED_ENTRY))
    for node in nodes:
        if isinstance(node, ast.Call) and not is_a_judgement(node):
            if mentions(node, THE_ENTRY, entry_names):
                hits.extend((literal.lineno, "a call that hands %s to %s" % (RETIRED_INPUT, THE_ENTRY))
                            for literal in op_literals(node))
            if mentions(node, REMOVED_ENTRY, removed_names):
                hits.append((node.lineno, "a call that hands the removed entry name %s in" % REMOVED_ENTRY))
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and \
                node.target.id in entry_argv:
            hits.extend((literal.lineno, "a %s appended to the argv of %s" % (RETIRED_INPUT, THE_ENTRY))
                        for literal in op_literals(node.value))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and \
                isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "append" and \
                isinstance(node.value.func.value, ast.Name) and node.value.func.value.id in entry_argv:
            hits.extend((literal.lineno, "a %s appended to the argv of %s" % (RETIRED_INPUT, THE_ENTRY))
                        for argument in node.value.args for literal in op_literals(argument))
    return hits


def scope_name(stack):
    return ".".join(stack) if stack else "<module>"


def own_nodes(scope):
    """scope 自己的节点：控制流里的一路下降，但不进嵌套的 def / class（那是它们自己的作用域）。"""
    out = []
    pending = list(ast.iter_child_nodes(scope))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        out.append(node)
        pending.extend(ast.iter_child_nodes(node))
    return out


def nested_scopes(scope):
    found = []
    pending = list(ast.iter_child_nodes(scope))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append(node)
            continue
        pending.extend(ast.iter_child_nodes(node))
    return found


def python_call_sites(path, tree, entry_names, removed_names):
    hits = []

    def walk(scope, stack):
        for line in function_hits(own_nodes(scope), entry_names, removed_names):
            hits.append((path, line[0], line[1], scope_name(stack)))
        for child in nested_scopes(scope):
            walk(child, stack + [child.name])

    walk(tree, [])
    return hits


def markdown_call_sites(path, text):
    hits = []
    for number, line in enumerate(text.splitlines(), start=1):
        if REMOVED_ENTRY in line:
            hits.append((path, number, "a line that names the removed entry %s" % REMOVED_ENTRY, "<markdown>"))
        elif THE_ENTRY in line and RETIRED_INPUT in line:
            hits.append((path, number, "a line that names %s and %s" % (THE_ENTRY, RETIRED_INPUT), "<markdown>"))
    return hits


def call_site_hits(root):
    hits = []
    for path in python_files(root):
        if os.path.relpath(path, root).replace(os.sep, "/") == SELF:
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            raise ScanFailed("cannot read %s: %s" % (path, exc))
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError as exc:
            raise ScanFailed("cannot parse %s: %s" % (path, exc))
        hits.extend(python_call_sites(os.path.relpath(path, root).replace(os.sep, "/"), tree,
                                      assigned_names(tree, THE_ENTRY), assigned_names(tree, REMOVED_ENTRY)))
    for path in markdown_files(root):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            raise ScanFailed("cannot read %s: %s" % (path, exc))
        hits.extend(markdown_call_sites(os.path.relpath(path, root).replace(os.sep, "/"), text))
    return hits


def source_hits(root):
    hits = []
    for relative in DIALECT_FILES:
        if os.path.isfile(os.path.join(root, relative)):
            hits.append((relative, 0, "the dialect file is still there", "<file>"))
    source = os.path.join(root, SOURCE_ROOT)
    if not os.path.isdir(source):
        return hits
    for walked, _folders, names in os.walk(source):
        for name in sorted(names):
            if not name.endswith((".h", ".hpp", ".c", ".cpp", ".cc")):
                continue
            path = os.path.join(walked, name)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            except OSError as exc:
                raise ScanFailed("cannot read %s: %s" % (path, exc))
            for number, line in enumerate(text.splitlines(), start=1):
                for match in DIALECT_NAME.finditer(line):
                    hits.append((os.path.relpath(path, root).replace(os.sep, "/"), number,
                                 "the dialect symbol %s is still here" % match.group(1), "<source>"))
    return hits


def problems(hits):
    problems = []
    used = set()
    for path, line, what, function in hits:
        key = (path, function)
        if key in EXEMPTIONS:
            used.add(key)
            continue
        where = "%s:%d" % (path, line) if line else path
        problems.append("%s: %s (%s)" % (where, what, function))
    for key in sorted(set(EXEMPTIONS) - used):
        problems.append("%s: %s is registered as an exemption and covers nothing any more (a stale pass)"
                        % (key[0], key[1]))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="the window-op verb dialect and the probe's own entry are gone: call sites that still hand"
                    " --op to %s, call sites that still hand the removed entry name %s in, and the dialect"
                    " symbols left under src/ (it decides nothing else)" % (THE_ENTRY, REMOVED_ENTRY))
    parser.add_argument("--root", default=ROOT, help="the tree to scan (default: this repository)")
    parser.add_argument("--surface", action="store_true", help="print the scan surface and exit")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        sys.stderr.write("[FAIL] the tree to scan is not there: %s\n" % root)
        return 2
    if args.surface:
        print("[SURFACE] call sites: %s (.py and .md)" % ", ".join(CALL_SITE_ROOTS))
        print("[SURFACE] the entry: %s (it takes no %s)" % (THE_ENTRY, RETIRED_INPUT))
        print("[SURFACE] the removed entry name: %s" % REMOVED_ENTRY)
        print("[SURFACE] source: %s (*.h/*.hpp/*.c/*.cpp/*.cc), plus %s" % (SOURCE_ROOT, ", ".join(DIALECT_FILES)))
        print("[SURFACE] forbidden in source: %s" % ", ".join(DIALECT_NAMES))
        print("[SURFACE] exemptions: %d (each one has to cover something)" % len(EXEMPTIONS))
        return 0
    try:
        hits = call_site_hits(root) + source_hits(root)
    except ScanFailed as exc:
        sys.stderr.write("[FAIL] the dialect scan could not run: %s\n" % exc)
        return 2
    found = problems(hits)
    for problem in found:
        print("[FAIL] %s" % problem)
    registered = [hit for hit in hits if (hit[0], hit[3]) in EXEMPTIONS]
    print("[SCAN] %d hit(s), %d of them registered, %d problem(s)"
          % (len(hits), len(registered), len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
