#!/usr/bin/env python3
"""样机的**通道纪律**：模型动作与相机动作分成两个文件（plan 21.4 第 8 条 + 票 24 的更正）。

为什么需要这个文件（实测因果，不是推断）：

  * ik-toggle-off.vmd（**模型动作**里带 3 键相机段）在真实 MikuMikuDance v9.32 里**照解 IK**；
  * ikoff-nocam.vmd（只去掉那 3 键相机段，其余逐字节相同）**遵守了 IK-off**；
  => **非空的相机段让它后面的段没被读到**（骨键在相机段之前，所以照常生效）。

正确解读**不是**「MMD 有个怪癖」，而是**我们的样机生成器违反了 MMD 的用法约定**：
**相机动作与模型动作本来就是两个文件，模型动作里根本不该有相机帧**（「模型动作加相机帧无论如何
都不合理」）—— MMD 在相机段处不再往后读是**符合约定**的行为。所以本文件断言：

  1. **类**：模型动作 VMD（有骨键/形态键）**不许**有相机/光照段；相机动作 VMD（有相机键）
     **不许**有骨/形态/IK 段（合法样本：camera-only.vmd）；
  2. **声明要测某一段时**，它前面不许有别的非空非必需段（否则 MMD 读不到它，「没被读到」会
     伪装成「语义不同」）：ik-toggle-*-nocam.vmd 是这一条的正面样本；
  3. 既有 9 份混装样机（7 份老样机 + 票 16 的 IK 对照那一对）**登记为已知违规、字节冻结**
     （它们的 sha256 被 manifest 与已入库的真值 provenance 钉着 => 本轮不重造；取舍见
     assets/fixtures/README.md）。**这 9 份的名字在本文件里写死（KNOWN_VIOLATIONS），sha256 只从
     manifest 的 `pollution.frozen_sha256` 读**（票 26：写侧一改，它们的字节生成器再也重现不出来，
     「提交 == 生成器输出」这条前提不再成立 ⇒ 锚换成冻结常量；哈希只有一份来源，不许在这里另抄）。
  4. **真值直接消费过的两份样机**（ik-toggle-{on,off}-nocam.vmd）与采集现场那两份文件**逐字节相同**：
     真值「腿动 / 腿不动」对仓库样机适用，靠的就是这条字节同一性（票 26）。

**断言由生成器的声明驱动**（manifest 的 vmd_kind / tracks / measures / pollution：Fixture 显式声明
自己的类与要测的段，tracks_of() 从**实际内容**推出段清单），**不靠文件名约定** —— 所以本文件里没有
任何文件名特判。manifest 的账目再用**独立的**字节级解析器（test_02_fixtures 里那份：它不调用 C++
校验器）与实际字节交叉核对。

跑法：<python> tests/run_all.py（或 cmd /c tools\\test.bat）。
"""
import copy
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

# 独立的字节级 VMD 段解析器（票 02 的文件里那份：纯 Python 按字段宽度读，不调用 C++ 校验器）。
import test_02_fixtures as t02   # noqa: E402
import ground_truth as gt        # noqa: E402  —— 真值现场定位的**唯一**实现

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t_fixture_channel_discipline")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")
TICK = chr(96)   # README 里的行内代码标记（避免在测试文件里写裸反引号）

# VMD 各段在**文件里的先后顺序**（与 src/fixtures/fixture_specs.h 的 VmdSegment 一致）。
SEGMENT_ORDER = ("bone", "morph", "camera", "light", "ik")
# 「非必需段」：相机 / 光照 —— 它们非空就可能让 MMD 读不到其后的段。
OPTIONAL_SEGMENTS = ("camera", "light")
# 属于**模型动作**的通道：相机动作里不许出现它们。
MODEL_CHANNELS = ("bone", "morph", "ik")

# 既有混装样机 = **登记在案的已知违规 / 历史负例**（值 = 该份声明要测的段；"none" = 不是为测某段而造）。
# 它们违反「模型动作里不许有相机帧」；字节与 sha256 都被 manifest 与已入库的真值 provenance 钉着
# => 本轮选择「登记而不重造」（要不要重造由 tech lead 定，见 assets/fixtures/README.md）。
#
# **这里只写名字集合**（写死这 9 个）。哈希值一律从 manifest 的 `pollution.frozen_sha256` 读
# （票 26：唯一活副本在登记表里，测试里不许再抄一份哈希清单）。
KNOWN_VIOLATIONS = {
    "single-body-drop.vmd": "none",
    "single-joint-pendulum.vmd": "none",
    "chain-hang.vmd": "none",
    "single-leg-ik.vmd": "ik",
    "append-chain.vmd": "none",
    "collision-pair.vmd": "none",
    "pmx21-soft-body.vmd": "none",
    "ik-toggle-on.vmd": "ik",
    "ik-toggle-off.vmd": "ik",
}

# 本轮新增的样机（票面记账：**只写名字**）。哈希值不在这里写：唯一活副本是 manifest 的
# `sha256`（票 26 —— 在测试里再写死一份就是第二份活副本，改了字节要手改两处；票 25 的
# `camera-only.vmd` 正是这么飘掉的）。
# 注意与上面那 9 份的区别：这 3 份**没有** pollution 登记，生成器能逐字节重现它们。
NEW_FIXTURES = ("ik-toggle-on-nocam.vmd", "ik-toggle-off-nocam.vmd", "camera-only.vmd")

# 真值**直接消费过**的那两份仓库样机（票 26）。它们不在冻结名单里（生成器能逐字节重现它们），
# 但真值「腿动 / 腿不动」对仓库样机适用，靠的就是「仓库样机 == 采集时那份文件」这条**字节同一性**。
#
# 采集现场在仓库外（`.dsh/ground/collect2/`）。定位规则只有一份：**tests/ground_truth.py**
# （本文件原先自己写了一份 `_resolve_ground_dir()` 的副本，2026-09-28 为修「写死工作树深度」加的；
#  现在那份已删 —— 两条实现就是两次机会让它跑偏）。可用 $MMDM_GROUND_DIR 显式换现场。
GROUND_CONSUMED_REL = {
    "ik-toggle-on-nocam.vmd": ("collect2", "ikon-nocam", "ikon-nocam.vmd"),
    "ik-toggle-off-nocam.vmd": ("collect2", "ikoff-nocam", "ikoff-nocam.vmd"),
}


def require_ground_files(relative_paths):
    """采集现场的门槛：**现场整体不在 ⇒ 跳过**（绝不静默通过）；**现场在而文件不在 ⇒ 红**。

    为什么「现场在而文件不在」必须是红：这条判据比的是「仓库样机 == 真值**消费过**的那份文件」的
    **字节同一性**。文件缺了还 skip，就等于宣布「这条判据在本机不存在」——而它本来是能判的。
    返回 {名字: 绝对路径}，调用方不用自己拼路径（拼路径就是第二次实现）。
    """
    return {name: gt.require(*relative) for name, relative in relative_paths.items()}


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def vmd_model_key_counts(path):
    """VMD 骨段 / 形态段的**记录数**（直接读那两个 4 字节计数，不解码任何名字）。

    ★ 票 55b 为什么要单独有它 ★：库里有一份样机**故意**带着名字段不是合法 CP932 的记录（我们的读侧必须
    把原字节原样带走），而那种记录**也是**一条模型通道的键 ⇒ 「这份文件有没有模型通道」这件事只能问
    记录数。t02.read_vmd_names 的严格解码留给别的判据（见它的 docstring），不能拿它当这条不变量的判据：
    它会在那种记录上抛异常，而「抛异常」不是「违规」。
    """
    data = read_bytes(path)
    bone_count = int.from_bytes(data[50:54], "little")
    morph_count = int.from_bytes(data[54 + bone_count * 111:58 + bone_count * 111], "little")
    return bone_count, morph_count


def read_file_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def vmd_entries(manifest):
    return {entry["path"].rsplit("/", 1)[1]: entry
            for entry in manifest.get("fixtures", []) if entry.get("kind") == "vmd"}


def pollution_record(entry):
    """`pollution` 是「登记条目」：没申报 = 空串，申报了 = {"note","frozen_sha256"}（票 26）。"""
    pollution = entry.get("pollution", "")
    return pollution if isinstance(pollution, dict) else {}


def frozen_registry(manifest):
    """冻结样机的**冻结值**（名字 -> sha256）：**唯一活副本 = manifest 的 `pollution.frozen_sha256`**。

    本文件里只写死**名字集合**（KNOWN_VIOLATIONS，见上）；哈希值一律从这里读（票 26）。
    """
    return {name: pollution_record(entry).get("frozen_sha256", "")
            for name, entry in vmd_entries(manifest).items() if entry.get("pollution")}


def channel_problems(manifest):
    """通道纪律的**唯一判据**（纯函数：反证的用例直接喂一份被篡改的 manifest 进来验它非空）。

    输入：assets/fixtures/manifest.json 的解析结果。判据全部由 manifest 里的**声明**
    （vmd_kind / tracks / measures / pollution）驱动，不碰文件名约定。
    """
    problems = []
    registered = set()
    for name, entry in sorted(vmd_entries(manifest).items()):
        kind = entry.get("vmd_kind")
        tracks = list(entry.get("tracks", []))
        measures = entry.get("measures", "none")
        pollution = entry.get("pollution", "")
        known = KNOWN_VIOLATIONS.get(name)
        frozen_sha = pollution_record(entry).get("frozen_sha256", "")

        # 0) 段清单本身要自洽：名字认识、顺序就是文件里的先后顺序（tracks 由内容推出，不手写）
        unknown = [segment for segment in tracks if segment not in SEGMENT_ORDER]
        if unknown:
            problems.append("%s 的 tracks 里有不认识的段：%r" % (name, unknown))
        elif tracks != sorted(tracks, key=SEGMENT_ORDER.index):
            problems.append("%s 的 tracks 不是文件里的先后顺序：%r" % (name, tracks))

        # 1) 类（声明驱动）：模型动作不许有相机/光照段；相机动作不许有骨/形态/IK 段
        if kind == "model_motion":
            bad = [segment for segment in tracks if segment in OPTIONAL_SEGMENTS]
            if bad and known is None:
                problems.append(
                    "%s 声明是模型动作（vmd_kind=model_motion），却含 %s 段 —— 相机动作与模型动作在 "
                    "MMD 里是两个文件（模型动作加相机帧无论如何都不合理）；而且非空相机段会让 MMD "
                    "读不到它后面的段" % (name, "/".join(bad)))
            if not any(segment in ("bone", "morph") for segment in tracks):
                problems.append("%s 声明是模型动作，但骨键与形态键都是空的（声明与内容不符）" % name)
        elif kind == "camera_motion":
            bad = [segment for segment in tracks if segment in MODEL_CHANNELS]
            if bad:
                problems.append(
                    "%s 声明是相机动作（vmd_kind=camera_motion），却含模型通道 %s —— 相机动作里不许有"
                    "骨/形态/IK 段（那是模型动作的内容）" % (name, "/".join(bad)))
            if "camera" not in tracks:
                problems.append("%s 声明是相机动作，但一条相机键都没有（声明与内容不符）" % name)
        else:
            problems.append("%s 的 vmd_kind 不是已知的类：%r" % (name, kind))

        # 2) 声明要测某段 => 该段必须在文件里，且它**前面**不许有别的非空非必需段
        if measures != "none":
            if measures not in tracks:
                problems.append("%s 声明测 %s 段，但 tracks 里没有这个段（声明与内容不符）"
                                % (name, measures))
            elif measures in SEGMENT_ORDER:
                before = [segment for segment in SEGMENT_ORDER
                          if SEGMENT_ORDER.index(segment) < SEGMENT_ORDER.index(measures)
                          and segment in OPTIONAL_SEGMENTS and segment in tracks]
                if before and known is None:
                    problems.append(
                        "%s 声明测 %s 段，但它前面有**非空的 %s 段** —— 真实 MMD 会读不到它，"
                        "于是「没被读到」会伪装成「语义不同」"
                        % (name, measures, "/".join(before)))

        # 3) pollution 这个逃生门只对**冻结清单**开放（新样机不许写），且必须与清单一致
        if pollution:
            registered.add(name)
            if known is None:
                problems.append("%s 写了 pollution 记账，但它不在已知违规清单里 —— 新样机不许用这个"
                                "逃生门（要么修样机，要么由人显式加进 KNOWN_VIOLATIONS）" % name)
            elif known != measures:
                problems.append("%s 的 pollution 记账与清单不一致：manifest 声明 measures=%s，"
                                "清单记的是 %s" % (name, measures, known))
            if not frozen_sha:
                problems.append("%s 登记了 pollution 却没有**冻结值**（pollution.frozen_sha256 为空）——"
                                "历史负例必须按值锚定，否则字节漂移抓不到（票 26）" % name)

    # 4) 冻结清单上的每一份都必须在 manifest 里登记着（少了 = 有人改了字节又没改清单）
    missing = sorted(set(KNOWN_VIOLATIONS) - registered)
    if missing:
        problems.append("已登记为已知违规的这些文件在 manifest 里没有 pollution 记账：%s"
                        % ", ".join(missing))
    return problems


def ground_identity_problems(fixture_dir, ground_paths):
    """仓库样机 vs「采集现场真正喂给 MMD 的那份文件」的逐字节比对（纯函数：反证直接喂一份被改过的副本）。

    ground_paths: 名字 -> 采集现场的文件路径。返回问题清单（空 = 逐字节相同）。
    """
    problems = []
    for name, path in sorted(ground_paths.items()):
        repo = os.path.join(fixture_dir, name)
        if not os.path.isfile(repo):
            problems.append("仓库里没有 " + name)
            continue
        if not os.path.isfile(path):
            problems.append("找不到采集现场的文件 " + path)
            continue
        repo_bytes = read_bytes(repo)
        ground_bytes = read_bytes(path)
        if repo_bytes != ground_bytes:
            problems.append("%s 与真值消费过的那份 %s 不再逐字节相同（%d vs %d 字节）"
                            % (name, path, len(repo_bytes), len(ground_bytes)))
    return problems


def vmd_layout(data):
    """按 VMD 的分段结构算出各段的字节区间（独立实现；字段宽度与 t02.read_vmd_tracks 一致）。

    camera_end = 相机键之后的下一个字节（= light 段计数字段的起点）；
    ik_enable_offsets = IK 段里每个 enabled 字节的位置（用来证明差异只落在 IK 位上）。
    """
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + bone_count * 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + morph_count * 23

    camera_count_offset = off
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    camera_start = off
    off += camera_count * 61
    camera_end = off

    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    shadow_count = int.from_bytes(data[off:off + 4], "little")   # 本工具不写出（恒 0 键）
    off += 4 + shadow_count * 1
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    enable_offsets = []
    for _ in range(ik_count):
        off += 4 + 1                                            # frame + visible
        entries = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _ in range(entries):
            enable_offsets.append(off + 20)                     # name(15) + pad(5) + enabled(1)
            off += 21
    return {
        "bone_count": bone_count,
        "morph_count": morph_count,
        "camera_count_offset": camera_count_offset,
        "camera_count": camera_count,
        "camera_start": camera_start,
        "camera_end": camera_end,
        "light_count": light_count,
        "shadow_count": shadow_count,
        "ik_count": ik_count,
        "ik_enable_offsets": enable_offsets,
        "end": off,
        "total": len(data),
    }

class FixtureChannelDisciplineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.committed_manifest = load_json(os.path.join(COMMITTED, "manifest.json"))
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK, exist_ok=True)
        cls.fresh_dir = os.path.join(WORK, "fresh")
        proc = subprocess.run([MMDM, "generate_fixtures", "--output-dir", cls.fresh_dir],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        cls.rc = proc.returncode
        cls.log = (proc.stdout or "") + (proc.stderr or "")
        cls.fresh_manifest = load_json(os.path.join(cls.fresh_dir, "manifest.json"))

    # ---------------------------------------------------------------- 生成器侧

    def test_generator_is_green_and_logs_the_registered_violations(self):
        """生成器必须绿（rc=0、没有 [FAIL]），并把 9 份已知违规**当警告逐份记下来**。

        警告的存在本身就是证据：纪律检查真的在跑、且这 9 份真的被认成违规（而不是被静默放过）。
        """
        self.assertEqual(self.rc, 0, "generate_fixtures 退出码不为 0：" + self.log)
        self.assertNotIn("[FAIL]", self.log, self.log)
        for name in sorted(KNOWN_VIOLATIONS):
            self.assertIn("[WARN] " + name + ":", self.log,
                          "生成器没有对已知违规 %s 报警（纪律检查没跑到？）" % name)
        for line in self.log.splitlines():
            if line.startswith("[WARN] ") and "却带了" in line:
                self.assertIn("已记账的历史负例", line,
                              "纪律告警必须带上「已记账」的出处，否则读日志的人分不清是违规还是误报："
                              + line)

    # ---------------------------------------------------------------- 不变量（声明驱动）

    def test_fresh_manifest_obeys_the_channel_discipline(self):
        self.assertEqual([], channel_problems(self.fresh_manifest))

    def test_committed_manifest_obeys_the_channel_discipline(self):
        """落进仓库的那一份也要过 —— 否则「改了 assets 但没跑生成器」会漏网。"""
        self.assertEqual([], channel_problems(self.committed_manifest))

    def test_invariant_catches_one_camera_key_added_to_a_model_motion(self):
        """★ 反证（不需要重跑生成器）★：给一份**模型动作**样机加上相机段 => 判据必须红。

        这同时证明这条判据**不是空的**：干净的 manifest 过、被污染的 manifest 必然被判出来。
        """
        pristine = copy.deepcopy(self.fresh_manifest)
        self.assertEqual([], channel_problems(pristine), "先决条件：原始 manifest 必须干净")
        target = "ik-toggle-off-nocam.vmd"
        for entry in pristine["fixtures"]:
            if entry["path"].endswith("/" + target):
                self.assertEqual(["bone", "ik"], entry["tracks"])
                entry["tracks"] = ["bone", "camera", "ik"]      # 1 条相机键（cams 0 -> 1）
                entry["counts"]["camera_keys"] = 1
                entry["key_frames"]["camera"] = [0]
                break
        else:
            self.fail("manifest 里找不到 " + target)

        problems = channel_problems(pristine)
        self.assertTrue(problems, "给模型动作加了相机段，判据却没红 —— 这条不变量是空的")
        joined = " ".join(problems)
        self.assertIn(target, joined)
        self.assertIn("model_motion", joined)

    def test_invariant_catches_a_new_unregistered_violation(self):
        """反证 2：把一份已知违规的登记撤掉（模拟「新样机偷偷混装」）=> 判据必须红。"""
        tampered = copy.deepcopy(self.fresh_manifest)
        target = "ik-toggle-off.vmd"
        for entry in tampered["fixtures"]:
            if entry["path"].endswith("/" + target):
                entry["pollution"] = ""
                break
        else:
            self.fail("manifest 里找不到 " + target)
        problems = channel_problems(tampered)
        self.assertTrue(problems, "撤掉登记后判据没红 —— 逃生门是敞开的")
        self.assertIn("没有 pollution 记账", " ".join(problems))

    def test_known_violations_are_exactly_the_frozen_nine(self):
        """已知违规清单与 manifest 的登记必须**一一对应**（既不许少登记，也不许多登记）。

        名字集合在这一份用例里**写死**（就是 KNOWN_VIOLATIONS 那 9 个）；sha256 不在这里写 ——
        它只有一份来源：manifest 的 `pollution.frozen_sha256`（票 26）。
        """
        entries = vmd_entries(self.committed_manifest)
        registered = {name for name, entry in entries.items() if entry.get("pollution")}
        self.assertEqual(set(KNOWN_VIOLATIONS), registered)
        frozen = frozen_registry(self.committed_manifest)
        self.assertEqual(sorted(KNOWN_VIOLATIONS), sorted(frozen), "冻结登记必须逐份带上冻结值")
        for name in sorted(KNOWN_VIOLATIONS):
            entry = entries[name]
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertIn("camera", entry["tracks"], name + " 应当仍然含相机段（字节冻结）")
            self.assertNotIn("light", entry["tracks"], name)
            self.assertEqual(KNOWN_VIOLATIONS[name], entry["measures"], name)
            self.assertEqual(64, len(frozen[name]), name + " 的冻结 sha256 长度不对")
            self.assertTrue(pollution_record(entry).get("note"), name + " 的污染登记没有写明原因")

    # ---------------------------------------------------------------- 新样机的账目

    def test_new_fixtures_are_declared_and_accounted(self):
        """三份新样机的 manifest 账目：哈希**只从 manifest 读**，与实际字节互核（票 26：不许第二份活副本）。

        这里钉的是「manifest 的记账 == 仓库里那份字节」。这三份的**字节**本身由别处钉着：
        两份 `-nocam` 在「与真值消费过的那份文件逐字节相同」那条上（见
        test_nocam_fixtures_are_byte_identical_...），`camera-only.vmd` 在 test_02 的
        「== 当前生成器的输出」上。
        """
        entries = vmd_entries(self.committed_manifest)
        for name in NEW_FIXTURES:
            self.assertIn(name, entries, "manifest 里没有新样机 " + name)
            entry = entries[name]
            self.assertEqual("", entry["pollution"], name + " 不许写 pollution（新样机不是历史负例）")
            real_sha = sha256_of(os.path.join(COMMITTED, name))
            self.assertEqual(real_sha, entry["sha256"], name + " 的 manifest sha256 与实际字节不一致")
            self.assertEqual(["camera"] if name.startswith("camera") else ["bone", "ik"],
                             entry["tracks"], name)

        for name in ("ik-toggle-on-nocam.vmd", "ik-toggle-off-nocam.vmd"):
            entry = entries[name]
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertEqual("ik", entry["measures"], name)
            self.assertEqual(0, entry["counts"]["camera_keys"], name + " 的 cams 必须是 0")
            self.assertEqual([], entry["key_frames"]["camera"], name)
            self.assertEqual(3, entry["counts"]["ik_keys"], name)
            self.assertEqual([0, 15, 30], entry["key_frames"]["ik"], name)

        camera = entries["camera-only.vmd"]
        self.assertEqual("camera_motion", camera["vmd_kind"])
        self.assertEqual("camera", camera["measures"])
        self.assertEqual({"bone_keys": 0, "morph_keys": 0, "camera_keys": 3, "ik_keys": 0},
                         camera["counts"])
        self.assertEqual([0, 15, 30], camera["key_frames"]["camera"])

    # ---------------------------------------------------------------- 真值消费过的那两份（票 26）

    def test_nocam_fixtures_are_byte_identical_to_the_files_the_ground_truth_consumed(self):
        """ik-toggle-{on,off}-nocam.vmd 与**采集时真正喂给 MMD 的那两份文件**逐字节相同。

        为什么这条重要（票 26）：这两份仓库样机**不在**冻结名单里 —— 生成器能逐字节重现它们，所以
        「提交 == 生成器输出」会自动绿。但真值「腿动 / 腿不动」之所以能直接套到仓库样机上，靠的是
        「仓库样机 == 采集时那份文件」这条**字节同一性**：一旦有人改了生成器（例如 IK 段的形状）
        又顺手重新生成，这两份样机就会漂移，而 pollution（只登记历史负例）**抓不到** —— 那时
        「真值还适用」就是假的了。所以这里直接拿真值文件比字节。

        采集现场（.dsh/ground/collect2/）在仓库外：**整体不在 ⇒ 跳过**（并打印它找过的所有候选）；
        **现场在而这两份文件不在 ⇒ 红**（见 tests/ground_truth.py 的三条纪律）。
        """
        ground = require_ground_files(GROUND_CONSUMED_REL)
        self.assertEqual([], ground_identity_problems(COMMITTED, ground),
                         "仓库样机与真值消费过的那份文件不再逐字节相同 —— 真值对这份样机不再适用")
        # 登记表里记的 sha256 也就是那两份真值文件的 sha256（一个事实只有一份值）。
        entries = vmd_entries(self.committed_manifest)
        for name, path in sorted(ground.items()):
            self.assertEqual(sha256_of(path), entries[name]["sha256"], name + " 的 manifest 记账对不上")

    def test_the_ground_identity_check_catches_one_flipped_byte(self):
        """★ 反证 ★：副本改一个字节 ⇒ 同一性判据必须红（**不动仓库字节、也不依赖采集现场**）。

        2026-09-28 改写：旧版拿**采集现场**当被比对象 ⇒ 这条反证自己依赖采集现场在不在，
        换机器就只能跳过（反证跳过 = 那条断言没人证明它是有牙齿的）。现在改成**自给自足**：
        用仓库里的字节现造一个「采集现场」副本，任何机器上都会真的跑。
        """
        with tempfile.TemporaryDirectory() as tmp:
            synthetic = {}
            for name in GROUND_CONSUMED_REL:
                copy = os.path.join(tmp, "ground-" + name)
                shutil.copyfile(os.path.join(COMMITTED, name), copy)
                synthetic[name] = copy
            self.assertEqual([], ground_identity_problems(COMMITTED, synthetic), "先决条件：副本必须干净")
            target = "ik-toggle-on-nocam.vmd"
            mutated = bytearray(read_bytes(synthetic[target]))
            mutated[20] ^= 0x01
            with open(synthetic[target], "wb") as handle:
                handle.write(mutated)
            problems = ground_identity_problems(COMMITTED, synthetic)
            self.assertTrue(problems, "改了一个字节却没红 —— 这条字节同一性断言是空的")
            self.assertIn(target, " ".join(problems))

    def test_ground_checks_are_red_when_the_file_is_missing_and_skip_when_the_site_is_absent(self):
        """★ 反证 ★：**现场在而文件不在 ⇒ 红**；**现场整体不在 ⇒ 跳过**（理由里带全部候选）。

        这条守的是「换机器/被删文件时判据不会假装绿」——一条静默通过的判据等于没有判据。
        2026-09-29 改：旧版把「文件不在」也当成 SkipTest，于是**真值现场在、文件被删**这种最常见的
        坏环境会静默跳过；现在只有「现场整体不在」才跳过。
        """
        bogus = {name: ("definitely-not-here", name) for name in GROUND_CONSUMED_REL}
        with self.assertRaises(gt.GroundTruthBroken) as caught:
            require_ground_files(bogus)
        self.assertIn("definitely-not-here", str(caught.exception))
        # 显式指定（$MMDM_GROUND_DIR）到一个不存在的目录 ⇒ 也是红，不是 skip。
        saved = os.environ.get(gt.GROUND_DIR_ENV)
        os.environ[gt.GROUND_DIR_ENV] = os.path.join(WORK, "definitely-not-a-ground-site")
        try:
            with self.assertRaises(gt.GroundTruthBroken):
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd")
        finally:
            if saved is None:
                del os.environ[gt.GROUND_DIR_ENV]
            else:
                os.environ[gt.GROUND_DIR_ENV] = saved
        # 现场整体不在（anchor 指到一个没有 .dsh/ground 的临时树）⇒ 跳过，且理由里带候选。
        with tempfile.TemporaryDirectory() as lonely:
            with self.assertRaises(gt.GroundTruthUnavailable) as skipped:
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd", anchor=lonely)
            self.assertIn("找过的候选", str(skipped.exception))
        # 正对照：真实现场在时这两条路径必须真的解析出来（否则上面的红说明不了什么）。
        if gt.available():
            ground = require_ground_files(GROUND_CONSUMED_REL)
            self.assertEqual(sorted(ground), sorted(GROUND_CONSUMED_REL))

    # ---------------------------------------------------------------- 逐字节的单变量对照

    def test_camera_section_is_the_only_difference_for_the_nocam_pairs(self):
        """ik-toggle-{on,off}-nocam.vmd 与 ik-toggle-{on,off}.vmd 的差别**只在相机段**。

        逐字节：前缀（头 + 骨键 + 形态键）相同，相机段之后的后缀（light/shadow/ik）相同，
        差的正好是那 3 条相机键（3 x 61 = 183 字节）。
        """
        for enabled in ("on", "off"):
            with_camera = read_bytes(os.path.join(COMMITTED, "ik-toggle-%s.vmd" % enabled))
            without = read_bytes(os.path.join(COMMITTED, "ik-toggle-%s-nocam.vmd" % enabled))
            a, b = vmd_layout(with_camera), vmd_layout(without)
            self.assertEqual(3, a["camera_count"])
            self.assertEqual(0, b["camera_count"])
            self.assertEqual(a["camera_count_offset"], b["camera_count_offset"],
                             "相机段之前的布局必须一致")
            prefix = a["camera_count_offset"]
            self.assertEqual(with_camera[:prefix], without[:prefix],
                             "前缀（头 + 骨键 + 形态键）必须逐字节相同")
            self.assertEqual(with_camera[a["camera_end"]:], without[b["camera_end"]:],
                             "相机段之后的后缀（light/shadow/ik）必须逐字节相同")
            self.assertEqual(183, a["camera_end"] - a["camera_start"], "差的必须正好是 3 条相机键")
            self.assertEqual(183, len(with_camera) - len(without))
            # 4 字节的段计数在两边都存在，只是取值不同（0 vs 3）—— 实验里翻转结论的是「段里有没有键」
            self.assertEqual(3, int.from_bytes(with_camera[prefix:prefix + 4], "little"))
            self.assertEqual(0, int.from_bytes(without[prefix:prefix + 4], "little"))

    def test_nocam_pair_differs_only_in_the_ik_enable_bits(self):
        """-nocam 两份之间**只差 IK 位**（on 全 1 / off 全 0），别的字节一个都不许动。"""
        on = read_bytes(os.path.join(COMMITTED, "ik-toggle-on-nocam.vmd"))
        off = read_bytes(os.path.join(COMMITTED, "ik-toggle-off-nocam.vmd"))
        self.assertEqual(len(on), len(off), "两份 -nocam 的长度必须相同")
        layout = vmd_layout(on)
        self.assertEqual(3, layout["ik_count"])
        self.assertEqual(layout["total"], layout["end"], "VMD 必须被完整读完")
        diffs = [index for index in range(len(on)) if on[index] != off[index]]
        self.assertEqual(layout["ik_enable_offsets"], diffs,
                         "差异必须**只**落在 IK 段的 enabled 字节上")
        for index in diffs:
            self.assertEqual(1, on[index], "on 那份的 IK 位必须是 1")
            self.assertEqual(0, off[index], "off 那份的 IK 位必须是 0")

    def test_camera_only_fixture_carries_the_real_camera_keys(self):
        """相机段的测试覆盖搬到**合法文件**（camera-only.vmd）上，逐字段验一遍。

        内容与旧样机那 3 条相机键相同：稀疏帧 0/15/30、非默认距离 -40、非默认视野角 45、
        6 条插值曲线不全是默认值 —— 所以票 03/06 的逐字段断言不必再去读那些已知违规的模型动作。
        """
        path = os.path.join(COMMITTED, "camera-only.vmd")
        cameras, ik_keys, consumed, total = t02.read_vmd_tracks(path)
        self.assertEqual(consumed, total, "相机段之后的字节没有对上（VMD 没被完整读完）")
        self.assertEqual([], ik_keys, "相机动作里不该有 IK 段")
        self.assertEqual([0, 15, 30], [camera["frame"] for camera in cameras], "相机帧号不是稀疏分布")
        self.assertTrue(any(abs(camera["distance"] + 40.0) < 1e-5 for camera in cameras),
                        "没有非默认距离 -40")
        self.assertTrue(any(camera["fov"] == 45 for camera in cameras), "没有非默认视野角 45")
        self.assertGreater(len({camera["position"] for camera in cameras}), 1, "相机位置没有变化")
        self.assertGreater(len({camera["rotation"] for camera in cameras}), 1, "相机旋转没有变化")
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(camera["interp"] != default_block for camera in cameras),
                        "相机插值块全是默认值")

    # ---------------------------------------------------------------- 字节级的不变量

    def test_no_vmd_mixes_bone_keys_with_camera_keys(self):
        """不变量（**直接看字节**，不读 manifest）：两个方向都查。

          * bone_keys 非空的 VMD 不许有 camera_keys（模型动作里不该有相机帧）；
          * camera_keys 非空的 VMD 不许有骨键/形态键（相机动作里不该有模型通道）。

        既有 9 份混装样机是**登记在案的已知违规**（字节冻结），所以它们必须仍然违规 ——
        任何**新的**混装都当场失败（生成器也会拒绝产出）。
        """
        paths = sorted(glob.glob(os.path.join(COMMITTED, "*.vmd")))
        self.assertGreaterEqual(len(paths), 17)
        for path in paths:
            name = os.path.basename(path)
            cameras, ik_keys, consumed, total = t02.read_vmd_tracks(path)
            self.assertEqual(consumed, total, name + " 没有被完整读完")
            bone_keys, morph_keys = vmd_model_key_counts(path)
            has_model = bone_keys > 0 or morph_keys > 0
            if not cameras:
                continue
            if has_model:
                self.assertIn(name, KNOWN_VIOLATIONS,
                              "%s 是**新**的混装：模型动作（有骨键/形态键）里带了相机帧。"
                              "MMD 的用法约定是相机动作单独成文件；违反时生成器会拒绝产出。" % name)
            else:
                self.assertNotIn(name, KNOWN_VIOLATIONS, name + " 已经没有混装了，请从清单里删掉")
                self.assertEqual(0, bone_keys, name)
                self.assertEqual(0, morph_keys, name)
                self.assertEqual([], ik_keys, name + " 是相机动作，不该带 IK 段")

    def test_existing_camera_mixing_fixtures_are_byte_frozen(self):
        """既有 9 份的**字节**不许变：锚 = 登记表里的冻结值（`pollution.frozen_sha256`）。

        为什么不比「提交 == 当前生成器的输出」：票 24 修好相机插值块的组内字节序之后，那 9 份
        （历史负例，字节是**当时真正喂给 MMD 的字节**）生成器再也重现不出来 —— 那条判据的**前提
        本身不再成立**；重造会断掉「真值 ↔ 它当时消费的输入」这条链。所以锚换成冻结常量，
        漂移照抓（改一个字节就红），只是不再以「生成器输出」为锚。
        """
        frozen = frozen_registry(self.committed_manifest)
        self.assertEqual(sorted(KNOWN_VIOLATIONS), sorted(frozen))
        for name, expected in sorted(frozen.items()):
            self.assertEqual(expected, sha256_of(os.path.join(COMMITTED, name)),
                             name + " 的字节变了 —— 它是已定稿的历史负例（不是模板），只登记不重造")

    # ---------------------------------------------------------------- README（纪律 + 清单）

    def test_readme_documents_the_discipline_and_the_known_violations(self):
        """assets/fixtures/README.md 必须写明这条纪律、来由、以及**受影响的样机清单**。"""
        readme = read_file_text(os.path.join(COMMITTED, "README.md"))
        for fragment in ("模型动作与相机动作", "分成两个文件",
                         "混装多个待测通道，会让「没被读到」伪装成「语义不同」",
                         "测某段时必须让它前面没有别的非必需段",
                         "相机动作与模型动作本来就是两个文件，模型动作里根本不该有相机帧",
                         "camera-only.vmd", "登记而不重造"):
            self.assertIn(fragment, readme, "README 里缺这句：" + fragment)
        for name in sorted(KNOWN_VIOLATIONS):
            self.assertIn("| assets/fixtures/" + name + " |", readme, "README 的清单里没有 " + name)
            self.assertIn(TICK + "assets/fixtures/" + name + TICK, readme,
                          "README 的「已知违规清单」里没有 " + name)
        # 合法的相机动作也要在清单里、并且标成合法（不是违规）
        self.assertIn("| assets/fixtures/camera-only.vmd |", readme)
        self.assertIn("**合法**", readme)


if __name__ == "__main__":
    unittest.main(verbosity=2)
