#!/usr/bin/env python3
import json
import os
import sys


def _load_graph():
    path = os.environ.get("FAKE_NINJA_GRAPH", "")
    if not path or not os.path.isfile(path):
        sys.stderr.write("ninja: error: loading 'build.ninja': The system cannot find the file specified.\n")
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        sys.stderr.write("ninja: error: loading 'build.ninja': %s\n" % exc)
        return None


def main(argv):
    args = argv[1:]
    if len(args) < 4 or args[0] != "-C" or args[2] != "-t":
        sys.stderr.write("fake-ninja: usage: fake_ninja.py -C <dir> -t <inputs|deps|targets> [target]\n")
        return 2
    tool = args[3]
    graph = _load_graph()
    if graph is None:
        return 1
    targets = graph.get("targets") or {}
    if tool == "inputs":
        target = args[4] if len(args) > 4 else ""
        if target not in targets:
            sys.stderr.write("ninja: error: unknown target '%s'\n" % target)
            return 1
        for node in targets[target]:
            sys.stdout.write(node + "\n")
        return 0
    if tool == "targets":
        nodes = []
        for target, deps in sorted(targets.items()):
            nodes.append(target)
            nodes.extend(deps)
        for output, deps in sorted((graph.get("deps") or {}).items()):
            nodes.append(output)
            nodes.extend(deps)
        for node in sorted(set(nodes)):
            sys.stdout.write("%s: phony\n" % node)
        return 0
    if tool == "deps":
        for output, deps in sorted((graph.get("deps") or {}).items()):
            sys.stdout.write("%s: #deps %d, deps mtime 1 (VALID)\n" % (output, len(deps)))
            for dep in deps:
                sys.stdout.write("    %s\n" % dep)
        return 0
    sys.stderr.write("fake-ninja: unknown tool %r（只实现 inputs / deps / targets）\n" % tool)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
