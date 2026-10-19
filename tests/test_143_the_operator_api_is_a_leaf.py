#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import re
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
SRC = os.path.join(ROOT, "src")
LEAF_CMAKE = os.path.join(SRC, "operators", "CMakeLists.txt")

LEAF = "src\\operators\\mmdm_operators.lib"
LEAF_TARGET = "mmdm_operators"
LEAF_OBJECT = "src\\operators\\cmakefiles\\mmdm_operators.dir\\registry.cpp.obj"
LEAF_OBJECT_DIR = "\\cmakefiles\\mmdm_operators.dir\\"
LEAF_ONLY_DEPENDENCY = "src\\core\\mmdm_core.lib"
IMPLEMENTATION_DIRS = ("eval", "session", "bake", "export", "physics", "report", "fixtures")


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


def link_flags_of(text):
    found = []
    current = None
    for line in logical_lines(text):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in (" ", "\t"):
            if current is not None:
                key, sep, value = line.strip().partition("=")
                if sep and key.strip() == "LINK_FLAGS":
                    found.append((current, value.strip()))
            continue
        current = line[len("build "):].partition(":")[0].strip() if line.startswith("build ") else None
    return found


def declared_link_libraries(text, target, known=()):
    stripped = "\n".join(line.split("#", 1)[0] for line in (text or "").splitlines())
    pattern = re.compile(r"target_link_libraries\s*\(\s*" + re.escape(target) + r"\b([^)]*)\)")
    by_name = {}
    for path in known:
        by_name.setdefault(os.path.basename(path.replace("\\", "/")).lower(), path)
    libraries = []
    for match in pattern.finditer(stripped):
        for token in match.group(1).split():
            if token.lower() in ("public", "private", "interface", "debug", "optimized", "general",
                                 "link_public", "link_private", "link_interface_libraries"):
                continue
            name = token.replace("/", "\\")
            libraries.append(by_name.get(name.lower() if name.lower().endswith(".lib") else name.lower() + ".lib",
                                         name))
    return libraries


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
        "src\\io\\mmdm_io.lib": "inspect 那条算子的声明与 log_line",
        "src\\eval\\mmdm_eval.lib": "十二条算子的声明与 log_line",
        "src\\physics\\mmdm_physics.lib": "physics_probe / physics_selftest 的声明与 log_line",
        "src\\report\\mmdm_report.lib": "report 那条算子的声明与 log_line",
        "src\\bake\\mmdm_bake.lib": "bake 那条算子的声明",
        "src\\export\\mmdm_export.lib": "两条导出算子的声明",
        "src\\fixtures\\mmdm_fixtures.lib": "generate_fixtures 的声明",
        "src\\runtime\\mmdm_runtime.lib": "version 那条算子的声明（它报的是这一份安装自己的事实）",
        "src\\session\\mmdm_session.lib": "会话上那一族动作的声明、算子入口与那几句唯一的拒绝文案",
        "src\\control\\mmdm_control.lib": "call_operator / exit_code_for：与命令行同一个入口",
        "src\\render\\mmdm_render.lib":
            "render_frame 那一条算子的声明（它自己那一半）与 log_line",
        "src\\registration\\mmdm_registration.lib": "安装入口收的就是算子 API 的那些声明",
    }


def non_reader_table():
    return {
        "src\cpu_render\mmdm_cpu_render.lib":
            "交错顶点格式那一处声明（位置 / 法线 / 材质色的九个 float 与那句格式文本）：它命名不了任何算子，也不该认识",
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


WHOLEARCHIVE = re.compile(r"/WHOLEARCHIVE", re.IGNORECASE)


def wholearchive_problems(text):
    problems = []
    total = 0
    for edge, flags in link_flags_of(text):
        hits = WHOLEARCHIVE.findall(flags)
        if not hits:
            continue
        total += len(hits)
        problems.append("%s still carries /WHOLEARCHIVE (%d of them): the reference chain lives in the module table"
                        " now (ticket 02 proved the snapshot is byte-identical without it), so this option no longer"
                        " serves correctness -- delete it, or write on that link line what else it is for"
                        % (edge, len(hits)))
    return problems, total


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

    def declared(self):
        with open(LEAF_CMAKE, encoding="utf-8", errors="replace") as handle:
            return declared_link_libraries(handle.read(), "mmdm_operators", self.libraries)

    def test_01_the_leaf_links_only_core(self):
        self.assertIn(LEAF, self.libraries,
                      "the build graph has no link line for %s: this reading would judge nothing (%s)"
                      % (LEAF, sorted(self.libraries)))
        problems = leaf_dependency_problems(self.libraries[LEAF], "the line the build graph computed")
        self.assertEqual(problems, [], "\n".join(problems))
        problems = leaf_dependency_problems(self.declared(), "the line %s declares" % LEAF_CMAKE)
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

    def test_04_a_leaf_that_links_an_implementation_library_is_red_and_named(self):
        real = self.libraries[LEAF]
        declared = self.declared()
        self.assertEqual(leaf_dependency_problems(real), [], "the computed link line of the leaf is not green")
        self.assertEqual(leaf_dependency_problems(declared), [], "the declared link line of the leaf is not green")
        for doctored, where in ((real + ["src\\eval\\mmdm_eval.lib"], "the computed line"),
                                (declared + ["src\\eval\\mmdm_eval.lib"], "the declared line")):
            problems = leaf_dependency_problems(doctored, where)
            self.assertTrue(problems, "linking an implementation library from the leaf is still green (%s):"
                                      " the criterion cannot see the edge this ticket removed" % where)
            joined = "\n".join(problems)
            self.assertIn("mmdm_eval", joined, "it goes red without naming the library it saw (%s): %s"
                          % (where, joined))

    def test_05_a_leaf_build_graph_that_reaches_into_an_implementation_is_red(self):
        nodes = self.leaf_inputs() + [os.path.join(SRC, "session", "session_state.cpp")]
        problems = leaf_build_input_problems(nodes)
        self.assertTrue(problems, "an implementation source in the leaf's build graph is still green")
        self.assertIn("session", "\n".join(problems), "\n".join(problems))
        self.assertEqual(leaf_build_input_problems(self.leaf_inputs()), [],
                         "the control arm is red: the real build graph of the leaf does not pass")
        self.assertEqual(leaf_objects_problems(self.leaf_inputs()), [],
                         "the control arm is red: the leaf really holds something besides the registry")
        moved_in = [os.path.join("probe", "src", "operators", "cmakefiles", "mmdm_operators.dir",
                                 "session_state.cpp.obj")]
        problems = leaf_objects_problems(self.leaf_inputs() + moved_in)
        self.assertTrue(problems, "a second translation unit in the leaf is still green: this reading would not see"
                                  " an implementation moving back in")
        self.assertIn("session_state.cpp.obj", "\n".join(problems), "\n".join(problems))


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

    def test_02_a_library_that_forgets_the_leaf_is_red_and_named(self):
        doctored = dict(self.libraries)
        doctored["src\\eval\\mmdm_eval.lib"] = [name for name in doctored["src\\eval\\mmdm_eval.lib"]
                                                if name != LEAF]
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a library that does not link the operator API library is still green")
        joined = "\n".join(problems)
        self.assertIn("mmdm_eval", joined, joined)
        self.assertIn("does not link the operator API library", joined, joined)

    def test_03_a_new_library_that_nobody_wrote_down_is_red_and_named(self):
        doctored = dict(self.libraries)
        doctored["src\\mystery\\mmdm_mystery.lib"] = []
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a library nobody wrote down is still green")
        self.assertIn("mmdm_mystery.lib", "\n".join(problems), "\n".join(problems))

    def test_04_a_core_that_links_the_leaf_back_is_red_and_named(self):
        doctored = dict(self.libraries)
        doctored[LEAF_ONLY_DEPENDENCY] = [LEAF]
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a core that links the leaf back is still green")
        self.assertIn("cycle", "\n".join(problems), "\n".join(problems))

    def test_05_a_library_that_says_it_names_no_operator_must_not_link_the_leaf(self):
        doctored = dict(self.libraries)
        layer = sorted(non_reader_table())[0]
        doctored[layer] = list(doctored.get(layer, [])) + [LEAF]
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a layer that names no operator but links the leaf is still green")
        self.assertIn(layer.split("\\")[-1], "\n".join(problems), "\n".join(problems))

    def test_06_an_empty_graph_is_red(self):
        problems = reader_problems({})
        joined = "\n".join(problems)
        self.assertTrue(problems, "an empty graph went green: then this criterion judges nothing")
        for name in sorted(reader_table()):
            self.assertIn(name, joined, "an empty graph does not even name %s" % name)


class NoWholeArchiveRemainsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(GRAPH):
            raise AssertionError("there is no build graph at %s: the link line is the evidence (run mise run build"
                                 " first -- that is not a skip, it is a missing criterion)" % GRAPH)
        cls.text = graph_text()

    def test_01_no_link_edge_carries_wholearchive(self):
        problems, total = wholearchive_problems(self.text)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(total, 0, "the graph still carries %d /WHOLEARCHIVE option(s)" % total)
        edges = link_flags_of(self.text)
        self.assertGreater(len(edges), 10,
                           "only %d link edges were walked: this reading is walking almost nothing" % len(edges))
        self.assertTrue([edge for edge, _flags in edges if "mmdm.exe" in edge],
                        "the graph has no link edge for mmdm.exe: %s" % ([edge for edge, _ in edges][:8],))

    def test_02_a_link_edge_that_carries_it_again_is_red_and_named(self):
        doctored = self.text + "\n".join((
            "",
            "build injected\\archive-probe.exe: CXX_EXECUTABLE_LINKER__mmdm_Release src\\cli\\main.cpp.obj",
            "  LINK_FLAGS = /machine:x64 /WHOLEARCHIVE:src\\operators\\mmdm_operators.lib",
            "",
        ))
        problems, total = wholearchive_problems(doctored)
        self.assertTrue(problems, "/WHOLEARCHIVE on a link edge is still green: this criterion cannot see one")
        self.assertEqual(total, 1, problems)
        joined = "\n".join(problems)
        self.assertIn("archive-probe.exe", joined, joined)
        self.assertIn("no longer serves correctness", joined, joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
