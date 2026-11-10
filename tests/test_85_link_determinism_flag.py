#!/usr/bin/env python3
"""票 15：删了「cache 与图对 GUI 的意见一致」——cache 里有没有 GUI 由 test_i 的两条（两个 exe 的链接边都在）与「图比构建描述新」判，这一条是同一件事实的第二个来源。重新立的条件：图可以在 cache 说没有 GUI 时仍然有一条 GUI 链接边。

第二轮（误咬表）：又删了空图那条（钉 has no target 这句话）。重新立的条件：空图的形状有一格读数能判。

票 21a：删了「红的理由行数 == 链接边数、每行点名一个 exe」——判的是判据自己那份报告的措辞与形状；拔掉开关就红仍由 test_iii 判、每条边都带开关由 test_i 判。重新立的条件：problems 不再逐边给出。"""
# SELF-TEST-MODULE: build/build.ninja -- every link edge carries the deterministic-link flag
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

import gui_cache_guard          # noqa: E402
import portable_common as common   # noqa: E402
import run_all                  # noqa: E402

BUILD_DIR = os.path.join(ROOT, "build")
GRAPH_NAME = "build.ninja"
RULES_REL = os.path.join("CMakeFiles", "rules.ninja")

# CMake 把开关原样写进 LINK_FLAGS（实测 build.ninja：/machine:x64 /INCREMENTAL:NO /subsystem:console /Brepro）
SWITCH = "/brepro"
LINK_TOOL = re.compile(r"(?<![A-Za-z0-9_.])link\.exe\b", re.IGNORECASE)
EXE_NAME = re.compile(r"[A-Za-z0-9_.+-]+\.exe", re.IGNORECASE)

EXTRA_LINKED_EXES = {
    "mmdm_io_selftest.exe": "the selftest exe of src/io: it does not go into the package, but it is linked by the same link edge as the shipped products",
    "motion_sampler_key_order_test.exe": "the key-order selftest exe: a selftest inside src/eval, it does not go into the package",
    "session_state_shape_test.exe": "ticket 02's instrument: it links the session library (which links no Qt, ticket 04 moved the shape there) and drives the one session-state serializer, so \"the shape lives in a unit a windowless host can link\" is a link-time fact. It does not go into the package",
    "the_answer_shape_test.exe": "ticket 01's instrument: it owns the operators whose answer carries the data half and drives the registry, the --api-json rendering and the Python exit end to end (it links the two front-end source files and Python, exactly like mmdm.exe). It does not go into the package",
    "python_side_cells_test.exe": "ticket 02's instrument: it links the host's three embedded-CPython source files and Python (exactly like mmdm.exe) and runs real scripts, so tests/test_380_the_python_side_grows_three_cells.py can judge the result cell, the stderr text and the interrupt fact without reading the source. It runs in the test tier only, and it does not go into the package",
    "operators_install_test.exe": "ticket 03's instrument: it installs the registry once (it links the composition root and nothing else of its own) and prints the problem list plus the registry it sees, so tests/test_142_operators_install.py can judge them. It does not go into the package",
    "same_frame_beat_test.exe": "the same-frame beat instrument: it drives the session's own beat (the real-time preview's same-frame continuation) and prints what every beat ran as machine-readable rows, so tests/test_176_the_same_frame_beat.py can judge the fast path without reading the source. It does not go into the package",
    "beat_keeps_its_state_test.exe": "ticket 18's instrument: it drives the session's own three kinds of beat (same-frame beats, frame changes, a candidate pose) and prints what each one rebuilt, skinned and handed over as machine-readable rows, so tests/test_265_the_beat_stops_rebuilding_what_it_could_keep.py can judge the readings without reading the source. It does not go into the package",
    "same_frame_rerun_test.exe": "ticket 21's instrument: it drives the session's own two previews through one beat and one same-frame edit of a host bone and prints the world rebuild reason plus the rewinds it paid as machine-readable rows, so tests/test_351_the_same_frame_rerun_belongs_to_export.py can judge which preview owns the same-frame rerun without reading the source. It does not go into the package",
    "model_arms_test.exe": "ticket 11's instrument: it walks the product's evaluator through a two-model scene frame by frame (FK and skin per model) and hands the bytes it published over as files on disk, with the threads, rounds and warning sequence it paid for as machine-readable rows, so tests/test_311..313 can judge two arms against each other without reading the source. It does not go into the package",
    "frame_keys_follow_the_view_test.exe": "the frame-key instrument: it drives the session's own cursor back and forth over two adjacent frames, changes the selection on one frame and holds a candidate on it, and prints the view identity, the view's frame key, the picture key and the hit/miss/invalidation counts as machine-readable rows, so tests/test_418_the_frame_keys_follow_the_view.py can judge that the keys follow the view and that scrubbing back stays a hit without reading the source. It does not go into the package",
    "project_generation_test.exe": "the project-generation instrument: it links the operator API library and the session library, opens a project through the door and prints the two generation numbers (the door's and the session's) before and after a read-only call and a project swap, so tests/test_405_the_generation_says_the_call_changed.py can judge that a call still says whether it changed the session without reading the source. It does not go into the package",
    "bone_key_door_test.exe": "ticket 12's instrument: it links the core value layer alone and drives the bone-key write door end to end, so tests/test_410_the_bone_key_door.py can judge the key's frame, its interpolation and the interpolation curve it hands back without reading the source. It does not go into the package",
    "controller_track_drop_door_test.exe": "ticket 12's instrument: it links the core value layer alone and drives the controller-track drop door, so tests/test_411_the_controller_track_drop.py can judge that dropping a track drops its keys and nothing else without reading the source. It does not go into the package",
    "persistent_vector_paths_test.exe": "ticket 12's instrument: it links the core value layer alone and drives the 32-ary persistent vector through its edit paths, so tests/test_408_the_containers_are_persistent.py can judge the paths without reading the source. It does not go into the package",
    "value_doors_test.exe": "ticket 12's instrument: it links the core value layer alone and drives the sixteen pure write doors plus the undo history as a string of values, so tests/test_412_the_value_doors_round_trip.py can judge the round trip without reading the source. It does not go into the package",
    "the_door_reports_every_call_test.exe": "the door's instrument: it links the operator API library alone, registers four probe entries of its own (one of them calls another through the door) and hangs temporary listeners on the operator call door, so tests/test_384_the_door_reports_every_call.py can judge that every call (a refused one, an unknown operator, a nested one) is reported with its depth and verdict, and what the scope report says. It does not go into the package",
    "the_cancel_never_enters_the_door_on_the_wire_test.exe": "the control port's instrument: it is a host of its"
        " own (it links the composition root's whole operator table, the control port and Python, and it turns the"
        " port's queue on its main thread), so tests/test_430_the_cancel_never_enters_the_door_on_the_wire.py can"
        " judge that a kill's cancel and every scope closing reach the door on the host's own thread, with the host"
        " inside a call when the kill goes out. It does not go into the package",
    "bone_names_test.exe": "the name table's instrument: it links the io layer alone and reads one model file the repository ships, then prints what a bone's name answers against what its own number is (and what the walk over the bones answers), so tests/test_429_a_bone_named_is_the_bone_numbered.py can judge that the two roads answer the same bone without reading the source. It does not go into the package",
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
    # CMake 在 Ninja 下会把静态库的链接选项静默丢掉（实测），所以这条臂今天在树上触发不到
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

    def test_iii_dropping_the_switch_is_red(self):
        doctored = strip_switch(self.graph)
        self.assertNotEqual(self.graph, doctored,
                            "the counter-evidence did not reach the graph: that switch is not in this graph in the first place (is the positive control invalid?)")
        problems, _table = graph_problems(doctored, self.rules, self.expected)
        self.assertTrue(problems, "after pulling the switch out it is still green => this criterion is vacuous")

if __name__ == "__main__":
    unittest.main(verbosity=2)
