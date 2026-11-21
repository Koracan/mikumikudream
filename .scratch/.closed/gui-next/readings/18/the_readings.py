"""Ticket 18's readings in one real window: the cross on a panel closes the panel, not nothing.

Every step is an operator call through the control port. The cross and the View menu rows are pressed with the
pointer door (ticket 16), which answers the item it landed on, so no press is guessed: the cross is found by moving
over the panel's header, and the menu row is the row the View menu draws for that panel.

The reading is the panel cell of the session (panel_switches), the roster cell of the panel (widgets: x, width,
visible) and the window's own picture (screenshot). The menu tick is read as pixels of that picture: the check box
of the row is a light checkmark when the row is ticked and an empty square when it is not.

A cross and a View menu row act on one panel only: the cross shuts that panel, the row flips that panel. Neither
touches any other panel, so every expectation below names the whole six-cell board after the act and not a board
that some other act was silently assumed to have produced.

  - the structure cross closes the dock, the middle takes the pixels it left, the other docks keep theirs;
  - the View menu opens it again in the same lane, at the width it had (also after a divider moved it);
  - the same for the properties dock on the right;
  - all six panels are switched off and on once, and no other panel is squeezed out.

Run it from the repository root:

    python .scratch/gui-next/readings/18/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/18
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
MOTION = os.path.join(REPO, "assets", "fixtures", "append-keys.vmd")

PANELS = ("viewport", "timeline", "structure", "properties", "console", "help")
WIDGETS = {
    "viewport": "mmdm_viewport",
    "timeline": "mmdm_time_view",
    "structure": "mmdm_dock_structure",
    "properties": "mmdm_dock_properties",
    "console": "mmdm_dock_console",
    "help": "mmdm_dock_help",
}
CROSSES = {
    "structure": "mmdm_dock_close_structure",
    "properties": "mmdm_dock_close_properties",
    "console": "mmdm_dock_close_console",
    "help": "mmdm_dock_close_help",
}
VIEW_TITLE = (90, 12)
HELP_TITLE = (123, 12)
VIEW_ROW = {"viewport": 40, "timeline": 63, "structure": 87, "properties": 110, "console": 468}
HELP_ROW_USAGE = 40

READING = []
CHECKS = []


def call(window, name, expression, record=True):
    answer = window.call(expression)
    if record:
        READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got)))


def judge_true(what, got):
    judge(what, bool(got), True)


def click(window, name, at, record=True):
    call(window, name + "_press", "'window_pointer', at='%d,%d', phase='press'" % at, record)
    return call(window, name + "_release", "'window_pointer', at='%d,%d', phase='release'" % at, record)


def find_item(window, name, rect, wanted):
    """The first pixel of the rectangle (right to left, top to bottom) whose move the door answers with wanted."""
    x0 = rect["x"] + rect["width"] - 2
    x1 = max(rect["x"], rect["x"] + rect["width"] - 40)
    for y in range(rect["y"] + 2, rect["y"] + 24, 2):
        for x in range(x0, x1, -2):
            answer = call(window, "probe", "'window_pointer', at='%d,%d', phase='move'" % (x, y), record=False)
            if (answer.get("data") or {}).get("item") == wanted:
                return (x, y)
    return None


def roster_rows(window, name):
    answer = call(window, name, "'widgets'")
    return {row["name"]: row for row in answer.get("data", {}).get("roster", [])}


def snapshot(window, name):
    panels = call(window, name + "_panels", "'panel_switches'").get("data", {})
    window_cells = call(window, name + "_window", "'window'").get("data", {})
    roster = roster_rows(window, name + "_widgets")
    return {"panels": panels, "window": window_cells, "roster": roster}


def dock_of(snap, panel):
    return snap["roster"].get(WIDGETS[panel], {})


def central_of(snap):
    return snap["roster"].get("mmdm_central", {})


def all_cells(snap):
    return {panel: snap["panels"].get(panel) for panel in PANELS}


def judge_switches(snap, on, tag):
    want = {panel: panel in on for panel in PANELS}
    judge(tag + ": the six panel cells", all_cells(snap), want)
    for panel, name in WIDGETS.items():
        row = dock_of(snap, panel)
        if row:
            judge(tag + ": " + panel + " on the roster is visible", row.get("visible"), panel in on)


def judge_docks_kept(snap, tag, panels):
    for panel in panels:
        row = dock_of(snap, panel)
        judge_true(tag + ": " + panel + " still has a width", row.get("width", 0) > 0)
        judge(tag + ": " + panel + " is still shown", row.get("visible"), True)


def judge_other_docks(snap, tag, gone):
    for panel in ("structure", "properties"):
        if panel in gone:
            continue
        row = dock_of(snap, panel)
        judge(tag + ": " + panel + " is untouched", (row.get("x"), row.get("width"), row.get("visible")),
              (960, 320, True) if panel == "properties" else (0, 240, True))


def tick_pixels(picture, row_y):
    """How many of the pixels inside the row's check box are the light checkmark (0 when the row is not ticked)."""
    from PIL import Image

    image = Image.open(picture).convert("RGB")
    x0, x1 = 154, 187
    y0, y1 = int(row_y * 2) - 16, int(row_y * 2) + 11
    light = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            red, green, blue = image.getpixel((x, y))
            if red >= 150 and green >= 150 and blue >= 150:
                light += 1
    return light


def main(argv):
    exe = argv[0] if argv else "build/mmdm_gui.exe"
    shots = argv[1] if len(argv) > 1 else HERE
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform="windows")

    def shot(name):
        answer = call(window, name, "'screenshot', path=" + a_quoted(os.path.join(shots, name + ".png")))
        data = answer.get("data", {})
        judge_true(name + ": the window wrote a picture", data.get("bytes", 0) > 0)
        return os.path.join(shots, name + ".png")

    def open_view_menu(tag):
        click(window, tag + "_view_menu", VIEW_TITLE)

    def choose_view_row(name, panel):
        open_view_menu(name)
        click(window, name + "_row", (150, VIEW_ROW[panel]))

    def choose_help_row(name):
        click(window, name + "_help_menu", HELP_TITLE)
        click(window, name + "_row", (150, HELP_ROW_USAGE))

    try:
        print("== the window, one model, one bone, one frame")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=1")
        call(window, "set_frame", "'set_frame', frame=12")
        start = snapshot(window, "start")
        print("  window %sx%s" % (start["window"]["width"], start["window"]["height"]))
        base_viewport = start["window"]["viewport_width"]
        central = central_of(start)
        structure = dock_of(start, "structure")
        properties = dock_of(start, "properties")
        print("  the structure dock %s,%s is %s wide; the central lane %s,%s is %s wide; the properties %s,%s is %s wide"
              % (structure["x"], structure["y"], structure["width"], central["x"], central["y"],
                 central["width"], properties["x"], properties["y"], properties["width"]))
        judge("the start: every panel but the two hidden docks is shown",
              all_cells(start), {"viewport": True, "timeline": True, "structure": True, "properties": True,
                                 "console": False, "help": False})
        handle = central["x"] - structure["width"]
        judge("the handle between the structure dock and the central lane", handle, 2)
        judge("the viewport before anything", base_viewport, 716)

        print("== one: the structure cross closes the dock, and the middle takes its pixels")
        cross = find_item(window, "structure_cross_probe", structure, CROSSES["structure"])
        judge_true("the door found the cross of the structure dock", cross is not None)
        print("  the cross is the item the door names at %s" % (cross,))
        answer = click(window, "structure_cross", cross)
        judge("the press landed on the structure dock's cross", (answer.get("data") or {}).get("item"),
              "mmdm_dock_close_structure")
        closed = snapshot(window, "structure_closed")
        judge_switches(closed, ("viewport", "timeline", "properties"), "structure closed")
        structure = dock_of(closed, "structure")
        print("  the structure dock on the roster: visible=%s x=%s width=%s"
              % (structure.get("visible"), structure.get("x"), structure.get("width")))
        judge("the closed structure dock is off the roster's visible list", structure.get("visible"), False)
        central = central_of(closed)
        judge("the central lane moved to the window's left edge", central.get("x"), 0)
        judge("the central lane took the structure dock and its handle",
              central.get("width"), base_viewport + structure.get("width") + handle)
        judge("the viewport took the same pixels", closed["window"]["viewport_width"],
              base_viewport + structure.get("width") + handle)
        judge_other_docks(closed, "structure closed", ("structure",))
        shot("the_structure_is_closed")

        print("== two: while it is closed, the View menu draws its row unticked")
        open_view_menu("structure_closed_menu")
        picture = shot("the_view_menu_structure_unticked")
        structure_ticks = tick_pixels(picture, VIEW_ROW["structure"])
        viewport_ticks = tick_pixels(picture, VIEW_ROW["viewport"])
        print("  the check box of the structure row holds %d light pixels; the viewport row's %d"
              % (structure_ticks, viewport_ticks))
        judge("the structure row is unticked", structure_ticks, 0)
        judge_true("the viewport row is still ticked", viewport_ticks > 20)

        print("== three: the View menu row opens it again, in its own lane and at its own width")
        click(window, "structure_row", (150, VIEW_ROW["structure"]))
        reopened = snapshot(window, "structure_reopened")
        judge_switches(reopened, PANELS[:4], "structure reopened")
        structure = dock_of(reopened, "structure")
        judge("the structure dock is back where it stood", (structure.get("x"), structure.get("width")),
              (0, 240))
        central = central_of(reopened)
        judge("the central lane gave the pixels back", (central.get("x"), central.get("width")), (242, 716))
        judge("the viewport is 716 wide again", reopened["window"]["viewport_width"], 716)
        judge_other_docks(reopened, "structure reopened", ("structure",))
        shot("the_structure_is_back")

        print("== four: the properties cross closes the right dock, and the middle takes its pixels")
        properties = dock_of(reopened, "properties")
        cross = find_item(window, "properties_cross_probe", properties, CROSSES["properties"])
        judge_true("the door found the cross of the properties dock", cross is not None)
        print("  the cross is the item the door names at %s" % (cross,))
        answer = click(window, "properties_cross", cross)
        judge("the press landed on the properties dock's cross", (answer.get("data") or {}).get("item"),
              "mmdm_dock_close_properties")
        closed = snapshot(window, "properties_closed")
        judge_switches(closed, ("viewport", "timeline", "structure"), "properties closed")
        properties = dock_of(closed, "properties")
        judge("the closed properties dock is off the roster's visible list", properties.get("visible"), False)
        central = central_of(closed)
        judge("the central lane kept its left edge", central.get("x"), 242)
        judge("the central lane took the properties dock and the handle to its right",
              central.get("width"), base_viewport + properties.get("width") + handle)
        judge("the viewport took the same pixels", closed["window"]["viewport_width"],
              base_viewport + properties.get("width") + handle)
        judge_other_docks(closed, "properties closed", ("properties",))
        shot("the_properties_are_closed")

        print("== five: while it is closed, the View menu draws its row unticked and the structure row ticked")
        open_view_menu("properties_closed_menu")
        picture = shot("the_view_menu_properties_unticked")
        properties_ticks = tick_pixels(picture, VIEW_ROW["properties"])
        structure_ticks = tick_pixels(picture, VIEW_ROW["structure"])
        print("  the check box of the properties row holds %d light pixels; the structure row's %d"
              % (properties_ticks, structure_ticks))
        judge("the properties row is unticked", properties_ticks, 0)
        judge_true("the structure row is ticked again", structure_ticks > 20)

        print("== six: the View menu row opens the right dock again")
        click(window, "properties_row", (150, VIEW_ROW["properties"]))
        reopened = snapshot(window, "properties_reopened")
        judge_switches(reopened, PANELS[:4], "properties reopened")
        properties = dock_of(reopened, "properties")
        judge("the properties dock is back where it stood", (properties.get("x"), properties.get("width")),
              (960, 320))
        central = central_of(reopened)
        judge("the central lane gave the pixels back", (central.get("x"), central.get("width")), (242, 716))
        judge("the viewport is 716 wide again", reopened["window"]["viewport_width"], 716)
        shot("the_properties_are_back")

        print("== seven: a divider's width survives the round trip")
        answer = call(window, "divider_structure", "'divider', panel='structure', pixels=300")
        judge("the structure dock took 300 pixels", (answer.get("data") or {}).get("after"), 300)
        moved = snapshot(window, "structure_300")
        structure = dock_of(moved, "structure")
        central = central_of(moved)
        judge("the structure dock is 300 wide", (structure.get("width"), central.get("x")), (300, 302))
        cross = find_item(window, "structure_cross_300_probe", structure, CROSSES["structure"])
        judge_true("the door found the cross of the 300-pixel structure dock", cross is not None)
        click(window, "structure_cross_300", cross)
        closed = snapshot(window, "structure_300_closed")
        judge("the 300-pixel structure dock is closed",
              all_cells(closed)["structure"], False)
        choose_view_row("structure_300", "structure")
        back = snapshot(window, "structure_300_back")
        structure = dock_of(back, "structure")
        central = central_of(back)
        judge("the structure dock came back at 300 pixels", (structure.get("x"), structure.get("width")),
              (0, 300))
        judge("the central lane stands after it again", (central.get("x"), central.get("width")), (302, 656))
        judge("the viewport is 656 wide again", back["window"]["viewport_width"], 656)

        answer = call(window, "divider_properties", "'divider', panel='properties', pixels=360")
        judge("the properties dock took 360 pixels", (answer.get("data") or {}).get("after"), 360)
        moved = snapshot(window, "properties_360")
        properties = dock_of(moved, "properties")
        central = central_of(moved)
        judge("the properties dock is 360 wide at 920", (properties.get("x"), properties.get("width")), (920, 360))
        cross = find_item(window, "properties_cross_360_probe", properties, CROSSES["properties"])
        judge_true("the door found the cross of the 360-pixel properties dock", cross is not None)
        click(window, "properties_cross_360", cross)
        closed = snapshot(window, "properties_360_closed")
        judge("the 360-pixel properties dock is closed", all_cells(closed)["properties"], False)
        choose_view_row("properties_360", "properties")
        back = snapshot(window, "properties_360_back")
        properties = dock_of(back, "properties")
        central = central_of(back)
        judge("the properties dock came back at 360 pixels", (properties.get("x"), properties.get("width")),
              (920, 360))
        judge("the central lane stands before it again", (central.get("x"), central.get("width")), (302, 616))
        judge("the viewport is 616 wide again", back["window"]["viewport_width"], 616)
        call(window, "divider_structure_back", "'divider', panel='structure', pixels=240")
        call(window, "divider_properties_back", "'divider', panel='properties', pixels=320")
        base = snapshot(window, "base_again")
        judge("the two docks are back at 240 and 320",
              (dock_of(base, "structure").get("width"), dock_of(base, "properties").get("width")), (240, 320))

        print("== eight: the six panels, one round each")
        choose_view_row("viewport_off", "viewport")
        viewport_off = snapshot(window, "viewport_off")
        judge_switches(viewport_off, ("timeline", "structure", "properties"), "viewport off")
        judge("the timeline took the viewport's height", dock_of(viewport_off, "timeline").get("height"),
              central_of(viewport_off).get("height"))
        judge_docks_kept(viewport_off, "viewport off", ("timeline", "structure", "properties"))
        shot("the_viewport_is_closed")
        choose_view_row("viewport_on", "viewport")
        viewport_on = snapshot(window, "viewport_on")
        judge_switches(viewport_on, PANELS[:4], "viewport on")
        judge("the viewport and the timeline are 537 and 204 high again",
              (dock_of(viewport_on, "viewport").get("height"), dock_of(viewport_on, "timeline").get("height")),
              (537, 204))

        choose_view_row("timeline_off", "timeline")
        timeline_off = snapshot(window, "timeline_off")
        judge_switches(timeline_off, ("viewport", "structure", "properties"), "timeline off")
        judge("the viewport took the timeline's height", dock_of(timeline_off, "viewport").get("height"),
              central_of(timeline_off).get("height"))
        judge_docks_kept(timeline_off, "timeline off", ("viewport", "structure", "properties"))
        shot("the_timeline_is_closed")
        choose_view_row("timeline_on", "timeline")
        timeline_on = snapshot(window, "timeline_on")
        judge_switches(timeline_on, PANELS[:4], "timeline on")
        judge("the viewport and the timeline are 537 and 204 high again",
              (dock_of(timeline_on, "viewport").get("height"), dock_of(timeline_on, "timeline").get("height")),
              (537, 204))

        choose_view_row("console_on", "console")
        console_on = snapshot(window, "console_on")
        judge_switches(console_on, PANELS[:5], "console on")
        console = dock_of(console_on, "console")
        judge("the console dock stands at the bottom, the whole width",
              (console.get("x"), console.get("y"), console.get("width"), console.get("height")),
              (0, 574, 1280, 200))
        judge("the three lanes lost the console's height", central_of(console_on).get("height"), 544)
        judge("the viewport and the timeline are 391 and 148 high",
              (dock_of(console_on, "viewport").get("height"), dock_of(console_on, "timeline").get("height")),
              (391, 148))
        judge_docks_kept(console_on, "console on", ("viewport", "timeline", "structure", "properties"))
        shot("the_console_is_open")
        cross = find_item(window, "console_cross_probe", console, CROSSES["console"])
        judge_true("the door found the cross of the console dock", cross is not None)
        click(window, "console_cross", cross)
        console_off = snapshot(window, "console_off")
        judge_switches(console_off, PANELS[:4], "console off")
        judge("the three lanes are 746 high again", central_of(console_off).get("height"), 746)
        judge("the viewport and the timeline are 537 and 204 high again",
              (dock_of(console_off, "viewport").get("height"), dock_of(console_off, "timeline").get("height")),
              (537, 204))

        choose_help_row("help_on")
        help_on = snapshot(window, "help_on")
        judge_switches(help_on, PANELS[:4] + ("help",), "help on")
        judge("the three lanes lost the help page's height", central_of(help_on).get("height"), 584)
        judge("the viewport and the timeline are 420 and 159 high",
              (dock_of(help_on, "viewport").get("height"), dock_of(help_on, "timeline").get("height")),
              (420, 159))
        judge_docks_kept(help_on, "help on", ("viewport", "timeline", "structure", "properties"))
        shot("the_help_is_open")
        statusbar = help_on["roster"].get("mmdm_statusbar", {})
        help_top = statusbar.get("y", 774) - 160
        cross = find_item(window, "help_cross_probe",
                          {"x": 0, "y": help_top, "width": 1280, "height": 160}, CROSSES["help"])
        judge_true("the door found the cross of the help dock", cross is not None)
        click(window, "help_cross", cross)
        help_off = snapshot(window, "help_off")
        judge_switches(help_off, PANELS[:4], "help off")
        judge("the three lanes are 746 high again", central_of(help_off).get("height"), 746)

        choose_view_row("console_on_again", "console")
        choose_help_row("help_on_again")
        all_six = snapshot(window, "all_six")
        judge_switches(all_six, PANELS, "all six")
        judge_docks_kept(all_six, "all six", PANELS)
        squeezed = [panel for panel in PANELS
                    if dock_of(all_six, panel).get("width", 0) <= 0
                    or dock_of(all_six, panel).get("height", 0) <= 0]
        judge("none of the six panels is squeezed out", squeezed, [])
        judge("the six panels divide the window without squeezing one out",
              (central_of(all_six).get("height"), dock_of(all_six, "console").get("height"),
               dock_of(all_six, "viewport").get("width")), (382, 200, 716))
        shot("the_six_panels_are_open")
    finally:
        rc = window.close()
    with open(os.path.join(shots, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "calls": READING, "checks": CHECKS}, handle, indent=1,
                  ensure_ascii=False)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"]), json.dumps(one["want"])))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
