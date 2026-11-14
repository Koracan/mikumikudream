"""What the window's own accessibility tree says: the texts, the fields, the rects.

One dump is a flat list of elements in document order (uia_window.ps1 writes
it). Everything a check needs about the visible window is read out of that list
here, so no check has to know the shape of the tree.

A form row is a label element followed by its field element, in both builds:
one window puts a text input under the label and the other a spin box, and the
pairing is the same either way.
"""
KIND_COLUMN_HEADERS = ("Kind", "类型")
OBJECT_COLUMN_HEADERS = ("Object", "对象")
FIELD_TYPES = ("Edit", "Spinner", "CheckBox", "ComboBox")


def _in_column(element, header):
    if header is None:
        return False
    x, _, w, _ = header
    centre = element["x"] + element["w"] / 2.0
    return x <= centre <= x + w


def _dock(elements, names):
    for index, element in enumerate(elements):
        if element["type"] != "Pane" or element["name"] not in names:
            continue
        body = []
        for follower in elements[index + 1:]:
            if follower["depth"] <= element["depth"]:
                break
            body.append(follower)
        return element, body
    return None, []


def _splitter_panes(elements):
    panes = []
    for index, element in enumerate(elements):
        if element["cls"] != "QSplitter":
            continue
        for follower in elements[index + 1:]:
            if follower["depth"] <= element["depth"]:
                break
            if follower["depth"] == element["depth"] + 1:
                panes.append(follower)
        break
    return panes


def parse(elements):
    window = elements[0] if elements else {}
    panes = _splitter_panes(elements)
    viewport = min(panes, key=lambda pane: pane["y"]) if panes else None
    time_pane = max(panes, key=lambda pane: pane["y"]) if len(panes) > 1 else None

    dock, body = _dock(elements, ("属性", "Properties"))
    labels = []
    lines = []
    fields = []
    for index, element in enumerate(body):
        if element["type"] == "Text":
            text = element.get("name") or ""
            if text:
                labels.append(text)
                lines.append(text)
            follower = body[index + 1] if index + 1 < len(body) else None
            if follower is not None and follower["type"] in FIELD_TYPES:
                fields.append({"label": text, "value": follower.get("value") or "", "kind": follower["type"]})
        elif element["type"] in FIELD_TYPES:
            previous = body[index - 1] if index > 0 else None
            if previous is None or previous["type"] != "Text":
                fields.append({"label": element.get("name") or "", "value": element.get("value") or "",
                               "kind": element["type"]})
    properties_visible = bool(dock) and not dock.get("offscreen", False)

    headers = {}
    for element in elements:
        if element["type"] == "Header":
            headers[element["name"]] = (element["x"], element["y"], element["w"], element["h"])
    object_column = next((headers[name] for name in OBJECT_COLUMN_HEADERS if name in headers), None)
    kind_column = next((headers[name] for name in KIND_COLUMN_HEADERS if name in headers), None)

    rows = []
    current = None
    for element in elements:
        if element["type"] != "TreeItem":
            continue
        if kind_column is not None and _in_column(element, kind_column):
            if current is not None:
                current["kind"] = element["name"]
            continue
        current = {"object": element["name"], "kind": "", "x": element["x"]}
        rows.append(current)

    status = next((element["name"] for element in elements if element["type"] == "StatusBar"), "")
    time_texts = []
    if time_pane is not None:
        area = (time_pane["x"], time_pane["y"], time_pane["w"], time_pane["h"])
        for element in elements:
            if element["type"] == "Text" and _in_column(element, area) and \
                    area[1] <= element["y"] + element["h"] / 2.0 <= area[1] + area[3]:
                time_texts.append(element["name"])

    return {
        "title": window.get("name", ""),
        "window": {key: window.get(key) for key in ("x", "y", "w", "h")},
        "viewport": None if viewport is None else {key: viewport.get(key) for key in ("x", "y", "w", "h")},
        "time_view": None if time_pane is None else {key: time_pane.get(key) for key in ("x", "y", "w", "h")},
        "properties_visible": properties_visible,
        "properties_labels": labels,
        "properties_lines": lines,
        "properties_fields": fields,
        "structure_rows": rows,
        "structure_headers": list(headers),
        "status": status,
        "time_texts": time_texts,
    }


def field_named(parsed, words):
    for field in parsed.get("properties_fields") or []:
        label = (field.get("label") or "").lower()
        if any(word.lower() in label for word in words):
            return field
    return None
