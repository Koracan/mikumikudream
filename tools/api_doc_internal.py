#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那份内部算子清单：渲染与判据用的同一个形状（一份实现）。

它是那份 Python API 文档（tools/api_doc.py）的另一半，不是第二份渲染器：正文整段由
api_doc.api_doc_text(payload, keep=is_internal_operator) 渲染，逐算子那一节用的是同一个
_operator_section_lines，只是过滤器换成了内部那一半。它自己的那一份散文源
（tools/api_doc_internal_prose.md）装的是骨架（一个组标题）、头一段三句（这是什么 / 它不是承诺 /
什么时候该读它）与取值那一栏为空时那句话 —— 逐算子那几节里没有一句人话：标题、摘要、上下文、
写不写编辑数据、路、参数表与是读还是做全部来自出口。

它明写"这不是承诺"：可见性两个取值里，Visible 才是承诺（进那份文档、进帮助、进随包文本），
Internal 是有名字、有参数、有这份文档，但名字可以改、可以删，机读出口的号不跟着涨。

生成源与那份文档同一份（窗口程序的 --api-json，它是两块模块块的超集）：打包那一趟读一次出口、
渲染两次（tools/pack_portable.py 的 place_text_files），包里那一份再按"用包里那个程序自己的出口
重新渲染一份"逐字节对账（tools/check_portable_docs.py 的 check_api_internal_doc）。不打包也能读到
同一份：mise run api-internal 用开发版那个程序 --api-json 渲染到 stdout（同一份 payload 下与本模块
的渲染逐字节相同，判据见 tests/test_182...）。

用法：

    text = api_doc_internal_text(payload)                  # 打包时写进暂存目录
    problems = api_doc_internal_problems(payload, text)    # 判据（空列表 = 一致）
    python tools/api_doc_internal.py [--exe <程序>] [--payload <json>]
"""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

import api_doc
import prose_forms

#: 包内路径：与那份 Python API 文档同目录（渲染出来的两份文档并排）。
API_INTERNAL_DOC_DIR = api_doc.API_DOC_DIR
API_INTERNAL_DOC_NAME = "PYTHON-API-INTERNAL.md"
API_INTERNAL_DOC_PATH = "%s/%s" % (API_INTERNAL_DOC_DIR, API_INTERNAL_DOC_NAME)

#: 生成器键（打包脚本按它认"这一份是渲染出来的"）。
GENERATED_API_JSON_INTERNAL_DOC = "api-json-internal"

#: 散文源：与渲染器并排（与另外几份散文源同一族名字）。
PROSE_NAME = "api_doc_internal_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

#: 骨架（一个组，顺序 = 散文源里的顺序 = 渲染出来的那份文档里的顺序）：骨架对账读它，判据也读它。
API_INTERNAL_SECTIONS = (api_doc.API_DOC_OPERATORS_HEADING,)

#: 判词里的那个名字（prose_forms 那几条例外都按它命名）。
PROSE_LABEL = "api-doc-internal"

#: 命令行那半：缺省读开发版命令行那个程序（MMDM_BUILD 指构建目录，MMDM_EXE 直接点名一个程序）。
EXE_ENV = "MMDM_EXE"
BUILD_DIR_ENV = "MMDM_BUILD"
DEFAULT_BUILD_DIR = "build"
DEFAULT_PROGRAM = "mmdm.exe"


def repo_root():
    """仓库根（本文件住在 tools/ 下）。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def prose_lines():
    """散文源的每一行（按 splitlines() 归一化：渲染结果不随检出行尾变）。

    散文源不在 -> 抛并点名路径：那一份是这篇文档骨架与头一段三句的唯一来源，缺了不能悄悄渲染出一份
    没有头也没有组的文档。
    """
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the internal operator list is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def internal_operators(payload):
    """出口里内部那一半（那份文档逐条写的就是这一半：过滤器只有 api_doc 那一处实现）。"""
    return api_doc.internal_operators(payload)


def api_doc_internal_text(payload, prose=None):
    """整份内部算子清单的文本（恒为 LF，末尾一个换行）。

    渲染走的是那份 Python API 文档的同一个函数，只把过滤器换成内部那一半：两份文档的逐算子那一节
    因此不可能各长一套。
    """
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    return api_doc.api_doc_text(payload, prose=lines, keep=api_doc.is_internal_operator)


def _prose_problems(prose, payload, text):
    """散文源那一半的结构规矩（四份散文源共用 prose_forms 那一处实现）。

    骨架连渲染出来的那份文档一起判（这份文档只有一个组，不像那份 Python API 文档会随前端少一组）。
    """
    problems = prose_forms.skeleton_problems(API_INTERNAL_SECTIONS, prose, PROSE_LABEL, text=text)
    problems += prose_forms.prose_fence_problems(prose, PROSE_LABEL)
    problems += prose_forms.prose_number_problems(prose, PROSE_LABEL)
    problems += prose_forms.prose_table_problems(prose, PROSE_LABEL, api_doc.TABLE_HEADERS)
    problems += prose_forms.prose_name_problems(prose, payload, PROSE_LABEL)
    problems += prose_forms.inline_problems(prose, payload, PROSE_LABEL)
    return problems


def api_doc_internal_problems(payload, text, prose=None):
    """这份内部算子清单 == 那个出口（双向）-> [点名的行]（空 = 一致；每条都说清判了什么 / 期望 / 实际）。

    四个方向都判：

      * 出口里 internal 那一半每条都要有一节（少一节 -> operator-missing，点名那一条）；
      * 文档里每一节都要是出口报的内部算子（多一节 -> operator-extra，点名那一条）；
      * 可见算子的节一个都不许出现在这份文档里（other-half-section，点名那一条），反过来那份可见的
        文档里也不许出现内部算子的节（同一个函数的另一半）；
      * 逐参数与"是读还是做"两个方向（出口那一格不在 -> reading-cell-missing 并点名那一格）。

    prose 给定则散文源那一侧判给定那一份（判据的反证用它，不必去改磁盘上的散文源）。
    """
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = _prose_problems(lines, payload, text)
    problems += api_doc.version_problems(payload, text)
    problems += api_doc.operator_problems(payload, text, lines, api_doc.is_internal_operator,
                                          api_doc.OPERATOR_HALF_INTERNAL)
    problems += api_doc.other_half_section_problems(payload, text, api_doc.OPERATOR_HALF_INTERNAL)
    return problems


def default_exe():
    """命令行缺省读的那个程序（MMDM_EXE 直接点名，否则构建目录里的命令行那个程序）。"""
    named = os.environ.get(EXE_ENV)
    if named:
        return named
    build = os.environ.get(BUILD_DIR_ENV) or os.path.join(repo_root(), DEFAULT_BUILD_DIR)
    if not os.path.isabs(build):
        build = os.path.join(repo_root(), build)
    return os.path.join(build, DEFAULT_PROGRAM)


def api_exit(exe):
    """跑一次 <exe> --api-json -> payload。

    在一个临时目录里跑（读一次出口就是真跑一次那个程序，它可能在自己的 cwd 里落东西），跑完就删。
    程序不在 / 起不来 / 输出不是 JSON -> 抛并点名那个程序（不猜一份空出口）。
    """
    work = tempfile.mkdtemp(prefix="api-internal-")
    try:
        try:
            proc = subprocess.run([exe, "--api-json"], cwd=work, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ValueError("cannot run %s --api-json: %s" % (exe, exc))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if proc.returncode != 0:
        blob = ((proc.stdout or "") + (proc.stderr or "")).strip().replace(chr(10), " | ")
        raise ValueError("%s --api-json will not run (rc=%d): %s" % (exe, proc.returncode, blob[:400]))
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise ValueError("the output of %s --api-json is not JSON: %s"
                         % (exe, exc))


def main(argv=None):
    parser = argparse.ArgumentParser(description="render the internal operator list of one program")
    parser.add_argument("--exe", default=None,
                        help="the program whose --api-json is rendered (default: $%s, then %s/%s)"
                             % (EXE_ENV, DEFAULT_BUILD_DIR, DEFAULT_PROGRAM))
    parser.add_argument("--payload", default=None,
                        help="render a payload saved as JSON instead of running a program (the same "
                             "payload renders the same bytes)")
    args = parser.parse_args(argv)
    try:
        if args.payload:
            with io.open(args.payload, encoding="utf-8") as handle:
                payload = json.load(handle)
        else:
            payload = api_exit(args.exe or default_exe())
        text = api_doc_internal_text(payload)
    except ValueError as exc:
        #   点名拒绝（缺那一格 / 程序不在 / 输出不是 JSON），不印半份文档，也不换个说法往下走。
        sys.stderr.write("api-internal: %s%s" % (exc, chr(10)))
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
