#!/usr/bin/env python3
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

import hashing  # noqa: E402

import test_02_fixtures as t02   # noqa: E402
import ground_truth as gt        # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t_fixture_channel_discipline")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")
TICK = chr(96)

SEGMENT_ORDER = ("bone", "morph", "camera", "light", "ik")
OPTIONAL_SEGMENTS = ("camera", "light")
MODEL_CHANNELS = ("bone", "morph", "ik")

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

NEW_FIXTURES = ("ik-toggle-on-nocam.vmd", "ik-toggle-off-nocam.vmd", "camera-only.vmd")

GROUND_CONSUMED_REL = {
    "ik-toggle-on-nocam.vmd": ("collect2", "ikon-nocam", "ikon-nocam.vmd"),
    "ik-toggle-off-nocam.vmd": ("collect2", "ikoff-nocam", "ikoff-nocam.vmd"),
}


def require_ground_files(relative_paths):
    return {name: gt.require(*relative) for name, relative in relative_paths.items()}


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def vmd_model_key_counts(path):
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
    pollution = entry.get("pollution", "")
    return pollution if isinstance(pollution, dict) else {}


def frozen_registry(manifest):
    return {name: pollution_record(entry).get("frozen_sha256", "")
            for name, entry in vmd_entries(manifest).items() if entry.get("pollution")}


def channel_problems(manifest):
    problems = []
    registered = set()
    for name, entry in sorted(vmd_entries(manifest).items()):
        kind = entry.get("vmd_kind")
        tracks = list(entry.get("tracks", []))
        measures = entry.get("measures", "none")
        pollution = entry.get("pollution", "")
        known = KNOWN_VIOLATIONS.get(name)
        frozen_sha = pollution_record(entry).get("frozen_sha256", "")

        unknown = [segment for segment in tracks if segment not in SEGMENT_ORDER]
        if unknown:
            problems.append("%s 的 tracks 里有不认识的段：%r" % (name, unknown))
        elif tracks != sorted(tracks, key=SEGMENT_ORDER.index):
            problems.append("%s 的 tracks 不是文件里的先后顺序：%r" % (name, tracks))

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

    missing = sorted(set(KNOWN_VIOLATIONS) - registered)
    if missing:
        problems.append("已登记为已知违规的这些文件在 manifest 里没有 pollution 记账：%s"
                        % ", ".join(missing))
    return problems


def ground_identity_problems(fixture_dir, ground_paths):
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
    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * 1
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    enable_offsets = []
    for _ in range(ik_count):
        off += 4 + 1
        entries = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _ in range(entries):
            enable_offsets.append(off + 20)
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


    def test_generator_is_green_and_logs_the_registered_violations(self):
        self.assertEqual(self.rc, 0, "generate_fixtures 退出码不为 0：" + self.log)
        self.assertNotIn("[FAIL]", self.log, self.log)
        for name in sorted(KNOWN_VIOLATIONS):
            self.assertIn("[WARN] " + name + ":", self.log,
                          "生成器没有对已知违规 %s 报警（纪律检查没跑到？）" % name)
        for line in self.log.splitlines():
            if line.startswith("[WARN] ") and "declares model motion, but carries" in line:
                self.assertIn("(registered historical violation:", line,
                              "纪律告警必须带上「已记账」的出处，否则读日志的人分不清是违规还是误报："
                              + line)


    def test_fresh_manifest_obeys_the_channel_discipline(self):
        self.assertEqual([], channel_problems(self.fresh_manifest))

    def test_committed_manifest_obeys_the_channel_discipline(self):
        self.assertEqual([], channel_problems(self.committed_manifest))

    def test_invariant_catches_one_camera_key_added_to_a_model_motion(self):
        pristine = copy.deepcopy(self.fresh_manifest)
        self.assertEqual([], channel_problems(pristine), "precondition: the original manifest has to be clean")
        target = "ik-toggle-off-nocam.vmd"
        for entry in pristine["fixtures"]:
            if entry["path"].endswith("/" + target):
                self.assertEqual(["bone", "ik"], entry["tracks"])
                entry["tracks"] = ["bone", "camera", "ik"]
                entry["counts"]["camera_keys"] = 1
                entry["key_frames"]["camera"] = [0]
                break
        else:
            self.fail("manifest 里找不到 " + target)

        problems = channel_problems(pristine)
        self.assertTrue(problems, "a camera section was added to the model motion and the criterion did not go red -- this invariant is empty")
        joined = " ".join(problems)
        self.assertIn(target, joined)
        self.assertIn("model_motion", joined)

    def test_invariant_catches_a_new_unregistered_violation(self):
        tampered = copy.deepcopy(self.fresh_manifest)
        target = "ik-toggle-off.vmd"
        for entry in tampered["fixtures"]:
            if entry["path"].endswith("/" + target):
                entry["pollution"] = ""
                break
        else:
            self.fail("manifest 里找不到 " + target)
        problems = channel_problems(tampered)
        self.assertTrue(problems, "after removing the registration the criterion did not go red -- the escape hatch is open")
        self.assertIn("没有 pollution 记账", " ".join(problems))

    def test_known_violations_are_exactly_the_frozen_nine(self):
        entries = vmd_entries(self.committed_manifest)
        registered = {name for name, entry in entries.items() if entry.get("pollution")}
        self.assertEqual(set(KNOWN_VIOLATIONS), registered)
        frozen = frozen_registry(self.committed_manifest)
        self.assertEqual(sorted(KNOWN_VIOLATIONS), sorted(frozen), "a frozen registration has to carry the frozen value entry by entry")
        for name in sorted(KNOWN_VIOLATIONS):
            entry = entries[name]
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertIn("camera", entry["tracks"], name + " 应当仍然含相机段（字节冻结）")
            self.assertNotIn("light", entry["tracks"], name)
            self.assertEqual(KNOWN_VIOLATIONS[name], entry["measures"], name)
            self.assertEqual(64, len(frozen[name]), name + " 的冻结 sha256 长度不对")
            self.assertTrue(pollution_record(entry).get("note"), name + " 的污染登记没有写明原因")


    def test_new_fixtures_are_declared_and_accounted(self):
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


    def test_nocam_fixtures_are_byte_identical_to_the_files_the_ground_truth_consumed(self):
        ground = require_ground_files(GROUND_CONSUMED_REL)
        self.assertEqual([], ground_identity_problems(COMMITTED, ground),
                         "the repository sample model and the file the ground truth consumed are no longer byte-for-byte identical -- the ground truth no longer applies to this sample")
        entries = vmd_entries(self.committed_manifest)
        for name, path in sorted(ground.items()):
            self.assertEqual(sha256_of(path), entries[name]["sha256"], name + " 的 manifest 记账对不上")

    def test_the_ground_identity_check_catches_one_flipped_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            synthetic = {}
            for name in GROUND_CONSUMED_REL:
                copy = os.path.join(tmp, "ground-" + name)
                shutil.copyfile(os.path.join(COMMITTED, name), copy)
                synthetic[name] = copy
            self.assertEqual([], ground_identity_problems(COMMITTED, synthetic), "precondition: the copy has to be clean")
            target = "ik-toggle-on-nocam.vmd"
            mutated = bytearray(read_bytes(synthetic[target]))
            mutated[20] ^= 0x01
            with open(synthetic[target], "wb") as handle:
                handle.write(mutated)
            problems = ground_identity_problems(COMMITTED, synthetic)
            self.assertTrue(problems, "one byte was changed and it did not go red -- this byte-identity assertion is empty")
            self.assertIn(target, " ".join(problems))

    def test_ground_checks_are_red_when_the_file_is_missing_and_skip_when_the_site_is_absent(self):
        bogus = {name: ("definitely-not-here", name) for name in GROUND_CONSUMED_REL}
        with self.assertRaises(gt.GroundTruthBroken) as caught:
            require_ground_files(bogus)
        self.assertIn("definitely-not-here", str(caught.exception))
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
        with tempfile.TemporaryDirectory() as lonely:
            with self.assertRaises(gt.GroundTruthUnavailable) as skipped:
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd", anchor=lonely)
            self.assertIn("candidates searched", str(skipped.exception))
        if gt.available():
            ground = require_ground_files(GROUND_CONSUMED_REL)
            self.assertEqual(sorted(ground), sorted(GROUND_CONSUMED_REL))


    def test_camera_section_is_the_only_difference_for_the_nocam_pairs(self):
        for enabled in ("on", "off"):
            with_camera = read_bytes(os.path.join(COMMITTED, "ik-toggle-%s.vmd" % enabled))
            without = read_bytes(os.path.join(COMMITTED, "ik-toggle-%s-nocam.vmd" % enabled))
            a, b = vmd_layout(with_camera), vmd_layout(without)
            self.assertEqual(3, a["camera_count"])
            self.assertEqual(0, b["camera_count"])
            self.assertEqual(a["camera_count_offset"], b["camera_count_offset"],
                             "the layout before the camera section has to agree")
            prefix = a["camera_count_offset"]
            self.assertEqual(with_camera[:prefix], without[:prefix],
                             "the prefix (header + bone keys + morph keys) has to be byte-for-byte identical")
            self.assertEqual(with_camera[a["camera_end"]:], without[b["camera_end"]:],
                             "the suffix after the camera section (light/shadow/ik) has to be byte-for-byte identical")
            self.assertEqual(183, a["camera_end"] - a["camera_start"], "the difference has to be exactly the 3 camera keys")
            self.assertEqual(183, len(with_camera) - len(without))
            self.assertEqual(3, int.from_bytes(with_camera[prefix:prefix + 4], "little"))
            self.assertEqual(0, int.from_bytes(without[prefix:prefix + 4], "little"))

    def test_nocam_pair_differs_only_in_the_ik_enable_bits(self):
        on = read_bytes(os.path.join(COMMITTED, "ik-toggle-on-nocam.vmd"))
        off = read_bytes(os.path.join(COMMITTED, "ik-toggle-off-nocam.vmd"))
        self.assertEqual(len(on), len(off), "the two -nocam files have to have the same length")
        layout = vmd_layout(on)
        self.assertEqual(3, layout["ik_count"])
        self.assertEqual(layout["total"], layout["end"], "the VMD has to be read to the end")
        diffs = [index for index in range(len(on)) if on[index] != off[index]]
        self.assertEqual(layout["ik_enable_offsets"], diffs,
                         "the difference must land **only** on the enabled byte of the IK section")
        for index in diffs:
            self.assertEqual(1, on[index], "the IK bit of the on copy has to be 1")
            self.assertEqual(0, off[index], "the IK bit of the off copy has to be 0")

    def test_camera_only_fixture_carries_the_real_camera_keys(self):
        path = os.path.join(COMMITTED, "camera-only.vmd")
        cameras, ik_keys, consumed, total = t02.read_vmd_tracks(path)
        self.assertEqual(consumed, total, "the bytes after the camera section do not line up (the VMD was not read to the end)")
        self.assertEqual([], ik_keys, "a camera motion should hold no IK section")
        self.assertEqual([0, 15, 30], [camera["frame"] for camera in cameras], "the camera frame numbers are not a sparse distribution")
        self.assertTrue(any(abs(camera["distance"] + 40.0) < 1e-5 for camera in cameras),
                        "there is no non-default distance -40")
        self.assertTrue(any(camera["fov"] == 45 for camera in cameras), "there is no non-default field of view 45")
        self.assertGreater(len({camera["position"] for camera in cameras}), 1, "the camera position did not change")
        self.assertGreater(len({camera["rotation"] for camera in cameras}), 1, "the camera rotation did not change")
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(camera["interp"] != default_block for camera in cameras),
                        "the camera interpolation block is all default values")


    def test_no_vmd_mixes_bone_keys_with_camera_keys(self):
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
        frozen = frozen_registry(self.committed_manifest)
        self.assertEqual(sorted(KNOWN_VIOLATIONS), sorted(frozen))
        for name, expected in sorted(frozen.items()):
            self.assertEqual(expected, sha256_of(os.path.join(COMMITTED, name)),
                             name + " 的字节变了 —— 它是已定稿的历史负例（不是模板），只登记不重造")


    def test_readme_documents_the_discipline_and_the_known_violations(self):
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
        self.assertIn("| assets/fixtures/camera-only.vmd |", readme)
        self.assertIn("**合法**", readme)


if __name__ == "__main__":
    unittest.main(verbosity=2)
