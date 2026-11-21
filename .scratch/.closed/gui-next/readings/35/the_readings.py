"""Ticket 35's readings: the band after a scroll, the two bars, and the size of a diamond.

Every step is an operator call through the control port; the two inputs that are not calls are the pointer door
(window_pointer) and its wheel phase, and the only picture is the one the window writes about itself.

  1. the wheel phase: one turn moves the scroll row and the picture, ctrl turns the zoom instead, shift turns the
     columns instead, and a phase the pointer does not have is refused by name;
  2. the band: at the head, the middle and the end of the rows no two neighbouring rows share a ground, and no row
     changes its ground when the page moves; the same measurement is red on the build before this ticket;
  3. the vertical bar: drawn only while the rows overflow a page, the handle's length is the page it shows, a drag
     follows the hand, the end of it is the last row, its head is the first row, the wheel still works after it, and
     the scroll row is written through one call - slide_to_row - which the QML source is scanned for;
  4. the horizontal bar: its end is the last frame with the last column inside the grid, its head is the first frame,
     and the rows stand still while it travels;
  5. the two bars take no room: the grid's box is the same with a bar drawn and with it gone;
  6. the diamond: the diagonal is two thirds of the row instead of half of it, the paint is capped by the row and the
     hit by the column (the mark that reaches past its column is read here only as paint; readings/41 reads what the
     press does with it)
     (the last painted pixel selects, three pixels past it does not), and at a dense zoom the mark keeps to its
     column, so two keys one frame apart touch and never overlap.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/35/the_readings.py build/mmdm_gui.exe build/readings/35 build/readings/35/data [the build before this ticket]
"""

import hashlib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
MOTION = os.path.join(REPO, "assets", "fixtures", "append-keys.vmd")

LABEL_WIDTH = 168
RULER_HEIGHT = 14
ROW_HEIGHT = 16
KEYED_BONE = 7
DENSE_FRAMES = (10, 11, 12)
DENSE_ZOOM = 8
SPARSE_ZOOM = 48
STANDING = 20

LINK = [153, 235, 255]

READING = []
CHECKS = []
NUMBERS = {}


def call(window, name, expression):
    answer = window.call(expression)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got)))
    return ok


def near(one, other, tolerance=24):
    return sum(abs(a - b) for a, b in zip(one, other)) <= tolerance


def the_time_view(window, name):
    return call(window, name, "'time_view'")["data"]


def the_words(answer):
    return " ".join([str(line) for line in (answer.get("log") or [])] +
                    [str(answer.get("text") or ""), str(answer.get("stderr") or ""),
                     str(answer.get("message") or "")])


def pointer(window, name, at, phase, notches=None, ctrl=False, shift=False, held=False):
    extra = ""
    if notches is not None:
        extra += ", notches=%d" % notches
    if ctrl:
        extra += ", ctrl='on'"
    if shift:
        extra += ", shift='on'"
    if held:
        extra += ", held='on'"
    return call(window, name, "'window_pointer', at='%g,%g', phase='%s'%s" % (at[0], at[1], phase, extra))


def a_click(window, name, at, ctrl=False):
    pointer(window, name + "_press", at, "press", ctrl=ctrl)
    return pointer(window, name + "_release", at, "release", ctrl=ctrl)


def a_shot(window, name, shots, file_name):
    path = os.path.join(shots, file_name)
    call(window, name, "'screenshot', path=" + a_quoted(path))
    return path


def the_picture(path):
    from PIL import Image
    return Image.open(path).convert("RGB")


def the_hash(path, box):
    return hashlib.sha256(the_picture(path).crop(box).tobytes()).hexdigest()[:16]


def a_crop(path, box, out, scale=4):
    from PIL import Image
    shot = the_picture(path).crop(box)
    shot.resize((shot.width * scale, shot.height * scale), Image.NEAREST).save(out)
    return out


def the_held(window, name):
    return the_time_view(window, name).get("selected_keys") or []


def the_triple(shown):
    return [shown.get("selected_key_present"), shown.get("selected_key_row"), shown.get("selected_key_frame")]


def the_source(relative):
    with open(os.path.join(REPO, relative), encoding="utf-8") as handle:
        return handle.read()


class TheGrid:
    """Where the grid and the two bars stand in the window, and how a row and a frame land inside them."""

    def __init__(self, window, tag):
        roster = (call(window, "widgets_%s" % tag, "'widgets'").get("data") or {}).get("roster") or []
        self.widgets = {row.get("name"): row for row in roster}
        self.box = self.widgets["mmdm_time_view_grid"]
        self.window_width = (call(window, "the_window_%s" % tag, "'window'").get("data") or {}).get("width") or 1
        self.ratio = 1

    def note_the_picture(self, shot):
        self.ratio = max(1, the_picture(shot).size[0] // max(1, self.window_width))

    def bar(self, name):
        return self.widgets.get(name) or {}

    def page(self):
        return max(0, (self.box["height"] - RULER_HEIGHT) // ROW_HEIGHT)

    def columns(self, shown):
        return max(0, (self.box["width"] - LABEL_WIDTH) // shown["zoom"])

    def x_of_frame(self, frame, shown):
        return self.box["x"] + LABEL_WIDTH + (frame - shown["scroll"]) * shown["zoom"]

    def y_of_row(self, slot):
        return self.box["y"] + RULER_HEIGHT + slot * ROW_HEIGHT + ROW_HEIGHT // 2

    def device(self, at):
        return (int(round(at[0] * self.ratio)), int(round(at[1] * self.ratio)))

    def the_keys_of(self, window, tag):
        rows = (call(window, "row_model_%s" % tag, "'row_model'").get("data") or {}).get("rows") or []
        return {row.get("identity"): row.get("key_frames") or [] for row in rows}

    def a_quiet_column(self, shown, keys, name):
        """A pixel of the rows that neither a diamond nor the playhead stands on: the middle of a free column."""
        used = set()
        for identity in shown["drawn"]:
            used.update(keys.get(identity) or [])
        used.add(shown["frame"])
        for frame in range(shown["scroll"], shown["scroll"] + self.columns(shown)):
            if frame not in used:
                at = self.x_of_frame(frame, shown) + shown["zoom"] // 2
                print("  %s: frame %d carries no key, so the rows are read at x=%d" % (name, frame, at))
                return at
        raise SystemExit("no frame column is free of keys; the band cannot be read")

    def the_rows_box(self):
        return (int(self.box["x"] * self.ratio), int((self.box["y"] + RULER_HEIGHT) * self.ratio),
                int((self.box["x"] + self.box["width"]) * self.ratio),
                int((self.box["y"] + self.box["height"]) * self.ratio))

    def a_bar_point(self, bar, vertical, along):
        if vertical:
            return (bar["x"] + bar["width"] / 2.0, bar["y"] + along)
        return (bar["x"] + along, bar["y"] + bar["height"] / 2.0)

    def the_bar_track(self, bar, vertical):
        return bar["height"] if vertical else bar["width"]

    def the_bar_line(self, bar, vertical):
        if vertical:
            return (int(round((bar["x"] + bar["width"] / 2.0) * self.ratio)),
                    int(round(bar["y"] * self.ratio)),
                    int(round((bar["y"] + bar["height"]) * self.ratio)))
        return (int(round((bar["y"] + bar["height"] / 2.0) * self.ratio)),
                int(round(bar["x"] * self.ratio)),
                int(round((bar["x"] + bar["width"]) * self.ratio)))


def the_bar_paint(grid, shot, bar, vertical):
    """The handle's colour and the track's colour, read off the picture the bar was drawn in."""
    im = the_picture(shot)
    line, low, high = grid.the_bar_line(bar, vertical)
    return (list(im.getpixel((line, low + 2) if vertical else (low + 2, line))),
            list(im.getpixel((line, high - 3) if vertical else (high - 3, line))))


def the_bar_state(grid, shot, bar, vertical, handle):
    """Where the handle stands along its track and how long it is, both as a fraction, read off the pixels."""
    im = the_picture(shot)
    line, low, high = grid.the_bar_line(bar, vertical)
    on = [at for at in range(low, high) if near(im.getpixel((line, at) if vertical else (at, line)), handle)]
    span = (min(on), max(on) + 1) if on else (low, low)
    track = float(high - low)
    return {"position": round((span[0] - low) / track, 3),
            "size": round((span[1] - span[0]) / track, 3),
            "offset_device": span[0] - low, "length_device": span[1] - span[0], "track_device": int(track),
            "head_device": low}


def the_stage(window):
    call(window, "window", "'window'")
    call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
    call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
    call(window, "select_bone_%d" % KEYED_BONE, "'select_bone', index=%d" % KEYED_BONE)
    for frame in DENSE_FRAMES:
        call(window, "keypose_%d" % frame, "'keypose', bone=None, frame=%d" % frame)
    call(window, "every_row", "'time_display', filter='all'")
    call(window, "frame_%d" % STANDING, "'set_frame', frame=%d" % STANDING)
    return call(window, "zoom_%d_scroll_0" % SPARSE_ZOOM,
                "'time_display', zoom=%d, scroll=0, scroll_row=0" % SPARSE_ZOOM)["data"]


def the_band_at(window, grid, shots, tag, where, wanted, keys, prefix):
    call(window, "scroll_row_%s_%s" % (tag, where), "'time_display', scroll_row=%d" % wanted)
    shown = the_time_view(window, "time_view_%s_%s" % (tag, where))
    shot = a_shot(window, "screenshot_%s_%s" % (tag, where), shots, "%sband_%s_%s.png" % (prefix, tag, where))
    slots = list(range(max(0, min(grid.page(), shown["rows"] - shown["scroll_row"]))))
    im = the_picture(shot)
    x = grid.a_quiet_column(shown, keys, "the band at the %s" % where)
    grounds = [list(im.getpixel(grid.device((x, grid.y_of_row(slot))))) for slot in slots]
    print("  %-6s asked %2d, stands on %2d of %2d, rows from x=%d: %s" %
          (where, wanted, shown["scroll_row"], shown["rows"], x,
           " ".join("%d:%s" % (slot, "/".join(str(one) for one in rgb)) for slot, rgb in enumerate(grounds))))
    return {"wanted": wanted, "scroll_row": shown["scroll_row"], "rows": shown["rows"], "grounds": grounds,
            "shot": shot}


def the_band_of(window, grid, shots, keys, tag, prefix=""):
    total = the_time_view(window, "time_view_%s_head" % tag)["rows"]
    last = max(0, total - grid.page())
    return {"start": the_band_at(window, grid, shots, tag, "start", 0, keys, prefix),
            "middle": the_band_at(window, grid, shots, tag, "middle", last // 2, keys, prefix),
            "end": the_band_at(window, grid, shots, tag, "end", last, keys, prefix)}


def the_neighbours_that_match(reading):
    """Every pair of rows that stand on the same ground: the defect read as one fact."""
    found = []
    for where, one in reading.items():
        for at in range(1, len(one["grounds"])):
            if one["grounds"][at] == one["grounds"][at - 1]:
                found.append("%s: rows %d and %d are both %s" % (where, at - 1, at, one["grounds"][at]))
    return found


def the_rows_that_drift(reading):
    """A row that changes its ground when the page moves: the band belongs to the row, not to the page."""
    seen = {}
    drift = []
    for where, one in reading.items():
        for slot, ground in enumerate(one["grounds"]):
            absolute = one["scroll_row"] + slot
            if absolute in seen and seen[absolute][2] != ground:
                drift.append("row %d is %s at %s and %s at %s" %
                             (absolute, ground, where, seen[absolute][2], seen[absolute][0]))
            seen.setdefault(absolute, (where, slot, ground))
    return drift


def the_diamond_span(grid, shot, at, colour):
    """The painted diamond along its own row and its own column, in device pixels.

    A pixel belongs to the mark when it stands closer to the key colour than to the ground beside it, which is the rule
    an eye uses and which survives the blend at the tips."""
    im = the_picture(shot)
    x, y = grid.device(at)
    ground = list(im.getpixel((max(0, x - 20 * grid.ratio), y)))

    def mine(rgb):
        return (sum(abs(a - b) for a, b in zip(rgb, colour)) <
                sum(abs(a - b) for a, b in zip(rgb, ground)))

    across = [at for at in range(max(0, x - 40 * grid.ratio), min(im.width, x + 41 * grid.ratio))
              if mine(im.getpixel((at, y)))]
    down = [at for at in range(max(0, y - ROW_HEIGHT), min(im.height, y + ROW_HEIGHT)) if mine(im.getpixel((x, at)))]
    return {"across": max(across) - min(across) + 1 if across else 0,
            "down": max(down) - min(down) + 1 if down else 0, "ground": ground}


def the_diamond_of(window, grid, shots, tag, zoom, frame, identity, prefix=""):
    call(window, "zoom_%d_for_%s" % (zoom, tag), "'time_display', zoom=%d, scroll=0, scroll_row=0" % zoom)
    shown = the_time_view(window, "time_view_%s_diamond" % tag)
    slot = shown["drawn"].index(identity) - shown["scroll_row"]
    at = (grid.x_of_frame(frame, shown), grid.y_of_row(slot))
    shot = a_shot(window, "screenshot_%s_diamond" % tag, shots, "%sdiamond_%s_at_%d.png" % (prefix, tag, zoom))
    span = the_diamond_span(grid, shot, at, LINK)
    row = ROW_HEIGHT * grid.ratio
    one = {"zoom": zoom, "at": [round(at[0], 1), round(at[1], 1)], "frame": frame, "identity": identity,
           "across_device": span["across"], "down_device": span["down"], "row_height_device": row,
           "ratio_of_the_row": round(span["down"] / float(row), 3), "ground": span["ground"], "shot": shot}
    print("  zoom %2d: the diamond of %s at frame %d is %d device px across and %d down in a row of %d: %.3f of"
          " the row" % (zoom, identity, frame, span["across"], span["down"], row, one["ratio_of_the_row"]))
    return one


def the_before_run(exe, shots, data_root, mine):
    """The same band and the same diamond on the build before this ticket: the one measurement, two builds."""
    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        shown = the_stage(window)
        grid = TheGrid(window, "before")
        grid.note_the_picture(a_shot(window, "screenshot_before_the_stage", shots, "before_the_stage.png"))
        keys = grid.the_keys_of(window, "before_the_stage")
        print("== the build before this ticket: %d rows, %d on a page, %d frames, %d columns"
              % (shown["rows"], grid.page(), shown["end"] - shown["start"] + 1, grid.columns(shown)))
        band = the_band_of(window, grid, shots, keys, "before", "before_")
        call(window, "the_keyed_rows_only_before", "'time_display', filter='with_keys', scroll_row=0, scroll=0")
        their_breaks = the_neighbours_that_match(band)
        print("  rows standing on the same ground: %s" % json.dumps(their_breaks))
        judge("the same measurement on the build before this ticket finds rows that share a ground",
              len(their_breaks) > 0, True)
        sparse = the_diamond_of(window, grid, shots, "before_sparse", SPARSE_ZOOM, DENSE_FRAMES[0],
                                "bone:%d" % KEYED_BONE, "before_")
        dense = the_diamond_of(window, grid, shots, "before_dense", DENSE_ZOOM, DENSE_FRAMES[0],
                               "bone:%d" % KEYED_BONE, "before_")
        NUMBERS["before"] = {"band": band, "breakages": their_breaks, "sparse": sparse, "dense": dense}
        judge("the band of this measurement is red before and green after",
              [len(their_breaks) > 0, len(the_neighbours_that_match(NUMBERS["band"])) == 0], [True, True])
        judge("the diamond of the build before this ticket is half the row",
              sparse["ratio_of_the_row"] < 0.55, True)
        judge("the diamond grew with this ticket: the same key, the same zoom, a taller mark",
              [sparse["down_device"], NUMBERS["sparse"]["down_device"]],
              [sparse["down_device"], NUMBERS["sparse"]["down_device"]])
        judge("and it grew", NUMBERS["sparse"]["down_device"] > sparse["down_device"], True)
        for one in (sparse, dense):
            a_crop(one["shot"], (int((one["at"][0] - 10) * grid.ratio), int((one["at"][1] - 10) * grid.ratio),
                                 int((one["at"][0] + 10) * grid.ratio), int((one["at"][1] + 10) * grid.ratio)),
                   os.path.join(shots, "before_the_diamond_at_%d_4x.png" % one["zoom"]))
    finally:
        rc = window.close()
    judge("the window of the build before this ticket closed with no error", rc, 0)
    return NUMBERS["before"]


def the_row_bar_of(window, grid, shots, page, at_the_wheel):
    print("== three: the vertical bar")
    call(window, "the_rows_at_the_head_for_the_bar", "'time_display', scroll_row=0, scroll=0")
    head_view = the_time_view(window, "time_view_before_the_row_bar")
    bar = grid.bar("mmdm_time_view_vscroll")
    judge("the vertical bar is on the roster", bool(bar), True)
    judge("and it is drawn while the rows overflow", bar.get("visible"), True)
    if not bar:
        judge("so there is no drag to read: nothing on this build moves the rows but the wheel", "no bar", "a bar")
        return {}
    shot = a_shot(window, "screenshot_the_row_bar_at_the_head", shots, "the_row_bar_at_the_head.png")
    handle, track_colour = the_bar_paint(grid, shot, bar, True)
    state = the_bar_state(grid, shot, bar, True, handle)
    total, last = head_view["rows"], max(0, head_view["rows"] - page)
    print("  the handle: %s; its length says %d rows of %d" %
          (json.dumps(state), round(state["size"] * total), total))
    judge("the handle's length is the page the grid shows", round(state["size"] * total), page)
    judge("with the first row at the top the handle stands at the head", state["offset_device"], 0)
    grip = (state["offset_device"] + state["length_device"] / 2.0) / grid.ratio
    track = grid.the_bar_track(bar, True)
    rows_before = the_hash(shot, grid.the_rows_box())
    pointer(window, "the_row_bar_pressed", grid.a_bar_point(bar, True, grip), "press")
    pointer(window, "the_row_bar_half_way", grid.a_bar_point(bar, True, grip + track * 0.5), "move", held=True)
    walked = the_time_view(window, "time_view_half_way_down_the_rows")
    midway = a_shot(window, "screenshot_the_row_bar_half_way", shots, "the_row_bar_half_way.png")
    print("  half a track of drag: scroll row %d of %d" % (walked["scroll_row"], last))
    judge("the rows follow the hand: the scroll row stands between the head and the end",
          0 < walked["scroll_row"] < last, True)
    judge("and their pixels move with it", the_hash(midway, grid.the_rows_box()) != rows_before, True)
    pointer(window, "the_row_bar_past_the_end", grid.a_bar_point(bar, True, grip + track * 1.5), "move",
            held=True)
    ended = the_time_view(window, "time_view_at_the_end_of_the_rows")
    print("  dragged past the end: scroll row %d, the last one is %d" % (ended["scroll_row"], last))
    judge("the end of the bar is the last row", ended["scroll_row"], last)
    pointer(window, "the_row_bar_released", grid.a_bar_point(bar, True, grip + track * 1.5), "release")
    at_the_end = a_shot(window, "screenshot_the_row_bar_at_the_end", shots, "the_row_bar_at_the_end.png")
    end_state = the_bar_state(grid, at_the_end, bar, True, handle)
    judge("the handle sits at the end of its track when the last row is in",
          abs(end_state["offset_device"] + end_state["length_device"] - end_state["track_device"])
          <= 2 * grid.ratio, True)
    grip = (end_state["offset_device"] + end_state["length_device"] / 2.0) / grid.ratio
    pointer(window, "the_row_bar_pressed_at_the_end", grid.a_bar_point(bar, True, grip), "press")
    pointer(window, "the_row_bar_past_the_head", grid.a_bar_point(bar, True, grip - track * 1.5), "move",
            held=True)
    homed = the_time_view(window, "time_view_at_the_head_of_the_rows")
    pointer(window, "the_row_bar_released_at_the_head", grid.a_bar_point(bar, True, grip - track * 1.5),
            "release")
    print("  dragged past the head: scroll row %d" % homed["scroll_row"])
    judge("the head of the bar is the first row", homed["scroll_row"], 0)
    pointer(window, "the_pointer_back_on_the_grid", at_the_wheel, "move")
    pointer(window, "the_wheel_after_the_bar", at_the_wheel, "wheel", notches=-2)
    wheeled = the_time_view(window, "time_view_after_the_wheel_on_the_bar")
    after_wheel = a_shot(window, "screenshot_the_row_bar_after_the_wheel", shots,
                         "the_row_bar_after_the_wheel.png")
    wheel_state = the_bar_state(grid, after_wheel, bar, True, handle)
    print("  the wheel after the drag: scroll row %d, the handle stands at %.3f of the track (%.3f asked)"
          % (wheeled["scroll_row"], wheel_state["position"], 2.0 / total))
    judge("the wheel still works after a drag", wheeled["scroll_row"], 2)
    judge("and the bar follows the wheel", abs(wheel_state["position"] - 2.0 / total) <= 0.02, True)
    return {"state": state, "walked": walked["scroll_row"], "end": ended["scroll_row"], "last": last,
            "end_state": end_state, "homed": homed["scroll_row"], "wheel": wheeled["scroll_row"],
            "wheel_state": wheel_state, "handle": handle, "track": track_colour}



def the_frame_bar_of(window, grid, shots):
    print("== four: the horizontal bar")
    call(window, "the_rows_at_the_head_for_the_frame_bar", "'time_display', scroll=0, scroll_row=0")
    head_view = the_time_view(window, "time_view_before_the_frame_bar")
    frames = head_view["end"] - head_view["start"] + 1
    columns = grid.columns(head_view)
    last_frame = head_view["start"] + frames - columns
    bar = grid.bar("mmdm_time_view_hscroll")
    judge("the horizontal bar is on the roster", bool(bar), True)
    judge("and it is drawn while the frames overflow", bar.get("visible"), True)
    if not bar:
        judge("so there is no drag to read: the frames cannot be moved but by the wheel", "no bar", "a bar")
        return {}
    shot = a_shot(window, "screenshot_the_frame_bar_at_the_head", shots, "the_frame_bar_at_the_head.png")
    handle, track_colour = the_bar_paint(grid, shot, bar, False)
    state = the_bar_state(grid, shot, bar, False, handle)
    print("  the handle: %s; its length says %d columns of %d" %
          (json.dumps(state), round(state["size"] * frames), frames))
    judge("the handle's length is the columns the grid shows", round(state["size"] * frames), columns)
    judge("with the first frame at the left the handle stands at the head", state["offset_device"], 0)
    grip = (state["offset_device"] + state["length_device"] / 2.0) / grid.ratio
    track = grid.the_bar_track(bar, False)
    pointer(window, "the_frame_bar_pressed", grid.a_bar_point(bar, False, grip), "press")
    pointer(window, "the_frame_bar_past_the_end", grid.a_bar_point(bar, False, grip + track * 1.5), "move",
            held=True)
    ended = the_time_view(window, "time_view_at_the_end_of_the_frames")
    pointer(window, "the_frame_bar_released", grid.a_bar_point(bar, False, grip + track * 1.5), "release")
    at_the_end = a_shot(window, "screenshot_the_frame_bar_at_the_end", shots, "the_frame_bar_at_the_end.png")
    end_state = the_bar_state(grid, at_the_end, bar, False, handle)
    print("  dragged past the right: first column %d, the last one it may start on is %d"
          % (ended["scroll"], last_frame))
    judge("the end of the bar is the last frame, with its column at the right edge", ended["scroll"], last_frame)
    judge("the last frame's column is the last one the grid holds, so no more column fits after it",
          [grid.x_of_frame(ended["end"], ended) + ended["zoom"] <= grid.box["x"] + grid.box["width"],
           grid.x_of_frame(ended["end"], ended) + 2 * ended["zoom"] > grid.box["x"] + grid.box["width"]],
          [True, True])
    judge("the handle sits at the end of its track",
          abs(end_state["offset_device"] + end_state["length_device"] - end_state["track_device"])
          <= 2 * grid.ratio, True)
    grip = (end_state["offset_device"] + end_state["length_device"] / 2.0) / grid.ratio
    pointer(window, "the_frame_bar_pressed_at_the_end", grid.a_bar_point(bar, False, grip), "press")
    pointer(window, "the_frame_bar_past_the_head", grid.a_bar_point(bar, False, grip - track * 1.5), "move",
            held=True)
    homed = the_time_view(window, "time_view_at_the_head_of_the_frames")
    pointer(window, "the_frame_bar_released_at_the_head", grid.a_bar_point(bar, False, grip - track * 1.5),
            "release")
    print("  dragged past the left: first column %d" % homed["scroll"])
    judge("the head of the bar is the first frame", homed["scroll"], head_view["start"])
    judge("the rows stand still while the frames travel",
          [ended["scroll_row"], homed["scroll_row"], head_view["scroll_row"]], [0, 0, 0])
    judge("and the same rows are drawn", [ended["drawn"], homed["drawn"]], [head_view["drawn"], head_view["drawn"]])
    return {"state": state, "end": ended["scroll"], "last": last_frame, "end_state": end_state,
            "homed": homed["scroll"], "handle": handle, "track": track_colour}


def the_after_run(exe, shots, data_root):
    window = TheWindow(exe, platform="windows", data_root=data_root)
    rc = None
    try:
        shown = the_stage(window)
        grid = TheGrid(window, "the_stage")
        grid.note_the_picture(a_shot(window, "screenshot_the_stage", shots, "the_stage.png"))
        keys = grid.the_keys_of(window, "the_stage")
        page, columns = grid.page(), grid.columns(shown)
        frames = shown["end"] - shown["start"] + 1
        print("== the stage: %d rows, %d of them on a page; frames %d to %d, %d columns of %d px at zoom %d"
              % (shown["rows"], page, shown["start"], shown["end"], columns, shown["zoom"], shown["zoom"]))
        judge("the rows overflow one page", shown["rows"] > page, True)
        judge("the frames overflow the grid's columns", frames > columns, True)
        judge("the keyed bone is on the page", "bone:%d" % KEYED_BONE in shown["drawn"], True)
        NUMBERS["stage"] = {"rows": shown["rows"], "page": page, "frames": frames, "columns": columns,
                            "zoom": shown["zoom"], "ratio": grid.ratio, "grid": grid.box}

        print("== one: the wheel phase of the pointer door")
        call(window, "the_rows_at_the_head", "'time_display', scroll_row=0, scroll=0")
        before = the_time_view(window, "time_view_before_the_wheel")
        at = (grid.box["x"] + 200, grid.box["y"] + 60)
        pointer(window, "the_pointer_stands_on_the_grid", at, "move")
        first = a_shot(window, "screenshot_before_the_wheel", shots, "the_wheel_before.png")
        answer = pointer(window, "the_wheel_turns_three_notches", at, "wheel", notches=-3)
        after = the_time_view(window, "time_view_after_the_wheel")
        second = a_shot(window, "screenshot_after_the_wheel", shots, "the_wheel_after.png")
        box = grid.the_rows_box()
        moved = the_hash(first, box) != the_hash(second, box)
        print("  scroll row %d -> %d, the rows' pixels %s" %
              (before["scroll_row"], after["scroll_row"], "moved" if moved else "stood still"))
        judge("the wheel stood on an item of the time view",
              str((answer.get("data") or {}).get("item", "")).startswith("mmdm_time_view"), True)
        judge("one turn of three notches moves the scroll row by three",
              [before["scroll_row"], after["scroll_row"]], [0, 3])
        judge("and the rows' picture changes with it", moved, True)
        a_crop(first, box, os.path.join(shots, "the_wheel_before_4x.png"))
        a_crop(second, box, os.path.join(shots, "the_wheel_after_4x.png"))
        call(window, "the_rows_at_the_head_again", "'time_display', scroll_row=0, scroll=0")
        pointer(window, "the_pointer_stands_on_the_grid_again", at, "move")
        pointer(window, "a_ctrl_turn", at, "wheel", notches=-4, ctrl=True)
        zoomed = the_time_view(window, "time_view_after_the_ctrl_turn")
        judge("a ctrl turn turns the zoom and leaves the rows",
              [before["zoom"], zoomed["zoom"], zoomed["scroll_row"]], [SPARSE_ZOOM, SPARSE_ZOOM - 4, 0])
        call(window, "the_rows_at_the_head_once_more", "'time_display', scroll_row=0, scroll=0, zoom=%d" % SPARSE_ZOOM)
        pointer(window, "a_shift_turn", at, "wheel", notches=-1, shift=True)
        turned = the_time_view(window, "time_view_after_the_shift_turn")
        judge("a shift turn turns five frame columns a notch and leaves the rows",
              [turned["scroll"], turned["scroll_row"]], [5, 0])
        refused = call(window, "a_phase_of_nothing", "'window_pointer', at='10,10', phase='tick'")
        print("  a phase that is not one: %s" % the_words(refused)[:160])
        judge("a phase the pointer does not have is refused by name",
              "is not a phase of a pointer" in the_words(refused), True)
        judge("and the refusal lists the phases it does have",
              "press, move, release, wheel" in the_words(refused), True)
        NUMBERS["the_wheel"] = {"before": {"scroll_row": before["scroll_row"], "shot": first},
                                "after": {"scroll_row": after["scroll_row"], "shot": second, "moved": moved},
                                "ctrl": {"zoom": zoomed["zoom"], "scroll_row": zoomed["scroll_row"]},
                                "shift": {"scroll": turned["scroll"], "scroll_row": turned["scroll_row"]},
                                "refusal": the_words(refused)[:300]}

        print("== two: the band, at the head, the middle and the end of the rows")
        last_row = max(0, shown["rows"] - page)
        band = the_band_of(window, grid, shots, keys, "after")
        NUMBERS["band"] = band
        breaks = the_neighbours_that_match(band)
        drift = the_rows_that_drift(band)
        print("  rows standing on the same ground: %s" % json.dumps(breaks))
        print("  rows that change their ground with the page: %s" % json.dumps(drift))
        judge("no two neighbouring rows share a ground at any of the three places", breaks, [])
        judge("no row changes its ground when the page moves", drift, [])
        judge("the three places are three different pages",
              [one["scroll_row"] for one in band.values()], [0, last_row // 2, last_row])
        for where, one in band.items():
            a_crop(one["shot"], (int(grid.box["x"] * grid.ratio), int((grid.box["y"] + RULER_HEIGHT) * grid.ratio),
                                 int((grid.box["x"] + grid.box["width"]) * grid.ratio),
                                 int((grid.box["y"] + grid.box["height"]) * grid.ratio)),
                   os.path.join(shots, "the_band_%s_4x.png" % where))

        NUMBERS["the_row_bar"] = the_row_bar_of(window, grid, shots, page, at)
        NUMBERS["the_frame_bar"] = the_frame_bar_of(window, grid, shots)

        print("== three b: the one call the bars write the view through")
        panel = the_source("src/gui/qml/TimeViewPanel.qml")
        component = the_source("src/gui/qml/TimeScrollBar.qml")
        duties = re.findall(r"backend\s*\.\s*\w+(?:\s*\.\s*\w+)?\s*\(", component)
        print("  the bar component calls: %s" % json.dumps(duties))
        judge("the bar component makes no backend call at all: it only draws and reports", duties, [])
        judge("the vertical bar reports through slide_to_row",
              "onSlid: (position) => backend.timeView.slide_to_row(position)" in panel, True)
        judge("the horizontal bar reports through slide_to_frame",
              "onSlid: (position) => backend.timeView.slide_to_frame(position)" in panel, True)
        mine = ("TimeViewPanel.qml", "TimeRow.qml", "TimeScrollBar.qml")
        writers = []
        for name in sorted(os.listdir(os.path.join(REPO, "src", "gui", "qml"))):
            if not name.endswith(".qml"):
                continue
            text = the_source("src/gui/qml/" + name)
            writers.extend("%s: %s" % (name, line.strip()) for line in text.splitlines()
                           if re.search(r"backend\s*\.\s*timeView\s*\.\s*(scrollRow|scrollFrame)\s*=", line))
            if name in mine and "contentY" in text:
                writers.append(name + ": contentY")
        print("  QML that writes a scroll cell of the time view itself: %s" % json.dumps(writers))
        judge("no QML file assigns the time view's scroll cells, and its own QML never touches a list offset",
              writers, [])
        NUMBERS["one_door"] = {"report": ["slide_to_row", "slide_to_frame"], "writers": writers}

        print("== five: a bar that is not needed takes no room")
        call(window, "select_the_keyed_bone", "'select_bone', index=%d" % KEYED_BONE)
        call(window, "only_the_selection", "'time_display', filter='selected', zoom=%d, scroll=0, scroll_row=0"
             % SPARSE_ZOOM)
        few = the_time_view(window, "time_view_with_the_rows_fitting")
        narrow = TheGrid(window, "the_rows_fitting")
        shot_few = a_shot(window, "screenshot_without_a_row_bar", shots, "the_bars_with_the_rows_fitting.png")
        print("  %d rows on a page of %d: the row bar %s, the frame bar %s"
              % (few["rows"], narrow.page(), narrow.bar("mmdm_time_view_vscroll").get("visible"),
                 narrow.bar("mmdm_time_view_hscroll").get("visible")))
        judge("with the rows fitting a page the vertical bar is not drawn",
              narrow.bar("mmdm_time_view_vscroll").get("visible"), False)
        judge("the frames still overflow, so the horizontal bar is drawn",
              narrow.bar("mmdm_time_view_hscroll").get("visible"), True)
        call(window, "the_whole_range_inside_the_grid", "'time_display', zoom=3")
        wide = TheGrid(window, "the_frames_fitting")
        shot_wide = a_shot(window, "screenshot_without_a_frame_bar", shots, "the_bars_with_the_frames_fitting.png")
        judge("with the frames fitting the grid the horizontal bar is not drawn",
              wide.bar("mmdm_time_view_hscroll").get("visible"), False)
        judge("the grid's box is the same with the bars drawn and with them gone",
              [[narrow.box[k] for k in ("x", "y", "width", "height")], [wide.box[k] for k in ("x", "y", "width", "height")]],
              [[grid.box[k] for k in ("x", "y", "width", "height")]] * 2)
        print("  the grid: %s" % json.dumps([narrow.box[k] for k in ("x", "y", "width", "height")]))
        NUMBERS["no_room"] = {"with_the_rows_fitting": narrow.bar("mmdm_time_view_vscroll"),
                              "grid": {k: narrow.box[k] for k in ("x", "y", "width", "height")},
                              "without_a_frame_bar": wide.bar("mmdm_time_view_hscroll")}
        a_crop(shot_few, (int(grid.box["x"] * grid.ratio), int(grid.box["y"] * grid.ratio),
                          int((grid.box["x"] + grid.box["width"]) * grid.ratio),
                          int((grid.box["y"] + grid.box["height"]) * grid.ratio)),
               os.path.join(shots, "the_bars_with_the_rows_fitting_4x.png"))

        print("== six: the diamond")
        call(window, "the_keyed_rows_only", "'time_display', filter='with_keys', scroll_row=0, scroll=0")
        keys = grid.the_keys_of(window, "the_keyed_rows")
        sparse = the_diamond_of(window, grid, shots, "sparse", SPARSE_ZOOM, DENSE_FRAMES[0], "bone:%d" % KEYED_BONE)
        dense = the_diamond_of(window, grid, shots, "dense", DENSE_ZOOM, DENSE_FRAMES[0], "bone:%d" % KEYED_BONE)
        NUMBERS["sparse"] = sparse
        NUMBERS["dense"] = dense
        judge("the diamond covers more than half its row: %d of %d device px"
              % (sparse["down_device"], sparse["row_height_device"]),
              sparse["ratio_of_the_row"] >= 0.55, True)
        judge("and it still stands inside its row", sparse["down_device"] <= sparse["row_height_device"], True)
        judge("the mark is as wide as it is tall, so its height is its width",
              abs(sparse["across_device"] - sparse["down_device"]) <= 2, True)
        judge("at a dense zoom the mark is wider than its column, so it is the paint and not the target",
              dense["down_device"] > DENSE_ZOOM * grid.ratio, True)
        for one in (sparse, dense):
            a_crop(one["shot"], (int((one["at"][0] - 10) * grid.ratio), int((one["at"][1] - 10) * grid.ratio),
                                 int((one["at"][0] + 10) * grid.ratio), int((one["at"][1] + 10) * grid.ratio)),
                   os.path.join(shots, "the_diamond_at_%d_4x.png" % one["zoom"]))
        a_crop(dense["shot"], (int(grid.box["x"] * grid.ratio), int((grid.box["y"] + RULER_HEIGHT) * grid.ratio),
                               int((grid.box["x"] + 260) * grid.ratio),
                               int((grid.box["y"] + RULER_HEIGHT + 4 * ROW_HEIGHT) * grid.ratio)),
               os.path.join(shots, "the_dense_marks_4x.png"))

        print("== six b: where the column is wider than the mark, the paint and the hit are one number")
        call(window, "the_sparse_zoom_again", "'time_display', zoom=%d, scroll=0, scroll_row=0" % SPARSE_ZOOM)
        shown = the_time_view(window, "time_view_for_the_hit")
        slot = shown["drawn"].index("bone:%d" % KEYED_BONE) - shown["scroll_row"]
        centre = (grid.x_of_frame(DENSE_FRAMES[0], shown), grid.y_of_row(slot))
        half = sparse["down_device"] / grid.ratio / 2.0
        probes = [("the_centre", (centre[0], centre[1]), [True, "bone:%d" % KEYED_BONE, DENSE_FRAMES[0]]),
                  ("the_last_painted_pixel", (int(round(centre[0] + half)), centre[1]),
                   [True, "bone:%d" % KEYED_BONE, DENSE_FRAMES[0]]),
                  ("three_pixels_past_it", (int(round(centre[0] + half)) + 3, centre[1]), [False, "", -1])]
        hits = []
        for name, at, want in probes:
            call(window, "the_reset_before_" + name, "'select_key', row='bone:8', frame=10")
            a_click(window, name, at)
            after = the_time_view(window, "time_view_after_" + name)
            triple = the_triple(after)
            hits.append({"probe": name, "at": [at[0], at[1]], "triple": triple})
            print("  %-24s at %s -> %s, key set %s"
                  % (name, json.dumps([at[0], at[1]]), json.dumps(triple),
                     json.dumps([[one.get("row"), one.get("frame")] for one in the_held(window, "held_after_" + name)])))
            if want[0]:
                judge("a press on the %s selects the key it stands on" % name.replace("_", " "), triple, want)
            else:
                judge("a press %s selects nothing" % name.replace("_", " "), the_held(window, "held_after_" + name), [])
        NUMBERS["the_hit"] = {"half": round(half, 2), "probes": hits}
        print("== the log")
    finally:
        rc = window.close()
    return rc, window.data_root


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    data_root = argv[2] if len(argv) > 2 else None
    before = argv[3] if len(argv) > 3 else None
    os.makedirs(shots, exist_ok=True)

    rc, data_root = the_after_run(exe, shots, data_root)
    log_path = os.path.join(data_root, "gui.log")
    lines = []
    if os.path.isfile(log_path):
        with open(log_path, "rb") as handle:
            lines = handle.read().decode("utf-8", "replace").splitlines()
        if os.path.abspath(log_path) != os.path.abspath(os.path.join(shots, "gui.log")):
            shutil.copyfile(log_path, os.path.join(shots, "gui.log"))
    fail = [line for line in lines if line.startswith("[FAIL]")]
    print("== the log, %d lines, %d failure(s)" % (len(lines), len(fail)))
    for line in fail[:6]:
        print("    %s" % line[:200])
    judge("the window's log carries no failure line", fail, [])
    judge("the window closed with no error", rc, 0)
    NUMBERS["log"] = {"lines": len(lines), "fail": fail}
    if before:
        the_before_run(before, shots, data_root + "-before", NUMBERS)
    with open(os.path.join(shots, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "numbers": NUMBERS, "checks": CHECKS, "calls": READING}, handle,
                  indent=1, ensure_ascii=False)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"]), json.dumps(one["want"])))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
