#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小发行包的文档渲染与落盘。"""

import io
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.portable import portable_common as common
from tools.package_docs import control_port_doc
from tools.package_docs import readme_doc
from tools.package_docs import skill_doc


def documents(payload):
    if not isinstance(payload, dict):
        raise ValueError("write_documents needs the machine-readable export as a dict, got %s"
                         % type(payload).__name__)
    problems = readme_doc.readme_problems(variant=readme_doc.VARIANT_MINIMAL)
    if problems:
        raise ValueError("the minimal README prose is not renderable: %s" % "; ".join(problems))
    languages = common.package_languages()
    rendered = {}
    for language in languages:
        rendered[common.readme_name(language, languages)] = readme_doc.readme_text(
            language, variant=readme_doc.VARIANT_MINIMAL)
    rendered[skill_doc.SKILL_DOC_PATH] = skill_doc.skill_doc_text(
        payload, variant=skill_doc.VARIANT_MINIMAL)
    rendered[control_port_doc.CONTROL_PORT_DOC_PATH] = control_port_doc.control_port_doc_text(
        payload, variant=control_port_doc.VARIANT_MINIMAL)
    return rendered


def write_documents(package_dir, payload):
    rendered = documents(payload)
    for rel, text in rendered.items():
        target = os.path.join(package_dir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
