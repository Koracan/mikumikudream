#!/usr/bin/env python3
import argparse
import json
import os
import sys

import record

EXIT_OK = 0
EXIT_USAGE = 2

STAT_NAMES = ("min", "median_of_round_medians", "p50", "p95")
DEFAULT_STAT = "min"
DEFAULT_UNIT = "us"
OUTPUT_FORMATS = ("text", "markdown", "json")

SURFACES = ("cli", "gui")
NOTE_KEYS = ("cpu", "cpu-gui", "cpu-model", "power-policy")
HEADER_PREMISES = ("cpu-model", "power-policy")


class ToolError(Exception):
    pass


def fail(message):
    print("error: " + message, file=sys.stderr)
    return EXIT_USAGE


def shown(value):
    if value is None or value == "":
        return "-"
    return str(value)


def number(value):
    if value is None:
        return "-"
    return "%.2f" % value


def rounded(value):
    return None if value is None else round(value, 2)


def ratio_of(value, base):
    if value is None or base is None or base == 0:
        return None
    return value / base


def ratio_text(value, base):
    ratio = ratio_of(value, base)
    return "-" if ratio is None else "x%.2f" % ratio


def side(target_upper, value):
    if target_upper is None or value is None:
        return "-"
    return "over" if value > target_upper else "under"


def median(values):
    # Even counts average the two middle samples, the same definition statistics.median uses.
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        return None
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def nearest_rank_p95(values):
    # Nearest rank picks one sample at rank (95n + 99) // 100; nothing is interpolated.
    ordered = sorted(values)
    rank = max((95 * len(ordered) + 99) // 100, 1)
    return ordered[rank - 1]


def stat_value(name, values, round_medians):
    if not values:
        return None
    if name == "min":
        return min(values)
    if name == "p50":
        return median(values)
    if name == "median_of_round_medians":
        return median(round_medians)
    return nearest_rank_p95(values)


class Arm:
    def __init__(self, doc, item, arm):
        self.item = item
        self.arm = arm
        rounds = doc.rounds.get((item, arm)) or []
        self.values = [value for _index, values in rounds for value in values]
        self.round_medians = [median(values) for _index, values in rounds if values]
        declared = doc.arms.get((item, arm)) or {}
        self.unit = declared.get("unit") or DEFAULT_UNIT
        self.target_upper = declared.get("target_upper")
        self.n = len(self.values)

    def stat(self, name):
        return stat_value(name, self.values, self.round_medians)


def arm_keys(doc):
    keys = list(doc.arms)
    seen = set(keys)
    for key in doc.rounds:
        if key not in seen:
            keys.append(key)
            seen.add(key)
    return keys


def selected_keys(doc, options):
    return [key for key in arm_keys(doc)
            if (options.item is None or key[0] == options.item)
            and (options.arm is None or key[1] == options.arm)]


def selected_arms(doc, options):
    return [Arm(doc, item, arm) for item, arm in selected_keys(doc, options)]


def text_table(headers, rows, numeric):
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def line(cells):
        padded = [cell.rjust(widths[index]) if index in numeric else cell.ljust(widths[index])
                  for index, cell in enumerate(cells)]
        return "  ".join(padded).rstrip()

    return [line(headers)] + [line(row) for row in rows]


def markdown_table(headers, rows, numeric):
    def line(cells):
        return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"

    separator = ["---:" if index in numeric else "---" for index in range(len(headers))]
    return [line(headers), line(separator)] + [line(row) for row in rows]


def render_table(headers, rows, numeric, output_format):
    if output_format == "markdown":
        return markdown_table(headers, rows, numeric)
    return text_table(headers, rows, numeric)


def params_text(params):
    if not params:
        return "-"
    if isinstance(params, dict):
        return " ".join("%s=%s" % (key, params[key]) for key in params)
    return json.dumps(params, ensure_ascii=False)


def short_sha(binary):
    return shown((binary or {}).get("sha256"))[:12]


def pin_value(doc, key):
    value = (doc.run or {}).get(key.replace("-", "_"))
    if value is None or value == "":
        value = doc.premises.get(key)
    return value


def file_payload(doc):
    return {"path": doc.path,
            "run": doc.run or {},
            "premises": dict(doc.premises),
            "binaries": {surface: dict(binary) for surface, binary in doc.binaries.items()}}


def show_header(doc, options):
    run = doc.run or {}
    lines = ["file: " + doc.path,
             "label: " + shown(run.get("label")),
             "item: " + shown(run.get("item")),
             "params: " + params_text(run.get("params")),
             "cpu: " + shown(run.get("cpu")),
             "cpu-gui: " + shown(run.get("cpu_gui"))]
    for surface in SURFACES:
        lines.append("binary %s: %s" % (surface, short_sha(doc.binaries.get(surface))))
    for key in HEADER_PREMISES:
        lines.append("premise %s: %s" % (key, shown(doc.premises.get(key))))
    lines.append("stat: %s (the side column compares that statistic with target_upper)"
                 % options.stat)
    return lines


def show_output(docs, options):
    doc = docs[0]
    entries = []
    for arm in selected_arms(doc, options):
        stats = {name: arm.stat(name) for name in STAT_NAMES}
        entries.append({"item": arm.item, "arm": arm.arm, "n": arm.n, "unit": arm.unit,
                        "stats": stats, "target_upper": arm.target_upper,
                        "side": side(arm.target_upper, stats[options.stat])})
    headers = ["item", "arm", "n", "unit", "min", "p50", "MoM", "p95", "target_upper", "side"]
    numeric = {2, 4, 5, 6, 7, 8}
    rows = [[entry["item"], entry["arm"], str(entry["n"]), entry["unit"],
             number(entry["stats"]["min"]), number(entry["stats"]["p50"]),
             number(entry["stats"]["median_of_round_medians"]),
             number(entry["stats"]["p95"]), number(entry["target_upper"]), entry["side"]]
            for entry in entries]
    payload = {"kind": "show", "stat": options.stat, "files": [file_payload(doc)],
               "rows": [{"item": entry["item"], "arm": entry["arm"], "n": entry["n"],
                         "unit": entry["unit"],
                         "stats": {name: rounded(entry["stats"][name]) for name in STAT_NAMES},
                         "target_upper": entry["target_upper"], "side": entry["side"]}
                        for entry in entries],
               "notes": []}
    return show_header(doc, options), (headers, rows, numeric), [], payload


def compare_entries(docs, options):
    base_arms = {(arm.item, arm.arm): arm for arm in selected_arms(docs[0], options)}
    candidate_arms = [{(arm.item, arm.arm): arm for arm in selected_arms(doc, options)}
                      for doc in docs[1:]]
    keys = list(base_arms)
    for arms in candidate_arms:
        for key in arms:
            if key not in base_arms and key not in keys:
                keys.append(key)
    entries = []
    for key in keys:
        base = base_arms.get(key)
        base_value = None if base is None else base.stat(options.stat)
        readings = []
        for arms in candidate_arms:
            candidate = arms.get(key)
            value = None if candidate is None else candidate.stat(options.stat)
            readings.append({"value": value, "ratio": ratio_of(value, base_value)})
        entries.append({"item": key[0], "arm": key[1], "base": base_value,
                        "candidates": readings})
    return entries


def compare_output(docs, options):
    names = column_names(docs)
    entries = compare_entries(docs, options)
    headers = ["item", "arm", "base " + options.stat]
    numeric = {2}
    for index, name in enumerate(names[1:]):
        headers += ["%s %s" % (name, options.stat), "%s x base" % name]
        numeric |= {3 + 2 * index, 4 + 2 * index}
    rows = []
    for entry in entries:
        cells = [entry["item"], entry["arm"], number(entry["base"])]
        for reading in entry["candidates"]:
            cells += [number(reading["value"]),
                      ratio_text(reading["value"], entry["base"])]
        rows.append(cells)
    preamble = ["base: %s (%s)" % (names[0], docs[0].path)]
    preamble += ["candidate: %s (%s)" % (name, doc.path)
                 for name, doc in zip(names[1:], docs[1:])]
    preamble.append("ratio: candidate / base; below x1.00 the candidate is faster")
    payload = {"kind": "compare", "stat": options.stat,
               "files": [file_payload(doc) for doc in docs],
               "rows": [{"item": entry["item"], "arm": entry["arm"],
                         "base": rounded(entry["base"]),
                         "candidates": [{"file": names[index + 1],
                                         "value": rounded(reading["value"]),
                                         "ratio": None if reading["ratio"] is None
                                         else round(reading["ratio"], 2)}
                                        for index, reading in enumerate(entry["candidates"])]}
                        for entry in entries],
               "notes": notes_for(list(zip(names, docs)))}
    return preamble, (headers, rows, numeric), payload["notes"], payload


def matrix_output(docs, options):
    names = column_names(docs)
    per_doc = [{(arm.item, arm.arm): arm for arm in selected_arms(doc, options)}
               for doc in docs]
    keys = []
    seen = set()
    for arms in per_doc:
        for key in arms:
            if key not in seen:
                keys.append(key)
                seen.add(key)
    entries = []
    for key in keys:
        unit = DEFAULT_UNIT
        cells = []
        for arms in per_doc:
            arm = arms.get(key)
            if arm is not None:
                unit = arm.unit
            cells.append({"value": None if arm is None else arm.stat(options.stat)})
        entries.append({"item": key[0], "arm": key[1], "unit": unit, "cells": cells})
    headers = ["item", "arm", "unit"] + names
    numeric = {3 + index for index in range(len(names))}
    rows = [[entry["item"], entry["arm"], entry["unit"]]
            + [number(cell["value"]) for cell in entry["cells"]]
            for entry in entries]
    preamble = ["stat: " + options.stat,
                "missing cell: - means that file has no reading for that (item, arm)"]
    payload = {"kind": "matrix", "stat": options.stat,
               "files": [file_payload(doc) for doc in docs],
               "rows": [{"item": entry["item"], "arm": entry["arm"], "unit": entry["unit"],
                         "cells": [{"file": names[index], "value": rounded(cell["value"])}
                                   for index, cell in enumerate(entry["cells"])]}
                        for entry in entries],
               "notes": notes_for(list(zip(names, docs)))}
    return preamble, (headers, rows, numeric), payload["notes"], payload


def short_stamp(doc):
    utc = shown((doc.run or {}).get("utc"))
    return utc.split("T", 1)[1] if "T" in utc else utc


def column_names(docs):
    #   Two runs of the same item carry the same label, so a colliding column is stamped with the run's own time:
    #   a table whose headers are file paths is one nobody reads.
    labels = [shown((doc.run or {}).get("label")) for doc in docs]
    labels = [os.path.basename(doc.path) if label == "-" else label
              for label, doc in zip(labels, docs)]
    names = []
    for label, doc in zip(labels, docs):
        name = label
        if labels.count(label) > 1:
            name = "%s@%s" % (label, short_stamp(doc))
        if name in names:
            name = "%s (%s)" % (name, doc.path)
        names.append(name)
    return names


def difference_note(label, named_docs, texts):
    if len(set(texts)) < 2:
        return None
    return "note: %s differs: %s" % (label, ", ".join(
        "%s=%s" % (name, text) for (name, _doc), text in zip(named_docs, texts)))


def notes_for(named_docs):
    notes = [difference_note(key, named_docs,
                             [shown(pin_value(doc, key)) for _name, doc in named_docs])
             for key in NOTE_KEYS]
    notes += [difference_note("binary %s sha256" % surface, named_docs,
                              [shown((doc.binaries.get(surface) or {}).get("sha256"))
                               for _name, doc in named_docs])
              for surface in SURFACES]
    notes.append(difference_note("run.params", named_docs,
                                 [params_text((doc.run or {}).get("params"))
                                  for _name, doc in named_docs]))
    return [note for note in notes if note]


def load_docs(paths):
    docs = []
    for path in paths:
        try:
            doc = record.read(path)
        except Exception as error:
            raise ToolError("%s: cannot be read (%s)" % (path, error))
        if not isinstance(doc.run, dict) or not doc.run:
            raise ToolError("%s: no run record" % path)
        if doc.run.get("format") != record.FORMAT:
            raise ToolError("%s: format %s is not %s"
                            % (path, shown(doc.run.get("format")), record.FORMAT))
        docs.append(doc)
    return docs


def check_shared(docs, options):
    if len(docs) < 2:
        return
    base = set(selected_keys(docs[0], options))
    for doc in docs[1:]:
        if base & set(selected_keys(doc, options)):
            return
    raise ToolError("no (item, arm) is shared by two of these files")


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--stat", choices=STAT_NAMES, default=DEFAULT_STAT,
                        help="statistic recomputed from the raw samples; compare and matrix use"
                             " it, and target_upper is compared with it (default %(default)s)")
    common.add_argument("--format", dest="output_format", choices=OUTPUT_FORMATS,
                        default="text", help="output format (default %(default)s)")
    common.add_argument("--item", default=None, help="only the rows of this item")
    common.add_argument("--arm", default=None, help="only the rows of this arm")

    parser = argparse.ArgumentParser(
        prog="analyze.py",
        description="Recompute bench statistics from run files. Nothing is read from a file but "
                    "raw samples. Exit 0 when something was printed, 2 when a file cannot be "
                    "read, its format is unknown, or two files share no (item, arm).",
        epilog="statistics: min, p50 and p95 over every sample of an arm; "
               "median_of_round_medians over the medians of its rounds")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    show = subparsers.add_parser("show", parents=[common],
                                 help="one file: its header and one line per (item, arm)")
    show.add_argument("paths", nargs=1, metavar="FILE")
    compare = subparsers.add_parser("compare", parents=[common],
                                    help="a base file and one or more candidates: min and ratio")
    compare.add_argument("paths", nargs="+", metavar="FILE")
    matrix = subparsers.add_parser("matrix", parents=[common],
                                   help="one or more files: one column per file")
    matrix.add_argument("paths", nargs="+", metavar="FILE")
    return parser


def emit(preamble, table, notes, payload, output_format):
    if output_format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    prefix = "- " if output_format == "markdown" else ""
    lines = [prefix + line for line in preamble]
    if lines:
        lines.append("")
    headers, rows, numeric = table
    lines += render_table(headers, rows, numeric, output_format)
    if notes:
        lines.append("")
        lines += [prefix + note for note in notes]
    for line in lines:
        print(line)


def main(argv):
    options = build_parser().parse_args(argv)
    try:
        if options.command == "compare" and len(options.paths) < 2:
            raise ToolError("compare takes a base file and at least one candidate")
        docs = load_docs(options.paths)
        check_shared(docs, options)
        if options.command == "show":
            report = show_output(docs, options)
        elif options.command == "compare":
            report = compare_output(docs, options)
        else:
            report = matrix_output(docs, options)
    except ToolError as error:
        return fail(str(error))
    emit(*report, options.output_format)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
