#!/usr/bin/env python3
# WINDOW-MODULE: the layer is drawn by the gpu renderer only, so its pixels come from render_frame's
#   offscreen read-back; this module spends TWO mmdm_gui launches (the untouched skeleton, and the same
#   skeleton with the counter-arm's injection).
"""The marker of a bone that wrote down a fixed axis: a cross where the centre solid was.

A marker's centre holds one of two marks. A bone with no fixed axis keeps the solid disc it has always
had; a bone whose asset wrote down one axis of rotation has two strokes about 2 logical pixels wide at
45 degrees, running from the centre out to the inner edge of the outline (radius 5.5) - and no solid.
The outline itself still reads the one bit it read before (a bone that can translate is a square, one
that cannot is a circle), so the layer has four tiers: circle, square, cross in a circle, cross in a
square.

Every fact is measured in the offscreen picture at dpr = 1, where a logical pixel is a device pixel,
against the spec's measured numbers (outer diameter 15, stroke 2, cross stroke 2, the cross reaching the
inner edge at 5.5, no centre solid, colour (100, 100, 230)). The skeleton differs from bone to bone in
exactly two bits (MOVE and FIXED_AXIS), so every expectation comes from the asset and not from the
renderer: a file at the same path holding the other mark is what the eye cannot tell apart, so the cross
is read as numbers (where each diagonal holds paint, where the axes hold none, how wide a stroke is, how
far it reaches, what the middle run of a row measures) and never as a name or a colour.

The counter-arm is the second launch: the product is told to draw no cross ($MMDM_OVERLAY_SKIP_CROSSES),
and both the reading arm and the picture arm have to go red.

Out of scope: the bone line (that is the cone criterion's run), the four colours (the colour criterion's
run), the marker's size on its own (the size criterion's run), and picking: a cross is not a second pick
area, the pick keeps reading the outer radius. There is no judgement of "pixel-identical to an MMD
screenshot": the judgement is the measured set of numbers above.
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

TMP = tmp_root.tmp_dir("t270-fixed-axis-cross")

# One bone per tier, in the order the picture is read: the two bits the marker reads are the whole
# difference between them.
TIERS = (
    {"name": "still", "flags": models.STILL, "tier": "circle"},
    {"name": "moves", "flags": models.PLAIN, "tier": "square"},
    {"name": "still_axis", "flags": models.STILL | models.FIXED_AXIS, "tier": "circle-with-cross"},
    {"name": "moves_axis", "flags": models.PLAIN | models.FIXED_AXIS, "tier": "square-with-cross"},
)
POSITIONS = ((-9.0, 10.0, 0.0), (-3.0, 10.0, 0.0), (3.0, 10.0, 0.0), (9.0, 10.0, 0.0))
CROSSED = tuple(index for index, one in enumerate(TIERS) if one["flags"] & models.FIXED_AXIS)
# The copy that holds only the fixed-axis bones numbers those two bones from zero again.
ONLY_FIXED = (0, 1)
# The axis the asset writes down: the cross is at 45 degrees whatever this axis is, so the direction is
# not part of the judgement - it only has to be a non-zero vector, as PMX's fixed-axis field is.
FIXED_AXIS = (0.0, 1.0, 0.0)

# The marker's geometry, in logical pixels, from the spec's reference picture. The three layers read
# outside in: stroke 2 (7.5 -> 5.5), then the solid's radius 3.5. The cross replaces the solid and its
# arms reach the stroke's inner edge at 5.5.
INNER_EDGE = overlay.OUTER_RADIUS - overlay.STROKE  # 5.5
SOLID_RADIUS = overlay.SOLID / 2.0  # 3.5

# Where the cross is measured. Along its own 45 degrees: the arms hold paint from the centre out to the
# inner edge. Along the axes, and 30 degrees off an arm, a cross holds none (it is two narrow strokes,
# not a disc). A pixel is a pixel: a sample's own pixel can reach 0.7 pixels further out than the point
# asked for, which is the resolution of every distance here - so nothing past 4.5 is asked of the arms.
ARM_DISTANCES = (3.5, 4.0, 4.5)
# The square tier's arm ends in the void, so its end is read off the pixel grid: every painted cell on
# the arm, and the farthest of them along it. 5.5 to the pixel grid, and under 6.0 either way.
CROSS_REACH = (4.4, 5.7)
# 2.0 along an axis is inside a centre solid (radius 3.5) whatever the pixel's phase. 3.0 or further is
# outside a 2-wide stroke at 45 degrees: a point r along an axis sits r / sqrt(2) away from that stroke's
# centre line, which is over two pixels at r = 3 and grows from there.
SOLID_DISTANCES = (2.0,)
AXIS_DISTANCES = (3.0, 4.0, 4.5, 5.0)
# 30 degrees off each of the four arms: two 2-wide strokes hold nothing there, and the perpendicular
# distance from an arm at radius 4 is 2 pixels - twice the stroke's half width.
OFF_THE_ARM = (15.0, 75.0, 105.0, 165.0)
# A circle's stroke band is 5.5..7.5, so an arm that reaches the inner edge joins it: 6.5 is the middle of
# that band. A square's outline starts at its inner corner (5.5 * sqrt(2) = 7.78), so there the arm's own
# end is the only paint and 6.0..6.5 is empty - which bounds the cross's reach at under 6.0.
JOINED = (6.5,)
PAST_THE_ARM = (6.0, 6.5)

# The outline, read as one number (how far the paint reaches along a diagonal): a square reaches its
# corner, a circle stays at its radius. These are the same two measured thresholds the marker-shape
# criterion uses.
AXIS_REACH = (overlay.OUTER_RADIUS - 0.75, overlay.OUTER_RADIUS + 0.5)
SQUARE_DIAGONAL = 9.5
CIRCLE_DIAGONAL = 9.0

# The cross stroke's width, measured across an arm by a 0.25-pixel scan (a 2-pixel stroke lands on 9
# samples of 0.25). The middle run of a row through the centre holds two 2-wide strokes at 45 degrees,
# which cross that row over 2 * sqrt(2) = 2.8 pixels, where a centre solid is 7 pixels wide.
CROSS_STROKE = (1.4, 3.0)
CROSS_RUN = (2, 4)
SOLID_RUN = (6, 8)
STROKE_RUN = (1, 3)
OUTER_SPAN = (14, 16)

DIAGONALS = tuple((across * math.sqrt(0.5), down * math.sqrt(0.5))
                  for across in (1.0, -1.0) for down in (1.0, -1.0))
AXES = ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0))
INJECTION = "MMDM_OVERLAY_SKIP_CROSSES"


def turn(degrees):
    radians = math.radians(degrees)
    return (math.cos(radians), math.sin(radians))


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def picture_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".png")


def tier_model(name, which):
    bones = []
    for index in which:
        one = {"name": TIERS[index]["name"], "flags": TIERS[index]["flags"], "pos": POSITIONS[index], "parent": -1}
        if one["flags"] & models.FIXED_AXIS:
            one["fixed_axis"] = FIXED_AXIS
        bones.append(one)
    return models.write(model_path(name), bones)


def the_arms():
    return [
        {"name": "tiers", "model": tier_model("tiers", range(len(TIERS))), "picture": picture_path("tiers"),
         "bones": list(range(len(TIERS)))},
        {"name": "only_fixed", "model": tier_model("only-fixed", CROSSED),
         "picture": picture_path("only-fixed"), "bones": list(ONLY_FIXED)},
    ]


def the_injected_arms():
    return [{"name": "no_cross", "model": tier_model("tiers", range(len(TIERS))),
             "picture": picture_path("no-cross"), "bones": list(range(len(TIERS)))}]


# --- the picture's own numbers ---------------------------------------------------------------------

def painted_at(image, centre, direction, distance, colours=overlay.PAINT):
    return overlay.colour(image, *overlay.index_at(centre, direction, distance)) in colours


def line_runs(image, centre, direction, span=9):
    """The paint / space runs of one whole line through the centre, trimmed to its paint."""
    start = (centre[0] - direction[0] * span, centre[1] - direction[1] * span)
    colours = overlay.profile(image, start, direction, 2 * span + 1)
    classified = overlay.runs(colours, lambda one: "paint" if one in overlay.PAINT else "space")
    while classified and classified[0][0] == "space":
        classified = classified[1:]
    while classified and classified[-1][0] == "space":
        classified = classified[:-1]
    return [(name, length) for name, _first, length in classified]


def stroke_width(image, centre, direction, distance):
    """The painted width across one arm, measured perpendicular to it in 0.25-pixel steps."""
    perpendicular = (-direction[1], direction[0])
    step = (perpendicular[0] * 0.25, perpendicular[1] * 0.25)
    start = (centre[0] + direction[0] * distance - perpendicular[0] * 4.0,
             centre[1] + direction[1] * distance - perpendicular[1] * 4.0)
    colours = overlay.profile(image, start, step, 33)
    classified = overlay.runs(colours, lambda one: "paint" if one in overlay.PAINT else "space")
    middle = len(colours) // 2
    for name, first, length in classified:
        if first <= middle < first + length:
            return length * 0.25 if name == "paint" else 0.0
    return 0.0


def arm_end(image, centre, direction, colours=overlay.PAINT, limit=6.5):
    """The farthest painted cell along one arm, inside its own width: its end, to the pixel grid."""
    found = 0.0
    for y in range(int(centre[1] - limit) - 1, int(centre[1] + limit) + 2):
        for x in range(int(centre[0] - limit) - 1, int(centre[0] + limit) + 2):
            px, py = x + 0.5 - centre[0], y + 0.5 - centre[1]
            along = px * direction[0] + py * direction[1]
            across = -px * direction[1] + py * direction[0]
            if along <= 0.0 or along > limit or abs(across) > 1.2:
                continue
            if overlay.colour(image, x, y) in colours:
                found = max(found, along)
    return found


def diagonal_reach(image, centre):
    return max(overlay.reach(image, centre, direction, limit=13.0) for direction in DIAGONALS)


def outline_of(image, centre):
    reached = diagonal_reach(image, centre)
    if reached >= SQUARE_DIAGONAL:
        return "square", reached
    if reached <= CIRCLE_DIAGONAL:
        return "circle", reached
    return "neither", reached


def middle_widths(image, centre):
    """How wide the mark in the middle of a marker is, along a row and along a column through it."""
    widths = []
    for direction in ((1.0, 0.0), (0.0, 1.0)):
        runs = line_runs(image, centre, direction)
        widths.append(runs[2][1] if len(runs) == 5 else -1)
    return widths


def centre_of_marker(image, centre):
    """What the middle of one marker holds: a solid disc (7 wide) or a cross (2.8 wide), as one number."""
    widths = middle_widths(image, centre)
    if all(SOLID_RUN[0] <= one <= SOLID_RUN[1] for one in widths):
        return "solid"
    if all(CROSS_RUN[0] <= one <= CROSS_RUN[1] for one in widths):
        return "cross"
    return "neither"


# --- the judgements ---------------------------------------------------------------------------------

def reading_problems(fact, wanted, label):
    reading = fact.get("reading")
    if reading is None:
        line = fact.get("overlay_line")
        if line is None:
            return ["%s: the render reported no bone overlay reading line" % label]
        return ["%s: the bone overlay reading line carries no crosses cell (it reads %r)" % (label, line)]
    problems = []
    for cell, value in sorted(wanted.items()):
        if reading.get(cell) != value:
            problems.append("%s: the layer's own reading says %s=%r where this asset has %d"
                            % (label, cell, reading.get(cell), value))
    return problems


def readable_wanted(which):
    wanted = {"bones": len(which), "drawn": len(which), "filtered": 0,
              "circles": 0, "squares": 0, "crosses": 0, "solids": 0}
    for index in which:
        wanted["squares" if TIERS[index]["flags"] & models.MOVE else "circles"] += 1
        wanted["crosses" if TIERS[index]["flags"] & models.FIXED_AXIS else "solids"] += 1
    return wanted


def cross_problems(image, centre, square):
    """The cross read as the spec's numbers: two strokes at 45 degrees, 2 wide, out to radius 5.5."""
    where = "square" if square else "circle"
    problems = []
    for direction in DIAGONALS:
        missing = [distance for distance in ARM_DISTANCES
                   if not painted_at(image, centre, direction, distance, (overlay.PLAIN,))]
        if missing:
            problems.append("the %s marker's centre holds no cross along one diagonal: it paints none of %r"
                            " of the way out (the cross's two strokes run at 45 degrees from the centre to the"
                            " stroke's inner edge at %.1f, in the marker's own colour %r)"
                            % (where, missing, INNER_EDGE, overlay.PLAIN))
            break
    painted_off = [(degrees, distance) for degrees in OFF_THE_ARM for distance in (4.0, 4.5)
                   if painted_at(image, centre, turn(degrees), distance)]
    if painted_off:
        problems.append("the %s marker paints at %r off its diagonals, where two strokes at 45 degrees hold"
                        " nothing (the arms are 45 degrees, not a disc and not the axes)" % (where, painted_off))
    if square:
        ends = [arm_end(image, centre, direction) for direction in DIAGONALS]
        if not (CROSS_REACH[0] <= min(ends) and max(ends) <= CROSS_REACH[1]):
            problems.append("the %s marker's arms end at %r pixels from the centre where the spec says %.1f"
                            " (tolerance %.1f..%.1f; the square's inner corner is at %.2f, so an arm stretched"
                            " to the outline would end there)" % (where, ends, INNER_EDGE, CROSS_REACH[0],
                                                                 CROSS_REACH[1], INNER_EDGE * math.sqrt(2.0)))
        beyond = [(direction, distance) for direction in DIAGONALS for distance in PAST_THE_ARM
                  if painted_at(image, centre, direction, distance)]
        if beyond:
            problems.append("the %s marker paints %r along a diagonal past the arm's end, where the gap to the"
                            " square's inner corner at %.2f holds nothing" % (where, beyond,
                                                                             INNER_EDGE * math.sqrt(2.0)))
    else:
        gaps = [(direction, distance) for direction in DIAGONALS for distance in JOINED
                if not painted_at(image, centre, direction, distance)]
        if gaps:
            problems.append("the %s marker's arm does not join the stroke's inner edge: it holds no paint"
                            " at %r, in the middle of the stroke band that starts at %.1f"
                            % (where, gaps, INNER_EDGE))
    widths = [stroke_width(image, centre, direction, 4.5) for direction in DIAGONALS]
    if not (CROSS_STROKE[0] <= min(widths) and max(widths) <= CROSS_STROKE[1]):
        problems.append("the %s marker's strokes measure %r pixels across where the spec says about %d"
                        " (tolerance %.1f..%.1f)" % (where, widths, int(overlay.STROKE),
                                                     CROSS_STROKE[0], CROSS_STROKE[1]))
    solid = [(way, distance) for way in AXES for distance in AXIS_DISTANCES
             if painted_at(image, centre, way, distance)]
    if solid:
        problems.append("the %s marker still holds a centre solid: it paints %r along its axes, where two"
                        " strokes at 45 degrees leave them empty (a solid reaches %.1f)"
                        % (where, solid, SOLID_RADIUS))
    widths = middle_widths(image, centre)
    if not all(CROSS_RUN[0] <= one <= CROSS_RUN[1] for one in widths):
        problems.append("the %s marker's middle mark is %r pixels wide where a cross measures %d..%d"
                        " (two 2-wide strokes at 45 degrees cross a row over 2.8 pixels) and a centre solid"
                        " measures %d..%d" % (where, widths, CROSS_RUN[0], CROSS_RUN[1], SOLID_RUN[0],
                                             SOLID_RUN[1]))
    return problems


def solid_problems(image, centre, square):
    """A bone with no fixed axis keeps the solid the layer has always drawn, at its measured size."""
    where = "square" if square else "circle"
    problems = []
    if centre_of_marker(image, centre) != "solid":
        problems.append("the %s marker's centre is not the solid disc a bone with no fixed axis has always"
                        " had (a cross is what a fixed axis adds): its middle mark is %r pixels wide, where a"
                        " solid measures %d..%d" % (where, middle_widths(image, centre), SOLID_RUN[0],
                                                    SOLID_RUN[1]))
    filled = [(way, distance) for way in AXES for distance in SOLID_DISTANCES
              if painted_at(image, centre, way, distance)]
    if len(filled) != len(AXES) * len(SOLID_DISTANCES):
        problems.append("the %s marker paints %r of the %d points a centre solid reaches (radius %.1f)"
                        % (where, filled, len(AXES) * len(SOLID_DISTANCES), SOLID_RADIUS))
    return problems


def layering_problems(image, centre, cross, label):
    """The outline's size, unchanged by the cross: outer span 15, stroke 2, and the middle run's width."""
    problems = []
    for what, direction in (("row", (1.0, 0.0)), ("column", (0.0, 1.0))):
        runs = line_runs(image, centre, direction)
        kinds = [name for name, _length in runs]
        print("[T270] %s %s: centre (%.2f, %.2f) %r" % (label, what, centre[0], centre[1], runs))
        if kinds != ["paint", "space", "paint", "space", "paint"]:
            problems.append("%s: along the centre %s the marker reads %r and this layer is stroke, gap,"
                            " centre mark, gap, stroke" % (label, what, runs))
            continue
        span = sum(length for _name, length in runs)
        if not (OUTER_SPAN[0] <= span <= OUTER_SPAN[1]):
            problems.append("%s: along the centre %s the paint spans %d pixels where the outer diameter is"
                            " %d" % (label, what, span, overlay.OUTER_DIAMETER))
        for at, wanted in ((0, STROKE_RUN), (-1, STROKE_RUN)):
            if not (wanted[0] <= runs[at][1] <= wanted[1]):
                problems.append("%s: along the centre %s the stroke is %d pixels wide where the spec says %d"
                                " (tolerance %d..%d)" % (label, what, runs[at][1], overlay.STROKE, wanted[0],
                                                         wanted[1]))
        middle = runs[2][1]
        wanted = CROSS_RUN if cross else SOLID_RUN
        if not (wanted[0] <= middle <= wanted[1]):
            problems.append("%s: along the centre %s the middle mark is %d pixels wide where %s measures"
                            " %d..%d (a cross is two %.0f-wide strokes at 45 degrees, %.1f pixels of a row)"
                            % (label, what, middle, "a cross" if cross else "a centre solid", wanted[0],
                               wanted[1], overlay.STROKE, overlay.STROKE * math.sqrt(2.0)))
    return problems


class TheFixedAxisBoneDrawsACrossTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = dict((fact["arm"], fact) for fact in overlay.arms_to_facts(the_arms()))
        cls.injected = dict((fact["arm"], fact) for fact in
                            overlay.arms_to_facts(the_injected_arms(), {INJECTION: "1"}))

    def arm(self, name):
        self.assertIn(name, self.arms, "the window run reported no arm named %s (it reported %s)"
                      % (name, sorted(self.arms)))
        fact = self.arms[name]
        if "image" not in fact:
            fact["image"] = overlay.read_png(fact["picture"])
        return fact

    def where(self, fact, bone):
        near = fact["pixels"].get(str(bone))
        self.assertTrue(near and near[0] is not None,
                        "%s: the product projects no pixel for bone %d, so this criterion has no marker to"
                        " read (it reported %r)" % (fact["arm"], bone, near))
        self.assertEqual(fact.get("viewport"), fact.get("size"),
                         "%s: the reading's viewport %r and the picture's size %r disagree, so the projected"
                         " pixel is not the pixel of this picture" % (fact["arm"], fact.get("viewport"),
                                                                      fact.get("size")))
        return (float(near[0]), float(near[1]))

    def test_the_reading_counts_one_cross_for_each_fixed_axis_bone(self):
        problems = []
        tiers = self.arm("tiers")
        problems.extend(reading_problems(tiers, readable_wanted(range(len(TIERS))), "tiers"))
        problems.extend(reading_problems(self.arm("only_fixed"), readable_wanted(CROSSED), "only_fixed"))
        for name in ("tiers", "only_fixed"):
            print("[T270] %s reading %r" % (name, self.arm(name).get("reading")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_cross_is_two_strokes_at_45_degrees_reaching_the_inner_edge(self):
        problems = []
        tiers = self.arm("tiers")
        for bone in CROSSED:
            centre = self.where(tiers, bone)
            square = bool(TIERS[bone]["flags"] & models.MOVE)
            problems.extend(cross_problems(tiers["image"], centre, square))
            print("[T270] %s bone %d: arm paint at 4.5 %r, stroke widths %r, arm ends %r, paint at 6.0 %r"
                  % (TIERS[bone]["tier"], bone,
                     [painted_at(tiers["image"], centre, way, 4.5, (overlay.PLAIN,)) for way in DIAGONALS],
                     [stroke_width(tiers["image"], centre, way, 4.5) for way in DIAGONALS],
                     [round(arm_end(tiers["image"], centre, way), 2) for way in DIAGONALS],
                     [painted_at(tiers["image"], centre, way, 6.0) for way in DIAGONALS]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_marker_with_a_cross_keeps_its_outer_diameter_and_stroke(self):
        problems = []
        tiers = self.arm("tiers")
        for bone in CROSSED:
            square = bool(TIERS[bone]["flags"] & models.MOVE)
            problems.extend(layering_problems(tiers["image"], self.where(tiers, bone), True,
                                              TIERS[bone]["tier"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_four_tiers_are_four_different_marks(self):
        problems = []
        tiers = self.arm("tiers")
        seen = {}
        for bone in range(len(TIERS)):
            centre = self.where(tiers, bone)
            outline, reached = outline_of(tiers["image"], centre)
            middle = centre_of_marker(tiers["image"], centre)
            where = "circle" if outline == "circle" else ("square" if outline == "square" else "neither")
            tier = where + ("-with-cross" if middle == "cross" else ("-with-solid" if middle == "solid"
                                                                      else "-neither"))
            seen[bone] = tier
            wanted = ((TIERS[bone]["flags"] & models.MOVE) != 0, (TIERS[bone]["flags"] & models.FIXED_AXIS) != 0)
            axial = [overlay.reach(tiers["image"], centre, way) for way in AXES]
            print("[T270] bone %d: %s, diagonal %.2f, axial reach %r, middle widths %r"
                  % (bone, tier, reached, axial, middle_widths(tiers["image"], centre)))
            if not (AXIS_REACH[0] <= min(axial) and max(axial) <= AXIS_REACH[1]):
                problems.append("bone %d: the paint reaches %r along this marker's axes where a marker of"
                                " this layer stops at the outer radius %.1f in every tier"
                                % (bone, axial, overlay.OUTER_RADIUS))
            if outline not in ("circle", "square"):
                problems.append("bone %d: this marker's outline reaches %.2f along a diagonal, so it is neither"
                                " the circle (%.1f) nor the square (more than %.1f) the asset's MOVE bit asks"
                                " for" % (bone, reached, CIRCLE_DIAGONAL, SQUARE_DIAGONAL))
                continue
            if (outline == "square") != wanted[0]:
                problems.append("bone %d: the asset says it %s translate and the outline reads %s"
                                % (bone, "can" if wanted[0] else "cannot", outline))
            if (middle == "cross") != wanted[1]:
                problems.append("bone %d: the asset %s a fixed axis and the centre reads %r"
                                % (bone, "writes down" if wanted[1] else "writes down no", middle))
        distinct = sorted(set(seen.values()))
        if len(distinct) != 4:
            problems.append("this skeleton asks for four tiers (circle, square, circle with a cross, square"
                            " with a cross) and the picture holds %r" % (distinct,))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bone_without_a_fixed_axis_keeps_its_solid_centre(self):
        problems = []
        tiers = self.arm("tiers")
        plain = [bone for bone in range(len(TIERS)) if bone not in CROSSED]
        for bone in plain:
            square = bool(TIERS[bone]["flags"] & models.MOVE)
            problems.extend(solid_problems(tiers["image"], self.where(tiers, bone), square))
            problems.extend(layering_problems(tiers["image"], self.where(tiers, bone), False,
                                              TIERS[bone]["tier"]))
        print("[T270] the layers of the bones with no fixed axis: %r"
              % ([(bone, centre_of_marker(tiers["image"], self.where(tiers, bone))) for bone in plain],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_counter_evidence_a_fixed_axis_that_draws_no_cross_is_caught(self):
        self.assertIn("no_cross", self.injected, "the run with %s=1 reported no arm (it reported %s)"
                      % (INJECTION, sorted(self.injected)))
        untouched = self.arm("tiers")
        self.assertEqual(reading_problems(untouched, readable_wanted(range(len(TIERS))), "tiers"), [],
                         "precondition: the untouched run counts one cross for every fixed-axis bone")
        for bone in CROSSED:
            near = untouched["pixels"].get(str(bone))
            self.assertTrue(near and near[0] is not None, "precondition: bone %d is painted" % bone)
            self.assertEqual(cross_problems(untouched["image"], (float(near[0]), float(near[1])),
                                            bool(TIERS[bone]["flags"] & models.MOVE)), [],
                             "precondition: the untouched run draws the cross")
        injected = self.injected["no_cross"]
        injected["image"] = overlay.read_png(injected["picture"])
        reading = reading_problems(injected, readable_wanted(range(len(TIERS))), "no_cross")
        pictured = []
        for bone in CROSSED:
            near = injected["pixels"].get(str(bone))
            if not near or near[0] is None:
                pictured.append("bone %d is painted nowhere with %s=1" % (bone, INJECTION))
                continue
            pictured.extend(cross_problems(injected["image"], (float(near[0]), float(near[1])),
                                           bool(TIERS[bone]["flags"] & models.MOVE)))
        print("[T270] with %s=1: reading %r, picture %r" % (INJECTION, reading, pictured))
        self.assertTrue(reading, "a run that draws no cross still reported the same crosses cell: the reading"
                                 " arm would not go red")
        self.assertIn("crosses", " ".join(reading), "the reading's red does not name the crosses cell: %r"
                      % (reading,))
        self.assertTrue(pictured, "a run that draws no cross kept the picture arm green")
        self.assertIn("cross", " ".join(pictured), "the picture's red does not name the cross: %r" % (pictured,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
