#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.runtime import python_embed                # noqa: E402
from tools.runtime import verify_python_pin as pin    # noqa: E402

IS_WINDOWS = os.name == "nt"
RUNTIME_ENV = "MMDM_PYTHON_RUNTIME"


def run(argv, cwd=None, env=None, input=None):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd, env=env, input=input)


def unset_mmdm_env(extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("MMDM_") and not k.startswith("PYTHON")}
    env.update(extra or {})
    return env


def norm(text):
    return (text or "").replace("\\", "/")


def interpreter_prefix():
    if IS_WINDOWS:
        return os.path.dirname(os.path.abspath(sys.executable))
    return sys.base_prefix or os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))


def runtime_candidates():
    return [("$%s" % RUNTIME_ENV, os.environ.get(RUNTIME_ENV, "")),
            ("the interpreter prefix running this suite (one from the pinned series)", interpreter_prefix())]


def library_dll(prefix):
    if not os.path.isdir(prefix):
        return None
    for name in os.listdir(prefix):
        low = name.lower()
        if low.startswith("python3") and low.endswith(".dll") and low != "python3.dll":
            return name
    return None


def runtime_pieces(prefix):
    if IS_WINDOWS:
        return [("python.exe", os.path.isfile(os.path.join(prefix, "python.exe"))),
                ("Lib/", os.path.isdir(os.path.join(prefix, "Lib"))),
                ("python3XX.dll", library_dll(prefix) is not None)]
    return [("lib/" + python_embed.shared_library_name(), bool(python_embed.prefix_libpython(prefix))),
            ("lib/%s/os.py" % python_embed.stdlib_dir_name(prefix), bool(python_embed.stdlib_dir_name(prefix)))]


def runtime_library(prefix):
    if IS_WINDOWS:
        return library_dll(prefix)
    found = python_embed.prefix_libpython(prefix)
    return os.path.basename(found) if found else None


def find_runtime():
    lines = []
    explicit = os.environ.get(RUNTIME_ENV, "")
    for label, path in runtime_candidates():
        if not path:
            lines.append("[SKIP]   %s: not set" % label)
            continue
        pieces = runtime_pieces(path)
        usable = all(ok for _name, ok in pieces)
        lines.append("[SKIP]   %s: %s (%s)"
                     % (label, path, ", ".join("%s=%s" % (name, "present" if ok else "absent")
                                                 for name, ok in pieces)))
        if label.startswith("$"):
            if path and not usable:
                return None, lines + ["[SKIP]   explicitly given but incomplete => the caller turns red, it does not fall back to the automatic candidates"]
            if usable:
                return path, lines
            continue
        if usable:
            return path, lines
    return None, lines


def missing_reason(lines):
    needs = ("python.exe, Lib/ and python3XX.dll" if IS_WINDOWS
             else "lib/libpythonX.Y.so.1.0 and lib/pythonX.Y/os.py")
    return (("no CPython prefix that can build a \"minimal runtime\" was found (the prefix needs %s all at once).\n"
             "the candidates tried, in lookup order:\n" + "\n".join(lines) + "\n"
             "how to get it back: run with an interpreter from the pinned series (%s), or give $%s=<prefix> explicitly; "
             "the pinned series is in tools/runtime/verify_python_pin.py (= %s).")
            % (needs, sys.executable, RUNTIME_ENV, pin.PIN_SERIES))


def junction(link, target):
    """符号链接要 SeCreateSymbolicLinkPrivilege（管理员或开发者模式），目录联接不要；硬链接不能跨卷（前缀在 C:、暂存目录在 D:）"""
    if not os.path.isdir(target):
        raise AssertionError("mklink /J: the target is not a directory: %s" % target)
    if os.path.lexists(link):
        if os.path.realpath(link) == os.path.realpath(target):
            return "already a junction to %s" % target
        raise AssertionError("mklink /J: refusing to drop a junction onto something that is already there: %s" % link)
    proc = subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "mklink", "/J", link, target],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise AssertionError("mklink /J failed: rc=%d, %s -> %s\n%s"
                             % (proc.returncode, link, target, proc.stdout + proc.stderr))
    if os.path.realpath(link) != os.path.realpath(target):
        raise AssertionError("mklink /J said rc=0 but %s does not resolve to %s" % (link, target))
    return proc.stdout.strip()


def source_stdlib(source):
    if IS_WINDOWS:
        return os.path.join(source, "Lib")
    return os.path.join(source, "lib", python_embed.stdlib_dir_name(source))


def link_or_copy(source, dest):
    try:
        os.link(source, dest)
    except OSError:
        shutil.copyfile(source, dest)


def copy_the_program(source, dest):
    link_or_copy(source, dest)
    if not IS_WINDOWS:
        os.chmod(dest, 0o755)


def stage_prefix(dest, source, shared_stdlib=None):
    """另一个目录里的独立前缀：顶层文件复制，标准库共用（不复制 site-packages），库与扩展模块照平台摆好。"""
    shared = shared_stdlib or source_stdlib(source)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    if IS_WINDOWS:
        for name in os.listdir(source):
            path = os.path.join(source, name)
            if os.path.isfile(path):
                shutil.copyfile(path, os.path.join(dest, name))
        junction(os.path.join(dest, "Lib"), shared)
        junction(os.path.join(dest, "DLLs"), os.path.join(source, "DLLs"))
        return dest
    library = runtime_library(source)
    if not library:
        raise AssertionError("the source prefix carries no runtime library: %s" % source)
    os.makedirs(os.path.join(dest, "lib"))
    shutil.copyfile(os.path.join(source, "lib", library), os.path.join(dest, "lib", library))
    os.symlink(shared, os.path.join(dest, "lib", python_embed.stdlib_dir_name(source)),
               target_is_directory=True)
    return dest


def stage_partial_prefix(dest, source):
    shutil.rmtree(dest, ignore_errors=True)
    if IS_WINDOWS:
        os.makedirs(dest)
        for name in os.listdir(source):
            low = name.lower()
            path = os.path.join(source, name)
            if os.path.isfile(path) and (low.startswith("python3") and low.endswith(".dll")
                                         or low.startswith("vcruntime") and low.endswith(".dll")):
                shutil.copyfile(path, os.path.join(dest, name))
    else:
        library = runtime_library(source)
        os.makedirs(os.path.join(dest, "lib"))
        shutil.copyfile(os.path.join(source, "lib", library), os.path.join(dest, "lib", library))
    return dest


def prefix_only_env(prefix, extra=None):
    env = unset_mmdm_env(extra)
    if IS_WINDOWS:
        env["PATH"] = prefix + os.pathsep + env.get("PATH", "")
    else:
        env["LD_LIBRARY_PATH"] = os.path.join(prefix, "lib") + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    return env
