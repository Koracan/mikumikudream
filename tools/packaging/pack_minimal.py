#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令产出最小发行包目录与归档。

用法：

    <python> tools/packaging/pack_minimal.py
    <python> tools/packaging/pack_minimal.py --print-info
"""
import argparse
import io
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.package_docs import package_names
from tools.packaging.archive import archive, clean_output
from tools.packaging.cli_exit import api_exit, python_stub_exit
from tools.packaging.pack_common import (
    ARCHIVE_SUFFIX, IS_WINDOWS, OPS_STUB_PATH, PACKAGE_PLATFORM, PY_TYPED_PATH, REPO_ROOT,
    SCRIPT_PACKAGE_DIR, project_version, stub_definitions,
)
from tools.runtime import deploy_crt

DEFAULT_BUILD_DIR = "build"
DEFAULT_DIST = "build/dist"
BUILD_DIR_ENV = "MMDM_BUILD_DIR"
PORTABLE_FLAG = "MMDM_PORTABLE_BUILD"
DEV_VALUES = ("OFF", "FALSE", "0", "NO")
SCRIPT_FILES = ("__init__.py", "_callback.py")


class PackUnavailable(Exception):
    """缺构建产物或 Windows CRT 时抛出。"""


def package_name(version):
    return "MikuMikuDream-%s-%s-minimal" % (version, PACKAGE_PLATFORM)


def build_dir_path(explicit=None):
    declared = explicit or os.environ.get(BUILD_DIR_ENV)
    if declared:
        return os.path.abspath(declared)
    return os.path.join(REPO_ROOT, DEFAULT_BUILD_DIR.replace("/", os.sep))


def dev_source_relatives():
    return ((package_names.CLI_PACKAGE_NAME, package_names.MCP_PACKAGE_NAME)
            + tuple("%s/%s" % (SCRIPT_PACKAGE_DIR, name) for name in SCRIPT_FILES))


def find_dev_sources(build_dir):
    found, missing = [], []
    for rel in dev_source_relatives():
        path = os.path.join(build_dir, rel.replace("/", os.sep))
        if os.path.isfile(path):
            found.append((rel, path))
        else:
            missing.append(rel)
    return found, missing


def check_dev_cache(build_dir):
    cache = deploy_crt.build_cache_path(build_dir)
    if not os.path.isfile(cache):
        return 2, ["[FAIL] the dev build is not configured: %s is missing; run mise run build first" % cache]
    value = deploy_crt.cache_entry(PORTABLE_FLAG, build_dir)
    if value is None:
        return 2, ["[FAIL] %s does not record %s, so this directory cannot be told apart from a portable build"
                   % (cache, PORTABLE_FLAG)]
    if value.strip().upper() not in DEV_VALUES:
        return 2, ["[FAIL] this build directory is not the dev build (%s=%s in %s): a minimal package ships"
                   " neither python/ nor lib/, so it installs only the dev (OFF) build; run mise run minimal-pack"
                   % (PORTABLE_FLAG, value, cache)]
    return 0, ["[OK] the build directory is the dev build: %s=%s (%s)" % (PORTABLE_FLAG, value, cache)]


def python_prefix(build_dir):
    for key in ("MMDM_PYTHON_ROOT", "Python3_ROOT_DIR"):
        value = deploy_crt.cache_entry(key, build_dir)
        if value:
            return value
    return os.environ.get("MMDM_PYTHON_ROOT", "")


def python_library_dirs(build_dir):
    prefix = python_prefix(build_dir)
    if not prefix:
        return []
    if IS_WINDOWS:
        return [prefix]
    return [os.path.join(prefix, "lib")]


def generate_licenses(package_dir):
    try:
        from tools.runtime import minimal_licenses
    except Exception as exc:
        return 2, ["[FAIL] tools.runtime.minimal_licenses is not available: %s" % exc]
    try:
        minimal_licenses.copy_licenses(package_dir)
    except Exception as exc:
        return 2, ["[FAIL] tools.runtime.minimal_licenses.copy_licenses failed: %s" % exc]
    return 0, ["[INFO] licenses/ <- tools.runtime.minimal_licenses.copy_licenses"]


def generate_documents(package_dir, payload):
    try:
        from tools.package_docs import minimal_docs
    except Exception as exc:
        return 2, ["[FAIL] tools.package_docs.minimal_docs is not available: %s" % exc]
    try:
        minimal_docs.write_documents(package_dir, payload)
    except Exception as exc:
        return 2, ["[FAIL] tools.package_docs.minimal_docs.write_documents failed: %s" % exc]
    return 0, ["[INFO] the readmes and documents <- tools.package_docs.minimal_docs.write_documents"]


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
    return 0, lines


def install(package_dir, build_dir):
    lines = []
    rc, more = check_dev_cache(build_dir)
    lines += more
    if rc != 0:
        return rc, lines
    found, missing = find_dev_sources(build_dir)
    if missing:
        raise PackUnavailable(
            "[SKIP] the dev build products are not there: %s is missing %s -- a minimal package is installed"
            " from the dev build.\n  build it with: mise run build (MMDM_BUILD_DIR=%s)\n"
            "  or run the whole packaging with: mise run minimal-pack"
            % (build_dir, ", ".join(missing), build_dir))
    os.makedirs(package_dir, exist_ok=True)
    for rel, source in found:
        target = os.path.join(package_dir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(source, target)
        lines.append("[INFO] %s <- %s" % (rel, source))
    rc, more = deploy_crt.collect(package_dir, build_dir=build_dir)
    lines += more
    if rc == 4:
        raise PackUnavailable("[SKIP] a minimal package on Windows needs the app-local VC++ runtime.\n  %s"
                              % "\n  ".join(more))
    if rc != 0:
        return rc, lines
    rc, more = deploy_crt.dedupe_vcruntime(package_dir, prefer_dirs=("",))
    lines += more
    if rc != 0:
        return rc, lines
    rc, more = generate_licenses(package_dir)
    lines += more
    if rc != 0:
        return rc, lines
    library_dirs = python_library_dirs(build_dir)
    lines.append("[INFO] CPython library directories for running the packaged CLI: %s"
                 % (", ".join(library_dirs) or "(none named by the build cache)"))
    cli = os.path.join(package_dir, package_names.CLI_PACKAGE_NAME)
    payload, more = api_exit(cli, library_dirs=library_dirs, excluded=(package_dir,))
    lines += more
    if payload is None:
        return 2, lines
    rc, more = generate_documents(package_dir, payload)
    lines += more
    if rc != 0:
        return rc, lines
    stub_text, more = python_stub_exit(cli, library_dirs=library_dirs, excluded=(package_dir,))
    lines += more
    if stub_text is None:
        return 2, lines
    rc, more = write_stub(package_dir, stub_text)
    lines += more
    return rc, lines


def pack(build_dir, dist):
    version = project_version() or "0.0.0"
    name = package_name(version)
    package_dir = os.path.join(dist, name)
    archive_path = os.path.join(dist, name + ARCHIVE_SUFFIX)
    clean_output(package_dir, archive_path)
    rc, lines = install(package_dir, build_dir)
    if rc != 0:
        return rc, lines
    archive(package_dir, archive_path)
    lines.append("[OK] the package directory is filled: %s" % package_dir)
    lines.append("[OK] the archive is built: %s" % archive_path)
    lines.append("[INFO]   %d bytes" % os.path.getsize(archive_path))
    return 0, lines


def print_info(build_dir, dist):
    version = project_version() or "0.0.0"
    name = package_name(version)
    cache = deploy_crt.build_cache_path(build_dir)
    flag = deploy_crt.cache_entry(PORTABLE_FLAG, build_dir) if os.path.isfile(cache) else None
    print("[INFO] package name: %s (the archive is %s%s)" % (name, name, ARCHIVE_SUFFIX))
    print("[INFO] version: %s (top-level CMakeLists.txt)" % version)
    print("[INFO] build directory: %s (dev build: %s=%s)"
          % (build_dir, PORTABLE_FLAG, flag if flag is not None else "(not recorded)"))
    print("[INFO] build cache: %s%s" % (cache, "" if os.path.isfile(cache) else " (missing)"))
    for rel in dev_source_relatives():
        source = os.path.join(build_dir, rel.replace("/", os.sep))
        print("[%s] %s <- %s" % ("OK" if os.path.isfile(source) else "  ", rel, source))
    print("[INFO] CPython library directories: %s"
          % (", ".join(python_library_dirs(build_dir)) or "(none named by the build cache)"))
    print("[INFO] package directory: %s" % os.path.join(dist, name))
    print("[INFO] output directory: %s" % dist)
    print("[INFO] documents: tools.package_docs.minimal_docs.write_documents(package_dir, payload)")
    print("[INFO] licenses: tools.runtime.minimal_licenses.copy_licenses(package_dir)")
    print("[INFO] fetch back with: mise run minimal-pack")


def main(argv=None):
    parser = argparse.ArgumentParser(description="produce the minimal package directory and archive")
    parser.add_argument("--build-dir", default=None,
                        help="the dev build directory (default $MMDM_BUILD_DIR, otherwise build)")
    parser.add_argument("--dist", default=None, help="the output directory (default build/dist)")
    parser.add_argument("--print-info", action="store_true", help="print the inputs that will be used")
    args = parser.parse_args(argv)

    build_dir = build_dir_path(args.build_dir)
    dist = os.path.abspath(args.dist) if args.dist else os.path.join(
        REPO_ROOT, DEFAULT_DIST.replace("/", os.sep))
    if args.print_info:
        print_info(build_dir, dist)
        return 0
    try:
        rc, lines = pack(build_dir, dist)
    except PackUnavailable as exc:
        print(str(exc))
        return 4
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
