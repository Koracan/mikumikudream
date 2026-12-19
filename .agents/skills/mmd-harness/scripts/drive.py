#!/usr/bin/env python3
"""Drive one armed MMD case end to end with Win32 window messages."""
import argparse
import ctypes
import ctypes.wintypes as w
import json
import os
import subprocess
import sys
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

MMD_CLASS = "Polygon Movie Maker"
DIALOG_CLASS = "#32770"
RECORD_CLASS = "RecWindow"

MENU_OPEN_PROJECT = 205
MENU_IMPORT_MOTION = 209
MENU_EXPORT_AVI = 223
MENU_PHYSICS_ALWAYS_ON = 265
MENU_PHYSICS_OFF = 272
MENU_PHYSICS_RESET_BODIES = 268
CTRL_MODEL_LOAD = 435
FRAME_EDIT = 554
FRAME_GO = 553
AVI_START = 609
AVI_END = 610
AVI_FPS = 611

WM_NULL = 0x0000
WM_COMMAND = 0x0111
WM_CLOSE = 0x0010
WM_CHAR = 0x0102
WM_CLEAR = 0x0303
BM_CLICK = 0x00F5
BN_CLICKED = 0
EM_SETSEL = 0x00B1
WM_GETTEXTLENGTH = 0x000E
GW_CHILD = 5
GW_HWNDNEXT = 2

MFS_CHECKED = 0x00000008
MIIM_STATE = 0x00000001
MIIM_ID = 0x00000002

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)
LRESULT = ctypes.c_ssize_t


class MENUITEMINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("fMask", w.UINT), ("fType", w.UINT),
                ("fState", w.UINT), ("wID", w.UINT), ("hSubMenu", w.HMENU),
                ("hbmpChecked", w.HBITMAP), ("hbmpUnchecked", w.HBITMAP),
                ("dwItemData", ctypes.c_void_p), ("dwTypeData", ctypes.c_wchar_p),
                ("cch", w.UINT), ("hbmpItem", w.HBITMAP)]


u32.EnumWindows.argtypes = [WNDPROC, w.LPARAM]
u32.EnumChildWindows.argtypes = [w.HWND, WNDPROC, w.LPARAM]
u32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u32.GetWindowTextLengthW.argtypes = [w.HWND]
u32.GetWindowTextLengthW.restype = ctypes.c_int
u32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u32.GetWindowThreadProcessId.restype = w.DWORD
u32.IsWindowVisible.argtypes = [w.HWND]
u32.IsWindow.argtypes = [w.HWND]
u32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
u32.GetWindow.argtypes = [w.HWND, ctypes.c_uint]
u32.GetWindow.restype = w.HWND
u32.GetParent.argtypes = [w.HWND]
u32.GetParent.restype = w.HWND
u32.GetDlgCtrlID.argtypes = [w.HWND]
u32.GetDlgCtrlID.restype = ctypes.c_int
u32.PostMessageW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
u32.PostMessageW.restype = w.BOOL
u32.SendMessageTimeoutW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
                                    ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
u32.SendMessageTimeoutW.restype = LRESULT
u32.GetMenu.argtypes = [w.HWND]
u32.GetMenu.restype = w.HMENU
u32.GetSubMenu.argtypes = [w.HMENU, ctypes.c_int]
u32.GetSubMenu.restype = w.HMENU
u32.GetMenuItemCount.argtypes = [w.HMENU]
u32.GetMenuItemCount.restype = ctypes.c_int
u32.GetMenuItemInfoW.argtypes = [w.HMENU, ctypes.c_uint, w.BOOL, ctypes.POINTER(MENUITEMINFO)]
u32.GetMenuItemInfoW.restype = w.BOOL


class DriveError(RuntimeError):
    pass


def log(message):
    print("[drive] %s" % message, flush=True)


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def text(hwnd):
    n = int(u32.GetWindowTextLengthW(hwnd))
    buf = ctypes.create_unicode_buffer(n + 2)
    u32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def pid_of(hwnd):
    pid = w.DWORD()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def visible(hwnd):
    return bool(u32.IsWindowVisible(hwnd))


def ctrl_id(hwnd):
    return int(u32.GetDlgCtrlID(hwnd))


def top_windows(cls=None, pid=None, visible_only=True):
    out = []

    def cb(hwnd, _lparam):
        if visible_only and not visible(hwnd):
            return True
        if cls is not None and class_name(hwnd) != cls:
            return True
        if pid is not None and pid_of(hwnd) != pid:
            return True
        out.append(hwnd)
        return True

    u32.EnumWindows(WNDPROC(cb), 0)
    return out


def descendants(hwnd):
    out = []

    def cb(child, _lparam):
        out.append(child)
        return True

    u32.EnumChildWindows(hwnd, WNDPROC(cb), 0)
    return out


def post(hwnd, msg, wp=0, lp=0):
    return bool(u32.PostMessageW(hwnd, msg, wp, lp))


def send_timeout(hwnd, msg, wp=0, lp=0, timeout_ms=4000):
    result = ctypes.c_size_t(0)
    ok = u32.SendMessageTimeoutW(hwnd, msg, wp, lp, 0x0002, timeout_ms, ctypes.byref(result))
    return bool(ok), int(result.value)


def responsive(hwnd, timeout_ms=2000):
    try:
        ok, _result = send_timeout(hwnd, WM_NULL, 0, 0, timeout_ms)
        return ok
    except Exception:
        return False


def wait_until(predicate, timeout, interval=0.2):
    deadline = time.time() + timeout
    while True:
        value = predicate()
        if value:
            return value
        if time.time() >= deadline:
            return None
        time.sleep(interval)


def text_length(hwnd):
    ok, value = send_timeout(hwnd, WM_GETTEXTLENGTH, 0, 0, 2000)
    return value if ok else None


def fill_edit(hwnd, value):
    value = str(value)
    send_timeout(hwnd, EM_SETSEL, 0, -1, 2000)
    send_timeout(hwnd, WM_CLEAR, 0, 0, 2000)
    for ch in value:
        ok, _ = send_timeout(hwnd, WM_CHAR, ord(ch), 1, 2000)
        if not ok:
            raise DriveError("could not type into control %s" % hwnd)
    return text_length(hwnd)


def by_id(root, cid, visible_only=False):
    for child in descendants(root):
        if ctrl_id(child) == cid and (not visible_only or visible(child)):
            return child
    return None


def dialog_body(dialog):
    parts = []
    for child in descendants(dialog):
        if visible(child) and class_name(child) in ("Static", "Button"):
            value = text(child)
            if value:
                parts.append(value)
    return "\n".join(parts)


def visible_dialogs(pid, title_contains=None):
    out = []
    for hwnd in top_windows(cls=DIALOG_CLASS, pid=pid, visible_only=True):
        if title_contains is not None and title_contains not in text(hwnd):
            continue
        out.append(hwnd)
    return out


def click_dialog_button(dialog, prefer_ids=(1,)):
    buttons = [k for k in descendants(dialog) if class_name(k) == "Button" and visible(k)]
    if buttons:
        buttons.sort(key=lambda b: (ctrl_id(b) not in prefer_ids, ctrl_id(b)))
        button = buttons[0]
        post(dialog, WM_COMMAND, ctrl_id(button) | (BN_CLICKED << 16), int(button))
        time.sleep(0.15)
        if u32.IsWindow(dialog) and visible(dialog):
            post(button, BM_CLICK, 0, 0)
        return ctrl_id(button)
    post(dialog, WM_COMMAND, prefer_ids[0], 0)
    return None


def dismiss_dialog(dialog):
    cid = click_dialog_button(dialog)
    if not wait_until(lambda: not (u32.IsWindow(dialog) and visible(dialog)), 4.0, 0.15):
        raise DriveError("dialog %r did not close after clicking button %r (body: %r)"
                         % (text(dialog), cid, dialog_body(dialog)[:200]))


def dismiss_messagebox(pid, timeout=3.0, exclude_titles=()):
    deadline = time.time() + timeout
    while time.time() < deadline:
        boxes = [h for h in visible_dialogs(pid) if text(h) not in exclude_titles]
        if boxes:
            dialog = boxes[0]
            body = dialog_body(dialog)
            dismiss_dialog(dialog)
            return body
        time.sleep(0.15)
    return None


def filename_edit(dialog):
    edits = [k for k in descendants(dialog) if class_name(k) == "Edit" and visible(k)]
    for wanted in (1148, 1001):
        for edit in edits:
            if ctrl_id(edit) == wanted:
                return edit
    for edit in edits:
        parent = u32.GetParent(edit)
        if parent and class_name(parent) == "ComboBox":
            return edit
    return edits[0] if edits else None


def wait_file_dialog(pid, timeout, what):
    def scan():
        for dialog in visible_dialogs(pid):
            if filename_edit(dialog) is not None:
                return dialog
        return None

    dialog = wait_until(scan, timeout, 0.2)
    if dialog is None:
        raise DriveError("the %s file dialog did not appear within %ss (visible dialogs: %r)"
                         % (what, timeout, [text(h) for h in visible_dialogs(pid)]))
    return dialog


def confirm_file_dialog(dialog):
    buttons = [k for k in descendants(dialog) if class_name(k) == "Button" and visible(k)]
    button = next((k for k in buttons if ctrl_id(k) == 1), None)
    if button is not None:
        post(dialog, WM_COMMAND, 1 | (BN_CLICKED << 16), int(button))
        time.sleep(0.15)
        if u32.IsWindow(dialog) and visible(dialog):
            post(button, BM_CLICK, 0, 0)
        return
    post(dialog, WM_COMMAND, 1, 0)


def fill_file_dialog(proc, path, what, timeout=25.0):
    dialog = wait_file_dialog(proc.pid, timeout, what)
    edit = filename_edit(dialog)
    if edit is None:
        raise DriveError("the %s file dialog has no filename box" % what)
    got = fill_edit(edit, path)
    if got != len(path):
        raise DriveError("the %s filename box took %s of %d chars" % (what, got, len(path)))
    confirm_file_dialog(dialog)
    if not wait_until(lambda: not (u32.IsWindow(dialog) and visible(dialog)), 12.0, 0.2):
        raise DriveError("the %s file dialog did not close after confirming %r (dialogs: %r)"
                         % (what, path, [(text(h), dialog_body(h)[:120]) for h in visible_dialogs(proc.pid)]))
    time.sleep(0.4)


def main_hwnd(proc, timeout=5.0):
    def scan():
        for hwnd in top_windows(cls=MMD_CLASS, pid=proc.pid, visible_only=False):
            if responsive(hwnd, 1200):
                return hwnd
        return None

    hwnd = wait_until(scan, timeout, 0.2)
    if hwnd is None:
        raise DriveError("the MMD main window is gone (pid=%s rc=%s)" % (proc.pid, proc.poll()))
    return hwnd


def post_main(proc, msg, wp=0, lp=0):
    hwnd = main_hwnd(proc)
    if not post(hwnd, msg, wp, lp):
        raise DriveError("posting message %#x to the MMD main window failed" % msg)
    return hwnd


def launch_mmd(exe):
    others = top_windows(cls=MMD_CLASS, visible_only=False)
    if others:
        raise DriveError("another MMD window is already running (%r); refusing to launch or reuse it"
                         % [text(h) for h in others])
    proc = subprocess.Popen([exe], cwd=os.path.dirname(exe))
    log("launched %s pid=%d" % (exe, proc.pid))
    deadline = time.time() + 90.0
    while time.time() < deadline:
        if proc.poll() is not None:
            raise DriveError("MMD exited during startup (rc=%s)" % proc.returncode)
        found = [h for h in top_windows(cls=MMD_CLASS, pid=proc.pid, visible_only=False)
                 if responsive(h, 1500)]
        if found:
            time.sleep(1.5)
            found = [h for h in top_windows(cls=MMD_CLASS, pid=proc.pid, visible_only=False)
                     if responsive(h, 1500)]
            if found:
                return proc
        time.sleep(0.3)
    proc.kill()
    raise DriveError("no responsive MMD main window appeared within 90s")


def menu_checked(hwnd, command_id):
    def walk(hmenu):
        for index in range(u32.GetMenuItemCount(hmenu)):
            submenu = u32.GetSubMenu(hmenu, index)
            if submenu:
                found = walk(submenu)
                if found is not None:
                    return found
                continue
            info = MENUITEMINFO()
            info.cbSize = ctypes.sizeof(MENUITEMINFO)
            info.fMask = MIIM_STATE | MIIM_ID
            if not u32.GetMenuItemInfoW(hmenu, index, 1, ctypes.byref(info)):
                continue
            if info.wID == command_id:
                return bool(info.fState & MFS_CHECKED)
        return None

    return walk(u32.GetMenu(hwnd))


def set_physics(proc, physics_on, hard_reset, reset_bodies):
    hwnd = main_hwnd(proc)
    if not physics_on:
        post_main(proc, WM_COMMAND, MENU_PHYSICS_OFF, 0)
        time.sleep(2.0)
    else:
        if hard_reset:
            post_main(proc, WM_COMMAND, MENU_PHYSICS_OFF, 0)
            time.sleep(1.2)
        post_main(proc, WM_COMMAND, MENU_PHYSICS_ALWAYS_ON, 0)
        time.sleep(2.0)
    if reset_bodies:
        post_main(proc, WM_COMMAND, MENU_PHYSICS_RESET_BODIES, 0)
        time.sleep(2.0)
    hwnd = main_hwnd(proc)
    on_checked = menu_checked(hwnd, MENU_PHYSICS_ALWAYS_ON)
    off_checked = menu_checked(hwnd, MENU_PHYSICS_OFF)
    if physics_on and not on_checked:
        raise DriveError("physics did not switch on (Always on=%r Off=%r)" % (on_checked, off_checked))
    if not physics_on and not off_checked:
        raise DriveError("physics did not switch off (Always on=%r Off=%r)" % (on_checked, off_checked))
    log("physics=%s verified" % ("on" if physics_on else "off"))


def goto_frame(proc, frame):
    hwnd = main_hwnd(proc)
    edit = by_id(hwnd, FRAME_EDIT)
    if edit is None:
        raise DriveError("the main window has no frame box (control %d)" % FRAME_EDIT)
    wanted = str(frame)
    got = fill_edit(edit, wanted)
    if got != len(wanted):
        raise DriveError("the frame box took %s of %d chars" % (got, len(wanted)))
    go = by_id(hwnd, FRAME_GO)
    if go is None:
        raise DriveError("the main window has no Go button (control %d)" % FRAME_GO)
    post(go, BM_CLICK, 0, 0)
    time.sleep(0.8)
    log("frame set to %s and Go clicked" % wanted)


def find_avi_settings_dialog(pid):
    for dialog in visible_dialogs(pid):
        ids = {ctrl_id(k) for k in descendants(dialog) if class_name(k) == "Edit"}
        if {AVI_START, AVI_END, AVI_FPS} <= ids:
            return dialog
    return None


def yes_button(dialog):
    for child in descendants(dialog):
        if class_name(child) != "Button" or not visible(child):
            continue
        label = text(child)
        if label.startswith("是") or "是(" in label or "(&Y)" in label.upper() or label.lower().startswith("yes"):
            return child
    return None


def configure_avi_settings(dialog, start, end, fps):
    edits = {}
    for child in descendants(dialog):
        if class_name(child) == "Edit" and ctrl_id(child) in (AVI_START, AVI_END, AVI_FPS):
            edits[ctrl_id(child)] = child
    wanted = ((AVI_START, str(start)), (AVI_END, str(end)), (AVI_FPS, str(fps)))
    for cid, value in wanted:
        edit = edits.get(cid)
        if edit is None:
            raise DriveError("the AVI settings dialog has no control %d (it has %r)"
                             % (cid, sorted(edits)))
        got = fill_edit(edit, value)
        if got != len(value):
            raise DriveError("the AVI settings field %d took %s of %d chars" % (cid, got, len(value)))
    dismiss_dialog(dialog)
    if not wait_until(lambda: not (u32.IsWindow(dialog) and visible(dialog)), 8.0, 0.2):
        raise DriveError("the AVI settings dialog did not close after OK")
    log("AVI settings: start=%s end=%s fps=%s -> export started" % (start, end, fps))


def start_export(proc, target, start, end, fps, timeout=45.0):
    post_main(proc, WM_COMMAND, MENU_EXPORT_AVI, 0)
    dialog = wait_file_dialog(proc.pid, timeout, "save")
    edit = filename_edit(dialog)
    got = fill_edit(edit, target)
    if got != len(target):
        raise DriveError("the save filename box took %s of %d chars" % (got, len(target)))
    confirm_file_dialog(dialog)
    deadline = time.time() + timeout
    settings = None
    while time.time() < deadline:
        settings = find_avi_settings_dialog(proc.pid)
        if settings is not None:
            break
        answered = False
        for other in visible_dialogs(proc.pid):
            if other == dialog or not u32.IsWindow(other):
                continue
            button = yes_button(other)
            if button is not None:
                log("confirm dialog %r: %s -> yes" % (text(other), dialog_body(other)[:120]))
                post(other, WM_COMMAND, ctrl_id(button) | (BN_CLICKED << 16), int(button))
                time.sleep(0.15)
                if u32.IsWindow(other) and visible(other):
                    post(button, BM_CLICK, 0, 0)
                answered = True
                time.sleep(0.4)
                break
        if answered:
            continue
        time.sleep(0.2)
    if settings is None:
        raise DriveError("the AVI settings dialog did not appear within %ss (dialogs: %r)"
                         % (timeout, [(text(h), dialog_body(h)[:120]) for h in visible_dialogs(proc.pid)]))
    configure_avi_settings(settings, start, end, fps)


def recording_windows(pid):
    return [h for h in top_windows(pid=pid, visible_only=False)
            if class_name(h) == RECORD_CLASS]


def wait_for_collector(proc, work_dir, timeout=420.0):
    oracle = os.path.join(work_dir, "oracle.jsonl")
    provenance = os.path.join(work_dir, "provenance.json")
    deadline = time.time() + timeout
    started = time.time()
    message = None
    while time.time() < deadline:
        time.sleep(0.7)
        for dialog in visible_dialogs(proc.pid):
            body = dialog_body(dialog)
            if "oracle" in body or "采集" in body:
                message = body
                log("collector dialog: %s" % " | ".join(body.splitlines())[:200])
                dismiss_dialog(dialog)
                break
        if message is not None:
            break
        have = os.path.isfile(oracle) and os.path.isfile(provenance)
        if (have and not recording_windows(proc.pid) and time.time() - started > 5.0):
            break
        if proc.poll() is not None:
            break
    if message is None and not (os.path.isfile(oracle) and os.path.isfile(provenance)):
        raise DriveError("timed out after %ss waiting for the collector (dialogs: %r)"
                         % (timeout, [(text(h), dialog_body(h)[:160]) for h in visible_dialogs(proc.pid)]))
    time.sleep(1.5)
    for _ in range(4):
        stray = [h for h in visible_dialogs(proc.pid) if find_avi_settings_dialog(proc.pid) != h]
        stray = [h for h in stray if h != find_avi_settings_dialog(proc.pid)]
        if not stray:
            break
        dialog = stray[0]
        log("dismissing stray dialog %r: %s" % (text(dialog), dialog_body(dialog)[:120]))
        dismiss_dialog(dialog)
        time.sleep(0.4)
    wait_until(lambda: not recording_windows(proc.pid), 12.0, 0.3)
    for path in (oracle, provenance):
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            raise DriveError("the collector did not write %s" % path)
    return message


def close_mmd(proc, timeout=8.0):
    if proc.poll() is not None:
        return
    try:
        hwnd = main_hwnd(proc, timeout=1.0)
        post(hwnd, WM_CLOSE, 0, 0)
    except DriveError:
        pass
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            log("MMD exited (rc=%s)" % proc.returncode)
            return
        for dialog in visible_dialogs(proc.pid):
            body = dialog_body(dialog)
            log("dialog during close %r: %s -> OK" % (text(dialog), body[:120]))
            try:
                click_dialog_button(dialog)
            except Exception:
                pass
        time.sleep(0.3)
    if proc.poll() is None:
        log("MMD did not exit after WM_CLOSE; terminating our own process")
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def read_plan(work_dir):
    path = os.path.join(os.path.abspath(work_dir), ".mmd-harness-state", "plan.json")
    if not os.path.isfile(path):
        raise DriveError("no armed plan at %s; run deploy.py arm --out %s first" % (path, work_dir))
    with open(path, encoding="utf-8") as handle:
        plan = json.load(handle)
    for key in ("install_root", "exe", "work_dir", "model", "motion", "physics", "start", "end", "fps"):
        if key not in plan:
            raise DriveError("the armed plan %s lacks %r" % (path, key))
    if not os.path.isfile(plan["exe"]):
        raise DriveError("the planned MMD executable is gone: %s" % plan["exe"])
    return plan


def run(args):
    work_dir = os.path.abspath(args.out)
    plan = read_plan(work_dir)
    log("install=%s exe=%s" % (plan["install_root"], plan["exe"]))
    log("inputs model=%s motion=%s" % (plan["model"], plan["motion"]))
    log("plan physics=%s frames=%s..%s fps=%s"
        % (plan["physics"], plan["start"], plan["end"], plan["fps"]))
    proc = launch_mmd(plan["exe"])
    try:
        hwnd = main_hwnd(proc, timeout=15.0)
        if plan.get("project"):
            post_main(proc, WM_COMMAND, MENU_OPEN_PROJECT, 0)
            fill_file_dialog(proc, plan["model"], "project")
            time.sleep(1.2)
            body = dismiss_messagebox(proc.pid, timeout=8.0)
            log("project dialog: %r" % (body[:120] if body else None))
        else:
            button = by_id(hwnd, CTRL_MODEL_LOAD)
            if button is None:
                raise DriveError("the main window has no model load button (control %d)" % CTRL_MODEL_LOAD)
            post(button, BM_CLICK, 0, 0)
            fill_file_dialog(proc, plan["model"], "model")
            time.sleep(0.6)
            body = dismiss_messagebox(proc.pid, timeout=10.0)
            log("model dialog: %r" % (body[:120] if body else None))
            post_main(proc, WM_COMMAND, MENU_IMPORT_MOTION, 0)
            fill_file_dialog(proc, plan["motion"], "motion")
            time.sleep(0.8)
            body = dismiss_messagebox(proc.pid, timeout=3.0)
            if body:
                log("motion dialog: %r" % body[:120])
        set_physics(proc, plan["physics"] == "on", args.hard_reset, args.reset_bodies)
        goto_frame(proc, plan["start"])
        target = os.path.join(work_dir, "capture.avi")
        start_export(proc, target, plan["start"], plan["end"], plan["fps"])
        wait_for_collector(proc, work_dir, timeout=args.collector_timeout)
        log("captured: %s and %s" % (os.path.join(work_dir, "oracle.jsonl"),
                                       os.path.join(work_dir, "provenance.json")))
        close_mmd(proc)
    except Exception:
        close_mmd(proc)
        raise
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="drive.py",
        description="drive one armed MMD case through load, physics, frame, AVI export, collector wait, close")
    parser.add_argument("--out", required=True, help="work directory passed to deploy.py arm")
    parser.add_argument("--hard-reset", action="store_true",
                        help="switch physics off then always-on before capturing")
    parser.add_argument("--reset-bodies", action="store_true",
                        help="issue the reset-rigid-bodies command before capturing")
    parser.add_argument("--collector-timeout", type=float, default=420.0)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except DriveError as exc:
        print("[RED] %s" % exc, flush=True)
        return 1
    except Exception as exc:
        print("[RED] %s: %s" % (type(exc).__name__, exc), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

