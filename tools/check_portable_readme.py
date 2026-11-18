#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐语言判包内 README 与包内程序自报的菜单是否逐字一致。

只读包内文本和程序自报清单，不跑窗口、不看会话读数。
"""
import io
import os

import portable_common as common

from check_portable_window import (WINDOW_PATH_TIMEOUT, packaged_actions)


def package_catalog(root):
    """README 从包内目录取文本，不读仓库那份。"""
    return os.path.join(os.path.abspath(root), common.I18N_CATALOG_REL.replace("/", os.sep))


def catalog_row(root, key, language):
    """目录不在或读不成形就红；必须显式传包内目录，默认路径指的是仓库那份。-> (那一句 或 None, [失败行])"""
    try:
        return common.catalog_text(key, language, package_catalog(root)), []
    except ValueError as exc:
        return None, ["[FAIL] %s" % exc]


def check_readme_walkthrough(root, language, actions=None, timeout=WINDOW_PATH_TIMEOUT):
    lines = []
    readme_name = common.readme_name(language)
    readme = os.path.join(os.path.abspath(root), readme_name)
    if not os.path.isfile(readme):
        return 2, ["[FAIL] the package has no %s (the one for language %s) -- it is the copy **aimed at users**"
                   "(how to install a model and a motion after a double click)" % (readme_name, language)]
    try:
        with io.open(readme, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as exc:
        return 2, ["[FAIL] %s is unreadable: %s" % (readme, exc)]
    heading, problems = catalog_row(root, common.WALKTHROUGH_HEADING_KEY, language)
    lines += problems
    if problems:
        return 2, lines
    if heading is None:
        return 2, lines + ["[FAIL] the catalog inside the package has no %s row for %s: that copy of the README was rendered "
                           "from a catalog that cannot say what that section is called"
                           % (common.WALKTHROUGH_HEADING_KEY, language)]
    if actions is None:
        actions, more = packaged_actions(root, language, timeout=timeout)
        lines += more
        if not actions:
            return 2, lines
    bullets = common.readme_walkthrough(text, heading)
    if bullets is None:
        return 2, lines + ["[FAIL] %s has no such section (heading: %s) -- how to install a model and a motion after a double click "
                           "lives in it, and without it the user can only guess"
                           % (readme_name, heading)]
    got = [label for label, _note in bullets]
    want = [action["label"] for action in actions]
    for label in want:
        if label not in got:
            lines.append("[FAIL] that README section does not have this entry: %s (the menu has it -- the user can click it, the document does not say it)"
                         % label)
    for label in got:
        if label not in want:
            lines.append("[FAIL] that README section lists this entry: %s, yet the menu does **not** have it (the document says it, "
                         "the user cannot click it)" % label)
    for index, (left, right) in enumerate(zip(want, got)):
        if left != right:
            lines.append("[FAIL] the order of that README section disagrees with the menu: README entry %d is %r, "
                         "in the menu it is %r" % (index + 1, right, left))
            break
    for label, note in bullets:
        if not note:
            lines.append("[FAIL] the entry %r in that README section has not a single line of explanation (only a name, no how to use it)"
                         % label)
    if lines:
        return 2, lines
    lines.append("[OK] the section of %s (language %s) is **verbatim identical** to the menu: %d entries (the order matches too; both sides come from the"
                 "binary app_actions() reported by the binary itself in that language)" % (readme_name, language, len(want)))
    return 0, lines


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
    for language in languages:
        rc, more = check_readme_walkthrough(root, language, timeout=timeout)
        lines += more
        if rc != 0:
            return rc, lines
    lines.append("[OK] one README per language in the package: %s"
                 % ", ".join("%s -> %s" % (language, wanted[language])
                           for language in languages))
    return 0, lines

def check_readme_language_scope(root, languages=None, timeout=WINDOW_PATH_TIMEOUT):
    root = os.path.abspath(root)
    languages = tuple(languages or common.package_languages())
    lines = []
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable)"]
    if not os.path.isfile(package_catalog(root)):
        return 2, ["[FAIL] the package has no %s: the prose of the README is rendered out of it, so without it nobody can "
                   "say which language a copy is in" % common.I18N_CATALOG_REL]
    try:
        table = common.catalog_rows(package_catalog(root))
    except ValueError as exc:
        return 2, ["[FAIL] %s" % exc]
    keys = sorted(key for key, _language in table if key.startswith(common.README_KEY_PREFIX))
    if not keys:
        return 2, ["[FAIL] the catalog inside the package declares not a single %s key: this criterion would then judge an "
                   "empty thing" % common.README_KEY_PREFIX]
    texts = {}
    for key in keys:
        for language in languages:
            row = common.catalog_text(key, language, package_catalog(root))
            if row is None:
                lines.append("[FAIL] the catalog inside the package has no %s row for %s: that copy of the README cannot be in "
                             "that language" % (language, key))
                continue
            texts[(key, language)] = row
    if lines:
        return 2, lines
    for language in languages:
        name = common.readme_name(language, languages)
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
            continue
        with io.open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        for key in keys:
            want = texts[(key, language)]
            if want not in text:
                lines.append("[FAIL] %s does not carry this sentence of the catalog (%s, language %s): the prose of that copy is "
                             "not the one that language reads: %r" % (name, key, language, want[:60]))
                continue
            for other in languages:
                if other == language:
                    continue
                other_text = texts[(key, other)]
                if other_text != want and other_text in text:
                    lines.append("[FAIL] %s still carries the sentence of language %s (%s, language %s): %r -- the prose is one "
                                 "shared copy under two names" % (name, other, key, other, other_text[:60]))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the per-language scope of the README is pinned: every sentence of the prose comes from the column of "
                 "**that** language in the catalog inside the package, and no copy carries another language's sentence "
                 "(conclusion (a) of ticket 15, decided by ticket 02: the prose is translated too, not only the menu section)")
    return 0, lines
