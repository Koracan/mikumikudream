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
     assets/fixtures/README.md）。

**断言由生成器的声明驱动**（manifest 的 vmd_kind / tracks / measures / pollution：Fixture 显式声明
自己的类与要测的段，tracks_of() 从**实际内容**推出段清单），**不靠文件名约定** —— 所以本文件里没有
任何文件名特判。manifest 的账目再用**独立的**字节级解析器（test_02_fixtures 里那份：它不调用 C++
校验器）与实际字节交叉核对。

跑法：<python> tests/run_all.py（或 cmd /c tools\\test.bat）。
"""
import copy
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# 独立的字节级 VMD 段解析器（票 02 的文件里那份：纯 Python 按字段宽度读，不调用 C++ 校验器）。
import test_02_fixtures as t02   # noqa: E402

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

# 既有混装样机 = **登记在案的已知违规**（值 = 该份声明要测的段；"none" = 不是为测某段而造）。
# 它们违反「模型动作里不许有相机帧」；字节与 sha256 都被 manifest 与已入库的真值 provenance 钉着
# => 本轮选择「登记而不重造」（要不要重造由 tech lead 定，见 assets/fixtures/README.md）。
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

# 这 9 份的**字节**不许变（票面记账；生成器改造前后逐字节相同）。
FROZEN_SHA256 = {
    "single-body-drop.vmd": "2b453164b15c39cdf274f1aec16fe5c0de7d3f45d1483bfe9f2a1d46c29387f2",
    "single-joint-pendulum.vmd": "2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25",
    "chain-hang.vmd": "6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de",
    "single-leg-ik.vmd": "b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7",
    "append-chain.vmd": "d7db00874751b8ae0cecdaa9b84d38667d10b4347fe084116ab13feb3561e7fc",
    "collision-pair.vmd": "f667e3675128d6918b14ffb0dd535ba68dc91c5a6f9aafc4412aa4df8d7c66c3",
    "pmx21-soft-body.vmd": "edfbb15d7b3636e02efadaaaab9e2f2c9267dcf1afabf29e4f62128bc60d5e7d",
    "ik-toggle-on.vmd": "ef6ca6894900d423e8610425ba199b57cd3df2edf1965d4976136c517f2cb90a",
    "ik-toggle-off.vmd": "1c531c5b612d98ebd193f1a3800d73408a62d9bd3642090c7e25d7337d957799",
}

# 本轮新增的三份（票面记账：名字 + sha256）。manifest 里的 sha256 必须等于实际字节，也等于这里。
NEW_FIXTURES = {
    "ik-toggle-on-nocam.vmd": "996e163ece356f12e553fe6303ce300c3ac7fd267ae63328a1dda7c3270b3a5c",
    "ik-toggle-off-nocam.vmd": "aabae791aaf44fdc0e8ef2e80a8670988ac76c6f7ac801a3872ecda81707d4ea",
    "camera-only.vmd": "5d7d9827dd0dbd0158c4025912e25ca083c719393313ec24e2473b63e5523990",
}


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_file_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def sha256_of(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def vmd_entries(manifest):
    return {entry["path"].rsplit("/", 1)[1]: entry
            for entry in manifest.get("fixtures", []) if entry.get("kind") == "vmd"}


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

    # 4) 冻结清单上的每一份都必须在 manifest 里登记着（少了 = 有人改了字节又没改清单）
    missing = sorted(set(KNOWN_VIOLATIONS) - registered)
    if missing:
        problems.append("已登记为已知违规的这些文件在 manifest 里没有 pollution 记账：%s"
                        % ", ".join(missing))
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
        """已知违规清单与 manifest 的登记必须**一一对应**（既不许少登记，也不许多登记）。"""
        entries = vmd_entries(self.committed_manifest)
        registered = {name for name, entry in entries.items() if entry.get("pollution")}
        self.assertEqual(set(KNOWN_VIOLATIONS), registered)
        for name in sorted(KNOWN_VIOLATIONS):
            entry = entries[name]
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertIn("camera", entry["tracks"], name + " 应当仍然含相机段（字节冻结）")
            self.assertNotIn("light", entry["tracks"], name)
            self.assertEqual(KNOWN_VIOLATIONS[name], entry["measures"], name)

    # ---------------------------------------------------------------- 新样机的账目

    def test_new_fixtures_are_declared_and_accounted(self):
        """三份新样机的 manifest 账目 + sha256（既与字节一致，也与票面记账一致）。"""
        entries = vmd_entries(self.committed_manifest)
        for name, expected_sha in NEW_FIXTURES.items():
            self.assertIn(name, entries, "manifest 里没有新样机 " + name)
            entry = entries[name]
            self.assertEqual("", entry["pollution"], name + " 不许写 pollution（新样机不是历史负例）")
            real_sha = sha256_of(os.path.join(COMMITTED, name))
            self.assertEqual(expected_sha, real_sha, name + " 的字节与票面记账不一致")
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
            names = t02.read_vmd_names(path)
            has_model = bool(names["bones"]) or bool(names["morphs"])
            if not cameras:
                continue
            if has_model:
                self.assertIn(name, KNOWN_VIOLATIONS,
                              "%s 是**新**的混装：模型动作（有骨键/形态键）里带了相机帧。"
                              "MMD 的用法约定是相机动作单独成文件；违反时生成器会拒绝产出。" % name)
            else:
                self.assertNotIn(name, KNOWN_VIOLATIONS, name + " 已经没有混装了，请从清单里删掉")
                self.assertEqual([], names["bones"], name)
                self.assertEqual([], names["morphs"], name)
                self.assertEqual([], ik_keys, name + " 是相机动作，不该带 IK 段")

    def test_existing_camera_mixing_fixtures_are_byte_frozen(self):
        """既有 9 份的**字节**不许变（manifest 与已入库的真值 provenance 都钉着它们的 sha256）。"""
        for name, expected in sorted(FROZEN_SHA256.items()):
            self.assertEqual(expected, sha256_of(os.path.join(COMMITTED, name)),
                             name + " 的字节变了 —— 它是已定稿的历史负例，本轮只登记不重造")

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
