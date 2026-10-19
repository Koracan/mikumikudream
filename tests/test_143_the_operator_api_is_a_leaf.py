#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""算子 API 是一个**叶子库**：它一个实现库都不链，实现库单向链它（票 04）。

判的是什么（票面第 1-3 条那几判）：三句话，全部由**构建图与链接行**说，不由源码里那句注释说。

* **叶子那一半**：算子 API 那个库（mmdm_operators）的链接行里只有 mmdm_core 与它自己 —— 写下来的那一行
  （CMake 里的 target_link_libraries）与生成出来的那一行（build.ninja 里它那句 build）都这么答；它的构建
  输入（ninja -t inputs 与 -t deps）里一格实现目录都没有，属于它自己的目标文件也只有 registry.cpp 一个。
  "算子 API 不认识任何实现"因此是链接期与构建期的事实，不是一句纪律。
* **单向那一半**：求值 / 会话 / 烘焙 / 导出 / 物理 / 报告 / fixtures 每一个都**链着**叶子，而叶子一条边
  都不指回来。这一格是**双向**判的（docs/agents/test-disciplines.md 第 3.2 节）：src/ 下每一个库目标要么
  就是叶子自己、要么在表里写着它为什么链叶子 —— 于是"谁依赖注册表"在库图里看得见；多出来一个没人写下的
  库、或者某个库忘了那条边、或者 core 链回来（环），都会红并点名。
* **整档链接那一半**：/WHOLEARCHIVE 一条都不留。票 02 已经证明它不再承担正确性（去掉之后快照逐字节
  相同、四组判据全绿），所以这里判零条；真有一条时红里点名那条链接边，并要求写清它现在为别的什么服务。

为什么读链接行与构建图、不读我们自己写的散文：那一行是 CMake 从 target 图**算出来**的，而"分层不依赖"
这条纪律说的是"由库图说"。同一族判据的先例是 tests/test_133_the_first_windowless_host.py 的库图那三条
（读 build.ninja，判正反控）。

为什么声明那一行也读：CMake 遇到库与库之间的环时会把其中一条边从生成的顺序依赖里拿掉（否则 ninja 的图
会成环），于是"叶子链了实现库"这件事在图上可能只剩它的连带物（bullet276 之类）。声明那一行不会骗人，
生成出来的那一行说链接器实际会看到什么，两者一起判。

成对交付（docs/agents/test-disciplines.md 第 1 节）：每一条判据都有自己的反证 —— 把一段**真的**链接行
改坏（叶子多一条 mmdm_eval、求值那一行少了叶子、core 链回来、多一个没人写下的库、给一条链接边塞回
/WHOLEARCHIVE），喂给**同一个**判定函数必须红并点名；不改的那一份必须绿。空图也必须是红：那样这条判据
什么都没判，而不是"没问题"。

不判什么：不判任何措辞、不判"某个函数被调用了"；不判第三方库（bullet276 / nanoem / Alembic / Imath
不是我们的层）；也不判某个实现库内部怎么摆文件（那是"谁在哪一层"，由 tests/test_133 那几条管）。
"""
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

import run_all  # noqa: E402 —— 「ninja 在哪」「怎么问构建图」的唯一实现

BUILD_DIR = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
GRAPH = os.path.join(BUILD_DIR, "build.ninja")
SRC = os.path.join(ROOT, "src")
#: 叶子那一份 CMakeLists：它写下来的那一行（target_link_libraries）也在这里。
LEAF_CMAKE = os.path.join(SRC, "operators", "CMakeLists.txt")

#: 算子 API 那个库（叶子）。图里的写法是 CMake 生成的那一种（反斜杠、src/ 之下）。
LEAF = "src\\operators\\mmdm_operators.lib"
#: 叶子的目标（ninja -t inputs 认这个名字）。
LEAF_TARGET = "mmdm_operators"
#: 叶子**唯一**那个目标文件（它今天装着的只有注册表那一份实现）。
LEAF_OBJECT = "src\\operators\\cmakefiles\\mmdm_operators.dir\\registry.cpp.obj"
#: 叶子自己那个 OBJECT_DIR（构建图里它产出的目标文件全在这一段路径下）。
LEAF_OBJECT_DIR = "\\cmakefiles\\mmdm_operators.dir\\"
#: 叶子的唯一条边：它要用 core 里那几个纯函数（core/switch.h 的拼法表）与 core/scene.h 那份结构。
LEAF_ONLY_DEPENDENCY = "src\\core\\mmdm_core.lib"
#: 实现目录：叶子的链接行与构建输入里一格都不许出现这几个。
IMPLEMENTATION_DIRS = ("eval", "session", "bake", "export", "physics", "report", "fixtures")


def logical_lines(text):
    """ninja 文件的逻辑行：以美元符结尾的是续行（CMake 在很长的链接行上也用它）。"""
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
    """build.ninja -> {库目标: [它链接的库...]}（只收 src/ 之下我们自己的静态库）。

    库与库之间的那条边写在同一句 build 里：静态库没有链接步，CMake 把它的依赖写在两条竖线后面。那一串是
    **传递**闭包（实测：mmdm_eval 那一行里连 bullet276 与 nanoem 都在），于是"叶子链了谁"读的就是这一份。
    """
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
            #   一个库可能出现两句 build（归档那一句与它自己的别名）：有依赖的那一句说了算。
            if name not in table or deps:
                table[name] = deps
    return table


def link_flags_of(text):
    """build.ninja -> [(那条链接边, 它的 LINK_FLAGS)]（CMake 把 target_link_options 展开在这里）。"""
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
    """CMakeLists -> target_link_libraries(<target> ...) 里写下的那些库。

    known = 图里那些库的路径：声明写的是 target 名（mmdm_core），这里照图折成那一份路径，于是两边是同一个
    写法、判词里点名的是同一样东西。不在图里的名字原样留着：那样它就会作为"多出来的一个"被点名。
    """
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
    """那一串签名里落进实现目录的那些（点名用；空列表 = 一格都没有）。"""
    hits = []
    for name in names:
        lowered = name.replace("/", "\\").lower()
        for folder in IMPLEMENTATION_DIRS:
            if lowered.startswith("src\\" + folder + "\\") or ("\\src\\" + folder + "\\") in lowered:
                hits.append(name)
                break
    return sorted(set(hits))


def leaf_dependency_problems(deps, where="its link line"):
    """叶子那一半（链接行）：只有 core，一格实现库都没有。-> [问题]"""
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
    """把一串绝对路径折成 src/ 之下那一段（不在这棵树下的丢掉）。-> [str]"""
    relative = []
    for path in paths:
        lowered = path.replace("/", "\\").lower()
        at = lowered.find("\\src\\")
        if at >= 0:
            relative.append(path.replace("/", "\\")[at + 1:])
    return relative


def leaf_build_input_problems(paths):
    """叶子那一半（构建图）：输入里一格实现目录都没有，且只见 src/operators 与 src/core。-> [问题]"""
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
    #   正控：叶子那一份源文件真的在这张输入里（否则下面那句"清清爽爽"落在一次走错目标的读数上）。
    if not any("\\src\\operators\\registry.cpp" in "\\" + name.lower() for name in relative):
        problems.append("the build graph of the operator API library does not hold registry.cpp at all: this reading"
                        " is walking the wrong target (%s)" % (sorted(relative)[:12],))
    return problems


def leaf_objects(objects):
    """那一串构建输入里**属于叶子自己**的目标文件（按它那个 OBJECT_DIR 认：依赖库的 .obj 也在输入里）。"""
    return sorted(name for name in under_src(objects)
                  if name.lower().endswith(".obj") and LEAF_OBJECT_DIR in name.lower())


def leaf_objects_problems(objects):
    """叶子装的东西：只有 registry.cpp 那一个目标文件（算子实现不许再住进来）。-> [问题]"""
    relative = leaf_objects(objects)
    if relative == [LEAF_OBJECT]:
        return []
    return ["the operator API library is built from %s; the only translation unit that may live there is %s"
            " (ticket 04 moved the operator implementations out to the modules that own them)"
            % (relative, LEAF_OBJECT)]


def reader_table():
    """src/ 之下每一个库对叶子的那条边，以及它为什么需要算子 API（唯一一张表，双向判）。"""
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
    """src/ 之下**不**链叶子的那些库，以及它们为什么不需要算子 API（同一张表的另一列，两向判）。

    它们不是"漏了"，而是"这一层不说算子"：判据照样把它们钉住 —— 它们必须真的**没有**那条边，
    因为一条多余的边会把算子 API 拖进一个不认识算子的层里。
    """
    return {
        "src\cpu_render\mmdm_cpu_render.lib":
            "交错顶点格式那一处声明（位置 / 法线 / 材质色的九个 float 与那句格式文本）：它命名不了任何算子，也不该认识",
    }


def reader_problems(table):
    """单向那一半：上面那张表里的每一个库都链叶子，写明"不链"的那些一条边都没有，且 src/ 里没有别的库。"""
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
    """/WHOLEARCHIVE 一条都不许留；红里点名是哪条链接边带着它。-> ([问题], 条数)"""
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
    """叶子那一半：链接行只有 core，构建输入里一格实现目录都没有，装着的只有注册表。"""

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
        #   正控：这条读数真的读到了叶子的那一份源文件与它要的 core（不是空转的绿）。
        self.assertTrue([name for name in under_src(nodes) if name.lower().endswith("registry.cpp")],
                        "the leaf's own translation unit is not among its build inputs: %s" % (sorted(nodes),))
        self.assertTrue([name for name in under_src(nodes) if name.lower().startswith("src\\core\\")],
                        "the core sources the leaf really needs are not among its build inputs")

    def test_03_the_leaf_holds_the_registry_and_nothing_else(self):
        problems = leaf_objects_problems(self.leaf_inputs())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_04_a_leaf_that_links_an_implementation_library_is_red_and_named(self):
        """反证：给叶子加一条 target_link_libraries(<leaf> PUBLIC mmdm_eval) 会写下的那一行。"""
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
        """反证：把一个实现目录的源文件（或一个多出来的目标文件）塞进叶子的构建输入。"""
        nodes = self.leaf_inputs() + [os.path.join(SRC, "session", "session_state.cpp")]
        problems = leaf_build_input_problems(nodes)
        self.assertTrue(problems, "an implementation source in the leaf's build graph is still green")
        self.assertIn("session", "\n".join(problems), "\n".join(problems))
        #   对照臂一：真的那一份输入必须还是绿的。
        self.assertEqual(leaf_build_input_problems(self.leaf_inputs()), [],
                         "the control arm is red: the real build graph of the leaf does not pass")
        #   反证二：有人把 session_state.cpp 加回 add_library(mmdm_operators ...) 时，叶子自己的
        #   OBJECT_DIR 里会多出一个目标文件 —— 那一条必须红并点名它。
        self.assertEqual(leaf_objects_problems(self.leaf_inputs()), [],
                         "the control arm is red: the leaf really holds something besides the registry")
        moved_in = [os.path.join("probe", "src", "operators", "cmakefiles", "mmdm_operators.dir",
                                 "session_state.cpp.obj")]
        problems = leaf_objects_problems(self.leaf_inputs() + moved_in)
        self.assertTrue(problems, "a second translation unit in the leaf is still green: this reading would not see"
                                  " an implementation moving back in")
        self.assertIn("session_state.cpp.obj", "\n".join(problems), "\n".join(problems))


class EveryLibraryDependsOnTheLeafTest(unittest.TestCase):
    """单向那一半：每一个实现库都链叶子，而库里没有一格指向装着算子实现的那个库。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(GRAPH):
            raise AssertionError("there is no build graph at %s: the link line is the evidence (run mise run build"
                                 " first -- that is not a skip, it is a missing criterion)" % GRAPH)
        cls.libraries = library_dependencies(graph_text())

    def test_01_every_implementation_library_links_the_leaf(self):
        problems = reader_problems(self.libraries)
        self.assertEqual(problems, [], "\n".join(problems))
        #   正控：这张表真的读到了东西（否则上面那句"没问题"是空转的）。
        for name in sorted(reader_table()) + sorted(non_reader_table()) + [LEAF, LEAF_ONLY_DEPENDENCY]:
            self.assertIn(name, self.libraries, "the build graph has no link line for %s" % name)
        self.assertGreaterEqual(len(self.libraries), 12,
                                "only %d src libraries were read: this reading is walking almost nothing"
                                % len(self.libraries))

    def test_02_a_library_that_forgets_the_leaf_is_red_and_named(self):
        """反证：把叶子从求值那一行抽掉（老形状：那条边只在最终链接时才凑齐）。"""
        doctored = dict(self.libraries)
        doctored["src\\eval\\mmdm_eval.lib"] = [name for name in doctored["src\\eval\\mmdm_eval.lib"]
                                                if name != LEAF]
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a library that does not link the operator API library is still green")
        joined = "\n".join(problems)
        self.assertIn("mmdm_eval", joined, joined)
        self.assertIn("does not link the operator API library", joined, joined)

    def test_03_a_new_library_that_nobody_wrote_down_is_red_and_named(self):
        """反证：图里多出一个不在表里的库 —— 必须要求"写下来"（双向判的那一半）。"""
        doctored = dict(self.libraries)
        doctored["src\\mystery\\mmdm_mystery.lib"] = []
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a library nobody wrote down is still green")
        self.assertIn("mmdm_mystery.lib", "\n".join(problems), "\n".join(problems))

    def test_04_a_core_that_links_the_leaf_back_is_red_and_named(self):
        """反证：让 core 链叶子（那就是本票要消灭的那个环）。"""
        doctored = dict(self.libraries)
        doctored[LEAF_ONLY_DEPENDENCY] = [LEAF]
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a core that links the leaf back is still green")
        self.assertIn("cycle", "\n".join(problems), "\n".join(problems))

    def test_05_a_library_that_says_it_names_no_operator_must_not_link_the_leaf(self):
        """反证：把那条多出来的边塞进"不链叶子"那一层（算子 API 被拖进一个不认识算子的层）。"""
        doctored = dict(self.libraries)
        layer = sorted(non_reader_table())[0]
        doctored[layer] = list(doctored.get(layer, [])) + [LEAF]
        problems = reader_problems(doctored)
        self.assertTrue(problems, "a layer that names no operator but links the leaf is still green")
        self.assertIn(layer.split("\\")[-1], "\n".join(problems), "\n".join(problems))

    def test_06_an_empty_graph_is_red(self):
        """空图不是"没问题"：那样这条判据什么都没判。"""
        problems = reader_problems({})
        joined = "\n".join(problems)
        self.assertTrue(problems, "an empty graph went green: then this criterion judges nothing")
        for name in sorted(reader_table()):
            self.assertIn(name, joined, "an empty graph does not even name %s" % name)


class NoWholeArchiveRemainsTest(unittest.TestCase):
    """整档链接那一半：一条都不留（票 02 已经证明它不再承担正确性）。"""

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
        #   正控：这条读数真的走到了链接边（一张一条链接边都没有的图里"零条 /WHOLEARCHIVE"是空转的）。
        edges = link_flags_of(self.text)
        self.assertGreater(len(edges), 10,
                           "only %d link edges were walked: this reading is walking almost nothing" % len(edges))
        self.assertTrue([edge for edge, _flags in edges if "mmdm.exe" in edge],
                        "the graph has no link edge for mmdm.exe: %s" % ([edge for edge, _ in edges][:8],))

    def test_02_a_link_edge_that_carries_it_again_is_red_and_named(self):
        """反证：给一条链接边塞回 /WHOLEARCHIVE —— 必须红并点名那条边与它现在为别的什么服务。"""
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
