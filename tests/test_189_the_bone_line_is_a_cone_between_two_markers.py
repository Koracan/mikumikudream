#!/usr/bin/env python3
# WINDOW-MODULE: the layer is drawn by the gpu renderer only, so its pixels come from render_frame's
#   offscreen read-back in one mmdm_gui launch; this module spends exactly that one launch.
"""The bone line is a cone: two thin lines that open at the parent marker and close on the child's centre.

The declaration draws one bone line as a pair of lines starting half an outer diameter either side of the
parent marker's centre and ending on the child marker's centre, both ends covered by the two markers. The
cone's width is therefore not a second number: at a distance d from the parent's centre the two lines are
(outer diameter) * (1 - d / L) apart for a child L pixels away, so the mouth measures 15 * (1 - 7.5 / L)
in the parent's rim, and a bone with no child to reach hangs the same cone from the marker along its own
axis, 25 pixels long.

This criterion reads the two lines out of the picture: every painted pixel of the line, its distance along
the parent's axis and its offset across it, per slice; the separation of the two sides, fitted; the point
where the fit reaches zero separation. Two children at two different distances are two arms, so a product
that hard-coded one mouth width or one slope would name the arm it fails. The no-child arm reads its tip
without fitting anything: the farthest painted pixel is the tip, and it is 25 pixels out.

Out of scope: the colour of a line (it follows the bone's own state, which another criterion judges), the
markers themselves, and whether the two lines are drawn under the markers (their ends are covered by the
markers either way, which the readings here take as given).
"""
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import bone_overlay_models as models  # noqa: E402
import bone_overlay_pixels as overlay  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t189-bone-line-cone")

PARENT_A = 0
CHILD_A = 1
PARENT_B = 2
CHILD_B = 3
LONELY = 4
POSITIONS = ((-14.0, 6.0, 0.0), (-9.0, 6.0, 0.0), (0.0, 6.0, 0.0), (10.0, 6.0, 0.0), (6.0, 14.0, 0.0))
# The no-child bone points along world +Y; the screen direction is read from the picture, not assumed.
LONELY_AXIS = (0.0, 1.0, 0.0)

# A line is read from beyond the parent marker's paint to short of the child marker's.
CLEARANCE = 9.0
# A side of a bone line is one pixel wide: one column of the picture holds at most two of its cells.
SIDE_WIDTH = 2.0
# A slice where the two sides are closer than a pixel is one side: that is the last few of a long cone.
MERGED_SLICES = 5
# The mouth at the parent's rim is 15 * (1 - 7.5 / L); one pixel is the reading's own resolution.
MOUTH_TOLERANCE = 1.0
# The two sides have to close on the child's centre: a pixel or two is where the markers stop covering.
APEX_TOLERANCE = 2.0
# Every bone of the model but the two children draws a line: the two parents one each and the lonely bone
# its own axis.
LINES = 3
MARKER_PIXELS = 80
# A bone with no child hangs its cone 25 pixels out; the reading is one sample of a rasterised line.
TIP = overlay.TIP
TIP_TOLERANCE = 2.0


def picture_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".png")


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def cone_model():
    bones = [
        {"name": "parent-a", "flags": models.PLAIN | models.TAIL_IS_BONE, "pos": POSITIONS[PARENT_A],
         "tail": CHILD_A},
        {"name": "child-a", "flags": models.PLAIN, "pos": POSITIONS[CHILD_A], "parent": -1},
        {"name": "parent-b", "flags": models.PLAIN | models.TAIL_IS_BONE, "pos": POSITIONS[PARENT_B],
         "tail": CHILD_B},
        {"name": "child-b", "flags": models.PLAIN, "pos": POSITIONS[CHILD_B], "parent": -1},
        {"name": "lonely", "flags": models.PLAIN, "pos": POSITIONS[LONELY], "parent": -1,
         "axis": LONELY_AXIS},
    ]
    return models.write(model_path("cone"), bones)


def the_arms():
    model = cone_model()
    return [
        {"name": "near", "model": model, "picture": picture_path("near"), "select": [PARENT_A],
         "bones": [PARENT_A, CHILD_A]},
        {"name": "far", "model": model, "picture": picture_path("far"), "select": [PARENT_B],
         "bones": [PARENT_B, CHILD_B]},
        {"name": "no-child", "model": model, "picture": picture_path("no-child"),
         "bones": list(range(len(POSITIONS)))},
    ]


def mouth_of(length):
    """The cone's width at the parent marker's rim for a child that far away."""
    return overlay.OUTER_DIAMETER * (1.0 - overlay.OUTER_RADIUS / length)


def cone_reading(image, start, end, colour):
    """The two lines between two markers: their separation per slice, the fit, and their thickness."""
    length = overlay.point_distance(start, end)
    towards = (end[0] - start[0], end[1] - start[1])
    points = overlay.line_offsets(image, start, towards, (colour,), CLEARANCE, length - CLEARANCE,
                                  across_limit=overlay.OUTER_DIAMETER * 1.5)
    profile = overlay.edges_profile(points, step=4.0)
    pairs = [(along, max(max(edge) for edge in edges) - min(min(edge) for edge in edges))
             for along, edges in profile if edges]
    sides = [len(edges) for _along, edges in profile]
    columns = overlay.edges_profile(points, step=1.0)
    widths = [max(edge) - min(edge) + 1.0 for _along, edges in columns if len(edges) == 2 for edge in edges]
    slope = intercept = 0.0
    if len(pairs) >= 2:
        slope, intercept = overlay.fit_line(pairs)
    return {"length": length, "points": len(points), "profile": profile, "pairs": pairs,
            "sides": sides, "widths": widths, "slope": slope, "intercept": intercept,
            "mouth": intercept + slope * overlay.OUTER_RADIUS,
            "apex": (-intercept / slope) if slope < 0.0 else None}


def reading_problems(fact):
    """The layer's own line next to the picture: how many markers and lines it says it drew."""
    problems = []
    reading = fact["reading"]
    if reading is None:
        return ["the arm reported no bone overlay reading line"]
    painted = [bone for bone in range(len(POSITIONS)) if fact["painted"][str(bone)] >= MARKER_PIXELS]
    print("[T189] the layer's own reading %r; the picture paints the markers of %r" % (reading, painted))
    if len(painted) != len(POSITIONS):
        problems.append("the layer says it drew %d markers and the picture paints only %d of the %d bones"
                        " this model has (it paints nothing for %r)"
                        % (reading["drawn"], len(painted), len(POSITIONS),
                           sorted(set(range(len(POSITIONS))) - set(painted))))
    if reading["drawn"] != len(POSITIONS):
        problems.append("the layer says it drew %d markers and this model has %d bones"
                        % (reading["drawn"], len(POSITIONS)))
    if reading["cone_lines"] != LINES:
        problems.append("the layer says it drew %d bone lines and this skeleton has %d bones that draw one"
                        " (the two parents with a child, and the one that points along its own axis)"
                        % (reading["cone_lines"], LINES))
    if reading["selected"] != 0:
        problems.append("the layer says it marked %d bones selected and this arm selects nothing"
                        % reading["selected"])
    return problems


def narrowing_problems(line, centre, farthest):
    """The cone is wide at the marker and closed at its tip: the separation of its two sides per band."""
    problems = []
    tip = max(line, key=lambda one: one[0])
    length = math.hypot(tip[1] + 0.5 - centre[0], tip[2] + 0.5 - centre[1])
    if length <= 0.0:
        return ["the cone's farthest pixel sits on the marker's own centre"]
    ax = (tip[1] + 0.5 - centre[0]) / length
    ay = (tip[2] + 0.5 - centre[1]) / length
    bands = {}
    for distance, x, y in line:
        px = x + 0.5 - centre[0]
        py = y + 0.5 - centre[1]
        bands.setdefault(int((px * ax + py * ay) // 3.0), []).append(-px * ay + py * ax)
    separations = [(key * 3.0, max(values) - min(values)) for key, values in sorted(bands.items())]
    print("[T189] no-child separations from %.0f pixels out: %r" % (separations[0][0], separations))
    if len(separations) < 3:
        return problems
    nearest, last = separations[0], separations[-1]
    wanted = 2.0 * overlay.OUTER_RADIUS * (1.0 - nearest[0] / TIP)
    if abs(nearest[1] - wanted) > 2.0:
        problems.append("the cone's two sides are %.2f pixels apart %.0f pixels from the marker's centre"
                        " and a %.0f pixel cone is %.2f apart there (+- 2.0)"
                        % (nearest[1], nearest[0], TIP, wanted))
    if last[1] > 3.0:
        problems.append("the cone's two sides are still %.2f pixels apart %.0f pixels out, where they are"
                        " supposed to meet at the tip" % (last[1], last[0]))
    if nearest[1] <= last[1] + 2.0:
        problems.append("the cone is not narrower at its tip (%.2f at %.0f pixels out) than at its mouth"
                        " (%.2f at %.0f pixels out)" % (last[1], last[0], nearest[1], nearest[0]))
    return problems

class TheBoneLineIsAConeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = dict((fact["arm"], fact) for fact in overlay.arms_to_facts(the_arms()))

    def arm(self, name):
        self.assertIn(name, self.arms, "the window run reported no arm named %s (it reported %s)"
                      % (name, sorted(self.arms)))
        fact = self.arms[name]
        if "image" not in fact:
            fact["image"] = overlay.read_png(fact["picture"])
        return fact

    def centre_of(self, name, bone):
        fact = self.arm(name)
        found = fact["centres"].get(str(bone))
        self.assertIsNotNone(found, "%s: bone %d is painted nowhere near the pixel the product projects"
                             " it to (%r), so this criterion has no marker to measure from"
                             % (name, bone, fact["pixels"].get(str(bone))))
        return found

    def test_the_cone_opens_from_the_parent_rim_and_closes_on_the_childs_centre(self):
        problems = []
        readings = {}
        for name, parent, child in (("near", PARENT_A, CHILD_A), ("far", PARENT_B, CHILD_B)):
            fact = self.arm(name)
            start = self.centre_of(name, parent)
            end = self.centre_of(name, child)
            reading = cone_reading(fact["image"], start, end, overlay.SELECTED_LINE)
            readings[name] = reading
            wanted_mouth = mouth_of(reading["length"])
            wanted_slope = -overlay.OUTER_DIAMETER / reading["length"]
            print("[T189] %s: length %.2f, %d line pixels, mouth %.2f (owed %.2f), slope %.4f (owed %.4f),"
                  " apex %r (child at %.2f), sides %r, widths %r"
                  % (name, reading["length"], reading["points"], reading["mouth"], wanted_mouth,
                     reading["slope"], wanted_slope, reading["apex"], reading["length"],
                     sorted(set(reading["sides"])), (min(reading["widths"]), max(reading["widths"]))
                     if reading["widths"] else None))
            if len(reading["pairs"]) < 8:
                problems.append("%s: the cone holds %d slices of two lines between the two markers, so"
                                " there is nothing to fit a shape to"
                                % (name, len(reading["pairs"])))
                continue
            if abs(reading["mouth"] - wanted_mouth) > MOUTH_TOLERANCE:
                problems.append("%s: the cone is %.2f pixels wide at the parent marker's rim and"
                                " 15 * (1 - 7.5 / %.2f) is %.2f (+- %.1f)"
                                % (name, reading["mouth"], reading["length"], wanted_mouth, MOUTH_TOLERANCE))
            if abs(reading["slope"] - wanted_slope) > 0.02:
                problems.append("%s: the two lines close at %.4f pixels per pixel and a cone from %.1f"
                                " pixels out closes at %.4f" % (name, reading["slope"], reading["length"],
                                                              wanted_slope))
            if reading["apex"] is None or abs(reading["apex"] - reading["length"]) > APEX_TOLERANCE:
                problems.append("%s: the two lines meet at %r pixels from the parent's centre and the child"
                                " marker's centre is %.2f pixels away (+- %.1f)"
                                % (name, reading["apex"], reading["length"], APEX_TOLERANCE))
            two_sided = [count for count in reading["sides"] if count == 2]
            if max(reading["sides"] or [0]) > 2 or len(two_sided) < len(reading["sides"]) - MERGED_SLICES:
                problems.append("%s: the slices of the cone hold %r sides: the declaration draws two lines,"
                                " so every slice holds two of them (at most %d slices may hold one, where a"
                                " line falls between two slices)"
                                % (name, sorted(set(reading["sides"])), MERGED_SLICES))
            if reading["widths"] and max(reading["widths"]) > SIDE_WIDTH:
                problems.append("%s: one side of the cone covers %.2f rows of pixels in one column and a"
                                " bone line is one pixel wide (at most %.1f rows)"
                                % (name, max(reading["widths"]), SIDE_WIDTH))
        if "near" in readings and "far" in readings:
            if abs(readings["near"]["slope"] - readings["far"]["slope"]) < 0.02:
                problems.append("the two arms' cones close at %.4f and %.4f pixels per pixel: they are"
                                " %.2f and %.2f pixels long, so their slopes have to differ"
                                % (readings["near"]["slope"], readings["far"]["slope"],
                                   readings["near"]["length"], readings["far"]["length"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bone_with_no_child_hangs_its_cone_at_the_declared_length(self):
        fact = self.arm("no-child")
        centre = self.centre_of("no-child", LONELY)
        background = overlay.background(fact["image"])
        line = overlay.line_points_near(fact["image"], centre, overlay.PAINT, CLEARANCE, overlay.TIP + 20.0)
        problems = []
        if not line:
            problems.append("the bone with no child holds not one painted pixel between %.0f and %.0f pixels"
                            " from its marker, so it has no cone at all" % (CLEARANCE,
                                                                            overlay.TIP + 20.0))
            self.assertEqual(problems, [], "\n".join(problems))
            return
        farthest = max(distance for distance, _x, _y in line)
        print("[T189] no-child: %d line pixels, tip %.2f (owed %.0f +- %.0f), distances %r"
              % (len(line), farthest, TIP, TIP_TOLERANCE,
                 sorted(set(round(distance) for distance, _x, _y in line))))
        if abs(farthest - TIP) > TIP_TOLERANCE:
            problems.append("the bone with no child ends its cone %.2f pixels from its marker's centre and"
                            " the declaration hangs it %d pixels out (+- %.0f)"
                            % (farthest, TIP, TIP_TOLERANCE))
        far_end = [one for one in line if one[0] >= farthest - 1.5]
        if len(far_end) > 4:
            problems.append("the cone's tip holds %d painted pixels at its farthest %.0f pixels: the two"
                            " lines are supposed to meet there" % (len(far_end), farthest))
        problems.extend(narrowing_problems(line, centre, farthest))
        problems.extend(reading_problems(fact))
        if background == overlay.PLAIN:
            problems.append("the picture's own background is the marker's colour, so no reading of it could"
                            " be trusted")
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
