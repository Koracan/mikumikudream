#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import glob
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import compare_bake_blender as cbb  # noqa: E402
import dsh_root  # noqa: E402
import ground_truth as gt  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
DUMPER = os.path.join(ROOT, "tools", "blender_dump_bones.py")
COMPARATOR = os.path.join(ROOT, "tools", "compare_bake_blender.py")
TMP = tmp_root.tmp_dir("t74-mmd-tools-replay")

BLENDER_ENV = "MMDM_BLENDER_EXE"
CORRUPT_ENV = "MMDM_T74_CORRUPT"
BLENDER_PAGE = "https://www.blender.org/download/"
MMD_TOOLS_PAGE = "https://extensions.blender.org/add-ons/mmd-tools/"
FETCH_COMMAND = ('fetch command: install Blender = winget install --id BlenderFoundation.Blender'
                 ' (or the installer under %s); '
                 'install mmd_tools = "<blender.exe>" --command extension install -s -e mmd_tools'
                 ' (if that fails, take the zip under %s and install it from disk in'
                 ' Preferences -> Get Extensions); '
                 'afterwards set %s=<...>\\blender.exe'
                 % (BLENDER_PAGE, MMD_TOOLS_PAGE, BLENDER_ENV))

START, END = 0, 30
FRAMES = END - START + 1
PROFILE, SUBSTEPS = "stable", "2"
TOL = 1.0e-4
SCALE = 0.08
# 反证的位移量 0.5 MMD 单位 = 0.04 Blender 单位，是判据口径的 400 倍。
CORRUPTION_MMD_UNITS = 0.5
# 这一键被物理改过的下限：float32 存储，1e-6 以下当没动。
KEY_EPSILON = 1.0e-6
# 材料级键差下限：真 MMD 采集 mode-2 残差 <= 4.4e-06（34 根）、修后最大 3.8e-06，1e-3 比那层噪声高 260 倍。
MATERIAL_MMD_UNITS = 1.0e-3
# 世界轴下界：真 MMD 采集物理开/关的位置差 2.96 / 2.23 / 4.29 单位 ⇒ 1.0 单位；旋转 10 度对实测 64.50 度。
WORLD_POSITION_FLOOR = 1.0
WORLD_ROTATION_FLOOR_DEG = 10.0
SHAPE_BONES_FLOOR = 10
NO_PHYSICS_ENV = "MMDM_T74_NO_PHYSICS_PRODUCT"
# 消费者侧门槛：Blender 4.5.5 那份 mmd_tools 的 import_vmd 不挂 action、206 根骨一根不动 ⇒ 这种只许 skip。
MOTION_FLOOR = 1.0e-2
STATIC_FLOOR = 1.0e-6
VMD_BONE_STRIDE = 111
VMD_BONE_COUNT_OFFSET = 50
VMD_BONE_RECORDS_OFFSET = 54



def version_key(path):
    return tuple(int(part) for part in re.findall(r"\d+", os.path.basename(path)))


def path_candidates():
    found = shutil.which("blender")
    return [("blender on $PATH", os.path.abspath(found))] if found else []


def install_candidates():
    roots = (("ProgramFiles", ("Blender Foundation",)),
             ("ProgramW6432", ("Blender Foundation",)),
             ("ProgramFiles(x86)", ("Blender Foundation",)),
             ("LOCALAPPDATA", ("Programs", "Blender Foundation")))
    out, seen = [], set()
    for env_name, sub in roots:
        root = os.environ.get(env_name)
        if not root:
            continue
        base = os.path.join(root, *sub)
        for directory in sorted(glob.glob(os.path.join(base, "Blender *")), key=version_key, reverse=True):
            if not os.path.isdir(directory):
                continue
            path = os.path.join(directory, "blender.exe")
            if os.path.normcase(path) in seen:
                continue
            seen.add(os.path.normcase(path))
            out.append(("$%s\\%s\\%s\\blender.exe"
                        % (env_name, "\\".join(sub), os.path.basename(directory)), path))
    return out


def explicit_path(explicit=None):
    value = explicit if explicit is not None else os.environ.get(BLENDER_ENV)
    if not value:
        return None
    path = os.path.abspath(value)
    if os.path.isdir(path):
        return os.path.join(path, "blender.exe")
    return path


def consumer_candidates(explicit=None):
    declared = explicit_path(explicit)
    if declared is not None:
        return [("$%s (explicit input)" % BLENDER_ENV, declared)]
    out, seen = [], set()
    for label, path in path_candidates() + install_candidates():
        if os.path.normcase(path) in seen:
            continue
        seen.add(os.path.normcase(path))
        out.append((label, path))
    return out


def blender_path(explicit=None):
    for _label, path in consumer_candidates(explicit):
        if os.path.isfile(path):
            return path
    return None


def candidate_census(explicit=None):
    out = []
    declared = explicit_path(explicit)
    if declared is not None:
        out.append(("$%s (explicit input)" % BLENDER_ENV, declared))
    return out + path_candidates() + install_candidates()


class ExplicitBlenderBroken(AssertionError):
    """$MMDM_BLENDER_EXE 给了却没有指向一份能用的 blender.exe：环境坏了，不是机器上没有。"""


class MmToolsUnavailable(Exception):

    def __init__(self, blender, lines):
        self.blender = blender
        self.lines = lines
        Exception.__init__(self, mmd_tools_missing_detail(blender, lines))


SEARCH_SOURCES = ("the blender name on $PATH",
                  "Blender Foundation under $ProgramFiles / $ProgramW6432 / $ProgramFiles(x86)"
                  " / $LOCALAPPDATA")


def explicit_unusable_reason(value, why):
    why = why.strip()
    stripped = why.replace(FETCH_COMMAND, "").rstrip(".; ").strip()
    why = stripped or why
    return ("$%s=%s explicitly names Blender, but it is not a usable blender.exe: %s. "
            "**an explicit value is authoritative: this one does not fall back** to any automatic candidate -- so this is red: it neither swaps in another copy and carries on, nor is it a skip. "
            "The candidates it refuses to fall back to (in lookup order, marked present/absent): %s. %s"
            % (BLENDER_ENV, value, why,
               dsh_root.render(candidate_census(value), exists=os.path.isfile), FETCH_COMMAND))


def install_root_values():
    return "; ".join("%s=%s" % (name, os.environ.get(name) or "(not set)")
                     for name in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA"))


def blender_missing_reason():
    census = dsh_root.render(candidate_census(), exists=os.path.isfile)
    return ("there is no blender.exe on this machine that can run headless Blender (the concrete missing file: blender.exe; $%s was not given either) "
            "=> this case did not run this time (**this is not a failure**: Blender is an external tool, its path is an input). "
            "The sources looked for (in lookup order): %s (the install roots currently hold: %s). "
            "The candidates looked for (in lookup order, marked present/absent): %s. %s"
            % (BLENDER_ENV, "; ".join(SEARCH_SOURCES), install_root_values(),
               census or "(not a single candidate was enumerated: none of those sources holds a blender.exe)", FETCH_COMMAND))


def mmd_tools_extension_dirs():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return []
    base = os.path.join(appdata, "Blender Foundation", "Blender")
    out = []
    for version in sorted(glob.glob(os.path.join(base, "*")), key=version_key, reverse=True):
        if not os.path.isdir(version):
            continue
        for sub in (("extensions", "user_default", "mmd_tools"),
                    ("extensions", "blender_org", "mmd_tools"),
                    ("scripts", "addons", "mmd_tools")):
            out.append(("%s\\%s" % (os.path.basename(version), "\\".join(sub)),
                        os.path.join(version, *sub)))
    return out


def mmd_tools_missing_detail(blender, lines, dirs=None):
    tried = next((line for line in lines if "mmd_tools could not be enabled" in line), "")
    return ("in the Blender that does run (%s), **mmd_tools cannot be enabled** (the concrete missing thing: the mmd_tools extension directory or its module). "
            "The dumper's own conclusion: %s. The extension directories looked for (in lookup order, from every Blender version under %%APPDATA%%): %s. %s"
            % (blender, tried or "(it did not report which module names it tried)",
               dsh_root.render(dirs if dirs is not None else mmd_tools_extension_dirs(),
                               exists=os.path.isdir),
               FETCH_COMMAND))


def consumer_rejection_note(blender, comparison):
    version = next((line for line in comparison["dump"]["lines"] if "blender " in line), "")
    return ("%s: it ran and it wrote the dump, but it **did not put the animation of the product out** "
            "(%d of %d bones moved; the same reference moved %.3f Blender units) -- %s"
            % (blender, len(comparison["bones"]), comparison["replay_moving_bones"],
               comparison["base_motion"], version or "it did not report its own version"))


def no_consumer_reason(notes):
    return ("no Blender on this machine can replay the baked product (the concrete missing capability: mmd_tools parenting the imported animation "
            "to the armature) => this case did not run this time (**this is not a failure**: if it cannot be observed, say so honestly; do not cover it with a looser comparison). "
            "Candidate by candidate: %s. The candidates looked for (in lookup order, marked present/absent): %s. %s"
            % ("; ".join(notes) if notes else "(not one of them worked)",
               dsh_root.render(candidate_census(), exists=os.path.isfile), FETCH_COMMAND))


def require_mmdm():
    if os.path.isfile(MMDM):
        return MMDM
    candidates = [MMDM, os.path.join(ROOT, "build", "mmdm.exe")]
    raise unittest.SkipTest(
        "mmdm.exe is not on this machine (it is a **regenerable** build product) => this case did not run this time. The candidates looked for: %s. "
        "how to get it back: mise run build"
        % "; ".join("%s(%s)" % (path, "present" if os.path.isfile(path) else "absent") for path in candidates))


def require_blender(explicit=None):
    declared = explicit_path(explicit)
    if declared is not None:
        if os.path.isfile(declared):
            return declared
        raise ExplicitBlenderBroken(explicit_unusable_reason(declared, "that is not a file (or it does not exist)"))
    path = blender_path()
    if path:
        return path
    raise unittest.SkipTest(blender_missing_reason())



def run_bake(model, motion, directory, physics):
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "ground-truth.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", model, "--motion", motion, "--output-dir", directory,
            "--profile", PROFILE, "--start", str(START), "--end", str(END), "--physics", physics,
            "--ground-truth", truth]
    if physics == "on":
        argv += ["--substeps", SUBSTEPS]
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if proc.returncode != 0:
        raise AssertionError("bake --physics %s failed (rc=%s):\n%s\n%s"
                             % (physics, proc.returncode, proc.stdout or "", proc.stderr or ""))
    product = manifest_product(directory)
    if not os.path.isfile(truth) or not os.path.isfile(product):
        raise AssertionError("bake claimed success but the product or the ground truth is not there: %s / %s" % (product, truth))
    return {"dir": directory, "vmd": product, "truth": truth, "argv": argv,
            "bytes": os.path.getsize(product)}


def manifest_product(directory):
    manifest = os.path.join(directory, "manifest.json")
    with open(manifest, encoding="utf-8") as handle:
        data = json.load(handle)
    for entry in data.get("outputs") or []:
        if entry.get("role") == "baked_motion":
            return os.path.join(directory, entry["path"])
    raise AssertionError("the manifest has no baked_motion entry: %s" % manifest)


def vmd_bone_keys(path):
    with open(path, "rb") as handle:
        blob = handle.read()
    if blob[:20] != b"Vocaloid Motion Data":
        raise AssertionError("this is not a VMD (the signature does not match): %s" % path)
    count = struct.unpack_from("<i", blob, VMD_BONE_COUNT_OFFSET)[0]
    if count < 0 or VMD_BONE_RECORDS_OFFSET + count * VMD_BONE_STRIDE > len(blob):
        raise AssertionError("the bone key section of the VMD runs past the end of the file (count=%d, the file is %d bytes): %s"
                             % (count, len(blob), path))
    keys = {}
    for index in range(count):
        at = VMD_BONE_RECORDS_OFFSET + index * VMD_BONE_STRIDE
        record = blob[at:at + VMD_BONE_STRIDE]
        name = record[:15].split(b"\x00", 1)[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", record, 15)[0]
        keys[(name, frame)] = {"pos": struct.unpack_from("<3f", record, 19),
                               "rot": struct.unpack_from("<4f", record, 31), "at": at}
    return keys


def product_physics_evidence(physics_on, physics_off):
    on = vmd_bone_keys(physics_on)
    off = vmd_bone_keys(physics_off)
    bones, moved_pos, moved_rot = set(), 0, 0
    worst_pos, worst_rot = (0.0, None), (0.0, None)
    for key, a in on.items():
        b = off.get(key)
        if b is None:
            continue
        gap_pos = max(abs(x - y) for x, y in zip(a["pos"], b["pos"]))
        gap_rot = max(abs(x - y) for x, y in zip(a["rot"], b["rot"]))
        if gap_pos > KEY_EPSILON:
            moved_pos += 1
            bones.add(key[0])
            if gap_pos > worst_pos[0]:
                worst_pos = (gap_pos, key)
        if gap_rot > KEY_EPSILON:
            moved_rot += 1
            bones.add(key[0])
            if gap_rot > worst_rot[0]:
                worst_rot = (gap_rot, key)
    return {"keys_on": len(on), "keys_off": len(off), "moved_pos": moved_pos, "moved_rot": moved_rot,
            "bones": sorted(bones), "worst_pos": worst_pos, "worst_rot": worst_rot,
            "only_on": sorted({key[0] for key in on} - {key[0] for key in off}),
            "only_off": sorted({key[0] for key in off} - {key[0] for key in on})}


def bone_rigid_modes(model_path):
    model = pmx_limits.read(model_path)
    modes = {}
    for body in model["rigid_bodies"]:
        bone = body["bone"]
        if 0 <= bone < len(model["bones"]):
            modes.setdefault(model["bones"][bone]["name"], set()).add(body["mode"])
    return modes


def material_position_keys(physics_on, physics_off, floor=MATERIAL_MMD_UNITS):
    on = vmd_bone_keys(physics_on)
    off = vmd_bone_keys(physics_off)
    bones = {}
    for key, a in on.items():
        b = off.get(key)
        if b is None:
            continue
        gap = max(abs(x - y) for x, y in zip(a["pos"], b["pos"]))
        if gap > floor:
            entry = bones.setdefault(key[0], {"worst": 0.0, "frame": key[1]})
            if gap > entry["worst"]:
                entry["worst"], entry["frame"] = gap, key[1]
    return bones


def rotation_angle_deg(a, b):
    trace = sum(a[i] * b[j] for i, j in ((0, 0), (1, 1), (2, 2), (4, 4), (5, 5), (6, 6),
                                         (8, 8), (9, 9), (10, 10)))
    return math.degrees(math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0))))


def world_pose_gap(truth_a, truth_b):
    def load(path):
        out = {}
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    record = json.loads(line)
                    out[(record["bone"], int(record["frame"]))] = record["m"]
        return out

    a, b = load(truth_a), load(truth_b)
    worst_pos, worst_rot, matched = (0.0, None), (0.0, None), 0
    for key, m in a.items():
        n = b.get(key)
        if n is None:
            continue
        matched += 1
        gap = max(abs(m[i] - n[i]) for i in (3, 7, 11))
        if gap > worst_pos[0]:
            worst_pos = (gap, key)
        angle = rotation_angle_deg(m, n)
        if angle > worst_rot[0]:
            worst_rot = (angle, key)
    return {"worst_pos": worst_pos, "worst_rot": worst_rot, "matched": matched,
            "bones": sorted({key[0] for key in a}), "frames": sorted({key[1] for key in a})}


def corrupt_one_key(src, dst, bone, frame, delta=CORRUPTION_MMD_UNITS):
    with open(src, "rb") as handle:
        blob = bytearray(handle.read())
    haystack = vmd_bone_keys(src)
    key = (bone, frame)
    if key not in haystack:
        raise AssertionError("the product has no (bone=%s, frame=%d) key => the counter-proof has no target" % (bone, frame))
    at = haystack[key]["at"] + 19
    x = struct.unpack_from("<f", blob, at)[0]
    struct.pack_into("<f", blob, at, x + delta)
    with open(dst, "wb") as handle:
        handle.write(bytes(blob))
    return at



def run_blender_dump(blender, model, product, out_path, start, end):
    argv = [blender, "--background", "--python", DUMPER, "--", "--pmx", model, "--vmd", product,
            "--out", out_path, "--start", str(start), "--end", str(end)]
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    log = (proc.stdout or "") + (proc.stderr or "")
    lines = [line for line in log.splitlines() if line.startswith("[blender_dump]")]
    tail = "\n".join(log.strip().splitlines()[-20:])
    if proc.returncode == 3 or "mmd_tools could not be enabled" in log:
        raise MmToolsUnavailable(blender, lines)
    if proc.returncode != 0:
        raise AssertionError("Blender could not dump this product (rc=%s)\ncall: %s\nlog tail:\n%s"
                             % (proc.returncode, " ".join(argv), tail))
    if not os.path.isfile(out_path):
        raise AssertionError("Blender returned rc=0 but wrote no %s\ncall: %s\nlog tail:\n%s"
                             % (out_path, " ".join(argv), tail))
    return {"argv": argv, "lines": lines, "out": out_path}


def compare_replay(truth_path, blender_pose, tol=TOL, scale=SCALE):
    ours_pose, _ours_frames = cbb.load_jsonl(truth_path)
    ours_rest = cbb.rest_by_bone(ours_pose, {frame for frame, _bone in ours_pose})
    bl_pose, bl_frames = cbb.load_jsonl(blender_pose)
    bl_rest = cbb.rest_by_bone(bl_pose, bl_frames)
    delta = cbb.d_matrix(scale)
    delta_inv = cbb.d_inverse(scale)
    rows, unmatched = [], []
    base_motion, replay_motion = 0.0, 0.0
    moving_bones = set()
    for (frame, bone), m_bl in sorted(bl_pose.items()):
        m_ours = ours_pose.get((frame, bone))
        wr_ours = ours_rest.get(bone)
        mr_bl = bl_rest.get(bone)
        if m_ours is None or wr_ours is None or mr_bl is None:
            unmatched.append((bone, frame))
            continue
        s_bl = cbb.mat_mul(m_bl, cbb.mat_inverse(mr_bl))
        s_ours = cbb.mat_mul(m_ours, cbb.mat_inverse(wr_ours))
        want = cbb.mat_mul(cbb.mat_mul(delta, s_ours), delta_inv)
        deviation = max(abs(x - y) for x, y in zip(s_bl, want))
        want_p = [scale * v for v in cbb.swap_yz([m_ours[3], m_ours[7], m_ours[11]])]
        got_p = [m_bl[3], m_bl[7], m_bl[11]]
        base_motion = max(base_motion, away_from_identity(want))
        moved = away_from_identity(s_bl)
        replay_motion = max(replay_motion, moved)
        if moved > STATIC_FLOOR:
            moving_bones.add(bone)
        rows.append({"frame": frame, "bone": bone, "deviation": deviation,
                     "position": max(abs(x - y) for x, y in zip(got_p, want_p))})
    return {"rows": rows, "unmatched": unmatched,
            "over": [row for row in rows if row["deviation"] > tol],
            "worst": max(rows, key=lambda row: row["deviation"]) if rows else None,
            "worst_position": max(rows, key=lambda row: row["position"]) if rows else None,
            "bones": sorted({row["bone"] for row in rows}),
            "frames": sorted({row["frame"] for row in rows}), "tol": tol,
            "base_motion": base_motion, "replay_motion": replay_motion,
            "replay_moving_bones": len(moving_bones)}


def away_from_identity(matrix):
    identity = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    return max(abs(a - b) for a, b in zip(matrix, identity))


def comparator_reading(truth_path, blender_pose, tol=TOL, scale=SCALE):
    argv = [sys.executable, COMPARATOR, "--ours-rest", truth_path, "--ours-pose", truth_path,
            "--blender-rest", blender_pose, "--blender-pose", blender_pose,
            "--tol", repr(tol), "--scale", repr(scale)]
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    text = (proc.stdout or "") + (proc.stderr or "")

    def number(pattern, cast):
        found = re.search(pattern, text)
        return cast(found.group(1)) if found else None

    return {"argv": argv, "rc": proc.returncode, "text": text.strip(),
            "worst": number(r"worst deformation deviation: ([0-9.eE+-]+)", float),
            "over": number(r"samples over tol: (\d+)", int),
            "matched": number(r"matched samples: (\d+)", int)}


def ground_truth_census(path):
    bones, frames = set(), set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            bones.add(record["bone"])
            frames.add(int(record["frame"]))
    return bones, frames


def row_of(comparison, bone, frame):
    for row in comparison["rows"]:
        if row["bone"] == bone and row["frame"] == frame:
            return row
    raise AssertionError("the comparison carries no sample for (bone=%s, frame=%d)" % (bone, frame))


def red_summary(comparison, limit=6):
    lines = ["%d samples out of tolerance (criterion %.1e); worst deformation deviation %.3e (%s @ frame %d); "
             "worst position deviation %.3e (%s @ frame %d)"
             % (len(comparison["over"]), comparison["tol"],
                comparison["worst"]["deviation"], comparison["worst"]["bone"], comparison["worst"]["frame"],
                comparison["worst_position"]["position"], comparison["worst_position"]["bone"],
                comparison["worst_position"]["frame"])]
    for row in comparison["over"][:limit]:
        lines.append("   %s @ frame %d -> deformation %.3e / position %.3e"
                     % (row["bone"], row["frame"], row["deviation"], row["position"]))
    if len(comparison["over"]) > limit:
        lines.append("   ... (%d more)" % (len(comparison["over"]) - limit))
    return "\n".join(lines)


class MmdToolsReplayTest(unittest.TestCase):
    blender = None

    @classmethod
    def setUpClass(cls):
        require_mmdm()
        cls.model = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.work = os.path.join(TMP, "run")
        if os.path.isdir(cls.work):
            shutil.rmtree(cls.work)
        os.makedirs(cls.work)
        cls.product = run_bake(cls.model, cls.motion, os.path.join(cls.work, "physics-on"), "on")
        cls.fk_product = run_bake(cls.model, cls.motion, os.path.join(cls.work, "physics-off"), "off")
        cls.physics = product_physics_evidence(cls.product["vmd"], cls.fk_product["vmd"])
        cls.blender, cls.good, cls.rejected = cls.pick_consumer()
        cls.bad = None
        for note in cls.rejected:
            print("[t74][REJECT] %s" % note)

    @classmethod
    def pick_consumer(cls):
        declared = explicit_path()
        if declared is not None:
            return cls.pick_declared_consumer(declared)
        notes = []
        tried = 0
        for label, path in consumer_candidates():
            if not os.path.isfile(path):
                notes.append("%s -> %s (not there)" % (label, path))
                continue
            tried += 1
            tag = "consumer-%d" % tried
            try:
                comparison = cls.replay(path, cls.product["vmd"], tag)
            except MmToolsUnavailable as exc:
                notes.append("%s -> %s" % (path, exc))
                continue
            if cls.can_replay(comparison):
                return path, comparison, notes
            notes.append(consumer_rejection_note(path, comparison))
        if tried == 0:
            raise unittest.SkipTest(blender_missing_reason())
        raise unittest.SkipTest(no_consumer_reason(notes))

    @classmethod
    def pick_declared_consumer(cls, declared):
        if not os.path.isfile(declared):
            raise ExplicitBlenderBroken(explicit_unusable_reason(declared, "that is not a file (or it does not exist)"))
        try:
            comparison = cls.replay(declared, cls.product["vmd"], "consumer-explicit")
        except MmToolsUnavailable as exc:
            raise ExplicitBlenderBroken(explicit_unusable_reason(declared, str(exc)))
        if not cls.can_replay(comparison):
            raise ExplicitBlenderBroken(explicit_unusable_reason(
                declared, consumer_rejection_note(declared, comparison)))
        return declared, comparison, []

    @classmethod
    def can_replay(cls, comparison):
        return not (comparison["base_motion"] > MOTION_FLOOR
                    and comparison["replay_motion"] < STATIC_FLOOR)

    @classmethod
    def replay(cls, blender, product, tag):
        dump = run_blender_dump(blender, cls.model, product,
                               os.path.join(cls.work, tag + "-blender.jsonl"), START, END)
        comparison = compare_replay(cls.product["truth"], dump["out"])
        comparison["product"] = product
        comparison["dump"] = dump
        comparison["comparator"] = comparator_reading(cls.product["truth"], dump["out"])
        return comparison

    @classmethod
    def red_run(cls):
        if cls.bad is None:
            target = cls.physics["worst_pos"][1] or cls.physics["worst_rot"][1]
            if target is None:
                raise AssertionError("no key in the product was changed by physics => the counter-evidence has no target (this criterion should not exist in the first place)")
            bone, frame = target
            path = os.path.join(cls.work, "product-one-bad-key.vmd")
            at = corrupt_one_key(cls.product["vmd"], path, bone, frame)
            cls.bad = {"bone": bone, "frame": frame, "product": path, "at": at,
                       "replay": cls.replay(cls.blender, path, "corrupt")}
        return cls.bad

    def evidence(self, comparison, note):
        print("[t74] %s" % note)
        print("[t74] blender      : %s" % self.__class__.blender)
        for rejected in self.__class__.rejected:
            print("[t74] candidates replaced: %s" % rejected)
        print("[t74] Blender call: %s" % " ".join(comparison["dump"]["argv"]))
        for line in comparison["dump"]["lines"][:4]:
            print("[t74] dumper: %s" % line)
        print("[t74] did the consumer side move: %d bones (max %.3e away from frame 0) vs %.3e on the reference side"
              % (comparison["replay_moving_bones"], comparison["replay_motion"], comparison["base_motion"]))
        print("[t74] what is compared: the deformation matrix S = W(f)*W(rest)^-1 (D = %g*(x,z,y)), tolerance %.1e"
              % (SCALE, comparison["tol"]))
        print("[t74] samples: %d matched (%d frames x %d bones; %d samples missing)"
              % (len(comparison["rows"]), len(comparison["frames"]), len(comparison["bones"]),
                 len(comparison["unmatched"])))
        if comparison["rows"]:
            print("[t74] worst deformation deviation: %.3e (%s @ frame %d)"
                  % (comparison["worst"]["deviation"], comparison["worst"]["bone"], comparison["worst"]["frame"]))
            print("[t74] worst position deviation: %.3e (%s @ frame %d)"
                  % (comparison["worst_position"]["position"], comparison["worst_position"]["bone"],
                     comparison["worst_position"]["frame"]))
        print("[t74] out of tolerance: %d" % len(comparison["over"]))
        reading = comparison["comparator"]
        print("[t74] ready-made comparator: rc=%s matched=%s worst=%s over=%s (a second reading of the same files)"
              % (reading["rc"], reading["matched"], reading["worst"], reading["over"]))

    def test_mmd_tools_replays_the_baked_product_frame_by_frame(self):
        comparison = self.__class__.good
        note = "positive control: the product that carries physics is replayed frame by frame"
        negative = os.environ.get(CORRUPT_ENV)
        if negative:
            bad = self.__class__.red_run()
            comparison = bad["replay"]
            note = ("negative control $%s=%s: the key (bone=%s, frame=%d) in the product was moved by %s MMD "
                    "units => **this one has to go red**"
                    % (CORRUPT_ENV, negative, bad["bone"], bad["frame"], CORRUPTION_MMD_UNITS))
        self.evidence(comparison, note)
        ours_bones, ours_frames = ground_truth_census(self.__class__.product["truth"])
        self.assertEqual(ours_frames, set(comparison["frames"]),
                         "the two sides do not look at the same frames (%s): ground truth %s vs Blender %s"
                         % (note, sorted(ours_frames), comparison["frames"]))
        self.assertEqual(ours_bones, set(comparison["bones"]),
                         "the two sides do not look at the same bones (%s): ground truth %d vs Blender %d, "
                         "appearing on one side only: %s"
                         % (note, len(ours_bones), len(comparison["bones"]),
                            sorted(ours_bones ^ set(comparison["bones"]))[:12]))
        self.assertEqual(comparison["unmatched"], [],
                         "some samples have no counterpart on one side (%s): %s" % (note, comparison["unmatched"][:8]))
        self.assertEqual(len(comparison["rows"]), FRAMES * len(ours_bones),
                         "the coverage is incomplete (%s): there should be %d samples (%d frames x %d bones), but there are %d"
                         % (note, FRAMES * len(ours_bones), FRAMES, len(ours_bones), len(comparison["rows"])))
        self.assertEqual(len(comparison["over"]), 0,
                         "the per-frame replay disagrees (%s): every sample was expected to be within the %.1e tolerance, actually\n%s"
                         % (note, comparison["tol"], red_summary(comparison)))
        self.assertLessEqual(comparison["worst"]["deviation"], comparison["tol"],
                             "the worst deformation deviation %.3e exceeds the %.1e tolerance (%s, %s @ frame %d)"
                             % (comparison["worst"]["deviation"], comparison["tol"], note,
                                comparison["worst"]["bone"], comparison["worst"]["frame"]))
        self.assertLessEqual(comparison["worst_position"]["position"], comparison["tol"],
                             "the worst position deviation %.3e exceeds the %.1e tolerance (%s, %s @ frame %d)"
                             % (comparison["worst_position"]["position"], comparison["tol"], note,
                                comparison["worst_position"]["bone"], comparison["worst_position"]["frame"]))
        reading = comparison["comparator"]
        self.assertEqual(reading["rc"], 0, "the ready-made comparator went red (%s): rc=%s\n%s" % (note, reading["rc"], reading["text"]))
        self.assertEqual(reading["matched"], len(comparison["rows"]),
                         "the two exits see a different number of samples (%s): comparator %s vs this module %d"
                         % (note, reading["matched"], len(comparison["rows"])))
        self.assertAlmostEqual(reading["worst"], comparison["worst"]["deviation"],
                               delta=max(1e-9, comparison["worst"]["deviation"] * 0.01),
                               msg="the worst deformation deviation of the two exits disagrees (%s): comparator %s vs this module %.6e"
                                   % (note, reading["worst"], comparison["worst"]["deviation"]))

    def test_the_replayed_product_really_carries_physics(self):
        tag = os.environ.get(NO_PHYSICS_ENV)
        product = self.__class__.fk_product if tag else self.__class__.product
        note = ("control arm $%s=%s: the **product of --physics off** is taken as the judged product "
                "=> this one **has to go red**"
                % (NO_PHYSICS_ENV, tag) if tag else "positive control: the judged one is the product that carries physics")
        physics = product_physics_evidence(product["vmd"], self.__class__.fk_product["vmd"])
        replayed = run_bake(self.__class__.model, product["vmd"],
                            os.path.join(self.__class__.work, "replay-physics-keys"), "off")
        world = world_pose_gap(replayed["truth"], self.__class__.fk_product["truth"])
        modes = bone_rigid_modes(self.__class__.model)
        material = material_position_keys(product["vmd"], self.__class__.fk_product["vmd"])
        foreign = sorted(name for name in material if 1 not in modes.get(name, set()))
        comparison = self.__class__.good
        print("[t74] %s" % note)
        print("[t74] judged product: %s (%d bytes, %d keys)"
              % (product["vmd"], product["bytes"], physics["keys_on"]))
        print("[t74] physics-off product: %s (%d keys)" % (self.__class__.fk_product["vmd"], physics["keys_off"]))
        print("[t74] world axis (primary): the product fed back into the evaluator (--physics off = pure FK replay) vs the physics-off evaluation, comparing the world pose frame by frame and bone by bone:"
              "worst position %.6f units @ (frame %d, %s) (floor %.1f); worst rotation %.4f degrees @ (frame %d, %s) (floor %.1f); %d samples"
              % (world["worst_pos"][0], world["worst_pos"][1][1], world["worst_pos"][1][0],
                 WORLD_POSITION_FLOOR, world["worst_rot"][0], world["worst_rot"][1][1], world["worst_rot"][1][0],
                 WORLD_ROTATION_FLOOR_DEG, world["matched"]))
        print("[t74] shape axis (secondary): %d differing rotation keys; the position keys moved at the material scale (> %.0e units) land on %d bones: %s"
              % (physics["moved_rot"], MATERIAL_MMD_UNITS, len(material),
                 "; ".join("%s (%.4f @ frame %d, class %s)"
                           % (name, material[name]["worst"], material[name]["frame"],
                              ",".join(str(m) for m in sorted(modes.get(name, []))) or "no rigid body")
                           for name in sorted(material, key=lambda n: -material[n]["worst"])[:6])))
        print("[t74] bones appearing only in the physics-off copy: %s" % (physics["only_off"] or "(none)"))
        self.assertGreater(world["worst_pos"][0], WORLD_POSITION_FLOOR,
                           "%s: after feeding the product back into the evaluator (pure FK replay), its worst world-position difference against the '--physics off evaluation' "
                           "is only %.6f units < the floor %.1f units (anchored on the cross-arm readings 2.96 / 2.23 / 4.29 of a real MMD capture) "
                           "=> **there is no physics in this product** (%d samples, the worst at %s @ frame %d)"
                           % (note, world["worst_pos"][0], WORLD_POSITION_FLOOR, world["matched"],
                              world["worst_pos"][1][0], world["worst_pos"][1][1]))
        self.assertGreater(world["worst_rot"][0], WORLD_ROTATION_FLOOR_DEG,
                           "%s: the worst rotation difference of the world pose is only %.4f degrees < the floor %.1f degrees => there is no physics in this product "
                           "(the worst at %s @ frame %d)"
                           % (note, world["worst_rot"][0], WORLD_ROTATION_FLOOR_DEG,
                              world["worst_rot"][1][0], world["worst_rot"][1][1]))
        self.assertGreaterEqual(physics["moved_rot"], 100,
                                "%s: the rotation keys of the physics-on/off products of the same input differ by only %d => the judged product carries little physics"
                                % (note, physics["moved_rot"]))
        self.assertGreaterEqual(physics["moved_pos"], 100,
                                "%s: the position keys of the physics-on/off products of the same input differ by only %d => the judged product carries little physics"
                                % (note, physics["moved_pos"]))
        self.assertGreaterEqual(len(physics["bones"]), 20,
                                "%s: the physics moved only %d bones => this criterion is barely judging physics"
                                % (note, len(physics["bones"])))
        self.assertGreaterEqual(len(material), SHAPE_BONES_FLOOR,
                                "%s: only %d bones have **position** keys moved at the material scale (> %.0e units) < the floor %d"
                                " => the shape axis judges nothing (an empty set makes the next one pass vacuously)"
                                % (note, len(material), MATERIAL_MMD_UNITS, SHAPE_BONES_FLOOR))
        self.assertEqual(foreign, [],
                         "%s: among the **position** keys moved at the material scale, %d bones have only a mode 2 rigid body (or no rigid body at all): %s"
                         " => physics was baked into the mode-2 local translation keys (an artifact of the old implementation). A verbatim capture from real MMD judges that the mode-2"
                         " local offsets are exactly the animation (residual <= 4.4e-06 / 34 bones): physics should only land on the mode-2 **rotation** keys and"
                         " the mode-1 position keys. On the base (unfixed) binary this names 25 bones, worst 4.14 units (しっぽ１３);"
                         " after the fix this is empty (all 28 bones moved at the material scale are mode-1 chains)"
                         % (note, len(foreign),
                            "; ".join("%s (%.4f @ frame %d, class %s)"
                                      % (name, material[name]["worst"], material[name]["frame"],
                                         ",".join(str(m) for m in sorted(modes.get(name, []))) or "no rigid body")
                                      for name in foreign[:6])))
        bones = set(physics["bones"])
        rows = [row for row in comparison["rows"] if row["bone"] in bones]
        self.assertEqual(len(rows), FRAMES * len(bones),
                         "the physics bones were not all judged: there should be %d samples (%d frames x %d bones), but there are %d"
                         % (FRAMES * len(bones), FRAMES, len(bones), len(rows)))
        worst = max(rows, key=lambda row: row["deviation"])
        print("[t74] the physics-bone branch: %d bones x %d frames = %d samples, worst deformation deviation %.3e (%s @ frame %d)"
              % (len(bones), FRAMES, len(rows), worst["deviation"], worst["bone"], worst["frame"]))
        self.assertLessEqual(worst["deviation"], comparison["tol"],
                             "replaying the physics-bone branch in mmd_tools is out of tolerance: the worst %.3e > the %.1e tolerance (%s @ frame %d)"
                             % (worst["deviation"], comparison["tol"], worst["bone"], worst["frame"]))

    def test_a_corrupted_frame_of_the_product_turns_the_replay_red(self):
        good = self.__class__.good
        bad = self.__class__.red_run()
        bone, frame = bad["bone"], bad["frame"]
        comparison = bad["replay"]
        self.evidence(comparison, "counter-evidence: the position of the key (bone=%s, frame=%d) in the product "
                      "was moved by %s MMD units (not one other byte was touched)"
                      % (bone, frame, CORRUPTION_MMD_UNITS))
        clean = row_of(good, bone, frame)
        self.assertLessEqual(clean["deviation"], comparison["tol"],
                             "(bone=%s, frame=%d) is already out of tolerance on the good product (%.3e > %.1e) => this edit is not the cause of the red"
                             % (bone, frame, clean["deviation"], comparison["tol"]))
        self.assertTrue(comparison["over"],
                        "after corrupting one frame of the product this criterion was green anyway (tolerance %.1e, worst %.3e) => it is not looking at the product"
                        % (comparison["tol"], comparison["worst"]["deviation"]))
        red = {(row["bone"], row["frame"]) for row in comparison["over"]}
        self.assertIn((bone, frame), red,
                      "the red does not name the point that was changed (bone=%s, frame=%d):\n%s" % (bone, frame, red_summary(comparison)))
        damaged = row_of(comparison, bone, frame)
        self.assertGreater(damaged["deviation"], comparison["tol"],
                           "the changed point is still green (%.3e <= the %.1e tolerance) => the criterion lacks resolving power"
                           % (damaged["deviation"], comparison["tol"]))
        self.assertIn(comparison["worst"]["frame"], (frame - 1, frame, frame + 1),
                      "the worst deviation is not near the changed frame (the worst is at frame %d, the change was at frame %d) => the red is not caused by that change"
                      % (comparison["worst"]["frame"], frame))
        self.assertLessEqual({row["frame"] for row in comparison["over"]}, {frame - 1, frame, frame + 1},
                             "a change to one key can only affect its own interpolation span (frame %d), yet the red landed on other frames: %s"
                             % (frame, sorted({row["frame"] for row in comparison["over"]})))
        print("[t74] good product %.3e -> damaged product %.3e (tolerance %.1e, amplified %.0f times); %d red, all at frames %s"
              % (clean["deviation"], damaged["deviation"], comparison["tol"],
                 damaged["deviation"] / max(clean["deviation"], 1e-12), len(comparison["over"]),
                 sorted({row["frame"] for row in comparison["over"]})))


class BlenderIsAnInputNotAPrerequisiteTest(unittest.TestCase):

    EMPTY_SOURCES = ("PATH", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA")

    def test_an_explicit_path_that_is_not_usable_turns_red_and_never_falls_back(self):
        forced = os.path.join(TMP, "no-such-blender", "blender.exe")
        with mock.patch.dict(os.environ, {BLENDER_ENV: forced}):
            self.assertIsNone(blender_path(), "when explicitly pointed at a position that does not exist, blender_path() has to say none (no fallback)")
            with self.assertRaises(ExplicitBlenderBroken) as ctx:
                require_blender()
            reason = str(ctx.exception)
        print("[t74][RED-REASON] " + reason)
        self.assertIsInstance(ctx.exception, AssertionError,
                              "an explicit mistake must be an AssertionError (a failure/error), never any other signal")
        self.assertNotIsInstance(ctx.exception, unittest.SkipTest,
                                 "an explicit mistake must **not** skip: that would let a mistyped variable downgrade the criterion to not-run-this-time")
        self.assertIn(forced, reason, "the red must name the value it read: %s" % reason)
        self.assertIn("does not fall back", reason, "the red has to make clear that an explicit value is authoritative and never falls back")
        refused = dsh_root.render(candidate_census(explicit=forced), exists=os.path.isfile)
        self.assertIn(refused, reason, "the red must list every candidate it refused to fall back to, line by line (in lookup order): %s" % reason)
        self.assertIn("blender.exe", reason, "the red has to name blender.exe as the thing to add")
        self.assertIn(FETCH_COMMAND, reason, "the red has to carry the fetch-back command")

    def test_an_explicit_path_whose_blender_has_no_mmd_tools_also_turns_red(self):
        reason = explicit_unusable_reason("C:\\somewhere\\blender.exe",
                                          str(MmToolsUnavailable("C:\\somewhere\\blender.exe",
                                                                 ["[blender_dump] mmd_tools could not be enabled under any of: a, b"])))
        print("[t74][RED-REASON] " + reason)
        self.assertIn("mmd_tools could not be enabled", reason, "the red has to carry the dumper own conclusion")
        self.assertIn("does not fall back", reason)
        self.assertIn(FETCH_COMMAND, reason)
        self.assertNotIn("did not run this time", reason, "this is a red, not not-run-this-time")

    def test_nothing_given_and_nothing_found_skips_with_every_candidate_and_the_fetch_command(self):
        empty = os.path.join(TMP, "empty-sources")
        os.makedirs(empty, exist_ok=True)
        patched = dict((name, empty) for name in self.EMPTY_SOURCES)
        with mock.patch.dict(os.environ, patched):
            os.environ.pop(BLENDER_ENV, None)
            self.assertIsNone(shutil.which("blender"), "after emptying PATH it must not still find blender by name")
            census = candidate_census()
            self.assertEqual(census, [],
                             "the automatic candidates of this run must be empty (otherwise this case is not testing 'not a single one found'): %s" % census)
            self.assertIsNone(blender_path(), "with an empty source it has to say none")
            with self.assertRaises(unittest.SkipTest) as ctx:
                require_blender()
            reason = str(ctx.exception)
        print("[t74][SKIP-REASON] " + reason)
        self.assertNotIsInstance(ctx.exception, AssertionError,
                                 "not given and not found is a skip, not a failure (it simply did not run this time)")
        self.assertIn("blender.exe", reason, "the skip reason has to name the concrete file that is missing")
        self.assertIn("$%s" % BLENDER_ENV, reason, "the skip reason has to make clear that the explicit input was not given either")
        for source in SEARCH_SOURCES:
            self.assertIn(source, reason, "the reason must say which sources were looked for: %s" % source)
        self.assertIn("did not run this time", reason, "this is a skip (not a red)")
        self.assertIn(FETCH_COMMAND, reason, "the skip reason has to carry the fetch-back command")
        self.assertIn(os.path.basename(empty), reason,
                      "when the source list is empty it must still say that not a single candidate was enumerated: %s" % reason)
        real = dsh_root.render(candidate_census(), exists=os.path.isfile)
        print("[t74] the candidate table on this machine (without emptying the sources): %s" % (real or "(empty)"))

    def test_an_explicit_path_is_authoritative_and_accepts_an_install_directory(self):
        mine = os.path.join(TMP, "fake-install", "blender.exe")
        os.makedirs(os.path.dirname(mine), exist_ok=True)
        with open(mine, "w", encoding="utf-8") as handle:
            handle.write("not really Blender -- this case only judges *which* path is taken\n")
        with mock.patch.dict(os.environ, {BLENDER_ENV: mine}):
            self.assertEqual(blender_path(), mine, "the one given explicitly is the one that gets used")
            self.assertEqual(require_blender(), mine, "an explicitly given existing file has to be used (no guessing at something else)")
        with mock.patch.dict(os.environ, {BLENDER_ENV: os.path.dirname(mine)}):
            self.assertEqual(blender_path(), mine,
                             "pointing at an install directory has to be accepted too "
                             "(<dir>\\blender.exe)")
        print("[t74] explicit input is authoritative: $%s=%s is adopted as given (a directory shape is accepted too)" % (BLENDER_ENV, mine))

    def test_the_extension_arm_names_every_extension_directory_and_the_fetch_command(self):
        dirs = [("4.5\\extensions\\user_default\\mmd_tools", os.path.join(TMP, "ext", "mmd_tools")),
                ("4.5\\extensions\\blender_org\\mmd_tools", os.path.join(TMP, "ext-org", "mmd_tools"))]
        lines = ["[blender_dump] mmd_tools could not be enabled under any of: bl_ext.blender_org.mmd_tools, "
                 "bl_ext.user_default.mmd_tools, mmd_tools"]
        reason = mmd_tools_missing_detail("C:\\somewhere\\blender.exe", lines, dirs)
        print("[t74][SKIP-REASON] " + reason)
        self.assertIn("blender.exe", reason, "the skip reason has to name which copy of Blender")
        self.assertIn("mmd_tools could not be enabled", reason, "the reason has to carry the dumper own conclusion (which module names it tried)")
        self.assertIn(dsh_root.render(dirs, exists=os.path.isdir), reason,
                      "when mmd_tools is not found it must list the extension directories it looked for, line by line: %s" % reason)
        self.assertIn(FETCH_COMMAND, reason, "the skip reason has to carry the fetch-back command")
        real = mmd_tools_extension_dirs()
        print("[t74] %d extension directory candidates under %%APPDATA%% on this machine: %s"
              % (len(real), dsh_root.render(real, exists=os.path.isdir)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
