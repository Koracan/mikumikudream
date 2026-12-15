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
MINIMAL_PROSE_NAME = "minimal_readme_prose.txt"
MINIMAL_PROSE_LANGUAGE_FORMAT = "minimal_readme_prose.%s.txt"
SHARED_PROSE_NAME = "readme_shared_prose.txt"
SHARED_PROSE_LANGUAGE_FORMAT = "readme_shared_prose.%s.txt"

VARIANT_PORTABLE = "portable"
VARIANT_MINIMAL = "minimal"

MARKER_ACTION = "action"
MARKER_NOTICE = "notice"
MARKER_KINDS = (MARKER_ACTION, MARKER_NOTICE)

INCLUDE_PREFIX = prose_forms.MARKER_PREFIX + "include:"
BLOCK_PREFIX = prose_forms.MARKER_PREFIX + "block:"
MARKER_CLOSE = prose_forms.MARKER_SUFFIX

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


def _variant_prose_names(variant):
    if variant == VARIANT_MINIMAL:
        return MINIMAL_PROSE_NAME, MINIMAL_PROSE_LANGUAGE_FORMAT
    if variant == VARIANT_PORTABLE:
        return PROSE_NAME, PROSE_LANGUAGE_FORMAT
    raise ValueError("unknown README variant %r (it knows: %s, %s)"
                     % (variant, VARIANT_PORTABLE, VARIANT_MINIMAL))


def readme_fills(variant=VARIANT_PORTABLE):
    platform_name = "Windows x64" if common.IS_WINDOWS else "Linux x64"
    version = common.project_version() or ""
    if variant == VARIANT_MINIMAL:
        series = python_embed.SERIES
        library = python_embed.dll_name() if common.IS_WINDOWS else "libpython%s.so" % series
        return {"version": version, "platform": platform_name,
                "cli": common.CLI_PACKAGE_NAME, "mcp": common.MCP_PACKAGE_NAME,
                "series": series, "python_library": library}
    if variant != VARIANT_PORTABLE:
        _variant_prose_names(variant)
    return {"version": version, "qt": verify_qt.QT_VERSION,
            "cpython": python_embed.SHIPPED_VERSION, "platform": platform_name,
            "gui": common.GUI_PACKAGE_NAME, "cli": common.CLI_PACKAGE_NAME,
            "launcher": common.DOUBLE_CLICK_PACKAGE_NAME}


def _language_prose_name(language, languages, first_name, language_format):
    languages = tuple(languages or common.package_languages())
    if languages and language == languages[0]:
        return first_name
    return language_format % language


def prose_name(language, languages=None, variant=VARIANT_PORTABLE):
    """那种语言那一份散文源的名字：第一种语言没有后缀（README.txt 也是这样）。"""
    first_name, language_format = _variant_prose_names(variant)
    return _language_prose_name(language, languages, first_name, language_format)


def prose_path(language, languages=None, variant=VARIANT_PORTABLE):
    return os.path.join(common.REPO_ROOT, PROSE_DIR_REL, prose_name(language, languages, variant))


def shared_prose_name(language, languages=None):
    return _language_prose_name(language, languages, SHARED_PROSE_NAME, SHARED_PROSE_LANGUAGE_FORMAT)


def shared_prose_path(language, languages=None):
    return os.path.join(common.REPO_ROOT, PROSE_DIR_REL, shared_prose_name(language, languages))


def _read_source(path, what):
    try:
        with io.open(path, encoding="utf-8", newline="") as handle:
            body = handle.read()
    except OSError as exc:
        raise ValueError("%s is not there (%s): %s" % (what, path, exc))
    return body.splitlines()


def raw_prose_lines(language, languages=None, variant=VARIANT_PORTABLE):
    path = prose_path(language, languages, variant)
    return _read_source(path, "the prose source of the README for language %s" % language)


def shared_blocks(language, languages=None):
    path = shared_prose_path(language, languages)
    lines = _read_source(path, "the shared prose source for language %s" % language)
    blocks = {}
    current = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(BLOCK_PREFIX) and stripped.endswith(MARKER_CLOSE):
            name = stripped[len(BLOCK_PREFIX):-len(MARKER_CLOSE)].strip()
            if not name:
                raise ValueError("the shared prose source %s carries an empty block name: %r" % (path, line))
            if name in blocks:
                raise ValueError("the shared prose source %s declares the block %r twice" % (path, name))
            current = name
            blocks[current] = []
            continue
        if current is None:
            if stripped:
                raise ValueError("the shared prose source %s carries a line outside a block: %r"
                                 % (path, line))
            continue
        blocks[current].append(line)
    return blocks


def _include_name(line):
    stripped = str(line).strip()
    if stripped.startswith(INCLUDE_PREFIX) and stripped.endswith(MARKER_CLOSE):
        return stripped[len(INCLUDE_PREFIX):-len(MARKER_CLOSE)].strip()
    return None


def _expand_includes(lines, language, languages, blocks, stack=()):
    out = []
    for line in lines:
        name = _include_name(line)
        if name is None:
            out.append(line)
            continue
        if not name:
            raise ValueError("the prose source for language %s carries an empty include marker" % language)
        if name in stack:
            raise ValueError("the shared prose source includes %r in a cycle (%s)"
                             % (name, " -> ".join(stack + (name,))))
        if name not in blocks:
            raise ValueError("the prose source for language %s writes %s%s%s and the shared prose source %s"
                             " has no block by that name (it has: %s)"
                             % (language, INCLUDE_PREFIX, name, MARKER_CLOSE,
                                shared_prose_name(language, languages), ", ".join(sorted(blocks))))
        out += _expand_includes(blocks[name], language, languages, blocks, stack + (name,))
    return out


def _prepare_lines(lines, language, languages=None, variant=VARIANT_PORTABLE):
    blocks = shared_blocks(language, languages)
    expanded = _expand_includes([str(one) for one in lines], language, languages, blocks)
    return prose_forms.select_variant(expanded, variant)


def prose_lines(language, languages=None, variant=VARIANT_PORTABLE):
    return _prepare_lines(raw_prose_lines(language, languages, variant), language, languages, variant)


def prose_sources(variant=VARIANT_PORTABLE):
    """散文源目录里那几份 README 散文 -> {语言: 文件名}；第一种语言是那份没有后缀的。"""
    languages = common.package_languages()
    found = {}
    directory = os.path.join(common.REPO_ROOT, PROSE_DIR_REL)
    if not os.path.isdir(directory):
        return found
    first_name, language_format = _variant_prose_names(variant)
    prefix = language_format.split("%s", 1)[0]
    for name in sorted(os.listdir(directory)):
        if name == first_name:
            found[languages[0]] = name
        elif name.startswith(prefix) and name.endswith(".txt"):
            found[name[len(prefix):-len(".txt")]] = name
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


def action_ids(language, prose=None, languages=None, variant=VARIANT_PORTABLE):
    lines = (prose_lines(language, languages, variant) if prose is None
             else _prepare_lines(prose, language, languages, variant))
    return _marker_ids(lines, MARKER_ACTION)


def control_port_note_ids(language=None, prose=None, languages=None, variant=VARIANT_PORTABLE):
    languages = tuple(languages or common.package_languages())
    lines = (prose_lines(language or languages[0], languages, variant) if prose is None
             else _prepare_lines(prose, language or languages[0], languages, variant))
    return _marker_ids(lines, MARKER_NOTICE)


def notice_lines(language, prose=None, catalog_path=None, languages=None, variant=VARIANT_PORTABLE):
    """那一份散文源里讲控制端口的那几行，已经渲染好（id 已取到，% 占位符已填）。"""
    lines = (prose_lines(language, languages, variant) if prose is None
             else _prepare_lines(prose, language, languages, variant))
    return [expand(line, language, catalog_path, variant) for line in lines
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


def fill_names(variant=VARIANT_PORTABLE):
    return tuple(readme_fills(variant))


def _fill_problems(language, lines, variant, languages=None):
    """标题里的版本与平台、以及正文里的可执行文件名，都是渲染时填进去的，不在散文里写死。"""
    problems = []
    name = prose_name(language, languages, variant)
    fills = readme_fills(variant)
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
                               ", ".join(FILL_PREFIX + fill for fill in fill_names(variant))))
        for fill, value in sorted(fills.items()):
            if not value or value not in line:
                continue
            if fill in PROGRAM_FILLS and not value.lower().endswith(EXEC_SUFFIXES):
                continue
            problems.append("[FAIL] %s line %d writes %r itself; that value is the %s%s the renderer"
                            " fills, so the prose never carries it" % (name, number, value, FILL_PREFIX, fill))
    return problems


def _filled(line, variant=VARIANT_PORTABLE):
    text = str(line)
    for name, value in readme_fills(variant).items():
        text = text.replace("%" + name, value)
    return text


def expand(line, language, catalog_path=None, variant=VARIANT_PORTABLE):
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


def readme_lines(language, prose=None, catalog_path=None, languages=None, variant=VARIANT_PORTABLE):
    """标题那一行、它下面那条等宽的横线，然后是散文源余下的每一行。"""
    lines = (prose_lines(language, languages, variant) if prose is None
             else _prepare_lines(prose, language, languages, variant))
    if len(lines) <= TITLE_BLANK_INDEX:
        raise ValueError("the prose source of the README for language %s holds %d line(s): it starts with the"
                         " title and then an empty line, before the body" % (language, len(lines)))
    title = expand(lines[TITLE_INDEX], language, catalog_path, variant)
    out = [title, TITLE_RULE * len(title)]
    out += [expand(line, language, catalog_path, variant) for line in lines[TITLE_INDEX + 1:]]
    while out and not out[-1].strip():
        out.pop()
    return out


def readme_text(language, prose=None, catalog_path=None, languages=None, variant=VARIANT_PORTABLE):
    return chr(10).join(readme_lines(language, prose, catalog_path, languages, variant)) + chr(10)


def _source_problems(languages, variant):
    problems = []
    sources = prose_sources(variant)
    for language in languages:
        if language not in sources:
            problems.append("[FAIL] %s/%s is not there: the %s copy of the README is rendered out of it, and"
                            " one README per language has to be translated (a language in the catalog with no"
                            " prose source would fall back to another language's sentences)"
                            % (PROSE_DIR_REL, prose_name(language, languages, variant), language))
    for language in sorted(set(sources) - set(languages)):
        problems.append("[FAIL] %s/%s is a prose source of language %s, which the language catalog does not"
                        " declare (the catalog is the one source of the set of languages)"
                        % (PROSE_DIR_REL, sources[language], language))
    return problems


def _shape_problems(language, lines, variant, languages=None):
    problems = []
    if not lines[TITLE_INDEX].strip():
        problems.append("[FAIL] %s: the first line of the prose source is empty, and it is the README's title"
                        % prose_name(language, languages, variant))
    if len(lines) <= TITLE_BLANK_INDEX or lines[TITLE_BLANK_INDEX].strip():
        problems.append("[FAIL] %s: the second line of the prose source is not empty, and the renderer writes"
                        " the title's rule there (as wide as the rendered title)"
                        % prose_name(language, languages, variant))
    return problems


def _marker_problems(language, lines, catalog_path, variant, languages=None):
    problems = []
    name = prose_name(language, languages, variant)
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


def _notice_problems(language, variant, languages=None):
    found = control_port_note_ids(language, variant=variant)
    problems = []
    if sorted(found) != sorted(CONTROL_PORT_NOTICE_IDS) or len(found) != len(CONTROL_PORT_NOTICE_IDS):
        problems.append("[FAIL] %s declares the control-port notices %r and the three facts the README owes"
                        " its reader are %r, one line each"
                        % (prose_name(language, languages, variant), tuple(found), CONTROL_PORT_NOTICE_IDS))
    return problems


def _walk_problems(languages, variant):
    """每一份散文源走的菜单行：两份是同一串，同一份里一行只出现一次。"""
    problems = []
    walks = {}
    for language in languages:
        try:
            walks[language] = tuple(action_ids(language, variant=variant))
        except ValueError as exc:
            problems.append("[FAIL] %s" % exc)
    if len(languages) > 1:
        first = languages[0]
        for language in languages[1:]:
            if walks.get(language) != walks.get(first):
                problems.append("[FAIL] %s walks %r and %s walks %r: both copies lead the reader down the"
                                " same menu rows in the same order"
                                % (prose_name(language, languages, variant), walks.get(language),
                                   prose_name(first, languages, variant), walks.get(first)))
    for language in languages:
        seen = []
        for name in walks.get(language, ()):
            if name in seen:
                problems.append("[FAIL] %s walks the row %r twice: one line per menu row"
                                % (prose_name(language, languages, variant), name))
            seen.append(name)
    return problems


def readme_problems(languages=None, catalog_path=None, variant=VARIANT_PORTABLE):
    """散文源那一侧的点名消息；空列表表示可以渲染。"""
    languages = tuple(languages or common.package_languages())
    problems = _source_problems(languages, variant)
    for language in languages:
        try:
            lines = prose_lines(language, languages, variant)
        except ValueError as exc:
            problems.append("[FAIL] %s" % exc)
            continue
        if not lines:
            problems.append("[FAIL] %s is empty: the README of that language is rendered out of it"
                            % prose_name(language, languages, variant))
            continue
        problems += _shape_problems(language, lines, variant, languages)
        problems += _fill_problems(language, lines, variant, languages)
        problems += _marker_problems(language, lines, catalog_path, variant, languages)
        problems += _notice_problems(language, variant, languages)
    problems += _walk_problems([language for language in languages
                               if os.path.isfile(prose_path(language, languages, variant))], variant)
    return problems
