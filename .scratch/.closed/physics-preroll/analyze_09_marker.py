#!/usr/bin/env python3
"""Ticket 09 -- read a marker-bone oracle.jsonl and print the numbers the report cites.

The instrument is the per-frame bone world matrix the MMDBridge collector writes.  Three
readouts matter, and all three come from the SAME run:

  Marker   the PMX bone flagged 0x1000 (deform_after_physics) that hosts the dynamic body
  Control  an ordinary bone in the same model, driven by the same motion  -> "did the motion
           reach the model at all?"
  Root     an ordinary static bone, the ground body host                  -> a no-motion control

The designed oscillation is a piecewise-linear schedule with a knee at frame 20 and another at
frame 40, applied to BOTH the translation and the rotation, so a one-frame lag, a freeze, or a
full tracking all look different:

  A(f)      = 0                     f <= 20        translation, X
              0.1 * (f - 20)        21 <= f <= 40
              2.0                   f >= 41
  ang(f)    = 0                     f <= 20        rotation about +Z, radians
              0.05 * (f - 20)       21 <= f <= 40
              1.0                   f >= 41

Usage:  python analyze_09_marker.py <oracle.jsonl> [--json out.json]
"""
import argparse
import json
import math
import sys

F_HOLD_END = 20
F_RAMP_END = 40
RAMP_STEP = 0.1
ROT_STEP = 0.05


def A(f):
    if f <= F_HOLD_END:
        return 0.0
    if f <= F_RAMP_END:
        return RAMP_STEP * (f - F_HOLD_END)
    return RAMP_STEP * (F_RAMP_END - F_HOLD_END)


def ang(f):
    if f <= F_HOLD_END:
        return 0.0
    if f <= F_RAMP_END:
        return ROT_STEP * (f - F_HOLD_END)
    return ROT_STEP * (F_RAMP_END - F_HOLD_END)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("oracle")
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    rows = [json.loads(line) for line in open(args.oracle, encoding="utf-8")]
    names = []
    for r in rows:
        if r["bone"] not in names:
            names.append(r["bone"])
    out = {}
    for name in names:
        rs = sorted((r for r in rows if r["bone"] == name), key=lambda r: r["frame"])
        rest_x = rs[0]["m"][3] if name != "Control" else 0.0   # Control is read as a delta
        t_seen = [r["m"][3] for r in rs]
        z_seen = [math.degrees(math.atan2(r["m"][1], r["m"][0])) for r in rs]
        t_want = [A(r["frame"]) for r in rs]
        z_want = [math.degrees(ang(r["frame"])) for r in rs]
        # the digitised +Z axis of a rotation about +Z is (cos a, sin a); the angle of that
        # axis is the rotation angle.  Sign: MMD's +Z rotation shows up negative here.
        t_err = [abs(t_seen[i] - t_want[i]) for i in range(len(rs))]
        z_err = [abs(abs(z_seen[i]) - abs(z_want[i])) for i in range(len(rs))]
        span_t = max(t_seen) - min(t_seen)
        span_z = max(z_seen) - min(z_seen)
        print("== %-10s frames %d..%d  n=%d" % (name, rs[0]["frame"], rs[-1]["frame"], len(rs)))
        print("   T first (%9.4f,%9.4f,%9.4f)   T last (%9.4f,%9.4f,%9.4f)"
              % tuple(rs[0]["m"][3:12:4] + rs[-1]["m"][3:12:4]))
        print("   translation X: seen %+.4f .. %+.4f (span %.4f) | the motion asks for %+.4f .. %+.4f"
              % (min(t_seen), max(t_seen), span_t, min(t_want), max(t_want)))
        print("   rotation about Z: seen %+.3f .. %+.3f deg (span %.3f) | the motion asks for %+.3f .. %+.3f"
              % (min(z_seen), max(z_seen), span_z, min(z_want), max(z_want)))
        print("   max |X_seen - A(f)| = %.4f   max ||rotZ| - |ang(f)|| = %.3f deg"
              % (max(t_err), max(z_err)))
        print("   knees (f=20,21,40,41): X %s | rotZ %s"
              % (", ".join("%.4f" % rs[i]["m"][3] for i in (20, 21, 40, 41)),
                 ", ".join("%.3f" % z_seen[i] for i in (20, 21, 40, 41))))
        out[name] = dict(n=len(rs), t_span=span_t, z_span=span_z,
                         max_x_err=max(t_err), max_z_err=max(z_err),
                         t_first=list(rs[0]["m"][3:12:4]), t_last=list(rs[-1]["m"][3:12:4]))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        print("wrote", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
