#!/usr/bin/env python3
import contextlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import ground_truth as gt   # noqa: E402
import dsh_root             # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.environ.get("MMDM_IO_SELFTEST") or os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t50")

LAMB_LONG_BYTES = 1718144
LAMB_LONG_SHA256 = "90d012e94a8879c77bdc93c63a5dd4ab83f8325325e4666e9147c13a9832e0e2"
LAMB_LONG_BONE_KEYS = 15037
LAMB_LONG_BONE_TRACKS = 219
LAMB_LONG_MORPH_KEYS = 2129
LAMB_LONG_MORPH_TRACKS = 98
LAMB_LONG_CAMERA_KEYS = 0
LAMB_LONG_IK_KEYS = 0
LAMB_LONG_MAX_FRAME = 7191
LAMB_LONG_FPS = 30
LAMB_LONG_TARGET_MODEL = "真田幸村没第二ver.1."
LAMB_LONG_NONCANONICAL_BLOCKS = 15037
LAMB_LONG_ILLEGAL_NAMES = 0

LAMB_SHORT_BYTES = 1718255
LAMB_SHORT_SHA256 = "98934aac5067f815e7b46cc5aaab36e846c4064e2ea6171cae969c6cb3ee36b9"
LAMB_SHORT_BONE_KEYS = 15038

# VMD 的定长布局（同 src/io/vmd_file.cpp 的常量）
VMD_HEADER = 50
BONE_STRIDE, MORPH_STRIDE, CAMERA_STRIDE, LIGHT_STRIDE, SELF_SHADOW_STRIDE = 111, 23, 61, 28, 9
NAME_FIELD = 15
BONE_BLOCK_OFFSET = 47
INTERPOLATION_SIZE = 64


@contextlib.contextmanager
def env(**values):
    saved = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def tmp_path(*parts):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, *parts)


sha256_of = hashing.sha256_file


def git_ignores(relpath):
    try:
        done = subprocess.run(["git", "check-ignore", "-q", relpath], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "git cannot run (%s) -- it cannot be proven that the file is ignored, and that must be proven" % exc
    if done.returncode == 0:
        return True, "git check-ignore recognizes it"
    if done.returncode == 1:
        return False, "git check-ignore does not recognize it (returncode=1 = not ignored by any rule)"
    return False, "git check-ignore exited abnormally rc=%d: %s" % (done.returncode, done.stderr.strip())


def run_mmdm(*args, timeout=900):
    if not os.path.isfile(MMDM):
        raise AssertionError("missing mmdm.exe (point $MMDM_EXE at the main checkout's copy, or run "
                             "mise run build first): %s" % MMDM)
    return subprocess.run([MMDM] + list(args), cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def run_io_selftest(path, tag):
    if not os.path.isfile(IO_SELFTEST):
        raise AssertionError("missing mmdm_io_selftest.exe (the only entry point to the file-level reader; point $MMDM_IO_SELFTEST at "
                             "the main checkout's copy, or run mise run build first): %s" % IO_SELFTEST)
    out_dir = tmp_path("io-selftest-" + tag)
    os.makedirs(out_dir, exist_ok=True)
    return subprocess.run([IO_SELFTEST, out_dir, path], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)


def motion_summary(info):
    return ("bone %d frame keys / %d tracks, morph %d frame keys / %d tracks, camera %d, IK %d, last frame %d, fps %s, target=%r"
            % (info["bone_keyframe_count"], info["bone_track_count"], info["morph_keyframe_count"],
               info["morph_track_count"], info["camera_keyframe_count"], info["ik_track_count"],
               info["max_frame"], info["preferred_fps"], info["target_model_name"]))


def inspect_json(motion):
    done = run_mmdm("inspect", "--model", MODEL, "--motion", motion, "--format", "json")
    if done.returncode != 0:
        raise AssertionError("inspect cannot read %s (rc=%d):\n%s\n%s"
                             % (motion, done.returncode, done.stdout[-2000:], done.stderr[-2000:]))
    return json.loads(done.stdout)


def canonical_interpolation_block(block):
    if len(block) != INTERPOLATION_SIZE:
        raise AssertionError("the interpolation block must be %d bytes, got %d" % (INTERPOLATION_SIZE, len(block)))
    curves = [tuple(block[ch * 16 + k] for k in (0, 4, 8, 12)) for ch in range(4)]
    xx1, yx1, zx1, rx1 = (curve[0] for curve in curves)
    xy1, yy1, zy1, ry1 = (curve[1] for curve in curves)
    xx2, yx2, zx2, rx2 = (curve[2] for curve in curves)
    xy2, yy2, zy2, ry2 = (curve[3] for curve in curves)
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = []
    for row in rows:
        out.extend(row)
    return bytes(out)


def canonical_name_field(field):
    text = field.split(b"\x00")[0]
    try:
        text.decode("cp932")
    except UnicodeDecodeError:
        return False
    return not field[len(text) + 1:].strip(b"\x00")


def read_vmd_structure(path):
    data = open(path, "rb").read()
    result = {"bytes": len(data), "sha256": hashing.sha256_bytes(data)}
    off = VMD_HEADER
    counts, with_records, empty_sections, missing = {}, [], [], []
    noncanonical = illegal = 0
    frames = []
    for name, stride in (("bone", BONE_STRIDE), ("morph", MORPH_STRIDE), ("camera", CAMERA_STRIDE),
                         ("light", LIGHT_STRIDE), ("self_shadow", SELF_SHADOW_STRIDE)):
        if off + 4 > len(data):
            missing.extend([name, "ik"])
            break
        count = struct.unpack_from("<i", data, off)[0]
        off += 4
        counts[name] = count
        if count:
            with_records.append(name)
        else:
            empty_sections.append(name)
        if name == "bone":
            for _ in range(count):
                record = data[off:off + BONE_STRIDE]
                if not canonical_name_field(record[:NAME_FIELD]):
                    illegal += 1
                if canonical_interpolation_block(
                        record[BONE_BLOCK_OFFSET:BONE_BLOCK_OFFSET + INTERPOLATION_SIZE]) != \
                        record[BONE_BLOCK_OFFSET:BONE_BLOCK_OFFSET + INTERPOLATION_SIZE]:
                    noncanonical += 1
                frames.append(struct.unpack_from("<i", record, NAME_FIELD)[0])
                off += BONE_STRIDE
        elif name == "morph":
            for _ in range(count):
                if not canonical_name_field(data[off:off + NAME_FIELD]):
                    illegal += 1
                off += MORPH_STRIDE
        else:
            off += count * stride
    else:
        if off + 4 > len(data):
            missing.append("ik")
        else:
            count = struct.unpack_from("<i", data, off)[0]
            off += 4
            counts["ik"] = count
            if count:
                with_records.append("ik")
            else:
                empty_sections.append("ik")
    result["section_counts"] = counts
    result["sections_with_records"] = with_records
    result["sections_declared_empty"] = empty_sections
    result["sections_missing"] = missing
    result["consumed"] = off
    result["bytes_left"] = len(data) - off
    result["noncanonical_interpolation_blocks"] = noncanonical
    result["illegal_name_fields"] = illegal
    result["bone_frames"] = (min(frames), max(frames)) if frames else None
    return result


def first_bone_blocks(path, count):
    data = open(path, "rb").read()
    total = struct.unpack_from("<i", data, VMD_HEADER)[0]
    blocks = []
    for index in range(min(count, total)):
        start = VMD_HEADER + 4 + index * BONE_STRIDE + BONE_BLOCK_OFFSET
        blocks.append(data[start:start + INTERPOLATION_SIZE])
    return blocks


class TheStandardMotionIsRequiredNotSkippedTest(unittest.TestCase):
    def test_the_missing_asset_error_is_a_failure_not_a_skip(self):
        self.assertTrue(issubclass(gt.RequiredAssetMissing, AssertionError),
                        "a missing asset must be an AssertionError (one failure), not some kind of warning")
        self.assertFalse(issubclass(gt.RequiredAssetMissing, unittest.SkipTest),
                         "a missing asset **must not** be a SkipTest -- that would be a skip, and this one is forbidden by name")

    def test_explicit_file_that_is_wrong_turns_red_with_both_urls(self):
        bogus = tmp_path("no-such-lamb.vmd")
        with env(**{gt.LAMB_FILE_ENV: bogus}):
            with self.assertRaises(gt.RequiredAssetMissing) as caught:
                gt.require_lamb()
        message = str(caught.exception)
        self.assertIn(gt.LAMB_FILE_ENV, message)
        self.assertIn(bogus, message)
        self.assertIn("explicitly given but not there", message)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message, "the red text must carry the download entry point")
        self.assertIn(gt.LAMB_PASSWORD_URL, message, "the red text must name **the video the password is in**")
        self.assertIn("how to complete it", message)
        self.assertIn("why it does not skip like the other assets", message)
        self.assertIn("->", message, "it has to list the candidates searched")

    def test_explicit_directory_that_is_wrong_turns_red_and_does_not_fall_through(self):
        empty = tempfile.mkdtemp(prefix="t50-lamb-empty-")
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        with env(**{gt.LAMB_FILE_ENV: None, gt.LAMB_DIR_ENV: empty}):
            self.assertIsNone(gt.lamb_path(),
                              "when there is no lamb-long.vmd in the explicitly given directory, lamb_path() must return None (no fallback)")
            with self.assertRaises(gt.RequiredAssetMissing) as caught:
                gt.require_lamb()
        message = str(caught.exception)
        self.assertIn(gt.LAMB_DIR_ENV, message)
        self.assertIn("explicitly given but not there", message)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message)
        self.assertIn(gt.LAMB_PASSWORD_URL, message)

    def test_no_override_and_no_candidate_turns_red_with_both_urls_and_every_candidate(self):
        lonely = tempfile.mkdtemp(prefix="t50-lamb-lonely-")
        self.addCleanup(shutil.rmtree, lonely, ignore_errors=True)
        with env(**{gt.LAMB_FILE_ENV: None, gt.LAMB_DIR_ENV: None, dsh_root.MAIN_ROOT_ENV: None}):
            with mock.patch.object(gt, "ANCESTOR_LOOKUPS", 0):
                with self.assertRaises(gt.RequiredAssetMissing) as caught:
                    gt.require_lamb(anchor=lonely)
                candidates = gt.lamb_candidates(anchor=lonely)
        message = str(caught.exception)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message)
        self.assertIn(gt.LAMB_PASSWORD_URL, message)
        self.assertIn("how to complete it", message)
        self.assertIn("why it does not skip like the other assets", message)
        self.assertIn("lamb-long.vmd", message)
        self.assertGreaterEqual(message.count("->"), 1, "it must list the candidates it looked at")
        for _label, path in candidates:
            self.assertIn(path, message, "the candidate table is missing: %s" % path)

    def test_the_standard_motion_cannot_be_committed(self):
        for name in ("lamb-long.vmd", "Read me.txt", gt.LAMB_SHORT_VARIANT_NAME):
            relpath = os.path.join(".dsh", "lamb", name)
            ignored, why = git_ignores(relpath)
            self.assertTrue(ignored,
                            "%s must be git-ignored (%s). This motion must not be archived (the distribution terms do not allow redistribution), "
                            "committing it = violating the license. Check that the .dsh rule in .gitignore is still there." % (relpath, why))


def copy_a_repo_shaped_tree_out_of_the_repo(destination):
    tests_dir = os.path.join(destination, "tests")
    tools_dir = os.path.join(destination, "tools")
    os.makedirs(tests_dir, exist_ok=True)
    os.makedirs(tools_dir, exist_ok=True)
    for name in sorted(os.listdir(HERE)):
        if name.endswith(".py"):
            shutil.copyfile(os.path.join(HERE, name), os.path.join(tests_dir, name))
    for name in ("dsh_root.py", "hashing.py"):
        shutil.copyfile(os.path.join(ROOT, "tools", name), os.path.join(tools_dir, name))
    return tests_dir


class TheMissingWitnessSimulationIsRedTest(unittest.TestCase):
    CHILD_CASE = "test_50_lamb_witness.TheLambMotionIsReadTest"

    def test_a_copied_tree_outside_the_repo_with_a_bogus_override_is_red(self):
        tmp = tempfile.mkdtemp(prefix="t50-lamb-sim-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        tests_dir = copy_a_repo_shaped_tree_out_of_the_repo(tmp)
        bogus = os.path.join(tmp, "no-such-lamb.vmd")
        child_env = dict(os.environ)
        for name in (gt.LAMB_DIR_ENV, dsh_root.MAIN_ROOT_ENV):
            child_env.pop(name, None)
        child_env[gt.LAMB_FILE_ENV] = bogus
        done = subprocess.run([sys.executable, "-m", "unittest", "-v", self.CHILD_CASE],
                              cwd=tests_dir, env=child_env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=1200)
        output = (done.stdout or "") + (done.stderr or "")
        with env(**{gt.LAMB_FILE_ENV: bogus, gt.LAMB_DIR_ENV: None, dsh_root.MAIN_ROOT_ENV: None}):
            candidates = gt.lamb_candidates(anchor=tmp)
        self.assertNotEqual(done.returncode, 0,
                            "the absence simulation must be a **failure** (rc != 0), the actual rc=0:\n" + output)
        self.assertIn("FAILED (", output, "red should be a unittest failure/error, not a skip:\n" + output)
        self.assertNotIn("OK (skipped", output, "a missing standard action must **not** be skipped:\n" + output)
        self.assertNotIn("SkipTest", output, "a missing standard action must **not** be skipped:\n" + output)
        self.assertIn("RequiredAssetMissing", output, "the type of red must be RequiredAssetMissing:\n" + output)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, output, "if red, it must carry the download entry point:\n" + output)
        self.assertIn(gt.LAMB_PASSWORD_URL, output, "if red, it must carry **the video the password is in**:\n" + output)
        self.assertIn("how to complete it", output, "the red has to say how to complete it:\n" + output)
        self.assertIn("why it does not skip like the other assets", output, "the red has to say why it does not skip:\n" + output)
        self.assertIn(bogus, output, "if red, it must name that explicitly given path:\n" + output)
        self.assertGreaterEqual(output.count("->"), len(candidates),
                                "the candidate table must be complete line by line (%d entries):\n%s" % (len(candidates), output))
        for _label, path in candidates:
            self.assertIn(path, output, "the candidate table is missing %s:\n%s" % (path, output))


class TheLambMotionIsReadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.motion = gt.require_lamb()
        cls.structure = read_vmd_structure(cls.motion)
        cls.document = inspect_json(cls.motion)
        cls.info = cls.document["models"][0]["motion"]
        cls.warning_codes = [warning["code"] for warning in cls.document.get("warnings", [])]
        print("[t50] lamb = %s" % cls.motion)
        print("[t50] record counts (our reader):" + motion_summary(cls.info))
        print("[t50] sections (independent byte walk): with records %s; declared empty %s; ★ the missing section counts %s ★; "
              "noncanonical interpolation blocks %d; illegal name fields %d; %d bytes left at the end"
              % (cls.structure["sections_with_records"], cls.structure["sections_declared_empty"],
                 cls.structure["sections_missing"],
                 cls.structure["noncanonical_interpolation_blocks"],
                 cls.structure["illegal_name_fields"], cls.structure["bytes_left"]))

    def test_the_file_is_the_recorded_one(self):
        self.assertEqual(self.structure["bytes"], LAMB_LONG_BYTES,
                         "the byte count of this lamb is not the recorded one: %s" % self.motion)
        self.assertEqual(self.structure["sha256"], LAMB_LONG_SHA256,
                         "this lamb is not the one the case recorded (swapping the file must turn red): wanted %s, got %s (%s)"
                         % (LAMB_LONG_SHA256, self.structure["sha256"], self.motion))
        self.assertEqual(sha256_of(self.motion), LAMB_LONG_SHA256, "the sha256 cross-check above does not agree")

    def test_the_reader_reports_the_recorded_record_counts(self):
        for label, got, want in (("bone_keyframe_count", self.info["bone_keyframe_count"], LAMB_LONG_BONE_KEYS),
                                 ("bone_track_count", self.info["bone_track_count"], LAMB_LONG_BONE_TRACKS),
                                 ("morph_keyframe_count", self.info["morph_keyframe_count"], LAMB_LONG_MORPH_KEYS),
                                 ("morph_track_count", self.info["morph_track_count"], LAMB_LONG_MORPH_TRACKS),
                                 ("camera_keyframe_count", self.info["camera_keyframe_count"], LAMB_LONG_CAMERA_KEYS),
                                 ("ik_track_count", self.info["ik_track_count"], LAMB_LONG_IK_KEYS),
                                 ("max_frame", self.info["max_frame"], LAMB_LONG_MAX_FRAME)):
            self.assertEqual(got, want, "%s does not match: %s" % (label, motion_summary(self.info)))
        self.assertEqual(self.info["preferred_fps"], LAMB_LONG_FPS)
        self.assertEqual(self.info["target_model_name"], LAMB_LONG_TARGET_MODEL)
        self.assertEqual([track["bone_name"] for track in self.info["bone_tracks"]][:1], ["センター"],
                         "the name of the first bone track is not the measured one")
        self.assertEqual(self.structure["section_counts"]["bone"], self.info["bone_keyframe_count"],
                         "the byte walk and our reader disagree on the number of bone keys")
        self.assertEqual(self.structure["section_counts"]["morph"], self.info["morph_keyframe_count"],
                         "the byte walk and our reader disagree on the number of morph keys")
        self.assertEqual(self.structure["section_counts"]["camera"], self.info["camera_keyframe_count"])
        self.assertEqual(self.structure["bone_frames"], (0, LAMB_LONG_MAX_FRAME))

    def test_the_camera_section_is_absent(self):
        self.assertEqual(self.info["camera_keyframe_count"], 0)
        self.assertEqual(self.info["camera_keyframes"], [])
        self.assertEqual(self.structure["section_counts"]["camera"], 0,
                         "the byte walk says the camera section has records, while the reader says 0")
        self.assertNotIn("vmd.camera_only", self.warning_codes,
                         "this is not a camera-only motion: %r" % (self.warning_codes,))

    def test_the_sections_this_file_carries_and_the_one_it_is_missing(self):
        self.assertEqual(self.structure["sections_with_records"], ["bone", "morph"])
        self.assertEqual(self.structure["sections_declared_empty"], ["camera", "light", "self_shadow"])
        self.assertEqual(self.structure["sections_missing"], ["ik"],
                         "measured: this file is missing the record count of the IK section -- %r" % (self.structure,))
        self.assertEqual(self.structure["consumed"], LAMB_LONG_BYTES,
                         "the end of the byte walk is not the recorded lamb (was a different file substituted?): %r" % (self.structure,))
        self.assertEqual(self.structure["bytes_left"], 0)
        done = run_io_selftest(self.motion, "long")
        text = (done.stdout or "") + (done.stderr or "")
        self.assertIn("[FAIL] " + os.path.basename(self.motion) + ": read_vmd_file", text,
                      "the file-level reader should faithfully report that it cannot finish reading this file:\n" + text[-3000:])
        self.assertIn("the file ends inside a 32 bit field", text,
                      "if red, it must say clearly that the file is truncated somewhere:\n" + text[-3000:])
        self.assertIn("offset %d" % LAMB_LONG_BYTES, text,
                      "the break point is the end of the file (= the missing section count):\n" + text[-3000:])
        self.assertIn("4 bytes needed, 0 left", text)

    def test_the_file_level_round_trip_refuses_and_names_the_missing_four_bytes(self):
        out = tmp_path("delete-key-out.vmd")
        done = run_mmdm("motion_delete_key", "--model", MODEL, "--motion", self.motion,
                        "--bone", "センター", "--frame", "0", "--output", out)
        text = (done.stdout or "") + (done.stderr or "")
        self.assertNotEqual(done.returncode, 0, "this motion must not be silently re-encoded (if the bytes changed it must be refused):\n" + text)
        self.assertIn("source_not_reproducible", text, text)
        self.assertIn(str(LAMB_LONG_BYTES), text, "the message must carry the byte count of the source file:\n" + text)
        self.assertIn(str(LAMB_LONG_BYTES + 4), text, "the 4 extra bytes of the re-encoding are exactly the missing section count:\n" + text)
        self.assertFalse(os.path.isfile(out), "a refused run must not leave a half-finished product: %s" % out)

    def test_no_illegal_names_and_the_recorded_block_shape(self):
        self.assertEqual(self.structure["illegal_name_fields"], LAMB_LONG_ILLEGAL_NAMES,
                         "the illegal name field count is not the measured value: %r" % (self.structure,))
        for code in self.warning_codes:
            self.assertNotIn("cp932", code, "a name field decoding warning appeared: %r" % (self.warning_codes,))
        self.assertTrue(os.path.isfile(FIXTURE_MOTION), FIXTURE_MOTION)
        blocks = first_bone_blocks(FIXTURE_MOTION, 2)
        self.assertEqual(len(blocks), 2, "the bone key count of the archived fixture changed: %s" % FIXTURE_MOTION)
        for block in blocks:
            self.assertEqual(canonical_interpolation_block(block), block,
                             "the interpolation block produced by our own writer must compare equal (%s) -- the mirror criterion has lost its power" % FIXTURE_MOTION)
        self.assertEqual(self.structure["noncanonical_interpolation_blocks"], LAMB_LONG_NONCANONICAL_BLOCKS,
                         "the noncanonical interpolation block count is not the measured value: %r" % (self.structure,))
        self.assertEqual(self.structure["noncanonical_interpolation_blocks"], self.info["bone_keyframe_count"],
                         "the non-canonical blocks should be **every** bone key (measured); a mismatch means the read side and the mirror have forked")

    def test_the_short_variant_is_a_different_file_and_is_not_the_standard_piece(self):
        sibling = os.path.join(os.path.dirname(self.motion), gt.LAMB_SHORT_VARIANT_NAME)
        if not os.path.isfile(sibling):
            print("[t50] [INFO] there is no %s next to it (another variant, not the standard file; this machine only reports this one line)"
                  % gt.LAMB_SHORT_VARIANT_NAME)
            return
        short = read_vmd_structure(sibling)
        print("[t50] short bone variant %s: %d bytes, bone %d frame keys / morph %d, camera %d, missing section counts %s, "
              "noncanonical interpolation blocks %d, illegal names %d"
              % (gt.LAMB_SHORT_VARIANT_NAME, short["bytes"], short["section_counts"]["bone"],
                 short["section_counts"]["morph"], short["section_counts"]["camera"],
                 short["sections_missing"], short["noncanonical_interpolation_blocks"],
                 short["illegal_name_fields"]))
        self.assertEqual(short["bytes"], LAMB_SHORT_BYTES, "the byte size of the short-bone variant is not the measured value")
        self.assertEqual(short["sha256"], LAMB_SHORT_SHA256, "the sha256 of the short-bone variant is not the measured value")
        self.assertNotEqual(short["sha256"], LAMB_LONG_SHA256,
                            "the short-bone variant and the standard piece must be two **different** files (otherwise it is not 'another variant')")
        self.assertEqual(short["section_counts"]["bone"], LAMB_SHORT_BONE_KEYS)
        self.assertEqual(short["bytes"] - LAMB_LONG_BYTES, BONE_STRIDE,
                         "measured: the two variants differ by exactly one bone key (111 bytes)")
        self.assertEqual(short["sections_missing"], ["ik"], "the short-bone variant is likewise missing the count of the show-frame section")


if __name__ == "__main__":
    unittest.main(verbosity=2)
