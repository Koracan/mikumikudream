#!/usr/bin/env python3
"""票 c01（控制器那一批）：一份手臂一根 IK 都没有、腿保留模型自带 IK、链中间夹一根捩り骨的样机，以及
miku 手臂上的同一对读数。这一段说清射程与它判不到什么。

判的是三样东西，全部来自产品与盘上的字节，不打开 src/ 的文本：

1. 样机的骨架。骨名、父骨、IK 骨与它的目标骨与限位、付与关系这几项由本模块钉住，期望值来自这份样机的
   规格（fixtures/specs/arms-without-ik.spec）与 MMD 标准骨架的名字，不由被测实现现造；后续票（按骨名与
   层级生成控制器、折叠）拿这份清单当判据，所以清单变了要先改这张票。
2. 产品自己的读数说得出同一对事实：inspect（--format json）报出骨表、IK 与付与；ik_graph_from_model
   报出「两条约束、都是腿」并把整张图写到盘上，图文本里一个手臂骨名都不出现。
3. 样机是配方的产物：同一份配方写两次字节相同；写出去再读回来骨名 / IK 位 / 付与关系逐项相同 —— 后者
   用两个独立的声音对同一份字节：产品的读数（inspect）与一个不链接产品代码的严格解析器
   （tools/pmx_strict_parser.py）逐骨对账。

它判不到什么，先写清楚：

- 真实 MikuMikuDance 能不能把这个样机载入（那一半是窗口 / 现场的事，本模块一个窗口都不起）。这里只判
  「真实 MMD 卡在模型信息对话框」那件事的形状：至少一个形态，且恰好一个 表情 显示枠、它的元素数等于形态数
  （这条事实由票 02c 在真 MMD 上量出来的；判它的是本模块，现场不再重开）。
- 别的模型的手臂：miku 那几条判的是这一份资产（require_miku()，缺了就红、不 skip），不是「所有模型都长这样」。
- 「已提交的字节 == 此刻生成器的输出」。这条按老理由退过场（它会把写侧的每一次合理改动都钉死），本模块
  不重立；它判的是「同一份配方写两次相同」与「写出去再读回来是同一份骨架」。
- pmx 里这份判据不点名的字段（顶点、材质、物理段、形变内容）：那些由 test_02 与 fixture-dsl 那一批判。

反证打在哪几条上，逐条在用例里点出名字：手臂上多一根 IK（答案里改一格）、捩り骨被挪出链（答案里改父骨）、
图文本里多一条手臂链、配方里改一个坐标（字节必须变得不同）、写出来的 pmx 里改一个父骨下标（字节读者的
偏移是由严格解析器自己报的）。改的都是判据的输入（一份答案的深拷贝 / 一份临时配方 / 一份字节拷贝 /
一份图文本的拷贝），仓里的字节一个字都不动。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t236-arms")
SPECS = os.path.join(ROOT, "fixtures", "specs")
SPEC = os.path.join(SPECS, "arms-without-ik.spec")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")
SAMPLE = "arms-without-ik"
STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")

# 样机的骨架：骨名 -> 父骨名（None 是根骨），次序就是 pmx 里的下标次序。
FIXTURE_BONES = (
    ("センター", None),
    ("上半身", "センター"),
    ("首", "上半身"),
    ("頭", "首"),
    ("左肩", "上半身"),
    ("左腕", "左肩"),
    ("左腕捩", "左腕"),
    ("左ひじ", "左腕捩"),
    ("左手首", "左ひじ"),
    ("右肩", "上半身"),
    ("右腕", "右肩"),
    ("右腕捩", "右腕"),
    ("右ひじ", "右腕捩"),
    ("右手首", "右ひじ"),
    ("左足", "センター"),
    ("左ひざ", "左足"),
    ("左足首", "左ひざ"),
    ("右足", "センター"),
    ("右ひざ", "右足"),
    ("右足首", "右ひざ"),
    ("左足ＩＫ", "センター"),
    ("右足ＩＫ", "センター"),
)

# 手腕这一条链，从末端往上读：手首 -> ひじ -> 捩 -> 腕。捩り骨在链中间，肩在链外（肩是腕的父骨）。
ARMS = {
    "left": {"arm": "左腕", "twist": "左腕捩", "elbow": "左ひじ", "wrist": "左手首", "shoulder": "左肩"},
    "right": {"arm": "右腕", "twist": "右腕捩", "elbow": "右ひじ", "wrist": "右手首", "shoulder": "右肩"},
}
ARM_MARKS = ("腕", "ひじ", "手首")

# 模型自带的两条 IK：目标骨是足首，两条 link 都带关节限位（膝只准往一个方向弯）。
LEG_IK = {
    "左足ＩＫ": {"target": "左足首", "links": 2, "limited": ("左足首", "左ひざ")},
    "右足ＩＫ": {"target": "右足首", "links": 2, "limited": ("右足首", "右ひざ")},
}

# miku 的腿：目标是足首，两条 link，限位落在膝上（足 / 足首那一条不带限位 —— 这是这份资产自己的形状）。
MIKU_LEG_IK = {
    "左足ＩＫ": {"target": "左足首", "links": 2, "limited": ("左ひざ",)},
    "右足ＩＫ": {"target": "右足首", "links": 2, "limited": ("右ひざ",)},
}

# 形态与 表情 显示枠：真实 MMD 缺了这两件会卡在模型信息对话框上（票 02c 在真 MMD 上量到）。
FIXTURE_MORPHS = ("まばたき", "眉上")
EXPRESSION_FRAME = "表情"

TWIST_MARK = "捩"


def run_mmdm(argv):
    proc = subprocess.run([MMDM] + argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def json_answer(log, what):
    for line in log.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise AssertionError("%s printed no json answer; its reading was:\n%s" % (what, log[-2000:]))


def load_strict_parser():
    import importlib.util

    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx_236", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx_236"] = module
    spec.loader.exec_module(module)
    return module


def inspect_model(path):
    """产品的读数：inspect --format json 的那一份答案（答案里 models[0] 就是这一份模型）。"""
    code, log = run_mmdm(["inspect", "--model", path, "--format", "json"])
    if code != 0:
        raise AssertionError("inspect refused %s:\n%s" % (path, log[-2000:]))
    answer = json_answer(log, "inspect")
    models = answer.get("models") or []
    if len(models) != 1:
        raise AssertionError("inspect answered %d model(s) for one --model: %r" % (len(models), sorted(answer)))
    return models[0]


def by_name(model):
    return {bone["name"]: bone for bone in model["bones"]}


def index_to_name(model):
    return {bone["index"]: bone["name"] for bone in model["bones"]}


def chain_up(model, start, stop):
    """从 start 沿父骨往上走，直到 stop（含）。走不到 stop 就是 None。"""
    bones = by_name(model)
    by_index = {bone["index"]: bone for bone in model["bones"]}
    node = bones.get(start)
    path = []
    while node is not None and len(path) <= len(model["bones"]):
        path.append(node["name"])
        if node["name"] == stop:
            return path
        node = by_index.get(node["parent"])
    return None


def arm_shape_problems(model, sides):
    """手腕链的形状：从手首沿父骨往上到腕，捩り骨正好是链中间那一条，肩在链外，付与指向腕、比例 1、旋转付与。"""
    problems = []
    bones = by_name(model)
    names_of_index = index_to_name(model)
    for side in sorted(sides):
        names = sides[side]
        local = ["%s: the arm %s bone %r is not in the model at all" % (side, role, names[role])
                 for role in ("arm", "elbow", "wrist") if names[role] not in bones]
        if local:
            problems += local
            continue
        path = chain_up(model, names["wrist"], names["arm"])
        expected = [names["wrist"], names["elbow"], names["twist"], names["arm"]]
        if path != expected:
            problems.append("%s: the chain read from %r up to %r is %r, the sample declares %r (the twist bone is "
                            "the middle link)" % (side, names["wrist"], names["arm"], path, expected))
            continue
        arm = bones[names["arm"]]
        shoulder = names_of_index.get(arm["parent"])
        if shoulder != names["shoulder"]:
            problems.append("%s: %r hangs from %r, the sample declares the shoulder %r above the chain"
                            % (side, names["arm"], shoulder, names["shoulder"]))
        twist = bones[names["twist"]]
        if twist["append"]["parent"] != arm["index"]:
            problems.append("%s: %r is appended from %d, the sample declares it appended from %r (index %d)"
                            % (side, names["twist"], twist["append"]["parent"], names["arm"], arm["index"]))
        if abs(twist["append"]["ratio"] - 1.0) > 1e-6:
            problems.append("%s: %r carries an append ratio of %r, the sample declares 1"
                            % (side, names["twist"], twist["append"]["ratio"]))
        if not twist["append"]["orientation"] or twist["append"]["translation"]:
            problems.append("%s: %r is appended as translation=%s orientation=%s, the sample declares a rotation append"
                            % (side, names["twist"], twist["append"]["translation"], twist["append"]["orientation"]))
    return problems


def twist_between_arm_and_elbow_problems(model, sides):
    """手腕链上捩り骨的位置：从手首沿父骨往上到腕，ひじ在链上，并且紧挨着腕的那一根就是捩り骨。
    这一条对任何模型成立（样机与 miku 共用），不钉链上还有没有别的骨。"""
    problems = []
    bones = by_name(model)
    for side in sorted(sides):
        names = sides[side]
        missing = [role for role in ("arm", "elbow", "wrist") if names[role] not in bones]
        if missing:
            problems.append("%s: the model holds no %r bone" % (side, [names[role] for role in missing]))
            continue
        path = chain_up(model, names["wrist"], names["arm"])
        if path is None:
            problems.append("%s: %r is not below %r (no arm chain to read)" % (side, names["wrist"], names["arm"]))
            continue
        if names["elbow"] not in path:
            problems.append("%s: %r is not on the chain from %r to %r (%r)"
                            % (side, names["elbow"], names["wrist"], names["arm"], path))
            continue
        arm_at = path.index(names["arm"])
        if arm_at < 1:
            problems.append("%s: the chain from %r to %r holds only the arm itself" % (side, names["wrist"], names["arm"]))
            continue
        below_arm = path[arm_at - 1]
        if TWIST_MARK not in below_arm:
            problems.append("%s: the bone directly under %r is %r, so the twist bone is not between the arm and the "
                            "elbow (the chain read is %r)" % (side, names["arm"], below_arm, path))
    return problems


def arm_ik_problems(model, sides):
    """手臂上一根 IK 都没有：链上的每一根骨（手首 .. 腕）都不带 IK，名字里带腕 / ひじ / 手首 的骨也一样。"""
    problems = []
    bones = by_name(model)
    watched = set()
    for side in sorted(sides):
        names = sides[side]
        path = chain_up(model, names["wrist"], names["arm"]) or []
        watched.update(path)
    watched.update(bone["name"] for bone in model["bones"] if any(mark in bone["name"] for mark in ARM_MARKS))
    for name in sorted(watched):
        bone = bones.get(name)
        if bone is not None and bone["ik"]["enabled"]:
            problems.append("the arm bone %r carries an IK of its own (target %d): this model's arms carry none"
                            % (name, bone["ik"]["target"]))
    return problems


def leg_ik_problems(model, wanted):
    problems = []
    bones = by_name(model)
    names_of_index = index_to_name(model)
    for ik_name in sorted(wanted):
        declared = wanted[ik_name]
        bone = bones.get(ik_name)
        if bone is None:
            problems.append("the model IK bone %r is not in the model (the legs are the only IK of this sample)" % ik_name)
            continue
        if not bone["ik"]["enabled"]:
            problems.append("%r carries no enabled IK: the model says ik=%s" % (ik_name, bone["ik"]["enabled"]))
            continue
        target = names_of_index.get(bone["ik"]["target"])
        if target != declared["target"]:
            problems.append("%r targets %r, the sample declares %r" % (ik_name, target, declared["target"]))
        links = bone["ik"]["joints"]
        if len(links) != declared["links"]:
            problems.append("%r carries %d link(s), the sample declares %d" % (ik_name, len(links), declared["links"]))
        limited = {names_of_index.get(link["bone"]) for link in links if link["has_angle_limit"]}
        if limited != set(declared["limited"]):
            problems.append("%r carries a joint limit on %r, the sample declares it on %r"
                            % (ik_name, sorted(limited), sorted(declared["limited"])))
    return problems


def load_shape_problems(model):
    """真实 MMD 载入前要求的那两件事实的形状：至少一个形态，且恰好一个 表情 显示枠、元素数等于形态数。"""
    problems = []
    morphs = model.get("morphs") or []
    if len(morphs) < 1:
        problems.append("the sample carries no morph at all: a real MMD hangs after the model information dialog")
    frames = [frame for frame in model.get("display_frames") or [] if frame["name"] == EXPRESSION_FRAME]
    if len(frames) != 1:
        problems.append("the sample holds %d display frame(s) named %r, every real model holds exactly one"
                        % (len(frames), EXPRESSION_FRAME))
    elif frames[0]["item_count"] != len(morphs):
        problems.append("the %r display slot holds %d element(s) while the model holds %d morph(s) (they are equal in "
                        "every real model)" % (EXPRESSION_FRAME, frames[0]["item_count"], len(morphs)))
    return problems


def skeleton_problems(model):
    """骨表：名字与父骨逐项对上本票声明的那一份。"""
    problems = []
    names = [bone["name"] for bone in model["bones"]]
    declared = [name for name, _parent in FIXTURE_BONES]
    if names != declared:
        problems.append("the bone table read back is %r, the sample declares %r" % (names, declared))
        return problems
    names_of_index = index_to_name(model)
    for index, (name, parent) in enumerate(FIXTURE_BONES):
        got = names_of_index.get(model["bones"][index]["parent"])
        if got != parent:
            problems.append("bone %d %r hangs from %r, the sample declares %r" % (index, name, got, parent))
    return problems


def contract_problems(model):
    """样机的整份契约：骨架、手腕链（含捩り骨与付与）、两条腿 IK、形态与 表情 枠。"""
    problems = skeleton_problems(model)
    problems += arm_shape_problems(model, ARMS)
    problems += arm_ik_problems(model, ARMS)
    problems += leg_ik_problems(model, LEG_IK)
    problems += load_shape_problems(model)
    got_morphs = [morph["name"] for morph in model.get("morphs") or []]
    if got_morphs != list(FIXTURE_MORPHS):
        problems.append("the morph table read back is %r, the sample declares %r" % (got_morphs, list(FIXTURE_MORPHS)))
    return problems


def strict_parse(path):
    strict = load_strict_parser()
    data = read_bytes(path)
    parsed = strict.parse(data, os.path.basename(path))
    if parsed.errors:
        raise AssertionError("the strict reader refused %s: %r" % (path, parsed.errors[:2]))
    if parsed.end != len(data):
        raise AssertionError("%s did not read to the end (%d of %d bytes)" % (path, parsed.end, len(data)))
    return parsed


def byte_view(parsed):
    """不链接产品代码的字节读者：每根骨的父骨 / 付与亲 / IK 目标与 IK link 的下标，全从 pmx 的字节里读。"""
    names = parsed.extra["bone_names"]
    bones = {index: {"index": index, "name": name, "parent": -1, "append_parent": -1, "ik_target": -1, "ik_links": []}
             for index, name in enumerate(names)}
    for ref in parsed.refs:
        if not ref.label.startswith("bones["):
            continue
        index = int(ref.label[len("bones["):-1])
        bone = bones[index]
        if ref.field == "bone.parent":
            bone["parent"] = ref.value
        elif ref.field == "bone.append_parent":
            bone["append_parent"] = ref.value
        elif ref.field == "bone.ik_target":
            bone["ik_target"] = ref.value
        elif ref.field.startswith("bone.ik_link["):
            bone["ik_links"].append(ref.value)
    return [bones[index] for index in range(len(names))]


def voices_disagree(reading, view):
    """产品的读数与字节读者逐骨对账：名字、父骨、付与亲、IK 目标与 link 名单，一项一项比。"""
    problems = []
    read_names = [bone["name"] for bone in reading["bones"]]
    byte_names = [bone["name"] for bone in view]
    if read_names != byte_names:
        problems.append("the reading names %r, the bytes name %r" % (read_names, byte_names))
        return problems
    names_of_index = index_to_name(reading)
    for read, byte in zip(reading["bones"], view):
        where = "bone %d %r" % (read["index"], read["name"])
        if read["parent"] != byte["parent"]:
            problems.append("%s: the reading says parent=%d, the bytes say %d" % (where, read["parent"], byte["parent"]))
        if read["append"]["parent"] != byte["append_parent"]:
            problems.append("%s: the reading says append_parent=%d, the bytes say %d"
                            % (where, read["append"]["parent"], byte["append_parent"]))
        read_target = read["ik"]["target"] if read["ik"]["enabled"] else -1
        if read_target != byte["ik_target"]:
            problems.append("%s: the reading says ik target=%d, the bytes say %d" % (where, read_target, byte["ik_target"]))
        read_links = [link["bone"] for link in read["ik"]["joints"]] if read["ik"]["enabled"] else []
        if read_links != byte["ik_links"]:
            problems.append("%s: the reading lists ik links %r, the bytes list %r" % (where, read_links, byte["ik_links"]))
        if names_of_index.get(read["parent"]) != names_of_index.get(byte["parent"]):
            problems.append("%s: the two voices name different parent bones" % where)
    return problems


def graph_values(text):
    values = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value
    return values


def graph_problems(text, leg_ik, forbidden_names):
    """图文本：约束数、每条链的骨名与末端、每条 link 的限位，且图里一个手臂骨名都不出现。
    约束的名字是算子自己拼的（pmx_ik.<下标>.<骨名>），所以这里按「名字以哪一根 IK 骨收尾」认。"""
    values = graph_values(text)
    if "constraint.count" not in values:
        return ["the graph text carries no constraint.count line"]
    problems = []
    count = int(values["constraint.count"])
    if count != len(leg_ik):
        problems.append("the graph holds %d constraint(s), the model's only IK bones are the %d legs (%r)"
                        % (count, len(leg_ik), sorted(leg_ik)))
    matched = []
    for index in range(count):
        at = "constraint.%d." % index
        name = values.get(at + "name", "")
        owner = next((bone for bone in sorted(leg_ik) if name.endswith(bone)), None)
        if owner is None:
            problems.append("the graph holds a constraint named %r, the model's IK bones are %r"
                            % (name, sorted(leg_ik)))
            continue
        matched.append(owner)
        declared = leg_ik[owner]
        end_name = values.get(at + "end.name", "")
        links = int(values.get(at + "link.count", "0"))
        if links != declared["links"]:
            problems.append("%s holds %d link(s), the sample declares %r" % (name, links, declared["links"]))
        if end_name != declared["target"]:
            problems.append("%s ends at %r, the sample declares %r" % (name, end_name, declared["target"]))
        unlimited = [values.get(at + "link.%d.name" % link) for link in range(links)
                     if values.get(at + "link.%d.limit" % link) != "on"]
        if unlimited:
            problems.append("%s: the link(s) %r carry no joint limit" % (name, unlimited))
    if sorted(matched) != sorted(leg_ik):
        problems.append("the graph holds one constraint per %r, not per %r" % (sorted(matched), sorted(leg_ik)))
    for name in forbidden_names:
        if name in text:
            problems.append("the graph names the arm bone %r: this model's arms carry no IK, so no arm bone can "
                            "appear in the graph the model derives" % name)
    return problems


class TheRecipeWritesTheSameBytesTwiceTest(unittest.TestCase):
    """射程：generate_fixtures 这一次写出的两批字节（同一份配方写进两个临时目录）。它答的两问是：同一份
    配方写出同一份字节（写侧每跑一次都换个东西，按这批样机做判据就失去意义），以及这份比较看得见差异
    （配方改一个坐标，字节必须不同）。它判不到「已提交的样机 == 此刻生成器的输出」：那条会把写侧的
    每一次合理改动钉死，按老理由退过场，这里不重立。"""

    @classmethod
    def setUpClass(cls):
        cls.first = scratch("run-a")
        cls.second = scratch("run-b")
        cls.first_code, cls.first_log = run_mmdm(["generate_fixtures", "--spec-dir", SPECS, "--output-dir", cls.first])
        cls.second_code, cls.second_log = run_mmdm(["generate_fixtures", "--spec-dir", SPECS, "--output-dir", cls.second])

    def test_the_two_runs_write_the_same_bytes_for_the_sample(self):
        self.assertEqual(0, self.first_code, "the first run did not generate:\n%s" % self.first_log[-2000:])
        self.assertEqual(0, self.second_code, "the second run did not generate:\n%s" % self.second_log[-2000:])
        sizes = {}
        for suffix in (".pmx", ".vmd"):
            first = os.path.join(self.first, SAMPLE + suffix)
            second = os.path.join(self.second, SAMPLE + suffix)
            self.assertTrue(os.path.isfile(first), "the recipe wrote no " + first)
            self.assertTrue(os.path.isfile(second), "the second run wrote no " + second)
            a, b = read_bytes(first), read_bytes(second)
            self.assertGreater(len(a), 0, "the recipe wrote an empty " + first)
            self.assertEqual(a, b, "%s is not what the same recipe wrote a second time (%d vs %d bytes)"
                             % (SAMPLE + suffix, len(a), len(b)))
            sizes[suffix] = len(a)
        print("[INFO] the same recipe wrote %d byte(s) of pmx and %d byte(s) of vmd twice, byte for byte"
              % (sizes[".pmx"], sizes[".vmd"]))

    def test_counter_evidence_a_changed_recipe_writes_other_bytes(self):
        """反证：同一台机器、同一条命令、改配方里的一个坐标 -> 字节必须不同（比较不是瞎的）。"""
        spec_dir = scratch("changed-recipe")
        text = open(SPEC, "r", encoding="utf-8").read()
        needle = 'bone name="bone.arm" name_en="arm" position=(1.5,10,0)'
        self.assertIn(needle, text, "precondition: the recipe still declares the arm at its rest position")
        changed = text.replace(needle, needle.replace("position=(1.5,10,0)", "position=(1.6,10,0)"))
        with open(os.path.join(spec_dir, SAMPLE + ".spec"), "w", encoding="utf-8", newline="") as handle:
            handle.write(changed)
        out = scratch("changed-output")
        code, log = run_mmdm(["generate_fixtures", "--spec-dir", spec_dir, "--output-dir", out])
        self.assertEqual(0, code, "the changed recipe did not generate (so this criterion proves nothing):\n%s"
                         % log[-2000:])
        before = read_bytes(os.path.join(self.first, SAMPLE + ".pmx"))
        after = read_bytes(os.path.join(out, SAMPLE + ".pmx"))
        self.assertNotEqual(before, after,
                            "the changed recipe wrote the very same pmx bytes: the byte comparison of this module "
                            "cannot see a difference in the recipe at all")
        print("[INFO] counter-evidence: one coordinate moved -> %d vs %d bytes, the comparison sees it"
              % (len(before), len(after)))


class TheSampleReadsAsTheModelTheRecipeDeclaresTest(unittest.TestCase):
    """射程：已提交的样机经产品自己的读数（inspect --format json）读出来的一整份骨架 —— 骨表、手腕链上
    捩り骨的位置、付与关系、两条腿 IK 的限位、形态与 表情 枠。期望值来自这份样机的规格与 MMD 标准骨架的
    名字，不由被测实现现造。它判不到写出来的字节对不对：那一半在 TheModelIsWrittenOutAndReadBackTest 里
    由字节读者与产品读数逐骨对账。"""

    @classmethod
    def setUpClass(cls):
        cls.path = os.path.join(COMMITTED, SAMPLE + ".pmx")
        cls.model = inspect_model(cls.path)

    def test_the_sample_reads_back_as_the_declared_skeleton(self):
        self.assertEqual([], contract_problems(self.model),
                         "the committed sample does not read back as the skeleton its recipe declares")
        print("[INFO] sample: %d bones, %d morph(s), %d display frame(s), IK bones %r"
              % (len(self.model["bones"]), len(self.model.get("morphs") or []),
                 len(self.model.get("display_frames") or []),
                 [bone["name"] for bone in self.model["bones"] if bone["ik"]["enabled"]]))

    def test_the_arms_carry_no_ik_and_the_legs_keep_theirs(self):
        self.assertEqual([], arm_ik_problems(self.model, ARMS),
                         "the sample's arms are declared to carry no IK at all")
        self.assertEqual([], leg_ik_problems(self.model, LEG_IK),
                         "the sample's legs are declared to keep the model's own IK (with joint limits)")
        ik_names = sorted(bone["name"] for bone in self.model["bones"] if bone["ik"]["enabled"])
        self.assertEqual(sorted(LEG_IK), ik_names,
                         "the sample's only IK bones are the two legs, actual IK bones: %r" % ik_names)
        print("[INFO] read back: arms 0 IK bones; legs %r with a joint limit on every link" % ik_names)

    def test_the_twist_bone_is_the_middle_link_of_the_arm_chain(self):
        for side in sorted(ARMS):
            names = ARMS[side]
            path = chain_up(self.model, names["wrist"], names["arm"])
            self.assertEqual([names["wrist"], names["elbow"], names["twist"], names["arm"]], path,
                             "%s: the twist bone has to be the link between the arm and the elbow" % side)
            twist = by_name(self.model)[names["twist"]]
            self.assertEqual(by_name(self.model)[names["arm"]]["index"], twist["append"]["parent"],
                             "%s: %r has to be appended from %r" % (side, names["twist"], names["arm"]))
            print("[INFO] %s chain (from the wrist up): %s | %s appended from %s, ratio %r, rotation append"
                  % (side, " <- ".join(path), names["twist"], names["arm"], twist["append"]["ratio"]))

    def test_counter_evidence_an_ik_on_the_arm_is_caught(self):
        answer = copy.deepcopy(self.model)
        bones = by_name(answer)
        bones["左腕"]["ik"]["enabled"] = True
        bones["左腕"]["ik"]["target"] = bones["左手首"]["index"]
        problems = arm_ik_problems(answer, ARMS)
        self.assertTrue(problems, "an IK on the arm stayed green: this criterion is empty")
        joined = " ".join(problems)
        self.assertIn("左腕", joined, "the red does not name the bone that grew an IK: " + joined)
        print("[INFO] counter-evidence: an IK on 左腕 -> %d red line(s): %s" % (len(problems), problems[0]))

    def test_counter_evidence_a_twist_bone_moved_out_of_the_chain_is_caught(self):
        answer = copy.deepcopy(self.model)
        bones = by_name(answer)
        bones["左ひじ"]["parent"] = bones["左腕"]["index"]
        problems = arm_shape_problems(answer, ARMS)
        self.assertTrue(problems, "an elbow re-parented onto the arm (the twist bone left the chain) stayed green")
        joined = " ".join(problems)
        self.assertIn("左ひじ", joined, "the red does not name the bone whose parent moved: " + joined)
        print("[INFO] counter-evidence: 左ひじ re-parented onto 左腕 -> %d red line(s): %s" % (len(problems), problems[0]))


class TheModelIsWrittenOutAndReadBackTest(unittest.TestCase):
    """射程：写出去再读回来这件事的两个独立声音 —— 一份刚由配方写出的 pmx，被产品的读数（inspect）与一个
    不链接产品代码的严格解析器（tools/pmx_strict_parser.py）逐骨读一遍：名字、父骨、付与亲、IK 目标与
    link 名单逐项相同，且两边都等于规格声明的那份骨架。它判不到 pmx 里那些这份判据不点名的字段（顶点、
    材质、物理段）：那些由 test_02 与 fixture-dsl 那一批判。"""

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("written-out")
        cls.code, cls.log = run_mmdm(["generate_fixtures", "--spec-dir", SPECS, "--output-dir", cls.out])
        cls.generated = os.path.join(cls.out, SAMPLE + ".pmx")

    def test_the_freshly_written_sample_reads_back_as_the_declared_skeleton(self):
        self.assertEqual(0, self.code, "the recipe did not generate:\n%s" % self.log[-2000:])
        self.assertTrue(os.path.isfile(self.generated), "the recipe wrote no " + self.generated)
        model = inspect_model(self.generated)
        self.assertEqual([], contract_problems(model),
                         "the sample the recipe just wrote does not read back as the skeleton it declares")
        print("[INFO] written out and read back: %s (%d bytes, %d bones)"
              % (self.generated, os.path.getsize(self.generated), len(model["bones"])))

    def test_the_bytes_and_the_reading_agree_bone_for_bone(self):
        self.assertEqual(0, self.code, "the recipe did not generate:\n%s" % self.log[-2000:])
        view = byte_view(strict_parse(self.generated))
        model = inspect_model(self.generated)
        self.assertEqual([], voices_disagree(model, view),
                         "the two voices (the product's reading and the byte reader) disagree about the sample")
        described = [(bone["name"], bone["parent"], bone["append_parent"], bone["ik_target"], tuple(bone["ik_links"]))
                     for bone in view]
        self.assertEqual(len(FIXTURE_BONES), len(described),
                         "the bytes hold %d bone(s), the recipe declares %d" % (len(described), len(FIXTURE_BONES)))
        print("[INFO] %d bones read twice (product + bytes): names / parents / append / ik identical" % len(described))

    def test_counter_evidence_a_moved_parent_in_the_bytes_is_caught(self):
        """反证：把写出来的 pmx 里 左ひじ 的父骨下标从 左腕捩 改成 左腕（一个字节，偏移由字节读者自己报），
        产品再读一次就跟规格声明的那份骨架对不上。"""
        self.assertEqual(0, self.code, "the recipe did not generate:\n%s" % self.log[-2000:])
        parsed = strict_parse(self.generated)
        view = byte_view(parsed)
        arm = next(bone for bone in view if bone["name"] == "左腕")
        elbow = next(bone for bone in view if bone["name"] == "左ひじ")
        self.assertNotEqual(arm["index"], elbow["parent"], "precondition: the elbow does not hang from the arm")
        offsets = {}
        for ref in parsed.refs:
            if ref.label.startswith("bones[") and ref.field == "bone.parent":
                offsets[int(ref.label[len("bones["):-1])] = ref.offset
        self.assertIn(elbow["index"], offsets, "the byte reader reports no offset for the elbow's parent field")
        data = bytearray(read_bytes(self.generated))
        at = offsets[elbow["index"]]
        self.assertEqual(elbow["parent"], data[at], "precondition: the byte at that offset is the elbow's parent index")
        data[at] = arm["index"]
        patched = os.path.join(self.out, "patched-parent.pmx")
        with open(patched, "wb") as handle:
            handle.write(bytes(data))
        problems = arm_shape_problems(inspect_model(patched), ARMS)
        self.assertTrue(problems, "a bone whose parent moved in the bytes stayed green")
        joined = " ".join(problems)
        self.assertIn("左ひじ", joined, "the red does not name the bone whose parent moved: " + joined)
        print("[INFO] counter-evidence: 左ひじ's parent index byte %d -> %r, %d red line(s): %s"
              % (at, arm["name"], len(problems), problems[0]))

    def test_counter_evidence_a_reading_that_disagrees_with_the_bytes_is_caught(self):
        """反证：答案（产品读数的一份深拷贝）里把 左ひじ 的父骨改成 左腕 -> 两个声音对不上。"""
        self.assertEqual(0, self.code, "the recipe did not generate:\n%s" % self.log[-2000:])
        view = byte_view(strict_parse(self.generated))
        model = inspect_model(self.generated)
        self.assertEqual([], voices_disagree(model, view), "precondition: the untouched pair agrees")
        answer = copy.deepcopy(model)
        bones = by_name(answer)
        bones["左ひじ"]["parent"] = bones["左腕"]["index"]
        problems = voices_disagree(answer, view)
        self.assertTrue(problems, "a reading whose parent moved stayed in agreement with the bytes")
        joined = " ".join(problems)
        self.assertIn("左ひじ", joined, "the red does not name the bone the two voices disagree about: " + joined)
        print("[INFO] counter-evidence: the reading's 左ひじ parent -> %d disagreement(s): %s" % (len(problems), problems[0]))


class TheDerivedGraphTest(unittest.TestCase):
    """射程：ik_graph_from_model 这一次的读数与它写到盘上的整张图（同一份已提交的样机）—— 约束数、每条链的
    名字与末端、每条 link 的限位，以及「图里一个手臂骨名都不出现」。它判不到产品把图装进会话那一半（那是
    窗口与结构视图的事），也判不到求解精度。"""

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(COMMITTED, SAMPLE + ".pmx")
        cls.bindings = os.path.join(scratch("graph"), SAMPLE + ".graph")
        cls.code, cls.log = run_mmdm(["ik_graph_from_model", "--model", cls.model_path, "--bindings", cls.bindings])
        cls.text = open(cls.bindings, "r", encoding="utf-8").read() if os.path.isfile(cls.bindings) else ""
        cls.model = inspect_model(cls.model_path)

    def test_the_reading_names_two_constraints_and_both_are_legs(self):
        self.assertEqual(0, self.code, "ik_graph_from_model refused the sample:\n%s" % self.log[-2000:])
        line = next((line for line in self.log.splitlines() if "ik_graph_from_model:" in line), "")
        self.assertIn("enabled_pmx_ik=%d constraints=%d" % (len(LEG_IK), len(LEG_IK)), line,
                      "the reading does not report exactly the sample's two enabled IK bones: " + line)
        for name in LEG_IK:
            self.assertIn(name, self.log, "the reading does not name the IK bone " + name)
        print("[INFO] reading: %s" % line.strip())

    def test_the_graph_file_names_the_two_leg_chains_and_no_arm_bone(self):
        self.assertEqual(0, self.code, "ik_graph_from_model refused the sample:\n%s" % self.log[-2000:])
        self.assertTrue(self.text, "the operator wrote no graph to " + self.bindings)
        forbidden = [name for side in sorted(ARMS) for name in ARMS[side].values()]
        self.assertEqual([], graph_problems(self.text, LEG_IK, forbidden),
                         "the graph this sample derives is not the two leg chains and nothing else")
        print("[INFO] graph: %d constraint(s), %d bytes, links %r"
              % (len(LEG_IK), len(self.text),
                 sorted(key for key in graph_values(self.text) if key.endswith(".limit"))))

    def test_counter_evidence_a_graph_that_names_the_arm_is_caught(self):
        self.assertTrue(self.text, "precondition: the operator wrote a graph")
        bones = by_name(self.model)
        #   图的最后一段是最后一条约束的最后一节；把那条手臂约束接在它后面（v2 的键表：每一格都要写）。
        anchor = "constraint.%d.link.%d.upper.degrees=" % (len(LEG_IK) - 1, LEG_IK[sorted(LEG_IK)[-1]]["links"] - 1)
        tail = self.text[self.text.index(anchor):].split("\n", 1)
        injected = (self.text[:self.text.index(anchor)] + tail[0] + "\n"
                    + "constraint.2.name=synthetic.arm\n"
                    + "constraint.2.end.bone=%d\n" % bones["左手首"]["index"]
                    + "constraint.2.end.name=%s\n" % "左手首"
                    + "constraint.2.goal.kind=bone\n"
                    + "constraint.2.goal.bone=%d\n" % bones["左腕"]["index"]
                    + "constraint.2.goal.bone.name=%s\n" % "左腕"
                    + "constraint.2.goal.controller=\n"
                    + "constraint.2.goal.position=0,0,0\n"
                    + "constraint.2.pole.controller=\n"
                    + "constraint.2.source=model\n"
                    + "constraint.2.iterations=40\n"
                    + "constraint.2.link.count=1\n"
                    + "constraint.2.link.0.bone=%d\n" % bones["左腕"]["index"]
                    + "constraint.2.link.0.name=%s\n" % "左腕"
                    + "constraint.2.link.0.limit=on\n"
                    + "constraint.2.link.0.lower.degrees=-180,0,0\n"
                    + "constraint.2.link.0.upper.degrees=180,0,0\n"
                    + tail[1])
        injected = injected.replace("constraint.count=%d" % len(LEG_IK), "constraint.count=3")
        forbidden = [name for side in sorted(ARMS) for name in ARMS[side].values()]
        problems = graph_problems(injected, LEG_IK, forbidden)
        self.assertTrue(problems, "a graph carrying an arm chain stayed green: this criterion is empty")
        joined = " ".join(problems)
        self.assertIn("左腕", joined, "the red does not name the arm bone that appeared in the graph: " + joined)
        print("[INFO] counter-evidence: one arm constraint injected -> %d red line(s): %s" % (len(problems), problems[0]))


class TheArmsInMikuTest(unittest.TestCase):
    """射程：miku 这一份资产（tests/ground_truth.py 的 require_miku()，缺了就红、不 skip）经产品的读数
    读出来的手臂：链上捩り骨的位置、手臂一根 IK 都没有、腿有 IK。它判不到 miku 的动作、渲染与物理；它也
    不判「所有模型的手腕链都长这样」——主语就是这一份资产。"""

    @classmethod
    def setUpClass(cls):
        cls.path = ground_truth.require_miku()
        cls.model = inspect_model(cls.path)

    def test_the_arm_chain_carries_a_twist_bone_between_the_arm_and_the_elbow(self):
        self.assertEqual([], twist_between_arm_and_elbow_problems(self.model, ARMS),
                         "miku's arm chains are declared to carry their twist bone between the arm and the elbow")
        for side in sorted(ARMS):
            names = ARMS[side]
            path = chain_up(self.model, names["wrist"], names["arm"])
            twist = path[path.index(names["arm"]) - 1]
            print("[INFO] miku %s chain (from the wrist up): %s | the twist bone %r sits between %r and %r"
                  % (side, " <- ".join(path), twist, names["arm"], path[path.index(names["arm"]) - 2]))

    def test_the_arms_carry_no_ik_at_all(self):
        self.assertEqual([], arm_ik_problems(self.model, ARMS),
                         "this model's arms are declared to carry no IK, and its legs do")
        chain_bones = sum(len(chain_up(self.model, ARMS[side]["wrist"], ARMS[side]["arm"]) or [])
                          for side in sorted(ARMS))
        print("[INFO] miku arms: 0 IK bones over %d arm chain bone(s) (both sides)" % chain_bones)

    def test_the_legs_carry_the_models_own_ik(self):
        self.assertEqual([], leg_ik_problems(self.model, MIKU_LEG_IK),
                         "miku's legs are declared to carry the model's own IK, with the joint limit on the knees")
        print("[INFO] miku legs: %r" % sorted(MIKU_LEG_IK))

    def test_counter_evidence_an_ik_on_a_miku_arm_bone_is_caught(self):
        answer = copy.deepcopy(self.model)
        bones = by_name(answer)
        bones["左ひじ"]["ik"]["enabled"] = True
        bones["左ひじ"]["ik"]["target"] = bones["左手首"]["index"]
        problems = arm_ik_problems(answer, ARMS)
        self.assertTrue(problems, "an IK on a miku arm bone stayed green: this criterion is empty")
        self.assertIn("左ひじ", " ".join(problems), "the red does not name the arm bone: " + " ".join(problems))
        print("[INFO] counter-evidence: an IK on 左ひじ -> %d red line(s): %s" % (len(problems), problems[0]))

    def test_counter_evidence_a_miku_twist_bone_out_of_the_chain_is_caught(self):
        self.assertEqual([], twist_between_arm_and_elbow_problems(self.model, ARMS),
                         "precondition: the untouched reading has the twist bone between the arm and the elbow")
        answer = copy.deepcopy(self.model)
        bones = by_name(answer)
        bones["左ひじ"]["parent"] = bones["左腕"]["index"]
        problems = twist_between_arm_and_elbow_problems(answer, ARMS)
        self.assertTrue(problems, "a miku elbow re-parented onto the arm (the twist bone left the chain) stayed green")
        joined = " ".join(problems)
        self.assertIn("左ひじ", joined, "the red does not name the bone whose parent moved: " + joined)
        self.assertIn("左腕", joined, "the red does not name the arm the twist bone vanished under: " + joined)
        print("[INFO] counter-evidence: 左ひじ re-parented onto 左腕 -> %d red line(s): %s" % (len(problems), problems[0]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
