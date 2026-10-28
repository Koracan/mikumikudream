import sys

_MMD_REQUIRED_MESSAGE = ("mmd_oracle_collect.py runs inside MMDBridge in MikuMikuDance: "
                         "there is no mmdbridge module here, so nothing was collected")

_IN_MMDBRIDGE = False
try:
    import mmdbridge as _mmdbridge
    from mmdbridge import (get_object_size, get_object_filename, get_bone_size, get_bone_name,
                           get_bone_matrix, get_frame_number, get_start_frame, get_end_frame,
                           get_export_fps, get_base_path, messagebox)
    _IN_MMDBRIDGE = True
except ImportError:
    _IN_MMDBRIDGE = False

_HAS_VERTEX_API = False
if _IN_MMDBRIDGE:
    try:
        from mmdbridge import get_vertex_buffer_size, get_vertex_size, get_vertex
        _HAS_VERTEX_API = True
    except ImportError:
        _HAS_VERTEX_API = False

if not _IN_MMDBRIDGE:
    sys.stderr.write(_MMD_REQUIRED_MESSAGE + "\n")
    sys.stderr.write("[FAIL] rc=3: no data was written\n")
    sys.exit(3)

import datetime
import json
import os
import shutil

MMD_FPS = 30.0
DEFAULT_CONFIG_FILENAME = "mmd_oracle_collect.config.json"
COLLECTOR_FILENAME = "mmd_oracle_collect.py"
PROVENANCE_SCHEMA = "mmdm.oracle.provenance/2"
VERTEX_STREAM_LAG_FRAMES = 1
VERTEX_STREAM_FIRST_SAMPLE_IS_GARBAGE = True
SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")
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

HASHING_FILENAME = "hashing.py"


def _hashing_candidates():
    found = [("config directory",
              os.path.join(os.path.dirname(os.path.abspath(_config_path())), HASHING_FILENAME))]
    base_path = globals().get("get_base_path")
    if callable(base_path):
        try:
            found.append(("$base_path/mmdbridge_scripts",
                          os.path.join(str(base_path()), "mmdbridge_scripts", HASHING_FILENAME)))
        except Exception:
            pass
    here = globals().get("__file__")
    if here:
        directory = os.path.dirname(os.path.abspath(str(here)))
        found.append(("__file__ directory", os.path.join(directory, HASHING_FILENAME)))
        found.append(("repository tools/",
                      os.path.join(os.path.dirname(directory), "tools", HASHING_FILENAME)))
    return found


def _import_hashing():
    tried = []
    for label, path in _hashing_candidates():
        tried.append("%s -> %s" % (label, path))
        if os.path.isfile(path):
            directory = os.path.dirname(path)
            if directory not in sys.path:
                sys.path.insert(0, directory)
            import hashing
            return hashing
    raise RuntimeError("hashing.py was not found, so no data is written; looked at:\n  "
                       + "\n  ".join(tried))

_HASHING = None


def _hashing():
    global _HASHING
    if _HASHING is None:
        _HASHING = _import_hashing()
    return _HASHING


def _load_config():
    path = _config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                config = json.load(handle)
            if isinstance(config, dict):
                return config, path
            _warn("config %s is not a JSON object: all defaults are used" % path)
        except (ValueError, OSError) as exc:
            _warn("config %s cannot be read (%s): all defaults are used" % (path, exc))
    else:
        _warn("no config file %s: all defaults are used (output_dir = <MMD>/out/oracle)" % path)
    return {}, path


def _switches_from_config(config):
    switches = dict.fromkeys(SWITCH_KEYS)
    raw = config.get("switches")
    if raw is None:
        if not _STATE.get("no_switches_reported"):
            _STATE["no_switches_reported"] = True
            _warn("the config carries no switches: provenance records null for all of them")
    elif isinstance(raw, dict):
        for key, value in raw.items():
            switches[str(key)] = value
    elif not _STATE.get("bad_switches_reported"):
        _STATE["bad_switches_reported"] = True
        _warn("config switches=%r is not an object: every switch is recorded as null" % (raw,))
    return switches


def _sha256_file(path):
    if not path:
        return None
    try:
        return _hashing().sha256_file(path)
    except OSError:
        return None


def _sha256_required(path, what):
    if not path:
        raise RuntimeError("%s has no path: the input hash cannot be recorded" % what)
    digest = _sha256_file(path)
    if not digest:
        raise RuntimeError("%s cannot be read: %s" % (what, path))
    return digest


def _input_hashes(config, objects):
    declared_model = config.get("model_path")
    motion_path = config.get("motion_path")
    if not motion_path:
        raise RuntimeError("the config has no motion_path: the input hash cannot be recorded")
    payload = {
        "model": {},
        "motion": {"path": str(motion_path), "sha256": _sha256_required(motion_path, "motion_path")},
    }
    for index in objects:
        path = declared_model if (declared_model and len(objects) == 1) else None
        if not path:
            try:
                path = str(get_object_filename(index)) or None
            except Exception:
                path = None
        payload["model"][index] = {"path": path,
                                   "sha256": _sha256_required(path, "model of object %s" % index)}
    return payload


def _collector_candidates(base_path, config):
    found = []
    explicit = config.get("collector_path")
    if explicit:
        found.append(("config collector_path", os.path.abspath(str(explicit))))
    found.append(("config directory", os.path.join(os.path.dirname(os.path.abspath(_config_path())),
                                                  COLLECTOR_FILENAME)))
    found.append(("$base_path/mmdbridge_scripts",
                  os.path.join(str(base_path), "mmdbridge_scripts", COLLECTOR_FILENAME)))
    here = globals().get("__file__")
    if here:
        found.append(("running __file__", os.path.abspath(str(here))))
    return found


def _collector_identity(base_path, config):
    tried = []
    for label, path in _collector_candidates(base_path, config):
        tried.append("%s -> %s" % (label, path))
        if os.path.isfile(path):
            digest = _sha256_file(path)
            if digest:
                return digest, path, tried
    raise RuntimeError("the running collector copy was not found, so no data is written;"
                       " looked at:\n  " + "\n  ".join(tried))


def _physics_reset_from_config(config):
    if "physics_reset" not in config:
        if not _STATE.get("no_physics_reset_reported"):
            _STATE["no_physics_reset_reported"] = True
            _warn("the config carries no physics_reset: recorded as false")
        return False
    raw = config.get("physics_reset")
    if raw is True:
        return True
    if raw is not False and not _STATE.get("bad_physics_reset_reported"):
        _STATE["bad_physics_reset_reported"] = True
        _warn("config physics_reset=%r is not a boolean: recorded as false" % (raw,))
    return False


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


def _vertices_path(output_dir):
    return os.path.join(output_dir, "oracle.vertices.jsonl")


def _vertex_selection(config):
    raw = config.get("vertices", "none")
    if raw is None:
        return "none", []
    if isinstance(raw, str):
        value = raw.strip().lower()
        if value in ("", "none", "off", "false"):
            return "none", []
        if value == "all":
            return "all", []
        return "invalid", []
    if isinstance(raw, list):
        indices = []
        for item in raw:
            if isinstance(item, bool):
                continue
            try:
                index = int(item)
            except (TypeError, ValueError):
                continue
            if index >= 0 and index not in indices:
                indices.append(index)
        return "indices", indices
    return "invalid", []


def _selected_vertex_buffers(config):
    total = int(get_vertex_buffer_size())
    selection = config.get("vertex_buffers", "all")
    if isinstance(selection, str):
        return list(range(total)) if selection.strip().lower() == "all" else []
    indices = []
    for item in selection:
        if isinstance(item, bool):
            continue
        try:
            index = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= index < total and index not in indices:
            indices.append(index)
    return indices


def _vertex_info():
    mode = _STATE.get("vertex_mode", "none")
    if mode not in ("all", "indices"):
        return None
    return {
        "mode": mode,
        "buffers": _STATE.get("vertex_buffers", []),
        "indices": (None if mode == "all" else _STATE.get("vertex_indices", [])),
        "file": "oracle.vertices.jsonl",
        "samples": _STATE.get("vertex_samples", 0),
    }


def _vertex_stream_info():
    mode = _STATE.get("vertex_mode", "none")
    if mode not in ("all", "indices"):
        return None
    first_frame = _STATE.get("start_frame")
    return {
        "lags_bone_stream_by_frames": VERTEX_STREAM_LAG_FRAMES,
        "first_sample_is_garbage": VERTEX_STREAM_FIRST_SAMPLE_IS_GARBAGE,
        "first_sample_frame": first_frame,
    }


def _append_vertices(frame, output_dir, mode, indices, buffers):
    rows = []
    for buf in buffers:
        count = int(get_vertex_size(buf))
        wanted = range(count) if mode == "all" else [v for v in indices if v < count]
        for vertex in wanted:
            point = get_vertex(buf, vertex)
            rows.append(json.dumps({"frame": int(frame), "buffer": int(buf), "vertex": int(vertex),
                                    "p": [float(point[0]), float(point[1]), float(point[2])]},
                                   ensure_ascii=False, separators=(",", ":")))
    if rows:
        with open(_vertices_path(output_dir), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(rows))
            handle.write("\n")
    _STATE["vertex_samples"] = _STATE.get("vertex_samples", 0) + len(rows)
    return len(rows)


def _cached_inputs(config, base_path, objects):
    if "input_hashes" not in _STATE:
        _STATE["input_hashes"] = _input_hashes(config, objects)
        digest, path, tried = _collector_identity(base_path, config)
        _STATE["collector_sha256"] = digest
        _STATE["collector_path"] = path
        _STATE["collector_candidates"] = tried
        _log("inputs: model=%s motion=%s collector_sha256=%s (%s)"
             % ([entry["sha256"] for _, entry in sorted(_STATE["input_hashes"]["model"].items())],
                _STATE["input_hashes"]["motion"]["sha256"], digest, path))
    return _STATE["input_hashes"]


def _provenance(config, config_path, base_path, output_dir, objects, bones_by_object,
                start_frame, end_frame, export_fps, layout, finished_at, samples, vertex_info=None):
    inputs = _cached_inputs(config, base_path, objects)
    collector_sha256 = _STATE.get("collector_sha256")
    collector_path = _STATE.get("collector_path")
    payload = {
        "schema": PROVENANCE_SCHEMA,
        "manual_step": True,
        "collected": True,
        "collector": "scripts/mmd_oracle_collect.py",
        "collector_sha256": collector_sha256,
        "collector_path": collector_path,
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
        "matrix_layout": "d3dmatrix" if layout == "d3dmatrix" else "dump_bones",
        "model": inputs["model"],
        "motion": inputs["motion"],
        "physics_reset": _physics_reset_from_config(config),
        "switches": _switches_from_config(config),
        "notes": config.get("notes"),
        "written_at": finished_at,
        "samples": samples,
    }
    if vertex_info is not None:
        payload["vertices"] = vertex_info
        stream = _vertex_stream_info()
        if stream is not None:
            payload["vertex_stream"] = stream
    return payload


def _write_json(path, payload):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _begin(config, output_dir, objects, start_frame, end_frame, export_fps, layout,
           vertex_mode="none", vertex_indices=None, vertex_buffers=None):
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
    _STATE["vertex_mode"] = vertex_mode
    _STATE["vertex_indices"] = list(vertex_indices or [])
    _STATE["vertex_buffers"] = list(vertex_buffers or [])
    _STATE["vertex_samples"] = 0
    if vertex_mode in ("all", "indices"):
        with open(_vertices_path(output_dir), "w", encoding="utf-8", newline="\n"):
            pass
    bones_by_object = {}
    for index in objects:
        bones_by_object[index] = _selected_bones(index, config)
        with open(_object_path(output_dir, index, len(objects)), "w", encoding="utf-8", newline="\n"):
            pass
    _STATE["bones_by_object"] = bones_by_object
    _write_json(os.path.join(output_dir, "provenance.json"),
                _provenance(config, _STATE["config_path"], _STATE["base_path"], output_dir, objects,
                            bones_by_object, start_frame, end_frame, export_fps, layout,
                            None, 0, _vertex_info()))
    _log("collect: output_dir=%s objects=%s frames=%d..%d fps=%s layout=%s"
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
                            _STATE.get("samples", 0), _vertex_info()))
    return _STATE.get("samples", 0)

_CONFIG, _CONFIG_PATH = _load_config()
_BASE_PATH = str(get_base_path())
_EXPORT_FPS = float(get_export_fps())
_MMD_START = int(get_start_frame())
_MMD_END = int(get_end_frame())
_FRAME = int(get_frame_number())

if abs(_EXPORT_FPS - MMD_FPS) > 1e-9:
    if not _STATE.get("bad_fps_reported"):
        _STATE["bad_fps_reported"] = True
        _warn("ExportFPS=%s != 30: this collector samples every MMD frame, so no data is written"
              % _EXPORT_FPS)
        _messagebox("MMDBridge ExportFPS = %s: this collector needs 30" % _EXPORT_FPS)
else:
    _RATIO = _EXPORT_FPS / MMD_FPS
    _START = int(_MMD_START * _RATIO)
    _END = int((_MMD_END + 1) * _RATIO) - 1
    _OUTPUT_DIR = _CONFIG.get("output_dir") or os.path.join(_BASE_PATH, "out", "oracle")
    _LAYOUT = _CONFIG.get("matrix_layout", "dump_bones")
    _OBJECTS = _selected_objects(_CONFIG)
    _VERTEX_MODE, _VERTEX_INDICES = _vertex_selection(_CONFIG)
    if _VERTEX_MODE == "invalid":
        if not _STATE.get("bad_vertices_reported"):
            _STATE["bad_vertices_reported"] = True
            _warn("config vertices=%r is not recognised: treated as none" % (_CONFIG.get("vertices"),))
        _VERTEX_MODE = "none"
    if _VERTEX_MODE != "none" and not _HAS_VERTEX_API:
        if not _STATE.get("no_vertex_api_reported"):
            _STATE["no_vertex_api_reported"] = True
            _warn("this MMDBridge has no vertex API: vertex mode is not used")
            _messagebox("this MMDBridge has no vertex API (get_vertex): vertex mode skipped")
        _VERTEX_MODE = "none"
    _VERTEX_BUFFERS = _selected_vertex_buffers(_CONFIG) if _VERTEX_MODE != "none" else []

    if _START <= _FRAME <= _END:
        if not _OBJECTS:
            if not _STATE.get("no_object_reported"):
                _STATE["no_object_reported"] = True
                _warn("config objects=%r matches no model instance in MMD (get_object_size()=%d)"
                      % (_CONFIG.get("objects"), int(get_object_size())))
                _messagebox("config objects matches no model in MMD")
        else:
            if _FRAME == _START:
                _cached_inputs(_CONFIG, _BASE_PATH, _OBJECTS)
                _begin(_CONFIG, _OUTPUT_DIR, _OBJECTS, _START, _END, _EXPORT_FPS, _LAYOUT,
                       _VERTEX_MODE, _VERTEX_INDICES, _VERTEX_BUFFERS)
            count = _append_frame(_FRAME, _OUTPUT_DIR, _OBJECTS, _LAYOUT)
            _log("frame %d: %d samples written" % (_FRAME, count))
            if _VERTEX_MODE != "none":
                vertex_count = _append_vertices(_FRAME, _OUTPUT_DIR, _VERTEX_MODE,
                                                _VERTEX_INDICES, _VERTEX_BUFFERS)
                _log("frame %d: %d vertex samples written (buffer=%s)"
                     % (_FRAME, vertex_count, _VERTEX_BUFFERS))
            if _FRAME == _END:
                total = _finish(_OUTPUT_DIR, len(_OBJECTS))
                extra = ""
                if _VERTEX_MODE != "none":
                    extra = "\nplus %d vertex samples in oracle.vertices.jsonl" % _STATE.get("vertex_samples", 0)
                _messagebox("oracle collection finished.\n\nwritten to: %s\n%d samples (%d frames x %d models).%s"
                            % (_OUTPUT_DIR, total, _END - _START + 1, len(_OBJECTS), extra))
                _log("collection finished: %d samples -> %s" % (total, _OUTPUT_DIR))
