#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内内部算子清单的渲染与判据。

用法：

    text = api_doc_internal_text(payload)
    problems = api_doc_internal_problems(payload, text)
"""

import io
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import api_doc
from tools.package_docs import prose_forms

API_INTERNAL_DOC_DIR = api_doc.API_DOC_DIR
API_INTERNAL_DOC_NAME = "PYTHON-API-INTERNAL.md"
API_INTERNAL_DOC_PATH = "%s/%s" % (API_INTERNAL_DOC_DIR, API_INTERNAL_DOC_NAME)

GENERATED_API_JSON_INTERNAL_DOC = "api-json-internal"

PROSE_NAME = "api_doc_internal_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)

API_INTERNAL_SECTIONS = (api_doc.API_DOC_OPERATORS_HEADING,)

PROSE_LABEL = "api-doc-internal"


def prose_lines():
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the internal operator list is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def internal_operators(payload):
    return api_doc.internal_operators(payload)


def api_doc_internal_text(payload, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    return api_doc.api_doc_text(payload, prose=lines, keep=api_doc.is_internal_operator)


def _prose_problems(prose, payload, text):
    problems = prose_forms.skeleton_problems(API_INTERNAL_SECTIONS, prose, PROSE_LABEL, text=text)
    problems += prose_forms.prose_fence_problems(prose, PROSE_LABEL)
    problems += prose_forms.prose_number_problems(prose, PROSE_LABEL)
    problems += prose_forms.prose_table_problems(prose, PROSE_LABEL, api_doc.TABLE_HEADERS)
    problems += prose_forms.prose_name_problems(prose, payload, PROSE_LABEL)
    problems += prose_forms.inline_problems(prose, payload, PROSE_LABEL)
    return problems


def api_doc_internal_problems(payload, text, prose=None):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    problems = _prose_problems(lines, payload, text)
    problems += api_doc.version_problems(payload, text)
    problems += api_doc.operator_problems(payload, text, lines, api_doc.is_internal_operator,
                                          api_doc.OPERATOR_HALF_INTERNAL)
    problems += api_doc.other_half_section_problems(payload, text, api_doc.OPERATOR_HALF_INTERNAL)
    return problems
