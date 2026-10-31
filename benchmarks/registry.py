#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基准待测项的**声明与收集**：结构上扫出来，不靠 import 猜。

一次 bench 跑的是 `benchmarks/` 下各模块声明的**待测项**（item），不是一个手写的名单。
「谁有哪些待测项」这件事与 `tests/` 那边同一条先例：声明住在模块源码里，由 runner **读源码**
扫出来 —— 父进程一次都不 import 待测项模块，所以「收集」这一步永远便宜，也永远不会因为某个
模块 import 时起了窗口而付出代价。

一条声明长这样（模块源码里）：

    # BENCH-ITEM: read_only_widgets -- the live widget readings of the real window
    BENCH_ITEMS = (
        bench_item("read_only_widgets",
                   "one read-only named reading on the real window, read through one request",
                   '{"type": "run_script", "code": "import mmdm\\nresult = mmdm.invoke_operator(\'widgets\')[...]"}',
                   read_only_widgets),
    )

两半各自可判，所以「有标记没声明」「有声明没标记」「标记点的名字与声明里的名字对不上」都会红
（本文件的 declaration_problems()）：marker 只说「该问谁」，`BENCH_ITEMS` 才是那份声明。

**这里不跑任何产品代码**：名字、理由、逐字命令行都是从 AST 里读出来的字面量；真正跑的那一下
发生在 runner 派生的子进程里（`run_item()` 是那一半的约定名）。
"""
import ast
import io
import os
import tokenize

#: 模块源码里那一句「本模块声明基准待测项」的标记（注释形式，与 tests/ 那边 BLOCK-MODULE: 同族）。
#: 它只用来知道「该问谁」，所以 runner 不带任何名单表：没有这一句 = 不收这个模块，永远安全。
BENCH_ITEM_MARK = "BENCH-ITEM:"

#: 模块层那份声明的名字（与上面那句标记一一对应）。
BENCH_ITEMS_NAME = "BENCH_ITEMS"

#: 声明函数的约定名字（模块作者唯一要写的那个）。
BENCH_ITEM_FUNCTION = "bench_item"

#: 子进程里跑一条待测项的约定名：`run_item(<name>)` -> 那一条的读数。
BENCH_RUN_FUNCTION = "run_item"

#: 待测项住的那棵树（与 `tests/`、`tools/` 并列）。
BENCH_DIRNAME = "benchmarks"

#: runner 自己住在这个目录里；它们不带标记，所以不会被当成待测项模块。这一句是**陈述**，
#: 不是判据 —— 判据是「带标记的模块必须有声明、有声明的模块必须带标记」。
RUNNER_MODULES = ("registry.py", "run_bench.py")


def bench_item(name, why, command, run):
    """一条基准待测项的声明：短名 + 为什么它是一条读数 + 逐字命令行 + 跑它的那个函数。

    跑的那个函数是**对象引用**而不是字符串名册：改名 / 删函数会当场在这里炸（取不到属性就叫
    跑不了），而手写的字符串名册只会静默腐烂 —— 与 tests/run_all_plan.py 的块成员同一取法。
    """
    return {"name": name, "why": why, "command": command, "run": run}


def item_module_paths(root):
    """`<root>/benchmarks/` 下的那些 .py（**不含**子目录：待测项是这一棵里的模块，与 tests/ 同构）。"""
    directory = os.path.join(root, BENCH_DIRNAME)
    if not os.path.isdir(directory):
        return []
    found = []
    for name in sorted(os.listdir(directory)):
        if name.endswith(".py"):
            found.append(os.path.join(directory, name))
    return found


def marker_lines(text):
    """那一句 `BENCH-ITEM:` 标记在不在**注释**里 —— 「有标记没声明」那一半靠它被看见。

    这里扫的是 token 而不是 grep：正文里出现 "BENCH-ITEM:" 这个**字符串**（判据自己就有一份，
    本文件的常量也算）不算标记。用 grep 的话，一份**谈论**这套声明的模块会被当成声明了待测项
    却没有声明函数，判据把自己判红了。
    """
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    return [token.string.strip() for token in tokens
            if token.type == tokenize.COMMENT and BENCH_ITEM_MARK in token.string]


def marker_names(text):
    """标记里点的那些名字（`# BENCH-ITEM: <name> -- <它读哪一格>`）。"""
    names = []
    for line in marker_lines(text):
        _head, _, rest = line.partition(BENCH_ITEM_MARK)
        name = rest.strip().split(" ", 1)[0].strip().strip(",")
        if name:
            names.append(name)
    return names


def is_item_call(element):
    """这一项是不是一次 `bench_item(...)` 调用（`bench_item(...)` 与 `registry.bench_item(...)` 都算）。"""
    func = element.func
    if isinstance(func, ast.Name):
        return func.id == BENCH_ITEM_FUNCTION
    return isinstance(func, ast.Attribute) and func.attr == BENCH_ITEM_FUNCTION


def declared_items(text, module):
    """这个模块源码里声明的待测项（**不 import**：读的是 AST）。-> ([条目], [问题])。

    条目 = {name, why, command, where}；命令行为空 / 名字重复 / 形状不对都是这一层的结论，
    逐条点名，不抛给上层。
    """
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return None, ["%s: cannot be parsed (%s)" % (module, exc)]
    assignment = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id == BENCH_ITEMS_NAME:
            assignment = node
            break
    if assignment is None:
        return [], []
    if not isinstance(assignment.value, (ast.Tuple, ast.List)):
        return [], ["%s: %s is a %s, not a tuple of %s(...) calls"
                    % (module, BENCH_ITEMS_NAME, type(assignment.value).__name__,
                       BENCH_ITEM_FUNCTION)]
    items, problems, seen = [], [], {}
    for index, element in enumerate(assignment.value.elts):
        label = "%s: %s entry %d" % (module, BENCH_ITEMS_NAME, index + 1)
        if not isinstance(element, ast.Call) or not is_item_call(element):
            problems.append("%s: this entry is not a %s(...) call (write the short name, the"
                            " reason, the verbatim command line and the function that runs it)"
                            % (label, BENCH_ITEM_FUNCTION))
            continue
        fields = {}
        for key, position in (("name", 0), ("why", 1), ("command", 2)):
            if len(element.args) <= position:
                problems.append("%s: argument %d (%s) is missing" % (label, position + 1, key))
                fields[key] = None
                continue
            argument = element.args[position]
            if not isinstance(argument, ast.Constant) or not isinstance(argument.value, str):
                problems.append("%s: argument %d (%s) is not a string literal: it has to be spelled"
                                " out in the source, because the collection reads the declaration"
                                " without importing this module" % (label, position + 1, key))
                fields[key] = None
                continue
            fields[key] = argument.value
        if len(element.args) > 3 and not (isinstance(element.args[3], ast.Name)
                                          or isinstance(element.args[3], ast.Attribute)):
            problems.append("%s: argument 4 is not a function reference (write the function that"
                            " runs this item, not a hand-written name)" % label)
        if not fields.get("name") or not fields["name"].strip():
            problems.append("%s: its name is empty (it is the public subject of the result file)"
                            % label)
            continue
        if fields["name"] in seen:
            problems.append("%s: the name %r is also used by %s (an item name is the key of the"
                            " result file, so it has to be unique in this module)"
                            % (label, fields["name"], seen[fields["name"]]))
            continue
        seen[fields["name"]] = label
        items.append({"name": fields["name"], "why": fields.get("why") or "",
                      "command": fields.get("command") or "",
                      "where": "%s:%d" % (module, element.lineno)})
    return items, problems


def registry_problems(items):
    """整张登记表的问题：条目名全局唯一、理由非空、命令行非空。"""
    problems, seen = [], {}
    for module in sorted(items):
        for item in items[module]:
            label = "%s: %s" % (module, item["name"])
            if item["name"] in seen:
                problems.append("%s: that item name is also used by %s (an item name is the key"
                                " of the result file, so it has to be unique across the whole"
                                " registry)" % (label, seen[item["name"]]))
            seen[item["name"]] = module
            if not str(item["why"] or "").strip():
                problems.append("%s: its reason is empty (every item has to say which cell of"
                                " the product it reads)" % label)
            if not str(item["command"] or "").strip():
                problems.append("%s: its command line is empty (every item carries the verbatim"
                                " command line it ran)" % label)
    return problems


def declaration_problems(root):
    """这一棵树的声明问题（收集 + 整张登记表）。空表 = 可以收。"""
    items, problems = collect(root)
    return problems + registry_problems(items)


def collect(root):
    """走一遍那棵树 -> ({模块: [条目]}, [问题])。**一次 import 都没有。**

    两半各自可判：标记说了要问、`BENCH_ITEMS` 给出了那份声明；缺任何一半都点名。
    """
    items, problems = {}, []
    for path in item_module_paths(root):
        module = os.path.splitext(os.path.basename(path))[0]
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        marked = marker_names(text)
        declared, found = declared_items(text, module)
        if found:
            problems.extend(found)
        if not marked and not declared:
            continue
        if marked and not declared:
            problems.append("%s: its source carries the %s marker but there is no %s to ask"
                            " (the marker names a declaration that is not there)"
                            % (module, BENCH_ITEM_MARK, BENCH_ITEMS_NAME))
            continue
        if declared and not marked:
            problems.append("%s: its source declares %s but it carries no %s marker, so nothing"
                            " would ever ask it (the marker is what tells the runner to look)"
                            % (module, BENCH_ITEMS_NAME, BENCH_ITEM_MARK))
            continue
        if sorted(marked) != sorted(item["name"] for item in declared):
            problems.append("%s: the marker names %s while %s declares %s (the two halves of the"
                            " declaration drifted apart)"
                            % (module, ", ".join(sorted(marked)) or "(nothing)",
                               BENCH_ITEMS_NAME,
                               ", ".join(sorted(item["name"] for item in declared))
                               or "(nothing)"))
            continue
        if not declared:
            problems.append("%s: its %s came back empty (a module that declares items has to"
                            " declare at least one)" % (module, BENCH_ITEMS_NAME))
            continue
        items[module] = declared
    return items, problems


def collected_items(root):
    """收集到的全部待测项（按模块、再按条目顺序）：[{"module", "name", "why", "command", "where"}]。"""
    items, problems = collect(root)
    collected = []
    for module in sorted(items):
        for item in items[module]:
            collected.append(dict(item, module=module))
    return collected, items, problems
