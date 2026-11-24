#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐语言判包内 README 与它那一份散文源、与包内目录的菜单名是否一致。

只读包内文本与仓库里的散文源，不跑窗口、不看会话读数。
"""
import io
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.portable import portable_common as common
from tools.package_docs import readme_doc

from tools.portable.check_portable_window import WINDOW_PATH_TIMEOUT


def package_catalog(root):
    """README 的菜单名从包内目录取，不读仓库那份。"""
    return os.path.join(os.path.abspath(root), common.I18N_CATALOG_REL.replace("/", os.sep))


README_PREFIX = "README"
README_SUFFIX = ".txt"


def check_readmes(root, languages=None, timeout=WINDOW_PATH_TIMEOUT):
    languages = tuple(languages or common.package_languages())
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable, and every byte of it read has to go into the package)"]
    wanted = dict(zip(languages, common.readme_versions(languages)))
    found = set(name for name in common.walk_files(root)
                   if name.startswith(README_PREFIX)
                   and name.endswith(README_SUFFIX))
    lines = []
    for language in languages:
        name = wanted[language]
        if name not in found:
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
    for name in sorted(found - set(wanted.values())):
        lines.append("[FAIL] the package has %s but it corresponds to no language (the language catalog does not list it)" % name)
    if lines:
        return 2, lines
    lines.append("[OK] one README per language in the package: %s"
                 % ", ".join("%s -> %s" % (language, wanted[language])
                           for language in languages))
    return 0, lines


def _first_difference(left, right):
    left_lines, right_lines = left.splitlines(), right.splitlines()
    for number, (one, other) in enumerate(zip(left_lines, right_lines), 1):
        if one != other:
            return number
    return None if len(left_lines) == len(right_lines) else min(len(left_lines), len(right_lines)) + 1


def check_readme_language_scope(root, languages=None):
    """每一份 README 必须是它那一份散文源渲染出来的字节；两种语言不许共用一份散文。"""
    root = os.path.abspath(root)
    languages = tuple(languages or common.package_languages())
    lines = []
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable)"]
    catalog = package_catalog(root)
    if not os.path.isfile(catalog):
        return 2, ["[FAIL] the package has no %s: the menu names of the README come out of it, so without it nobody"
                   " can say which language a copy is in" % common.I18N_CATALOG_REL]
    try:
        common.catalog_rows(catalog)
    except ValueError as exc:
        return 2, ["[FAIL] %s" % exc]
    sources = readme_doc.prose_sources()
    for language in languages:
        if language not in sources:
            lines.append("[FAIL] %s/%s is not there: the %s copy of the README is rendered out of it and there is"
                         " nothing to judge that copy against"
                         % (readme_doc.PROSE_DIR_REL, readme_doc.prose_name(language, languages), language))
    if lines:
        return 2, lines
    prose_bytes = {}
    for language in languages:
        with io.open(readme_doc.prose_path(language, languages), "rb") as handle:
            prose_bytes[language] = handle.read()
    for position, language in enumerate(languages):
        for other in languages[position + 1:]:
            if prose_bytes[language] == prose_bytes[other]:
                lines.append("[FAIL] %s/%s and %s/%s are the same bytes: the prose is one shared copy under two"
                             " names, so one of the two languages reads the other's sentences"
                             % (readme_doc.PROSE_DIR_REL, readme_doc.prose_name(language, languages),
                                readme_doc.PROSE_DIR_REL, readme_doc.prose_name(other, languages)))
    if lines:
        return 2, lines
    for language in languages:
        name = common.readme_name(language, languages)
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
            continue
        with io.open(path, encoding="utf-8", errors="replace", newline="") as handle:
            text = handle.read()
        if "\r" in text:
            lines.append("[FAIL] %s holds a CR: the line endings have to stay LF (the bytes in the manifest must not"
                         " vary with the platform)" % name)
            continue
        try:
            expected = readme_doc.readme_text(language, catalog_path=catalog)
        except ValueError as exc:
            lines.append("[FAIL] %s" % exc)
            continue
        if text != expected:
            lines.append("[FAIL] %s is not the copy %s/%s renders for language %s: they differ from line %s on"
                         % (name, readme_doc.PROSE_DIR_REL, readme_doc.prose_name(language, languages),
                            language, _first_difference(text, expected) or "the end"))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the per-language scope of the README is pinned: each copy is the byte-for-byte render of"
                 " its own source under %s/, and no two languages share one source"
                 % readme_doc.PROSE_DIR_REL)
    return 0, lines
