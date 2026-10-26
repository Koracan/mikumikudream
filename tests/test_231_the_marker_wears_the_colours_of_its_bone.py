#!/usr/bin/env python3
# WINDOW-MODULE: the layer is drawn by the gpu renderer only, so its pixels come from render_frame's
#   offscreen read-back in one mmdm_gui launch; this module spends exactly that one launch.
"""The colours a marker and its bone line wear, layer by layer, and which bone changes which layer.

The declaration composes a marker out of three layers whose colours do not take each other's place: the
solid is red when the bone is in the selection and blue otherwise; the stroke follows the same rule, but a
bone on an IK chain wears the IK orange there instead; the gap is filled with that orange for the IK host
alone; and a selected bone's bone line is the second red, which is not the marker's red. A bone that is
both host and link is a host first (orange gap, stroke back to the marker's colour).

This criterion builds one skeleton with all of those bones in it (a plain bone, an IK link, the IK host
that names that link, a selected bone whose bone line runs to the next marker, and a neighbour), renders
it three times - nothing selected, that one bone selected, that bone and the plain one selected - and reads
the exact colour of the stroke band, the gap band and the solid of every marker, plus every pixel of the
selected bone's bone line. Selection changes the picture only where the rule says it does: a neighbouring
bone keeps its colour, which is what makes the reading about the bone it is taken on.

The counter-arm moves the IK fact in the asset: a copy where the IK constraint sits on another bone must
paint the orange gap on that bone, and a copy with two IK hosts must paint two. The layer's own reading
line is read next to the pixels (how many hosts it filled, how many bones it marked selected).

Out of scope: which shape a marker has, how wide its layers are, and the bone line's geometry (its angle
and its width are another criterion's).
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

TMP = tmp_root.tmp_dir("t231-marker-colours")

PLAIN_BONE = 0
LINK_BONE = 1
HOST_BONE = 2
CHOSEN_BONE = 3
NEIGHBOUR_BONE = 4
# The only bone whose marker has a bone line of its own: its tail is the neighbour's bone.
TAILS = {CHOSEN_BONE: NEIGHBOUR_BONE}
POSITIONS = ((-8.0, 10.0, 0.0), (-4.0, 10.0, 0.0), (0.0, 10.0, 0.0), (4.0, 10.0, 0.0), (8.0, 10.0, 0.0))

# Where a layer is sampled: inside the stroke band and inside the gap band of a marker of this size.
STROKE_SAMPLE = 6.0
GAP_SAMPLE = 4.0
# A bone line is read between the two markers it runs between, away from both of them.
LINE_CLEARANCE = 9.0

# Each arm: whose markers are hosts, whose are links (the bones the hosts' constraints name), and the
# selection the arm asks for. The constraints themselves are the asset's, one per host.
ARMS = (
    {"name": "none", "hosts": {HOST_BONE: LINK_BONE}, "selected": (), "select": []},
    {"name": "one", "hosts": {HOST_BONE: LINK_BONE}, "selected": (CHOSEN_BONE,), "select": [CHOSEN_BONE]},
    {"name": "group", "hosts": {HOST_BONE: LINK_BONE}, "selected": (PLAIN_BONE, CHOSEN_BONE),
     "select": [PLAIN_BONE], "add": [CHOSEN_BONE]},
    {"name": "moved", "hosts": {PLAIN_BONE: LINK_BONE}, "selected": (), "select": []},
    {"name": "two", "hosts": {PLAIN_BONE: LINK_BONE, HOST_BONE: LINK_BONE}, "selected": (), "select": []},
    {"name": "host-wins", "hosts": {HOST_BONE: LINK_BONE, LINK_BONE: PLAIN_BONE}, "selected": (),
     "select": []},
)


def links_of(arm):
    return set(arm["hosts"].values())


def picture_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".png")


def model_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name + ".pmx")


def colours_model(name, hosts):
    """One skeleton whose constraints are the hosts the arm names: each host drives the link it is given."""
    bones = []
    for index, position in enumerate(POSITIONS):
        flags = models.PLAIN
        if index in hosts:
            flags |= models.IK
        if index == CHOSEN_BONE:
            flags |= models.TAIL_IS_BONE
        bone = {"name": "bone%d" % index, "flags": flags, "pos": position, "parent": -1}
        if index == CHOSEN_BONE:
            bone["tail"] = NEIGHBOUR_BONE
        bones.append(bone)
    ik = dict((index, {"target": link, "links": [link]}) for index, link in hosts.items())
    return models.write(model_path(name), bones, ik=ik)


def the_arms():
    arms = []
    for one in ARMS:
        model = colours_model("colours-" + one["name"], one["hosts"])
        calls = [["select_row", {"row": "bone:%d" % bone, "mode": "add"}] for bone in one.get("add", [])]
        arms.append({"name": one["name"], "model": model, "picture": picture_path(one["name"]),
                     "bones": list(range(len(POSITIONS))), "select": one["select"], "calls": calls})
    return arms


def expected_of(arm, bone):
    """The three layers of one bone's marker, as the declaration composes them."""
    selected = bone in arm["selected"]
    host = bone in arm["hosts"]
    link = bone in links_of(arm)
    stroke = overlay.IK if (link and not host) else (overlay.SELECTED if selected else overlay.PLAIN)
    return {"stroke": stroke,
            "gap": overlay.IK if host else None,
            "solid": overlay.SELECTED if selected else overlay.PLAIN}


def incoming_line_of(bone):
    """The bone whose line runs into this marker, if any: it is the one whose tail names this bone."""
    for owner, tail in TAILS.items():
        if tail == bone:
            return owner
    return None


def gap_allowance(arm, bone, background):
    """What a marker's gap holds, and whose line may run under it.

    The gap is the one layer a bone line crosses: the marker paints its stroke and its solid, and the line
    of the bone that names this one reaches this marker's centre, so it shows in the gap on one side.
    """
    gap = overlay.IK if bone in arm["hosts"] else background
    owner = incoming_line_of(bone)
    return (gap, set() if owner is None else {line_colour_of(arm, owner)})


def line_colour_of(arm, bone):
    if bone in arm["selected"]:
        return overlay.SELECTED_LINE
    return overlay.IK if (bone in links_of(arm) and bone not in arm["hosts"]) else overlay.PLAIN


class TheMarkerWearsTheColoursOfItsBoneTest(unittest.TestCase):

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

    def test_every_layer_of_every_marker_wears_the_colour_its_bone_is_owed(self):
        problems = []
        counts = {}
        for one in ARMS:
            name = one["name"]
            fact = self.arm(name)
            background = overlay.background(fact["image"])
            gaps = 0
            selected = 0
            for bone in range(len(POSITIONS)):
                expected = expected_of(one, bone)
                centre = self.centre_of(name, bone)
                stroke = overlay.band_colours(fact["image"], centre, STROKE_SAMPLE)
                gap = overlay.band_colours(fact["image"], centre, GAP_SAMPLE)
                solid = overlay.colour(fact["image"], *overlay.index_at(centre, (0.0, 0.0), 0.0))
                print("[T231] %s bone %d: stroke %r gap %r solid %r, expected %r"
                      % (name, bone, stroke, gap, solid, expected))
                if any(one_colour != expected["stroke"] for one_colour in stroke):
                    problems.append("%s bone %d: the stroke band wears %r and this bone is owed %r on all"
                                    " four sides" % (name, bone, stroke, expected["stroke"]))
                wanted_gap, under_the_line = gap_allowance(one, bone, background)
                if any(one_colour not in set([wanted_gap]) | under_the_line for one_colour in gap):
                    problems.append("%s bone %d: the gap band wears %r and this bone is owed %r on every"
                                    " side (a bone line may run under it: %r)"
                                    % (name, bone, gap, wanted_gap, sorted(under_the_line)))
                if sum(1 for one_colour in gap if one_colour == wanted_gap) < 3:
                    problems.append("%s bone %d: only %d of the four sides of its gap wear %r, so the gap is"
                                    " not the ring the layer leaves empty"
                                    % (name, bone, sum(1 for one_colour in gap if one_colour == wanted_gap),
                                       wanted_gap))
                if solid != expected["solid"]:
                    problems.append("%s bone %d: the solid wears %r and this bone is owed %r"
                                    % (name, bone, solid, expected["solid"]))
                gaps += 1 if expected["gap"] is not None else 0
                selected += 1 if bone in one["selected"] else 0
            reading = fact["reading"]
            if reading is None:
                problems.append("%s: the render reported no bone overlay reading line" % name)
                continue
            if reading["ik_fills"] != gaps:
                problems.append("%s: the layer says it filled %d gap rings where the picture holds %d"
                                % (name, reading["ik_fills"], gaps))
            if reading["selected"] != selected:
                problems.append("%s: the layer says it marked %d bones selected and the selection holds %d"
                                % (name, reading["selected"], selected))
            counts[name] = (gaps, selected, reading["ik_fills"], reading["selected"])
        print("[T231] gaps / selected per arm: %r" % (counts,))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_selected_bones_line_is_the_second_red_and_a_plain_bones_line_is_blue(self):
        problems = []
        for name, bone in (("none", CHOSEN_BONE), ("one", CHOSEN_BONE), ("group", CHOSEN_BONE)):
            fact = self.arm(name)
            arm = [one for one in ARMS if one["name"] == name][0]
            start = self.centre_of(name, bone)
            end = self.centre_of(name, NEIGHBOUR_BONE)
            length = overlay.point_distance(start, end)
            points = overlay.line_offsets(fact["image"], start, (end[0] - start[0], end[1] - start[1]),
                                          overlay.PAINT, LINE_CLEARANCE, length - LINE_CLEARANCE)
            wanted = line_colour_of(arm, bone)
            found = {}
            for _along, _across, x, y in points:
                one_colour = overlay.colour(fact["image"], x, y)
                found[one_colour] = found.get(one_colour, 0) + 1
            print("[T231] %s bone %d line from (%.2f, %.2f) to (%.2f, %.2f): %r"
                  % (name, bone, start[0], start[1], end[0], end[1], found))
            if not points:
                problems.append("%s bone %d: the bone line to bone %d holds not one pixel between the two"
                                " markers" % (name, bone, NEIGHBOUR_BONE))
            if set(found) - {wanted}:
                problems.append("%s bone %d: its bone line carries %r where this bone is owed %r"
                                % (name, bone, sorted(set(found) - {wanted}), wanted))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_neighbour_keeps_its_colour_while_the_bone_beside_it_is_selected(self):
        problems = []
        for name in ("one", "group"):
            fact = self.arm(name)
            arm = [one for one in ARMS if one["name"] == name][0]
            background = overlay.background(fact["image"])
            for bone in range(len(POSITIONS)):
                if bone in arm["selected"]:
                    continue
                expected = expected_of(arm, bone)
                centre = self.centre_of(name, bone)
                stroke = overlay.band_colours(fact["image"], centre, STROKE_SAMPLE)
                if any(one_colour != expected["stroke"] for one_colour in stroke):
                    problems.append("%s bone %d is not selected and its stroke wears %r: the selection of"
                                    " the bone beside it leaked into this marker (it is owed %r)"
                                    % (name, bone, stroke, expected["stroke"]))
                solid = overlay.colour(fact["image"], *overlay.index_at(centre, (0.0, 0.0), 0.0))
                if solid != expected["solid"]:
                    problems.append("%s bone %d is not selected and its solid wears %r (it is owed %r)"
                                    % (name, bone, solid, expected["solid"]))
            if background == overlay.SELECTED:
                problems.append("%s: the picture's own background is the marker's red, so no reading of"
                                " that colour could be trusted" % name)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
