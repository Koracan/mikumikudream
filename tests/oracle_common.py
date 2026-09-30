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
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_ORACLE_DIR = os.path.join(ROOT, "assets", "oracle")
DEFAULT_FIXTURES_DIR = os.path.join(ROOT, "assets", "fixtures")

# ★ 唯一的 sha256 实现住在 tools/（只算字节；ADR-0016）★ —— 这里把它接到读侧用的名字上。
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

_KINDS = ("model", "motion", "models", "motions")
SAMPLE_SUFFIXES = (".pmx", ".vmd")

# ★ provenance 的两代形状（**只有一条版本轴：schema 字符串**）★
#   * "/1" = 入库至今的历史记账（票 27 之前那 12 份 —— `LEGACY_V1_RUNS` 里那份含
#          `synthetic/` 的名单 —— 加上票 28 及其后入库的每一份；★ **实际份数以
#          `assets/oracle/status.json` 的记账表为准** ★ —— 这里不写具体数字，那种数字每入库一次
#          就过期，而读侧本来就不按份数判）：
#          没有 switches / vertex_stream 这两个块；
#   * "/2" = 采集器 scripts/mmd_oracle_collect.py 现在写的形状：多了这两个块。
# 读侧**必须同时接受**两代；/1 的开关值与顶点流事实一律记成 UNKNOWN（**未知**）——
# **不许**用 None 冒充（None 在 /2 里的意思是「采集时配置里确实没声明这个开关」）。
# ★ 为什么读侧**不按份数**判 ★：上面那个数**只是说明**（描述今天入库了多少份 /1），不是判据 ——
#   读侧按 **schema 字符串**分支（PROVENANCE_SCHEMA_V1 / _V2），既不因为一份文件「旧」就拒它，
#   也不因为「数够了」就放行。下一份真值入库时要改的是**记账面**（assets/oracle/status.json 与
#   计数钉子），读侧这里**一个字节都不该动**（票 28 的裁决：读侧规则刻意保持不动）。
PROVENANCE_SCHEMA_V1 = "mmdm.oracle.provenance/1"
PROVENANCE_SCHEMA_V2 = "mmdm.oracle.provenance/2"
PROVENANCE_SCHEMAS = (PROVENANCE_SCHEMA_V1, PROVENANCE_SCHEMA_V2)
SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")


class _UnknownSwitch(object):
    """**未知**哨兵（/1 的历史文件根本没记过开关值）。只在读侧产生，不会出现在 JSON 里。

    与 None 的差别是这条纪律的全部要点：
      * None（/2 里）= 「采集时配置里**确实没声明**」；
      * UNKNOWN      = 「这份文件**没记**，当时是什么状态**不知道**」。
    """

    __slots__ = ()

    def __repr__(self):
        return "UNKNOWN"

    def __bool__(self):
        return False


UNKNOWN = _UnknownSwitch()


def provenance_schema(provenance):
    """provenance 的形状版本字符串（可能不在 PROVENANCE_SCHEMAS 里 —— 由调用方判）。"""
    return provenance.get("schema") if isinstance(provenance, dict) else None


def provenance_switches(provenance):
    """开关值 -> {physics_enabled, morph_weights, ik_tracks}；**不知道**的键是 UNKNOWN。

    * /1（历史文件）或根本没有 switches 块 ⇒ 三个键全是 UNKNOWN；
    * /2 ⇒ 逐键取值；值原样返回（采集器只原样抄，读侧不改写）。
    """
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return dict.fromkeys(SWITCH_KEYS, UNKNOWN)
    raw = provenance.get("switches")
    if not isinstance(raw, dict):
        return dict.fromkeys(SWITCH_KEYS, UNKNOWN)
    return {key: raw.get(key, UNKNOWN) for key in SWITCH_KEYS}


def provenance_physics_reset(provenance):
    """采集前**是否做过物理重置**（ADR-0009 的渲染路径：reset 物理 -> 播到 StartFrame -> 导）。

    * /1（历史记账）⇒ UNKNOWN（那份文件根本没记过这条；**别去猜**）；
    * /2 ⇒ provenance 里的布尔值。**不许用 null 冒充 false**：null 的意思是"没记"，
      false 的意思是"确实没做"（那批数据的帧 0 就不能当初始条件用，见 docs/mmd-oracle-refresh.md §3.3）。
    """
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return provenance.get("physics_reset")


def provenance_collector(provenance):
    """采集器的 (sha256, path) 记账。

    * /1 ⇒ UNKNOWN（历史记账里 `collector_sha256` 是 null —— 那是**未记**，不是"跑过这份采集器"）；
    * /2 ⇒ {"sha256": ..., "path": ...}：采集器**自己算自己**的 sha256（不再是"从配置里抄一个可能为
      null 的值"），path 是它算的是**哪一份副本**（MMDBridge 读的是 <MMD>/mmdbridge_scripts/ 下的副本）。
    """
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return {"sha256": provenance.get("collector_sha256"), "path": provenance.get("collector_path")}


def provenance_vertex_stream(provenance):
    """顶点流的相位/首帧事实。

    * /1 ⇒ UNKNOWN（那份文件没记过这条；**也别去猜**）；
    * /2 且本次没采顶点 ⇒ None（= 本次**没有**顶点流，这是合法状态，不是未知）；
    * /2 且采了顶点 ⇒ 那个 dict（lags_bone_stream_by_frames / first_sample_is_garbage /
      first_sample_frame / note）。
    """
    if provenance_schema(provenance) != PROVENANCE_SCHEMA_V2:
        return UNKNOWN
    return provenance.get("vertex_stream")


def oracle_dir():
    """仓库内 oracle 资产根。"""
    return DEFAULT_ORACLE_DIR


def fixtures_dir():
    """样机根；可用 MMDM_ORACLE_FIXTURES_DIR 覆盖（**只为验证用**）。"""
    override = os.environ.get("MMDM_ORACLE_FIXTURES_DIR")
    return os.path.abspath(override) if override else DEFAULT_FIXTURES_DIR


sha256_of = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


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
    """把一份 provenance 里的 (kind, path, sha256) 记录抽出来（兼容 dict / list / 单条三种写法）。

    ★ 票 01：**不再静默丢掉"字段不全"的记录** ★
    旧版写的是 `if path or sha: records.append(...)` ⇒ 一条 `{"path": null, "sha256": null}`
    （或一个只有注释的条目）会被**悄悄丢出记账**：`checked == 0`、门槛空转通过。
    这正是"看起来绿"的形态 —— 门槛没红，是因为它根本没看那条记录。
    现在字段不全的记录照样返回（path/sha256 可能是 None），由 check_provenance_pins /
    check_provenance_inputs / check_provenance_inputs_report 报成**问题**。
    """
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


def check_provenance_schema(provenance, source="<in-memory>"):
    """形状版本的门槛（读侧同时接受 /1 与 /2）。返回问题列表（空 = 通过）。

    * /1：**合法的历史文件**（票 27 之前那 12 份，含 `synthetic/` 合成对照，加上票 28 及其后入库的
      每一份；★ **实际份数以 `assets/oracle/status.json` 的记账表为准** —— 这里**不写**具体数字：
      那种"截至票 N 共 M 份"的说法每入库一次就过期，而读侧本来就不按份数判 ★）。它们没记过开关值
      ⇒ 读侧按 UNKNOWN 处理，这里**不报问题**（不许因为"旧"就报红，更不许被悄悄升版 —— 见
      check_all_provenances 的"恰好 /1"）。**这条分支判的是 schema、不是份数**：下一份真值入库
      要改的是记账面（assets/oracle/status.json 与计数钉子），这段一个字都不改。
    * /2：新形状。switches **必填**（清单要求：没有 switches 块的 /2 文件 = 采集器没按纪律跑）；
      vertex_stream 只在采了顶点时出现，所以这里只查 switches。
    * 其它：不认识 ⇒ 报问题（别把未来版本当今天的数据读）。
    """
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
    """**输入记账的硬门槛**：/2 的采集产物必须能回答「这份真值是关于哪份字节的」。返回问题列表。

    为什么要有这条（票 01）：采集侧的输入哈希/采集器版本如果"缺了就跳过"，门槛就是空转的。
    检查项（**只对 /2**；/1 是历史记账，读侧不许拿今天的新纪律回溯判它）：
      * `physics_reset` 必须是**布尔** —— null 不是"没做物理重置"，是"没记"（ADR-0009）；
      * `collector_sha256` 必须是 64 位十六进制、`collector_path` 必须非空字符串
        （采集器自己算自己，不再是"从配置抄一个可能为 null 的值"）；
      * 每一条 model/motion 记录必须**同时**有 path 与 sha256（拿不到输入哈希就不许写 provenance）。
    失败时用 diagnostics_for_provenance_gate() 把"找过哪些字段、解析出哪些文件"一起打出来。
    """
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
    """门槛**找过哪些字段、解析出哪些文件**（诊断行；失败时要能看出它到底查了什么）。"""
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
    """走遍所有**真值记账** provenance。返回 (问题列表, 检查过的记录数, 文件数)。

    形状版本同时接受 /1 与 /2（见 check_provenance_schema）；逐条钉样机的那部分照旧。
    票 01 起**多一道输入记账的门槛**（check_provenance_inputs，只对 /2）：字段缺了要报问题，
    而不是因为"取不到值"就把那条记录跳过 —— 那会让整条门槛空转成绿。
    """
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
