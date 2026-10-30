#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07 的样机与判词：预滚只走宿主骨。

三份样机由本模块写下 spec、由产品自己的 generate_fixtures 写出来（落在 build/test-tmp 下，不进 assets/）：

    base  4 根骨（根 bone.center；刚体宿主 bone.arm 与 bone.neck；旁支 bone.head），2 份刚体
    wide  8 根骨（base 的 4 根 + 四根一根刚体都不挂的旁支），2 份刚体，挂在同样那两根骨上
    free  5 根骨，一份刚体都没有

判词只有两件：这一格（preroll_bone_reads）跟着宿主骨数走，以及零刚体的模型一次都不被它访问。
333 与 334 两个模块共用这里的判词函数：一个在干净臂上要求它是绿的，一个在注入臂上要求它必红。
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

#: 两个测试模块同时跑（runner 按模块分块并行），所以每份样机只落在自己那一格下：一个模块清目录不会把另一个
#: 模块正在读的 pmx 删掉。
TMP = tmp_root.tmp_dir("t333-preroll-host-bones")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
_MODELS = {}


def use(namespace):
    """给这个模块自己那一格：样机、读数与反证两臂都落在它下面。"""
    global TMP
    TMP = tmp_root.tmp_dir("t333-preroll-host-bones-" + namespace)
    _MODELS.clear()


#: 这一族的产品级注入：本模块的判据要能说出"注入不在这里"，所以先把自己环境里的清掉。
INJECTIONS = ("MMDM_PHYSICS_ALL_BONES", "MMDM_PHYSICS_STUCK_BONE_ACCESS", "MMDM_PHYSICS_NO_POSE_SEED",
              "MMDM_PHYSICS_NO_GROUND", "MMDM_PHYSICS_NO_WRITEBACK_GATE", "MMDM_PHYSICS_EAGER_BONE_REPORT",
              "MMDM_PHYSICS_CONTINUE_RESETS", "MMDM_PHYSICS_SNAPSHOT_NUDGE", "MMDM_PHYSICS_NO_INERTIA_UPDATE",
              "MMDM_PHYSICS_SNAPSHOT_INTERVAL", "MMDM_PHYSICS_SNAPSHOT_CAPACITY", "MMDM_PHYSICS_SNAPSHOT_SKIP",
              "MMDM_PHYSICS_SNAPSHOT_LIFECYCLE")
ALL_BONES_ENV = "MMDM_PHYSICS_ALL_BONES"

FRAMES = 3
SUBSTEPS = 2
BLEND_STEPS = 2
HOLD_STEPS = 3
PREROLL = "%d,%d" % (BLEND_STEPS, HOLD_STEPS)
#: 这一趟预滚最多能把姿态摆几次：blend 步一次、hold 步一次，再有一次把目标姿态在收尾摆正。
BLENDS_AT_MOST = BLEND_STEPS + HOLD_STEPS + 1

SPARES = {"base": ("bone.head",),
          "wide": ("bone.head", "bone.elbow", "bone.wrist", "bone.knee", "bone.ankle"),
          "free": ("bone.head", "bone.knee")}

#: 刚体挂在 bone.arm（follow-bone，球）与 bone.neck（physics，胶囊）上：前者被预滚的姿态摆着走，后者在预滚里
#: 下落。两份刚体都不挂在旁支骨上，所以"宿主骨数"与"总骨数"在这三份样机上不是同一个数。
KINEMATIC_BONE = "bone.arm"
DYNAMIC_BONE = "bone.neck"


def clean_environment(**overrides):
    environment = dict(os.environ)
    for name in INJECTIONS:
        environment.pop(name, None)
    environment.update(overrides)
    return environment


def run_cli(*argv, env=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=clean_environment(**(env or {})))


def spec_text(fixture, spares, bodies):
    lines = ["fixture " + fixture, "",
             'pmx version=2.0 model_name="model.structure-group" model_name_en="%s"' % fixture, "",
             'material name="material.bare" name_en="bare" index_count=6', "",
             'bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0)'
             ' flags=(rotatable, movable, visible, controllable)',
             'bone name="%s" name_en="arm" position=(1,9,0) parent_index="bone.center" tail_offset=(0,1,0)'
             % KINEMATIC_BONE,
             'bone name="%s" name_en="neck" position=(-1,9,0) parent_index="bone.center" tail_offset=(0,1,0)'
             % DYNAMIC_BONE]
    for spare in spares:
        lines.append('bone name="%s" name_en="%s" position=(0,12,0) parent_index="bone.center" tail_offset=(0,1,0)'
                     % (spare, spare.split(".")[-1]))
    lines += ["",
              'quad bone="%s" center=(1,9,0) right=(1,0,0) up=(0,1,0) half=(0.5,0.5) normal=(0,0,-1)'
              ' winding=forward' % KINEMATIC_BONE,
              ""]
    if bodies:
        lines += ['rigid_body name="rigid-body.ball" name_en="ball" bone_index="%s" group=0 mask=65535'
                  ' shape=sphere size=(0.5,0.5,0.5) position=(1,9,0) rotation=(0,0,0) mass=0 move_damping=0.5'
                  ' rotation_damping=0.5 restitution=0.1 friction=0.5 mode=static' % KINEMATIC_BONE,
                  'rigid_body name="rigid-body.capsule" name_en="capsule" bone_index="%s" group=1 mask=65534'
                  ' shape=capsule size=(0.2,0.4,0.2) position=(-1,10,0) rotation=(0,0,0) mass=1 move_damping=0.2'
                  ' rotation_damping=0.3 restitution=0.2 friction=0.6 mode=dynamic' % DYNAMIC_BONE,
                  ""]
    lines += ['vmd version=2 model_name="model.structure-group" kind=model_motion measures=bone', "",
              'bone_key bone_name="%s" frame=0 position=(0,0,0) rotation=(0,0,0,1)' % KINEMATIC_BONE,
              'bone_key bone_name="%s" frame=%d position=(0,1,0) rotation=(0,0.258819,0,0.965926)'
              % (KINEMATIC_BONE, FRAMES + 1),
              ""]
    return "\n".join(lines)


def the_models():
    if _MODELS:
        return _MODELS
    spec_dir = os.path.join(TMP, "specs")
    out_dir = os.path.join(TMP, "models")
    for directory in (spec_dir, out_dir):
        shutil.rmtree(directory, ignore_errors=True)
        os.makedirs(directory, exist_ok=True)
    for fixture, spares in SPARES.items():
        path = os.path.join(spec_dir, fixture + ".spec")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(spec_text(fixture, spares, bodies=fixture != "free"))
    proc = run_cli("generate_fixtures", "--spec-dir", spec_dir, "--output-dir", out_dir)
    if proc.returncode != 0:
        raise AssertionError("the product would not write the fixtures this module judges (rc=%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    for fixture in SPARES:
        base = os.path.join(out_dir, fixture)
        if not os.path.isfile(base + ".pmx") or not os.path.isfile(base + ".vmd"):
            raise AssertionError("the product named no bytes for %r (it wrote %r): %s"
                                 % (fixture, sorted(os.listdir(out_dir)), proc.stdout[-800:]))
        _MODELS[fixture] = {"model": base + ".pmx", "motion": base + ".vmd"}
    return _MODELS


def probe(tag, fixture, second=None, env=None, ground_truth=False):
    models = the_models()
    path = os.path.join(TMP, tag + ".json")
    truth = os.path.join(TMP, tag + ".truth.jsonl")
    for stale in (path, truth):
        if os.path.isfile(stale):
            os.remove(stale)
    argv = ["physics_probe", "--model", models[fixture]["model"], "--motion", models[fixture]["motion"]]
    if second is not None:
        argv += ["--model2", models[second]["model"]]
    argv += ["--frames", str(FRAMES), "--substeps", str(SUBSTEPS), "--preroll", PREROLL, "--output", path]
    if ground_truth:
        argv += ["--ground-truth", truth]
    proc = run_cli(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    written = None
    if os.path.isfile(truth):
        with open(truth, "rb") as handle:
            written = handle.read()
    return proc, data, written


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s: physics_probe failed (rc=%d):\n%s\n%s"
                             % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s: physics_probe wrote no --output document:\n%s" % (where, proc.stdout))


def frames_of(data, where):
    frames = (data or {}).get("frames")
    if not isinstance(frames, list) or not frames:
        raise AssertionError("%s: the reading carries no frames section (it reads %r)" % (where, frames))
    return frames


def cell(frame, name, where, at):
    if name not in frame:
        raise AssertionError("%s: frame %d carries no %r cell (it reads %r)" % (where, at, name, frame))
    return frame[name]


def reads_of(data, where):
    """这一跑自报的骨访问次数，每一帧一格。"""
    return [cell(frame, "preroll_bone_reads", where, at) for at, frame in enumerate(frames_of(data, where))]


def bone_rows(data, where):
    rows = frames_of(data, where)[0].get("bones")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the reading carries no bone rows (%r): the bone count this criterion compares"
                             " against would be a number this module made up" % (where, rows))
    return rows


def bodies_of(data):
    return (data or {}).get("rigid_bodies") or []


def host_bones_of(data):
    """带刚体那份模型的宿主骨：刚体行自己报它挂在哪根骨上，去重就是索引。"""
    return sorted({body["bone"] for body in bodies_of(data) if body.get("model") == 0 and body.get("bone", -1) >= 0})


def cost_problems(data, where):
    """这一格跟着宿主骨数走：非零、每帧同一格，且不超过宿主骨数乘这一趟预滚最多摆几次。

    返回（判词、这一跑的读数、宿主骨数与总骨数）。"""
    problems = []
    reads = reads_of(data, where)
    bones = len(bone_rows(data, where))
    hosts = host_bones_of(data)
    if not hosts:
        problems.append("%s: the rigid body rows name no host bone, so this cell would be about nothing" % where)
        return problems, reads[0] if reads else None, (len(hosts), bones)
    if len(hosts) >= bones:
        problems.append("%s: the model that holds the rigid bodies has %d bone(s) and %d of them carry a rigid body:"
                        " this project cannot tell 'only the host bones' from 'every bone'"
                        % (where, bones, len(hosts)))
    if reads and min(reads) <= 0:
        problems.append("%s: preroll_bone_reads=%r with a pre-roll of %s, expected more than 0: no bone was read at"
                       " all, so a counter that never moves would look like a pre-roll that got cheap" % (where, reads,
                                                                                                        PREROLL))
    if len(set(reads)) > 1:
        problems.append("%s: preroll_bone_reads reads %r over %d frame(s), expected one and the same number: the"
                        " pre-roll is paid once when the world is built, not once per frame" % (where, reads, len(reads)))
    ceiling = len(hosts) * BLENDS_AT_MOST
    everything = bones * BLENDS_AT_MOST
    if reads and max(reads) > ceiling:
        problems.append("%s: preroll_bone_reads=%r, expected at most %d (the %d host bone(s) of the model that holds"
                        " the rigid bodies, times the %d time(s) this pre-roll of %s can put a pose in place: %d blend"
                        " step(s) + %d hold step(s) + the one that puts the target pose in place): got %r"
                        % (where, reads, ceiling, len(hosts), BLENDS_AT_MOST, PREROLL, BLEND_STEPS, HOLD_STEPS,
                           max(reads)))
    elif reads and not max(reads) < everything:
        problems.append("%s: preroll_bone_reads=%r and this model has %d bone(s) of which %d carry a rigid body:"
                        " expected fewer than %d (every bone, %d time(s)), which is what walking the whole model"
                        " would cost: got %r" % (where, reads, bones, len(hosts), everything, BLENDS_AT_MOST,
                                                 max(reads)))
    return problems, (reads[0] if reads else None), (len(hosts), bones)


def invariance_problems(this, other, where):
    """两条臂的这一格必须相同（骨数翻倍 / 加一份零刚体的模型）。"""
    problems = []
    here = reads_of(this, where)
    there = reads_of(other, "the arm it is compared with")
    for at in range(max(len(here), len(there))):
        got = here[at] if at < len(here) else None
        want = there[at] if at < len(there) else None
        if got != want:
            problems.append("%s: preroll_bone_reads=%r on frame %d, expected %r (the reading of the arm this one"
                            " adds bones or a model to): got %r" % (where, got, at, want, got))
    return problems


def skipped_problems(data, expected, where):
    problems = []
    for at, frame in enumerate(frames_of(data, where)):
        skipped = cell(frame, "models_skipped", where, at)
        if skipped != expected:
            problems.append("%s: frame %d reads models_skipped=%r, expected %d (the models of this project that"
                            " declare no rigid body): got %r" % (where, at, skipped, expected, skipped))
    return problems


def frame_bytes(data, where):
    """两臂的帧字节：刚体行与骨行。"""
    return [(frame.get("frame"), frame.get("bodies"), frame.get("bones")) for frame in frames_of(data, where)]
