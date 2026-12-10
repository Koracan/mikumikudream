#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 mmdm/ops.pyi 的渲染与判据。

模块那一面由 C++ 在初始化时按注册表造出来；编辑器与类型检查器读的这一面是同一份 --api-json 的另一张纸，
所以两边的名字只有一个来源。stub 只列可见的那些：可见性就是承诺面。

用法：

    text = ops_stub_text(payload)
    problems = ops_stub_problems(payload, text)
"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import api_doc
from tools.runtime import python_embed

#: 包内 mmdm 库的旁边：那个包是 python_scripts/ 下的一个目录，不是生成的 .py。
OPS_STUB_PACKAGE = "mmdm"
OPS_STUB_NAME = "ops.pyi"
OPS_STUB_PATH = "%s/%s/%s" % (python_embed.SCRIPTS_DIR_NAME, OPS_STUB_PACKAGE, OPS_STUB_NAME)

GENERATED_OPS_STUB = "ops-stub"

#: 这份 stub 为什么进包：打包时它连同这句话进清单。
STUB_WHY = ("the editor's and type checker's view of mmdm.ops: one signature per visible operator, rendered from the"
            " same --api-json that rendered the documents beside it, so a script can be completed and read while the"
            " program is not running -- the module itself is built by the program when it initialises, this file is"
            " only ever read")

#: 一条参数声明里的类型名到它的 Python 注解：值就是它声明的那个类型，没有第二张对照表。
PARAM_ANNOTATIONS = {
    "text": "str",
    "texts": "list[str]",
    "groups": "list[list[str]]",
    "integer": "int",
    "number": "float",
    "switch": "bool",
    "integers": "list[int]",
    "numbers": "list[float]",
    "curves": "dict[str, list[float]]",
    "poses": "list[dict[str, list[float]]]",
}

RETURN_ANNOTATION = "dict[str, Any]"

STUB_HEAD = ('"""mmdm.ops: one function per operator this build registers, generated from its operator table."""',
             "",
             "from typing import Any",
             "")

DEF_PREFIX = "def "


def _param_order(entry):
    """必填在前、可选在后：与模块那份签名同一顺序（Python 的默认值只能跟在必填之后）。"""
    params = list(entry.get("params") or [])
    return ([param for param in params if param.get("required")] +
            [param for param in params if not param.get("required")])


def operator_declaration(entry):
    """一条算子在 stub 里那一行：名字、按声明顺序的参数与它们的 Python 类型、答复的字典。"""
    name = str(entry.get("name") or "")
    parts = []
    for param in _param_order(entry):
        param_name = str(param.get("name") or "")
        type_name = str(param.get("type") or "")
        annotation = PARAM_ANNOTATIONS.get(type_name)
        if annotation is None:
            raise ValueError("the export reports the parameter type %r of %s.%s and this renderer has no Python "
                             "annotation for it (it knows: %s)"
                             % (type_name, name, param_name, ", ".join(sorted(PARAM_ANNOTATIONS))))
        parts.append("%s: %s%s" % (param_name, annotation, "" if param.get("required") else " = ..."))
    return "%s%s(%s) -> %s: ..." % (DEF_PREFIX, name, ", ".join(parts), RETURN_ANNOTATION)


def visible_names(payload):
    return sorted(str(entry.get("name") or "") for entry in api_doc.visible_operators(payload))


def ops_stub_text(payload):
    lines = list(STUB_HEAD)
    for entry in api_doc.visible_operators(payload):
        lines.append(operator_declaration(entry))
    return "\n".join(lines) + "\n"


def stub_names(text):
    """stub 声明的每个函数名，按出现顺序。-> [名字]"""
    names = []
    for line in str(text).splitlines():
        if not line.startswith(DEF_PREFIX):
            continue
        names.append(line[len(DEF_PREFIX):].split("(", 1)[0].strip())
    return names


def ops_stub_problems(payload, text):
    """stub 的名字集合与导出的可见名对账，逐行核对签名。-> [问题]"""
    problems = []
    wanted = visible_names(payload)
    got = stub_names(text)
    for name in sorted(set(wanted) - set(got)):
        problems.append("%s declares no function for %s, which the export reports visible"
                        % (OPS_STUB_PATH, name))
    for name in sorted(set(got) - set(wanted)):
        problems.append("%s declares %s and the export does not report it visible" % (OPS_STUB_PATH, name))
    if problems:
        return problems
    by_name = {str(entry.get("name") or ""): entry for entry in api_doc.visible_operators(payload)}
    for line in str(text).splitlines():
        if not line.startswith(DEF_PREFIX):
            continue
        name = line[len(DEF_PREFIX):].split("(", 1)[0].strip()
        expected = operator_declaration(by_name[name])
        if line != expected:
            problems.append("%s declares %r and the same declaration renders as %r"
                            % (OPS_STUB_PATH, line, expected))
    return problems
