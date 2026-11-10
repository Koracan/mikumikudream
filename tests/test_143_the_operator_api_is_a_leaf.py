#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 20）：13 条里删了 9 条。七条反证是把内存里那份链路表 / 输入表 / 图文本加一格再要求判定函数红：
坏法落在判据的输入上，不在产品上，删（各自要红，只需往副本的构建图里加一条边，见票 20 的注入表）。
「链接边不许再带 /WHOLEARCHIVE」那一族整份删：它判的是一条已经不存在的旧选项（test-disciplines §8 的
「旧物已删」），今天谁为了别的理由把它加回去也说不清算不算错。若哪天那条选项又被用来解决某个具体问题，
应当为**那个问题**立一条判据，而不是为「它没出现过」立一条。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import run_all  # noqa: E402

BUILD_DIR = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
GRAPH = os.path.join(BUILD_DIR, "build.ninja")

LEAF = "src\\operators\\mmdm_operators.lib"
LEAF_TARGET = "mmdm_operators"
LEAF_OBJECT = "src\\operators\\cmakefiles\\mmdm_operators.dir\\registry.cpp.obj"
LEAF_OBJECT_DIR = "\\cmakefiles\\mmdm_operators.dir\\"
LEAF_ONLY_DEPENDENCY = "src\\core\\mmdm_core.lib"
IMPLEMENTATION_DIRS = ("eval", "session", "bake", "physics", "report", "fixtures")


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


def library_dependencies(text):
    """静态库没有链接步，CMake 把它依赖的库写在 build.ninja 那句 build 的两条竖线后面，那一串是传递闭包"""
    table = {}
    for line in logical_lines(text):
        if not line.startswith("build "):
            continue
        outputs, sep, rest = line[len("build "):].partition(":")
        if not sep:
            continue
        deps = []
        if "||" in rest:
            deps = [item.replace("/", "\\") for item in rest.split("||", 1)[1].split()
                    if item.replace("/", "\\").lower().endswith(".lib")]
        for output in outputs.split():
            name = output.replace("/", "\\")
            if not (name.startswith("src\\") and name.lower().endswith(".lib")):
                continue
            # 一个库可能出现两句 build（归档那一句与它自己的别名）：有依赖的那一句说了算
            if name not in table or deps:
                table[name] = deps
    return table


def implementation_hits(names):
    hits = []
    for name in names:
        lowered = name.replace("/", "\\").lower()
        for folder in IMPLEMENTATION_DIRS:
            if lowered.startswith("src\\" + folder + "\\") or ("\\src\\" + folder + "\\") in lowered:
                hits.append(name)
                break
    return sorted(set(hits))


def leaf_dependency_problems(deps, where="its link line"):
    problems = []
    hits = implementation_hits(deps)
    if hits:
        problems.append("the operator API library links an implementation library: %s (%s is %s)"
                        % (hits, where, deps or "(empty)"))
    extra = [name for name in deps if name != LEAF_ONLY_DEPENDENCY]
    if extra:
        problems.append("the operator API library links %s; the only library it may link is %s (%s is %s)"
                        % (extra, LEAF_ONLY_DEPENDENCY, where, deps))
    if LEAF_ONLY_DEPENDENCY not in deps:
        problems.append("the operator API library does not link %s: it reads core/switch.h and the Scene of"
                        " core/scene.h, so that edge belongs there (%s is %s)"
                        % (LEAF_ONLY_DEPENDENCY, where, deps or "(empty)"))
    return problems


def under_src(paths):
    relative = []
    for path in paths:
        lowered = path.replace("/", "\\").lower()
        at = lowered.find("\\src\\")
        if at >= 0:
            relative.append(path.replace("/", "\\")[at + 1:])
    return relative


def leaf_build_input_problems(paths):
    problems = []
    relative = under_src(paths)
    hits = implementation_hits(relative)
    if hits:
        problems.append("the build graph of the operator API library holds implementation sources: %s" % hits)
    outside = sorted(name for name in relative
                     if not (name.lower().startswith("src\\operators\\") or name.lower().startswith("src\\core\\")))
    if outside:
        problems.append("the build graph of the operator API library reaches outside src/operators and src/core: %s"
                        % (outside[:12],))
    if not any("\\src\\operators\\registry.cpp" in "\\" + name.lower() for name in relative):
        problems.append("the build graph of the operator API library does not hold registry.cpp at all: this reading"
                        " is walking the wrong target (%s)" % (sorted(relative)[:12],))
    return problems


def leaf_objects(objects):
    return sorted(name for name in under_src(objects)
                  if name.lower().endswith(".obj") and LEAF_OBJECT_DIR in name.lower())


def leaf_objects_problems(objects):
    relative = leaf_objects(objects)
    if relative == [LEAF_OBJECT]:
        return []
    return ["the operator API library is built from %s; the only translation unit that may live there is %s"
            " (ticket 04 moved the operator implementations out to the modules that own them)"
            % (relative, LEAF_OBJECT)]


def reader_table():
    return {
        "src\\operators\\mmdm_session_operators.lib":
            "会话那十份算子实现搬上来之后的那一份：实现读会话，于是它住在声明那一份（叶子）之上；"
            "声明那一份仍然只链 core",
        "src\\operators\\mmdm_edit_operators.lib":
            "求值层搬上来的那八条算子（镜头键、镜头删键、IK 接管、骨键与形态键的写与还原）：它读求值，所以不在叶子里",
        "src\\fixtures\\mmdm_fixtures.lib":
            "generate_fixtures 的声明（读一个规格目录，字节由 fixtures/dsl 与 io 写出）",
        "src\\runtime\\mmdm_runtime.lib": "version 那条算子的声明（它报的是这一份安装自己的事实）",
        "src\\session\\mmdm_session.lib": "会话上那一族动作的声明、算子入口与那几句唯一的拒绝文案",
        "src\\control\\mmdm_control.lib": "算子调用口 / exit_code_for：与命令行同一个入口",
        "src\\render\\mmdm_render.lib":
            "render_frame 那一条算子的声明（它自己那一半）与 log_line",
        "src\\registration\\mmdm_registration.lib": "安装入口收的就是算子 API 的那些声明",
    }


def non_reader_table():
    return {
        "src\\cpu_render\\mmdm_cpu_render.lib":
            "交错顶点格式那一处声明（位置 / 法线 / 材质色的九个 float 与那句格式文本）：它命名不了任何算子，也不该认识",
        "src\\bake\\mmdm_bake.lib":
            "烘焙引擎本身：它一条算子也不声明（bake 那条算子的声明在注册那一处），日志行搬进内核之后它不读算子层",
        "src\\eval\\mmdm_eval.lib":
            "求值层自己一条算子都不认（那一族实现搬到了算子层），日志行搬进内核之后它不读算子层",
        "src\\io\\mmdm_io.lib": "PMX / VMD 的读：这一层命名不了任何算子，日志行搬进内核之后它不读算子层",
        "src\\physics\\mmdm_physics.lib":
            "刚体那一层自己一条算子也不声明，日志行搬进内核之后它不读算子层",
        "src\\report\\mmdm_report.lib": "manifest 的读写：这一层命名不了任何算子，日志行搬进内核之后它不读算子层",
    }


def reader_problems(table):
    problems = []
    readers = reader_table()
    non_readers = non_reader_table()
    for name in sorted(table):
        deps = table[name]
        if name == LEAF:
            continue
        if name == LEAF_ONLY_DEPENDENCY:
            if LEAF in deps:
                problems.append("%s links the operator API library back, and the operator API library links %s:"
                                " that is the cycle this ticket removed (the leaf has to be able to read core)"
                                % (name, name))
            continue
        if name in non_readers:
            if LEAF in deps:
                problems.append("%s is written down as a library that names no operator, yet it links the operator"
                                " API library (%s): a layer that names no operator has no business holding that edge"
                                % (name, non_readers[name]))
            continue
        if name not in readers:
            problems.append("%s is not in this criterion's table of libraries that link the operator API library"
                            " (a new layer has to be written down with the reason it needs it, or it should not be"
                            " a library)" % name)
            continue
        if LEAF not in deps:
            problems.append("%s does not link the operator API library (%s): its link line is %s -- the operator"
                            " declarations it uses would then only be resolved when the final executable happens to"
                            " pull that library in" % (name, readers[name], deps or "(empty)"))
    for name in sorted(readers):
        if name not in table:
            problems.append("%s, which this criterion says links the operator API library, is not in the build graph"
                            " at all (is the table stale?)" % name)
    for name in sorted(non_readers):
        if name not in table:
            problems.append("%s, which this criterion says names no operator, is not in the build graph at all"
                            " (is the table stale?)" % name)
    return problems


def graph_text():
    with open(GRAPH, encoding="utf-8", errors="replace") as handle:
        return handle.read()


class TheOperatorApiIsALeafTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(GRAPH):
            raise AssertionError("there is no build graph at %s: the link line is the evidence and this machine has"
                                 " none (run mise run build first -- that is not a skip, it is a missing criterion)"
                                 % GRAPH)
        cls.libraries = library_dependencies(graph_text())
        cls.graph = run_all.BuildGraph(BUILD_DIR)

    def leaf_inputs(self):
        status, nodes, note = self.graph.inputs_for(LEAF_TARGET)
        self.assertEqual(status, "ok",
                         "the build graph of %s could not be read (%s: %s) -- without it there is no evidence"
                         % (LEAF_TARGET, status, note))
        return sorted(nodes)

    def test_01_the_leaf_links_only_core(self):
        self.assertIn(LEAF, self.libraries,
                      "the build graph has no link line for %s: this reading would judge nothing (%s)"
                      % (LEAF, sorted(self.libraries)))
        problems = leaf_dependency_problems(self.libraries[LEAF], "the line the build graph computed")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_02_the_leaf_build_graph_holds_no_implementation_directory(self):
        nodes = self.leaf_inputs()
        self.assertGreater(len(nodes), 3,
                           "the build graph of %s has only %d inputs: this reading is walking almost nothing"
                           % (LEAF_TARGET, len(nodes)))
        problems = leaf_build_input_problems(nodes)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue([name for name in under_src(nodes) if name.lower().endswith("registry.cpp")],
                        "the leaf's own translation unit is not among its build inputs: %s" % (sorted(nodes),))
        self.assertTrue([name for name in under_src(nodes) if name.lower().startswith("src\\core\\")],
                        "the core sources the leaf really needs are not among its build inputs")

    def test_03_the_leaf_holds_the_registry_and_nothing_else(self):
        problems = leaf_objects_problems(self.leaf_inputs())
        self.assertEqual(problems, [], "\n".join(problems))



class EveryLibraryDependsOnTheLeafTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(GRAPH):
            raise AssertionError("there is no build graph at %s: the link line is the evidence (run mise run build"
                                 " first -- that is not a skip, it is a missing criterion)" % GRAPH)
        cls.libraries = library_dependencies(graph_text())

    def test_01_every_implementation_library_links_the_leaf(self):
        problems = reader_problems(self.libraries)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in sorted(reader_table()) + sorted(non_reader_table()) + [LEAF, LEAF_ONLY_DEPENDENCY]:
            self.assertIn(name, self.libraries, "the build graph has no link line for %s" % name)
        self.assertGreaterEqual(len(self.libraries), 12,
                                "only %d src libraries were read: this reading is walking almost nothing"
                                % len(self.libraries))



if __name__ == "__main__":
    unittest.main(verbosity=2)
