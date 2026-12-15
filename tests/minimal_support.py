#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import io
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.packaging import pack_minimal                      # noqa: E402
from tools.packaging.pack_common import (                     # noqa: E402
    ARCHIVE_SUFFIX, SCRIPT_PACKAGE_DIR, archive_names, extract_archive, project_version,
    walk_files, with_library_env,
)
from tools.portable import portable_common as common          # noqa: E402
from tools.runtime import deploy_crt, python_embed            # noqa: E402
from tools.runtime import minimal_licenses                    # noqa: E402
from tools.package_docs import (                              # noqa: E402
    control_port_doc, minimal_docs, prose_forms, readme_doc, skill_doc,
)
import portable_host_support as host_support                  # noqa: E402
import portable_stub_support as stub_support                  # noqa: E402
import python_runtime_support as runtime_support              # noqa: E402
import product_exe                                            # noqa: E402
import tmp_root                                               # noqa: E402

TMP = tmp_root.tmp_dir("minimal")
DIST = os.path.join(TMP, "dist")
BUILD_DIR = os.path.dirname(os.path.abspath(product_exe.cli()))
PACK_SCRIPT = os.path.join(TOOLS, "packaging", "pack_minimal.py")


def package_name():
    return pack_minimal.package_name(project_version() or "0.0.0")


def package_paths(dist=None):
    dist = dist or DIST
    name = package_name()
    return os.path.join(dist, name + ARCHIVE_SUFFIX), os.path.join(dist, name)


_PACKAGE = {}


def package():
    if "result" not in _PACKAGE:
        _PACKAGE["result"] = pack_package()
    return _PACKAGE["result"]


def run_pack(build_dir, dist):
    argv = [sys.executable, PACK_SCRIPT, "--build-dir", build_dir, "--dist", dist]
    try:
        proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run the minimal packaging script: %s" % exc
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def pack_package():
    archive, package_dir = package_paths()
    rc, blob = run_pack(BUILD_DIR, DIST)
    if rc != 0:
        raise AssertionError("packing the minimal package failed (rc=%d):\n%s" % (rc, blob))
    root = unpack_archive(archive, tmp_root.outside_tmp_dir("mmdm-minimal-package"))
    return archive, root, package_dir, blob


def unpack_archive(archive, dest):
    if not os.path.isfile(archive):
        raise AssertionError("the archive is not there: %s" % archive)
    if os.path.exists(dest):
        tmp_root.remove_tree(dest)
    os.makedirs(dest, exist_ok=True)
    names = extract_archive(archive, dest)
    tops = {name.replace("\\", "/").split("/", 1)[0] for name in names}
    if len(tops) != 1:
        raise AssertionError("the archive does not have a single top-level directory: %r" % sorted(tops))
    return os.path.join(dest, tops.pop())


_PREFIX = {}


def runtime_prefix():
    if "result" not in _PREFIX:
        source, lines = runtime_support.find_runtime()
        if source is None:
            explicit = os.environ.get(runtime_support.RUNTIME_ENV, "")
            reason = runtime_support.missing_reason(lines)
            if explicit:
                raise AssertionError("$%s is explicit but incomplete: %s" % (runtime_support.RUNTIME_ENV, reason))
            raise unittest.SkipTest(reason)
        dest = tmp_root.outside_tmp_dir("mmdm-minimal-python")
        runtime_support.stage_prefix(dest, source)
        _PREFIX["result"] = dest
    return _PREFIX["result"]


def prefix_env(extra=None):
    prefix = runtime_prefix()
    library_dirs = [prefix] if common.IS_WINDOWS else [os.path.join(prefix, "lib")]
    return with_library_env(common.purified_env(extra), library_dirs)


def cli_path(package_root):
    return os.path.join(os.path.abspath(package_root), common.CLI_PACKAGE_NAME)


def mcp_path(package_root):
    return os.path.join(os.path.abspath(package_root), common.MCP_PACKAGE_NAME.replace("/", os.sep))


def work_root(name):
    return tmp_root.outside_tmp_dir("mmdm-minimal-" + name)


def run_the_cli(package_root, argv, cwd, env, timeout=host_support.HOST_PATH_TIMEOUT):
    return host_support.run_the_packaged_cli(cli_path(package_root), argv, cwd, env=env, timeout=timeout)


def api_payload(package_root, cwd, env):
    rc, out, err = run_the_cli(package_root, ["--api-json"], cwd, env)
    blob = out + err
    if rc != 0:
        raise AssertionError("--api-json failed (rc=%d): %s" % (rc, blob[-600:]))
    try:
        payload = json.loads(out)
    except ValueError as exc:
        raise AssertionError("--api-json output is not JSON (%s): %s" % (exc, blob[-600:]))
    if not isinstance(payload, dict):
        raise AssertionError("--api-json is not a JSON object: %s" % blob[-600:])
    return payload


def check_archive(package_root, archive):
    lines = []
    expected_root = os.path.basename(os.path.abspath(package_root))
    names = archive_names(archive)
    if not names:
        lines.append("[FAIL] the archive is empty: %s" % archive)
        return 2, lines
    tops = {name.replace("\\", "/").split("/", 1)[0] for name in names}
    if len(tops) != 1:
        lines.append("[FAIL] the archive must have exactly one top-level directory: %r" % sorted(tops))
    else:
        root = tops.pop()
        if root != expected_root:
            lines.append("[FAIL] the archive root is %r while the package directory is %r"
                         % (root, expected_root))
    files = walk_files(package_root)
    wanted = sorted(expected_root + "/" + rel for rel in files)
    got = sorted(name.replace("\\", "/") for name in names)
    if got != wanted:
        extra = sorted(set(got) - set(wanted))
        missing = sorted(set(wanted) - set(got))
        lines.append("[FAIL] the archive members are not the package tree: extra=%r missing=%r"
                     % (extra[:8], missing[:8]))
    if lines:
        return 2, lines
    return 0, ["[OK] the archive holds one top-level directory (%s) and exactly the %d file(s) of the"
               " package directory" % (expected_root, len(files))]


def required_rels():
    rels = [common.CLI_PACKAGE_NAME, common.MCP_PACKAGE_NAME]
    rels += ["%s/%s" % (SCRIPT_PACKAGE_DIR, name) for name in pack_minimal.SCRIPT_FILES]
    rels += [common.OPS_STUB_PATH, common.PY_TYPED_PATH]
    languages = common.package_languages()
    rels += [common.readme_name(language, languages) for language in languages]
    rels += [skill_doc.SKILL_DOC_PATH, control_port_doc.CONTROL_PORT_DOC_PATH]
    rels += ["licenses/LICENSE", "licenses/" + minimal_licenses.NOTICES_REL]
    return rels


def forbidden_hits(package_root):
    hits = []
    forbidden_files = {name.lower() for name in (common.GUI_PACKAGE_NAME, common.LAUNCHER_PACKAGE_NAME) if name}
    forbidden_names = {name.lower() for name in common.QT_FORBIDDEN_NAMES}
    forbidden_dirs = {name.lower() for name in common.QT_FORBIDDEN_DIRS}
    python_lib_names = set(name.lower() for name in python_embed.runtime_dll_names())
    for rel in walk_files(package_root):
        parts = rel.split("/")
        low_parts = [part.lower() for part in parts]
        base = low_parts[-1]
        if base in forbidden_files:
            hits.append("%s (the minimal package ships no GUI or launcher)" % rel)
        if any(part in (common.PYTHON_DIR, common.APP_PLUGIN_DIR, common.QT_LIBRARY_DIR,
                        "pyside6", "shiboken6", "qml") for part in low_parts[:-1]):
            hits.append("%s (the minimal package carries no Python runtime, plugins, Qt or libraries)" % rel)
        if base in forbidden_names or any(part in forbidden_dirs for part in low_parts[:-1]):
            hits.append("%s (a Qt artifact)" % rel)
        if any(part.startswith("qt6") for part in low_parts) or any("pyside" in part or "shiboken" in part for part in low_parts):
            hits.append("%s (a Qt / PySide6 artifact)" % rel)
        if "__pycache__" in low_parts or base.endswith((".pyc", ".pyo")):
            hits.append("%s (a Python cache)" % rel)
        if base in python_lib_names or (base.startswith("python3") and base.endswith((".dll", ".so", ".zip"))) \
                or base == "python.exe" or base.startswith("libpython"):
            hits.append("%s (the Python runtime is the user's, not the package's)" % rel)
        if base.endswith((".qml", ".qsb")):
            hits.append("%s (a Qt resource)" % rel)
    return hits


def crt_problems(package_root):
    if not common.IS_WINDOWS:
        return []
    problems = []
    rc, lines = deploy_crt.check_single_vcruntime(package_root)
    if rc != 0:
        problems.append("[FAIL] %s" % "; ".join(lines))
    root_names = {os.path.basename(rel).lower() for rel in walk_files(package_root)}
    missing = set()
    for rel in walk_files(package_root):
        if not rel.lower().endswith((".exe", ".dll")):
            continue
        path = os.path.join(package_root, rel.replace("/", os.sep))
        try:
            imports = deploy_crt.pe_imports(path)
        except ValueError as exc:
            problems.append("[FAIL] cannot read the imports of %s: %s" % (rel, exc))
            continue
        for name in imports:
            low = name.lower()
            if low.startswith(("vcruntime", "msvcp140")) and low not in root_names:
                missing.add("%s <- %s" % (name, rel))
    if missing:
        problems.append("[FAIL] CRT imports without an app-local file at the package root: %s"
                        % ", ".join(sorted(missing)))
    if not any(name.startswith("vcruntime") and name.endswith(".dll") for name in root_names):
        problems.append("[FAIL] the package carries no vcruntime DLL at its root")
    return problems


def check_layout(package_root):
    lines = []
    for rel in required_rels():
        path = os.path.join(package_root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            lines.append("[FAIL] the package is missing %s (looked at %s)" % (rel, path))
    hits = forbidden_hits(package_root)
    for hit in hits:
        lines.append("[FAIL] forbidden content: %s" % hit)
    lines += crt_problems(package_root)
    if lines:
        return 2, lines
    return 0, ["[OK] the package carries the CLI, MCP client, script package, stub, documents, READMEs and"
               " licences, and none of the GUI, Qt, PySide6, plugins, Python runtime or cache"]


def check_stub(package_root, env):
    rc1, lines = stub_support.check_ops_stub(package_root, env=env)
    rc2, more = stub_support.check_py_typed(package_root)
    return (0 if rc1 == 0 and rc2 == 0 else 2), lines + more


def check_host(package_root, env):
    work = work_root("host")
    return host_support.check_the_windowless_host_in_a_purified_env(package_root, work_root=work, env=env)


def docs_problems(package_root, payload):
    problems = []
    expected = minimal_docs.documents(payload)
    for rel, text in sorted(expected.items()):
        path = os.path.join(package_root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            problems.append("[FAIL] the package is missing the generated document %s" % rel)
            continue
        with io.open(path, encoding="utf-8", newline="") as handle:
            got = handle.read()
        if got != text:
            problems.append("[FAIL] %s is not the document generated from this package's own --api-json" % rel)
    languages = common.package_languages()
    for language in languages:
        rel = common.readme_name(language, languages)
        path = os.path.join(package_root, rel)
        if not os.path.isfile(path):
            continue
        with io.open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        if "{{" in text:
            problems.append("[FAIL] %s leaves an unexpanded template marker" % rel)
        prose = readme_doc.prose_lines(language, languages, variant=prose_forms.VARIANT_MINIMAL)
        for line in readme_doc.notice_lines(language, prose=prose, languages=languages):
            if line not in text:
                problems.append("[FAIL] %s lacks the control-port notice line: %s" % (rel, line[:120]))
        for fill in ("version", "platform"):
            value = readme_doc.readme_fills(prose_forms.VARIANT_MINIMAL).get(fill)
            if value and value not in text:
                problems.append("[FAIL] %s does not carry the minimal %s fill %r" % (rel, fill, value))
    skill_text = ""
    skill_path = os.path.join(package_root, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
    if os.path.isfile(skill_path):
        with io.open(skill_path, encoding="utf-8", newline="") as handle:
            skill_text = handle.read()
        visible = skill_doc.visible_operators(payload)
        if not visible:
            problems.append("[FAIL] the package's --api-json reports no visible operator at all")
        for entry in visible:
            line = skill_doc.entry_line(entry)
            if line not in skill_text:
                problems.append("[FAIL] %s does not list the visible operator %r"
                                % (skill_doc.SKILL_DOC_PATH, entry.get("name")))
    port_path = os.path.join(package_root, control_port_doc.CONTROL_PORT_DOC_PATH.replace("/", os.sep))
    if os.path.isfile(port_path):
        with io.open(port_path, encoding="utf-8", newline="") as handle:
            port_text = handle.read()
        for key, value in sorted(control_port_doc.control_port_numbers(payload).items()):
            if value and value not in port_text:
                problems.append("[FAIL] %s does not carry the control-port number %s=%s"
                                % (control_port_doc.CONTROL_PORT_DOC_PATH, key, value))
        for row in control_port_doc.control_port_requests(payload):
            kind = str(row.get("type", ""))
            if kind and kind not in port_text:
                problems.append("[FAIL] %s does not document the request %s"
                                % (control_port_doc.CONTROL_PORT_DOC_PATH, kind))
    return problems


def copy_package(package_root, work):
    return host_support.copy_package_outside(package_root, work)


def start_session(package_root, cwd, env):
    rc, out, err = run_the_cli(package_root, ["--session", "start"], cwd, env)
    starts = [entry for entry in host_support.session_lines(out) if entry["verb"] == "start"]
    start = starts[-1] if starts else None
    fields = (start or {}).get("fields") or {}
    port = host_support.as_count(fields.get("port"))
    pid = host_support.as_count(fields.get("pid"))
    return rc, out, err, start, fields, port, pid


def stop_session(package_root, cwd, env):
    return run_the_cli(package_root, ["--session", "stop"], cwd, env)


def host_record(pid, witness):
    from tools.common import process_identity
    return process_identity.of(pid, witness=witness) if pid else None


def collect_host(package_root, cwd, env, record):
    return host_support.collect_the_host(cli_path(package_root), cwd, record, env=env)


def run_mcp(package_root, argv, cwd, env, stdin=None):
    binary = mcp_path(package_root)
    if not os.path.isfile(binary):
        raise AssertionError("the package has no %s (looked at %s)" % (common.MCP_PACKAGE_NAME, binary))
    try:
        proc = subprocess.run([binary] + list(argv), cwd=cwd, env=env, input=stdin,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssertionError("cannot run %s: %s" % (binary, exc))
    return proc.returncode, proc.stdout, proc.stderr
