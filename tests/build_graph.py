#!/usr/bin/env python3
import json
import os
import shutil
import subprocess


NINJA_ENV = "MMDM_NINJA"
NINJA_FALLBACKS = (
    r"C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe",
    "ninja",
)
GRAPH_TIMEOUT_SECONDS = 120
NINJA_STDOUT_NOISE = ("Active code page:",)


def find_ninja():
    tried = []
    for candidate in (os.environ.get(NINJA_ENV),) + NINJA_FALLBACKS:
        if not candidate:
            tried.append("$%s (not set)" % NINJA_ENV)
            continue
        resolved = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        tried.append("%s -> %s" % (candidate, resolved or "not found"))
        if resolved and os.path.isfile(resolved):
            return resolved, tried
    return None, tried


def can_be_started(path):
    if os.name != "nt":
        return True
    if os.path.splitext(path)[1].lower() in (".cmd", ".bat"):
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(2) == b"MZ"
    except OSError:
        return False


def ninja_stdout_lines(text):
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(NINJA_STDOUT_NOISE):
            yield line


def ninja_node_path(build_dir, name):
    return os.path.normcase(os.path.normpath(os.path.join(build_dir, name)))


class BuildGraph(object):
    def __init__(self, build_dir, ninja=None, runner=None, timeout=GRAPH_TIMEOUT_SECONDS):
        self.build_dir = os.path.abspath(build_dir) if build_dir else None
        self.runner = runner or subprocess.run
        self.timeout = timeout
        if ninja is None:
            self.ninja, self.ninja_tried = find_ninja()
        else:
            self.ninja, self.ninja_tried = ninja, ["%s (given explicitly)" % ninja]
        self.tried = []
        self.attempt_failures = []
        self._deps = None
        self._deps_note = None

    def _run(self, args):
        if not self.ninja:
            self.tried.append("ninja not found (tried: %s)" % "; ".join(self.ninja_tried))
            return None
        if not self.build_dir or not os.path.isdir(self.build_dir):
            self.tried.append("build directory does not exist: %r" % (self.build_dir,))
            return None
        if not can_be_started(self.ninja):
            self.tried.append(
                "ninja is not a program that can be started: %s (it has neither a Windows image"
                " header nor a .cmd/.bat body; it is refused here instead of being started, because"
                " handing it to the system loader puts a modal dialog in the middle of an unattended"
                " run)" % self.ninja)
            return None
        command = [self.ninja, "-C", self.build_dir] + list(args)
        self.tried.append(" ".join(command))
        try:
            return self.runner(command, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            self.note_attempt_failure("%s did not answer within %gs" % (" ".join(command), self.timeout),
                                      exc)
            return None
        except OSError as exc:
            self.note_attempt_failure("%s could not be started" % " ".join(command), exc)
            return None
        except subprocess.SubprocessError as exc:
            self.note_attempt_failure("%s could not be run" % " ".join(command), exc)
            return None

    def note_attempt_failure(self, what, exc):
        reason = "%s (%s: %s)" % (what, type(exc).__name__, exc)
        self.attempt_failures.append(reason)
        self.tried.append(reason)

    def unproven(self):
        return "; ".join(self.attempt_failures)

    def tried_text(self):
        return " | ".join(list(self.ninja_tried) + list(self.tried))

    @staticmethod
    def _first_line(text):
        for line in ninja_stdout_lines(text):
            if line.strip():
                return line.strip()
        return ""

    def deps_map(self):
        if self._deps is None:
            proc = self._run(["-t", "deps"])
            if proc is None or proc.returncode != 0:
                self._deps = {}
                self._deps_note = "ninja -t deps is unavailable (rc=%s %s)" % (
                    getattr(proc, "returncode", "?"),
                    self._first_line((getattr(proc, "stderr", "") or "")
                                     + (getattr(proc, "stdout", "") or "")))
            else:
                self._deps = self._parse_deps(proc.stdout)
                self._deps_note = None
        return self._deps, self._deps_note

    def _parse_deps(self, text):
        table = {}
        current = None
        for line in ninja_stdout_lines(text):
            if line.startswith("    "):
                if current is not None:
                    table[current].add(ninja_node_path(self.build_dir, line.strip()))
            elif line.strip():
                current = ninja_node_path(self.build_dir, line.split(":", 1)[0].strip())
                table.setdefault(current, set())
        return table

    def module_map(self, object_paths):
        table = {}
        for object_path in object_paths:
            record_path = object_path + ".ddi"
            if not os.path.isfile(record_path):
                continue
            try:
                with open(record_path, encoding="utf-8", errors="replace") as handle:
                    data = json.load(handle)
            except (OSError, ValueError) as exc:
                raise AssertionError("%s is not readable: %s" % (record_path, exc))
            requires, provides = set(), set()
            for rule in data.get("rules", []):
                for item in rule.get("requires", []):
                    requires.add(item.get("logical-name", ""))
                for item in rule.get("provides", []):
                    provides.add(item.get("logical-name", ""))
            requires.discard("")
            provides.discard("")
            table[object_path] = {"requires": requires, "provides": provides}
        return table
