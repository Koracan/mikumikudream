"""Write a hand-authored build.ninja for one toy tree.

usage: gen_ninja.py <tree> <deps> <cache>
  deps   msvc | depfile | msvc-cl
  cache  ccache | sccache | none

deps spells the dependency channel the way CMake does per compiler:
  msvc     /showIncludes                     + ninja deps = msvc   (what CMake writes for cl)
  depfile  -clang:-MD -clang:-MT -clang:-MF  + ninja deps = gcc    (what CMake writes for clang-cl)
  msvc-cl  the /showIncludes rule again, but with cl.exe: the control run
Output directory: <tree>/build-<deps>-<cache>-<compiler>.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CLANG_CL = r"C:\Users\korac\AppData\Local\mise\installs\clang\23.1.4\Library\bin\clang-cl.exe"
CL = (r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Tools\MSVC"
      r"\14.51.36231\bin\HostX64\x64\cl.exe")
LAUNCHERS = {
    "ccache": r"C:\Users\korac\AppData\Local\mise\shims\ccache.exe",
    "sccache": r"C:\Users\korac\AppData\Local\mise\shims\sccache.exe",
    "none": "",
}

TEMPLATE = r"""ninja_required_version = 1.5
msvc_deps_prefix = {deps_prefix}

root = {root}

rule cxx
  command = {launcher}"{compiler}" /nologo -TP /DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD {deps_args} /I$root\third_party /Fo$out -c $in
  deps = {deps_mode}
{depfile_line}  description = CXX $out

rule link
  command = "{compiler}" /nologo /Fe$out $in
  description = LINK $out

build obj\main.obj: cxx $root\src\main.cpp
build toy.exe: link obj\main.obj
"""


def main(argv):
    tree, deps, cache = argv[0], argv[1], argv[2]
    compiler = CL if deps.endswith("-cl") else CLANG_CL
    channel = deps.replace("-cl", "")
    root = os.path.abspath(os.path.join(HERE, tree)).replace("/", "\\")
    tag = os.path.splitext(os.path.basename(compiler))[0]
    out = os.path.join(HERE, tree, "build-%s-%s-%s" % (deps, cache, tag))
    os.makedirs(os.path.join(out, "obj"), exist_ok=True)
    launcher = LAUNCHERS[cache]
    launcher = (launcher + " ") if launcher else ""
    # cl prints the prefix localized; clang-cl always prints it in English.
    deps_prefix = "Note: including file: " if compiler == CLANG_CL else "注意: 包含文件: "
    if channel == "msvc":
        deps_args, deps_mode, depfile_line = "/showIncludes", "msvc", ""
    else:
        deps_args = r"-clang:-MD -clang:-MT$out -clang:-MFobj\main.obj.d"
        deps_mode = "gcc"
        depfile_line = "  depfile = obj\\main.obj.d\n"
    text = TEMPLATE.format(root=root, launcher=launcher, compiler=compiler,
                           deps_args=deps_args, deps_mode=deps_mode,
                           depfile_line=depfile_line, deps_prefix=deps_prefix)
    path = os.path.join(out, "build.ninja")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
