#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试替身（TEST DOUBLE）：一个**假的 ninja**，只用来给合成树提供"构建图"。

**不是 ninja 的代码**，也没打算兼容它：票 22 之后，tests/run_all.py 的陈旧判定要**问构建图**
（`ninja -C <build> -t inputs <target>` 与 `-t deps`）。合成树里没有真构建图（也不想在测试里
编译一遍），所以这里做一个只实现那两个工具的最小替身 —— 让用例能**确定性地**摆布"谁喂谁"，
而且不依赖本机装没装 ninja（真 ninja 的路径与版本是另一件事）。

图从环境变量 `FAKE_NINJA_GRAPH` 指向的 JSON 读：

    {"targets": {"mmdm.exe": ["../src/main.cpp", "src/CMakeFiles/mmdm.dir/main.cpp.obj"], ...},
     "deps":    {"src/CMakeFiles/mmdm.dir/main.cpp.obj": ["../src/core/scene.h"]}}

节点名的形态照真 ninja（相对 `-C <dir>` 的目录；真 ninja 在 CMake 生成的图里就是 `../src/...`）。

行为（照真 ninja 的**形态**，别自己发明）：
  * `-C <dir> -t inputs <target>`：图里有 ⇒ 逐行打印节点、rc=0；
    没有 ⇒ rc=1 + `ninja: error: unknown target '<t>'`（真 ninja 就是这两句）；
  * `-C <dir> -t deps`：逐行 `<out>: #deps N, deps mtime 1 (VALID)` + 缩进的依赖行；
  * `-C <dir> -t targets all`：`<节点>: phony` —— 守卫拿它区分「图里有别的节点」与「图是空的」；
  * 图文件读不到 ⇒ rc=1 + `ninja: error: loading 'build.ninja': ...`（模拟"构建图不可用"）；
  * 别的用法 ⇒ rc=2 + usage（本守卫不该用到）。

用法（由测试写一个 .cmd 包一层，因为守卫是按"可执行文件路径"调 ninja 的）：

    @echo off
    "<python>" "<repo>/tests/fake_ninja_for_tests/fake_ninja.py" %*
"""
import json
import os
import sys


def _load_graph():
    """读图；读不到就照真 ninja 的样子报"构建图加载失败"并返回 None。"""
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
        # `-t targets all`：把图里出现过的**节点**都列出来（形态照真 ninja：`<节点>: <rule>`）。
        # 守卫用它区分两种 "unknown target"：图里有别的节点（= 这次配置不建这个 exe ⇒ foreign）
        # vs 图里一个节点都没有（= build.ninja 是空的 / 被改坏 ⇒ 保守）。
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
