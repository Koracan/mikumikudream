#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QML 对 backend 的每一次方法调用，在被调的那个 C++ 类上都得真能调用。

QML 是字符串：方法名拼错、或者方法存在却没 Q_INVOKABLE，编译、链接、moc 都不说话，只有那一刻真的执行到
那一行才在日志里留一句 "is not a function"。这条规则把那一行提前到 lint：src/gui/qml/*.qml 里每一处
backend.x.y(...) 与 backend.x(...) 都取出来，按 backend 的属性表（Q_PROPERTY 的 READ 与它返回的那个成员）
找到 y 所属的类，再要求 y 在这个类里是 Q_INVOKABLE、槽或信号。

  <python> scripts/lint/qml_calls.py --all [路径...]

不带选项时参数就是要点名的 .qml 文件（头文件与属性表照样读整棵 src/gui）。退出码 0 = 干净；1 = 有命中
（stdout 每行一条 path:line: 规则: 文本）；2 = 跑不起来（参数互斥、读不到文件、扫到的太少），空输出与
"什么都没读到"在读数上分不开。
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

#: backend 这一层与它手里的对象都住在这里：头文件是调用面的唯一来源，qml 是调用的唯一来源。
GUI = "src/gui"
QML = GUI + "/qml"

#: 扫到的少于这些数就红：目录搬走或改名时，读数不许悄悄变成"干净"。
MIN_QML_FILES = 10
MIN_CALLS = 30
MIN_OBJECTS = 5

#: 一个方法算"能调用"的三条来源；moc 把它们都塞进元对象，QML 分不出来，这里也一样。
CALLABLE = "Q_INVOKABLE|slots:|Q_SLOTS:|signals:|Q_SIGNALS:"

CLASS_START = re.compile(r"^class\s+(\w+)\b[^;]*\{")
PROPERTY = re.compile(r"Q_PROPERTY\(([^)]*)\)")
PROPERTY_PARTS = re.compile(r"^\s*([\w:]+)\s*\*?\s*(\w+)\s+READ\s+(\w+)")
INVOKABLE = re.compile(r"Q_INVOKABLE\s+[\w:<>,\s\*&]+?\b(\w+)\s*\(")
SECTION = re.compile(r"^\s*(?:(?:public|private|protected)\s+)?(slots|Q_SLOTS|signals|Q_SIGNALS)\s*:")
ACCESS = re.compile(r"^\s*(?:public|private|protected)\s*:")
DECLARATION = re.compile(r"\b(\w+)\s*\(")
ON_BACKEND = re.compile(r"backend\s*\.\s*(\w+)\s*\(")
ON_A_PROPERTY = re.compile(r"backend\s*\.\s*(\w+)\s*\.\s*(\w+)\s*\(")
RETURNED = re.compile(r"return\s+(\w+)")
MEMBER = re.compile(r"std::unique_ptr<\s*(\w+)\s*>\s*(\w+)\s*;|\b(\w+)\s*\*\s*(\w+)\s*;")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def gui_files(suffix):
    folder = os.path.join(ROOT, GUI)
    return sorted(GUI + "/" + name for name in os.listdir(folder) if name.endswith(suffix))


def classes_of(text):
    """一个头文件里的类名与类体；前置声明（没有 '{' 的那几行）不是类。"""
    out = {}
    lines = text.splitlines(True)
    at = 0
    while at < len(lines):
        found = CLASS_START.match(lines[at])
        if found is None:
            at += 1
            continue
        body = [lines[at]]
        at += 1
        while at < len(lines) and lines[at].rstrip() != "};":
            body.append(lines[at])
            at += 1
        if at < len(lines):
            body.append(lines[at])
            at += 1
        out[found.group(1)] = "".join(body)
    return out


def callables_of(body):
    """一个类上 QML 真能调用的名字：Q_INVOKABLE 的，加上槽与信号那两段里的。"""
    names = set(INVOKABLE.findall(body))
    section = ""
    pending = ""
    for line in body.splitlines():
        if SECTION.match(line):
            section = SECTION.match(line).group(1)
            pending = ""
            continue
        if ACCESS.match(line):
            section = ""
            pending = ""
            continue
        if not section:
            continue
        pending += " " + line.strip()
        for name in DECLARATION.findall(pending):
            if name not in ("if", "for", "while", "return"):
                names.add(name)
        pending = ""
    return names


def the_classes():
    every = {}
    for path in gui_files(".h"):
        for name, body in classes_of(read(path)).items():
            every[name] = callables_of(body)
    return every


def the_objects():
    """"backend 上每个对象属性 -> 它真正的那个类：类型写在 Q_PROPERTY 里，QObject * 的那两个顺着 READ 找成员。"""
    header = read(GUI + "/window.h")
    window = classes_of(header).get("MainWindow")
    if window is None:
        raise RuntimeError("src/gui/window.h carries no class MainWindow: the backend's own surface is not here")
    sources = header + read(GUI + "/window.cpp")
    objects = {}
    for one in PROPERTY.finditer(window):
        parts = PROPERTY_PARTS.match(one.group(1))
        if parts is None:
            continue
        kind, name, getter = parts.group(1), parts.group(2), parts.group(3)
        if kind == "QObject":
            body = ""
            for found in re.finditer(r"\b" + getter + r"\s*\([^)]*\)[^;{]*\{", sources):
                body = sources[found.end():found.end() + 400]
                break
            member = RETURNED.search(body)
            if member is None:
                continue
            for found in MEMBER.finditer(header):
                if member.group(1) in found.groups():
                    kind = found.group(1) or found.group(3)
                    break
        objects[name] = kind
    return objects


def without_comments(text):
    """QML 的注释换成空格（换行留住）：被注掉的那个调用不是调用，行号也还得对得上。"""
    out = list(text)
    at, size = 0, len(text)
    quote = ""
    while at < size:
        one = text[at]
        if quote:
            if one == "\\":
                at += 2
                continue
            if one == quote:
                quote = ""
            at += 1
            continue
        if one in "\"'":
            quote = one
            at += 1
            continue
        if one == "/" and at + 1 < size and text[at + 1] == "/":
            while at < size and text[at] != "\n":
                out[at] = " "
                at += 1
            continue
        if one == "/" and at + 1 < size and text[at + 1] == "*":
            while at < size and not (text[at] == "*" and at + 1 < size and text[at + 1] == "/"):
                if text[at] != "\n":
                    out[at] = " "
                at += 1
            for _ in range(2):
                if at < size:
                    out[at] = " "
                    at += 1
            continue
        at += 1
    return "".join(out)


def problems_of(path, text, classes, objects, invokable_on_window):
    """一份 QML 里每一处 backend 调用的判定：(行号, 规则, 文本)。"""
    out = []
    for found in ON_A_PROPERTY.finditer(text):
        holder, name = found.group(1), found.group(2)
        line = text.count("\n", 0, found.start()) + 1
        spelled = "backend." + holder + "." + name + "("
        if holder not in objects:
            out.append((line, "no-object", spelled + " -- the backend carries no object property '" + holder + "'"))
        elif objects[holder] not in classes:
            out.append((line, "no-class",
                        spelled + " -- '" + holder + "' is a " + objects[holder] +
                        ", whose header this scan does not read"))
        elif name not in classes[objects[holder]]:
            out.append((line, "not-callable",
                        spelled + " -- " + objects[holder] + "::" + name +
                        " is neither Q_INVOKABLE nor a slot nor a signal, so QML cannot call it"))
    for found in ON_BACKEND.finditer(text):
        name = found.group(1)
        if name not in invokable_on_window:
            line = text.count("\n", 0, found.start()) + 1
            out.append((line, "not-callable",
                        "backend." + name + "( -- MainWindow::" + name +
                        " is neither Q_INVOKABLE nor a slot nor a signal, so QML cannot call it"))
    return out


def qml_paths(mode, named):
    if named:
        return [path for path in named if path.endswith(".qml")]
    folder = os.path.join(ROOT, QML)
    try:
        names = sorted(name for name in os.listdir(folder) if name.endswith(".qml"))
    except OSError as problem:
        raise RuntimeError("cannot list " + QML + ": " + str(problem))
    return [QML + "/" + name for name in names]


def main(argv):
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--all", action="store_true", help="src/gui/qml 下的全部 .qml（读工作树）")
    parser.add_argument("paths", nargs="*", help="显式点名的 .qml 文件（不给 --all 时用）")
    args = parser.parse_args(argv)
    if args.all and args.paths:
        print("[lint] --all 与显式路径只能给一个", file=sys.stderr)
        return 2
    if not args.all and not args.paths:
        print("[lint] 要么 --all，要么点名几个 .qml", file=sys.stderr)
        return 2
    try:
        classes = the_classes()
        objects = the_objects()
        window = classes_of(read(GUI + "/window.h")).get("MainWindow")
        if window is None:
            raise RuntimeError("src/gui/window.h carries no class MainWindow: the backend's own surface is not here")
        invokable_on_window = callables_of(window)
        paths = qml_paths("all" if args.all else "", args.paths)
        if args.all and len(paths) < MIN_QML_FILES:
            raise RuntimeError("only %d .qml file(s) under %s were found (this scene is not that small): a scan"
                               " that read nothing is not a clean tree" % (len(paths), QML))
        if args.all and len(objects) < MIN_OBJECTS:
            raise RuntimeError("only %d propert%s of the backend were read (it carries more than that): a scan"
                               " that read nothing is not a clean tree"
                               % (len(objects), "y" if len(objects) == 1 else "ies"))
        calls = 0
        hits = []
        for path in paths:
            text = without_comments(read(path))
            calls += len(ON_A_PROPERTY.findall(text)) + len(ON_BACKEND.findall(text))
            for line, rule, said in problems_of(path, text, classes, objects, invokable_on_window):
                hits.append("%s:%d: %s: %s" % (path, line, rule, said))
    except RuntimeError as problem:
        print("[lint] %s" % problem, file=sys.stderr)
        return 2
    if args.all and calls < MIN_CALLS:
        print("[lint] only %d backend call(s) were found under %s (the scene makes more than that): a scan that"
              " matched nothing is not a clean tree" % (calls, QML), file=sys.stderr)
        return 2
    for one in hits:
        print(one)
    if hits:
        print("[lint] %d of %d backend call(s) under %s name something QML cannot call" % (len(hits), calls, QML),
              file=sys.stderr)
        return 1
    print("[lint] %d backend call(s) under %s, all of them callable" % (calls, QML), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
