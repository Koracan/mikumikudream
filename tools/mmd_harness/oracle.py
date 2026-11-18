# -*- coding: utf-8 -*-
"""oracle.jsonl 的读侧：逐帧骨骼世界矩阵。

每行是 {"frame": N, "bone": 名字, "idx": K, "m": [16 个数]}。
矩阵布局由 provenance 说明：dump_bones 是行主序加列向量，平移在 3 / 7 / 11；
d3dmatrix 的平移在 12 / 13 / 14。读取时认 provenance，不假设。

帧 0 的数值在同一输入下也会大幅抖动，不能当初始条件；实际采到的帧区间由插件 ini 决定。
"""
import json
import os

TRANSLATION_INDEX = {"dump_bones": (3, 7, 11), "d3dmatrix": (12, 13, 14)}
AXIS_INDEX = {"x": 0, "y": 1, "z": 2}


class OracleError(RuntimeError):
    """错误里点名文件与实际拿到的东西。"""


def _layout_of(provenance):
    layout = (provenance or {}).get("matrix_layout") or "dump_bones"
    return "d3dmatrix" if "d3dmatrix" in layout else "dump_bones"


class Oracle(object):

    def __init__(self, rows, provenance=None, path=None):
        self.path = path
        self.provenance = provenance
        self.layout = _layout_of(provenance)
        self._offset = TRANSLATION_INDEX[self.layout]
        self._by_frame = {}
        self._by_bone = {}
        self.rows = 0
        for row in rows:
            self._add(row)

    def _add(self, row):
        try:
            frame = int(row["frame"])
            bone = str(row["bone"])
            matrix = tuple(float(v) for v in row["m"])
        except (KeyError, TypeError, ValueError) as exc:
            raise OracleError("the oracle line is not a product of the collector (%s): %r" % (exc, row))
        if len(matrix) != 16:
            raise OracleError("the matrix does not hold 16 numbers: frame=%d bone=%s len=%d"
                              % (frame, bone, len(matrix)))
        self._by_frame.setdefault(frame, {})[bone] = matrix
        self._by_bone.setdefault(bone, {})[frame] = matrix
        self.rows += 1

    @classmethod
    def load(cls, path, provenance=True, provenance_path=None):
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            raise OracleError("there is no %s: this run captured nothing (the collector was never called / the export never happened)" % path)
        rows = []
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError as exc:
                    raise OracleError("line %d of %s is not JSON (%s): %r" % (path, number, exc, line[:120]))
        if not rows:
            raise OracleError("%s holds not a single line: MMDBridge called no script during the export" % path)
        prov = None
        if provenance:
            candidate = provenance_path or os.path.join(os.path.dirname(path), "provenance.json")
            if os.path.isfile(candidate):
                with open(candidate, encoding="utf-8") as handle:
                    prov = json.load(handle)
        return cls(rows, prov, path)

    def frames(self):
        return sorted(self._by_frame)

    def bones(self):
        return sorted(self._by_bone)

    def frame_range(self):
        got = self.frames()
        return (got[0], got[-1]) if got else (None, None)

    def sample_count(self):
        return sum(len(v) for v in self._by_frame.values())

    def matrix(self, bone, frame):
        try:
            return self._by_bone[bone][int(frame)]
        except KeyError:
            raise OracleError("this oracle has no bone=%r frame=%r (the bones it has: %r; the frame range: %s)"
                              % (bone, frame, self.bones()[:12], self.frame_range()))

    def translation(self, bone, frame):
        m = self.matrix(bone, frame)
        return tuple(m[i] for i in self._offset)

    def frame_snapshot(self, frame):
        return dict(self._by_frame[int(frame)])

    def trajectory(self, bone, axis=None, frames=None):
        """返回 [[frame, value], ...]；axis 为空时 value 是 [x, y, z]。frames 可为闭区间或帧号序列。"""
        if frames is None:
            wanted = self.frames()
        elif isinstance(frames, (tuple, list)) and len(frames) == 2 and all(
                isinstance(v, int) for v in frames):
            wanted = [f for f in self.frames() if frames[0] <= f <= frames[1]]
        else:
            wanted = [f for f in self.frames() if f in set(int(f) for f in frames)]
        out = []
        for frame in wanted:
            value = self.translation(bone, frame)
            if axis is not None:
                value = value[AXIS_INDEX[axis]]
            out.append([frame, list(value) if isinstance(value, tuple) else value])
        return out

    def series(self, bone, axis, frames=None):
        """单个分量的数列：[value, ...]。"""
        return [row[1] for row in self.trajectory(bone, axis=axis, frames=frames)]

    def window(self, start, end, bones=None):
        """闭区间快照：{frame: {bone: matrix}}。"""
        want = set(int(b) for b in bones) if bones else None
        out = {}
        for frame in self.frames():
            if frame < start or frame > end:
                continue
            data = self._by_frame[frame]
            out[frame] = {k: v for k, v in data.items() if want is None or k in want}
        return out

    def bone_window(self, bone, start, end):
        """[[frame, x, y, z], ...]。"""
        return [[frame] + list(self.translation(bone, frame))
                for frame in range(int(start), int(end) + 1) if frame in self._by_bone.get(bone, {})]

    def inputs(self):
        """provenance 里输入文件的哈希与开关等读数。"""
        prov = self.provenance or {}
        return {"model": prov.get("model"), "motion": prov.get("motion"),
                "collector_sha256": prov.get("collector_sha256"),
                "collector_path": prov.get("collector_path"),
                "switches": prov.get("switches"),
                "physics_reset": prov.get("physics_reset"),
                "frames": prov.get("frames"), "schema": prov.get("schema")}


def summarize(oracle, bone):
    """摘要：帧区间 / 采样数 / 一根骨的端点平移。"""
    first, last = oracle.frame_range()
    return {"path": oracle.path, "layout": oracle.layout, "frames": [first, last],
            "samples": oracle.sample_count(), "bones": oracle.bones(),
            "bone": bone, "first": oracle.translation(bone, first),
            "last": oracle.translation(bone, last)}
