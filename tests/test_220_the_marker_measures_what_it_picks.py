#!/usr/bin/env python3
# WINDOW-MODULE: the layer is drawn by the gpu renderer only, so its pixels come from render_frame's
#   offscreen read-back in one mmdm_gui launch; this module spends exactly that one launch.
"""The marker's size on screen, and the fact that the product picks with that same size.

A marker is three layers: an outer stroke, a gap and a solid. Their widths are the spec's device pixels
(outer diameter 15, stroke 2, gap 2, solid 7) and the offscreen frame draws at dpr = 1, so the logical
pixels of the declaration are the device pixels of the picture. The criterion reads them as run lengths
through a marker's centre, on a square and on a circle, along a row and along a column.

The same size is what the product picks with: the drawn marker's centre comes out of the picture, the
product is asked to pick there and at a point outside the outer radius, and the answers must be hit and
miss. The marker whose colour the selection changes keeps its size, and so does one the camera has been
orbited around, so neither colour nor distance is the ruler here.

The pair also holds the other way: this layer draws only the bones an editor can handle (visible,
handleable, not driven by physics). A copy of the same skeleton with one of those three dropped is
neither painted nor picked where the control copy paints and picks the same bone, and the layer's own
one-line reading counts the three as filtered.

Out of scope: what shape a marker has (the circle and the square are here only as the two things this
size is measured on), which colour a layer wears, and the bone line. The window path's device pixel
ratio is not judged: a window screenshot is resampled to the widget's logical size, which is a second
ruler this criterion does not have.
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

TMP = tmp_root.tmp_dir("t220-marker-size")

# The two bones the size is measured on: one that can translate (a square), one that cannot (a circle).
SQUARE = 0
CIRCLE = 1
SIZES_POSITIONS = ((-4.0, 10.0, 0.0), (4.0, 10.0, 0.0))

# Five bones of the same skeleton, three of which one copy filters out.
FILTERED_POSITIONS = ((-10.0, 10.0, 0.0), (-5.0, 10.0, 0.0), (0.0, 10.0, 0.0),
                      (5.0, 10.0, 0.0), (10.0, 10.0, 0.0))
INVISIBLE = 1
NOT_HANDLEABLE = 2
PHYSICS_DRIVEN = 3
STILL_DRAWN = (0, 4)

# The three layers of a marker, as widths from the outside in: stroke, gap, solid, gap, stroke.
LAYERING = (("stroke", overlay.STROKE), ("gap", overlay.GAP), ("solid", overlay.SOLID),
            ("gap", overlay.GAP), ("stroke", overlay.STROKE))
# The paint has to reach the stroke's outer edge and not one pixel further: the reach is the radius.
OUTSIDE = overlay.OUTER_RADIUS + 3.0
INSIDE_THE_STROKE = overlay.OUTER_RADIUS - 1.5
# A marker is a few hundred painted pixels; one stray pixel is not a marker.
MARKER_PIXELS = 80
# The product's projection and the drawn centre are the same point, within one pixel.
PLACED = 1.0


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def picture_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".png")


def sizes_model():
    return models.write(model_path("sizes"), [
        {"name": "square", "flags": models.PLAIN, "pos": SIZES_POSITIONS[SQUARE], "parent": -1},
        {"name": "circle", "flags": models.STILL, "pos": SIZES_POSITIONS[CIRCLE], "parent": -1},
    ])


def filter_model(name, filtered):
    bones = []
    for index, position in enumerate(FILTERED_POSITIONS):
        flags = models.PLAIN
        if filtered and index == INVISIBLE:
            flags &= ~models.VISIBLE
        if filtered and index == NOT_HANDLEABLE:
            flags &= ~models.OPERABLE
        bones.append({"name": "bone%d" % index, "flags": flags, "pos": position, "parent": -1})
    bodies = ({"name": "driven", "bone": PHYSICS_DRIVEN, "mode": models.PHYSICS_AND_BONE},) if filtered else ()
    return models.write(model_path(name), bones, bodies=bodies)


def the_arms():
    sizes = sizes_model()
    control = filter_model("filter-control", filtered=False)
    filtered = filter_model("filter-filtered", filtered=True)
    return [
        {"name": "plain", "model": sizes, "bones": [SQUARE, CIRCLE], "picture": picture_path("plain"),
         "pick": {str(SQUARE): [(0.0, 0.0), (INSIDE_THE_STROKE, 0.0), (OUTSIDE, 0.0)],
                  str(CIRCLE): [(0.0, 0.0), (INSIDE_THE_STROKE, 0.0), (OUTSIDE, 0.0)]}},
        {"name": "selected", "model": sizes, "bones": [SQUARE, CIRCLE], "picture": picture_path("selected"),
         "select": [SQUARE]},
        {"name": "orbited", "model": sizes, "bones": [SQUARE, CIRCLE], "picture": picture_path("orbited"),
         "calls": [["move_camera", {"gesture": "orbit", "dx": "120", "dy": "0"}]]},
        {"name": "orbited", "model": sizes, "bones": [SQUARE, CIRCLE], "picture": picture_path("orbited"),
         "calls": [["move_camera", {"gesture": "orbit", "dx": "120", "dy": "0"}]]},
        {"name": "control", "model": control, "bones": list(range(len(FILTERED_POSITIONS))),
         "picture": picture_path("control"), "pick": {str(bone): [(0.0, 0.0)] for bone in STILL_DRAWN
                                                      + (INVISIBLE, NOT_HANDLEABLE, PHYSICS_DRIVEN)}},
        {"name": "filtered", "model": filtered, "bones": list(range(len(FILTERED_POSITIONS))),
         "picture": picture_path("filtered"), "pick": {str(bone): [(0.0, 0.0)] for bone in STILL_DRAWN
                                                       + (INVISIBLE, NOT_HANDLEABLE, PHYSICS_DRIVEN)}},
    ]


def layering_of(colours, background):
    """The marker's layers from the outside in, as (layer, width), measured along one line."""
    classified = overlay.runs(colours, lambda one: "paint" if one in overlay.PAINT
                              else ("space" if one == background else "other"))
    while classified and classified[0][0] == "space":
        classified = classified[1:]
    while classified and classified[-1][0] == "space":
        classified = classified[:-1]
    if [one[0] for one in classified] != ["paint", "space", "paint", "space", "paint"]:
        return [(one[0], one[2]) for one in classified]
    return [("stroke", classified[0][2]), ("gap", classified[1][2]), ("solid", classified[2][2]),
            ("gap", classified[3][2]), ("stroke", classified[4][2])]


def row_colours(image, centre, span=9):
    left = int(math.floor(centre[0])) - span
    return overlay.profile(image, (left, centre[1]), (1, 0), 2 * span + 1)


def column_colours(image, centre, span=9):
    top = int(math.floor(centre[1])) - span
    return overlay.profile(image, (centre[0], top), (0, 1), 2 * span + 1)


def closer_than(one, other, limit):
    return abs(one[0] - other[0]) <= limit and abs(one[1] - other[1]) <= limit


class TheMarkerMeasuresWhatItPicksTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = dict((fact["arm"], fact) for fact in overlay.arms_to_facts(the_arms()))
        cls.images = {}
        cls.backgrounds = {}

    def arm(self, name):
        self.assertIn(name, self.arms, "the window run reported no arm named %s (it reported %s)"
                      % (name, sorted(self.arms)))
        fact = self.arms[name]
        if fact["picture"] not in self.images:
            self.images[fact["picture"]] = overlay.read_png(fact["picture"])
            self.backgrounds[fact["picture"]] = overlay.background(self.images[fact["picture"]])
        fact["image"] = self.images[fact["picture"]]
        fact["background"] = self.backgrounds[fact["picture"]]
        return fact

    def centre_of(self, name, bone):
        fact = self.arm(name)
        found = fact["centres"].get(str(bone))
        self.assertIsNotNone(found, "%s: bone %d is not painted at all, so this module has no marker to"
                             " measure there (the product projects it to %r)"
                             % (name, bone, fact["pixels"].get(str(bone))))
        return found

    def test_a_marker_is_stroke_gap_solid_gap_stroke_on_the_centre_row_and_column(self):
        problems = []
        for name in ("plain", "selected", "orbited"):
            fact = self.arm(name)
            for bone in (SQUARE, CIRCLE):
                centre = self.centre_of(name, bone)
                for what, colours in (("row", row_colours(fact["image"], centre)),
                                      ("column", column_colours(fact["image"], centre))):
                    measured = layering_of(colours, fact["background"])
                    print("[T220] %s bone %d %s: centre (%.2f, %.2f) %r"
                          % (name, bone, what, centre[0], centre[1], measured))
                    if measured != list(LAYERING):
                        problems.append(
                            "%s bone %d: along the centre %s the marker reads %r, and the declaration says"
                            " %r (outer diameter %d, stroke %d, gap %d, solid %d device pixels)"
                            % (name, bone, what, measured, list(LAYERING), overlay.OUTER_DIAMETER,
                               overlay.STROKE, overlay.GAP, overlay.SOLID))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_pick_reaches_the_painted_stroke_and_stops_at_the_outer_radius(self):
        fact = self.arm("plain")
        problems = []
        for bone in (SQUARE, CIRCLE):
            centre = self.centre_of("plain", bone)
            projected = fact["pixels"].get(str(bone))
            if projected[0] is None:
                problems.append("bone %d: the product projects no pixel for it" % bone)
                continue
            if not closer_than(tuple(projected), centre, PLACED):
                problems.append("bone %d: the product says the bone lands on (%.2f, %.2f) and the marker it"
                                " drew stands on (%.2f, %.2f): the picture and the projection disagree by"
                                " more than %.1f pixel" % (bone, projected[0], projected[1], centre[0],
                                                           centre[1], PLACED))
        for pick in fact["picks"]:
            bone = pick["bone"]
            offset = pick["offset"]
            reach = math.hypot(offset[0], offset[1])
            if reach == 0.0:
                wanted = bone
                why = "a pick on the drawn marker's own centre has to select it"
            elif reach < overlay.OUTER_RADIUS:
                wanted = bone
                why = ("a pick %.1f pixels out still sits on the painted stroke (the outer radius is %.1f)"
                       % (reach, overlay.OUTER_RADIUS))
            else:
                wanted = -1
                why = ("a pick %.1f pixels out is beyond the outer radius %.1f, so it has to miss"
                       % (reach, overlay.OUTER_RADIUS))
            if pick["selected"] != wanted:
                problems.append("bone %d: %s, and the product answered selected_bone=%r at (%.2f, %.2f)"
                                % (bone, why, pick["selected"], pick["at"][0], pick["at"][1]))
        reading = fact["reading"]
        if reading is None:
            problems.append("the render reported no bone overlay reading line")
        elif reading["drawn"] != 2:
            problems.append("the layer says it drew %d markers and this arm's model has 2 bones"
                            % reading["drawn"])
        print("[T220] plain: pick answers %r" % [(pick["bone"], pick["offset"], pick["selected"])
                                                 for pick in fact["picks"]])
        print("[T220] plain: projected %r, drawn %r"
              % (fact["pixels"], [self.centre_of("plain", bone) for bone in (SQUARE, CIRCLE)]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_marker_keeps_its_size_when_the_selection_changes_its_colour(self):
        problems = []
        rows = {}
        for name in ("plain", "selected"):
            fact = self.arm(name)
            rows[name] = [(bone, layering_of(row_colours(fact["image"],
                                                                    self.centre_of(name, bone)),
                                                         fact["background"]))
                          for bone in (SQUARE, CIRCLE)]
        if rows["plain"] != rows["selected"]:
            problems.append("the same two markers read %r with nothing selected and %r with one selected:"
                            " the selection changes a marker's colour, not its size"
                            % (rows["plain"], rows["selected"]))
        print("[T220] layering plain %r selected %r" % (rows["plain"], rows["selected"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bone_the_layer_leaves_out_is_neither_painted_nor_picked(self):
        control = self.arm("control")
        filtered = self.arm("filtered")
        problems = []
        for bone in range(len(FILTERED_POSITIONS)):
            here = control["pixels"].get(str(bone))
            there = filtered["pixels"].get(str(bone))
            if here is None or there is None or not closer_than(tuple(here), tuple(there), 0.01):
                problems.append("bone %d: the two copies project it to %r and %r, so the two pictures are"
                                " not of the same skeleton in the same place" % (bone, here, there))
        for bone in STILL_DRAWN:
            if control["painted"][str(bone)] < MARKER_PIXELS:
                problems.append("bone %d: the control copy holds %d painted pixels around it and a marker"
                                " is at least %d" % (bone, control["painted"][str(bone)], MARKER_PIXELS))
            if filtered["painted"][str(bone)] < MARKER_PIXELS:
                problems.append("bone %d is not filtered in either copy and the filtered copy holds only %d"
                                " painted pixels around it" % (bone, filtered["painted"][str(bone)]))
        reasons = {INVISIBLE: "not visible", NOT_HANDLEABLE: "not handleable",
                   PHYSICS_DRIVEN: "driven by physics"}
        for bone, reason in sorted(reasons.items()):
            if control["painted"][str(bone)] < MARKER_PIXELS:
                problems.append("bone %d: the control copy holds %d painted pixels around it, so the"
                                " control premise (it is painted when nothing filters it) does not hold"
                                % (bone, control["painted"][str(bone)]))
            if filtered["painted"][str(bone)] != 0:
                problems.append("bone %d is %s and the layer painted %d pixels around its own pixel"
                                % (bone, reason, filtered["painted"][str(bone)]))
        for pick in control["picks"]:
            if pick["selected"] != pick["bone"]:
                problems.append("control bone %d: the pick at its marker selected %r"
                                % (pick["bone"], pick["selected"]))
        for pick in filtered["picks"]:
            wanted = pick["bone"] if pick["bone"] in STILL_DRAWN else -1
            if pick["selected"] != wanted:
                problems.append("filtered bone %d: the pick at the pixel it projects to answered %r where"
                                " the layer draws %s" % (pick["bone"], pick["selected"],
                                                         "that marker" if wanted != -1 else "nothing"))
        reading = filtered["reading"]
        if reading is None:
            problems.append("the filtered arm reported no bone overlay reading line")
        else:
            wanted = {"bones": len(FILTERED_POSITIONS), "drawn": len(STILL_DRAWN),
                      "filtered": len(FILTERED_POSITIONS) - len(STILL_DRAWN)}
            for cell, value in sorted(wanted.items()):
                if reading[cell] != value:
                    problems.append("the filtered arm's own reading says %s=%d where this skeleton has %d"
                                    % (cell, reading[cell], value))
        print("[T220] control painted %r filtered painted %r reading %r"
              % (control["painted"], filtered["painted"], filtered["reading"]))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
