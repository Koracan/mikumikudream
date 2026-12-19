#!/usr/bin/env python3
"""Read side of oracle.jsonl: per-frame bone world matrices.

Each row is {"frame": N, "bone": name, "idx": K, "m": [16 numbers]}.
The matrix layout comes from provenance: dump_bones has translation at 3 / 7 / 11 and
d3dmatrix at 12 / 13 / 14. Reading respects provenance instead of assuming a layout.
Frame 0 jitters even for the same input; the captured frame interval is set by the plugin ini.
"""
import argparse
import json
import os

TRANSLATION_INDEX = {"dump_bones": (3, 7, 11), "d3dmatrix": (12, 13, 14)}
AXIS_INDEX = {"x": 0, "y": 1, "z": 2}


class OracleError(RuntimeError):
    """The message names the file and what was actually there."""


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

    def trajectory(self, bone, axis=None, frames=None):
        """Return [[frame, value], ...]; without axis the value is [x, y, z]. frames may be a closed range or a frame list."""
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
        """One component over frames: [value, ...]."""
        return [row[1] for row in self.trajectory(bone, axis=axis, frames=frames)]

    def window(self, start, end, bones=None):
        """Closed-interval snapshot: {frame: {bone: matrix}}."""
        want = set(int(b) for b in bones) if bones else None
        out = {}
        for frame in self.frames():
            if frame < start or frame > end:
                continue
            data = self._by_frame[frame]
            out[frame] = {k: v for k, v in data.items() if want is None or k in want}
        return out

    def bone_window(self, bone, start, end):
        """[[frame, x, y, z], ...] for one bone."""
        return [[frame] + list(self.translation(bone, frame))
                for frame in range(int(start), int(end) + 1) if frame in self._by_bone.get(bone, {})]

    def inputs(self):
        """Input hashes and switch readings from provenance."""
        prov = self.provenance or {}
        return {"model": prov.get("model"), "motion": prov.get("motion"),
                "collector_sha256": prov.get("collector_sha256"),
                "collector_path": prov.get("collector_path"),
                "switches": prov.get("switches"),
                "physics_reset": prov.get("physics_reset"),
                "frames": prov.get("frames")}


def summarize(oracle, bone):
    """Summary: frame span, sample count, and one bone's endpoint translations."""
    first, last = oracle.frame_range()
    return {"path": oracle.path, "layout": oracle.layout, "frames": [first, last],
            "samples": oracle.sample_count(), "bones": oracle.bones(),
            "bone": bone, "first": oracle.translation(bone, first),
            "last": oracle.translation(bone, last)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="read oracle.jsonl")
    parser.add_argument("file")
    parser.add_argument("--bone", default=None)
    parser.add_argument("--axis", choices=["x", "y", "z"], default=None)
    parser.add_argument("--start", type=int, default=None)
    parser.add_argument("--end", type=int, default=None)
    parser.add_argument("--mode", choices=["trajectory", "window"], default="trajectory")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args(argv)
    try:
        data = Oracle.load(args.file)
    except OracleError as exc:
        print("[RED] %s" % exc)
        return 1
    if args.summary:
        print(json.dumps(summarize(data, args.bone or (data.bones() or [None])[0]),
                         ensure_ascii=False, indent=2))
        return 0
    if not args.bone:
        print("[RED] --bone is required (bones in this file: %r)" % (data.bones()[:20],))
        return 1
    frames = (args.start, args.end) if args.end is not None else None
    if args.start is not None and args.end is None:
        frames = [args.start]
    if args.mode == "window":
        start = args.start or 0
        end = args.end or 0
        window = data.window(start, end, [args.bone])
        payload = {str(f): {b: list(m) for b, m in window.get(f, {}).items()}
                   for f in sorted(window)}
    else:
        payload = {"file": data.path, "bone": args.bone, "layout": data.layout,
                   "axis": args.axis, "frames": [data.frame_range()],
                   "trajectory": data.trajectory(args.bone, axis=args.axis, frames=frames)}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
