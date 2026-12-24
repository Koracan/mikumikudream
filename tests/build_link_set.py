#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""链接集合的读法：谁编译了哪份源码、谁链了哪个库、哪个头文件被哪些目标读到。

读数只来自构建产物，不打开源码；空读数不是跳过，而是红并点名找过的路径。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_graph  # noqa: E402

BUILD_DIR = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
GRAPH = os.path.join(BUILD_DIR, "build.ninja")

SOURCE_SUFFIXES = (".cpp", ".cppm", ".c", ".cc")
IS_WINDOWS = os.name == "nt"
#  器物与静态库的后缀是平台的事实：MSVC 出 .obj / name.lib，ELF 出 .o / libname.a。
OBJECT_SUFFIX = ".obj" if IS_WINDOWS else ".o"
LIBRARY_SUFFIX = ".lib" if IS_WINDOWS else ".a"
LIBRARY_PREFIX = "" if IS_WINDOWS else "lib"
TARGET_DIR_MARK = "cmakefiles\\"


def library_file(target):
    """CMake 目标名 -> 链接行上那个文件叫什么（mmdm_bake 在 Windows 上是 mmdm_bake.lib，在 Linux 上是 libmmdm_bake.a）。"""
    return LIBRARY_PREFIX + target + LIBRARY_SUFFIX


def logical_lines(text):
    buffer = ""
    for raw in (text or "").splitlines():
        if raw.endswith("$"):
            buffer += raw[:-1]
            continue
        yield buffer + raw
        buffer = ""
    if buffer:
        yield buffer


def unescape(token):
    out = []
    index = 0
    while index < len(token):
        char = token[index]
        if char == "$" and index + 1 < len(token):
            following = token[index + 1]
            if following == "$":
                out.append("$")
                index += 2
                continue
            if following == ":":
                out.append(":")
                index += 2
                continue
            if following in " \t":
                out.append(following)
                index += 2
                continue
            if following == "#":
                out.append("#")
                index += 2
                continue
        out.append(char)
        index += 1
    return "".join(out)


def key(path):
    return os.path.normcase(os.path.normpath(path))


def ninja_escape(path):
    return path.replace("$", "$$").replace(":", "$:").replace(" ", "$ ")


def relative(path):
    """绝对路径（含 ninja 里那种带盘符的）-> 相对仓库根的那一段；不在树里就原样返回。"""
    text = path.replace("/", os.sep)
    if not os.path.isabs(text):
        return text.replace(os.sep, "/")
    base = key(ROOT) + os.sep
    if key(text).startswith(base):
        return text[len(base):].replace(os.sep, "/")
    return text


def target_of_object(object_path):
    lowered = object_path.replace("/", "\\").lower()
    at = lowered.find(TARGET_DIR_MARK)
    if at < 0:
        return ""
    tail = object_path.replace("/", "\\")[at + len(TARGET_DIR_MARK):]
    name = tail.split("\\")[0]
    return name[:-4] if name.lower().endswith(".dir") else name


def split_rule_line(line):
    outputs, separator, rest = line[len("build "):].partition(":")
    if not separator:
        return None
    rule, _space, tail = rest.strip().partition(" ")
    halves = tail.split("||")
    order = halves[1].split() if len(halves) > 1 else []
    head = halves[0]
    explicit_text, _, implicit_text = head.partition("|")
    return ([unescape(token) for token in outputs.split()],
            rule.strip(),
            [unescape(token) for token in explicit_text.split()],
            [unescape(token) for token in implicit_text.split()],
            [unescape(token) for token in order])


class LinkSet(object):
    """一次构建的链接集合：目标 -> 它编译的器物 / 它链的库，器物 -> 它由哪份源码编出来。"""

    def __init__(self, text, build_dir, objects, targets, executables, dependencies=None, modules=None):
        self.text = text
        self.build_dir = build_dir
        self.objects = objects
        self.targets = targets
        self.executables = executables
        self._dependencies = dependencies
        self._modules = modules

    @classmethod
    def parse(cls, text, build_dir=None, dependencies=None, modules=None):
        build_dir = build_dir or BUILD_DIR
        objects = {}
        targets = {}
        executables = {}
        for line in logical_lines(text):
            if not line.startswith("build "):
                continue
            parsed = split_rule_line(line)
            if parsed is None:
                continue
            outputs, rule, explicit, implicit, order = parsed
            if not outputs:
                continue
            output = os.path.join(build_dir, outputs[0].replace("/", os.sep))
            if rule.startswith("CXX_COMPILER__"):
                sources = [item for item in explicit if item.lower().endswith(SOURCE_SUFFIXES)]
                target = target_of_object(outputs[0])
                if sources and target:
                    objects[key(output)] = {"target": target, "source": os.path.join(build_dir, sources[0])}
                continue
            name = os.path.basename(output)
            members = {key(os.path.join(build_dir, item.replace("/", os.sep)))
                       for item in explicit if item.lower().endswith(OBJECT_SUFFIX)}
            libraries = [os.path.basename(item) for item in explicit + implicit + order
                         if item.lower().endswith(LIBRARY_SUFFIX)]
            if "STATIC_LIBRARY_LINKER" in rule:
                entry = targets.setdefault(name, {"kind": "library", "objects": set(), "libraries": []})
            elif "EXECUTABLE_LINKER" in rule:
                entry = executables.setdefault(name, {"kind": "executable", "objects": set(), "libraries": []})
            else:
                continue
            entry["objects"] |= members
            if libraries:
                entry["libraries"] = libraries
        return cls(text, build_dir, objects, targets, executables, dependencies, modules)

    @classmethod
    def read(cls, build_dir=None):
        path = os.path.join(build_dir or BUILD_DIR, "build.ninja")
        if not os.path.isfile(path):
            raise AssertionError("%s is not on disk: the build graph is the evidence and this machine has none"
                                 " (run mise run build first -- that is not a skip, it is a missing criterion)"
                                 % path)
        with open(path, encoding="utf-8", errors="replace") as handle:
            return cls.parse(handle.read(), build_dir or BUILD_DIR)

    def copy(self, text=None, objects=None, targets=None, executables=None, dependencies=None, modules=None):
        def cloned(table):
            return {name: dict(entry, objects=set(entry["objects"]), libraries=list(entry["libraries"]))
                    for name, entry in (table or {}).items()}

        def cloned_objects(table):
            return {name: dict(entry) for name, entry in (table or {}).items()}

        return LinkSet(self.text if text is None else text, self.build_dir,
                       cloned_objects(objects if objects is not None else self.objects),
                       cloned(targets if targets is not None else self.targets),
                       cloned(executables if executables is not None else self.executables),
                       dependencies if dependencies is not None else self._dependencies,
                       modules if modules is not None else self._modules)

    def with_extra_lines(self, lines):
        extra = "\n" + "\n".join(["# injected by a counter-proof"] + list(lines)) + "\n"
        return LinkSet.parse(self.text + extra, self.build_dir, self._dependencies, self._modules)

    def with_extra_unit(self, source, target):
        unit = source if os.path.isabs(source) else os.path.join(ROOT, source.replace("/", os.sep))
        return self.with_extra_lines([
            "build probe\\%s\\CMakeFiles\\%s.dir\\%s.obj: CXX_COMPILER__%s_unscanned_Release %s"
            % (target, target, os.path.basename(unit), target, ninja_escape(unit)),
        ])

    def with_extra_include(self, source, header):
        wanted = key(os.path.join(ROOT, source.replace("/", os.sep)))
        if os.path.isabs(source):
            wanted = key(source)
        dependencies = {name: set(paths) for name, paths in self.dependencies().items()}
        for object_path in self.objects:
            if key(self.objects[object_path]["source"]) == wanted:
                dependencies.setdefault(object_path, set()).add(os.path.join(ROOT, header.replace("/", os.sep)))
                return self.copy(dependencies=dependencies)
        raise AssertionError("%s is not one of the units this build graph compiles: the counter-proof has no"
                             " place to stand (%d unit(s) were read)"
                             % (source, len(self.objects)))

    def every_target(self):
        merged = {}
        merged.update(self.targets)
        merged.update(self.executables)
        return merged

    def compilers_of(self, source):
        wanted = source.replace("/", "\\").lower()
        found = set()
        for entry in self.objects.values():
            text = entry["source"].replace("/", "\\").lower()
            if text == wanted or text.endswith("\\" + wanted):
                found.add(entry["target"])
        return sorted(found)

    def units_of(self, target):
        found = [entry["source"] for entry in self.objects.values() if entry["target"] == target]
        return sorted(found)

    def entry_of(self, target):
        """目标的两种叫法都认：器物目录里那个不带前缀后缀（mmdm_report），链接行上那个带（mmdm_report.lib / libmmdm_report.a）。"""
        table = self.every_target()
        if target in table:
            return table[target]
        candidates = {library_file(target).lower(), (target + LIBRARY_SUFFIX).lower(), (target + ".exe").lower()}
        for name in table:
            if name.lower() in candidates:
                return table[name]
        return None

    def libraries_linked_by(self, target):
        entry = self.entry_of(target)
        return list(entry["libraries"]) if entry else []

    def targets_that_link(self, library):
        wanted = os.path.basename(library).lower()
        found = []
        for name, entry in self.every_target().items():
            if wanted in [os.path.basename(item).lower() for item in entry["libraries"]]:
                found.append(name)
        return sorted(found)

    def library_closure(self, target):
        """这个目标链接行上的库，连同那些库自己的链接行上的库，一直到闭合。-> {库名: 是谁把它带进来的}"""
        entry = self.entry_of(target)
        reached = {}
        queue = [(os.path.basename(item), target) for item in (entry["libraries"] if entry else [])]
        while queue:
            library, brought_in_by = queue.pop(0)
            if library in reached:
                continue
            reached[library] = brought_in_by
            below = self.entry_of(library)
            if below:
                for item in below["libraries"]:
                    queue.append((os.path.basename(item), library))
        return reached

    def dependencies(self):
        if self._dependencies is None:
            graph = build_graph.BuildGraph(self.build_dir)
            table, note = graph.deps_map()
            if not table:
                raise AssertionError("ninja could not hand over this build's dependency records (%s):"
                                     " which targets compile against a header is not readable then"
                                     " (tried: %s)" % (note or "no reason given", graph.tried_text()))
            self._dependencies = table
        return self._dependencies

    def header_dependents(self, header):
        wanted = key(os.path.join(ROOT, header.replace("/", os.sep)))
        found = set()
        for object_path, headers in self.dependencies().items():
            if wanted not in {key(item) for item in headers}:
                continue
            entry = self.objects.get(key(object_path))
            if entry:
                found.add(entry["target"])
        return sorted(found)

    def module_dependencies(self):
        if self._modules is None:
            graph = build_graph.BuildGraph(self.build_dir)
            self._modules = graph.module_map(self.objects.keys())
        return self._modules

    def module_dependents(self, module):
        found = set()
        for object_path, record in self.module_dependencies().items():
            if module not in record["requires"]:
                continue
            entry = self.objects.get(object_path)
            if entry:
                found.add(entry["target"])
        return sorted(found)

    def source_surface(self):
        return sorted({entry["source"] for entry in self.objects.values()})
