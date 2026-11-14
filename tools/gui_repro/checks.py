"""The judgements one walk is held to.

Every expectation comes from something outside the window: the catalog the
package ships (what a translated label is), the product's own readings (how
many rows the time view shows, the frame the session stands on, the camera the
viewport looks through) and the numbers a beat publishes (how many batches were
handed over, how many beats the window's own clock ran).

A check whose input is missing is a failure and not a skip: a cell nobody could
read is not a cell that agreed.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import window_facts

MIN_DRAWN_SHARE = 0.03
MIN_CHANGED_SHARE = 0.01
CAMERA_CELLS = ("yaw", "pitch", "distance")


def step(run, name):
    for one in run.get("steps", []):
        if one.get("id") == name or one.get("step") == name:
            return one
    return {}


def answer_of(run, name, operator):
    return (step(run, name).get("readings") or {}).get(operator) or {}


def reading(run, name, operator):
    data = answer_of(run, name, operator).get("data")
    return data if isinstance(data, dict) else {}


def action(run, name, operator):
    for one in step(run, name).get("actions") or []:
        if one.get("operator") == operator:
            return one.get("answer") or {}
    return {}


def actions_of(run, name):
    return [one.get("operator") for one in step(run, name).get("actions") or []]


def facts(run, name):
    return window_facts.parse(step(run, name).get("uia") or [])


def handed(run, name):
    ledger = reading(run, name, "viewport_ledger")
    for cell in ("handovers", "uploads"):
        if ledger.get(cell) is not None:
            return int(ledger.get(cell))
    return 0


def time_rows(run, name):
    display = reading(run, name, "time_display")
    if display.get("rows") is not None:
        return int(display.get("rows"))
    view = reading(run, name, "time_view")
    if view.get("rows") is not None:
        return int(view.get("rows"))
    return None


def catalog(run):
    path = os.path.join(run.get("package", ""), "i18n", "catalog.tsv")
    table = {}
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                cells = line.rstrip("\n").split("\t")
                if len(cells) >= 3:
                    table.setdefault(cells[1], set()).add(cells[2])
    except OSError:
        return {}
    return table


def crop(path, rect, window=None):
    """The viewport's own pixels, cut out of the window's screenshot.

    The widget rects come from the accessibility tree in device pixels and a
    screenshot may be taken in logical ones, so the rect is scaled by the one
    ratio that tells the two apart: the image's width over the window's.
    """
    if not rect or not path or not os.path.exists(path):
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    with Image.open(path) as image:
        scale = 1.0
        if window and window.get("w"):
            scale = image.width / float(window["w"])
        box = (int(rect["x"] * scale), int(rect["y"] * scale),
               int((rect["x"] + rect["w"]) * scale), int((rect["y"] + rect["h"]) * scale))
        area = image.convert("RGB").crop(box)
        sample = area.resize((max(1, area.width // 2), max(1, area.height // 2)))
        pixels = list(sample.getdata())
    counts = {}
    for pixel in pixels:
        counts[pixel] = counts.get(pixel, 0) + 1
    if not counts:
        return None
    modal = max(counts, key=counts.get)
    painted = sum(count for pixel, count in counts.items()
                  if max(abs(pixel[channel] - modal[channel]) for channel in range(3)) > 24)
    return {"pixels": pixels, "drawn_share": painted / float(len(pixels)), "modal": modal}


def changed(before, after):
    if before is None or after is None or len(before["pixels"]) != len(after["pixels"]):
        return None
    moved = sum(1 for left, right in zip(before["pixels"], after["pixels"])
                if max(abs(left[channel] - right[channel]) for channel in range(3)) > 12)
    return moved / float(len(before["pixels"]))


def shot(run, name):
    return (step(run, name).get("screenshot") or {}).get("data") or {}


def viewport_crop(run, name):
    return crop(shot(run, name).get("path"), run.get("viewport") or facts(run, "1").get("viewport"),
                run.get("window_rect") or facts(run, "1").get("window"))


def camera(run, name):
    data = reading(run, name, "handles")
    if not all(cell in data for cell in CAMERA_CELLS):
        return None
    return tuple(round(float(data[cell]), 4) for cell in CAMERA_CELLS)


def _checks(run):
    out = []
    zh = catalog(run).get("zh", set())
    viewport = run.get("viewport") or facts(run, "1").get("viewport")

    def add(group, name, title, ok, expected, actual):
        out.append({"group": group, "id": name, "title": title, "ok": bool(ok), "expected": str(expected),
                    "actual": str(actual)})

    state = reading(run, "1", "state")
    ledger = reading(run, "1", "viewport_ledger")
    add("1", "preview", "the window opens in the real-time preview", state.get("preview") == "real-time",
        "preview=real-time", "preview=%s" % state.get("preview"))
    frame = state.get("frame")
    add("1", "frame", "a frame is standing when the window opens",
        isinstance(frame, int) and frame >= 0, "frame>=0", "frame=%s" % frame)
    add("1", "handed", "the viewport was handed a picture before anybody plays", handed(run, "1") >= 1, "handed>=1",
        "handed=%s" % handed(run, "1"))
    opened = viewport_crop(run, "1")
    add("1", "picture", "the viewport is not blank",
        opened is not None and opened["drawn_share"] >= MIN_DRAWN_SHARE,
        "at least %.0f%% of the viewport is drawn" % (MIN_DRAWN_SHARE * 100),
        "unreadable" if opened is None else "%.1f%% drawn" % (opened["drawn_share"] * 100))
    fps = next((text for text in facts(run, "1").get("time_texts") or [] if "fps" in text), "")
    number = max([int(word) for word in fps.replace("（", " ").replace("(", " ").split() if word.isdigit()] or [0])
    add("1", "fps", "the time view reports the beat rate it runs at", number > 0, "fps>0", "fps=%s" % (fps or "none"))

    clicked = facts(run, "2")
    rows = clicked["structure_rows"]
    kinds = [row["kind"] for row in rows if row["kind"]]
    unknown = sorted({kind for kind in kinds if kind not in zh})
    add("2", "kind_i18n", "the structure view's kind column is translated", bool(kinds) and not unknown,
        "every one of the %d kind cells is a catalog text" % len(kinds),
        "no rows" if not rows else "untranslated: %s" % (unknown or "none"))
    labels = [text for text in clicked["properties_labels"] if text]
    raw = {key.split(".", 2)[-1] for key in catalog(run).get("zh", set()) | catalog(run).get("en", set())
           if key.startswith("prop.component.") or key.startswith("prop.camera_")}
    unknown = sorted({text for text in labels if text in raw})
    add("2", "properties_i18n", "the properties panel's labels are translated", bool(labels) and not unknown,
        "no row wears the data layer's own name", "no labels" if not labels else "raw names: %s" % (unknown or "none"))
    camera_label = next((text for text in zh if text.endswith("注视点 X") or text == "look at X"), "")
    pose_label = next((text for text in zh if text.endswith("位置 X") and "quaternion" not in text), "")
    camera_shown = bool(camera_label) and camera_label in labels
    pose_shown = bool(pose_label) and pose_label in labels
    add("2", "on_demand", "only the section the selection stands on is on the panel", camera_shown and not pose_shown,
        "the scene camera's fields and no pose field", "camera=%s pose=%s" % (camera_shown, pose_shown))

    distance = window_facts.field_named(clicked, ("距离", "distance")) or {}
    try:
        positive = float(distance.get("value") or "") > 0
    except ValueError:
        positive = False
    add("2", "distance_sign", "the distance a person reads is positive in front of the look-at point", positive,
        "a number > 0", "the field %r holds %r" % (distance.get("label"), distance.get("value")))

    state = reading(run, "3", "state")
    add("3", "selected", "the imported model is the model the session stands on", (state.get("bones") or 0) > 0,
        "bones>0", "bones=%s" % state.get("bones"))
    rows = reading(run, "3", "row_model").get("rows") or []
    model_name = next((row.get("name") or "" for row in rows if row.get("kind") == "model"), "")
    if " " in model_name and model_name.startswith("#"):
        model_name = model_name.split(" ", 1)[1]
    bones = len([row for row in rows if row.get("kind") == "bone"])
    summary = " \n".join(facts(run, "3").get("properties_lines") or [])
    add("3", "model_info", "the properties panel says which model stands there",
        bool(model_name) and model_name in summary and str(bones) in summary,
        "the name %r and the bone count %d" % (model_name, bones), "the panel says %r" % summary[:200])
    shown = time_rows(run, "3")
    add("3", "time_rows", "the time view shows only the rows the filter asks for",
        shown is not None and shown <= 5 and shown < len(rows), "a handful of rows, not %d" % len(rows),
        "rows=%s" % shown)
    drawn = viewport_crop(run, "3b")
    add("3", "viewport", "the viewport draws the model that was just imported",
        handed(run, "3b") >= 1 and drawn is not None and drawn["drawn_share"] >= MIN_DRAWN_SHARE,
        "a batch handed over and a drawn viewport",
        "handed=%s, %s" % (handed(run, "3b"),
                           "unreadable" if drawn is None else "%.1f%% drawn" % (drawn["drawn_share"] * 100)))
    add("3", "title", "the title says the project has unsaved edits", facts(run, "3").get("title", "").endswith("*"),
        "a title ending in *", "title=%r" % facts(run, "3").get("title", ""))

    motion = action(run, "4", "open_motion")
    add("4", "motion_import", "the motion file is imported", motion.get("ok") is True, "ok=true",
        motion.get("error") or "ok=%s" % motion.get("ok"))
    end = reading(run, "4", "timeline").get("end_frame")
    add("4", "motion_landed", "the keys the file carries landed on the timeline", (end or 0) > 0, "end_frame>0",
        "end_frame=%s" % end)

    stood = reading(run, "6", "state").get("frame")
    add("5", "playback", "playing moves the cursor", isinstance(stood, int) and stood >= 1, "frame>=1",
        "frame=%s" % stood)
    paused = reading(run, "6", "playback")
    add("5", "pause", "pausing stops the playback", paused.get("playing") is False, "playing=false",
        "playing=%s" % paused.get("playing"))

    before = camera(run, "6")
    pressed = camera(run, "6a")
    turned = camera(run, "6b")
    add("6", "press", "pressing the middle button moves nothing",
        before is not None and before == pressed, "the camera %s" % (before,),
        "unreadable" if pressed is None else "the camera %s" % (pressed,))
    add("6", "drag", "dragging the middle button turns the camera",
        before is not None and turned is not None and turned != pressed,
        "a camera other than %s" % (pressed,), "unreadable" if turned is None else "the camera %s" % (turned,))
    moved = changed(viewport_crop(run, "6b"), viewport_crop(run, "6c"))
    add("6", "redraw", "the viewport shows what the drag did",
        moved is not None and moved >= MIN_CHANGED_SHARE, "a redrawn picture (>= %.0f%% of the crop)"
        % (MIN_CHANGED_SHARE * 100),
        "handed %s -> %s, %s" % (handed(run, "6b"), handed(run, "6c"),
                                 "unreadable" if moved is None else "%.1f%% changed" % (moved * 100)))

    status = facts(run, "7").get("status", "")
    add("7", "status", "the status line stays the session's own cells",
        status.startswith("session:") and len(status) < 220, "session:<cells>, short",
        "%d characters: %r" % (len(status), status[:140]))

    view = answer_of(run, "1", "time_view")
    add("R", "time_view", "the time view answers a reading", isinstance(view.get("data"), dict) and bool(view["data"]),
        "a data cell", view.get("error") or "no data")
    widgets = answer_of(run, "1", "widgets").get("data")
    add("R", "widgets", "the widgets reading says what the panels hold",
        isinstance(widgets, dict) and "properties" in widgets, "a properties cell",
        "no data at all" if not isinstance(widgets, dict) else str(sorted(widgets))[:160])
    panels = answer_of(run, "1", "panel_switches").get("data")
    add("R", "panel_switches", "the panel switches answer a reading", isinstance(panels, dict) and bool(panels),
        "a data cell with the three panels", "no data" if not isinstance(panels, dict) else str(panels)[:160])
    pixel = action(run, "3", "pixel_of")
    add("R", "pixel_pair", "the viewport's pixel pair reaches the session", pixel.get("ok") is True,
        "pixel_of answers with a pixel", pixel.get("error") or "ok=%s" % pixel.get("ok"))
    return out


def report(run):
    results = _checks(run)
    width = max(len(one["title"]) for one in results)
    group = None
    failed = 0
    for one in results:
        if one["group"] != group:
            group = one["group"]
            print("\n[%s]" % group)
        if not one["ok"]:
            failed += 1
        print("  %s  %-*s  %s" % ("PASS" if one["ok"] else "FAIL", width, one["title"],
                                  "" if one["ok"] else "expected %s, got %s" % (one["expected"], one["actual"])))
    print("\n%d checks, %d failed" % (len(results), failed))
    return 1 if failed else 0
