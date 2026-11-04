#!/usr/bin/env python3
"""The bone overlay's pixels, taken from the gpu renderer: one window launch, several pictures.

The layer is drawn by the gpu renderer only, so a picture of it comes from render_frame's offscreen
read-back: device pixels at dpr = 1 (logical px == device px). One mmdm_gui launch drives every arm of
a module (open the model, pick the frame, set the selection, render) and measures each picture it wrote;
the module outside judges the facts this module reports.
"""
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# The four signals the layer is made of (sRGB bytes, the numbers of the spec).
PLAIN = (100, 100, 230)
SELECTED = (237, 20, 91)
SELECTED_LINE = (255, 50, 50)
IK = (255, 155, 0)
PAINT = (PLAIN, SELECTED, SELECTED_LINE, IK)

# The marker's three layers, the bone line and the no-child tip, in logical pixels.
OUTER_DIAMETER = 15
OUTER_RADIUS = 7.5
STROKE = 2
GAP = 2
SOLID = 7
LINE = 1
TIP = 25

DISPLAY = {"overlay": "on", "grid": "off", "axes": "off", "gizmo": "off"}

READING = re.compile(
    r"bone overlay: bones (?P<bones>\d+), drawn (?P<drawn>\d+), filtered (?P<filtered>\d+), "
    r"ik bones (?P<ik_bones>\d+), ik links (?P<ik_links>\d+), selected (?P<selected>\d+), "
    r"main bone (?P<main>-?\d+), circles (?P<circles>\d+), squares (?P<squares>\d+), "
    r"crosses (?P<crosses>\d+), centre solids (?P<solids>\d+), cone lines (?P<cone_lines>\d+), "
    r"ik fills (?P<ik_fills>\d+)")
# The layer's own line, found before it is parsed: a line that cannot be parsed is a missing cell, and
# the criterion that reads the cell has to be able to say which line it could not read.
OVERLAY_LINE = re.compile(r"bone overlay: ")

SCRIPT_MARK = "[OVERLAY] "
# The largest gap in across offsets that still counts as one edge of a bone line (in pixels).
GROUP_GAP = 1.5


# --- pictures -------------------------------------------------------------------------------------

def read_png(path):
    """(width, height, channels, bytes) of an 8-bit PNG; the bytes are rows of RGB or RGBA."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError("%s is not a PNG (first 8 bytes = %r)" % (path, data[:8]))
    cursor = 8
    idat = bytearray()
    width = height = depth = colour_type = -1
    while cursor + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[cursor:cursor + 8])
        body = data[cursor + 8:cursor + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour_type = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
        cursor += 12 + length
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(colour_type)
    if channels is None:
        raise AssertionError("%s: IHDR colour type %d is not one of the 8-bit forms this reader knows"
                             % (path, colour_type))
    if depth != 8:
        raise AssertionError("%s: IHDR bit depth %d is not 8" % (path, depth))
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    pixels = bytearray()
    previous = bytearray(stride)
    at = 0
    for _row in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        if kind == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif kind == 2:
            for i in range(stride):
                line[i] = (line[i] + previous[i]) & 0xFF
        elif kind == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif kind == 4:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                corner = previous[i - channels] if i >= channels else 0
                line[i] = (line[i] + _paeth(left, previous[i], corner)) & 0xFF
        elif kind != 0:
            raise AssertionError("%s: PNG filter type %d is not one of 0..4" % (path, kind))
        pixels += line
        previous = line
    return (width, height, channels, bytes(pixels))


def _paeth(left, above, corner):
    estimate = left + above - corner
    to_left = abs(estimate - left)
    to_above = abs(estimate - above)
    to_corner = abs(estimate - corner)
    if to_left <= to_above and to_left <= to_corner:
        return left
    return above if to_above <= to_corner else corner


def colour(image, x, y):
    width, height, channels, data = image
    if x < 0 or y < 0 or x >= width or y >= height:
        raise AssertionError("pixel (%d, %d) is outside the %dx%d picture" % (x, y, width, height))
    at = (y * width + x) * channels
    return (data[at], data[at + 1], data[at + 2])


def background(image):
    """The picture's most common colour: the layer is painted onto that one."""
    width, height, channels, data = image
    counts = {}
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            key = (data[at], data[at + 1], data[at + 2])
            counts[key] = counts.get(key, 0) + 1
    return max(counts, key=lambda key: counts[key])


def mask(image, colours=PAINT, region=None):
    """Every pixel of one of those exact colours, as a set of (x, y)."""
    width, height, channels, data = image
    x0, y0, x1, y1 = region or (0, 0, width - 1, height - 1)
    wanted = set(colours)
    found = set()
    for y in range(max(0, int(y0)), min(height - 1, int(y1)) + 1):
        row = y * width * channels
        for x in range(max(0, int(x0)), min(width - 1, int(x1)) + 1):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) in wanted:
                found.add((x, y))
    return found


def centre(pixels):
    """The centre of a set of pixels in the picture's own coordinates (pixel index i covers [i, i+1))."""
    count = len(pixels)
    return (sum(x for x, _ in pixels) / float(count) + 0.5, sum(y for _, y in pixels) / float(count) + 0.5)


def within(pixels, point, reach):
    return set((x, y) for x, y in pixels
               if abs(x + 0.5 - point[0]) <= reach and abs(y + 0.5 - point[1]) <= reach)


def marker_centre(image, near, reach=9.0, colours=PAINT):
    """The centre of the marker painted around 'near', or None when nothing is painted there.

    The region is the marker's own square: the bone line starts at the outer radius, so the only line
    pixels this box catches are the ones the marker itself already covers.
    """
    if near is None or near[0] is None:
        return None
    x, y = near
    found = mask(image, colours, (math.floor(x - reach), math.floor(y - reach),
                                  math.ceil(x + reach), math.ceil(y + reach)))
    found = within(found, (x, y), reach)
    return centre(found) if found else None


def painted(image, near, reach=9.0, colours=PAINT):
    """How many painted pixels the marker around 'near' holds (0 when nothing is painted there)."""
    if near is None or near[0] is None:
        return 0
    x, y = near
    found = mask(image, colours, (math.floor(x - reach), math.floor(y - reach),
                                  math.ceil(x + reach), math.ceil(y + reach)))
    return len(within(found, (x, y), reach))


def index_at(point, direction, distance):
    return (int(math.floor(point[0] + direction[0] * distance)),
            int(math.floor(point[1] + direction[1] * distance)))


def band_colours(image, point, distance):
    """The colours 'distance' pixels out from a centre along the four axes (right, left, down, up)."""
    return [colour(image, *index_at(point, direction, distance))
            for direction in ((1, 0), (-1, 0), (0, 1), (0, -1))]


def profile(image, start, step, count):
    """The colour of each pixel along a line: pixel i sits at start + i * step."""
    return [colour(image, *index_at(start, step, i)) for i in range(count)]


def runs(colours, classify):
    """Runs of one class along a line: (name, first index, length)."""
    out = []
    for index, one in enumerate(colours):
        name = classify(one)
        if out and out[-1][0] == name:
            out[-1][2] += 1
        else:
            out.append([name, index, 1])
    return [(name, first, length) for name, first, length in out]


def reach(image, point, direction, colours=PAINT, limit=13.0):
    """How far the paint reaches along one direction (0 when there is none)."""
    wanted = set(colours)
    found = 0.0
    for step in range(1, int(limit * 4) + 1):
        distance = step / 4.0
        if colour(image, *index_at(point, direction, distance)) in wanted:
            found = distance
    return found


def corner_fill(image, point, colours=PAINT, inner=3, outer=7):
    """How many cells of each of the four corner blocks carry paint: (least, most, cells per block).

    A square marker fills its corners and a circle leaves them empty; the least of the four blocks is
    what a judgement reads, so one corner a bone line crosses cannot carry the answer.
    """
    wanted = set(colours)
    filled = []
    for across_way in (-1, 1):
        for down_way in (-1, 1):
            count = 0
            for across in range(inner + 1, outer + 1):
                for down in range(inner + 1, outer + 1):
                    x = int(math.floor(point[0] + across_way * across))
                    y = int(math.floor(point[1] + down_way * down))
                    if colour(image, x, y) in wanted:
                        count += 1
            filled.append(count)
    return (min(filled), max(filled), (outer - inner) ** 2)


def line_offsets(image, point, towards, colours, r_min, r_max, across_limit=20.0):
    """Every painted pixel of a bone line, as (along, across, x, y) from a marker's centre.

    'towards' is the direction from this marker to the other one: 'along' runs that way, 'across' is
    perpendicular to it. Nothing closer than r_min (the marker's own paint) and nothing farther than
    r_max (the other marker's paint) is returned.
    """
    width, height, channels, data = image
    length = math.hypot(towards[0], towards[1])
    ax = towards[0] / length
    ay = towards[1] / length
    wanted = set(colours)
    points = []
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) not in wanted:
                continue
            px = x + 0.5 - point[0]
            py = y + 0.5 - point[1]
            along = px * ax + py * ay
            across = -px * ay + py * ax
            if r_min <= along <= r_max and abs(across) <= across_limit:
                points.append((along, across, x, y))
    return points


def line_points_near(image, point, colours, r_min, r_max):
    """Every painted pixel between two radii of a point, as (distance, x, y): a line without a direction.

    r_min is a Chebyshev distance, so a marker's own corners (further than its radius when it is a
    square) cannot pass for a line; r_max is a Euclidean one, so the tip is a distance.
    """
    width, height, channels, data = image
    wanted = set(colours)
    found = []
    for y in range(max(0, int(point[1] - r_max)), min(height - 1, int(point[1] + r_max)) + 1):
        row = y * width * channels
        for x in range(max(0, int(point[0] - r_max)), min(width - 1, int(point[0] + r_max)) + 1):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) not in wanted:
                continue
            distance = math.hypot(x + 0.5 - point[0], y + 0.5 - point[1])
            corner_free = max(abs(x + 0.5 - point[0]), abs(y + 0.5 - point[1]))
            if corner_free >= r_min and distance <= r_max:
                found.append((distance, x, y))
    return found


def point_distance(one, other):
    return math.hypot(one[0] - other[0], one[1] - other[1])


def edges_profile(points, step=4.0):
    """Per slice of a bone line: the edges it holds, as (least, most) across offsets.

    A line one pixel wide gives one edge per slice; the two sides of a cone give two. Slices are keyed
    by their distance along the line, so the separation of the two sides is (most of the widest edge)
    minus (least of the narrowest one).
    """
    slices = {}
    for point in points:
        key = int(point[0] // step)
        slices.setdefault(key, []).append(point[1])
    out = []
    for key in sorted(slices):
        values = sorted(slices[key])
        groups = [[values[0]]]
        for value in values[1:]:
            if value - groups[-1][-1] > GROUP_GAP:
                groups.append([value])
            else:
                groups[-1].append(value)
        out.append(((key + 0.5) * step, [(group[0], group[-1]) for group in groups]))
    return out


def fit_line(pairs):
    """Least squares through (x, y) pairs: (slope, intercept)."""
    count = float(len(pairs))
    mean_x = sum(x for x, _ in pairs) / count
    mean_y = sum(y for _, y in pairs) / count
    spread = sum((x - mean_x) ** 2 for x, _ in pairs)
    if spread == 0.0:
        return (0.0, mean_y)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in pairs) / spread
    return (slope, mean_y - slope * mean_x)


def overlay_line_of(lines):
    """The layer's own reading line as it was printed; None when no such line is there."""
    for line in lines or []:
        if OVERLAY_LINE.search(line) is not None:
            return line
    return None


def reading_of(lines):
    """The layer's own one-line reading, as its cells; None when that line is not there."""
    for line in lines or []:
        found = READING.search(line)
        if found is not None:
            return dict((key, int(value)) for key, value in found.groupdict().items())
    return None


# --- the one window launch ------------------------------------------------------------------------

def arms_to_facts(arms, environment=None):
    """One mmdm_gui launch, one picture per arm, and the product's own answers taken inside it.

    'environment' holds the injections this launch is to run under (a counter-arm's): the launch's own
    environment is built the same way either way, so an ordinary run and an injected one differ in
    nothing but that mapping.
    """
    import tmp_root
    scratch = tmp_root.tmp_dir("bone-overlay-pixels")
    if not os.path.isdir(scratch):
        os.makedirs(scratch)
    source = _script_source(arms)
    # The script's name is its own bytes: two modules run side by side in one worker pool, and one module's
    # script must not be the file the other one is about to run.
    script = os.path.join(scratch, "arms-%s.py" % hashlib.sha256(source.encode("utf-8")).hexdigest()[:16])
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    gui = _gui_environment()
    window = _window_environment(scratch)
    for name, value in (environment or {}).items():
        window[name] = value
    proc = subprocess.run([gui.exe, "python", "--script", script], capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=window, cwd=ROOT)
    facts = []
    for line in (proc.stdout or "").splitlines():
        if line.startswith(SCRIPT_MARK):
            facts.append(json.loads(line[len(SCRIPT_MARK):]))
    if proc.returncode != 0 or len(facts) != len(arms):
        raise AssertionError(
            "the window run has to be green and to report one fact block per arm (%d arms, %d blocks,"
            " rc=%r):\n%s\n%s"
            % (len(arms), len(facts), proc.returncode, _tail(proc.stdout), _tail(proc.stderr)))
    return facts


def _tail(text, limit=6000):
    return (text or "")[-limit:]


def _gui_environment():
    for extra in (HERE, os.path.join(ROOT, "tools")):
        if extra not in sys.path:
            sys.path.insert(0, extra)
    from test_13_gui_shell import gui_environment
    return gui_environment()


def _window_environment(data_dir):
    for extra in (HERE, os.path.join(ROOT, "tools")):
        if extra not in sys.path:
            sys.path.insert(0, extra)
    from control_port_support import window_environment
    env = window_environment()
    env["PATH"] = _gui_environment().qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_DATA_DIR"] = data_dir
    for variable in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                     "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX", "MMDM_OVERLAY_SKIP_CROSSES"):
        env.pop(variable, None)
    return env


SCRIPT_TEMPLATE = '''
import importlib.util
import json
import os
import sys

spec = importlib.util.spec_from_file_location("bone_overlay_pixels", __TOOL__)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

sys.path.insert(0, os.path.dirname(__TOOL__))
from door_support import door

import mmdm

ARMS = json.loads(__ARMS__)
DISPLAY = json.loads(__DISPLAY__)


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


for arm in ARMS:
    fact = {"arm": arm["name"], "picture": arm["picture"], "pixels": {}, "centres": {}, "painted": {},
            "picks": [], "reading": None, "viewport": None, "size": None}
    if arm.get("model"):
        for operator, params in door(arm["model"], arm.get("motion")):
            call(operator, **params)
    call("set_frame", frame=arm.get("frame", 0))
    call("render_display", **DISPLAY)
    for bone in arm.get("select", []):
        call("select_bone", index=bone)
    for name, params in arm.get("calls", []):
        call(name, **params)
    for bone in arm.get("bones", []):
        data = call("pixel_of", bone=bone).get("data") or {}
        fact["pixels"][str(bone)] = [data.get("pixel_x"), data.get("pixel_y")]
        fact["viewport"] = [data.get("width"), data.get("height")]
    answer = call("render_frame", output=arm["picture"], device="gpu")
    fact["overlay_line"] = tool.overlay_line_of(answer.get("log") or [])
    fact["reading"] = tool.reading_of(answer.get("log") or [])
    image = tool.read_png(arm["picture"])
    fact["size"] = [image[0], image[1]]
    for bone in arm.get("bones", []):
        near = fact["pixels"][str(bone)]
        found = tool.marker_centre(image, near)
        fact["centres"][str(bone)] = list(found) if found is not None else None
        fact["painted"][str(bone)] = tool.painted(image, near)
        for offset in arm.get("pick", {}).get(str(bone), []):
            at = [(found or near)[0] + offset[0], (found or near)[1] + offset[1]]
            data = call("pick", x=at[0], y=at[1]).get("data") or {}
            fact["picks"].append({"bone": bone, "offset": list(offset), "at": list(at),
                                  "selected": data.get("selected_bone"),
                                  "selection": data.get("selected_bones")})
    print(tool.SCRIPT_MARK + json.dumps(fact))
'''


def _script_source(arms):
    return (SCRIPT_TEMPLATE
            .replace("__TOOL__", repr(os.path.abspath(__file__)))
            .replace("__ARMS__", repr(json.dumps(arms)))
            .replace("__DISPLAY__", repr(json.dumps(DISPLAY))))
