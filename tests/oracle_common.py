#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 13 / 票 19 共用的 **oracle 记账核对**工具（不是测试模块，run_all 只收集 test_*.py）。

### 为什么要有这个模块

原来两个用例各自钉了一个「样机集合摘要」常量（`MANIFEST_SHA256 = "4bda8ad7…"`）。
**那个断言钉错了对象**：它钉的是「样机集合永不增长」，而它真正想表达的是
「已入库的 provenance 钉住了仓库里**真实存在**的那些样机文件」。两者在「加了一份新样机」时
行为完全相反：前者会**假红**（采集资源那批把 manifest 从 15 条加到 27 条、既有样机
一个字节都没变，两条用例却都红了），后者应当继续绿。

所以断言改成 —— **逐条 provenance 记录**断言：
  * 它的 `path` 指向的文件在 `assets/fixtures/` 里**存在**（按 basename 解析：provenance 里
    记的是采集当时机器上的绝对路径，换 worktree / 换机器后只有 basename 是稳定的）；
  * 它的 `sha256` **等于那个文件的真实 sha256**。
`assets/fixtures/manifest.json` 只当**诊断量**打印（`fixture_census` / `census_message`），
**不作为失败条件**：样机集合变了本身不是失败。

### 环境变量

`MMDM_ORACLE_FIXTURES_DIR`：换掉「样机根」，**只用于验证**（例如在还没并到新样机的分支上
复现/验证「manifest 变大」这一情形）。CI 与日常运行都不设它。
"""
import glob
import hashlib
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_ORACLE_DIR = os.path.join(ROOT, "assets", "oracle")
DEFAULT_FIXTURES_DIR = os.path.join(ROOT, "assets", "fixtures")

_KINDS = ("model", "motion", "models", "motions")
SAMPLE_SUFFIXES = (".pmx", ".vmd")


def oracle_dir():
    """仓库内 oracle 资产根。"""
    return DEFAULT_ORACLE_DIR


def fixtures_dir():
    """样机根；可用 MMDM_ORACLE_FIXTURES_DIR 覆盖（**只为验证用**）。"""
    override = os.environ.get("MMDM_ORACLE_FIXTURES_DIR")
    return os.path.abspath(override) if override else DEFAULT_FIXTURES_DIR


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def iter_provenance_files(root=None):
    """`assets/oracle/<样机或运行>/provenance.json`（真值记账；**不含**根下的模板）。"""
    return sorted(glob.glob(os.path.join(root or oracle_dir(), "*", "provenance.json")))


def iter_other_provenance_files(root=None):
    """根下的 `provenance*.json`（如 `provenance.template.json`）：只做**诊断**打印，不参与断言。"""
    return sorted(path for path in glob.glob(os.path.join(root or oracle_dir(), "provenance*.json"))
                  if os.path.isfile(path))


def provenance_pins(provenance):
    """把一份 provenance 里的 (kind, path, sha256) 记录抽出来（兼容 dict / list / 单条三种写法）。"""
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
            path, sha = entry.get("path"), entry.get("sha256")
            if path or sha:
                records.append((kind, path, sha))
    return records


def check_provenance_pins(provenance, fixtures_root=None, source="<in-memory>"):
    """逐条断言「path 存在 + sha256 命中」。返回问题列表（空 = 通过）。"""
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


def check_all_provenances(oracle_root=None, fixtures_root=None):
    """走遍所有**真值记账** provenance。返回 (问题列表, 检查过的记录数, 文件数)。"""
    oracle_root = oracle_root or oracle_dir()
    fixtures_root = fixtures_root or fixtures_dir()
    problems, checked, files = [], 0, 0
    for path in iter_provenance_files(oracle_root):
        provenance = load_json(path)
        checked += len(provenance_pins(provenance))
        files += 1
        problems += check_provenance_pins(provenance, fixtures_root,
                                          source=os.path.basename(os.path.dirname(path)))
    return problems, checked, files


def diagnostics_for_other_provenances(oracle_root=None, fixtures_root=None):
    """根下模板之类的**诊断**行（不参与断言）。"""
    lines = []
    for path in iter_other_provenance_files(oracle_root):
        provenance = load_json(path)
        records = provenance_pins(provenance)
        problems = check_provenance_pins(provenance, fixtures_root, source=os.path.basename(path))
        lines.append("%s：%d 条记录，%s" % (os.path.basename(path), len(records),
                                          "全部命中" if not problems else "；".join(problems)))
    return lines


def fixture_census(oracle_root=None, fixtures_root=None):
    """样机普查：**诊断量**（打印用），任何一条都不作为失败条件。"""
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
    """在**临时目录**里造一个被改过的 oracle 根（不动仓库文件），用于反证。

    mode="sha"：把某一份 provenance 的一个 sha256 改掉一个十六进制字符；
    mode="missing"：把 path 指向一个不存在的样机文件；
    mode="truncated"：把 sha256 抹成 null。
    返回 (临时 oracle 根, 被改的那份 provenance 的路径)。
    """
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
        break  # 只改第一条，够证明"能红"
    target = os.path.join(target_dir, "provenance.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(provenance, handle, ensure_ascii=False)
    return tmp_root, target


def _set_pin(provenance, kind, path, sha, new_path=None, new_sha="__keep__"):
    """把 (kind, path, sha256) 那条记录改写（就地）。"""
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
    """在**临时目录**里造一个"样机集合长大了"的样机根：真样机全拷过去 + 再加 extra 份新样机。

    这些新样机**不在任何 provenance 里**（真值只对已采集的那些存在）——
    用来证明「样机集合变多」不会让逐条断言红。
    """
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
