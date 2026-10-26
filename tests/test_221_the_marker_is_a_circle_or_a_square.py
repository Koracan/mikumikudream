#!/usr/bin/env python3
# WINDOW-MODULE: the layer is drawn by the gpu renderer only, so its pixels come from render_frame's
#   offscreen read-back in one mmdm_gui launch; this module spends exactly that one launch.
"""Which shape a marker has: a bone that cannot translate is a circle, one that can is a square.

The declaration says a marker has one shape out of two and that the shape is the bone's own ability to
translate. This criterion builds two copies of one skeleton that differ in that one bit per bone (the
asset bytes say which bone is which) and reads the picture each copy produces: a square fills the four
corner blocks of its outline and reaches farther along the diagonals than along the axes, a circle does
not. Both reach their outer radius along the axes, which is what makes the corner and diagonal readings
about the shape rather than about a marker that is simply bigger or smaller.

The counter-arm is the second copy: a product that ignored the bit, or that picked the shape from anything
but the bone, would draw the same shapes twice and this criterion would name both.

Out of scope: how large a marker is (that is the size criterion's run lengths), which colour it wears,
and the bone line. A file at the same path holding the other shape is what the eye cannot tell apart from
a correct one, so the shape is read as two numbers (corners filled, diagonal reach) and never as a name.
"""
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

TMP = tmp_root.tmp_dir("t221-marker-shape")

# Three bones of one skeleton, so the layer holds two squares and one circle (and, in the copy, the
# other way round): two bones wearing the same shape is what makes the reading more than a coincidence.
SQUARES = (0, 2)
CIRCLE = 1
POSITIONS = ((-6.0, 10.0, 0.0), (0.0, 10.0, 0.0), (6.0, 10.0, 0.0))

# A marker reaches the outer radius along its axes either way; the corners are what separates the two.
AXIS_REACH = (overlay.OUTER_RADIUS - 0.75, overlay.OUTER_RADIUS + 0.5)
# Measured on the picture: a square fills its corner blocks and reaches the diagonal, a circle does not.
SQUARE_CORNERS = 10
CIRCLE_CORNERS = 9
SQUARE_DIAGONAL = 9.5
CIRCLE_DIAGONAL = 9.0
DIAGONAL = (0.7071067811865476, 0.7071067811865476)
AXES = ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0))


def picture_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".png")


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def shapes_model(name, squares):
    bones = []
    for index, position in enumerate(POSITIONS):
        bones.append({"name": "bone%d" % index,
                      "flags": models.PLAIN if index in squares else models.STILL,
                      "pos": position, "parent": -1})
    return models.write(model_path(name), bones)


def the_arms():
    return [
        {"name": "built", "model": shapes_model("shapes", SQUARES), "picture": picture_path("built"),
         "bones": list(range(len(POSITIONS)))},
        {"name": "swapped", "model": shapes_model("shapes-swapped", (CIRCLE,)),
         "picture": picture_path("swapped"), "bones": list(range(len(POSITIONS)))},
    ]


def shape_at(image, centre):
    """The two numbers a shape is read as: the corner blocks it fills and how far it reaches sideways."""
    corners = overlay.corner_fill(image, centre)
    diagonal = max(overlay.reach(image, centre, direction, limit=13.0) for direction in (DIAGONAL,
                                                                                          (-DIAGONAL[0], DIAGONAL[1]),
                                                                                          (DIAGONAL[0], -DIAGONAL[1]),
                                                                                          (-DIAGONAL[0], -DIAGONAL[1])))
    axes = [overlay.reach(image, centre, direction, limit=13.0) for direction in AXES]
    return {"corners": corners, "diagonal": diagonal, "axes": axes}


def shape_problems(label, shape, square):
    problems = []
    least, most, cells = shape["corners"]
    if not (AXIS_REACH[0] <= min(shape["axes"]) and max(shape["axes"]) <= AXIS_REACH[1]):
        problems.append("%s: the marker reaches %r along its axes and a marker of this layer reaches the"
                        " outer radius %.1f on every one of them" % (label, shape["axes"], overlay.OUTER_RADIUS))
    if square:
        if least < SQUARE_CORNERS:
            problems.append("%s: the bone can translate and the marker fills only %d of %d cells in its"
                            " least filled corner block (a square fills them: at least %d)"
                            % (label, least, cells, SQUARE_CORNERS))
        if shape["diagonal"] < SQUARE_DIAGONAL:
            problems.append("%s: the bone can translate and the marker reaches %.2f pixels along a diagonal"
                            " where a square of this size reaches more than %.1f (its corners are right"
                            " angles, so the diagonal is longer than the axes' %.1f)"
                            % (label, shape["diagonal"], SQUARE_DIAGONAL, overlay.OUTER_RADIUS))
    else:
        if most > CIRCLE_CORNERS:
            problems.append("%s: the bone cannot translate and the marker fills %d of %d cells in one of its"
                            " corner blocks where a circle leaves them empty (at most %d)"
                            % (label, most, cells, CIRCLE_CORNERS))
        if shape["diagonal"] > CIRCLE_DIAGONAL:
            problems.append("%s: the bone cannot translate and the marker reaches %.2f pixels along a"
                            " diagonal where a circle stays at its radius (at most %.1f)"
                            % (label, shape["diagonal"], CIRCLE_DIAGONAL))
    return problems


class TheMarkerIsACircleOrASquareTest(unittest.TestCase):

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
                             " it to (%r), so this criterion has no marker to read"
                             % (name, bone, fact["pixels"].get(str(bone))))
        return found

    def test_the_bone_that_cannot_translate_is_a_circle_and_the_others_are_squares(self):
        problems = []
        shapes = {}
        for name in ("built", "swapped"):
            fact = self.arm(name)
            squares = SQUARES if name == "built" else (CIRCLE,)
            for bone in range(len(POSITIONS)):
                shape = shape_at(fact["image"], self.centre_of(name, bone))
                shapes[(name, bone)] = shape
                problems.extend(shape_problems("%s bone %d" % (name, bone), shape, bone in squares))
                print("[T221] %s bone %d: %s, corners %r, diagonal %.2f, axes %r"
                      % (name, bone, "square" if bone in squares else "circle", shape["corners"],
                         shape["diagonal"], shape["axes"]))
        reading = self.arm("built")["reading"]
        if reading is None:
            problems.append("the built arm reported no bone overlay reading line")
        else:
            counted = {"circles": 0, "squares": 0}
            for bone in range(len(POSITIONS)):
                counted["squares" if bone in SQUARES else "circles"] += 1
            for cell, value in sorted(counted.items()):
                if reading[cell] != value:
                    problems.append("the layer's own reading says %s=%d and this skeleton holds %d"
                                    % (cell, reading[cell], value))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_copies_differ_in_the_pictures_they_produce(self):
        """The counter-arm: one bit per bone moved the shape, so the same skeleton reads two ways."""
        problems = []
        built = self.arm("built")
        swapped = self.arm("swapped")
        for bone in range(len(POSITIONS)):
            left = shape_at(built["image"], self.centre_of("built", bone))
            right = shape_at(swapped["image"], self.centre_of("swapped", bone))
            if (left["corners"][0] >= SQUARE_CORNERS) == (right["corners"][0] >= SQUARE_CORNERS):
                problems.append("bone %d is %s in both copies: the copies differ in nothing but the bone's"
                                " ability to translate, so its marker has to change shape as well"
                                % (bone, "a square" if left["corners"][0] >= SQUARE_CORNERS else "a circle"))
        print("[T221] the shapes the two copies paint: %r"
              % ([(name, [shape_at(self.arm(name)["image"], self.centre_of(name, bone))["corners"]
                            for bone in range(len(POSITIONS))])
                  for name in ("built", "swapped")],))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
