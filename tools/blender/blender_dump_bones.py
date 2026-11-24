#!/usr/bin/env python3
r"""Dump bone world matrices from headless Blender + mmd_tools as JSONL.

Each line is {"frame": MMD frame, "bone": name_j, "m": 16 row-major numbers}.
mmd_tools' module name depends on where the extension is installed, so all known
names are tried and the loaded one matched by suffix. Bone names use name_j and
empty ones are dropped because mmd_tools invents dummy bones. The scene frame is
set to 0 before importing a VMD so the frame numbers match.

Usage:
  blender.exe --background --python tools/blender/blender_dump_bones.py -- \
      --pmx MODEL [--vmd MOTION] --out OUT.jsonl --start 0 --end 100 \
      [--scale 0.08] [--step 1] [--flip-y 1]

--flip-y negates the Blender y row and must make a comparison fail; without it
there is no proof that the check can fail.
"""

import argparse
import json
import os
import sys

import bpy

#: mmd_tools 装在哪，模块名就不一样，全部试一遍。
MMD_TOOLS_MODULES = (
    "bl_ext.blender_org.mmd_tools",
    "bl_ext.user_default.mmd_tools",
    "mmd_tools",
)
MODEL_TYPES = {"MESH", "ARMATURE", "MORPHS"}


def log(*a):
    print("[blender_dump]", *a, flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="blender_dump_bones.py")
    ap.add_argument("--pmx", required=True)
    ap.add_argument("--vmd", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--scale", type=float, default=0.08)
    ap.add_argument("--flip-y", type=int, default=0)
    return ap.parse_args(argv)


def reset_scene():
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in (bpy.data.armatures, bpy.data.actions, bpy.data.meshes, bpy.data.materials):
        for block in list(collection):
            if block.users == 0:
                collection.remove(block)


def enabled_mmd_tools():
    """已加载的 mmd_tools 模块名（没有就 None），按后缀认。"""
    for name in sorted(bpy.context.preferences.addons.keys()):
        if name.rsplit(".", 1)[-1] == "mmd_tools":
            return name
    return None


def ensure_mmd_tools():
    loaded = enabled_mmd_tools()
    if loaded:
        log("mmd_tools module:", loaded, "(already enabled)")
        return True
    for module in MMD_TOOLS_MODULES:
        try:
            bpy.ops.preferences.addon_enable(module=module)
        except Exception as exc:  # noqa: BLE001
            log("addon_enable FAILED:", module, repr(exc))
            continue
        loaded = enabled_mmd_tools()
        if loaded:
            log("mmd_tools module:", loaded, "(enabled just now)")
            return True
    log("mmd_tools could not be enabled under any of:", ", ".join(MMD_TOOLS_MODULES))
    return False


def select_only(objs):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[-1] if objs else None


def main():
    args = parse_args()
    if not os.path.isfile(args.pmx):
        log("pmx not found:", args.pmx)
        return 2
    reset_scene()
    if not ensure_mmd_tools():
        log("mmd_tools could not be enabled")
        return 3
    log("blender", bpy.app.version_string, "| scale", args.scale)

    res = bpy.ops.mmd_tools.import_model(filepath=args.pmx, scale=args.scale, types=MODEL_TYPES, clean_model=True)
    log("import_model:", res)
    armature = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if armature is None:
        log("no armature after import_model")
        return 4

    if args.vmd:
        if not os.path.isfile(args.vmd):
            log("vmd not found:", args.vmd)
            return 2
# 导入前把当前帧设到 0，否则 mmd_tools 的帧号会偏移。
        bpy.context.scene.frame_set(0)
        root = armature
        while root.parent is not None:
            root = root.parent
        select_only([root])
        res = bpy.ops.mmd_tools.import_vmd(
            filepath=args.vmd,
            scale=args.scale,
            margin=0,
            bone_mapper="PMX",
            create_new_action=True,
            update_scene_settings=False,
            use_nla=False,
            log_level="WARNING",
        )
        log("import_vmd:", res, "scene.frame_current:", bpy.context.scene.frame_current)
        armature = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
        if armature is None:
            log("no armature after import_vmd")
            return 4

    scene = bpy.context.scene
    if scene.render.fps != 30:
        log("NOTE: scene fps is", scene.render.fps, "(MMD 30 is guaranteed by the VMD timeline; here it only affects continuous interpolation)")
    scene.frame_start = 0
    scene.frame_end = max(0, args.end)

    pose_bones = list(armature.pose.bones)
    named = [pb for pb in pose_bones if pb.mmd_bone.name_j]
    log("bones", len(pose_bones), "with name_j", len(named), "(dummy/empty filtered)")

    written = 0
    with open(args.out, "w", encoding="utf-8") as handle:
        for frame in range(args.start, args.end + 1, args.step):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            obj_world = armature.matrix_world
            for pb in named:
                m = obj_world @ pb.matrix
                values = [m[r][c] for r in range(4) for c in range(4)]
                if args.flip_y:
                    for c in range(4):
                        values[4 + c] = -values[4 + c]
                handle.write(
                    json.dumps(
                        {"frame": frame, "bone": pb.mmd_bone.name_j, "m": values},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                written += 1
            if frame == args.start or frame == args.end or (frame - args.start) % 100 == 0:
                log("frame", frame, "done")
    log("wrote", written, "samples to", args.out)
    log("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
