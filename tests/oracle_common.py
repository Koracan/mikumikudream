#!/usr/bin/env python3
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_ORACLE_DIR = os.path.join(ROOT, "assets", "oracle")
DEFAULT_FIXTURES_DIR = os.path.join(ROOT, "assets", "fixtures")

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

_KINDS = ("model", "motion", "models", "motions")
SAMPLE_SUFFIXES = (".pmx", ".vmd")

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


def provenance_physics_reset(provenance):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return provenance.get("physics_reset")


def provenance_collector(provenance):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return {"sha256": provenance.get("collector_sha256"), "path": provenance.get("collector_path")}


def provenance_vertex_stream(provenance):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return provenance.get("vertex_stream")


def oracle_dir():
    return DEFAULT_ORACLE_DIR


def fixtures_dir():
    override = os.environ.get("MMDM_ORACLE_FIXTURES_DIR")
    return os.path.abspath(override) if override else DEFAULT_FIXTURES_DIR


sha256_of = hashing.sha256_file


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def iter_provenance_files(root=None):
    return sorted(glob.glob(os.path.join(root or oracle_dir(), "*", "provenance.json")))


def iter_other_provenance_files(root=None):
    return sorted(path for path in glob.glob(os.path.join(root or oracle_dir(), "provenance*.json"))
                  if os.path.isfile(path))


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


def check_provenance_pins(provenance, fixtures_root=None, source="<in-memory>"):
    fixtures_root = fixtures_root or fixtures_dir()
    problems = []
    for kind, path, sha in provenance_pins(provenance):
        label = "%s 的 %s" % (source, kind)
        if not path or not sha:
            problems.append("%s 记录不完整：path=%r sha256=%r" % (label, path, sha))
            continue
        name = os.path.basename(str(path).replace("\\", "/"))
        target = os.path.join(fixtures_root, name)
        if not os.path.exists(target):
            problems.append("%s 指向 %s，但样机目录里没有 %s" % (label, path, name))
            continue
        actual = sha256_of(target)
        if actual != sha:
            problems.append("%s 的 sha256 不命中：provenance=%s 实际=%s（%s）" % (label, sha, actual, name))
    return problems


def check_provenance_schema(provenance, source="<in-memory>"):
    schema = provenance_schema(provenance)
    if schema == PROVENANCE_SCHEMA_V2:
        problems = []
        if not isinstance(provenance.get("switches"), dict):
            problems.append("%s 是 /2 形状但**没有** switches 块：开关值记不下来，采集流程没按纪律跑" % source)
        if provenance.get("vertices") is not None and provenance.get("vertex_stream") is None:
            problems.append("%s 采了顶点却没有 vertex_stream 块：顶点流的相位/首帧事实没记下来" % source)
        return problems
    if schema == PROVENANCE_SCHEMA_V1:
        return []
    return ["%s 的 schema=%r 不认识（读侧只认 %s）" % (source, schema, " 与 ".join(PROVENANCE_SCHEMAS))]


def check_provenance_inputs(provenance, source="<in-memory>"):
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return []
    problems = []
    reset = provenance.get("physics_reset")
    if not isinstance(reset, bool):
        problems.append("%s 的 physics_reset = %r 不是布尔（ADR-0009 的渲染路径要求按"
                        "「reset 物理 -> 播到 StartFrame -> 导」；没做过记 false，**不许用 null 冒充**）"
                        % (source, reset))
    sha = provenance.get("collector_sha256")
    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
        problems.append("%s 的 collector_sha256 = %r 不是 64 位十六进制（采集器必须自己算自己，"
                        "不许从配置里抄）" % (source, sha))
    path = provenance.get("collector_path")
    if not isinstance(path, str) or not path.strip():
        problems.append("%s 的 collector_path = %r 不是非空字符串（要说清算的是哪一份副本）" % (source, path))
    for kind, pin_path, pin_sha in provenance_pins(provenance):
        if not pin_path or not pin_sha:
            problems.append("%s 的 %s 记录不完整：path=%r sha256=%r（输入路径/哈希缺失 ⇒ 红，"
                            "不许静默省略）" % (source, kind, pin_path, pin_sha))
    return problems


def diagnostics_for_provenance_gate(provenance, fixtures_root=None, source="<in-memory>"):
    fixtures_root = fixtures_root or fixtures_dir()
    lines = ["%s：schema=%r；找过的字段：switches / physics_reset / collector_sha256 / collector_path /"
             " model / motion / models / motions" % (source, provenance_schema(provenance))]
    lines.append("%s：physics_reset=%r，collector=%r（这四项是票 01 新增的输入记账）"
                 % (source, provenance.get("physics_reset"), provenance.get("collector_sha256")))
    pins = provenance_pins(provenance)
    if not pins:
        lines.append("%s：**一条 model/motion 记录都没有** —— 这条门槛对它无事可做（空转）" % source)
    for kind, path, sha in pins:
        name = os.path.basename(str(path).replace("\\", "/")) if path else None
        target = os.path.join(fixtures_root, name) if name else None
        lines.append("%s：%s path=%r -> 样机目录里的 %s（%s），sha256=%r"
                     % (source, kind, path, target, "存在" if target and os.path.exists(target) else "不存在", sha))
    return lines


def check_all_provenances(oracle_root=None, fixtures_root=None):
    oracle_root = oracle_root or oracle_dir()
    fixtures_root = fixtures_root or fixtures_dir()
    problems, checked, files = [], 0, 0
    for path in iter_provenance_files(oracle_root):
        provenance = load_json(path)
        checked += len(provenance_pins(provenance))
        files += 1
        source = os.path.basename(os.path.dirname(path))
        problems += check_provenance_schema(provenance, source=source)
        problems += check_provenance_inputs(provenance, source=source)
        problems += check_provenance_pins(provenance, fixtures_root, source=source)
    return problems, checked, files


def diagnostics_for_other_provenances(oracle_root=None, fixtures_root=None):
    lines = []
    for path in iter_other_provenance_files(oracle_root):
        provenance = load_json(path)
        records = provenance_pins(provenance)
        problems = check_provenance_pins(provenance, fixtures_root, source=os.path.basename(path))
        lines.append("%s：%d 条记录，%s" % (os.path.basename(path), len(records),
                                          "全部命中" if not problems else "；".join(problems)))
    return lines


def fixture_census(oracle_root=None, fixtures_root=None):
    fixtures_root = fixtures_root or fixtures_dir()
    census = {"root": fixtures_root}
    manifest_path = os.path.join(fixtures_root, "manifest.json")
    if os.path.exists(manifest_path):
        manifest = load_json(manifest_path)
        entries = manifest.get("fixtures", []) if isinstance(manifest, dict) else []
        census["manifest_sha256"] = sha256_of(manifest_path)
        census["manifest_fixtures"] = len(entries) if isinstance(entries, list) else None
    on_disk = sorted(name for name in os.listdir(fixtures_root)
                     if name.lower().endswith(SAMPLE_SUFFIXES)
                     and os.path.isfile(os.path.join(fixtures_root, name)))
    referenced = set()
    for path in iter_provenance_files(oracle_root):
        for _, raw, _ in provenance_pins(load_json(path)):
            referenced.add(os.path.basename(str(raw).replace("\\", "/")))
    census["samples_on_disk"] = len(on_disk)
    census["referenced_by_provenance"] = len(referenced)
    census["without_provenance"] = sorted(set(on_disk) - referenced)
    return census


def census_message(census):
    return ("样机普查（**诊断量，不是失败条件**）：manifest sha256=%s（%s 条），目录里 %d 个样机文件，"
            "被 provenance 引用 %d 个，**没有任何 provenance 引用的 %d 个**%s —— "
            "样机集合变了（变多/变少）本身**不是**失败。" % (
                census.get("manifest_sha256", "<无 manifest>"), census.get("manifest_fixtures"),
                census["samples_on_disk"], census["referenced_by_provenance"],
                len(census["without_provenance"]),
                ("（例如 %s 等）" % ", ".join(census["without_provenance"][:3])) if census["without_provenance"] else ""))

def make_tampered_oracle_root(tmp_root, source=None, mode="sha"):
    source = source or iter_provenance_files()[0]
    name = os.path.basename(os.path.dirname(source))
    target_dir = os.path.join(tmp_root, name)
    os.makedirs(target_dir, exist_ok=True)
    provenance = load_json(source)
    for kind, path, sha in provenance_pins(provenance):
        if mode == "missing":
            _set_pin(provenance, kind, path, sha, new_path=os.path.join(os.path.dirname(str(path)), "no-such-sample.pmx"))
        elif mode == "truncated":
            _set_pin(provenance, kind, path, sha, new_sha=None)
        else:
            flipped = ("0" if sha[0] != "0" else "1") + sha[1:]
            _set_pin(provenance, kind, path, sha, new_sha=flipped)
        break
    target = os.path.join(target_dir, "provenance.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(provenance, handle, ensure_ascii=False)
    return tmp_root, target


def _set_pin(provenance, kind, path, sha, new_path=None, new_sha="__keep__"):
    value = provenance.get(kind)
    entries = value if isinstance(value, list) else list(value.values()) if isinstance(value, dict) and "path" not in value else [value]
    for entry in entries:
        if isinstance(entry, dict) and entry.get("path") == path and entry.get("sha256") == sha:
            if new_path is not None:
                entry["path"] = new_path
            if new_sha != "__keep__":
                entry["sha256"] = new_sha
            return True
    return False


def make_grown_fixtures(tmp_root, extra=12, source=None):
    source = source or fixtures_dir()
    grown = os.path.join(tmp_root, "fixtures")
    os.makedirs(grown, exist_ok=True)
    for name in os.listdir(source):
        src = os.path.join(source, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(grown, name))
    for index in range(extra):
        for suffix in SAMPLE_SUFFIXES:
            with open(os.path.join(grown, "new-sample-%02d%s" % (index, suffix)), "wb") as handle:
                handle.write(b"not a real sample file\n")
    return grown
