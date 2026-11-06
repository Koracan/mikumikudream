#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""随包文本文件（部署白名单的双向核对）与四份随包文档 == 那个出口。

  * 白名单里有而包里没有 / 包里有而白名单里没有 —— 两向都红并点名（每一条都要有理由）；
  * 四份文档（Python API / 内部算子清单 / SKILL / CONTROL-PORT）说的东西必须与**包里那个程序自己**
    的 `--api-json` 出口一致：判的是同一次渲染的产物，不是手抄的第二份。

点名一处：那个出口问的是**窗口**那一个程序（它是包里两份模块块的超集），所以这里起的是它。

这一份里的名字由 tools/check_portable.py（**唯一入口**）转发出去：判据与打包入口读的是
`check_portable` 这个名字下面的名字，不是文件 —— 所以「随包判据只有一份入口」这条性质在。
"""
import io
import json
import os
import shutil
import subprocess

import api_doc_internal
import control_port_doc
import portable_common as common
import skill_doc


# ============================ 随包文本文件（部署白名单的双向核对 + 文档 == 那个出口） ============================


def packaged_api_exit(root, timeout=300):
    """跑包里那个**窗口程序**的 --api-json（**它自己**的注册表，不是仓库那份）。-> (payload 或 None, [行])

    为什么问的是窗口那一个：它是包内那两份模块块的**超集**（算子层与界面层），所以"这三份文档说的是
    包里真有的东西"这句话只对着它才判得全 —— 命令行那一份里界面层那一块整个缺席。三份文档正是打包
    那一趟从窗口那一份渲染出来的（tools/pack_portable.py 的 api_exit 读的也是它），这里判的就是
    同一次渲染的产物：包里那个程序的出口 + 同一份渲染器。
    """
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


def check_text_files(root):
    """部署白名单与包内那几份文本**双向**核对。-> (rc, [行])

    两个方向都判：白名单里有而包里没有（红）、包里有而白名单里没有（红），以及每一条都要有理由。
    """
    listed = {entry["path"] for entry in common.PACKAGE_TEXT_FILES}
    present = set()
    for rel in common.walk_files(root):
        if common.text_file_top(rel) in common.TEXT_FILE_TOPS:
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
                     "tools/portable_common.py PACKAGE_TEXT_FILES has to follow)" % rel)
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
    """包里那份 Python API 文档 == **包里那个窗口程序**的 --api-json。-> (rc, [行])

    判的是**集合与逐参数**（双向，那一块模块与它自己那一节对账），外加逐字节：
    渲染的那一份不许被人手改过。
    票 08 删掉的那一组（出口顶层那把键 / 文档里那一节）另有一条**消极**判词，它住在
    api_doc.api_doc_problems 里（那把键不参与渲染，逐字节比对看不见它）。
    """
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
    return 0, lines


def check_api_internal_doc(root, payload=None):
    """包里那份内部算子清单 == **包里那个窗口程序**的 --api-json。-> (rc, [行])

    与 check_api_doc 同一条形状（逐条点名 + 逐字节 + 行尾恒 LF），判的是那另一半：出口里 internal
    那一半与文档里那一半**两向**对账（少一节 / 多一节都点名）、可见算子一条都不许在这份文档里有一节、
    每一条的"是读还是做"与出口那一格对得上，然后包里那一份与"用包里那个程序自己的出口重新渲染一份"
    逐字节相同。渲染与判据共用 tools/api_doc_internal.py 与 tools/api_doc.py 的同一次渲染（只换
    过滤器），所以"这份文档漏了一条内部算子 / 混进了一条可见算子"只可能以另一种方式发生。
    """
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
    """包里那份 SKILL == **包里那个窗口程序**的 --api-json（逐字节 + 指针双向）。-> (rc, [行])

    与 check_api_doc 同一条形状（读的是**包里那个**程序自己的出口，不是仓库那一份），但内容不同：
    它不逐条对账接口，因为接口只写在那份文档里 —— 它判的是**指针**：SKILL 里出现的名字集合与出口渲染
    出来的那一节的集合**双向**相等、每条指针的区间首行就是那一节的标题、区间数 == 节数，外加逐字节
    （包内那一份 == 这次渲染出来的那一份）与行尾恒 LF。

    刻意**没有**"两份文档互相对账"那样的东西 ：两份是同一次渲染的两个产物；能漂的只有指针，而
    指针正是这里判的。doc_text 默认读**包里**那一份（于是 SKILL 里数出来的行号对的是真正发出去的那份
    文档），要拿仓库那一份来判就显式传进来。
    """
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
    """包里那份控制端口文档 == **包里那个窗口程序**的 --api-json（逐字节 + 集合双向）。-> (rc, [行])

    与 check_api_doc / check_skill_doc 同一条形状：读的是**包里那个**窗口程序自己的出口（不是仓库那一份），
    判的是把那份文档解析回结构之后与出口**双向**对账（每一条请求各一节、每一张字段表、那几条数、控制类那
    一张表、退出码那一张表、协议号恰好一处 —— 逐条点名），外加逐字节（包内那一份 == 这次渲染出来的那一
    份）与行尾恒 LF。渲染与判据共用 tools/control_port_doc.py 的一份形状，所以"文档漏了一条 op / 一个
    字段"只可能以另一种方式发生：判据读的是另一套解析 —— 那正是这一条要挡住的事。
    """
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
                 "%d field tables, protocol %s)"
                 % (control_port_doc.CONTROL_PORT_DOC_PATH, len(ops),
                    len([row for row in ops if row.get("control")]),
                    len([key for key in control_port_doc.FIELD_TABLE_KEYS if block.get(key)]),
                    block.get("protocol")))
    return 0, lines
