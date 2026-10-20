#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The CJK literal scan (ticket 04): what the string literals under a tree carry, as facts.

What it produces, and what it does not
--------------------------------------
Every double-quoted **string literal** of every C++ source / header under the root whose body carries
CJK (or the full-width / punctuation forms that come with it), as (path, line, body) -- plus how many
source files the scan read. That is the whole of it: **this file decides nothing**. There is no
allowlist here, no verdict, and no "a literal was found => rc=1": a tree with one CJK literal and a
tree with none are both a scan that came out.

The judgement lives in tests/test_94_cjk_literals.py, and it reads the machine-readable lines an
instrument exe prints (docs/agents/instrument-self-report.md), never this file's stdout. The build runs
--emit once (cmake/mmdm_cjk_literals.cmake), the table it writes is compiled into that instrument, and
the criterion reconciles the instrument's rows with tools/cjk_literal_allowlist.jsonl in one
direction only (a literal the allowlist does not cover is red; an entry whose literal is gone is
not -- fewer CJK literals is the direction we want). ADR-0045 is the reason for the split: a build step may exist and produce facts, a criterion
may not open the text under src/.

The algorithm, and what it does not do
--------------------------------------
Stage 1 strip_comments() blanks out the bodies of // and /* */ (every offset and every newline kept,
so line numbers stay right); stage 2 string_literals() collects the double-quoted literals of what is
left. **Both are best-effort, not a lexer**, and the boundaries are written down here instead of being
smoothed over:

* two shapes are skipped on purpose, because reading them wrong is what turned a piece of code into
  one "literal" before (a scanner that lost its place on the character literal '"' reported 6 phantom
  literals in src/gui for ticket 20 and 22 for ticket 22):
  -- character literals 'x' and the escaped forms: the quote inside one is not a delimiter;
  -- raw strings R"( ... )" / R"tag( ... )tag": an HLSL body carries quotes and //.
* a literal whose closing quote is missing (a phantom quote in a comment, or a file that is not C++)
  stops at the end of the line and the scan carries on. src/ today has 2 raw strings and neither
  carries CJK; the three boundaries above are pinned by sample-string cases in
  tests/test_94_cjk_literals.py, so none of them can start hiding something.
* what is NOT scanned for: comments -- Chinese comments are this repository's convention (their
  hygiene is judged in scripts/githooks/pre-commit) -- and the language catalogue, which is data
  **outside** src/ whose Chinese is the point (i18n/catalog.tsv).
* line endings do not change the scan (a literal stops at CR or LF alike), but the paths it reads are
  pinned to a fixed line-ending rule by ADR-0016 and tools/check_recorded_bytes_eol.py.

Dependencies: the standard library and the repository itself. No PATH, no environment variable, no
git: the same tree gives the same facts on any machine.

Usage
-----
  <python> tools/check_cjk_literals.py --scan           # the facts on stdout: path<TAB>line<TAB>body
  <python> tools/check_cjk_literals.py --emit <base>    # <base>.h + <base>.cpp: the table the
                                                        # instrument carries (what the build runs)
  <python> tools/check_cjk_literals.py --scan --root <dir>

Exit code 0 = the facts came out. 2 = they did not, and the reason is on stderr: a scan that could not
be produced has to stop the build instead of leaving an empty table behind, because an empty table says
"this tree carries no CJK literal" -- a fact a failed scan cannot have measured.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")

#: The suffixes the scan covers -- the ticket says "C++ sources and headers under src".
SOURCE_SUFFIXES = (".cpp", ".h")

#: CJK **and** the punctuation / full-width forms that come with it: the ticket asks for both
#: ("full-width or CJK punctuation inside a literal is red too, not just Han characters").
#: Ranges: hangul jamo (1100-11ff), CJK radicals supplement, CJK symbols and punctuation
#: (3000-303f, ideographic space and the CJK brackets included), hiragana + katakana (3040-30ff, long
#: vowel mark included), bopomofo, hangul compatibility jamo, katakana phonetic extensions, enclosed
#: CJK letters, CJK ext A, unified ideographs (4e00-9fff), hangul syllables + jamo ext, compatibility
#: ideographs (f900-faff), CJK compatibility forms, half-width and full-width forms (ff00-ffef, so an
#: ASCII letter written full-width is caught), and the supplementary ideographic planes.
CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u2eff\u3000-\u303f\u3040-\u30ff\u3100-\u318f"
    "\u31f0-\u31ff\u3200-\u32ff\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f"
    "\uac00-\ud7af\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef\U00020000-\U0002fa1f]")

RAW_START = re.compile(r'R"([^()\\\x00-\x20]{0,16})\(')


class ScanFailed(Exception):
    """The facts could not be produced. Never a silent empty table: the caller turns this into rc=2."""


class Literal(object):
    """One double-quoted literal: the line it starts on, its offset, and its body as written."""

    __slots__ = ("line", "offset", "body")

    def __init__(self, line, offset, body):
        self.line = line
        self.offset = offset
        self.body = body


def read_text(path):
    # newline="" : the bytes are read as they are checked out, with no CRLF -> LF translation in the
    # middle of a literal (ADR-0016).
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


# ============================================================ the two stages of the scan

def _raw_end(text, i):
    """i points at the R of R"delim( ; return the index just past the closing )delim", or None."""
    match = RAW_START.match(text, i)
    if not match:
        return None
    if i and (text[i - 1].isalnum() or text[i - 1] == "_"):
        return None                     # an identifier that ends in R, not a raw-string prefix
    close = ")" + match.group(1) + '"'
    end = text.find(close, match.end())
    return len(text) if end < 0 else end + len(close)


def _quoted_end(text, i, quote):
    """i points at an opening quote; return the index just past its closing quote (len(text) if none)."""
    n = len(text)
    j = i + 1
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2                   # an escaped character, the escaped quote included, never closes it
            continue
        if c == quote:
            return j + 1
        if c in "\r\n":
            return j                  # unterminated (best-effort): stop at the end of the line
        j += 1
    return n


def strip_comments(text):
    """Stage 1: blank out the bodies of // and /* */, keeping every offset and every newline.

    String literals, character literals and raw strings are walked past: that is what keeps a //
    inside a string (or inside an HLSL body) from starting a comment, and what keeps the character
    literal '"' from hiding the rest of the line.
    """
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            end = text.find("\n", i)
            end = n if end < 0 else end
            for k in range(i, end):
                out[k] = " "
            i = end
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for k in range(i, end):
                if out[k] != "\n":
                    out[k] = " "
            i = end
            continue
        if c == "R" and i + 1 < n and text[i + 1] == '"':
            end = _raw_end(text, i)
            if end is not None:
                i = end
                continue
        if c in "\"'":
            i = _quoted_end(text, i, c)
            continue
        i += 1
    return "".join(out)


def string_literals(text):
    """Stage 2: the double-quoted literals of already-stripped text, with the line each starts on.

    The body is the text **as written** between the quotes (escapes untouched): that is the spelling
    a reader can find in the file, and it is the spelling the allowlist is keyed by.
    """
    out = []
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c == "R" and i + 1 < n and text[i + 1] == '"':
            end = _raw_end(text, i)
            if end is not None:
                line += text.count("\n", i, end)
                i = end
                continue
        if c == "'":
            i = _quoted_end(text, i, "'")      # character literal: its quote is not a delimiter
            continue
        if c == '"':
            end = _quoted_end(text, i, '"')
            closed = end <= n and text[end - 1:end] == '"'
            out.append(Literal(line, i, text[i + 1:end - 1 if closed else end]))
            line += text.count("\n", i, end)
            i = end
            continue
        i += 1
    return out


def literals_of(text, strip=True):
    return string_literals(strip_comments(text) if strip else text)


def cjk_chars(text):
    """The CJK / full-width characters in a string, in order, without repeats."""
    seen = []
    for ch in text:
        if CJK.match(ch) and ch not in seen:
            seen.append(ch)
    return seen


def source_files(root=SRC):
    found = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "build", "__pycache__")]
        for name in names:
            if name.endswith(SOURCE_SUFFIXES):
                found.append(os.path.join(base, name))
    return sorted(found)


def scan_text(rel, text, strip=True):
    """The hits of one text under one path -- the seam a case injects a sample string through."""
    return [(rel, lit.line, lit.body) for lit in literals_of(text, strip=strip)
            if CJK.search(lit.body)]


def scan(root=SRC, strip=True):
    """[(relative path, line, body)] for every CJK literal in the tree."""
    hits = []
    for path in source_files(root):
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        hits.extend(scan_text(rel, read_text(path), strip=strip))
    return hits


# ============================================================ the two shapes of "the facts came out"

def facts(root=SRC):
    """(hits, how many source files were read) -- or ScanFailed when the tree gave no scan at all."""
    if not os.path.isdir(root):
        raise ScanFailed("the tree to scan is not a directory: %s" % root)
    files = source_files(root)
    if not files:
        raise ScanFailed("the scan found no source file under %s (a suffix the scan covers: %s): with no "
                         "input the table would say \"this tree carries no CJK literal\", which is a fact "
                         "this scan cannot have measured" % (root, ", ".join(SOURCE_SUFFIXES)))
    return scan(root), len(files)


#: The table the instrument carries. The body is written byte for byte (octal escapes: at most three
#: digits, so the escape can never swallow the character after it), and the two counts below are the
#: facts a reader reconciles against the rows it got.
TABLE_HEADER = """\
// Generated by tools/check_cjk_literals.py from %(rows)d CJK string literals in %(files)d source files.
// Do not edit: the build writes this file (cmake/mmdm_cjk_literals.cmake), and this is a fact table,
// not a verdict -- tests/test_94_cjk_literals.py reconciles it with tools/cjk_literal_allowlist.jsonl.
#pragma once
#include <cstddef>

namespace mmdm {

struct CjkLiteralRow {
    const char* path;
    unsigned line;
    const char* body;
};

extern const CjkLiteralRow kCjkLiteralRows[];
extern const std::size_t kCjkLiteralRowCount;
extern const std::size_t kCjkScannedFileCount;

}
"""

TABLE_SOURCE = """\
// Generated by tools/check_cjk_literals.py -- do not edit (see cjk_literal_table.h).
#include "cjk_literal_table.h"

namespace mmdm {

const CjkLiteralRow kCjkLiteralRows[] = {
%(rows)s\
};

const std::size_t kCjkLiteralRowCount = %(count)d;
const std::size_t kCjkScannedFileCount = %(files)d;

}
"""


def cpp_text(text):
    """One C++ string literal holding exactly these bytes (the body as written, UTF-8 as read)."""
    out = ['"']
    for byte in text.encode("utf-8"):
        out.append("\\%03o" % byte if byte in (0x22, 0x5C) or byte < 0x20 or byte > 0x7E else chr(byte))
    out.append('"')
    return "".join(out)


def table_row(path, line, body):
    return "    {%s, %d, %s},\n" % (cpp_text(path), line, cpp_text(body))


def emit(base, root=SRC):
    """Write <base>.h and <base>.cpp. Returns (rows, files); raises ScanFailed instead of an empty table."""
    hits, files = facts(root)
    rows = "".join(table_row(path, line, body) for path, line, body in hits)
    if not rows:
        # An array of unknown size cannot be empty in C++; nothing reads past kCjkLiteralRowCount.
        rows = "    {\"\", 0, \"\"},  // the scan found no CJK literal\n"
    for path, text in ((base + ".h", TABLE_HEADER % {"rows": len(hits), "files": files}),
                       (base + ".cpp", TABLE_SOURCE % {"rows": rows, "count": len(hits), "files": files})):
        folder = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        except OSError as exc:
            raise ScanFailed("could not write %s: %s" % (path, exc))
    return len(hits), files


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="the CJK string literals under a tree, as facts (ticket 04: this decides nothing)")
    parser.add_argument("--root", default=SRC, help="the tree to scan (default: src/ of this repository)")
    parser.add_argument("--scan", action="store_true",
                        help="the facts on stdout, one per line: path<TAB>line<TAB>body")
    parser.add_argument("--emit", metavar="BASE",
                        help="write BASE.h and BASE.cpp: the table compiled into the instrument")
    args = parser.parse_args(argv)

    try:
        if args.emit:
            rows, files = emit(args.emit, args.root)
            print("[TABLE] %d CJK literals in %d source files -> %s.{h,cpp}" % (rows, files, args.emit))
            return 0
        hits, files = facts(args.root)
        for rel, line, body in hits:
            print("%s\t%d\t%s" % (rel, line, body))
        print("[SCAN] %d CJK literals in %d source files" % (len(hits), files))
        return 0
    except (ScanFailed, OSError) as exc:
        sys.stderr.write("[FAIL] the CJK literal scan could not be produced: %s\n" % exc)
        sys.stderr.write("[FAIL] the build has to stop here: an empty table would say \"this tree carries no "
                         "CJK literal\" instead of \"the scan did not run\"\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
