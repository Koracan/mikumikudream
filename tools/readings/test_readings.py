#!/usr/bin/env python3
"""Read-only reader for JSONL test result files.

verbs:
  verdict <PATH>...        identity, counts and exit code of each reading
  failures <PATH>          the fail / error cases and their reasons
  compare <PATH_A> <PATH_B>  case names and statuses between two readings

exit codes: 0 green or equivalent, 1 not green or different, 2 usage error.
"""

import argparse
import json
import os
import sys

RESULTS_DIRNAME = os.path.join("build", "test-results")
COUNT_WORDS = ("passed", "failed", "errored", "skipped", "unknown")
NOT_PASSING_WORDS = ("failed", "errored", "unknown")
CASE_STATUSES = ("pass", "fail", "error", "skip", "unknown")
RED_STATUSES = ("fail", "error")
STATUS_COUNT_WORD = {"pass": "passed", "fail": "failed", "error": "errored",
                     "skip": "skipped", "unknown": "unknown"}
HEADER_CELLS = ("tier", "pattern", "jobs", "exe", "exe_sha256", "exe_mtime", "utc",
                "verdict", "collected", "run_id", "checkout", "branch", "head", "dirty",
                "cpu_count")
RUN_FIELDS = ("tier", "jobs", "elapsed", "cases", "passed", "failed", "errored",
              "skipped", "unknown")
STAGE_FIELDS = ("name", "ran", "rc", "elapsed", "command", "why")
MODULE_FIELDS = ("module", "cases", "status", "passed", "failed", "errored", "skipped",
                 "unknown", "elapsed")
CASE_FIELDS = ("module", "case", "status", "reason", "elapsed")
KIND_FIELDS = {"run": RUN_FIELDS, "stage": STAGE_FIELDS, "module": MODULE_FIELDS, "case": CASE_FIELDS}
PLURAL = {"run": "runs", "stage": "stages", "module": "modules", "case": "cases"}
INT_FIELDS = ("jobs", "cases", "passed", "failed", "errored", "skipped", "unknown", "rc")
FLOAT_FIELDS = ("elapsed",)
BOOL_FIELDS = ("ran",)
STRING_FIELDS = ("tier", "module", "case", "status", "name", "command", "why", "reason")
VERDICT_WORDS = ("green", "product-red", "no-verdict")
VERDICT_MEANING = {"green": "the run judged and nothing is red",
                   "product-red": "the run judged something red",
                   "no-verdict": "the run decided nothing"}
DEFAULT_LIMIT = 10


class ReadingsError(Exception):
    """Usage error; the CLI turns it into exit code 2."""


def _clip(text, limit=400):
    flat = " ".join(str(text if text is not None else "").split())
    return flat if len(flat) <= limit else flat[:limit] + "...(clipped)"


def seconds_text(value):
    return "unknown" if value is None else "%.3fs" % value


def _as_int(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if value is None:
        return None
    text = str(value).strip()
    if text in ("", "-", "None", "none", "unknown"):
        return None
    try:
        return int(text)
    except ValueError:
        return value


def _as_float(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text in ("", "-", "None", "none", "unknown"):
        return None
    if text.endswith("s"):
        text = text[:-1]
    try:
        return float(text)
    except ValueError:
        return None


def _normalize(kind, row):
    out = dict((key, row.get(key)) for key in KIND_FIELDS[kind] if key in row)
    for key in INT_FIELDS:
        if key in out and out[key] is not None:
            out[key] = _as_int(out[key])
    for key in FLOAT_FIELDS:
        if key in out and out[key] is not None:
            out[key] = _as_float(out[key])
    for key in BOOL_FIELDS:
        if key in out:
            out[key] = bool(_as_int(out[key]))
    for key in STRING_FIELDS:
        if out.get(key) is not None:
            out[key] = str(out[key])
    return out


def load_run(path):
    abspath = os.path.abspath(path)
    if os.path.isdir(abspath):
        raise ReadingsError("%s is a directory, not a result file" % abspath)
    try:
        with open(abspath, "r", encoding="utf-8", errors="replace", newline="") as handle:
            text = handle.read()
    except OSError as exc:
        raise ReadingsError("cannot read %s: %s" % (abspath, exc))
    readings = {"path": abspath, "header": {}, "runs": [], "stages": [], "modules": [],
                "cases": [], "skipped_records": 0, "problems": [], "truncated": False}
    numbered = [(index, line) for index, line in enumerate(text.splitlines(), 1) if line.strip()]
    last = numbered[-1][0] if numbered else 0
    for index, line in numbered:
        try:
            parsed = json.loads(line)
        except ValueError as exc:
            readings["problems"].append("line %d is not JSON (%s)" % (index, _clip(exc, 80)))
            if index == last:
                readings["truncated"] = True
            continue
        if not isinstance(parsed, dict) or "kind" not in parsed:
            readings["skipped_records"] += 1
            continue
        kind = parsed["kind"]
        if kind == "header":
            fields = parsed.get("fields")
            if isinstance(fields, dict):
                for key in HEADER_CELLS:
                    if key in fields:
                        readings["header"][key] = fields[key]
            continue
        if kind not in KIND_FIELDS:
            readings["skipped_records"] += 1
            continue
        rest = dict((key, value) for key, value in parsed.items() if key != "kind")
        readings[PLURAL[kind]].append(_normalize(kind, rest))
    if text and not text.endswith("\n"):
        readings["truncated"] = True
        readings["problems"].append("the file does not end with a newline")
    if not readings["header"]:
        readings["problems"].append("there is no header record in this file")
    if not readings["runs"]:
        readings["problems"].append("there is no run record in this file")
    return readings


def reading_id(path):
    abspath = os.path.abspath(path)
    try:
        with open(abspath, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    parsed = json.loads(line)
                except ValueError:
                    break
                if isinstance(parsed, dict) and parsed.get("kind") == "header":
                    fields = parsed.get("fields") or {}
                    if isinstance(fields, dict) and fields.get("run_id"):
                        return str(fields["run_id"])
                break
    except OSError:
        return None
    return os.path.splitext(os.path.basename(abspath))[0]


def header_flag(readings, name):
    raw = readings["header"].get(name)
    if raw is None:
        return None
    text = str(raw).strip().lower()
    if text in ("yes", "true", "1", "on"):
        return True
    if text in ("no", "false", "0", "off"):
        return False
    return None


def header_int(readings, name):
    value = _as_int(readings["header"].get(name))
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _tier_of_name(stem):
    parts = stem.split("-")
    if len(parts) >= 3 and parts[-1].startswith("j") and parts[-1][1:].isdigit():
        return "-".join(parts[1:-1])
    return None


def identify(readings):
    header = readings["header"]
    run = readings["runs"][0] if readings["runs"] else {}
    stem = os.path.splitext(os.path.basename(readings["path"]))[0]
    notes = []
    if not header.get("exe"):
        notes.append("the header carries no exe cell")
    return {
        "path": readings["path"],
        "run_id": header.get("run_id") or stem,
        "tier": header.get("tier") or run.get("tier") or _tier_of_name(stem) or "(unknown)",
        "utc": header.get("utc"),
        "exe": header.get("exe"),
        "tree": header.get("checkout"),
        "exe_sha256": header.get("exe_sha256"),
        "exe_mtime": header.get("exe_mtime"),
        "cpu_count": header_int(readings, "cpu_count"),
        "commit": header.get("head"),
        "branch": header.get("branch"),
        "dirty": header_flag(readings, "dirty"),
        "notes": notes,
    }


def identity_line(ident):
    tree = ident.get("tree") or "(tree unknown)"
    commit = ident.get("commit") or "(commit unknown)"
    exe = ident.get("exe") or "(no exe cell)"
    dirty = {True: "yes", False: "no", None: "unknown"}[ident.get("dirty")]
    line = "#%s %s %s@%s %s (dirty=%s, branch=%s" % (ident.get("run_id"), ident.get("tier"),
                                                       tree, commit, exe, dirty,
                                                       ident.get("branch") or "unknown")
    if ident.get("exe_sha256"):
        line += ", exe-sha256=%s" % ident["exe_sha256"]
    if ident.get("cpu_count"):
        line += ", cpus=%d" % ident["cpu_count"]
    line += ")"
    if ident.get("notes"):
        line += " [%s]" % _clip("; ".join(ident["notes"]), 200)
    return line


def run_counts(readings):
    if not readings["runs"]:
        return None
    row = readings["runs"][-1]
    counts = dict((word, row.get(word)) for word in COUNT_WORDS)
    counts["cases"] = row.get("cases")
    return counts


def count_cases(readings, module=None):
    counts = dict((word, 0) for word in COUNT_WORDS)
    counts["unrecognised"] = 0
    for row in readings["cases"]:
        if module is not None and row.get("module") != module:
            continue
        word = STATUS_COUNT_WORD.get(row.get("status"))
        if word is None:
            counts["unrecognised"] += 1
        else:
            counts[word] += 1
    counts["rows"] = sum(counts[word] for word in COUNT_WORDS) + counts["unrecognised"]
    return counts


def account_mismatches(readings):
    counts = run_counts(readings)
    if counts is None:
        return []
    rows = count_cases(readings)
    out = []
    for word in COUNT_WORDS:
        recorded = counts.get(word)
        if recorded is None:
            continue
        if recorded != rows[word]:
            out.append("the run record counts %s=%s while the case records carry %d"
                       % (word, recorded, rows[word]))
    if counts.get("cases") is not None and counts["cases"] != rows["rows"]:
        out.append("the run record counts cases=%s while the case records account for %d"
                   % (counts["cases"], rows["rows"]))
    if rows["unrecognised"]:
        out.append("%d case record(s) carry a status this reader does not know"
                   % rows["unrecognised"])
    return out


def module_count_mismatches(readings):
    out = []
    for record in readings["modules"]:
        recorded = [(word, record.get(word)) for word in COUNT_WORDS if record.get(word) is not None]
        if not recorded:
            continue
        name = record.get("module")
        counts = count_cases(readings, module=name)
        for word, number in recorded:
            if number != counts[word]:
                out.append("the module record of %s counts %s=%s while its case records carry %d"
                           % (name, word, number, counts[word]))
    return out


def not_passing(counts):
    if counts is None:
        return []
    return [(word, counts.get(word) or 0) for word in NOT_PASSING_WORDS if counts.get(word)]


def verdict_cell(readings):
    raw = readings["header"].get("verdict")
    return raw, (raw if raw in VERDICT_WORDS else None)


def is_green(readings):
    counts = run_counts(readings)
    if counts is None or readings["truncated"]:
        return False
    if verdict_cell(readings)[1] in ("product-red", "no-verdict"):
        return False
    return not not_passing(counts)


def verdict(readings):
    ident = identify(readings)
    counts = run_counts(readings)
    notes = []
    if counts is None:
        notes.append("no run record: this reading carries no counts, so it cannot be called green")
    elif readings["truncated"]:
        notes.append("the file looks truncated (%s): this reading cannot be called green"
                     % _clip("; ".join(readings["problems"][:2]) or "no end record", 160))
    elif not_passing(counts):
        notes.append("not green: " + ", ".join("%s=%s" % (word, number)
                                                  for word, number in not_passing(counts)))
    missing = [cell for cell in ("head", "dirty") if cell not in readings["header"]]
    if missing:
        notes.append("the commit and the dirty flag are not recorded in this file (%s missing)"
                     % " / ".join(missing))
    for item in account_mismatches(readings):
        notes.append("the two accounts in this file disagree: " + item)
    for item in module_count_mismatches(readings):
        notes.append("a module record and its case records disagree: " + item)
    raw, word = verdict_cell(readings)
    green = is_green(readings)
    if word == "no-verdict":
        notes.append("the header's verdict cell says no-verdict: nothing was judged, so this reading"
                     " is not green")
    elif word == "product-red" and not not_passing(counts or {}):
        notes.append("the header's verdict cell says product-red while the counts carry no failure,"
                     " error or undetermined case")
    elif word == "green" and not_passing(counts or {}):
        notes.append("the header's verdict cell says green while the counts carry %s"
                     % ", ".join("%s=%s" % (name, number) for name, number in not_passing(counts or {})))
    elif raw is not None and word is None:
        notes.append("the header's verdict cell says %r, which is not one of green / product-red /"
                     " no-verdict" % (raw,))
    return {"verb": "verdict", "identity": ident, "counts": counts, "green": green,
            "rc": 0 if green else 1, "problems": readings["problems"], "notes": notes,
            "header_verdict": raw, "header_verdict_word": word}


def verdict_cell_note(verdict_pair):
    if not verdict_pair or verdict_pair[0] is None:
        return ""
    raw, word = verdict_pair
    if word is None:
        return "[header verdict=%s: not a known word]" % raw
    return "[header verdict=%s: %s]" % (word, VERDICT_MEANING[word])


def counts_line(counts, green, verdict_pair=None):
    if counts is None:
        return "counts: (none) => no run record: not green"
    body = " ".join("%s=%s" % (word, counts.get(word)) for word in COUNT_WORDS)
    line = "counts: cases=%s %s => %s" % (counts.get("cases"), body, "green" if green else "not green")
    note = verdict_cell_note(verdict_pair)
    return line + (" " + note if note else "")


def verdict_lines(readings, notes_limit=None):
    report = verdict(readings)
    lines = [identity_line(report["identity"]),
             counts_line(report["counts"], report["green"],
                         (report["header_verdict"], report["header_verdict_word"]))]
    notes = list(report["notes"])
    if notes_limit is not None and len(notes) > max(0, int(notes_limit)):
        kept = max(0, int(notes_limit))
        lines.extend("note: %s" % note for note in notes[:kept])
        lines.append("note: ... %d more note(s)" % (len(notes) - kept))
    else:
        lines.extend("note: %s" % note for note in notes)
    return lines


def _bounded(items, limit):
    return list(items) if limit is None else list(items)[:limit]


def _limit_of(args):
    if getattr(args, "all", False):
        return None
    given = getattr(args, "limit", None)
    return max(1, int(given)) if given is not None else DEFAULT_LIMIT


def _counts_text(counts):
    if counts is None:
        return "(no run record)"
    return " ".join("%s=%s" % (word, counts.get(word)) for word in COUNT_WORDS)


def make_verdict(paths, args):
    limit = _limit_of(args)
    shown = _bounded(paths, limit)
    lines = []
    rows = []
    rc = 0
    for index, path in enumerate(shown):
        reading = load_run(path)
        report = verdict(reading)
        if index:
            lines.append("")
        lines.append(identity_line(report["identity"]))
        lines.append(counts_line(report["counts"], report["green"],
                                 (report["header_verdict"], report["header_verdict_word"])))
        for note in report["notes"]:
            lines.append("note: %s" % note)
        rows.append({"identity": report["identity"], "counts": report["counts"],
                     "green": report["green"], "truncated": reading["truncated"]})
        rc = max(rc, report["rc"])
    if len(paths) > len(shown):
        lines.append("... %d more reading(s) (use --all or --limit N)" % (len(paths) - len(shown)))
    return {"verb": "verdict", "identity": rows[0]["identity"] if rows else None,
            "counts": rows[0]["counts"] if rows else None,
            "green": rows[0]["green"] if rows else False,
            "rc": rc, "lines": lines, "rows": rows, "problems": []}


def make_failures(paths, args):
    reading = load_run(paths[0])
    counts = run_counts(reading)
    green = is_green(reading)
    ident = identify(reading)
    limit = _limit_of(args)
    rows = reading["cases"]
    reds = [row for row in rows if row.get("status") in RED_STATUSES]
    undetermined = [row for row in rows if row.get("status") == "unknown"]
    shown = _bounded(reds, limit)
    lines = [identity_line(ident), counts_line(counts, green, verdict_cell(reading))]
    if not reds:
        lines.append("failures: none (no case record carries status=fail or status=error)")
    for row in shown:
        lines.append("[%s] %s %s (elapsed=%s)" % (str(row.get("status")).upper(),
                                                 row.get("module"), row.get("case"),
                                                 seconds_text(row.get("elapsed"))))
        lines.append("    reason: %s" % (row.get("reason") or "(the record carries no reason)"))
    if len(reds) > len(shown):
        lines.append("... %d more failure(s) (use --all or --limit N)" % (len(reds) - len(shown)))
    if undetermined:
        lines.append("this reading also carries %d undetermined case(s) (status=unknown): they are"
                     " not green either" % len(undetermined))
    if reading["truncated"]:
        lines.append("note: the file looks truncated, so a failure could sit past the cut")
    for item in account_mismatches(reading):
        lines.append("account: %s" % item)
    return {"verb": "failures", "identity": ident, "rc": 0 if green else 1, "lines": lines,
            "rows": shown, "problems": reading["problems"]}


def _case_map(readings):
    return dict((row.get("case"), row) for row in readings["cases"])


def diff_readings(a, b):
    left = _case_map(a)
    right = _case_map(b)
    only_a = [key for key in sorted(left, key=str) if key not in right]
    only_b = [key for key in sorted(right, key=str) if key not in left]
    changed = []
    for key in sorted(set(left) & set(right), key=str):
        status_a = left[key].get("status")
        status_b = right[key].get("status")
        if status_a != status_b:
            changed.append((key, status_a, status_b))
    same = len(set(left) & set(right)) - len(changed)
    return {"only_in_a": only_a, "only_in_b": only_b, "changed": changed,
            "same_cases": same, "equivalent": not only_a and not only_b and not changed,
            "counts_a": run_counts(a), "counts_b": run_counts(b)}


def make_compare(paths, args):
    a = load_run(paths[0])
    b = load_run(paths[1])
    diff = diff_readings(a, b)
    limit = _limit_of(args)
    lines = [identity_line(identify(a)), identity_line(identify(b)),
             "counts: a[%s] -> b[%s]" % (_counts_text(diff["counts_a"]), _counts_text(diff["counts_b"])),
             "value: %s (%d case(s) same status; %d only in a; %d only in b; %d changed status)"
             % ("equivalent" if diff["equivalent"] else "different", diff["same_cases"],
                len(diff["only_in_a"]), len(diff["only_in_b"]), len(diff["changed"]))]
    for key in _bounded(diff["only_in_a"], limit):
        lines.append("only in a: %s" % key)
    if limit is not None and len(diff["only_in_a"]) > limit:
        lines.append("... %d more case(s) only in a (use --all or --limit N)"
                     % (len(diff["only_in_a"]) - limit))
    for key in _bounded(diff["only_in_b"], limit):
        lines.append("only in b: %s" % key)
    if limit is not None and len(diff["only_in_b"]) > limit:
        lines.append("... %d more case(s) only in b (use --all or --limit N)"
                     % (len(diff["only_in_b"]) - limit))
    for key, status_a, status_b in _bounded(diff["changed"], limit):
        lines.append("changed: %s : %s -> %s" % (key, status_a, status_b))
    if limit is not None and len(diff["changed"]) > limit:
        lines.append("... %d more changed case(s) (use --all or --limit N)"
                     % (len(diff["changed"]) - limit))
    return {"verb": "compare", "identity": identify(a),
            "rc": 0 if diff["equivalent"] else 1, "lines": lines,
            "equivalent": diff["equivalent"], "same_cases": diff["same_cases"],
            "only_in_a": diff["only_in_a"], "only_in_b": diff["only_in_b"],
            "changed": diff["changed"], "problems": list(a["problems"]) + list(b["problems"])}


def add_common(parser):
    parser.add_argument("--limit", type=int, default=None,
                        help="how many items a verb prints (default: %d)" % DEFAULT_LIMIT)
    parser.add_argument("--all", action="store_true", default=False,
                        help="print every item, not just --limit")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="test_readings.py",
        description="read-only reader for this repository's JSONL test result files",
        epilog="exit codes: 0 = green / equivalent, 1 = not green / different, 2 = usage error")
    subparsers = parser.add_subparsers(dest="verb", metavar="VERB")
    for name, helptext in (("verdict", "identity, counts and exit code of each reading"),
                           ("failures", "the fail / error cases and their reasons")):
        sub = subparsers.add_parser(name, help=helptext)
        sub.add_argument("paths", nargs="+", metavar="PATH")
        add_common(sub)
    compare = subparsers.add_parser("compare", help="case names and statuses between two readings")
    compare.add_argument("paths", nargs=2, metavar="PATH")
    add_common(compare)
    return parser


VERBS = {"verdict": make_verdict, "failures": make_failures, "compare": make_compare}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.verb is None:
        parser.print_help(sys.stderr)
        return 2
    try:
        report = VERBS[args.verb](args.paths, args)
    except ReadingsError as exc:
        sys.stderr.write("[USAGE] %s\n" % exc)
        return 2
    except OSError as exc:
        sys.stderr.write("[USAGE] %s\n" % exc)
        return 2
    for line in report["lines"]:
        print(line)
    return int(report["rc"])


if __name__ == "__main__":
    sys.exit(main())
