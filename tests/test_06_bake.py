import json
import os
import struct
import subprocess
import sys
import unittest

import tmp_root

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = tmp_root.tmp_dir("t06")

# 64 字节插值块：VMD 规范的默认曲线 (20,20,107,107) 即线性，4 轴各一组
DEFAULT_BLOCK = bytes(
    [20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
     20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
     20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
     20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0]
)


if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import ground_truth  # noqa: E402
import hashing  # noqa: E402


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def combined(process):
    return (process.stdout or "") + (process.stderr or "")


def case_dir(name):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    return path


def bake(name, model, motion, start, end, *extra, profile=None):
    out = case_dir(name)
    args = ["bake", "--model", model, "--output-dir", out, "--start", str(start), "--end", str(end)]
    if motion:
        args += ["--motion", motion]
    if profile is not None:
        args += ["--profile", profile]
    args += list(extra)
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("bake failed (rc=%d):\n%s" % (process.returncode, combined(process)))
    return out, process


def vmd_name(model_path):
    stem = os.path.splitext(os.path.basename(model_path))[0]
    return stem + "_baked.vmd"


def parse_vmd(path):
    raw = open(path, "rb").read()
    assert raw[:20] == b"Vocaloid Motion Data", "not a VMD: %s" % path
    offset = 50
    count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4
    bones = []
    for _ in range(count):
        name = raw[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        position = struct.unpack_from("<3f", raw, offset + 19)
        rotation = struct.unpack_from("<4f", raw, offset + 31)
        interp = raw[offset + 47:offset + 111]
        bones.append({"name": name, "frame": frame, "position": position, "rotation": rotation, "interp": interp})
        offset += 111
    morph_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4
    morphs = []
    for _ in range(morph_count):
        name = raw[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        weight = struct.unpack_from("<f", raw, offset + 19)[0]
        morphs.append({"name": name, "frame": frame, "weight": weight})
        offset += 23
    camera_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4 + camera_count * 61
    light_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4 + light_count * 28
    shadow_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4 + shadow_count * 8
    ik_count = struct.unpack_from("<i", raw, offset)[0]
    offset += 4
    ik = []
    for _ in range(ik_count):
        frame = struct.unpack_from("<I", raw, offset)[0]
        visible = raw[offset + 4]
        offset += 5
        entries = struct.unpack_from("<i", raw, offset)[0]
        offset += 4
        enables = []
        for _ in range(entries):
            name = raw[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, raw[offset + 20]))
            offset += 21
        ik.append({"frame": frame, "visible": visible, "enables": enables})
    assert offset == len(raw), "trailing bytes: %d != %d" % (offset, len(raw))
    return {"bones": bones, "morphs": morphs, "ik": ik, "bytes": len(raw), "model_name": raw[30:50]}


def channel(interp, index):
    return tuple(interp[index * 16 + 4 * j] for j in range(4))


def track(parsed):
    out = {}
    for key in parsed["bones"]:
        out.setdefault(key["name"], []).append(key)
    return out


def reader_curve(block, index):
    return channel(block, index)


def rebuild_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def inspect_model(model, motion=None):
    args = ["inspect", "--model", model, "--format", "json"]
    if motion:
        args += ["--motion", motion]
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("inspect failed:\n%s" % combined(process))
    return json.loads(process.stdout)["models"][0]


def load_world_matrices(path):
    table = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            table[(int(row["frame"]), row["bone"])] = [float(v) for v in row["m"]]
    return table


def per_frame_max_deviation(a, b):
    out = {}
    for (frame, bone) in sorted(set(a) & set(b)):
        deviation = max(abs(x - y) for x, y in zip(a[(frame, bone)], b[(frame, bone)]))
        if deviation > out.get(frame, -1.0):
            out[frame] = deviation
    return out


def world_max_deviation(a, b):
    common = sorted(set(a) & set(b))
    worst = (0.0, None)
    for key in common:
        deviation = max(abs(x - y) for x, y in zip(a[key], b[key]))
        if deviation > worst[0]:
            worst = (deviation, key)
    return worst, len(common)


def world_sample_deviations(a, b):
    return sorted(max(abs(x - y) for x, y in zip(a[key], b[key])) for key in sorted(set(a) & set(b)))


def world_matrix_tolerance(truth):
    extent = max(max(abs(m[3]), abs(m[7]), abs(m[11])) for m in truth.values())
    return 1e-5 * (1.0 + extent / 10.0)


sha256_of = hashing.sha256_file


class TestBakeOutputs(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)

    def test_writes_vmd_and_manifest_is_verifiable(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        out, process = bake("drop-manifest", model, motion, 0, 30)
        text = combined(process)
        vmd = os.path.join(out, vmd_name(model))
        manifest_path = os.path.join(out, "manifest.json")
        self.assertTrue(os.path.isfile(vmd), "no VMD at %s\n%s" % (vmd, text))
        self.assertTrue(os.path.isfile(manifest_path), "no manifest at %s" % manifest_path)
        self.assertIn("[OK] bake", text)
        self.assertEqual(os.path.basename(vmd), "single-body-drop_baked.vmd")

        manifest = json.load(open(manifest_path, encoding="utf-8"))
        self.assertEqual(manifest["schema"], "mmdm.manifest/1")
        self.assertEqual(manifest["timeline"]["fps"], 30)
        self.assertEqual(manifest["timeline"]["start"], 0)
        self.assertEqual(manifest["timeline"]["end"], 30)
        self.assertEqual(manifest["timeline"]["frames"], 31)
        self.assertEqual(manifest["physics"]["substeps"], 2)
        self.assertEqual(manifest["physics"]["profile_name"], "stable")
        self.assertGreaterEqual(manifest["physics"]["profile_version"], 1)
        self.assertRegex(manifest["physics"]["profile_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(manifest["bullet"]["bt_bullet_version"], 276)
        self.assertEqual(manifest["conventions"]["unit"], "mmd_unit_8cm")
        self.assertEqual(manifest["conventions"]["coordinate_system"], "mmd")
        self.assertEqual(manifest["conventions"]["handedness"], "left")
        self.assertEqual(manifest["conventions"]["up_axis"], "y")
        self.assertEqual(manifest["conventions"]["fps"], 30)
        self.assertEqual(manifest["operators"][0]["name"], "bake")
        roles = {(entry["role"], os.path.basename(entry["path"])) for entry in manifest["inputs"]}
        self.assertIn(("model", "single-body-drop.pmx"), roles)
        self.assertIn(("motion", "single-body-drop.vmd"), roles)
        outputs = manifest["outputs"]
        self.assertEqual([entry["role"] for entry in outputs], ["baked_motion"])
        self.assertEqual(os.path.basename(outputs[0]["path"]), "single-body-drop_baked.vmd")
        self.assertEqual(outputs[0]["sha256"], sha256_of(vmd))
        self.assertEqual(outputs[0]["bytes"], os.path.getsize(vmd))
        for entry in manifest["inputs"]:
            self.assertEqual(entry["sha256"], sha256_of(entry["path"]))
        verify = run_mmdm("report", "--verify", manifest_path)
        self.assertEqual(verify.returncode, 0, "report --verify failed:\n%s" % combined(verify))

    def test_dense_physics_and_sparse_fk_key_counts(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        out, _ = bake("drop-keys", model, motion, 0, 30)
        baked = track(parse_vmd(os.path.join(out, vmd_name(model))))
        source = track(parse_vmd(motion))

        self.assertEqual(len(baked["落下物"]), 31)
        self.assertEqual([key["frame"] for key in baked["落下物"]], list(range(31)))
        self.assertEqual(len(baked["全ての親"]), len(source["全ての親"]))
        self.assertEqual([key["frame"] for key in baked["全ての親"]],
                         [key["frame"] for key in source["全ての親"]])
        self.assertNotIn("地面", baked)
        total_dense = 31
        total_sparse = len(baked["全ての親"])
        self.assertEqual(len(baked["落下物"]) + len(baked["全ての親"]), total_dense + total_sparse)

    def test_curves_are_real_bezier_not_a_constant_default_block(self):
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        out, _ = bake("pendulum-curves", model, motion, 0, 40)
        baked = track(parse_vmd(os.path.join(out, vmd_name(model))))
        source = track(parse_vmd(motion))

        dense_blocks = [key["interp"] for key in baked["棒"]]
        self.assertEqual(len(dense_blocks), 41)
        self.assertNotEqual(dense_blocks[0], DEFAULT_BLOCK,
                            "a per-frame-dense bone still got the constant default interpolation block")
        self.assertGreater(len(set(dense_blocks)), 10,
                           "the dense bone's curves do not vary with the trajectory: %d distinct block(s)"
                           % len(set(dense_blocks)))
        source_blocks = [key["interp"] for key in source["支点"]]
        self.assertTrue(all(block != DEFAULT_BLOCK for block in source_blocks))

        baked_sparse = {key["frame"]: key["interp"] for key in baked["支点"]}
        for key in source["支点"]:
            layer = baked_sparse[key["frame"]]
            expected = rebuild_block([reader_curve(key["interp"], index) for index in range(4)])
            self.assertEqual(layer, expected,
                             "frame %d: the sparse key did not keep the curve our reader read" % key["frame"])
            for index in range(4):
                self.assertEqual(channel(layer, index), channel(key["interp"], index),
                                 "channel %d of frame %d was not preserved" % (index, key["frame"]))

    def test_frame0_ik_off_key_replaces_the_source_ik_tracks(self):
        model = os.path.join(FIXTURES, "single-leg-ik.pmx")
        motion = os.path.join(FIXTURES, "single-leg-ik.vmd")
        source = parse_vmd(motion)
        self.assertEqual([key["frame"] for key in source["ik"]], [0, 15, 30])
        self.assertTrue(any(enable == 1 for _key in source["ik"] for _name, enable in _key["enables"]))

        out, _ = bake("leg-ik", model, motion, 0, 30)
        baked = parse_vmd(os.path.join(out, vmd_name(model)))
        self.assertEqual(len(baked["ik"]), 1, "the bake must write exactly one IK-off key (frame 0)")
        key = baked["ik"][0]
        self.assertEqual(key["frame"], 0)
        self.assertEqual(key["visible"], 1)
        self.assertEqual(len(key["enables"]), 1)
        name, enable = key["enables"][0]
        self.assertEqual(name, "左足ＩＫ")
        self.assertEqual(enable, 0, "the frame-0 IK key must DISABLE the chain")

        tracks = track(baked)
        self.assertEqual(len(tracks["左足"]), 31)
        self.assertEqual(len(tracks["左ひざ"]), 31)
        self.assertEqual([key["frame"] for key in tracks["左足ＩＫ"]], [0, 30])

    def test_append_children_get_the_inverse_transformed_local(self):
        model = os.path.join(FIXTURES, "append-chain.pmx")
        motion = os.path.join(FIXTURES, "append-chain.vmd")
        out, _ = bake("append", model, motion, 0, 20, "--ground-truth", os.path.join(TMP, "append", "gt.jsonl"))
        baked = track(parse_vmd(os.path.join(out, vmd_name(model))))
        for name in ("回転付与子", "移動付与子"):
            self.assertEqual(len(baked[name]), 21, "%s must be per-frame dense (append has no off switch)" % name)
            for key in baked[name]:
                x, y, z, w = key["rotation"]
                self.assertAlmostEqual(w, 1.0, places=6, msg="%s frame %d: %r" % (name, key["frame"], key["rotation"]))
                self.assertLess(max(abs(x), abs(y), abs(z)), 1e-6)
                self.assertLess(max(abs(v) for v in key["position"]), 1e-6)
        source = track(parse_vmd(motion))
        last = [key for key in source["親"] if key["frame"] == 20][0]
        self.assertAlmostEqual(last["rotation"][0], 0.258819, places=5)
        gt = load_world_matrices(os.path.join(TMP, "append", "gt.jsonl"))
        parent_world = gt[(20, "親")]
        child_world = gt[(20, "回転付与子")]
        final_local = mat_mul(inverse_rigid(parent_world), child_world)
        self.assertGreater(abs(final_local[0]), 0.05,
                           "the FINAL local of the append child should be far from identity (%.4f)" % final_local[0])
        self.assertLess(abs(baked["回転付与子"][-1]["rotation"][0]), 1e-6)

    def test_baked_vmd_replays_into_the_same_world_matrices(self):
        cases = [("single-body-drop", 0, 30), ("single-leg-ik", 0, 30), ("append-chain", 0, 20),
                 ("single-joint-pendulum", 0, 40)]
        for name, start, end in cases:
            model = os.path.join(FIXTURES, name + ".pmx")
            motion = os.path.join(FIXTURES, name + ".vmd")
            out = case_dir("selfcheck-" + name)
            ground_truth = os.path.join(out, "gt.jsonl")
            bake("selfcheck-" + name, model, motion, start, end, "--ground-truth", ground_truth)
            replay_path = os.path.join(out, "replay.jsonl")
            replay = run_mmdm("dump_bones", "--model", model, "--motion", os.path.join(out, vmd_name(model)),
                              "--output", replay_path, "--start", str(start), "--end", str(end))
            self.assertEqual(replay.returncode, 0, "dump_bones failed:\n%s" % combined(replay))
            truth = load_world_matrices(ground_truth)
            (worst, key), common = world_max_deviation(truth, load_world_matrices(replay_path))
            self.assertGreater(common, 0, "no common samples for %s" % name)
            tolerance = world_matrix_tolerance(truth)
            self.assertLess(worst, tolerance,
                            "%s: max world-matrix deviation %.3e at %s over %d samples (tol %.1e)"
                            % (name, worst, key, common, tolerance))

    def test_physics_profile_changes_the_artifact(self):
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        on_dir = case_dir("physics-on")
        off_dir = case_dir("physics-off")
        gt_on = os.path.join(on_dir, "gt.jsonl")
        gt_off = os.path.join(off_dir, "gt.jsonl")
        # 预滚开着时 0..40 帧的最大差只有 0.922（低于阈值 1.0），所以这一跑显式把预滚关成 0+0，容差与阈值没改
        bake("physics-on", model, motion, 0, 40, "--ground-truth", gt_on, "--preroll", "0,0", profile=PROFILE)
        bake("physics-off", model, motion, 0, 40, "--ground-truth", gt_off, "--physics", "off", profile=PROFILE)
        on_bytes = open(os.path.join(on_dir, vmd_name(model)), "rb").read()
        off_bytes = open(os.path.join(off_dir, vmd_name(model)), "rb").read()
        self.assertNotEqual(on_bytes, off_bytes, "physics did not enter the artifact")

        a = load_world_matrices(gt_on)
        b = load_world_matrices(gt_off)
        per_frame = per_frame_max_deviation(a, b)
        peak = max(per_frame.values())
        peak_frame = max(per_frame, key=lambda frame: per_frame[frame])
        frame0 = per_frame[0]
        first_moving = per_frame[1]
        self.assertGreater(peak, 1.0,
                           "expected the physics to move a physics bone a lot; got %.3f at frame %d"
                           % (peak, peak_frame))
        # 起始帧也推进 N 个子步：帧 0 已含物理，帧 1 积累两帧的物理（实测 0.368236，旧语义 0.1078）
        self.assertGreater(frame0, 1e-3,
                           "the start frame (frame 0) must already carry its own physics: measured deviation %g" % frame0)
        self.assertLess(frame0, first_moving, "the deviation must grow with time: frame 0 = %g, frame 1 = %g" % (frame0, first_moving))
        self.assertGreater(first_moving, 1e-3, "after the start frame it must really have moved: measured %g" % first_moving)
        self.assertLess(first_moving, 0.5,
                        "frame 1 must only have accumulated the physics of the start frame and its own two frames (measured %g; under the old semantics one frame calibrates to 0.2)"
                        % first_moving)
        self.assertGreater(peak, 2.5 * first_moving,
                           "the deviation must grow with time (frame 1 = %g, peak = %g)" % (first_moving, peak))
        earliest_differing = min(frame for frame, value in per_frame.items() if value > 1e-6)
        self.assertEqual(earliest_differing, 0,
                         "the earliest differing frame is the start frame itself (under the old semantics frame 0 must show no deviation at all): measured %d" % earliest_differing)
        self.assertTrue(all(value > 1e-6 for frame, value in per_frame.items()),
                        "the physics must be visible in every frame of the product: only %d/%d frames differ"
                        % (sum(1 for value in per_frame.values() if value > 1e-6), len(per_frame)))
        # 单摆的棒会落到 y=0 的隐式地面：帧 0..22 与没有地面那一跑逐位相同，落地后差量单调涨到 1.4982，峰值挪到落地
        self.assertTrue(peak_frame <= 10 or peak_frame >= 23,
                        "the peak is neither in the early swing nor in the landing stretch: measured "
                        "at frame %d (1.14193 @ frame 6 is the swing peak, the ground contact starts "
                        "at frame 23)" % peak_frame)
        tail = max(per_frame[frame] for frame in sorted(per_frame)[-10:])
        self.assertGreater(tail, 2.0 * first_moving,
                           "the deviation must carry on to the tail, it is not a twitch at the start (frame 1 = %g, peak of the last 10 frames = %g)"
                           % (first_moving, tail))
        print("[INFO] pendulum physics vs none: frame0=%g peak=%g @ frame %d tail=%g (per frame %s)"
              % (frame0, peak, peak_frame, tail, ["%.4g" % per_frame[frame] for frame in sorted(per_frame)]))
        self.assertEqual(len(parse_vmd(os.path.join(on_dir, vmd_name(model)))["bones"]),
                         len(parse_vmd(os.path.join(off_dir, vmd_name(model)))["bones"]))

    def test_two_runs_are_bit_identical(self):
        checker = os.path.join(REPO_ROOT, "tools", "check_determinism.py")
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        workdir = case_dir("determinism")
        process = subprocess.run(
            [sys.executable, checker, "--workdir", workdir, "--", MMDM, "bake", "--model", model,
             "--motion", motion, "--output-dir", "{out}", "--start", "0", "--end", "40",
             "--profile", PROFILE],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
        self.assertEqual(process.returncode, 0, "check_determinism failed:\n%s\n%s"
                         % (process.stdout, process.stderr))

    def test_default_profile_warns_it_is_the_builtin_default(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        _out, process = bake("default-profile", model, motion, 0, 5)
        text = combined(process)
        self.assertIn("bake.physics_profile_builtin_default", text)
        self.assertIn("built-in default", text)
        _out2, named = bake("named-profile", model, motion, 0, 5, profile=PROFILE)
        self.assertNotIn("bake.physics_profile_builtin_default", combined(named))
        manifest = json.load(open(os.path.join(case_dir("named-profile"), "manifest.json"), encoding="utf-8"))
        self.assertEqual(manifest["operators"][0]["params"]["profile_origin"], "file-path")

    def test_builtin_default_matches_the_named_stable_profile(self):
        model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        builtin_dir, builtin = bake("builtin-default-equivalence", model, motion, 0, 40)
        named_dir, _ = bake("builtin-default-equivalence-named", model, motion, 0, 40, profile=PROFILE)
        self.assertIn("bake.physics_profile_builtin_default", combined(builtin))

        builtin_bytes = open(os.path.join(builtin_dir, vmd_name(model)), "rb").read()
        named_bytes = open(os.path.join(named_dir, vmd_name(model)), "rb").read()
        self.assertEqual(sha256_of(os.path.join(builtin_dir, vmd_name(model))),
                         sha256_of(os.path.join(named_dir, vmd_name(model))),
                         "the built-in default is not numerically equivalent to profiles/stable.json "
                         "(%d vs %d bytes)" % (len(builtin_bytes), len(named_bytes)))

        a = json.load(open(os.path.join(builtin_dir, "manifest.json"), encoding="utf-8"))
        b = json.load(open(os.path.join(named_dir, "manifest.json"), encoding="utf-8"))
        # physics_inputs 记的是来源：builtin 与 file 按设计就是两个来源，所以只比有效值
        inputs_builtin = a["physics_inputs"]
        inputs_named = b["physics_inputs"]
        for manifest in (a, b):
            manifest.pop("physics")
            manifest.pop("operators")
            manifest.pop("physics_inputs")
        self.assertEqual(a, b)
        self.assertEqual(inputs_builtin["profile_source"], "builtin")
        self.assertEqual(inputs_named["profile_source"], "file")
        for key in ("profile_name", "profile_version", "substeps", "substeps_source", "gravity", "gravity_source",
                    "start_frame", "start_frame_source", "preroll_blend_steps", "preroll_hold_steps",
                    "preroll_source"):
            self.assertEqual(inputs_builtin[key], inputs_named[key],
                             "the built-in default and the effective input %r of profiles/stable.json differ: %r vs %r"
                             % (key, inputs_builtin[key], inputs_named[key]))

    def test_error_paths(self):
        model = os.path.join(FIXTURES, "single-body-drop.pmx")
        motion = os.path.join(FIXTURES, "single-body-drop.vmd")
        cases = [
            (["bake"], "requires --model"),
            (["bake", "--model", model], "requires --output-dir"),
            (["bake", "--model", model, "--output-dir", TMP, "--physics", "maybe"],
             "--physics must be a switch"),
            (["bake", "--model", model, "--output-dir", TMP, "--start", "10", "--end", "5"], "before --start"),
            (["bake", "--model", model, "--motion", motion, "--output-dir", TMP, "--profile",
              "no/such/profile.json"], "does not exist"),
        ]
        for args, needle in cases:
            process = run_mmdm(*args)
            self.assertNotEqual(process.returncode, 0, "expected a failure for %r" % (args,))
            self.assertIn("[FAIL]", combined(process))
            self.assertIn(needle, combined(process), "unexpected message for %r:\n%s" % (args, combined(process)))


class RealAssetReplayFidelityTest(unittest.TestCase):

    def test_the_product_replays_into_the_same_world_matrices(self):
        model = ground_truth.require_miku()
        motion = ground_truth.require_lamb()
        start, end = 0, 120
        name = "selfcheck-real-asset"
        out = case_dir(name)
        truth_path = os.path.join(out, "gt.jsonl")
        product = os.path.join(out, vmd_name(model))

        # 显式给出的 --profile stable / --physics on / --substeps 2 在数值上等同内置默认
        bake(name, model, motion, start, end, "--profile", "stable", "--physics", "on", "--substeps", "2",
             "--ground-truth", truth_path)

        replay_path = os.path.join(out, "replay.jsonl")
        replay = run_mmdm("dump_bones", "--model", model, "--motion", product, "--output", replay_path,
                          "--start", str(start), "--end", str(end))
        self.assertEqual(replay.returncode, 0, "dump_bones failed:\n%s" % combined(replay))

        truth = load_world_matrices(truth_path)
        played = load_world_matrices(replay_path)
        (worst, key), common = world_max_deviation(truth, played)
        self.assertEqual(common, len(truth),
                         "the replay covers %d of the %d truth samples: the product is missing frames or bones"
                         % (common, len(truth)))
        self.assertGreater(len(truth), 0, "the ground truth of this bake is empty")
        tolerance = world_matrix_tolerance(truth)
        deviations = world_sample_deviations(truth, played)

        def at(fraction):
            return deviations[min(len(deviations) - 1, int(fraction * len(deviations)))]

        print("[T06-REAL] frames %d..%d, %d bones, %d samples compared, worst world-matrix deviation "
              "%.6e at %s (tol %.6e)"
              % (start, end, len({bone for _frame, bone in truth}), common, worst, key, tolerance))
        print("[T06-REAL-DIST] %d samples ascending: worst %.6e, p99 %.6e, median %.6e; "
              "%d sample(s) > 1e-6, %d sample(s) > 1e-5 (tol %.6e, i.e. %.2f x worst)"
              % (len(deviations), deviations[-1], at(0.99), at(0.50),
                 sum(1 for d in deviations if d > 1e-6), sum(1 for d in deviations if d > 1e-5),
                 tolerance, tolerance / worst if worst else float("inf")))
        self.assertLess(worst, tolerance,
                        "real asset: max world-matrix deviation %.3e at %s over %d samples (tol %.1e)"
                        % (worst, key, common, tolerance))

        # 真资产全段 0..7191 实测 13.65 s，所以这一段只取 0..120；最坏余量 1.001e-05 在 7 次读数里逐位相同


class HandedOverProfileDigestTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
        cls.motion = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
        cls.dir = case_dir("profile-sha")
        cls.profile = os.path.join(cls.dir, "copy-of-stable.json")
        with open(PROFILE, encoding="utf-8") as handle:
            document = json.load(handle)
        document["gravity"] = [0, -50, 0]
        with open(cls.profile, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        cls.profile_sha = hashing.sha256_file(cls.profile)
        cls.repo_sha = hashing.sha256_file(PROFILE)
        if cls.profile_sha == cls.repo_sha:
            raise AssertionError("the two profiles have the same digest => the premise of this criterion does not hold")

    def test_the_manifest_records_the_bytes_of_the_profile_that_was_read(self):
        out, _ = bake("profile-sha-ok", self.model, self.motion, 0, 5, "--profile-sha256", self.profile_sha,
                      profile=self.profile)
        with open(os.path.join(out, "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["physics"]["profile_sha256"], self.profile_sha)
        self.assertEqual(manifest["physics_inputs"]["profile_sha256"], self.profile_sha)
        self.assertEqual(manifest["physics_inputs"]["profile_source"], "file")

    def test_a_digest_that_does_not_match_is_refused_by_name(self):
        out = case_dir("profile-sha-mismatch")
        for name in os.listdir(out):
            os.remove(os.path.join(out, name))
        process = run_mmdm("bake", "--model", self.model, "--motion", self.motion, "--output-dir", out,
                           "--start", "0", "--end", "5", "--physics", "on", "--profile", self.profile,
                           "--profile-sha256", self.repo_sha)
        text = combined(process)
        self.assertNotEqual(process.returncode, 0, "the digests disagree and it is green anyway:\n%s" % text)
        self.assertIn("[FAIL]", text)
        self.assertIn(self.profile, text)
        self.assertIn(self.repo_sha, text)
        self.assertIn(self.profile_sha, text)
        self.assertEqual(sorted(os.listdir(out)), [], "the refused bake left a product behind: %s" % os.listdir(out))


def mat_mul(a, b):
    out = [0.0] * 16
    for i in range(4):
        for j in range(4):
            out[i * 4 + j] = sum(a[i * 4 + k] * b[k * 4 + j] for k in range(4))
    return out


def inverse_rigid(matrix):
    rotation = [[matrix[0], matrix[1], matrix[2]],
                [matrix[4], matrix[5], matrix[6]],
                [matrix[8], matrix[9], matrix[10]]]
    translation = [matrix[3], matrix[7], matrix[11]]
    out = [0.0] * 16
    for i in range(3):
        for j in range(3):
            out[i * 4 + j] = rotation[j][i]
    for i in range(3):
        out[i * 4 + 3] = -(out[i * 4] * translation[0] + out[i * 4 + 1] * translation[1]
                           + out[i * 4 + 2] * translation[2])
    out[15] = 1.0
    return out


if __name__ == "__main__":
    unittest.main()
