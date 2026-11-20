#!/usr/bin/env python3
"""The one implementation of the bench JSONL: write it, read it back, render its human twin."""
import json
import os

FORMAT = 1

KINDS = ("run", "premise", "binary", "item", "arm", "round", "reading")

REQUIRED = {
    "run": ("format", "utc", "label", "argv", "item", "params", "cpu", "cpu_gui"),
    "premise": ("key", "value"),
    "binary": ("surface", "path", "sha256", "bytes"),
    "item": ("item", "surface", "module", "command", "pid", "start_ms", "end_ms",
             "status", "exit_code", "stderr_tail"),
    "arm": ("item", "arm", "unit", "note", "target_upper"),
    "round": ("item", "arm", "round", "calls", "values"),
    "reading": ("item", "key", "value"),
}

STATUSES = ("measured", "crashed", "timeout")


class RecordError(ValueError):
    pass


def _show(value):
    if value is None:
        return "-"
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def text_line(record):
    kind = record.get("kind")
    if kind == "run":
        return ("[RUN] utc=%s label=%s item=%s cpu=%s cpu-gui=%s params=%s argv=%s"
                % (record.get("utc"), record.get("label"), record.get("item"),
                   record.get("cpu"), record.get("cpu_gui"),
                   _show(record.get("params")), _show(record.get("argv"))))
    if kind == "premise":
        return "[PREMISE] key=%s value=%s" % (record.get("key"), record.get("value"))
    if kind == "binary":
        return ("[BINARY] surface=%s path=%s sha256=%s bytes=%s"
                % (record.get("surface"), record.get("path"), record.get("sha256"),
                   record.get("bytes")))
    if kind == "item":
        return ("[ITEM] item=%s surface=%s module=%s status=%s exit_code=%s pid=%s"
                " start_ms=%s end_ms=%s command=%s stderr_tail=%s"
                % (record.get("item"), record.get("surface"), record.get("module"),
                   record.get("status"), record.get("exit_code"), record.get("pid"),
                   record.get("start_ms"), record.get("end_ms"), record.get("command"),
                   record.get("stderr_tail")))
    if kind == "arm":
        return ("[ARM] item=%s arm=%s unit=%s target_upper=%s note=%s"
                % (record.get("item"), record.get("arm"), record.get("unit"),
                   _show(record.get("target_upper")), record.get("note")))
    if kind == "round":
        return ("[ROUND] item=%s arm=%s round=%s calls=%s values=%s"
                % (record.get("item"), record.get("arm"), record.get("round"),
                   record.get("calls"), _show(record.get("values"))))
    if kind == "reading":
        return ("[READING] item=%s key=%s value=%s"
                % (record.get("item"), record.get("key"), _show(record.get("value"))))
    return "[%s] %s" % (kind, _show(record))


class Writer:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.text_path = os.path.splitext(self.path)[0] + ".txt"
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._jsonl = open(self.path, "w", encoding="utf-8", newline="\n")
        self._text = open(self.text_path, "w", encoding="utf-8", newline="\n")

    def write(self, record):
        kind = record.get("kind")
        if kind not in KINDS:
            raise RecordError("cannot write a record of kind %r" % (kind,))
        if kind == "run" and record.get("format") != FORMAT:
            raise RecordError("a run record carries format %r, not %d"
                              % (record.get("format"), FORMAT))
        self._jsonl.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._jsonl.flush()
        self._text.write(text_line(record) + "\n")
        self._text.flush()
        return record

    def close(self):
        self._jsonl.close()
        self._text.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


class Doc:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.run = {}
        self.premises = {}
        self.binaries = {}
        self.items = []
        self.arms = {}
        self.rounds = {}
        self.readings = {}
        self.records = []
        self.problems = []
        self.format = None

    @property
    def runs(self):
        return (self.run,) if self.run else ()

    def premise(self, key, default="-"):
        return self.premises.get(key, default)

    def binary(self, surface):
        return self.binaries.get(surface)

    def item(self, name=None):
        for row in self.items:
            if name is None or row.get("item") == name:
                return row
        return None

    def arms_for(self, item=None):
        return [row for row in self.arms.values()
                if item is None or row.get("item") == item]

    def rounds_for(self, arm, item=None):
        pairs = []
        for (row_item, row_arm), rows in self.rounds.items():
            if row_arm == arm and (item is None or row_item == item):
                pairs.extend(rows)
        return sorted(pairs, key=lambda pair: pair[0])

    def readings_for(self, item=None):
        return {key: value for (row_item, key), value in self.readings.items()
                if item is None or row_item == item}


def _record_problems(record):
    kind = record.get("kind")
    problems = []
    for key in REQUIRED[kind]:
        if key not in record:
            problems.append("%s record has no %r" % (kind, key))
    if kind == "item" and record.get("status") not in STATUSES:
        problems.append("item record status %r is not one of %s"
                        % (record.get("status"), ", ".join(STATUSES)))
    if kind == "round" and not isinstance(record.get("values"), list):
        problems.append("round record values is not a list")
    return problems


def read(path):
    doc = Doc(path)
    with open(path, "r", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise RecordError("%s:%d: not JSON (%s)" % (path, number, exc))
        if not isinstance(row, dict):
            raise RecordError("%s:%d: the line is not a JSON object" % (path, number))
        kind = row.get("kind")
        if kind not in KINDS:
            raise RecordError("%s:%d: kind %r is not one of %s"
                              % (path, number, kind, ", ".join(KINDS)))
        if kind == "run" and row.get("format") != FORMAT:
            raise RecordError("%s:%d: format %r is not %d"
                              % (path, number, row.get("format"), FORMAT))
        doc.problems.extend("%s:%d: %s" % (path, number, text)
                            for text in _record_problems(row))
        doc.records.append(row)
        if kind == "run":
            doc.run = row
        elif kind == "premise":
            key = row["key"]
            if key in doc.premises:
                doc.problems.append("%s:%d: premise %r appears more than once"
                                    % (path, number, key))
            doc.premises[key] = row["value"]
        elif kind == "binary":
            surface = row["surface"]
            if surface in doc.binaries:
                doc.problems.append("%s:%d: binary surface %r appears more than once"
                                    % (path, number, surface))
            doc.binaries[surface] = row
        elif kind == "item":
            row["elapsed"] = (row.get("end_ms", 0) - row.get("start_ms", 0)) / 1000.0
            doc.items.append(row)
        elif kind == "arm":
            doc.arms[(row["item"], row["arm"])] = row
        elif kind == "round":
            doc.rounds.setdefault((row["item"], row["arm"]), []).append(
                (row["round"], row["values"]))
        elif kind == "reading":
            doc.readings[(row["item"], row["key"])] = row["value"]
    if doc.run.get("format") != FORMAT:
        raise RecordError("%s: format %r is not %d"
                          % (path, doc.run.get("format"), FORMAT))
    doc.format = doc.run.get("format")
    for rows in doc.rounds.values():
        rows.sort(key=lambda pair: pair[0])
    return doc


def to_text(doc):
    return "".join(text_line(record) + "\n" for record in doc.records)
