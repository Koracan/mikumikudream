#!/usr/bin/env python3
"""What an item gets in its child process: params, the binary for its surface, the standard assets,
scratch space, extra readings, and the product's own python entry.

run_product(argv) prepends the surface binary to argv (["python", script, "--", ...]);
gui_script(code, args) writes code into the item's scratch and runs it with the gui binary.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth  # noqa: E402
import hashing  # noqa: E402
import tmp_root  # noqa: E402

SURFACES = ("cli", "gui")

ASSETS = {
    "model": ("asset.model", ground_truth.require_miku),
    "motion": ("asset.motion", ground_truth.require_lamb),
}


def _existing(path):
    if not path:
        return None
    path = os.path.abspath(path)
    return path if os.path.isfile(path) else None


class Env:
    def __init__(self, item, surface, params, cli, gui):
        if surface not in SURFACES:
            raise ValueError("surface %r is not one of %s" % (surface, ", ".join(SURFACES)))
        self.params = dict(params)
        self.surface = surface
        self._item = item
        self._cli = _existing(cli)
        self._gui = _existing(gui)
        self._readings = {}
        self._scripts = 0

    @property
    def exe(self):
        return self._cli if self.surface == "cli" else self._gui

    @property
    def readings(self):
        return dict(self._readings)

    def record(self, key, value):
        self._readings[str(key)] = value

    def asset(self, kind):
        try:
            key, resolve = ASSETS[kind]
        except KeyError:
            raise ValueError("env.asset(%r): the standard assets are model and motion" % (kind,))
        path = os.path.abspath(resolve())
        self.record(key, path)
        self.record(key + "_sha256", hashing.sha256_file(path))
        self.record(key + "_bytes", os.path.getsize(path))
        return path

    def tmp(self, name):
        base = tmp_root.tmp_dir("bench-" + self._item)
        path = os.path.join(base, name) if name else base
        os.makedirs(path, exist_ok=True)
        return path

    def run_product(self, argv):
        return self._run(self.exe, argv, gui=self.surface == "gui")

    def gui_script(self, code, args=[]):
        self._scripts += 1
        path = os.path.join(self.tmp("scripts"), "script-%d.py" % self._scripts)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(code)
        return self._run(self._gui, ["python", path, "--"] + [str(arg) for arg in args],
                         gui=True)

    def _gui_environment(self):
        try:
            from gui_shell_support import gui_environment
            environment = gui_environment()
        except Exception:
            #   A self-contained gui binary needs no Qt tree; the product's own error is the report.
            return {}
        return {"PATH": environment.qt_bin + os.pathsep + os.environ.get("PATH", "")}

    def _run(self, exe, argv, gui):
        if not exe:
            raise RuntimeError("this item has no %s binary to run" % ("gui" if gui else self.surface))
        command = [exe] + [str(part) for part in argv]
        environment = os.environ.copy()
        if gui:
            environment.update(self._gui_environment())
        proc = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        return proc.returncode, proc.stdout or "", proc.stderr or ""
