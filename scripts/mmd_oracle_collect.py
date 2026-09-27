#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09 的 oracle 采集脚本：在**真实 MikuMikuDance** 里由 MMDBridge 加载，逐帧采骨骼世界矩阵。

这不是一个能在命令行跑的工具，也**不进 CI**。它必须：
  1. 手工复制到 <MMD>/mmdbridge_scripts/ 下；
  2. 在 MMD 里通过 MMDBridge 菜单把它选成当前脚本（Settings 里 ScriptName，或插件面板的下拉框）；
  3. 用 MMD 的「渲染到 AVI 文件」驱动逐帧 —— MMDBridge 只在 RecWindow 存在期间调用脚本，
     见 D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:2425-2428（IsValidFrame = g_isAviExporting）
     与 :118（RecWindow 创建时置真）。

MMDBridge 的调用约定（照抄自它的源码，不是猜的）：
  * 脚本以**整份文本**被 py::eval<py::eval_statements> 执行到 __main__.__dict__
    （d3d9.cpp:1627-1632 run_python_script()）——所以本文件是**顶层脚本**，
    **每个导出帧整份重跑一次**，没有 main() 入口、没有 argv。
  * 因此不要依赖 __file__（未定义）；配置从 MMDM_ORACLE_CONFIG 或
    <base_path>/mmdbridge_scripts/mmd_oracle_collect.config.json 读。
  * 模块级全局变量在帧与帧之间是保留的（同一个 __main__ 字典），但脚本会在 start_frame 被
    reload（d3d9.cpp:2493），所以状态最终以**磁盘上的文件**为准。
  * 同一个目标帧只会被调用一次（d3d9.cpp:2496-2500 的 exportedFrames 去重）。

用到的 MMDBridge Python API（d3d9.cpp:1509-1585 注册）：
  get_object_size()             -> d3d9.cpp:1255
  get_object_filename(at)       -> d3d9.cpp:1283
  get_bone_size(at)             -> d3d9.cpp:1260
  get_bone_name(at, bone_index) -> d3d9.cpp:1310（CP932 -> UTF-8）
  get_bone_matrix(at, bone_index) -> d3d9.cpp:1327（D3DMATRIX 摊平成 16 个 float）
  get_frame_number()/get_start_frame()/get_end_frame()/get_export_fps()/get_base_path()/get_hwnd()

★ 矩阵布局（本票最重要的接口结论，硬要求写进 Comments）★
  get_bone_matrix 摊平的是 D3DMATRIX 的 m[row][col]，而 D3D / D3DX 是**行向量**约定
  （p' = p * M），平移在第 4 行 —— 也就是摊平后的下标 12/13/14。
  MMDBridge 自己的 vmd.cpp:660-667 把 D3DMATRIX 原样塞进 Imath::Matrix44，随后在
  vmd.cpp:725-727 用 local[3][0..2] 取平移，正是这个约定。
  而我们的 dump_bones（src/eval/dump_bones_operator.cpp:6-7）是**行主序 + 列向量**约定，
  平移在下标 3/7/11（= 同一矩阵的转置）。
  所以采集时必须 **转置**，否则两侧不同构、比较器会读出完全不同的平移。
  默认 matrix_layout = "dump_bones"（转置）；想原样记录 D3DMATRIX 就设 "d3dmatrix"。

没有 MMD 环境时（普通 python 解释器、CI、本仓库的测试），本脚本会明确失败：
打印「此脚本必须在 MMDBridge 环境内的 MMD 中运行」并以 rc=3 退出，**不会**创建任何文件、
也绝不会看起来像跑过了。
"""
import sys

_MMD_REQUIRED_MESSAGE = "此脚本必须在 MMDBridge 环境内的 MMD 中运行（MMDBridge 是 MMD 的 GUI 插件）"
_USAGE = """
用法（人工步骤，不是命令行工具）：

  1. 把本文件复制到 <MikuMikuDance 目录>/mmdbridge_scripts/ 下；
  2. 在 MMD 里点 MMDBridge 菜单 -> 插件设置，把 ScriptName 选成 mmd_oracle_collect.py，
     StartFrame / EndFrame / ExportFPS 设成你要采的帧区间（ExportFPS 必须是 30）；
  3. 配好同一目录下的 mmd_oracle_collect.config.json（或用环境变量 MMDM_ORACLE_CONFIG
     指向别处的配置文件），至少要有 output_dir；
  4. 在 MMD 里载入自造样机 + 动作，点「渲染到 AVI 文件」（脚本只在 AVI 导出期间被调用）；
  5. 导出结束后 <output_dir>/ 下会有 oracle.jsonl 与 provenance.json，
     把它们连同 sha256 记录到 assets/oracle/ 下（见 assets/oracle/README.md 与
     docs/mmd-oracle-refresh.md）。

配置文件的键（都有默认值）：
  output_dir         必填/默认 <MMD>/out/oracle/      产物目录（oracle.jsonl + provenance.json）
  objects            [0] 或 "all"，默认 "all"          采哪几个模型实例
  bones              "all" 或 ["骨名", ...] / [序号]   采哪些骨，默认全部
  matrix_layout      "dump_bones"（默认，转置）| "d3dmatrix"（原样）
  sample             样机名，默认取 output_dir 的最后一段，写进 provenance
  operator           执行人（人工步骤必须留名）
  model_path / motion_path / mmdbridge_version / mmd_version / notes   写进 provenance；能自动填的会覆盖

在普通解释器里跑（包括 --help / 无参数）都会打印上面这段话并以 rc=3 退出。
"""

# MMDBridge 用 PyImport_AppendInittab 注册内建模块 mmdbridge（d3d9.cpp:1599），
# 所以 import 成功 == 真的在 MMDBridge 环境里。反之在普通解释器里必然 ImportError。
_IN_MMDBRIDGE = False
try:
    import mmdbridge as _mmdbridge
    from mmdbridge import (get_object_size, get_object_filename, get_bone_size, get_bone_name,
                           get_bone_matrix, get_frame_number, get_start_frame, get_end_frame,
                           get_export_fps, get_base_path, messagebox)
    _IN_MMDBRIDGE = True
except ImportError:
    _IN_MMDBRIDGE = False

if not _IN_MMDBRIDGE:
    sys.stderr.write(_MMD_REQUIRED_MESSAGE + "\n")
    sys.stderr.write(_USAGE)
    sys.stderr.write("\n[FAIL] 没有检测到 MMDBridge 的 mmdbridge 模块，未采集任何数据（rc=3）。\n")
    sys.exit(3)


# =====================================================================================
# 以下只在 MMDBridge 环境（真实 MMD）里执行。上面已经拦住"没有 MMD"的情况。
# =====================================================================================
import datetime
import hashlib
import json
import os
import shutil
import time

MMD_FPS = 30.0
DEFAULT_CONFIG_FILENAME = "mmd_oracle_collect.config.json"
PROVENANCE_SCHEMA = "mmdm.oracle.provenance/1"
# 帧与帧之间保留的状态：脚本被整份重跑，但 __main__ 字典是同一个，
# 所以用 globals().setdefault 拿回上一帧写进去的那个 dict。
_STATE = globals().setdefault("MMDM_ORACLE_COLLECT_STATE", {})


def _log(message):
    try:
        if sys.stdout is not None:
            sys.stdout.write("[mmd_oracle_collect] %s\n" % message)
            sys.stdout.flush()
    except Exception:
        pass


def _warn(message):
    try:
        if sys.stderr is not None:
            sys.stderr.write("[mmd_oracle_collect] %s\n" % message)
            sys.stderr.flush()
    except Exception:
        pass


def _messagebox(message):
    try:
        messagebox(str(message))
    except Exception:
        pass


def _config_path():
    override = os.environ.get("MMDM_ORACLE_CONFIG")
    if override:
        return override
    return os.path.join(str(get_base_path()), "mmdbridge_scripts", DEFAULT_CONFIG_FILENAME)


def _load_config():
    path = _config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                config = json.load(handle)
            if isinstance(config, dict):
                return config, path
            _warn("配置文件 %s 不是 JSON 对象，按全默认处理" % path)
        except (ValueError, OSError) as exc:
            _warn("配置文件 %s 读不了（%s），按全默认处理" % (path, exc))
    else:
        _warn("没有配置文件 %s：按全默认跑（output_dir = <MMD>/out/oracle）" % path)
    return {}, path


def _sha256_file(path):
    if not path:
        return None
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _detect_mmd_executables(base_path):
    found = []
    try:
        for name in sorted(os.listdir(base_path)):
            if name.lower().endswith(".exe") and "mikudance" in name.lower():
                found.append({"file": name,
                              "sha256": _sha256_file(os.path.join(base_path, name))})
    except OSError:
        pass
    return found


def _to_dump_bones_layout(flat, layout):
    """MMDBridge 的 D3DMATRIX（行向量，平移在 12/13/14）-> 我们的布局（平移在 3/7/11）。

    转置：out[i*4+j] = flat[j*4+i]。
    """
    if layout == "d3dmatrix":
        return [float(value) for value in flat]
    return [float(flat[column * 4 + row]) for row in range(4) for column in range(4)]


def _selected_objects(config):
    total = int(get_object_size())
    selection = config.get("objects", [0])
    if isinstance(selection, str) and selection == "all":
        return list(range(total))
    indices = []
    for item in selection:
        try:
            index = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= index < total and index not in indices:
            indices.append(index)
    return indices


def _selected_bones(at, config):
    count = int(get_bone_size(at))
    selection = config.get("bones", "all")
    if isinstance(selection, str) and selection == "all":
        return list(range(count))
    indices = []
    for item in selection:
        if isinstance(item, bool):
            continue
        if isinstance(item, int):
            if 0 <= item < count and item not in indices:
                indices.append(item)
        else:
            wanted = str(item)
            for bone in range(count):
                if bone not in indices and str(get_bone_name(at, bone)) == wanted:
                    indices.append(bone)
    return indices


def _provenance(config, config_path, base_path, output_dir, objects, bones_by_object,
                start_frame, end_frame, export_fps, layout, finished_at, samples):
    model_paths = {}
    for index in objects:
        path = config.get("model_path") if len(objects) == 1 else None
        if not path:
            try:
                path = str(get_object_filename(index))
            except Exception:
                path = None
        model_paths[index] = {"path": path, "sha256": _sha256_file(path)}
    configured_model = config.get("model_path")
    if configured_model and len(objects) == 1:
        model_paths[objects[0]] = {"path": configured_model,
                                   "sha256": _sha256_file(configured_model)}
    motion_path = config.get("motion_path")
    return {
        "schema": PROVENANCE_SCHEMA,
        "manual_step": True,
        "collected": True,
        "note": ("本文件由人工在真实 MikuMikuDance 里跑 MMDBridge 采集得到；"
                 "采集步骤见 docs/mmd-oracle-refresh.md"),
        "collector": "scripts/mmd_oracle_collect.py",
        "collector_sha256": config.get("collector_sha256"),
        "config_path": config_path,
        "output_dir": output_dir,
        "sample": config.get("sample") or os.path.basename(output_dir.rstrip("/\\")),
        "operator": config.get("operator"),
        "mmdbridge_version": config.get("mmdbridge_version"),
        "mmd_version": config.get("mmd_version"),
        "mmd_executables": _detect_mmd_executables(base_path),
        "mmd_base_path": base_path,
        "export_fps": export_fps,
        "mmd_fps": MMD_FPS,
        "frames": {"start": start_frame, "end": end_frame},
        "objects": objects,
        "bones": {str(index): sorted(bones_by_object[index]) for index in sorted(bones_by_object)},
        "matrix_layout": ("dump_bones（已从 D3DMATRIX 转置：平移 3/7/11）"
                          if layout != "d3dmatrix" else "d3dmatrix（原样，平移 12/13/14）"),
        "model": model_paths,
        "motion": {"path": motion_path, "sha256": _sha256_file(motion_path)},
        "notes": config.get("notes"),
        "written_at": finished_at,
        "samples": samples,
    }


def _write_json(path, payload):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _begin(config, output_dir, objects, start_frame, end_frame, export_fps, layout):
    os.makedirs(output_dir, exist_ok=True)
    _STATE["output_dir"] = output_dir
    _STATE["objects"] = objects
    _STATE["started_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    _STATE["start_frame"] = start_frame
    _STATE["end_frame"] = end_frame
    _STATE["export_fps"] = export_fps
    _STATE["layout"] = layout
    _STATE["config"] = config
    _STATE["config_path"] = _config_path()
    _STATE["base_path"] = str(get_base_path())
    _STATE["samples"] = 0
    bones_by_object = {}
    for index in objects:
        bones_by_object[index] = _selected_bones(index, config)
        # 截断（每次导出重新来过）
        with open(_object_path(output_dir, index, len(objects)), "w", encoding="utf-8", newline="\n"):
            pass
    _STATE["bones_by_object"] = bones_by_object
    _write_json(os.path.join(output_dir, "provenance.json"),
                _provenance(config, _STATE["config_path"], _STATE["base_path"], output_dir, objects,
                            bones_by_object, start_frame, end_frame, export_fps, layout,
                            None, 0))
    _log("开始采集：output_dir=%s objects=%s frames=%d..%d fps=%s layout=%s"
         % (output_dir, objects, start_frame, end_frame, export_fps, layout))


def _object_path(output_dir, index, object_count):
    if object_count == 1:
        return os.path.join(output_dir, "oracle.jsonl")
    return os.path.join(output_dir, "oracle.obj%d.jsonl" % index)


def _append_frame(frame, output_dir, objects, layout):
    object_count = len(objects)
    written = 0
    for index in objects:
        bones = _STATE["bones_by_object"].get(index) or []
        if not bones:
            continue
        buffer = []
        for bone in bones:
            name = str(get_bone_name(index, bone))
            matrix = _to_dump_bones_layout(get_bone_matrix(index, bone), layout)
            buffer.append(json.dumps({"frame": int(frame), "bone": name, "idx": int(bone),
                                      "m": matrix}, ensure_ascii=False, separators=(",", ":")))
        with open(_object_path(output_dir, index, object_count), "a", encoding="utf-8",
                  newline="\n") as handle:
            handle.write("\n".join(buffer))
            handle.write("\n")
        written += len(buffer)
    _STATE["samples"] = _STATE.get("samples", 0) + written
    return written


def _finish(output_dir, object_count):
    if object_count == 1:
        # 单模型时再多写一份 oracle.jsonl（比较器的默认名字）；多模型时每份各一个文件，
        # 名字里带 obj 序号，避免骨名/序号在两个实例之间撞车。
        source = _object_path(output_dir, _STATE["objects"][0], object_count)
        target = os.path.join(output_dir, "oracle.jsonl")
        if os.path.abspath(source) != os.path.abspath(target):
            shutil.copyfile(source, target)
    config = _STATE.get("config", {})
    _write_json(os.path.join(output_dir, "provenance.json"),
                _provenance(config, _STATE.get("config_path"), _STATE.get("base_path"), output_dir,
                            _STATE["objects"], _STATE["bones_by_object"], _STATE["start_frame"],
                            _STATE["end_frame"], _STATE["export_fps"], _STATE["layout"],
                            datetime.datetime.now(datetime.timezone.utc).isoformat(
                                timespec="seconds").replace("+00:00", "Z"),
                            _STATE.get("samples", 0)))
    return _STATE.get("samples", 0)


# ------------------------------------------------------------------ 每帧入口（顶层）
_CONFIG, _CONFIG_PATH = _load_config()
_BASE_PATH = str(get_base_path())
_EXPORT_FPS = float(get_export_fps())
_MMD_START = int(get_start_frame())
_MMD_END = int(get_end_frame())
_FRAME = int(get_frame_number())

# 帧率折算：MMD 内部 30fps；get_frame_number() 在导出期返回 int(time * export_fps)。
# 我们要的是 MMD 的 30fps 帧号（和 dump_bones 的 --start/--end 同一把尺子），
# 所以 ExportFPS 不是 30 时直接拒采，而不是偷偷换算（换算会让帧号与 MMD 显示对不上）。
if abs(_EXPORT_FPS - MMD_FPS) > 1e-9:
    if not _STATE.get("bad_fps_reported"):
        _STATE["bad_fps_reported"] = True
        _warn("ExportFPS=%s != 30：本采集器要求逐 MMD 帧采样，拒绝写出任何数据。"
              "请在 MMDBridge 插件设置里把 ExportFPS 改成 30。" % _EXPORT_FPS)
        _messagebox("MMDBridge ExportFPS = %s，本采集器要求 30（逐 MMD 帧）。\n"
                    "请在插件设置里改成 30 再重新渲染。" % _EXPORT_FPS)
else:
    _RATIO = _EXPORT_FPS / MMD_FPS
    _START = int(_MMD_START * _RATIO)
    _END = int((_MMD_END + 1) * _RATIO) - 1
    _OUTPUT_DIR = _CONFIG.get("output_dir") or os.path.join(_BASE_PATH, "out", "oracle")
    _LAYOUT = _CONFIG.get("matrix_layout", "dump_bones")
    _OBJECTS = _selected_objects(_CONFIG)

    if _START <= _FRAME <= _END:
        if not _OBJECTS:
            if not _STATE.get("no_object_reported"):
                _STATE["no_object_reported"] = True
                _warn("配置里的 objects=%r 在 MMD 里没有对应的模型实例（get_object_size()=%d）"
                      % (_CONFIG.get("objects"), int(get_object_size())))
                _messagebox("采集配置里的 objects 没有对应模型；请在 MMD 里先载入自造样机。")
        else:
            if _FRAME == _START:
                _begin(_CONFIG, _OUTPUT_DIR, _OBJECTS, _START, _END, _EXPORT_FPS, _LAYOUT)
            count = _append_frame(_FRAME, _OUTPUT_DIR, _OBJECTS, _LAYOUT)
            _log("frame %d: 写 %d 个采样" % (_FRAME, count))
            if _FRAME == _END:
                total = _finish(_OUTPUT_DIR, len(_OBJECTS))
                _messagebox("oracle 采集结束。\n\n写到：%s\n共 %d 个采样（%d 帧 x %d 模型）。\n\n"
                            "请把 oracle.jsonl 与 provenance.json 记录到 assets/oracle/ 下（见 README）。"
                            % (_OUTPUT_DIR, total, _END - _START + 1, len(_OBJECTS)))
                _log("采集结束：共 %d 个采样 -> %s" % (total, _OUTPUT_DIR))
