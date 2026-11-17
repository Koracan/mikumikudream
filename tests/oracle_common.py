#!/usr/bin/env python3
"""采集器写出的 provenance 的读侧门槛：它是什么形状、它的输入记账够不够。

只认 /1 与 /2 两种 schema；/1 是历史形状，读成 UNKNOWN，不用 null 冒充。
"""
import json

_KINDS = ("model", "motion", "models", "motions")

PROVENANCE_SCHEMA_V1 = "mmdm.oracle.provenance/1"
PROVENANCE_SCHEMA_V2 = "mmdm.oracle.provenance/2"
PROVENANCE_SCHEMAS = (PROVENANCE_SCHEMA_V1, PROVENANCE_SCHEMA_V2)
SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")


class _UnknownSwitch(object):
    __slots__ = ()

    def __repr__(self):
        return "UNKNOWN"

    def __bool__(self):
        return False


UNKNOWN = _UnknownSwitch()


def provenance_schema(provenance):
    return provenance.get("schema") if isinstance(provenance, dict) else None


def provenance_switches(provenance):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return dict.fromkeys(SWITCH_KEYS, UNKNOWN)
    raw = provenance.get("switches")
    if not isinstance(raw, dict):
        return dict.fromkeys(SWITCH_KEYS, UNKNOWN)
    return {key: raw.get(key, UNKNOWN) for key in SWITCH_KEYS}


def provenance_vertex_stream(provenance):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return provenance.get("vertex_stream")


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def provenance_pins(provenance):
    records = []
    for kind in _KINDS:
        value = provenance.get(kind)
        if value is None:
            continue
        if isinstance(value, dict):
            entries = [value] if "path" in value else [item for _, item in sorted(value.items())]
        elif isinstance(value, list):
            entries = value
        else:
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            records.append((kind, entry.get("path"), entry.get("sha256")))
    return records


def check_provenance_schema(provenance, source="<in-memory>"):
    schema = provenance_schema(provenance)
    if schema == PROVENANCE_SCHEMA_V2:
        problems = []
        if not isinstance(provenance.get("switches"), dict):
            problems.append("%s has the /2 shape but **no** switches block: the switch values cannot be recorded, "
                            "the collection run did not follow the discipline" % source)
        if provenance.get("vertices") is not None and provenance.get("vertex_stream") is None:
            problems.append("%s collected vertices but has no vertex_stream block: the phase / first-frame facts "
                            "of the vertex stream were not recorded" % source)
        return problems
    if schema == PROVENANCE_SCHEMA_V1:
        return []
    return ["%s has an unrecognised schema=%r (the read side only knows %s)"
            % (source, schema, " and ".join(PROVENANCE_SCHEMAS))]


def check_provenance_inputs(provenance, source="<in-memory>"):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return []
    problems = []
    reset = provenance.get("physics_reset")
    if not isinstance(reset, bool):
        problems.append("%s has physics_reset = %r which is not a boolean (the rendering path of  "
                        "requires \"reset physics -> play to StartFrame -> export\"; if it was never done, "
                        "record false, **never pass null off as it**)"
                        % (source, reset))
    sha = provenance.get("collector_sha256")
    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
        problems.append("%s has collector_sha256 = %r which is not 64 hex digits (the collector has to hash "
                        "itself, it must not copy the value out of the configuration)" % (source, sha))
    path = provenance.get("collector_path")
    if not isinstance(path, str) or not path.strip():
        problems.append("%s has collector_path = %r which is not a non-empty string (it has to say which copy "
                        "the accounting is about)" % (source, path))
    for kind, pin_path, pin_sha in provenance_pins(provenance):
        if not pin_path or not pin_sha:
            problems.append("%s has an incomplete %s record: path=%r sha256=%r (a missing input path / "
                            "hash means red, **never omit it silently**)" % (source, kind, pin_path, pin_sha))
    return problems
