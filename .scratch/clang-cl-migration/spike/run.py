"""Run a command inside the captured vcvars environment.

env.txt is 'set' output from vcvars64.bat (values already expanded, so they are literal).
Extra KEY=VALUE pairs on the command line are applied on top of it. CreateProcess resolves
the program against the *parent* environment, so the executable is resolved here by hand.
"""
import os
import shutil
import subprocess
import sys

ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "env.txt")


def load(path=ENV_FILE):
    env = {}
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            key, sep, value = line.partition("=")
            if not sep or not key:
                continue
            env[key] = value
    return env


def resolve(program, path):
    if os.path.isabs(program) or "\\" in program or "/" in program:
        return program
    found = shutil.which(program, path=path)
    return found or program


def main(argv):
    if not argv:
        sys.stderr.write("run.py: no command\n")
        return 2
    env = load()
    while argv and "=" in argv[0] and not argv[0].startswith("/"):
        key, _, value = argv[0].partition("=")
        env[key] = value
        argv = argv[1:]
    argv = [resolve(argv[0], env.get("PATH", ""))] + list(argv[1:])
    return subprocess.call(argv, env=env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
