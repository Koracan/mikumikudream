#!/usr/bin/env python3
import os
import re
import unittest

import tmp_root
import portable_support as support  # noqa: E402
from tools.package_docs import package_names  # noqa: E402

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TMP = tmp_root.tmp_dir("t379-the-artifact-claim")

CLAIM = b"TEST INJECTION"
ALLOWED = b"this export reads its own progress (a simulation of an outside world, not a normal path)"

# 产物字节里不许出现这些注入名：判的是名字的字节，不是产品里有没有那条分支。
INJECTION_NAMES = (b"MMDM_PHYSICS_NO_WRITEBACK_GATE",
                   b"MMDM_PHYSICS_CONTINUE_RESETS",
                   b"MMDM_PHYSICS_SNAPSHOT_NUDGE",
                   b"MMDM_PHYSICS_NO_INERTIA_UPDATE",
                   b"MMDM_PHYSICS_SNAPSHOT_SKIP",
                   b"MMDM_PHYSICS_SNAPSHOT_LIFECYCLE",
                   b"MMDM_BAKE_NO_NONFINITE_GATE",
                   b"MMDM_TIMELINE_WORLD_INPUT_FROM_ENV",
                   b"MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME")

KEPT_SWITCH = b"MMDM_PHYSICS_SNAPSHOT_INTERVAL"
WINDOW = 64


# $MMDM_PACK_EXE_DIR 由 mise 与打包工具共用。
PORTABLE_DIR_ENV = "MMDM_PACK_EXE_DIR"
DEFAULT_PORTABLE_DIR = os.path.join("build", "portable-build")
PAIR_FETCH = "mise run build"
PORTABLE_FETCH = "mise run portable-build"


def pair_paths():
    """$MMDM_EXE 指向其中一份，另外几份是它的兄弟。"""
    explicit = os.environ.get("MMDM_EXE")
    base = os.path.dirname(os.path.abspath(explicit)) if explicit else os.path.join(ROOT, "build")
    names = [package_names.CLI_BUILD_NAME, package_names.GUI_BUILD_NAME, package_names.LAUNCHER_BUILD_NAME]
    return [os.path.join(base, name) for name in names if name]


def portable_path():
    """便携构建那一份由 $MMDM_PACK_EXE_DIR 指出。"""
    explicit = os.environ.get(PORTABLE_DIR_ENV)
    if explicit:
        base = os.path.abspath(os.path.join(ROOT, explicit))
    else:
        base = os.path.join(ROOT, DEFAULT_PORTABLE_DIR)
    return os.path.join(base, package_names.CLI_BUILD_NAME)


def artifact_entries():
    """产物 -> [(路径, 取回命令)]；$MMDM_EXE 指着便携那份时不重复判。"""
    portable = portable_path()
    entries = [(path, PORTABLE_FETCH if path == portable else PAIR_FETCH) for path in pair_paths()]
    if portable not in [path for path, _fetch in entries]:
        entries.append((portable, PORTABLE_FETCH))
    return entries


def artifact_paths():
    return [path for path, _fetch in artifact_entries()]


def offsets_of(data, claim=CLAIM):
    return [match.start() for match in re.finditer(re.escape(claim), data)]


def claim_problems(data, label):
    found = offsets_of(data)
    if not found:
        return []
    segments = []
    for offset in found:
        start = max(0, offset - WINDOW)
        segments.append("offset %d: %r" % (offset, data[start:offset + len(CLAIM) + WINDOW]))
    return ["%s is %d byte(s) long and carries %r %d time(s): %s"
            % (label, len(data), CLAIM.decode("ascii"), len(found), "; ".join(segments))]


def name_offsets(data):
    """产物字节里每一个判过的注入名 -> [(名字, 偏移)]，按偏移排序。"""
    found = []
    for name in INJECTION_NAMES:
        found += [(name, offset) for offset in offsets_of(data, name)]
    return sorted(found, key=lambda hit: hit[1])


def name_problems(data, label):
    found = name_offsets(data)
    if not found:
        return []
    segments = []
    for name, offset in found:
        start = max(0, offset - WINDOW)
        segments.append("the switch name %s at offset %d: %r"
                        % (name.decode("ascii"), offset, data[start:offset + len(name) + WINDOW]))
    return ["%s is %d byte(s) long and carries %d judged switch name hit(s): %s"
            % (label, len(data), len(found), "; ".join(segments))]


def missing_reason(path):
    explicit = os.environ.get("MMDM_EXE")
    pack = os.environ.get(PORTABLE_DIR_ENV)
    lines = ["%s is not there: this criterion judges the bytes of the delivered artifact and no other evidence"
             % path,
             "candidates searched (in order):"]
    for number, (candidate, fetch) in enumerate(artifact_entries(), 1):
        state = "present" if os.path.isfile(candidate) else "missing; fetch back with: %s" % fetch
        lines.append("  %d) %s (%s)" % (number, candidate, state))
    lines += ["  $MMDM_EXE = %s" % (explicit if explicit else "<unset>: the tree's own build/ is used"),
              "  $%s = %s" % (PORTABLE_DIR_ENV,
                              pack if pack else "<unset>: its default %s is used" % DEFAULT_PORTABLE_DIR)]
    return "\n".join(lines)


def artifact_bytes(path):
    if not os.path.isfile(path):
        raise AssertionError(missing_reason(path))
    with open(path, "rb") as handle:
        return handle.read()


def artifacts():
    return [(path, artifact_bytes(path)) for path in artifact_paths()]


def a_copy_with(data, splice, at, tag):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "mmdm-%s-at-%d.exe" % (tag, at))
    with open(path, "wb") as handle:
        handle.write(data[:at] + splice + data[at:])
    return path


def shifted(original, at, splice):
    return sorted(hit + len(splice) if hit >= at else hit for hit in original)


def spliced_readings(data, splice, at, tag):
    path = a_copy_with(data, splice, at, tag)
    with open(path, "rb") as handle:
        copy = handle.read()
    return path, copy, offsets_of(copy)


class TheDeliveredArtifactsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        support.package_once(cls)
        cls.artifacts = artifacts()
        for path, data in cls.artifacts:
            print("[T379] the artifact under judgement: %s (%d bytes)" % (path, len(data)))

    def test_neither_delivered_artifact_carries_the_test_claim(self):
        problems = []
        for path, data in self.artifacts:
            problems += claim_problems(data, "the delivered artifact %s" % path)
        self.assertEqual(problems, [], "\n".join(problems))
        for path, data in self.artifacts:
            print("[T379] A: %d bytes of %s, not one of them says %r"
                  % (len(data), path, CLAIM.decode("ascii")))

    def test_neither_delivered_artifact_carries_a_judged_switch_name(self):
        problems = []
        for path, data in self.artifacts:
            problems += name_problems(data, "the delivered artifact %s" % path)
        self.assertEqual(problems, [], "\n".join(problems))
        for path, data in self.artifacts:
            print("[T379] A2: %d bytes of %s, not one of the %d judged switch names is among them"
                  % (len(data), path, len(INJECTION_NAMES)))


class TheCounterProofTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifacts = artifacts()

    def each_artifact(self):
        for path, data in self.artifacts:
            at = max(1, len(data) // 2)
            claimed_path, claimed, claimed_offsets = spliced_readings(data, CLAIM, at, "claim")
            allowed_path, allowed, allowed_offsets = spliced_readings(data, ALLOWED, at, "allowed")
            yield (path, data, at, claimed_path, claimed, claimed_offsets,
                   allowed_path, allowed, allowed_offsets)

    def test_a_spliced_claim_turns_the_rule_red_and_names_file_and_offset(self):
        for (path, data, at, claimed_path, claimed, claimed_offsets,
             _allowed_path, _allowed, _allowed_offsets) in self.each_artifact():
            with self.subTest(artifact=os.path.basename(path)):
                problems = claim_problems(claimed, "the doctored copy %s" % os.path.basename(claimed_path))
                self.assertTrue(problems, "a copy of %s with %r spliced in at offset %d stayed green: the rule"
                                          " does not read the bytes it says it reads" % (path, CLAIM, at))
                joined = "\n".join(problems)
                self.assertIn("offset %d:" % at, joined,
                              "the red does not name the offset the claim sits at:\n%s" % joined)
                self.assertIn("the doctored copy", joined, "the red does not name the file it read:\n%s" % joined)
                self.assertEqual(claimed_offsets,
                                 sorted(shifted(offsets_of(data), at, CLAIM) + [at]),
                                 "the doctored copy of %s does not carry the claim exactly once more, and at the"
                                 " offset the splice names (%d); the artifact's own hits are at %r"
                                 % (path, at, offsets_of(data)))
                print("[T379] B: %s (%d bytes) -> %s"
                      % (os.path.basename(claimed_path), len(claimed), problems[0][:240]))

    def test_the_same_offset_carrying_another_wording_stays_green(self):
        for (path, data, at, _claimed_path, _claimed, _claimed_offsets,
             allowed_path, allowed, allowed_offsets) in self.each_artifact():
            with self.subTest(artifact=os.path.basename(path)):
                self.assertEqual(allowed_offsets, shifted(offsets_of(data), at, ALLOWED),
                                 "a copy of %s whose offset %d carries an allowed wording changed the verdict: the"
                                 " rule judges more than the claim %r, so a product written another correct way"
                                 " would go red" % (path, at, CLAIM))
                self.assertEqual(allowed[:at], data[:at])
                self.assertEqual(allowed[at + len(ALLOWED):], data[at:])
                print("[T379] C: %s, the same offset %d carrying %r adds no hit (%d hit(s) before, %d after)"
                      % (os.path.basename(allowed_path), at, ALLOWED[:32].decode("ascii"),
                         len(offsets_of(data)), len(allowed_offsets)))

    def test_every_judged_switch_name_spliced_in_turns_the_rule_red_and_names_it(self):
        for path, data in self.artifacts:
            at = max(1, len(data) // 2)
            for name in INJECTION_NAMES:
                with self.subTest(artifact=os.path.basename(path), switch=name.decode("ascii")):
                    claimed_path, claimed = spliced_readings(data, name, at, "name-" + name.decode("ascii").lower())[:2]
                    problems = name_problems(claimed, "the doctored copy %s" % os.path.basename(claimed_path))
                    self.assertTrue(problems,
                                    "a copy of %s with %s spliced in at offset %d stayed green: the rule does not"
                                    " read the names it says it reads"
                                    % (path, name.decode("ascii"), at))
                    joined = "\n".join(problems)
                    self.assertIn(name.decode("ascii"), joined,
                                  "the red does not name the switch it found:\n%s" % joined)
                    self.assertIn("offset %d:" % at, joined,
                                  "the red does not name the offset the name sits at:\n%s" % joined)
                    self.assertIn("the doctored copy", joined, "the red does not name the file it read:\n%s" % joined)
                    self.assertEqual(offsets_of(claimed, name), [at],
                                     "the doctored copy of %s does not carry %s exactly once, at the offset the"
                                     " splice names (%d)" % (path, name.decode("ascii"), at))
                    print("[T379] B2: %s -> %s" % (os.path.basename(claimed_path), problems[0][:200]))

    def test_the_same_offset_carrying_a_kept_switch_name_stays_green(self):
        for path, data in self.artifacts:
            at = max(1, len(data) // 2)
            kept_path = a_copy_with(data, KEPT_SWITCH, at, "kept-switch")
            with open(kept_path, "rb") as handle:
                kept = handle.read()
            self.assertEqual(kept.count(KEPT_SWITCH), data.count(KEPT_SWITCH) + 1,
                             "the doctored copy of %s does not carry the kept switch name %s one more time than the"
                             " artifact does" % (path, KEPT_SWITCH.decode("ascii")))
            problems = name_problems(kept, "the doctored copy %s" % os.path.basename(kept_path))
            self.assertEqual(problems, [],
                             "a copy of %s whose offset %d carries a kept switch name went red: the rule judges more"
                             " than the judged names, so a product with a legitimate knob would go red:\n%s"
                             % (path, at, "\n".join(problems)))
            print("[T379] C2: %s, the same offset %d carrying %s adds no hit"
                  % (os.path.basename(kept_path), at, KEPT_SWITCH.decode("ascii")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
