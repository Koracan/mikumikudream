"""Can clang-cl compile and link without vcvars — and what does it need instead?

usage: novcvars.py <include-lib | flags-only>
  include-lib  INCLUDE/LIB built from vswhere output, no vcvars, no linker on PATH
  flags-only   no INCLUDE/LIB at all: --target + -imsvc + /link /libpath, linker from PATH
"""
import glob
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CLANG_CL = r"C:\Users\korac\AppData\Local\mise\installs\clang\23.1.4\Library\bin\clang-cl.exe"
VSWHERE = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
MSVC = r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Tools\MSVC\14.51.36231"
SDK = r"D:\Windows Kits\10"
SDK_VERSION = sorted(glob.glob(os.path.join(SDK, "Include", "10.*")))[-1].rsplit(os.sep, 1)[-1]


def paths():
    includes = [os.path.join(MSVC, "include")]
    for part in ("ucrt", "um", "shared"):
        includes.append(os.path.join(SDK, "Include", SDK_VERSION, part))
    libs = [os.path.join(MSVC, "lib", "x64"),
            os.path.join(SDK, "Lib", SDK_VERSION, "ucrt", "x64"),
            os.path.join(SDK, "Lib", SDK_VERSION, "um", "x64")]
    return includes, libs


def main(argv):
    mode = argv[0]
    includes, libs = paths()
    root = os.path.join(HERE, "novcvars")
    os.makedirs(os.path.join(root, "src"), exist_ok=True)
    with open(os.path.join(root, "src", "local.h"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("#pragma once\ninline int local_value() { return 42; }\n")
    with open(os.path.join(root, "src", "main.cpp"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write('#include "local.h"\n#include <string>\n#include <cstdio>\n\n'
                     'int main() {\n    std::string text = "novcvars";\n'
                     '    std::printf("%s %d %zu\\n", text.c_str(), local_value(), text.size());\n'
                     '    return text.size() == 8 ? 0 : 1;\n}\n')
    out_dir = os.path.join(root, "out-" + mode)
    os.makedirs(out_dir, exist_ok=True)
    exe = os.path.join(out_dir, "toy.exe")
    env = {"SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
           "TEMP": os.environ.get("TEMP", r"C:\Windows\Temp"),
           "TMP": os.environ.get("TMP", r"C:\Windows\Temp"),
           "PATH": os.pathsep.join([os.path.dirname(CLANG_CL), r"C:\Windows\System32",
                                    r"C:\Windows"])}
    args = [CLANG_CL, "/nologo", "-std:c++17", "/EHsc", "/O2", "/Fo" + out_dir + "\\",
            "/Fe" + exe]
    if mode == "include-lib":
        env["INCLUDE"] = ";".join(includes)
        env["LIB"] = ";".join(libs)
    else:
        args.append("--target=x86_64-pc-windows-msvc")
        for path in includes:
            args.append("-imsvc" + path)
        args.append(os.path.join(root, "src", "main.cpp"))
        args.append("/link")
        for path in libs:
            args.append("/libpath:" + path)
        env["PATH"] = os.pathsep.join([os.path.dirname(CLANG_CL), os.path.join(MSVC, "bin",
                                                                              "HostX64", "x64"),
                                       r"C:\Windows\System32", r"C:\Windows"])
    if mode == "include-lib":
        args.append(os.path.join(root, "src", "main.cpp"))
    print("mode=%s" % mode)
    print("INCLUDE in env: %s   LIB in env: %s" % ("INCLUDE" in env, "LIB" in env))
    print("PATH=%s" % env["PATH"])
    print("argv=%s" % " ".join(args))
    started = time.perf_counter()
    proc = subprocess.run(args, env=env, capture_output=True, text=True, errors="replace")
    elapsed = time.perf_counter() - started
    print("rc=%d  wall=%.2f s" % (proc.returncode, elapsed))
    for name, text in (("stdout", proc.stdout), ("stderr", proc.stderr)):
        if text.strip():
            print("--- %s ---" % name)
            print(text.replace("\r\n", "\n").strip()[:2000])
    if os.path.isfile(exe):
        run = subprocess.run([exe], env=env, capture_output=True, text=True)
        print("run rc=%d output=%r" % (run.returncode, run.stdout.strip()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
