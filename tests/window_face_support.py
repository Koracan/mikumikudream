#!/usr/bin/env python3
"""The window's Qt face, answering the shapes the window's own calls answered.

Two halves live here. The host half hands a prelude that puts this file on the window process's
sys.path, so a prelude can import it without pip. The window half answers each retired name with the
same keys the call answered, read off the main window and its five panels: what the face has is the
same fact the call read, and what it does not have is named in the module that used to judge it.
"""
import json
import os
import sys

#: This file's own directory: the one path a prelude has to add, because the windows process starts
#: with the tree root as its cwd and tests/ is not on its sys.path.
TESTS = os.path.dirname(os.path.abspath(__file__))

#: The item the picture is drawn on, and the panel cells the properties panel hangs its fields on.
VIEWPORT_ITEM = "mmdm_viewport"
FIELD_PREFIX = "mmdm_prop_"
CURVE_CELLS = ("curve_x1", "curve_y1", "curve_x2", "curve_y2")
MENU_ITEMS = ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")
MENU_KEYS = ("menu.file", "menu.edit", "menu.view", "menu.help")
DOCKS = {"mmdm_dock_structure": "structureVisible", "mmdm_dock_properties": "propertiesVisible",
         "mmdm_dock_console": "consoleVisible", "mmdm_dock_help": "helpVisible"}


def prelude():
    return ("import sys\n"
            "sys.path.insert(0, %r)\n"
            "import window_face_support as face\n" % TESTS)


class Refused(Exception):
    """The window said no, with its own sentence."""


def window():
    import mmdm
    found = mmdm.window.window()
    if found is None or found == "no window":
        raise Refused("this run has no window; nothing was read")
    return found


def scene():
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow
    for one in QGuiApplication.topLevelWindows():
        if isinstance(one, QQuickWindow):
            return one
    raise Refused("this run has no window on a display; nothing was read")


def _walk(one):
    #   The scene's own item tree, not the objects' QObject parents: a delegate a repeater or a layout built is an item
    #   under its parent item, which is where a press lands.
    yield one
    for child in one.childItems():
        yield from _walk(child)


def _items():
    root = scene().contentItem()
    if root is None:
        raise Refused("this window has not built its scene yet; nothing was read")
    return _walk(root)


def item(name):
    from PySide6.QtCore import QObject
    found = scene().findChild(QObject, name)
    if found is not None:
        return found
    for one in _items():
        if one.objectName() == name:
            return one
    raise Refused("this scene carries no item named '%s'; nothing was read" % name)


def _box(one):
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem
    out = {"x": 0, "y": 0, "width": 0, "height": 0, "visible": False}
    if isinstance(one, QQuickItem):
        corner = one.mapToScene(QPointF(0.0, 0.0))
        out.update({"x": int(corner.x()), "y": int(corner.y()), "width": int(one.width()),
                    "height": int(one.height()), "visible": bool(one.isVisible())})
    else:
        out.update({"width": int(one.property("width") or 0), "height": int(one.property("height") or 0),
                    "visible": bool(one.property("visible"))})
    return out


def box(name):
    return _box(item(name))


def box_or_nothing(name):
    from PySide6.QtCore import QObject
    found = scene().findChild(QObject, name)
    if found is not None:
        return _box(found)
    for one in _items():
        if one.objectName() == name:
            return _box(one)
    return {"x": 0, "y": 0, "width": 0, "height": 0, "visible": False}


def named_boxes(prefix):
    from PySide6.QtCore import QObject
    found = {}
    for one in list(scene().findChildren(QObject)) + list(_items()):
        found.setdefault(id(one), one)
    out = []
    for one in found.values():
        name = one.objectName()
        if name.startswith(prefix):
            out.append(dict(_box(one), component=name[len(prefix):]))
    return out


def _polish(one):
    #   The scene works a column's height out when it polishes the tree, and a refresh alone leaves rows that just
    #   changed standing at their old height.
    for child in one.childItems():
        _polish(child)
    one.polish()
    one.ensurePolished()
    above = one.parentItem()
    while above is not None:
        above.polish()
        above.ensurePolished()
        above = above.parentItem()


def properties_scroll():
    """The panel's body, the bar that scrolls it and the cells it hangs its fields on."""
    from PySide6.QtCore import QObject
    body = item("mmdm_properties_body")
    _polish(body)
    bar = dict(box_or_nothing("mmdm_properties_scrollbar"), size=0.0, position=0.0)
    found = scene().findChild(QObject, "mmdm_properties_scrollbar")
    if found is not None:
        bar["size"] = float(found.property("size") or 0.0)
        bar["position"] = float(found.property("position") or 0.0)
    out = dict(_box(body), content_y=0, content_height=0, bar=bar, cells=named_boxes(FIELD_PREFIX))
    content = body.property("contentItem")
    if content is not None:
        out["content_y"] = int(round(content.property("contentY") or 0.0))
        out["content_height"] = int(round(content.property("contentHeight") or 0.0))
    return out


def _role_numbers():
    model = window().property("rowsModel")
    return dict((bytes(key).decode(), number) for number, key in model.roleNames().items())


def _cells(model, role_names):
    roles = _role_numbers()
    out = []
    for row in range(model.rowCount()):
        index = model.index(row, 0)
        out.append(dict((name, index.data(roles[name])) for name in role_names))
    return out


def rows(role_names=("identity", "name", "keyFrames", "selectedKeyFrames", "main", "mainKeyFrame",
                     "marked", "aggregate")):
    return _cells(window().property("rowsModel"), role_names)


def selected_keys():
    out = []
    for one in rows(("identity", "selectedKeyFrames")):
        for frame in one["selectedKeyFrames"] or []:
            out.append({"row": one["identity"], "frame": int(frame)})
    return out


def main_key():
    for one in rows(("identity", "mainKeyFrame")):
        if int(one["mainKeyFrame"]) >= 0:
            return {"row": one["identity"], "frame": int(one["mainKeyFrame"])}
    return {"row": "", "frame": -1}


def drawn_rows():
    model = window().property("timeView").property("rowsModel")
    return [one["identity"] for one in _cells(model, ("identity",))]


def _json(text):
    return json.loads(text)


def _flag(text, key):
    return bool(_json(text)[key])


def keymap():
    return _json(window().keymapJson())


def structure_view():
    return _json(window().property("structureView").liveReadingJson())


def time_gesture():
    return _json(window().property("timeView").gestureJson())


def properties():
    return _json(window().property("propertiesPanel").liveFieldsJson())


def console():
    panel = window().property("consolePanel")
    return {"output": panel.property("outputText"), "lines": int(panel.property("lineCount"))}


def viewport_ledger():
    return _json(item(VIEWPORT_ITEM).ledgerJson())


def screenshot(path):
    if not path:
        raise Refused("the path is empty; nothing was written")
    shot = scene().grabWindow()
    if shot is None or shot.isNull() or not shot.save(path, "PNG"):
        raise Refused("'%s' cannot be written as a PNG; nothing was written" % path)
    root = os.path.dirname(TESTS)
    if root not in sys.path:
        sys.path.insert(0, root)
    from tools.common import hashing
    return {"width": int(shot.width()), "height": int(shot.height()),
            "outputs": [{"role": "window_screenshot", "path": path, "bytes": os.path.getsize(path),
                         "sha256": hashing.sha256_file(path)}]}


def window_data():
    from PySide6.QtGui import QGuiApplication
    import mmdm
    main = window()
    shown = scene()
    canvas = mmdm.window.viewport_canvas()
    wilting = QGuiApplication.platformName()
    return {"name": shown.objectName(),
            "title": main.property("title"),
            "visible": bool(shown.isVisible()),
            "width": int(shown.width()),
            "height": int(shown.height()),
            "focus": main.focusName(),
            "has_window": wilting != "offscreen",
            "platform": wilting,
            "backend": main.graphicsApiName(),
            "viewport_width": int(canvas[0]),
            "viewport_height": int(canvas[1]),
            "time_view_height": int(main.panePixels("timeline"))}


def menu_titles():
    return [str(item(name).property("title")) for name in MENU_ITEMS]


def languages():
    return list(window().languages())


def set_language(language):
    problem = window().setLanguage(language)
    if problem:
        raise Refused(str(problem))
    refresh()
    return {"menus": ",".join(menu_titles())}


def help_page(page):
    problem = window().showHelpPage(page)
    if problem:
        raise Refused(str(problem))
    refresh()
    payload = str(window().property("helpText"))
    return {"help": page, "bytes": len(payload.encode("utf-8")), "payload": payload}


def window_focus(widget):
    problem = window().focusWidget(widget)
    if problem:
        raise Refused(str(problem))
    return {"focus": window().focusName()}


def divider(panel, pixels):
    main = window()
    extent = dict(main.paneExtent(panel))
    before = int(main.panePixels(panel))
    problem = main.putPaneAt(panel, int(pixels))
    if problem:
        raise Refused(str(problem))
    return {"panel": panel, "before": before, "after": int(main.panePixels(panel)),
            "minimum": int(extent.get("minimum", 0)), "maximum": int(extent.get("maximum", 0))}


def structure_display(object, kind, keys):
    view = window().property("structureView")
    for which, width in ((0, int(object)), (1, int(kind)), (2, int(keys))):
        if width < 0:
            raise Refused("a column cannot be narrower than nothing: %d" % width)
        view.set_column_width(which, width)
    return {"object": int(view.property("objectWidth")), "kind": int(view.property("kindWidth")),
            "keys": int(view.property("keysWidth"))}


def structure_key(key):
    if key != "delete":
        raise Refused("'%s' is not a key this view judges (the one is delete); nothing was done" % key)
    window().property("structureView").delete_pressed()
    return {"key": key, "landed": "", "status": str(window().property("statusText"))}


def structure_menu(row, item=None):
    view = window().property("structureView")
    opened = bool(view.open_row_menu(row))
    entries = _menu_items(view)
    out = {"row": row, "opened": opened, "items": entries, "chosen": -1, "landed": ""}
    if item is None:
        return out
    if int(item) < 0:
        raise Refused("%d is not a position of a menu item (the first one is 0); nothing was done" % int(item))
    landed = str(view.choose_menu_item(int(item)))
    if landed:
        out["chosen"] = int(item)
        out["landed"] = landed
    return out


def _menu_items(view):
    model = view.property("rowMenu")
    roles = dict((bytes(key).decode(), number) for number, key in model.roleNames().items())
    out = []
    for row in range(model.rowCount()):
        index = model.index(row, 0)
        out.append({"name": index.data(roles["name"]), "label": index.data(roles["label"]),
                    "enabled": bool(index.data(roles["enabled"])),
                    "checkable": bool(index.data(roles["checkable"])),
                    "checked": bool(index.data(roles["checked"]))})
    return out


def refresh():
    import mmdm
    told = dict(mmdm.window.refresh_widgets())
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.processEvents()
    return told


def roster():
    out = []
    for name in list(window().widgetNames()):
        try:
            found = item(name)
        except Refused:
            if name not in DOCKS:
                continue
            out.append(dict(box_or_nothing(name), name=name, visible=bool(window().property(DOCKS[name])),
                            **{"class": ""}))
            continue
        out.append(dict(_box(found), name=name, **{"class": found.metaObject().className()}))
    return out


def curve():
    section = window().property("curveSection")
    def prop(name):
        return section.property(name)
    page = box("mmdm_curve_page")
    plot = box("mmdm_curve_plot")
    first = prop("point1")
    second = prop("point2")
    cursor = prop("cursorPoint")
    def placed(point):
        return {"x": point.x() + plot["x"], "y": point.y() + plot["y"]}
    return {"visible": bool(prop("visible")),
            "editable": bool(prop("editable")),
            "plot_shown": bool(prop("plotShown")),
            "subject": prop("subject"),
            "heading": prop("heading"),
            "key_frame": int(prop("keyFrame")),
            "previous_key_frame": int(prop("previousKeyFrame")),
            "selected_keys": int(prop("selectedKeys")),
            "records": int(prop("records")),
            "channels": int(prop("channels")),
            "channel_list": [dict(one) for one in prop("channelList")],
            "active": prop("active"),
            "linear": bool(prop("linear")),
            "x1": int(prop("x1")), "y1": int(prop("y1")), "x2": int(prop("x2")), "y2": int(prop("y2")),
            "title": prop("title"),
            "state_line": prop("stateLine"),
            "problem": prop("note"),
            "reading": prop("reading"),
            "all": bool(prop("all")),
            "paste": bool(prop("pasteEnabled")),
            "point1": placed(first),
            "point2": placed(second),
            "cursor": dict(placed(cursor), shown=bool(prop("cursorShown"))),
            "hit_radius": float(prop("hitRadius")),
            "page": page,
            "plot": plot,
            "switch": box("mmdm_curve_all"),
            "linear_button": box("mmdm_curve_linear"),
            "copy_button": box("mmdm_curve_copy"),
            "paste_button": box("mmdm_curve_paste"),
            "cells": [dict(one, text=str(item(FIELD_PREFIX + one["component"]).property("text")))
                      for one in named_boxes(FIELD_PREFIX) if one["component"] in CURVE_CELLS],
            "curves": [dict(one, **box_or_nothing("mmdm_curve_channel_" + one["name"]))
                       for one in (dict(entry) for entry in prop("channelList"))]}


def curve_section():
    section = window().property("curveSection")
    if section is None:
        raise Refused("this window has no curve section; nothing was read")
    return section


def properties_panel():
    panel = window().property("propertiesPanel")
    if panel is None:
        raise Refused("this window has no properties panel; nothing was read")
    return panel


def curve_channels():
    """Every channel's four numbers, read by standing the section on each and back on the one it showed."""
    section = curve_section()
    held = str(section.property("active"))
    out = []
    for entry in section.property("channelList") or []:
        name = str(dict(entry)["name"])
        section.choose_channel(name)
        out.append({"name": name, "linear": bool(section.property("linear")),
                    "x1": int(section.property("x1")), "y1": int(section.property("y1")),
                    "x2": int(section.property("x2")), "y2": int(section.property("y2"))})
    section.choose_channel(held)
    return out


def time_view():
    refresh()
    view = window().property("timeView")
    held = selected_keys()
    return {"zoom": int(view.property("zoom")),
            "scroll": int(view.property("scrollFrame")),
            "scroll_row": int(view.property("scrollRow")),
            "filter": str(view.property("filterName")),
            "rows": len(drawn_rows()),
            "start": int(view.property("startFrame")),
            "end": int(view.property("endFrame")),
            "frame": int(view.property("frame")),
            "playing": bool(view.property("playing")),
            "line_x": int(view.property("lineX")),
            "band_active": bool(view.property("bandActive")),
            "band_x": int(view.property("bandRect").x()),
            "band_y": int(view.property("bandRect").y()),
            "band_width": int(view.property("bandRect").width()),
            "band_height": int(view.property("bandRect").height()),
            "drawn": drawn_rows(),
            "selected_key_present": bool(held),
            "selected_key_row": main_key()["row"],
            "selected_key_frame": main_key()["frame"],
            "selected_keys": held,
            "selected_keys_shown": held}


def widgets():
    refresh()
    main = window()
    key = main_key()
    view = time_view()
    return {"main_key_row": key["row"],
            "main_key_frame": key["frame"],
            "properties": properties(),
            "properties_scroll": properties_scroll(),
            "time_view": {"frame": view["frame"], "start_frame": view["start"], "end_frame": view["end"],
                          "rows": view["rows"], "filter": view["filter"], "zoom": view["zoom"],
                          "scroll_frame": view["scroll"], "scroll_row": view["scroll_row"],
                          "line_x": view["line_x"]},
            "console": console(),
            "curve": curve(),
            "roster": roster()}


def capability_table():
    return {"widgets": [{"name": name, "present": True} for name in window().widgetNames()],
            "languages": languages()}


def operator_names(exe):
    """The names this build registers, as the binary itself prints them."""
    import subprocess
    answer = subprocess.run([exe, "--api-json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    table = json.loads(answer.stdout)
    return [one["name"] for one in table.get("operators") or []]


SHAPES = {
    "capability_table": capability_table,
    "console": console,
    "divider": divider,
    "help_about": lambda: help_page("about"),
    "help_usage": lambda: help_page("usage"),
    "keymap": keymap,
    "properties": properties,
    "set_language": set_language,
    "screenshot": screenshot,
    "structure_display": structure_display,
    "structure_key": structure_key,
    "structure_menu": structure_menu,
    "structure_view": structure_view,
    "time_gesture": time_gesture,
    "time_view": time_view,
    "viewport_ledger": viewport_ledger,
    "widgets": widgets,
    "window": window_data,
    "window_focus": window_focus,
}


def data(name, **params):
    """The data one retired call answered, read off the window's own face."""
    shape = SHAPES.get(name)
    if shape is None:
        raise KeyError("window_face_support has no shape for %r" % (name,))
    return shape(**params)


def reading(name, **params):
    try:
        return {"ok": True, "data": data(name, **params), "error": "", "refused": False}
    except Refused as exc:
        return {"ok": False, "data": None, "error": str(exc), "refused": True}
