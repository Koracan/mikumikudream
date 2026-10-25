"""Populate one toy tree: identical layout under two different absolute roots.

usage: populate.py <tree dir>
One quoted include (local.h, found next to the includer), one header found through an include
directory (third_party/dep/dep.h), and a system header.
"""
import os
import sys

SRC_DIR = "$" + "{CMAKE_CURRENT_SOURCE_DIR}/third_party"

CMAKE = ("cmake_minimum_required(VERSION 3.20)\n"
         "project(toy CXX)\n"
         "add_executable(toy src/main.cpp)\n"
         "target_include_directories(toy PRIVATE \"" + SRC_DIR + "\")\n"
         "target_compile_features(toy PRIVATE cxx_std_17)\n")

MAIN = """#include "local.h"
#include <dep/dep.h>
#include <cstdio>

int main() { std::printf("%d %d\\n", local_value(), dep_value()); return 0; }
"""

LOCAL_H = """#pragma once
inline int local_value() { return 7; }
"""

DEP_H = """#pragma once
inline int dep_value() { return 11; }
"""

FILES = (("CMakeLists.txt", CMAKE), ("src/main.cpp", MAIN), ("src/local.h", LOCAL_H),
         ("third_party/dep/dep.h", DEP_H))


def main(argv):
    root = os.path.abspath(argv[0])
    for relative, text in FILES:
        path = os.path.join(root, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
