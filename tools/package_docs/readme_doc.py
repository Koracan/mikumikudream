#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 README 的渲染与判据。

用法：

    text = readme_text(language)
    problems = readme_problems()
"""

import io
import os
import sys
import re

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.portable import portable_common as common
from tools.package_docs import prose_forms
from tools.runtime import python_embed
from tools.runtime import verify_qt

PROSE_DIR_REL = "i18n"
PROSE_NAME = "readme_prose.txt"
PROSE_LANGUAGE_FORMAT = "readme_prose.%s.txt"

MARKER_ACTION = "action"
MARKER_NOTICE = "notice"
MARKER_KINDS = (MARKER_ACTION, MARKER_NOTICE)

#: 控制端口那三条契约的名字；散文只写哪一种语言怎么说，名字从这里取。
CONTROL_PORT_NOTICE_IDS = ("loopback-only", "no-authentication", "not-a-security-boundary")

TITLE_INDEX = 0
TITLE_BLANK_INDEX = 1
TITLE_RULE = "="
TITLE_FILLS = ("version", "platform")

FILL_PREFIX = "%"
FILL_TOKEN = re.compile(re.escape(FILL_PREFIX) + "([a-z][a-z0-9_]*)")

#: 这三个 fill 是程序名。Windows 上它们是带 .exe 的名字，散文写死它就是把渲染器的活抢先做了；本平台的程序没有
#: 后缀，那个名字同时是产品自己的名字，散文写它是正常的，改平台就跟着改的只是后缀。
PROGRAM_FILLS = ("gui", "cli", "launcher")
EXEC_SUFFIXES = (".exe",) if common.IS_WINDOWS else ()


def readme_fills(variant=prose_forms.VARIANT_PORTABLE):
    platform = "Windows x64" if common.IS_WINDOWS else "Linux x64"
    version = common.project_version() or ""
    if variant == prose_forms.VARIANT_MINIMAL:
        series = python_embed.SERIES
        library = python_embed.dll_name() if common.IS_WINDOWS else "libpython%s.so" % series
        return {"version": version, "platform": platform,
                "cli": common.CLI_PACKAGE_NAME, "mcp": common.MCP_PACKAGE_NAME,
                "series": series, "python_library": library}
    if variant != prose_forms.VARIANT_PORTABLE:
        raise ValueError("unknown README variant %r" % (variant,))
    return {"version": version, "qt": verify_qt.QT_VERSION,
            "cpython": python_embed.SHIPPED_VERSION, "platform": platform,
            "gui": common.GUI_PACKAGE_NAME, "cli": common.CLI_PACKAGE_NAME,
            "launcher": common.DOUBLE_CLICK_PACKAGE_NAME}


def prose_name(language, languages=None):
    """那种语言那一份散文源的名字：第一种语言没有后缀（README.txt 也是这样）。"""
    languages = tuple(languages or common.package_languages())
    if languages and language == languages[0]:
        return PROSE_NAME
    return PROSE_LANGUAGE_FORMAT % language


def prose_path(language, languages=None):
    return os.path.join(common.REPO_ROOT, PROSE_DIR_REL, prose_name(language, languages))


def prose_lines(language, languages=None, variant=prose_forms.VARIANT_PORTABLE):
    path = prose_path(language, languages)
    try:
        with io.open(path, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("the prose source of the README for language %s is not there (%s): %s"
                         % (language, path, exc))
    return prose_forms.select_variant(body.splitlines(), variant)


def prose_sources():
    """散文源目录里那几份 README 散文 -> {语言: 文件名}；第一种语言是那份没有后缀的。"""
    languages = common.package_languages()
    found = {}
    directory = os.path.join(common.REPO_ROOT, PROSE_DIR_REL)
    if not os.path.isdir(directory):
        return found
    for name in sorted(os.listdir(directory)):
        if name == PROSE_NAME:
            found[languages[0]] = name
        elif name.startswith("readme_prose.") and name.endswith(".txt"):
            found[name[len("readme_prose."):-len(".txt")]] = name
    return found


def _marker_ids(lines, kind):
    found = []
    for line in lines:
        for match in prose_forms.MARKER_SPAN.finditer(line):
            span = match.group(0)
            if not prose_forms.is_inline_marker(span):
                continue
            got_kind, key = prose_forms.inline_parts(span)
            if got_kind == kind:
                found.append(key)
    return found


def action_ids(language, prose=None, languages=None):
    lines = prose_lines(language, languages) if prose is None else [str(one) for one in prose]
    return _marker_ids(lines, MARKER_ACTION)


def control_port_note_ids(language=None, prose=None, languages=None):
    languages = tuple(languages or common.package_languages())
    lines = prose_lines(language or languages[0], languages) if prose is None else [str(one) for one in prose]
    return _marker_ids(lines, MARKER_NOTICE)


def notice_lines(language, prose=None, catalog_path=None, languages=None):
    """那一份散文源里讲控制端口的那几行，已经渲染好（id 已取到，% 占位符已填）。"""
    lines = prose_lines(language, languages) if prose is None else [str(one) for one in prose]
    return [expand(line, language, catalog_path) for line in lines
            if _marker_ids((line,), MARKER_NOTICE)]


def _marker_text(kind, key, language, catalog_path=None):
    if kind == MARKER_ACTION:
        return common.catalog_text("%s.%s" % (kind, key), language, catalog_path)
    if kind == MARKER_NOTICE:
        return key if key in CONTROL_PORT_NOTICE_IDS else None
    return None


def _marker_message(kind, key):
    return ("the prose source writes the inline marker %s%s%s%s%s, and this renderer does not resolve it:"
            " its kinds are %s, and an %s key has to be a key of the language catalog while a %s key has to"
            " be one of %s"
            % (prose_forms.MARKER_PREFIX, kind, prose_forms.INLINE_SEPARATOR, key,
               prose_forms.MARKER_SUFFIX, ", ".join(MARKER_KINDS), MARKER_ACTION, MARKER_NOTICE,
               ", ".join(CONTROL_PORT_NOTICE_IDS)))


def fill_names():
    return tuple(readme_fills())


def _fill_problems(language, lines):
    """标题里的版本与平台、以及正文里的可执行文件名，都是渲染时填进去的，不在散文里写死。"""
    problems = []
    name = prose_name(language)
    fills = readme_fills()
    for wanted in TITLE_FILLS:
        if FILL_PREFIX + wanted not in lines[TITLE_INDEX]:
            problems.append("[FAIL] %s: the title line writes no %s%s, and the version and the platform are"
                            " the renderer's to fill (a title typed with today's numbers is wrong tomorrow)"
                            % (name, FILL_PREFIX, wanted))
    for number, line in enumerate(lines, 1):
        for match in FILL_TOKEN.finditer(line):
            if match.group(1) in fills:
                continue
            problems.append("[FAIL] %s line %d writes %s, which is no fill this renderer knows: it knows %s"
                            % (name, number, match.group(0),
                               ", ".join(FILL_PREFIX + fill for fill in fill_names())))
        for fill, value in sorted(fills.items()):
            if not value or value not in line:
                continue
            if fill in PROGRAM_FILLS and not value.lower().endswith(EXEC_SUFFIXES):
                continue
            problems.append("[FAIL] %s line %d writes %r itself; that value is the %s%s the renderer"
                            " fills, so the prose never carries it" % (name, number, value, FILL_PREFIX, fill))
    return problems


def _filled(line, variant=prose_forms.VARIANT_PORTABLE):
    text = str(line)
    for name, value in readme_fills(variant).items():
        text = text.replace("%" + name, value)
    return text


def expand(line, language, catalog_path=None, variant=prose_forms.VARIANT_PORTABLE):
    text = str(line)
    if prose_forms.MARKER_SPAN.search(text) is None:
        return _filled(text, variant)
    out = []
    index = 0
    for match in prose_forms.MARKER_SPAN.finditer(text):
        span = match.group(0)
        if not prose_forms.is_inline_marker(span):
            raise ValueError("the prose source carries the marker %s on a line of its own: the README has no"
                             " block the renderer fills, only the inline shape %s"
                             % (span, prose_forms.INLINE_SHAPE))
        kind, key = prose_forms.inline_parts(span)
        found = _marker_text(kind, key, language, catalog_path)
        if found is None:
            raise ValueError(_marker_message(kind, key))
        out.append(text[index:match.start()])
        out.append(found)
        index = match.end()
    out.append(text[index:])
    return _filled("".join(out), variant)


def readme_lines(language, prose=None, catalog_path=None, languages=None,
                 variant=prose_forms.VARIANT_PORTABLE):
    """标题那一行、它下面那条等宽的横线，然后是散文源余下的每一行。"""
    lines = [str(one) for one in (prose_lines(language, languages, variant) if prose is None else prose)]
    if len(lines) <= TITLE_BLANK_INDEX:
        raise ValueError("the prose source of the README for language %s holds %d line(s): it starts with the"
                         " title and then an empty line, before the body" % (language, len(lines)))
    title = expand(lines[TITLE_INDEX], language, catalog_path, variant)
    out = [title, TITLE_RULE * len(title)]
    out += [expand(line, language, catalog_path, variant) for line in lines[TITLE_INDEX + 1:]]
    while out and not out[-1].strip():
        out.pop()
    return out


def readme_text(language, prose=None, catalog_path=None, languages=None,
                variant=prose_forms.VARIANT_PORTABLE):
    return chr(10).join(readme_lines(language, prose, catalog_path, languages, variant)) + chr(10)


def _source_problems(languages):
    problems = []
    sources = prose_sources()
    for language in languages:
        if language not in sources:
            problems.append("[FAIL] %s/%s is not there: the %s copy of the README is rendered out of it, and"
                            " one README per language has to be translated (a language in the catalog with no"
                            " prose source would fall back to another language's sentences)"
                            % (PROSE_DIR_REL, prose_name(language, languages), language))
    for language in sorted(set(sources) - set(languages)):
        problems.append("[FAIL] %s/%s is a prose source of language %s, which the language catalog does not"
                        " declare (the catalog is the one source of the set of languages)"
                        % (PROSE_DIR_REL, sources[language], language))
    return problems


def _shape_problems(language, lines):
    problems = []
    if not lines[TITLE_INDEX].strip():
        problems.append("[FAIL] %s: the first line of the prose source is empty, and it is the README's title"
                        % prose_name(language))
    if len(lines) <= TITLE_BLANK_INDEX or lines[TITLE_BLANK_INDEX].strip():
        problems.append("[FAIL] %s: the second line of the prose source is not empty, and the renderer writes"
                        " the title's rule there (as wide as the rendered title)"
                        % prose_name(language))
    return problems


def _marker_problems(language, lines, catalog_path):
    problems = []
    name = prose_name(language)
    for number, line in enumerate(lines, 1):
        for match in prose_forms.MARKER_SPAN.finditer(line):
            span = match.group(0)
            if not prose_forms.is_inline_marker(span):
                problems.append("[FAIL] %s line %d: the marker %s sits on a line of its own, and the README"
                                " has no block the renderer fills (only the inline shape %s)"
                                % (name, number, span, prose_forms.INLINE_SHAPE))
                continue
            kind, key = prose_forms.inline_parts(span)
            if _marker_text(kind, key, language, catalog_path) is not None:
                continue
            problems.append("[FAIL] %s line %d: %s" % (name, number, _marker_message(kind, key)))
    return problems


def _notice_problems(language):
    found = control_port_note_ids(language)
    problems = []
    if sorted(found) != sorted(CONTROL_PORT_NOTICE_IDS) or len(found) != len(CONTROL_PORT_NOTICE_IDS):
        problems.append("[FAIL] %s declares the control-port notices %r and the three facts the README owes"
                        " its reader are %r, one line each"
                        % (prose_name(language), tuple(found), CONTROL_PORT_NOTICE_IDS))
    return problems


def _walk_problems(languages):
    """每一份散文源走的菜单行：两份是同一串，同一份里一行只出现一次。"""
    problems = []
    walks = {}
    for language in languages:
        try:
            walks[language] = tuple(action_ids(language))
        except ValueError as exc:
            problems.append("[FAIL] %s" % exc)
    if len(languages) > 1:
        first = languages[0]
        for language in languages[1:]:
            if walks.get(language) != walks.get(first):
                problems.append("[FAIL] %s walks %r and %s walks %r: both copies lead the reader down the"
                                " same menu rows in the same order"
                                % (prose_name(language), walks.get(language),
                                   prose_name(first), walks.get(first)))
    for language in languages:
        seen = []
        for name in walks.get(language, ()):
            if name in seen:
                problems.append("[FAIL] %s walks the row %r twice: one line per menu row"
                                % (prose_name(language), name))
            seen.append(name)
    return problems


def readme_problems(languages=None, catalog_path=None):
    """散文源那一侧的点名消息；空列表表示可以渲染。"""
    languages = tuple(languages or common.package_languages())
    problems = _source_problems(languages)
    for language in languages:
        try:
            lines = prose_lines(language)
        except ValueError as exc:
            problems.append("[FAIL] %s" % exc)
            continue
        if not lines:
            problems.append("[FAIL] %s is empty: the README of that language is rendered out of it"
                            % prose_name(language))
            continue
        problems += _shape_problems(language, lines)
        problems += _fill_problems(language, lines)
        problems += _marker_problems(language, lines, catalog_path)
        problems += _notice_problems(language)
    problems += _walk_problems([language for language in languages
                               if os.path.isfile(prose_path(language))])
    return problems
