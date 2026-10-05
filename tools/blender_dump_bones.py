#!/usr/bin/env python3
"""blender_dump_bones.py -- headless Blender + mmd_tools bone-world-matrix dumper (ticket 06).

导入 PMX（可选再导一个 VMD），逐帧把每根骨的世界矩阵 dump 成 JSONL，一行一个 (frame, bone) 样本：

    {"frame": <MMD 帧号>, "bone": "<pose_bone.mmd_bone.name_j>", "m": [16 个数]}

要点（都来自 .scratch/cli-bake-pipeline/recon/blender-recon.md 的既有实测，别重新发现）：
  * mmd_tools 是扩展：模块名随**装在哪**变（extensions.blender.org 的在线仓库 = bl_ext.blender_org.mmd_tools，
    用户扩展目录 = bl_ext.user_default.mmd_tools，老式 scripts/addons = mmd_tools），下面按后缀认。
    不要用 --factory-startup（扩展不启用）。
  * 骨名一律用 pose_bone.mmd_bone.name_j 并**过滤空值**（mmd_tools 会自造 dummy 骨）。
  * 导入 VMD 之前先 scene.frame_set(0)：这样 Blender 帧号 == VMD 帧号（否则默认 +1）。
  * m 是 Blender 坐标系与 Blender 单位下的原始矩阵（行主序）。MMD 空间的换算在比较脚本里做
    （mmd_tools 的 PMX 导入用的是 Vector.xzy * scale，即 Blender = s * (x, z, y)）。

用法：
  blender.exe --background --python tools/blender_dump_bones.py -- \
      --pmx D:\...\那份第三方模型见证 [--vmd D:\...\baked.vmd] --out D:\...\out.jsonl \
      --start 0 --end 100 [--scale 0.08] [--step 1] [--flip-y 1]

  --rest N     等价于不给 --vmd（静置姿态），用来算「形变矩阵」S = W(f) * W(rest)^-1。
  --flip-y 1   故意把 Blender 的 y 取反：专供反证 —— 没有它就无法证明这个检查会真的失败。
"""

import argparse
import json
import os
import sys

import bpy

#: mmd_tools 装在哪，它的模块名就不一样（同一个扩展，三个来源三个名字）—— 全部试一遍。
MMD_TOOLS_MODULES = (
    "bl_ext.blender_org.mmd_tools",   # extensions.blender.org 的在线仓库
    "bl_ext.user_default.mmd_tools",  # 手动放进用户扩展目录
    "mmd_tools",                      # 老式 scripts/addons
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
    """已经加载的 mmd_tools 模块名（没有就是 None）—— 按后缀认，不认死一个名字。"""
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
        # 导入前把当前帧设到 0：mmd_tools 的帧号 = vmd 帧号 + scene.frame_current + margin。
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
                    # 只翻 y 行：任何 y 非零的骨都会超差 —— 反证开关。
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
