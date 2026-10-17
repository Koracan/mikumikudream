#!/usr/bin/env python3
"""快档（便宜的**形状臂**）：构建系统自己生成的那张图里，每一条 link.exe 的边都带确定性开关。

它判的是**声明**：CMake 把 target_link_options 展开成 build.ninja 里每条边的 LINK_FLAGS，
所以这里读的是构建系统自己的产物（两张生成文件），不是我们刚写下的那行 cmake 文本。
代价只有两次文件读 + 一次 mtime 比对 ⇒ 住在快档（ADR-0020：默认发生的那件事要短）。

**它不能**替代全量档那条真的重链比字节的判据（tests/test_86_deterministic_relink.py）：
只有那一臂会真的调 link.exe 两遍；这一臂看得见"开关不见了"，看不见"开关还在但被别的选项抵消"。
两条配对交付，缺一条就有一条坏法能空过去。

判据读的两份数据（都由 CMake 生成，形状是 ninja 的语句）：
  * <build>/build.ninja                  —— 每条边的输出、规则与变量（LINK_FLAGS 在这里）
  * <build>/CMakeFiles/rules.ninja       —— 每条规则的命令（用来判"这条边到底调不调 link.exe"）
判"有链接步"用**规则命令里调的是不是 link.exe**，而不是"变量名里有没有 LINK_FLAGS"：
静态库的归档边同样带 LINK_FLAGS（实测：`CXX_STATIC_LIBRARY_LINKER__mmdm_core_Release` 的
LINK_FLAGS = /machine:x64，被 lib.exe 消费），所以按变量名判会把归档边误当成链接步。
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

import gui_cache_guard          # noqa: E402 —— 「这个构建目录开着 GUI 吗」的唯一实现
import portable_common as common   # noqa: E402 —— 构建名↔包内名的唯一映射
import run_all                  # noqa: E402 —— 「哪些文件算构建描述」的唯一实现

BUILD_DIR = os.path.join(ROOT, "build")
GRAPH_NAME = "build.ninja"
RULES_REL = os.path.join("CMakeFiles", "rules.ninja")

#: 唯一的开关形状。CMake 把它原样写进 LINK_FLAGS（实测 build.ninja：/machine:x64 /INCREMENTAL:NO
#: /subsystem:console /Brepro），所以判它就是判构建系统的配方，不是判我们自己写的字。
SWITCH = "/brepro"
LINK_TOOL = re.compile(r"(?<![A-Za-z0-9_.])link\.exe\b", re.IGNORECASE)
EXE_NAME = re.compile(r"[A-Za-z0-9_.+-]+\.exe", re.IGNORECASE)

#: 不发布、但仍然是**真的 link.exe 调用**的 exe。集合型判据双向判（docs/agents/test-disciplines.md
#: §3.2），所以"多出来的每一条"都写明理由，而不是靠自觉。
EXTRA_LINKED_EXES = {
    "mmdm_io_selftest.exe": "the selftest exe of src/io: it does not go into the package, but it is linked by the same link edge as the shipped products",
    "motion_sampler_key_order_test.exe": "the key-order selftest exe: a selftest inside src/eval, it does not go into the package",
    "motion_edit_invoke_identity_test.exe": "the invoke-identity selftest exe: a selftest inside src/operators, it does not go into the package",
    "session_state_shape_test.exe": "ticket 02's instrument: it links the session library (which links no Qt, ticket 04 moved the shape there) and drives the one session-state serializer, so \"the shape lives in a unit a windowless host can link\" is a link-time fact. It does not go into the package",
    "operator_answer_carries_data_test.exe": "ticket 01's instrument: it owns the operators whose answer carries the data half and drives the registry, the --api-json rendering and the Python exit end to end (it links the two front-end source files and Python, exactly like mmdm.exe). It does not go into the package",
    "operators_install_test.exe": "ticket 03's instrument: it installs the registry once (it links the composition root and nothing else of its own) and prints the problem list plus the registry it sees, so tests/test_142_operators_install.py can judge them. It does not go into the package",
}


def shipped_exe_names():
    """本仓库**发布**的那两个 exe 的构建名（唯一来源 = 包内布局的那张映射表）。"""
    return sorted({os.path.normcase(name) for name, _package in common.EXE_MAP})


def has_switch(flags):
    """LINK_FLAGS 的词里有没有那个开关（token 比较，不做子串匹配）。"""
    for token in (flags or "").split():
        if token.strip('"').lower() == SWITCH:
            return True
    return False


def logical_lines(text):
    """ninja 文件的逻辑行：'$\n' 是续行（CMake 在很长的边上也用它）。"""
    buffer = ""
    for raw in (text or "").splitlines():
        if raw.endswith("$"):
            buffer += raw[:-1]
            continue
        yield buffer + raw
        buffer = ""
    if buffer:
        yield buffer


def parse_statements(text):
    """-> [(head, {变量名: 值})]。head 以 'rule ' / 'build ' 开头；顶层的 default 等返回原样。"""
    statements = []
    current = None
    for line in logical_lines(text):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] in (" ", "\t"):
            if current is not None:
                key, sep, value = line.strip().partition("=")
                if sep:
                    current[1][key.strip()] = value.strip()
            continue
        head = line.strip()
        current = (head, {})
        statements.append(current)
    return statements


def rule_commands(rules_text):
    """-> {规则名: 命令}。命令里的 exe 名就是这条边**真的**调用的工具。"""
    commands = {}
    for head, variables in parse_statements(rules_text):
        if head.startswith("rule "):
            commands[head[len("rule "):].strip()] = variables.get("command", "")
    return commands


def command_tools(command):
    return sorted({match.lower() for match in EXE_NAME.findall(command or "")})


def link_edges(graph_text, rules_text):
    """-> [(输出名, 规则名, LINK_FLAGS, 命令里的工具)]，只含**真的调 link.exe** 的边。"""
    commands = rule_commands(rules_text)
    edges = []
    for head, variables in parse_statements(graph_text):
        if not head.startswith("build "):
            continue
        outputs, sep, rest = head[len("build "):].partition(":")
        if not sep:
            continue
        rule = rest.strip().split(" ", 1)[0].strip()
        command = commands.get(rule, "")
        if not LINK_TOOL.search(command):
            continue
        for name in outputs.split():
            edges.append((os.path.normcase(name), rule, variables.get("LINK_FLAGS", ""),
                          command_tools(command)))
    return sorted(edges)


def non_link_edges_with_switch(graph_text, rules_text):
    """不开 link.exe、却带着那个开关的边（= 开关加到了没有链接步的地方）。"""
    commands = rule_commands(rules_text)
    found = []
    for head, variables in parse_statements(graph_text):
        if not head.startswith("build "):
            continue
        outputs, sep, rest = head[len("build "):].partition(":")
        if not sep:
            continue
        rule = rest.strip().split(" ", 1)[0].strip()
        command = commands.get(rule, "")
        if LINK_TOOL.search(command) or not has_switch(variables.get("LINK_FLAGS", "")):
            continue
        tools = command_tools(command)
        for name in outputs.split():
            found.append((os.path.normcase(name), rule, variables.get("LINK_FLAGS", ""),
                          tools or ["(no tool recognizable in the command)"]))
    return sorted(found)


def brief(flags, limit=150):
    """LINK_FLAGS 在红的话里只给个能读的开头（一长串绝对路径与开关会把判词盖住）。"""
    text = " ".join((flags or "").split())
    return text if len(text) <= limit else text[:limit] + "... (%d characters in all)" % len(text)


def expected_exe_names(build_dir):
    """本次配置**该有**的链接产物：发布的那两个 + 缓存开着 GUI 时才有 GUI 那个。
    依据是 tools/gui_cache_guard.gui_markers（"这个构建目录开着 GUI 吗"的唯一实现）。"""
    names = set(shipped_exe_names())
    if not gui_build_enabled(build_dir):
        names.discard(os.path.normcase(common.GUI_BUILD_NAME))
    return names


def gui_build_enabled(build_dir):
    cache = os.path.join(build_dir, "CMakeCache.txt")
    if not os.path.isfile(cache):
        return False
    return bool(gui_cache_guard.gui_markers(cache))


def graph_problems(graph_text, rules_text, expected):
    """形状判据的主体：双向 + 每条边上都要有那个开关。-> (问题清单, 判过的表)"""
    problems = []
    edges = link_edges(graph_text, rules_text)
    table = [{"exe": name, "rule": rule, "switch": has_switch(flags), "tools": tools}
             for name, rule, flags, tools in edges]
    if not edges:
        problems.append("this graph has not one link.exe edge: the criterion has no target (did it read the wrong "
                        "file, or does this build really have no executable target?)")
        return problems, table

    # 方向一：白名单 ⊆ 候选 —— 本次配置该有的每个 exe 都得有一条链接边。
    linked = {name for name, _rule, _flags, _tools in edges}
    for name in sorted(set(expected) - linked):
        problems.append("%s, which this configuration should have, has **no** link.exe edge in this graph (is it "
                        "no longer linked?)" % name)
    # 方向二：候选 ⊆ 白名单 ∪ 有理由的例外（多出来的每一条都写明理由）。
    explained = {os.path.normcase(name) for name in EXTRA_LINKED_EXES}
    for name, rule, _flags, _tools in edges:
        if name in expected or name in explained:
            continue
        problems.append("one extra link edge %s (rule %s): it is neither a shipped product nor on the "
                        "EXTRA_LINKED_EXES exception list -- either write it in and say why, or it "
                        "should not exist" % (name, rule))
    for name in sorted(explained - linked):
        problems.append("%s on the exception list is not among this graph's link edges (is the list stale?)" % name)
    # 方向三：每条链接边都要带那个开关。
    for name, _rule, flags, _tools in edges:
        if not has_switch(flags):
            problems.append("the link line of %s has no %s (the LINK_FLAGS it got: %s)" % (name, SWITCH, brief(flags)))
    # 方向四：开关不许出现在不开 link.exe 的边上（那是归档器，白加）。这一条判的是**生成的图**：
    # CMake 在 Ninja 下会把静态库的链接选项静默丢掉（实测），所以今天的树里触发不到；它守的是
    # "这张图本身不许出现那种边"，而它的会失败的路径由 test_iv 的注入图钉住。
    for name, rule, flags, tools in non_link_edges_with_switch(graph_text, rules_text):
        problems.append("%s is not a link.exe edge (rule %s calls %s) yet it carries %s: the link switch landed "
                        "where there is no link step, which is meaningless for %s (LINK_FLAGS=%r)"
                        % (name, rule, ", ".join(tools), SWITCH, ", ".join(tools), brief(flags)))
    return problems, table


def stale_graph_problems(build_dir):
    """构建描述比 build.ninja 新 ⇒ 这张图是旧的：读它就是在判那份还没生效的配置。
    范围只含会改我们链接行的那三处（顶层、cmake/、src/），不是整棵树。"""
    graph = os.path.join(build_dir, GRAPH_NAME)
    graph_mtime = os.path.getmtime(graph)
    newest, newest_path = None, None
    candidates = [os.path.join(ROOT, "CMakeLists.txt")]
    for folder in (os.path.join(ROOT, "cmake"), os.path.join(ROOT, "src")):
        candidates.extend(run_all.iter_source_files(folder, run_all.is_build_description))
    for path in candidates:
        if not os.path.isfile(path):
            continue
        mtime = os.path.getmtime(path)
        if newest is None or mtime > newest:
            newest, newest_path = mtime, path
    if newest is None:
        return []
    if newest > graph_mtime:
        return ["the build description is newer than the generated graph: %s is newer than %s -- the "
                "build description was changed without configure+build, so reading this graph can only "
                "judge changes that have not taken effect yet (either run mise run build first, or do "
                "not take this stale graph as a criterion)" % (newest_path, graph)]
    return []


def judge_tree(build_dir=BUILD_DIR):
    """整棵树上的形状判据：文件在不在 → 图是不是旧的 → 每条链接边的开关。"""
    graph_path = os.path.join(build_dir, GRAPH_NAME)
    rules_path = os.path.join(build_dir, RULES_REL)
    for path in (graph_path, rules_path):
        if not os.path.isfile(path):
            return ["the generated build graph is not there: %s -- without it there is nothing to judge (run "
                    "mise run build first; that is not a skip, it is a missing criterion)" % path], []
    problems = list(stale_graph_problems(build_dir))
    with open(graph_path, "r", encoding="utf-8", errors="replace") as handle:
        graph_text = handle.read()
    with open(rules_path, "r", encoding="utf-8", errors="replace") as handle:
        rules_text = handle.read()
    more, table = graph_problems(graph_text, rules_text, expected_exe_names(build_dir))
    return problems + more, table


def strip_switch(graph_text):
    """反证用：把每条 LINK_FLAGS 里的开关抽掉（模拟"有人把 /Brepro 从 cmake 里删了又 configure"）。"""
    out = []
    for line in graph_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("LINK_FLAGS ="):
            body = stripped[len("LINK_FLAGS ="):]
            tokens = body.split()
            kept = [token for token in tokens if token.strip('"').lower() != SWITCH]
            line = line[:len(line) - len(body)] + " ".join(kept)
        out.append(line)
    return "\n".join(out)


def inject_switch_on_an_archive_edge(graph_text):
    """反证用：给一条**归档**边（lib.exe，不是 link.exe）加上那个开关。"""
    injected = [
        "",
        "build injected\\archive-probe.lib: CXX_STATIC_LIBRARY_LINKER__mmdm_core_Release "
        "src\\core\\CMakeFiles\\mmdm_core.dir\\app_paths.cpp.obj",
        "  CONFIG = Release",
        "  LINK_FLAGS = /machine:x64 /Brepro",
        "",
    ]
    return graph_text + "\n".join(injected)


def load_graph(build_dir=BUILD_DIR):
    with open(os.path.join(build_dir, GRAPH_NAME), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def load_rules(build_dir=BUILD_DIR):
    with open(os.path.join(build_dir, RULES_REL), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


class EveryLinkEdgeIsDeterministicTest(unittest.TestCase):
    def setUp(self):
        self.graph = load_graph()
        self.rules = load_rules()
        self.expected = expected_exe_names(BUILD_DIR)

    def test_i_the_real_graph_is_green_and_the_exes_are_there(self):
        problems, table = judge_tree()
        self.assertEqual([], problems, "the real graph must be green:\n" + "\n".join(problems))
        linked = {entry["exe"] for entry in table}
        self.assertIn(os.path.normcase(common.CLI_BUILD_NAME), linked,
                      "even the mmdm.exe link edge is missing: the criterion did not reach the shipped product "
                      "(table=%r)" % (sorted(linked),))
        if gui_build_enabled(BUILD_DIR):
            self.assertIn(os.path.normcase(common.GUI_BUILD_NAME), linked,
                          "the cache has the GUI on, yet the graph has no link edge for mmdm_gui.exe")
        for entry in table:
            self.assertTrue(entry["switch"], entry)
            self.assertIn("link.exe", entry["tools"], entry)

    def test_ii_the_graph_is_newer_than_the_build_descriptions(self):
        self.assertEqual([], stale_graph_problems(BUILD_DIR),
                         "the build description was changed but there was no configure+build, so this graph cannot serve as a criterion")

    def test_iii_dropping_the_switch_is_red_and_names_every_exe(self):
        doctored = strip_switch(self.graph)
        self.assertNotEqual(self.graph, doctored,
                            "the counter-evidence did not reach the graph: that switch is not in this graph in the first place (is the positive control invalid?)")
        problems, table = graph_problems(doctored, self.rules, self.expected)
        joined = "\n".join(problems)
        self.assertTrue(problems, "after pulling the switch out it is still green => this criterion is vacuous")
        missing = [line for line in problems if "the link line of" in line]
        self.assertEqual(len(table), len(missing),
                         "every link edge needs one line that names it (table %d rows vs %d reason lines):\n%s"
                         % (len(table), len(missing), joined))
        for entry in table:
            self.assertIn(entry["exe"], joined,
                          "when red it must name which exe it is: %s\n%s" % (entry["exe"], joined))

    def test_iv_the_switch_on_a_non_link_edge_is_red(self):
        doctored = inject_switch_on_an_archive_edge(self.graph)
        self.assertNotEqual(self.graph, doctored)
        problems, _table = graph_problems(doctored, self.rules, self.expected)
        joined = "\n".join(problems)
        self.assertIn("archive-probe.lib", joined, joined)
        self.assertIn("lib.exe", joined,
                      "when red it must make clear that the edge calls the archiver, not the linker:\n%s" % joined)

    def test_v_a_graph_without_any_link_edge_is_red(self):
        problems, table = graph_problems("", self.rules, self.expected)
        joined = "\n".join(problems)
        self.assertTrue(problems, "an empty graph went green: then this criterion judges nothing at all")
        self.assertEqual([], table)
        self.assertIn("has no target", joined)

    def test_vi_the_cache_and_the_graph_agree_about_the_gui(self):
        """双向：缓存说开着 GUI，图里就得有 mmdm_gui 那条链接边；缓存说没开，图里就不许有。
        （不 skip：没有 GUI 也是一个合法的配置，那一边的判决也是判据的一部分。）"""
        problems, table = graph_problems(self.graph, self.rules,
                                          {os.path.normcase(common.CLI_BUILD_NAME)})
        joined = "\n".join(problems)
        linked = {entry["exe"] for entry in table}
        gui = os.path.normcase(common.GUI_BUILD_NAME)
        if gui_build_enabled(BUILD_DIR):
            self.assertIn(gui, linked, joined)
            self.assertIn(common.GUI_BUILD_NAME, joined,
                          "after taking the GUI out of the expected set, the criterion must name it:\n" + joined)
        else:
            self.assertNotIn(gui, linked,
                             "the cache has no trace of the GUI (%s), yet the graph has a link edge for %s"
                             % (os.path.join(BUILD_DIR, "CMakeCache.txt"), common.GUI_BUILD_NAME))


if __name__ == "__main__":
    unittest.main(verbosity=2)
