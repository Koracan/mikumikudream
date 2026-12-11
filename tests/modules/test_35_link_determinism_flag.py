#!/usr/bin/env python3
# SELF-TEST-MODULE: build/build.ninja -- every link edge carries the deterministic-link flag
import os
import re
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.toolchain import gui_cache_guard          # noqa: E402
from tools.portable import portable_common as common   # noqa: E402
import run_all                  # noqa: E402

BUILD_DIR = os.path.join(ROOT, "build")
GRAPH_NAME = "build.ninja"
RULES_REL = os.path.join("CMakeFiles", "rules.ninja")

SWITCH = "/brepro"
LINK_TOOL = re.compile(r"(?<![A-Za-z0-9_.])link\.exe\b", re.IGNORECASE)
EXE_NAME = re.compile(r"[A-Za-z0-9_.+-]+\.exe", re.IGNORECASE)

EXTRA_LINKED_EXES = {
    "mmdm_io_selftest.exe": "the selftest exe of src/io: it does not go into the package, but it is linked by the same link edge as the shipped products",
    "motion_sampler_key_order_test.exe": "the key-order selftest exe: a selftest inside src/eval, it does not go into the package",
    "hash_kernels_test.exe": "the hash-kernels selftest exe: the SHA-256 accelerator against the portable kernel, which is the one agreement no compiler checks; a selftest inside src/core, it does not go into the package",
    "key_map_height_test.exe": "the frame-map selftest exe: the height of a key map is a function of the frames it holds, which no signature states; a selftest inside src/core, it does not go into the package",
}



def shipped_exe_names():
    return sorted({os.path.normcase(name) for name, _package in common.EXE_MAP})


def has_switch(flags):
    for token in (flags or "").split():
        if token.strip('"').lower() == SWITCH:
            return True
    return False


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


def parse_statements(text):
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
    commands = {}
    for head, variables in parse_statements(rules_text):
        if head.startswith("rule "):
            commands[head[len("rule "):].strip()] = variables.get("command", "")
    return commands


def command_tools(command):
    return sorted({match.lower() for match in EXE_NAME.findall(command or "")})


def link_edges(graph_text, rules_text):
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
    text = " ".join((flags or "").split())
    return text if len(text) <= limit else text[:limit] + "... (%d characters in all)" % len(text)


def expected_exe_names(build_dir):
    names = set(shipped_exe_names())
    if not gui_build_enabled(build_dir):
        names.discard(os.path.normcase(common.GUI_BUILD_NAME))
        if common.LAUNCHER_BUILD_NAME:
            names.discard(os.path.normcase(common.LAUNCHER_BUILD_NAME))
    return names


def gui_build_enabled(build_dir):
    cache = os.path.join(build_dir, "CMakeCache.txt")
    if not os.path.isfile(cache):
        return False
    return bool(gui_cache_guard.gui_markers(cache))


def graph_problems(graph_text, rules_text, expected):
    problems = []
    edges = link_edges(graph_text, rules_text)
    table = [{"exe": name, "rule": rule, "switch": has_switch(flags), "tools": tools}
             for name, rule, flags, tools in edges]
    if not edges:
        problems.append("this graph has not one link.exe edge: the criterion has no target (did it read the wrong "
                        "file, or does this build really have no executable target?)")
        return problems, table

    linked = {name for name, _rule, _flags, _tools in edges}
    for name in sorted(set(expected) - linked):
        problems.append("%s, which this configuration should have, has **no** link.exe edge in this graph (is it "
                        "no longer linked?)" % name)
    explained = {os.path.normcase(name) for name in EXTRA_LINKED_EXES}
    for name, rule, _flags, _tools in edges:
        if name in expected or name in explained:
            continue
        problems.append("one extra link edge %s (rule %s): it is neither a shipped product nor on the "
                        "EXTRA_LINKED_EXES exception list -- either write it in and say why, or it "
                        "should not exist" % (name, rule))
    for name in sorted(explained - linked):
        problems.append("%s on the exception list is not among this graph's link edges (is the list stale?)" % name)
    for name, _rule, flags, _tools in edges:
        if not has_switch(flags):
            problems.append("the link line of %s has no %s (the LINK_FLAGS it got: %s)" % (name, SWITCH, brief(flags)))
    # CMake 在 Ninja 下会静默丢掉静态库的链接选项，这条臂在树上触发不到。
    for name, rule, flags, tools in non_link_edges_with_switch(graph_text, rules_text):
        problems.append("%s is not a link.exe edge (rule %s calls %s) yet it carries %s: the link switch landed "
                        "where there is no link step, which is meaningless for %s (LINK_FLAGS=%r)"
                        % (name, rule, ", ".join(tools), SWITCH, ", ".join(tools), brief(flags)))
    return problems, table


def stale_graph_problems(build_dir):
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


def load_graph(build_dir=BUILD_DIR):
    with open(os.path.join(build_dir, GRAPH_NAME), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def load_rules(build_dir=BUILD_DIR):
    with open(os.path.join(build_dir, RULES_REL), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


MSVC_ONLY = "the switch this case judges is MSVC's /Brepro and the edges it reads name link.exe: an ELF link"
MSVC_ONLY += " writes no build timestamp to pin down (cmake/mmdm_common.cmake applies nothing here)"


class EveryLinkEdgeIsDeterministicTest(unittest.TestCase):
    def setUp(self):
        self.graph = load_graph()
        self.rules = load_rules()
        self.expected = expected_exe_names(BUILD_DIR)

    @unittest.skipUnless(os.name == "nt", MSVC_ONLY)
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

    @unittest.skipUnless(os.name == "nt", MSVC_ONLY)
    def test_iii_dropping_the_switch_is_red(self):
        doctored = strip_switch(self.graph)
        self.assertNotEqual(self.graph, doctored,
                            "the counter-evidence did not reach the graph: that switch is not in this graph in the first place (is the positive control invalid?)")
        problems, _table = graph_problems(doctored, self.rules, self.expected)
        self.assertTrue(problems, "after pulling the switch out it is still green => this criterion is vacuous")

if __name__ == "__main__":
    unittest.main(verbosity=2)
