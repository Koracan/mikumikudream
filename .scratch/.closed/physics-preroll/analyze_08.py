#!/usr/bin/env python3
"""Turn an MMDBridge bone dump into the one number ticket 08 is about.

The oracle rows carry MMD's bone world matrix in the dump_bones layout (row major,
translation at 3/7/11, left handed).  For a physics host bone the question is
"does its world translation follow the keys or the rigid body", so print the
translation per frame plus the distance to the keyed pose.
"""
import argparse
import json
import math
import os
import sys


def rows(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        out.setdefault(d["frame"], {})[d["bone"]] = d["m"]
    return out


def translation(m):
    return (m[3], m[7], m[11])


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("oracle")
    ap.add_argument("--bone", default="落下物")
    ap.add_argument("--keyed", type=float, nargs=3, default=None,
                    help="the pose the keys ask for, printed as distance per frame")
    ap.add_argument("--compare", default=None, help="another oracle.jsonl to diff against")
    ap.add_argument("--all", action="store_true", help="print every bone of every frame")
    args = ap.parse_args(argv)

    data = rows(args.oracle)
    other = rows(args.compare) if args.compare else None
    frames = sorted(data)
    print("%s: %d frames, bones %s" % (os.path.basename(os.path.dirname(args.oracle)),
                                       len(frames), sorted(next(iter(data.values())).keys())))
    print("frame  %-28s %-28s %s" % (args.bone, "全ての親", "|dkey|" if args.keyed else ""))
    for f in frames:
        b = data[f]
        t = translation(b[args.bone])
        r = translation(b.get("全ての親", [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]))
        dk = ""
        if args.keyed:
            dk = "%.6f" % math.dist(t, args.keyed)
        print("%5d  (%9.5f,%9.5f,%9.5f)  (%7.4f,%7.4f,%7.4f)  %s" % (f, t[0], t[1], t[2], r[0], r[1], r[2], dk))
    if other is not None:
        print("--- per frame max |delta| against %s ---" % args.compare)
        worst = 0.0
        for f in frames:
            if f not in other:
                continue
            d = max(abs(a - b) for a, b in zip(data[f][args.bone], other[f][args.bone]))
            worst = max(worst, d)
            if d > 1e-9:
                print("  frame %d: max |delta| %.9f" % (f, d))
        print("worst |delta| over all frames = %.9f" % worst)
    if args.all:
        for f in frames:
            for bone, m in sorted(data[f].items()):
                print("  f%-4d %-16s %s" % (f, bone, ["%.4f" % v for v in translation(m)]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
