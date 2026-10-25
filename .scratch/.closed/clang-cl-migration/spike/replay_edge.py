"""Replay the exact command ninja would run for one edge, and show its raw output.

usage: replay_edge.py <build dir> <target>

ninja swallows a successful command's output, so the bytes the compiler (or the cache
replaying for it) emitted are only visible by running that same command line by hand.
"""
import os
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NINJA = (r"C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE"
         r"\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe")


def main(argv):
    build, target = argv[0], argv[1]
    build = os.path.abspath(os.path.join(HERE, build))
    listing = subprocess.run([NINJA, "-C", build, "-t", "commands", target],
                             capture_output=True, text=True)
    for line in [item for item in listing.stdout.splitlines() if item.strip()]:
        print("COMMAND: %s" % line)
        args = [part[1:-1] if len(part) > 1 and part[0] == part[-1] == '"' else part
                for part in shlex.split(line, posix=False)]
        proc = subprocess.run(args, cwd=build, capture_output=True, text=True,
                              errors="replace", env=os.environ)
        out = (proc.stdout + proc.stderr).replace("\r\n", "\n")
        # cl prints the prefix localized on this machine (escaped here: the repo keeps CJK out of
        # code string literals); clang-cl always prints it in English.
        count = out.count("including file") + out.count("\u5305\u542b\u6587\u4ef6")
        print("rc=%d  include-lines=%d" % (proc.returncode, count))
        print("--- raw output ---")
        print(out.rstrip("\n"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
