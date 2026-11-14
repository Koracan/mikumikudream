"""One step of the window reproduction, run inside the product's own session.

The driver writes a wrapper that sets STEP / MIKU / LAMB / SHOT and the four
pointer cells, then execs this file in the product's Python (the window's
session, through the control port). One step answers one JSON object on
stdout.

The pointer is driven through the product's own navigation entry, never by
moving the desktop pointer: the machine is shared, so a scripted gesture is the
only stable one.
"""
import json

import mmdm

READINGS = (
    "state",
    "window",
    "row_model",
    "structure_view",
    "properties",
    "time_view",
    "time_display",
    "viewport_ledger",
    "timeline",
    "handles",
    "playback",
    "panel_switches",
    "display_switches",
    "widgets",
)

CX = POINTER_X
CY = POINTER_Y
DX = POINTER_DX
DY = POINTER_DY
REACH = 3

ACTIONS = {
    "open": [],
    "camera_row": [("structure_row", {"row": "camera:0"})],
    "model": [("add_model", {"path": None}), ("pixel_of", {"bone": 0})],
    "motion": [("open_motion", {"path": None})],
    "play": [("play_pause", {})],
    "pause": [("play_pause", {})],
    "press": [("view_mouse", {"phase": "press", "button": "middle", "x": CX, "y": CY})],
    "drag": [("view_mouse", {"phase": "move", "button": "middle",
                             "x": CX + DX * reach / REACH, "y": CY + DY * reach / REACH})
             for reach in range(1, REACH + 1)] +
            [("view_mouse", {"phase": "release", "button": "middle",
                             "x": CX + DX, "y": CY + DY})],
    "menu_row": [("trigger_action", {"action": "mmdm_action_view_grid"})],
    "observe": [],
}


def _answer(name, **params):
    try:
        got = mmdm.invoke_operator(name, **params)
    except Exception as exc:
        return {"error": type(exc).__name__, "message": str(exc)[:600]}
    return {"ok": bool(got.get("ok")), "data": got.get("data"), "log": (got.get("log") or [])[:1]}


def _trim(name, answer):
    data = answer.get("data")
    if name == "row_model" and isinstance(data, dict):
        rows = data.pop("rows", []) or []
        data["rows"] = [
            {
                "identity": row.get("identity"),
                "kind": row.get("kind"),
                "kind_text": row.get("kind_text"),
                "name": row.get("name"),
                "level": row.get("level"),
                "keys": len(row.get("key_frames") or []),
            }
            for row in rows
        ]
    return answer


def _collect():
    return {name: _trim(name, _answer(name)) for name in READINGS}


def _run():
    if STEP == "wait":
        ledger = _answer("viewport_ledger").get("data") or {}
        state = _answer("state").get("data") or {}
        playback = _answer("playback").get("data") or {}
        return {
            "step": STEP,
            "frame": state.get("frame"),
            "beats": ledger.get("beats"),
            "handed": ledger.get("handovers", ledger.get("uploads")),
            "playing": playback.get("playing", state.get("playing")),
        }

    done = []
    for name, given in ACTIONS[STEP]:
        params = dict(given)
        if name in ("add_model", "open_motion") and params.get("path", "") is None:
            params["path"] = MIKU if name == "add_model" else LAMB
        done.append({"operator": name, "params": params, "answer": _trim(name, _answer(name, **params))})
    return {
        "step": STEP,
        "actions": done,
        "refreshed": _answer("refresh_widgets"),
        "readings": _collect(),
        "screenshot": _answer("screenshot", path=SHOT),
    }


print(json.dumps(_run(), ensure_ascii=False))
