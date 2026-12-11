#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""随包文本与四份随包文档对包内那个程序的 --api-json 出口。

白名单与包内文本双向核对；四份文档与包内程序自报的出口逐字节一致。
"""
import io
import json
import os
import sys
import shutil
import subprocess

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import api_doc_internal
from tools.package_docs import control_port_doc
from tools.portable import portable_common as common
from tools.package_docs import skill_doc


def packaged_api_exit(root, timeout=300):
    """跑包内窗口程序的 --api-json（它的算子表最全），净化环境 + 包外工作目录。-> (payload 或 None, [行])"""
    exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    try:
        try:
            proc = subprocess.run([exe, "--api-json"], cwd=work, env=common.purified_env(),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --api-json: %s" % (common.GUI_PACKAGE_NAME, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --api-json will not run (rc=%d): %s"
                         % (common.GUI_PACKAGE_NAME, proc.returncode,
                            blob.strip().replace("\n", " | ")[:400])]
        try:
            return json.loads(proc.stdout), []
        except ValueError as exc:
            return None, ["[FAIL] the output of %s --api-json is not JSON: %s" % (common.GUI_PACKAGE_NAME, exc)]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def packaged_python_stub(root, timeout=300):
    """跑包内命令行程序的 --python-stub：包里那份 stub 就是它打印的字节。-> (text 或 None, [行])"""
    exe = os.path.join(os.path.abspath(root), common.CLI_PACKAGE_NAME)
    work, tried = common.work_dir_outside(common.REPO_ROOT, root)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    try:
        try:
            proc = subprocess.run([exe, "--python-stub"], cwd=work, env=common.purified_env(),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --python-stub: %s" % (common.CLI_PACKAGE_NAME, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --python-stub will not run (rc=%d): %s"
                          % (common.CLI_PACKAGE_NAME, proc.returncode, blob.strip().replace("\n", " | ")[:400])]
        return proc.stdout or "", []
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_text_files(root):
    #  stub 与它旁边的标记出自同一趟打包，所以它们不写在部署白名单里：名字各只有一处，判据自己把它们收进来。
    listed = {entry["path"] for entry in common.PACKAGE_TEXT_FILES} | {common.OPS_STUB_PATH, common.PY_TYPED_PATH}
    #   Qt's own plugins are deploy_qt's business; on Linux they sit under plugins/ as well, beside the app's.
    qt_files = {"%s/%s" % (directory, name) for directory, names in common.QT_PLUGIN_WHITELIST for name in names}
    present = set()
    for rel in common.walk_files(root):
        if common.text_file_top(rel) in common.TEXT_FILE_TOPS and rel not in qt_files:
            present.add(rel)
    lines = []
    for entry in common.PACKAGE_TEXT_FILES:
        full = os.path.join(root, entry["path"].replace("/", os.sep))
        if not os.path.isfile(full):
            lines.append("[FAIL] the deployment whitelist lists %s and the package does not have it" % entry["path"])
        elif not str(entry.get("why") or "").strip():
            lines.append("[FAIL] the deployment whitelist entry %s has no reason (every entry has to say why it earns a place in the package)" % entry["path"])
        else:
            lines.append("[OK] %s is in the package (%d bytes): %s"
                         % (entry["path"], os.path.getsize(full), entry["why"][:60]))
    for rel in sorted(present - listed):
        lines.append("[FAIL] the package has %s and the deployment whitelist does not list it (an extra thing also has to have a reason: "
                     "tools/portable/portable_common.py PACKAGE_TEXT_FILES has to follow)" % rel)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    in_dirs = sorted({common.text_file_top(rel) for rel in listed if common.text_file_top(rel)})
    lines.append("[OK] the text shipped with the package and the deployment whitelist agree **both ways**: %d entries -- %d named one by one at the "
                 "package root, %d under %s; not one of those directories holds a file the whitelist does not name"
                 % (len(listed), len([p for p in listed if "/" not in p]),
                    len([p for p in listed if "/" in p]),
                    ", ".join("%s/" % name for name in in_dirs)))
    return 0, lines


def check_api_doc(root, payload=None):
    lines = []
    path = os.path.join(os.path.abspath(root), common.api_doc.API_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the Python API document **aimed at users**"
                   % common.api_doc.API_DOC_PATH]
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = common.api_doc.api_doc_problems(payload, text)
    for problem in problems:
        lines.append("[FAIL] %s" % problem)
    if problems:
        return 2, lines
    expected = common.api_doc.api_doc_text(payload)
    if text != expected:
        got = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                               expected.splitlines()), 1)
               if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are **not the same bytes**: they differ from line %s on"
                     % (common.api_doc.API_DOC_PATH, got or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must not vary with the platform)"
                     % common.api_doc.API_DOC_PATH)
        return 2, lines
    lines.append("[OK] %s == that exit (byte for byte + both-way set check: %d visible operators, %d parameters,"
                 " %d module block(s), which can only be the %r block, and no %r block)"
                 % (common.api_doc.API_DOC_PATH, len(common.api_doc.visible_operators(payload)),
                    sum(len(entry.get("params") or [])
                        for entry in common.api_doc.visible_operators(payload)),
                    len([key for key in (common.api_doc.API_DOC_MODULE_KEY,) if key in payload]),
                    common.api_doc.API_DOC_MODULE_KEY, common.api_doc.DELETED_EXIT_KEY))
    for check in (check_ops_stub, check_py_typed):
        rc, more = check(root)
        lines += more
        if rc != 0:
            return rc, lines
    return 0, lines


def check_ops_stub(root):
    """包内 mmdm/ops.pyi == 这个程序现在打印的那份 stub（逐字节），行尾一律 LF。-> (rc, [行])"""
    lines = []
    path = os.path.join(os.path.abspath(root), common.OPS_STUB_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the one surface an editor completes mmdm.ops from, and the"
                   " program prints it in the same packaging pass as %s" % (common.OPS_STUB_PATH,
                                                                            common.api_doc.API_DOC_PATH)]
    expected, more = packaged_python_stub(root)
    lines += more
    if expected is None:
        return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    if text != expected:
        differs = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                                   expected.splitlines()), 1)
                   if left != right][:5]
        lines.append("[FAIL] %s and the stub that exit prints are not the same bytes: they differ from line %s on"
                     % (common.OPS_STUB_PATH, differs or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must"
                     " not vary with the platform)" % common.OPS_STUB_PATH)
        return 2, lines
    lines.append("[OK] %s == that exit (byte for byte: %d annotated definition(s), %d private answer type(s), and no"
                 " call of _call in it -- this is the stub form)"
                 % (common.OPS_STUB_PATH, common.stub_definitions(text), text.count("_typing.TypedDict(")))
    return 0, lines


def check_py_typed(root):
    """包内那个 PEP 561 标记：存在、空文件。-> (rc, [行])"""
    path = os.path.join(os.path.abspath(root), common.PY_TYPED_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- without this marker a type checker ignores %s, so the whole"
                   " signature surface ships and is never read" % (common.PY_TYPED_PATH, common.OPS_STUB_PATH)]
    with open(path, "rb") as handle:
        raw = handle.read()
    if raw:
        return 2, ["[FAIL] %s is not empty (%d bytes): it marks the directory and carries nothing of its own, so its"
                   " bytes stay none and cannot vary with the platform" % (common.PY_TYPED_PATH, len(raw))]
    return 0, ["[OK] %s is there and is an empty file (0 bytes, so no CR either): the marker that makes a type"
               " checker read %s" % (common.PY_TYPED_PATH, common.OPS_STUB_PATH)]


def check_api_internal_doc(root, payload=None):
    lines = []
    path = os.path.join(os.path.abspath(root),
                        api_doc_internal.API_INTERNAL_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the list of the operators this build"
                   " registers without listing them, and without it a reader cannot see how far the"
                   " window can be driven" % api_doc_internal.API_INTERNAL_DOC_PATH]
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = api_doc_internal.api_doc_internal_problems(payload, text)
    for problem in problems:
        lines.append("[FAIL] %s" % problem)
    if problems:
        return 2, lines
    expected = api_doc_internal.api_doc_internal_text(payload)
    if text != expected:
        got = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                               expected.splitlines()), 1)
               if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are not the same bytes: they differ"
                     " from line %s on" % (api_doc_internal.API_INTERNAL_DOC_PATH, got or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in"
                     " the manifest must not vary with the platform)"
                     % api_doc_internal.API_INTERNAL_DOC_PATH)
        return 2, lines
    internal = api_doc_internal.internal_operators(payload)
    lines.append("[OK] %s == that exit (byte for byte + both-way set check: %d internal operator(s),"
                 " %d of their parameters, %d visible operator(s) kept out of it)"
                 % (api_doc_internal.API_INTERNAL_DOC_PATH, len(internal),
                    sum(len(entry.get("params") or []) for entry in internal),
                    len(common.api_doc.visible_operators(payload))))
    return 0, lines


def check_skill_doc(root, payload=None, doc_text=None):
    """doc_text 默认读包内那份 API 文档，SKILL 里的行号才对得上发出去的那份。-> (rc, [行])"""
    lines = []
    root = os.path.abspath(root)
    path = os.path.join(root, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the document an agent reads first (it is generated "
                   "in the same pass as %s)" % (skill_doc.SKILL_DOC_PATH, common.api_doc.API_DOC_PATH)]
    if doc_text is None:
        doc_path = os.path.join(root, common.api_doc.API_DOC_PATH.replace("/", os.sep))
        if not os.path.isfile(doc_path):
            return 2, ["[FAIL] the package has no %s -- %s points into it"
                       % (common.api_doc.API_DOC_PATH, skill_doc.SKILL_DOC_PATH)]
        with io.open(doc_path, encoding="utf-8", newline="") as handle:
            doc_text = handle.read()
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = skill_doc.skill_doc_problems(payload, doc_text, text)
    if problems:
        return 2, lines + ["[FAIL] %s" % problem for problem in problems]
    expected = skill_doc.skill_doc_text(payload, common.api_doc.api_doc_text(payload))
    if text != expected:
        differs = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                                    expected.splitlines()), 1)
                   if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are **not the same bytes**: they differ from line %s on"
                     % (skill_doc.SKILL_DOC_PATH, differs or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must not vary with the platform)"
                     % skill_doc.SKILL_DOC_PATH)
        return 2, lines
    lines.append("[OK] %s == that exit (byte for byte + the pointers both ways: %d lines, one per section of %s, "
                 "every range starting on that section's own heading)"
                 % (skill_doc.SKILL_DOC_PATH, len(skill_doc.skill_pointers(text)),
                    common.api_doc.API_DOC_PATH))
    return 0, lines


def check_control_port_doc(root, payload=None):
    lines = []
    root = os.path.abspath(root)
    path = os.path.join(root, control_port_doc.CONTROL_PORT_DOC_PATH.replace("/", os.sep))
    if not os.path.isfile(path):
        return 2, ["[FAIL] the package has no %s -- it is the document a reader writes a client for the control "
                   "port from" % control_port_doc.CONTROL_PORT_DOC_PATH]
    if payload is None:
        payload, more = packaged_api_exit(root)
        lines += more
        if payload is None:
            return 2, lines
    with io.open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    problems = control_port_doc.control_port_doc_problems(payload, text)
    if problems:
        return 2, lines + ["[FAIL] %s" % problem for problem in problems]
    expected = control_port_doc.control_port_doc_text(payload)
    if text != expected:
        differs = [number for number, (left, right) in enumerate(zip(text.splitlines(),
                                                                   expected.splitlines()), 1)
                   if left != right][:5]
        lines.append("[FAIL] %s and the copy that exit renders are **not the same bytes**: they differ from line %s on"
                     % (control_port_doc.CONTROL_PORT_DOC_PATH, differs or ["the end"]))
        return 2, lines
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\r" in raw:
        lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes recorded in the manifest must not vary with the platform)"
                     % control_port_doc.CONTROL_PORT_DOC_PATH)
        return 2, lines
    block = control_port_doc.control_port_block(payload)
    ops = control_port_doc.control_port_ops(payload)
    lines.append("[OK] %s == that exit (byte for byte + both-way set check: %d requests, %d of them control-class, "
                 "%d field tables)"
                 % (control_port_doc.CONTROL_PORT_DOC_PATH, len(ops),
                    len([row for row in ops if row.get("control")]),
                    len([key for key in control_port_doc.FIELD_TABLE_KEYS if block.get(key)])))
    return 0, lines
