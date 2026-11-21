"""Ticket 21's readings in one real window: three lines that are not news, and the cursor a text cell shows.

Every step is an operator call through the control port. The three file dialogs are answered from outside the
window without touching the keyboard or the pointer of the machine: a native Windows file dialog dismisses on
WM_CLOSE (the person cancelling), and takes a path posted as characters into its file-name edit (the person
picking one). No window is focused; nothing of the person's desktop moves.

Run it from the repository root, once per build:

    python .scratch/gui-next/readings/21/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/21 build
"""

import ctypes
import json
import os
import shutil
import sys
import threading
import time
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".scratch", "gui-next", "harness"))

from window import TheWindow, a_quoted  # noqa: E402

MODEL = os.path.join(REPO, "assets", "fixtures", "content-rich.pmx")
MOTION = os.path.join(REPO, "assets", "fixtures", "append-keys.vmd")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.EnumChildWindows.argtypes = [wintypes.HWND,
                                    ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM),
                                    wintypes.LPARAM]
user32.EnumChildWindows.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]

WM_CLOSE = 0x0010
WM_CHAR = 0x0102
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
CF_UNICODETEXT = 13

READING = []
CHECKS = []


def call(window, name, expression, timeout=120.0):
    answer = window.call(expression, timeout=timeout)
    READING.append({"call": name, "expression": expression, "answer": answer})
    return answer


def judge(what, got, want):
    ok = got == want
    CHECKS.append({"what": what, "got": got, "want": want, "ok": ok})
    print("  [%s] %s: %s" % ("OK" if ok else "FAIL", what, json.dumps(got, ensure_ascii=False)))


def window_info(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    text = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, text, 512)
    return pid.value, cls.value, text.value, bool(user32.IsWindowVisible(hwnd))


def top_windows(pid):
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def one(hwnd, _):
        if window_info(hwnd)[0] == pid:
            found.append(hwnd)
        return True

    user32.EnumWindows(proc(one), 0)
    return found


def child_windows(pid, parent):
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def one(hwnd, _):
        if window_info(hwnd)[0] == pid:
            found.append(hwnd)
        return True

    user32.EnumChildWindows(parent, proc(one), 0)
    return found


def the_dialog_of(pid):
    """The one native file dialog this window put up: a visible #32770 of its own process."""
    for hwnd in top_windows(pid):
        pid_of, cls, text, visible = window_info(hwnd)
        if cls == "#32770" and visible:
            return hwnd, text
    return None, ""


def wait_for_the_dialog(pid, seconds=20.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        hwnd, title = the_dialog_of(pid)
        if hwnd is not None:
            return hwnd, title
        time.sleep(0.05)
    return None, ""


def dismiss_the_dialog(hwnd):
    """The person cancelling: the dialog's own close, no key of the machine."""
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def pick_in_the_dialog(pid, hwnd, path):
    """The person picking: the path is posted as characters into the file-name edit, then Return is posted."""
    edits = [one for one in child_windows(pid, hwnd)
             if window_info(one)[1] == "Edit" and window_info(one)[3]]
    if not edits:
        return None
    edit = edits[0]
    for letter in path.replace("/", "\\"):
        user32.PostMessageW(edit, WM_CHAR, ord(letter), 0)
    time.sleep(0.3)
    user32.PostMessageW(edit, WM_KEYDOWN, 0x0D, 0)
    user32.PostMessageW(edit, WM_KEYUP, 0x0D, 0)
    return True


def run_a_dialog_row(window, row, answer_it):
    """Trigger one menu row in the background, answer its dialog from here, and hand back the row's answer."""
    box = {}

    def run():
        box["answer"] = window.call("'trigger_action', action=%r" % row, timeout=300)

    worker = threading.Thread(target=run)
    worker.daemon = True
    worker.start()
    hwnd, title = wait_for_the_dialog(window.proc.pid)
    if hwnd is None:
        worker.join(5)
        return {"title": "", "answered": None, "answer": box.get("answer")}
    answered = answer_it(window.proc.pid, hwnd)
    worker.join(120)
    return {"title": title, "answered": answered, "answer": box.get("answer")}


def open_the_clipboard(tries=40):
    for _ in range(tries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.05)
    return False


def put_the_clipboard(text):
    if not open_the_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        body = text.encode("utf-16-le") + b"\x00\x00"
        handle = kernel32.GlobalAlloc(0x0042, len(body))
        if not handle:
            return False
        pointer = kernel32.GlobalLock(handle)
        ctypes.memmove(pointer, body, len(body))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def read_the_clipboard():
    if not open_the_clipboard():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def hold_the_clipboard(seconds, started):
    if not open_the_clipboard():
        return
    try:
        started.set()
        time.sleep(seconds)
    finally:
        user32.CloseClipboard()


def pointer(window, name, at, phase):
    return call(window, name, "'window_pointer', at='%s', phase='%s'" % ("%g,%g" % at, phase))


def the_item(answer):
    return (answer.get("data") or {}).get("item")


def the_cursor(answer):
    return (answer.get("data") or {}).get("cursor")


def a_widget(answer, name):
    for row in answer.get("data", {}).get("roster", []):
        if row.get("name") == name:
            return row
    return {}


def a_cell(answer, component):
    for row in answer.get("data", {}).get("properties", {}).get("values", []):
        if row.get("component") == component:
            return row
    return {}


def find_an_item(window, wanted, ats):
    for at in ats:
        answer = pointer(window, wanted + "_probe", at, "move")
        if the_item(answer) == wanted:
            return at
    return None


def the_log_lines(data_root):
    path = os.path.join(data_root, "gui.log")
    if not os.path.isfile(path):
        return []
    with open(path, "rb") as handle:
        return handle.read().decode("utf-8", "replace").splitlines()


def lines_with(lines, needle):
    return [line for line in lines if needle in line]


def main(argv):
    exe = argv[0] if argv else os.path.join("build", "mmdm_gui.exe")
    out = argv[1] if len(argv) > 1 else HERE
    data_root = os.path.abspath(argv[2]) if len(argv) > 2 else os.path.abspath(os.path.dirname(os.path.abspath(exe)))
    os.makedirs(out, exist_ok=True)
    port_file = os.path.join(data_root, "config", "control-port.json")
    if os.path.isfile(port_file):
        os.remove(port_file)
    window = TheWindow(exe, platform="windows", data_root=data_root)
    results = {"exe": os.path.abspath(exe), "data_root": data_root, "dialogs": {}, "clipboard": {},
               "pointer": {}, "log": {}}
    try:
        print("== the window")
        call(window, "window", "'window'")
        call(window, "add_model", "'add_model', path=" + a_quoted(MODEL))
        call(window, "open_motion", "'open_motion', path=" + a_quoted(MOTION))
        call(window, "select_bone", "'select_bone', index=1")
        call(window, "set_frame", "'set_frame', frame=12")

        print("== one: each kind of dialog opened once, and cancelled")
        for row, kind in (("mmdm_action_import_pmx", "open-model"),
                          ("mmdm_action_import_vmd", "open-motion"),
                          ("mmdm_action_save_project", "save-project")):
            one = run_a_dialog_row(window, row, lambda pid, hwnd: dismiss_the_dialog(hwnd))
            answer = one.get("answer") or {}
            landed = (answer.get("data") or {}).get("landed")
            message = answer.get("message", "")
            results["dialogs"][kind] = one
            print("  %-12s dialog %r answered=%s ok=%s" % (kind, one["title"], one["answered"], answer.get("ok")))
            print("    landed=%r message=%r" % ((landed or "")[:160], message[:160]))
            judge("the %s dialog was put up" % kind, bool(one["title"]), True)
            judge("the %s row did not fail" % kind, bool(answer.get("ok")), True)

        print("== two: a pick through the same dialog still imports")
        one = run_a_dialog_row(window, "mmdm_action_import_pmx",
                               lambda pid, hwnd: pick_in_the_dialog(pid, hwnd, MODEL))
        answer = one.get("answer") or {}
        landed = (answer.get("data") or {}).get("landed") or ""
        results["dialogs"]["open-model picked"] = one
        print("  dialog %r landed=%r" % (one["title"], landed[:200]))
        judge("a picked model reached add_model", "adding model" in landed, True)
        state = call(window, "state_after_the_pick", "'state'")
        judge("the session holds the model that was picked", (state.get("data") or {}).get("has_model"), True)
        #   A model that lands stands the selection on itself, with no bone of it selected: the pose cells of the
        #   properties panel are back once a bone of the model that was just imported is selected.
        call(window, "select_bone_again", "'select_bone', index=1")
        call(window, "set_frame_again", "'set_frame', frame=12")

        print("== three: the clipboard, put there by another process and read back")
        judge("another process put text on the clipboard", put_the_clipboard("0.375"), True)
        call(window, "refresh_before_the_cell", "'refresh_widgets'")
        widgets = call(window, "widgets", "'widgets'")
        body = a_widget(widgets, "mmdm_properties_body")
        if not body:
            raise SystemExit("the properties panel is not in the roster")
        print("  the properties body stands at %s,%s and is %sx%s"
              % (body["x"], body["y"], body["width"], body["height"]))
        column = body["x"] + body["width"] // 2
        inside = find_an_item(window, "mmdm_prop_px_number",
                              [(column, y) for y in range(body["y"] + 2, body["y"] + body["height"] - 2, 4)])
        if inside is None:
            raise SystemExit("the door never landed on the position X cell")
        print("  the position X cell is under %g,%g" % inside)

        def focus_the_cell(name):
            """A publish recreates the cell, so the keyboard is put back before every paste of this chapter."""
            pointer(window, name + "_press", inside, "press")
            pointer(window, name + "_release", inside, "release")
            return call(window, name + "_window", "'window'").get("data", {}).get("focus") == "mmdm_prop_px"

        focus_the_cell("click")
        call(window, "paste_from_outside", "'window_key', key='v', ctrl='on'")
        judge("the cell took the text another process copied", a_cell(call(window, "widgets_pasted", "'widgets'"),
                                                                      "px").get("text"), "0.375")

        print("== four: the app's own copy, read back by another process")
        #   The text on the clipboard is somebody else's before the copy, so reading the app's text back says the
        #   copy really replaced it: the two strings are not the same one.
        put_the_clipboard("9.876")
        judge("the cell still holds the keyboard before the copy", focus_the_cell("click_before_copy"), True)
        call(window, "select_all", "'window_key', key='a', ctrl='on'")
        call(window, "copy", "'window_key', key='c', ctrl='on'")
        copied = read_the_clipboard()
        print("  the clipboard another process reads now: %r" % copied)
        judge("the app's Ctrl+C reached the clipboard", copied, "0.375")

        print("== five: the clipboard held by another process while the app pastes")
        #   The hold spans the whole paste, so all three of Qt's attempts find the clipboard locked: the two retry
        #   lines are the noise the table drops, and the third attempt's line is a real failure (nothing was pasted)
        #   and is still printed. The paste after the hold is the one that must land.
        judge("another process put its own text on the clipboard again", put_the_clipboard("0.5"), True)
        judge("the cell holds the keyboard before the held paste", focus_the_cell("click_held"), True)
        call(window, "select_all_again", "'window_key', key='a', ctrl='on'")
        call(window, "clear_the_cell", "'window_key', key='backspace'")
        started = threading.Event()
        holder = threading.Thread(target=hold_the_clipboard, args=(0.4, started))
        holder.start()
        started.wait(5)
        call(window, "paste_while_held", "'window_key', key='v', ctrl='on'")
        holder.join(5)
        time.sleep(0.3)
        held_text = a_cell(call(window, "widgets_after_the_hold", "'widgets'"), "px").get("text")
        print("  the cell after the paste under the held clipboard: %r" % held_text)
        focus_the_cell("click_after_hold")
        call(window, "select_all_after_hold", "'window_key', key='a', ctrl='on'")
        call(window, "clear_after_hold", "'window_key', key='backspace'")
        call(window, "paste_after_the_hold", "'window_key', key='v', ctrl='on'")
        judge("a paste after the hold works",
              a_cell(call(window, "widgets_after_the_second_paste", "'widgets'"), "px").get("text"), "0.5")

        print("== six: the cursor a text cell shows, unfocused and focused")
        #   The keyboard has been in that cell since the paste above; a press on the panel's blank space is the one
        #   gesture that takes it out, and only then is the cell the number-to-drag it is when it does not hold it.
        blank = (body["x"] + body["width"] // 2, body["y"] + body["height"] - 12)
        pointer(window, "blank_press", blank, "press")
        pointer(window, "blank_release", blank, "release")
        unfocused = pointer(window, "move_unfocused", inside, "move")
        print("  item=%r cursor=%r" % (the_item(unfocused), the_cursor(unfocused)))
        judge("the unfocused cell is a number to drag", the_cursor(unfocused), "SizeHorCursor")
        judge("the unfocused cell answered with its drag layer", the_item(unfocused), "mmdm_prop_px_number")
        call(window, "shot_unfocused", "'screenshot', path=" + a_quoted(
            os.path.join(out, "the_text_cell_unfocused.png")))
        pointer(window, "focus_press", inside, "press")
        pointer(window, "focus_release", inside, "release")
        focused = pointer(window, "move_focused", inside, "move")
        print("  item=%r cursor=%r" % (the_item(focused), the_cursor(focused)))
        judge("the focused cell takes the I beam", the_cursor(focused), "IBeamCursor")
        call(window, "shot_focused", "'screenshot', path=" + a_quoted(
            os.path.join(out, "the_text_cell_focused.png")))
        results["pointer"] = {"unfocused": unfocused, "focused": focused}
        results["clipboard"] = {"copied_by_another_process": "0.375", "read_back": copied}
    finally:
        rc = window.close()
    lines = the_log_lines(data_root)
    results["log"] = {
        "lines": len(lines),
        "cannot_set": lines_with(lines, "Cannot set"),
        "retrying": lines_with(lines, "Retrying to obtain clipboard"),
        "unable": lines_with(lines, "Unable to obtain clipboard"),
        "fail": [line for line in lines if line.startswith("[FAIL]")],
        "cancel_sentences": [line for line in lines if "the person cancelled" in line],
        "dialog_warnings": [line for line in lines if "QML FileDialog" in line],
    }
    print("== the log, %d lines" % len(lines))
    for key in ("cannot_set", "retrying", "unable", "fail", "cancel_sentences", "dialog_warnings"):
        print("  %-18s %d" % (key, len(results["log"][key])))
        for line in results["log"][key][:4]:
            print("    %s" % line[:220])
    judge("no dialog complained about an empty selected file", results["log"]["cannot_set"], [])
    judge("no line says Qt retried the clipboard", results["log"]["retrying"], [])
    judge("no line is a failure", results["log"]["fail"], [])
    judge("the cancel sentence is in the log", len(results["log"]["cancel_sentences"]) >= 3, True)
    with open(os.path.join(out, "the_readings.json"), "w", encoding="utf-8") as handle:
        json.dump({"window_exit_code": rc, "results": results, "calls": READING, "checks": CHECKS}, handle,
                  indent=1, ensure_ascii=False)
    log_copy = os.path.join(out, "gui.log")
    if os.path.isfile(os.path.join(data_root, "gui.log")):
        shutil.copyfile(os.path.join(data_root, "gui.log"), log_copy)
    failed = [one for one in CHECKS if not one["ok"]]
    print("%d checks, %d failed" % (len(CHECKS), len(failed)))
    for one in failed:
        print("  FAIL: %s (got %s, wanted %s)" % (one["what"], json.dumps(one["got"], ensure_ascii=False),
                                                  json.dumps(one["want"], ensure_ascii=False)))
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if not failed and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
