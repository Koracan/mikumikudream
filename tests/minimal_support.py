#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import unittest
import zipfile

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.packaging import pack_minimal
from tools.packaging.pack_common import (ARCHIVE_SUFFIX, SCRIPT_PACKAGE_DIR, archive_names,
                                          extract_archive, project_version, walk_files,
                                          with_library_env)
from tools.portable import portable_common as common
from tools.runtime import deploy_crt, minimal_licenses
from tools.runtime import pip_wheels
from tools.package_docs import control_port_doc, minimal_docs, skill_doc
import portable_host_support as host_support
import portable_stub_support as stub_support
import python_runtime_support as runtime_support
import product_exe
import tmp_root

TMP = tmp_root.tmp_dir("minimal")
DIST = os.path.join(TMP, "dist")
BUILD_DIR = os.path.dirname(os.path.abspath(product_exe.cli()))
PACK_SCRIPT = os.path.join(TOOLS, "packaging", "pack_minimal.py")


def package_paths(dist=None):
    dist = dist or DIST
    name = pack_minimal.package_name(project_version() or "0.0.0")
    return os.path.join(dist, name + ARCHIVE_SUFFIX), os.path.join(dist, name)


def run_pack(build_dir, dist):
    argv = [sys.executable, PACK_SCRIPT, "--build-dir", build_dir, "--dist", dist]
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def pack_package():
    archive, package_dir = package_paths()
    rc, blob = run_pack(BUILD_DIR, DIST)
    if rc != 0:
        raise AssertionError("packing the minimal package failed (rc=%d):\n%s" % (rc, blob))
    dest = tmp_root.outside_tmp_dir("mmdm-minimal-package")
    os.makedirs(dest, exist_ok=True)
    names = extract_archive(archive, dest)
    tops = {name.replace("\\", "/").split("/", 1)[0] for name in names}
    if len(tops) != 1:
        raise AssertionError("the archive does not have a single top-level directory: %r" % sorted(tops))
    return archive, os.path.join(dest, tops.pop()), package_dir


def check_archive(package_root, archive):
    root = os.path.basename(os.path.abspath(package_root))
    got = sorted(name.replace("\\", "/") for name in archive_names(archive))
    wanted = sorted(root + "/" + rel for rel in walk_files(package_root))
    if got != wanted:
        return ["[FAIL] the archive members differ from the package tree: extra=%r missing=%r"
                % (sorted(set(got) - set(wanted))[:8], sorted(set(wanted) - set(got))[:8])]
    return []


def required_rels():
    rels = [common.CLI_PACKAGE_NAME, common.MCP_PACKAGE_NAME]
    rels += ["%s/%s" % (SCRIPT_PACKAGE_DIR, name) for name in pack_minimal.SCRIPT_FILES]
    rels += [common.OPS_STUB_PATH, common.PY_TYPED_PATH]
    languages = common.package_languages()
    rels += [common.readme_name(language, languages) for language in languages]
    rels += [skill_doc.SKILL_DOC_PATH, control_port_doc.CONTROL_PORT_DOC_PATH]
    rels += ["licenses/LICENSE", "licenses/" + minimal_licenses.NOTICES_REL,
             "licenses/Pip-LICENSE.txt", "licenses/Pip-AUTHORS.txt"]
    rels += expected_vendor_rels()
    return rels


def expected_vendor_rels():
    wheel = pip_wheels.local_wheel()
    if not os.path.isfile(wheel):
        raise AssertionError("the pinned pip wheel is not in the shared cache: %s -- fetch it with: mise run fetch_pip"
                             % wheel)
    with zipfile.ZipFile(wheel) as archive:
        names = sorted(name for name in archive.namelist()
                       if not name.endswith("/") and "__pycache__" not in name.split("/"))
    return ["%s/%s" % (pip_wheels.VENDOR_DIR_NAME, name) for name in names]


def crt_closure(package_root):
    if not common.IS_WINDOWS:
        return []
    crt_dir, _label, _cands, _toolset = deploy_crt.require_crt_dir(build_dir=BUILD_DIR)
    names, lines = deploy_crt._crt_closure(
        package_root, crt_dir, (common.CLI_PACKAGE_NAME, common.MCP_PACKAGE_NAME))
    if names is None:
        raise AssertionError("\n".join(lines))
    return names


def check_layout(package_root):
    expected = sorted(set(required_rels() + crt_closure(package_root)))
    got = sorted(walk_files(package_root))
    if got != expected:
        return ["[FAIL] the package holds extra=%r missing=%r"
                % (sorted(set(got) - set(expected))[:12], sorted(set(expected) - set(got))[:12])]
    return []


def check_licenses(package_root):
    problems = []
    notices = os.path.join(package_root, "licenses", minimal_licenses.NOTICES_REL)
    if not os.path.isfile(notices):
        problems.append("[FAIL] the package has no licenses/%s" % minimal_licenses.NOTICES_REL)
    else:
        with open(notices, encoding="utf-8", errors="replace") as handle:
            if "pip" not in handle.read():
                problems.append("[FAIL] licenses/%s does not name the bundled pip" % minimal_licenses.NOTICES_REL)
    vendor = os.path.join(package_root, pip_wheels.VENDOR_DIR_NAME)
    for name, rel in (("Pip-LICENSE.txt", pip_wheels.DIST_INFO_NAME + "/licenses/LICENSE.txt"),
                      ("Pip-AUTHORS.txt", pip_wheels.DIST_INFO_NAME + "/licenses/AUTHORS.txt")):
        source = os.path.join(vendor, rel.replace("/", os.sep))
        target = os.path.join(package_root, "licenses", name)
        if not os.path.isfile(source):
            problems.append("[FAIL] the package has no %s/%s (the pip wheel's own license text)"
                            % (pip_wheels.VENDOR_DIR_NAME, rel))
        elif not os.path.isfile(target):
            problems.append("[FAIL] the package has no licenses/%s" % name)
        elif common.sha256_file(source) != common.sha256_file(target):
            problems.append("[FAIL] licenses/%s is not the staged pip tree's own %s" % (name, rel))
    return problems


def stage_prefix():
    source, lines = runtime_support.find_runtime()
    if source is None:
        reason = runtime_support.missing_reason(lines)
        if os.environ.get(runtime_support.RUNTIME_ENV, ""):
            raise AssertionError(reason)
        raise unittest.SkipTest(reason)
    return runtime_support.stage_prefix(tmp_root.outside_tmp_dir("mmdm-minimal-python"), source)


def prefix_env(prefix, extra=None):
    dirs = [prefix] if common.IS_WINDOWS else [os.path.join(prefix, "lib")]
    return with_library_env(common.purified_env(extra), dirs)


def work(name):
    path = tmp_root.outside_tmp_dir("mmdm-minimal-" + name)
    os.makedirs(path, exist_ok=True)
    return path


def run_cli(package_root, argv, cwd, env):
    return host_support.run_the_packaged_cli(
        os.path.join(os.path.abspath(package_root), common.CLI_PACKAGE_NAME), argv, cwd, env=env)


def check_documents(package_root, cwd, env):
    rc, out, err = run_cli(package_root, ["--api-json"], cwd, env)
    if rc != 0:
        return ["[FAIL] --api-json failed (rc=%d): %s" % (rc, (out + err)[-600:])]
    problems = []
    for rel, text in minimal_docs.documents(json.loads(out)).items():
        path = os.path.join(package_root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            problems.append("[FAIL] the package is missing %s" % rel)
            continue
        with open(path, encoding="utf-8", newline="") as handle:
            if handle.read() != text:
                problems.append("[FAIL] %s differs from the document generated from the package --api-json" % rel)
    return problems


def check_stub(package_root, env):
    rc, lines = stub_support.check_ops_stub(package_root, env=env)
    return [] if rc == 0 else lines


def run_mcp(package_root, argv, cwd, env, stdin=None):
    binary = os.path.join(os.path.abspath(package_root), common.MCP_PACKAGE_NAME.replace("/", os.sep))
    proc = subprocess.run([binary] + list(argv), cwd=cwd, env=env, input=stdin,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout, proc.stderr


def start_session(package_root, cwd, env):
    rc, out, err = run_cli(package_root, ["--session", "start"], cwd, env)
    starts = [entry for entry in host_support.session_lines(out) if entry["verb"] == "start"]
    fields = (starts[-1] if starts else {}).get("fields") or {}
    return rc, out + err, host_support.as_count(fields.get("port"))
