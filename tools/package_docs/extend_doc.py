#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内扩展文档的渲染。

用法：

    text = extend_doc_text(payload)
"""
import io
import json
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import package_names
from tools.package_docs import prose_forms

EXTEND_DOC_DIR = "docs"
EXTEND_DOC_NAME = "EXTENDING.md"
EXTEND_DOC_PATH = "%s/%s" % (EXTEND_DOC_DIR, EXTEND_DOC_NAME)

GENERATED_EXTEND_DOC = "extending"

PROSE_NAME = "extend_prose.md"
PROSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), PROSE_NAME)


def prose_lines():
    try:
        with io.open(PROSE_PATH, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the extension document is not there (%s): %s"
                         % (PROSE_PATH, exc))
    return body.splitlines()


def extend_doc_lines(payload, prose=None, variant=prose_forms.VARIANT_PORTABLE):
    lines = prose_lines() if prose is None else [str(line) for line in prose]
    out = [package_names.fill_names(prose_forms.expand_inline(payload, line))
           for line in prose_forms.select_variant(lines, variant)]
    while out and not out[-1].strip():
        out.pop()
    return out


def extend_doc_text(payload, prose=None, variant=prose_forms.VARIANT_PORTABLE):
    return chr(10).join(extend_doc_lines(payload, prose, variant)) + chr(10)


if __name__ == "__main__":
    payload = json.load(io.open(sys.argv[1], encoding="utf-8"))
    sys.stdout.write(extend_doc_text(payload))
