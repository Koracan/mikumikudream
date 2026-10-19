#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ticket 23: the string literals under src/ carry no CJK characters (against a justified allowlist).

What it judges
--------------
The **string literals** of every C++ source / header under src/, in two directions
(docs/agents/test-disciplines.md 3.2 -- a list-shaped criterion has to judge both ways, or the list
just grows):

* forward -- a CJK literal that the allowlist does not cover is red, and the red names file and line;
* reverse -- every allowlist entry has to **still match**: translate that literal into English (or
  delete it) and the entry becomes an empty entry and the criterion is red. That is the half that
  keeps tickets 20/21/22 from quietly drifting back.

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
  carries CJK; a case in tests/test_94_cjk_literals.py re-measures that, so the skip cannot start
  hiding something.
* what is NOT judged: comments -- Chinese comments are this repository's convention
  (tests/test_71_comments_carry_no_ticket_or_doc_pointer.py scans exactly those) -- and the language
  catalogue, which is data **outside** src/ whose Chinese is the point (i18n/catalog.tsv).
* line endings do not change the scan (a literal stops at CR or LF alike), but the paths it reads are
  pinned to a fixed line-ending rule by ADR-0016 and tools/check_recorded_bytes_eol.py.

Dependencies: the standard library and the repository itself. No PATH, no environment variable, no
git: the criterion must give the same verdict on the machine that runs it as on any other one.

Usage
-----
  <python> tools/check_cjk_literals.py            # the criterion (rc=0 green / 1 red)
  <python> tools/check_cjk_literals.py --scan     # every CJK literal as file:line + body
  <python> tools/check_cjk_literals.py --list     # the allowlist, kind by kind, with the hit counts
  <python> tools/check_cjk_literals.py --kinds   # the kinds and why each one is allowed to stay
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")

#: Where the entries live: one JSON object per line, so the diff of "one name changed" is one line.
ALLOWLIST_PATH = os.path.join(HERE, "cjk_literal_allowlist.jsonl")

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
    a reader can find in the file, and the allowlist is keyed by it.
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
    """The hits of one file's text under one path -- the seam a test injects a patched file through."""
    return [(rel, lit.line, lit.body) for lit in literals_of(text, strip=strip)
            if CJK.search(lit.body)]


def scan(root=SRC, strip=True):
    """[(relative path, line, body)] for every CJK literal in the tree."""
    hits = []
    for path in source_files(root):
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        hits.extend(scan_text(rel, read_text(path), strip=strip))
    return hits


# ============================================================ the allowlist

#: Why each kind of entry is allowed to stay Chinese. Every entry names one of these; an entry whose
#: kind is missing here, or whose why is empty, is red -- a whitelist entry without a reason is a hole.
KINDS = {
    "fixture-data-name":
        "ticket 22 D1-D11: a name that is written into the bytes of assets/fixtures/** -- bone names, "
        "PMX name fields (model / display slot / grant / joint type), material names, rigid-body and "
        "joint names, VMD track names, morph names, the malformed samples' names, plus the README's own "
        "section and column headings. MMD matches bones and materials by their original names, and "
        "manifest.json records a sha256 per product, so one character translated = different product "
        "bytes and a re-anchor of every recorded hash. Data, not text. (The descriptive prose that used "
        "to be registered here -- a fixture's purpose / notes, the malformed samples' purposes -- no "
        "longer exists: nothing of that kind is written into a product or into the table.)",
    "product-byte-name":
        "ticket 21 A: a name written into the product bytes of the PMX / VMD write-side selftest "
        "(model_name, model_comment, material, bone, morph, rigid-body and joint names). Same "
        "reasoning as the fixtures: it is the name the reader side has to recognise. Data, not text.",
    "mmd-fallback-name":
        "ticket 21 B: not written into a product byte, but translating it replaces the thing it names "
        "-- an MMD save-dialog menu label, a PMX 2.0 external-parent field name, the fixture bone name "
        "--chain takes, the bone a WARN names, the flagship model's bone / rigid-body pair that goes "
        "into the H1 report. The CJK part is **data** (a name), not text: the English sentence around "
        "it is interface text and has already been translated by ticket 21.",
    "gui-widget-copy":
        "ticket 13: window widget copy -- the QFileDialog titles / filters / default file names, and the "
        "label + what columns of app_actions() (those 35 are **dead data**: the display text already "
        "comes from i18n::action_label() / action_tip()). Neither data nor interface text: this is the "
        "language catalogue's turf. **This kind has to end up empty once ticket 13 closes** -- the 14 "
        "dialog strings move into i18n/, and the 35 dead columns are deleted or become the display "
        "source. Until then they are registered here rather than quietly exempted.",
}


def load_allowlist(path=ALLOWLIST_PATH):
    """The registry, one JSON object per line. A missing file is loud, never a silent empty list."""
    if not os.path.isfile(path):
        raise SystemExit("[RED] the allowlist file is missing: %s -- an empty registry would make every "
                         "criterion below it vacuous" % path)
    entries = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            try:
                entries.append(json.loads(line))
            except ValueError as exc:
                raise SystemExit("[RED] %s:%d is not one JSON object: %s" % (path, number, exc))
    return entries


def reason_of(entry):
    return KINDS.get(entry.get("kind"), "")


def judge(hits, allowlist):
    """(problem list, hit table). Pure: no filesystem, no git, no environment.

    hits is what scan() found and allowlist is the registry to judge it against; both are arguments,
    which is what lets a test inject a broken tree without touching the repository.
    """
    bad, table = [], {}
    if not allowlist:
        return ["[D] the allowlist is empty: this criterion would then spin on nothing (the registry has "
                "to spell out, entry by entry, which CJK literal is data)"], table

    registry = {}
    for entry in allowlist:
        key = (entry.get("path"), entry.get("text"))
        if not entry.get("path") or not entry.get("text"):
            bad.append("[D] an allowlist entry names no path or no text: %r" % (entry,))
            continue
        if not reason_of(entry):
            bad.append("[D] an allowlist entry has no reason: %s kind=%s %r -- every entry has to say "
                       "why it is data and not text (is its kind in KINDS?)"
                       % (entry["path"], entry.get("kind"), entry["text"][:40]))
        if key in registry:
            bad.append("[DUPLICATE] two allowlist entries for the same literal: %s %r -- the second one "
                       "books the same name twice and the count comparison stops meaning anything"
                       % (entry["path"], entry["text"][:40]))
        registry[key] = entry

    seen = {}
    for rel, line, body in hits:
        key = (rel, body)
        seen[key] = seen.get(key, 0) + 1
        table.setdefault(key, []).append(line)

    for key, entry in sorted(registry.items(), key=lambda kv: kv[0][0]):
        want = entry.get("count", 1)
        got = seen.get(key, 0)
        if got < want:
            bad.append("[EMPTY] an allowlist entry matches nothing any more: %s kind=%s %r expected "
                       "%d, found %d -- somebody translated that literal into English or deleted it; "
                       "for the data kinds the CJK literal **is** the name in the product, so it has to "
                       "be a deliberate decision (change the registry in the same commit), not a drift"
                       % (key[0], entry.get("kind"), key[1][:40], want, got))
        elif got > want:
            bad.append("[DRIFT] an allowlist entry does not match the tree: %s kind=%s %r declared %d, "
                       "found %d at %s -- whoever added the literal has to add the entry at the same time"
                       % (key[0], entry.get("kind"), key[1][:40], want, got, table[key]))

    for key in sorted(seen, key=lambda k: (k[0], table[k][0])):
        if key not in registry:
            for line in table[key]:
                bad.append("[CJK] %s:%d: a string literal carries CJK (%s) and the allowlist does not "
                           "cover it: %r"
                           % (key[0], line, " ".join(cjk_chars(key[1])), key[1][:60]))
    return bad, table


def problems(root=SRC, allowlist=None):
    """(problem list, hit table) for a tree."""
    return judge(scan(root), load_allowlist() if allowlist is None else allowlist)


def main(argv=None):
    parser = argparse.ArgumentParser(description="no CJK in the string literals under src/ (ticket 23)")
    parser.add_argument("--list", action="store_true", help="the allowlist, kind by kind, with hit counts")
    parser.add_argument("--scan", action="store_true", help="every CJK literal as file:line + body")
    parser.add_argument("--kinds", action="store_true", help="the kinds and why each may stay CJK")
    args = parser.parse_args(argv)

    if args.scan:
        hits = scan()
        for rel, line, body in hits:
            print("%s:%d\t%s" % (rel, line, body.replace("\n", "\\n")))
        print("[SCAN] %d CJK literals in %d source files" % (len(hits), len(source_files())))
        return 0

    if args.kinds:
        for kind in sorted(KINDS):
            print("[KIND ] %-20s %s" % (kind, KINDS[kind]))
        return 0

    allowlist = load_allowlist()
    if args.list:
        kinds, files = {}, {}
        for entry in allowlist:
            kinds[entry["kind"]] = kinds.get(entry["kind"], 0) + 1
            files.setdefault(entry["kind"], set()).add(entry["path"])
        for kind in sorted(kinds):
            print("[LIST ] %-20s %-4d entries in %d files" % (kind, kinds[kind], len(files[kind])))
        print("[LIST ] TOTAL %d entries" % len(allowlist))
        return 0

    bad, table = problems()
    if bad:
        for item in bad:
            print("[RED] %s" % item)
        print("[SUMMARY] %d red (a string literal under src/ may only carry CJK if the allowlist says why)"
              % len(bad))
        return 1
    print("[OK] %d CJK literals under src/, all of them covered by the %d allowlist entries, and every "
          "entry still matches (%d source files scanned)"
          % (len(table), len(allowlist), len(source_files())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
