#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import io
import os
import re
import tarfile
import zipfile

from tools.common import local_root
from tools.runtime import python_embed

REPO_ROOT = local_root.REPO_ROOT

IS_WINDOWS = os.name == "nt"
PACKAGE_PLATFORM = "win64" if IS_WINDOWS else "linux-x64"
ARCHIVE_SUFFIX = ".zip" if IS_WINDOWS else ".tar.gz"

SCRIPT_PACKAGE_DIR = "%s/mmdm" % python_embed.SCRIPTS_DIR_NAME

#  The stub of mmdm.ops that ships beside the scripts: printed by the program itself (--python-stub), so the file an
#  editor reads comes from the same generator that built the module at start-up.
OPS_STUB_DIR = SCRIPT_PACKAGE_DIR
OPS_STUB_PATH = OPS_STUB_DIR + "/ops.pyi"
PY_TYPED_PATH = OPS_STUB_DIR + "/py.typed"


def stub_definitions(text):
    """stub 里 `def` 的行数：一个算子一条，读出来只为了报数。"""
    return len([line for line in str(text).splitlines() if line.startswith("def ")])


def write_stub(package_dir, stub_text):
    lines = []
    stub_path = os.path.join(package_dir, OPS_STUB_PATH.replace("/", os.sep))
    os.makedirs(os.path.dirname(stub_path), exist_ok=True)
    with io.open(stub_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(stub_text)
    lines.append("[INFO] %s <- generated:ops-stub (%d bytes; the generator that built the module at start-up,"
                 " printed in its stub form: %d definition(s))"
                 % (OPS_STUB_PATH, len(stub_text.encode("utf-8")), stub_definitions(stub_text)))
    typed_path = os.path.join(package_dir, PY_TYPED_PATH.replace("/", os.sep))
    with open(typed_path, "wb") as handle:
        handle.write(b"")
    lines.append("[INFO] %s <- generated:py-typed (%d bytes; an empty marker, so no line ending of it can vary with"
                 " the platform)" % (PY_TYPED_PATH, os.path.getsize(typed_path)))
    return lines


def walk_files(root):
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            found.append(os.path.relpath(full, root).replace("\\", "/"))
    return sorted(found)


def archive_names(archive):
    """归档里的成员名（不解开）。"""
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as handle:
            return sorted(handle.namelist())
    with tarfile.open(archive, "r:gz") as handle:
        return sorted(member.name for member in handle.getmembers() if member.isfile())


def extract_archive(archive, dest):
    os.makedirs(dest, exist_ok=True)
    if archive.endswith(".zip"):
        return extract_zip(archive, dest)
    with tarfile.open(archive, "r:gz") as handle:
        names = [member.name for member in handle.getmembers() if member.isfile()]
        handle.extractall(dest)
    return sorted(names)


def extract_zip(archive, dest):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        names = sorted(handle.namelist())
        for name in names:
            handle.extract(name, dest)
    return names


PROJECT_VERSION_RE = re.compile(
    r"^\s*project\s*\(\s*MikuMikuDream\s+VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)", re.M)


def project_version(root=REPO_ROOT):
    with io.open(os.path.join(root, "CMakeLists.txt"), encoding="utf-8", errors="replace") as handle:
        found = PROJECT_VERSION_RE.search(handle.read())
    return found.group(1) if found else None


KEEP_ENV = ("SystemRoot", "SystemDrive", "windir", "ComSpec", "PATHEXT", "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME", "TEMP", "TMP")


PURIFIED_PATH = "/usr/bin:/bin"

_purified_home = []


def purified_home():
    if not _purified_home:
        import tempfile
        home = os.path.join(tempfile.gettempdir(), "mmdm-purified-home")
        os.makedirs(home, exist_ok=True)
        _purified_home.append(home)
    return _purified_home[0]


def purified_env(extra=None):
    if not IS_WINDOWS:
        #   HOME 与 TMPDIR 指向临时位置，产品的写入落在包外。
        #   PYTHONDONTWRITEBYTECODE 让解释器不要把 __pycache__ 写进包里。
        env = {"PATH": PURIFIED_PATH, "HOME": purified_home(),
               "TMPDIR": os.environ.get("TMPDIR") or "/tmp",
               "PYTHONDONTWRITEBYTECODE": "1"}
        env.update(extra or {})
        return env
    env = {name: os.environ[name] for name in KEEP_ENV if name in os.environ}
    env["PATH"] = r"C:\Windows\system32;C:\Windows"
    #   解释器第一次 import 会把 __pycache__ 写进它读的目录，也就是包里；验收不该由它改包。
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in [name for name in env if name.startswith("MMDM_")]:
        del env[name]
    env["TEMP"] = env.get("TEMP") or os.environ.get("TEMP") or r"C:\Windows\Temp"
    env["TMP"] = env["TEMP"]
    env.update(extra or {})
    return env


def is_inside(path, tree):
    if not path or not tree:
        return False
    path = os.path.normcase(os.path.abspath(path))
    tree = os.path.normcase(os.path.abspath(tree))
    if path == tree:
        return True
    return path.startswith(tree.rstrip("\\") + os.sep)


def work_dir_outside(*excluded):
    import tempfile
    tried = []
    candidates = []
    for name in ("TEMP", "TMP"):
        value = os.environ.get(name)
        if value:
            candidates.append(("%s=%s" % (name, value), value))
    candidates.append(("tempfile.gettempdir()", tempfile.gettempdir()))
    outside = [os.path.abspath(item) for item in excluded if item]
    for label, base in candidates:
        base = os.path.abspath(base)
        inside = [tree for tree in outside if is_inside(base, tree)]
        tried.append("%s -> %s%s" % (label, base, "(inside %s)" % inside[0] if inside else ""))
        if inside or not os.path.isdir(base):
            continue
        try:
            probe = tempfile.mkdtemp(prefix="mmdm-work-probe-", dir=base)
            os.rmdir(probe)
        except OSError as exc:
            tried.append("    creating a directory there and deleting it again: failed (%s)" % exc)
            continue
        return tempfile.mkdtemp(prefix="mmdm-portable-work-", dir=base), tried
    return None, tried


def with_library_env(env, dirs):
    if not dirs:
        return env
    joined = os.pathsep.join(os.path.abspath(directory) for directory in dirs)
    if IS_WINDOWS:
        env["PATH"] = joined + os.pathsep + env.get("PATH", "")
    else:
        env["LD_LIBRARY_PATH"] = joined
    return env
