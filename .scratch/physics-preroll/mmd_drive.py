"""Drive a real MikuMikuDance (MMDBridge build) from Python via Win32 messages.

No pywin32 / no AutoHotkey on this box: everything here is ctypes + user32/kernel32.
Read-only w.r.t. the MMD installation; the only file this module writes there is the
MMDBridge plugin settings ini (callers that must not touch it simply do not call it).

Used by .scratch/physics-preroll/run_08_mmd_flag.py.
"""
import calendar
import ctypes
import ctypes.wintypes as w
import os
import subprocess
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ★ The display is scaled (2x here).  A DPI-unaware process gets *virtualised*
# coordinates out of GetWindowRect while SetCursorPos and a screen grab both work in
# physical pixels, so every computed click and every capture lands at half the
# intended place.  Declare awareness before touching any window.
try:
    u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # PER_MONITOR_AWARE_V2
except Exception:
    try:
        u32.SetProcessDPIAware()
    except Exception:
        pass

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
u32.EnumWindows.argtypes = [WNDPROC, w.LPARAM]
u32.EnumChildWindows.argtypes = [w.HWND, WNDPROC, w.LPARAM]
u32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u32.GetWindowTextLengthW.argtypes = [w.HWND]
u32.SetWindowTextW.argtypes = [w.HWND, w.LPWSTR]
u32.GetMenu.argtypes = [w.HWND]
u32.GetSubMenu.argtypes = [w.HWND, ctypes.c_int]
u32.GetMenuItemCount.argtypes = [w.HWND]
u32.GetMenuItemID.argtypes = [w.HWND, ctypes.c_int]
u32.GetMenuStringW.argtypes = [w.HWND, ctypes.c_uint, w.LPWSTR, ctypes.c_int, ctypes.c_uint]
u32.GetDlgCtrlID.argtypes = [w.HWND]
u32.PostMessageW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
u32.SendMessageW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
u32.PostMessageW.restype = w.BOOL
u32.SendMessageW.restype = LRESULT
u32.SendMessageTimeoutW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
                                    ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
u32.SendMessageTimeoutW.restype = LRESULT
u32.GetForegroundWindow.restype = w.HWND
u32.GetWindow.argtypes = [w.HWND, ctypes.c_uint]
u32.GetWindow.restype = w.HWND
u32.IsWindowVisible.argtypes = [w.HWND]
u32.IsWindow.argtypes = [w.HWND]
u32.GetMenuState.argtypes = [w.HMENU, ctypes.c_uint, ctypes.c_uint]
u32.GetMenuState.restype = ctypes.c_uint
u32.AttachThreadInput.argtypes = [w.DWORD, w.DWORD, w.BOOL]
u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u32.mouse_event.argtypes = [w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.c_size_t]
u32.keybd_event.argtypes = [ctypes.c_ubyte] * 2 + [w.DWORD, ctypes.c_size_t]
k32.GetCurrentThreadId.restype = w.DWORD
u32.VkKeyScanW.argtypes = [ctypes.c_wchar]
u32.VkKeyScanW.restype = ctypes.c_short
u32.IsWindowEnabled.argtypes = [w.HWND]
u32.GetParent.argtypes = [w.HWND]
u32.GetParent.restype = w.HWND
u32.GetAncestor.argtypes = [w.HWND, ctypes.c_uint]
u32.GetAncestor.restype = w.HWND
u32.WindowFromPoint.argtypes = [w.POINT]
u32.WindowFromPoint.restype = w.HWND
k32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
k32.GlobalAlloc.restype = w.HGLOBAL
k32.GlobalLock.argtypes = [w.HGLOBAL]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalUnlock.argtypes = [w.HGLOBAL]

WM_COMMAND = 0x0111
WM_CLOSE = 0x0010
WM_DROPFILES = 0x0233
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
BM_CLICK = 0x00F5
CB_SETCURSEL = 0x014E
GW_CHILD = 5
GW_HWNDNEXT = 2
BN_CLICKED = 0
MF_BYPOSITION = 0x400

MMD_CLASS = "Polygon Movie Maker"

# Menu command ids read out of the live MMD menu bar (CHS build, v9.32 x64 + MMDBridge 1.2.4),
# see .dsh/mmdprobe/menu.txt captured by this harness's dump_menu().
MENU = {
    "new": 204,
    "open": 205,
    "save": 207,
    "save_as": 208,
    "av i_or_export_avi": 223,
    "export_avi": 223,
    "export_image": 276,
    "import_motion": 209,
    "export_motion": 210,
    "import_pose": 202,
    "export_pose": 203,
    "quit": 200,
    "physics_toggle": 269,
    "physics_always_on": 265,
    "physics_follow_bone": 270,
    "physics_off": 272,
    "physics_on_play": 271,
    "physics_show_bodies": 264,
    "physics_gravity": 266,
    "physics_reset_bodies": 268,
    "physics_ground_body": 285,
    "physics_select_affected_bones": 273,
    "physics_select_all_physics_frames": 274,
    "physics_frame_toggle": 275,
    "physics_about": 267,
}


def _text(h):
    n = u32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 2)
    u32.GetWindowTextW(h, b, n + 2)
    return b.value


def _cls(h):
    b = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(h, b, 256)
    return b.value


def _pid(h):
    d = w.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(d))
    return d.value


def top_windows(cls=None):
    out = []
    def cb(h, l):
        if u32.IsWindowVisible(h) and (cls is None or _cls(h) == cls):
            out.append(h)
        return True
    u32.EnumWindows(WNDPROC(cb), 0)
    return out


def children(h):
    out, k = [], u32.GetWindow(h, GW_CHILD)
    while k:
        out.append(k)
        k = u32.GetWindow(k, GW_HWNDNEXT)
    return out


def descendants(h):
    out = []
    for k in children(h):
        out.append(k)
        out.extend(descendants(k))
    return out


def dump_menu(hmenu, prefix="", depth=0, lines=None):
    lines = [] if lines is None else lines
    if depth > 3:
        return lines
    for i in range(u32.GetMenuItemCount(hmenu)):
        b = ctypes.create_unicode_buffer(256)
        u32.GetMenuStringW(hmenu, i, b, 256, MF_BYPOSITION)
        sub = u32.GetSubMenu(hmenu, i)
        lines.append("%s[%d] id=%d sub=%s text=%r" % (
            prefix, i, u32.GetMenuItemID(hmenu, i), "Y" if sub else "N", b.value))
        if sub:
            dump_menu(sub, prefix + "    ", depth + 1, lines)
    return lines


# --------------------------------------------------------------- real input
# Posted WM_SETTEXT reached MMD's own AVI dialog but the process died with
# 0xC0000094 (integer divide by zero) the moment the dialog was ok'd, so the
# dialogs are driven with real mouse/keyboard input instead: that is exactly
# what the human operator in docs/mmd-oracle-refresh.md does, and it needs no
# cross-process marshalling at all.
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_A = 0x41
VK_RETURN = 0x0D
VK_MENU = 0x12


def focus_window(hwnd):
    """Make hwnd the foreground window, then say whether it worked."""
    target = u32.GetWindowThreadProcessId(hwnd, None)
    current = k32.GetCurrentThreadId()
    fg = u32.GetForegroundWindow()
    fg_thread = u32.GetWindowThreadProcessId(fg, None) if fg else 0
    for other in {fg_thread, target}:
        if other and other != current:
            u32.AttachThreadInput(current, other, True)
    u32.ShowWindow(hwnd, 9)              # SW_RESTORE
    u32.BringWindowToTop(hwnd)
    u32.SetForegroundWindow(hwnd)
    u32.SetFocus(hwnd)
    for other in {fg_thread, target}:
        if other and other != current:
            u32.AttachThreadInput(current, other, False)
    time.sleep(0.4)
    return u32.GetForegroundWindow() == hwnd


def click_at(x, y):
    u32.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    u32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.06)
    u32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.25)


GA_ROOT = 2


def _root_of(hwnd):
    return u32.GetAncestor(hwnd, GA_ROOT)


def click_window(hwnd, attempts=5, pid=None):
    """Click a control, but only once the pixels really are on our own process.

    Two agents share one desktop, so a SetCursorPos + click can land inside the other
    agent's MMD if its window is in front.  MMD's dialogs are top level windows of the
    same process, so process identity (not window ancestry) is the test.
    """
    r = w.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
    for attempt in range(attempts):
        under = u32.WindowFromPoint(w.POINT(cx, cy))
        if under and (pid is None or _pid(under) == pid):
            click_at(cx, cy)
            return (r.left, r.top, r.right, r.bottom)
        if attempt == 0 and pid is not None:
            u32.SetForegroundWindow(_root_of(under) if under else hwnd)
            time.sleep(0.4)
        time.sleep(0.4)
    raise RuntimeError("window at (%d,%d) is not our process (pid=%s): got pid %s class %r"
                       % (cx, cy, pid, _pid(under) if under else None,
                          _cls(under) if under else None))


def key(vk, ctrl=False):
    if ctrl:
        u32.keybd_event(VK_CONTROL, 0, 0, 0)
        time.sleep(0.05)
    u32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    u32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    if ctrl:
        time.sleep(0.05)
        u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.08)


def select_all():
    key(VK_A, ctrl=True)


def type_digits(text):
    for ch in str(text):
        assert ch.isdigit(), ch
        key(0x30 + int(ch))


VK_SHIFT = 0x10


def type_text(text):
    """Type arbitrary ASCII with real keystrokes (VkKeyScanW gives the shift state)."""
    typed = []
    for ch in str(text):
        res = u32.VkKeyScanW(ch)
        if res == -1:
            continue
        vk = res & 0xFF
        shift = (res >> 8) & 0xFF
        if shift & 1:
            u32.keybd_event(VK_SHIFT, 0, 0, 0)
        if shift & 2:
            u32.keybd_event(VK_CONTROL, 0, 0, 0)
        key(vk)
        if shift & 2:
            u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        if shift & 1:
            u32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
        typed.append(ch)
    return "".join(typed)


def shot(hwnd, path, settle=0.8):
    """Screenshot one window (screen grab of its rect) so a human can check it.

    GetWindowText cannot read another process's control text, so a picture is the
    only direct way to confirm what a dialog actually shows.
    """
    if not hwnd:
        return None
    u32.ShowWindow(hwnd, 5)          # SW_SHOW
    u32.SetForegroundWindow(hwnd)
    time.sleep(settle)
    r = w.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    box = (r.left, r.top, r.right, r.bottom)
    if box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
        return None
    from PIL import ImageGrab
    img = ImageGrab.grab(bbox=box)
    if img.size[0] == 0 or img.size[1] == 0:
        return None
    img.convert("RGB").save(path)
    return path




# ------------------------------------------------------------- desktop lock
# Real mouse/keyboard input goes to whatever window owns the screen pixels, so two
# agents driving their own MMD installs on one desktop can click into each other's
# dialogs.  Advisory lock around every real-input stretch; see the ticket's brief.
LOCK_PATH = r"C:\Users\korac\Blender\mmd-desktop.lock"
LOCK_STALE_SECONDS = 20 * 60


def _mmd_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MikuMikuDance*.exe"],
                             capture_output=True, text=True, timeout=30).stdout
        return "MikuMikuDance" in out and "No tasks" not in out
    except Exception:
        return True                     # cannot tell -> assume busy, do not steal


class DesktopLock(object):
    def __init__(self):
        self.held = False
        self.waits = 0
        self.stolen = None

    def acquire(self, log, timeout=900.0):
        t0 = time.time()
        while True:
            try:
                fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, ("%d %s\n" % (os.getpid(),
                                           time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))).encode())
                os.close(fd)
                self.held = True
                log("desktop lock acquired (waits=%d)" % self.waits)
                return True
            except FileExistsError:
                try:
                    owner, stamp = open(LOCK_PATH, encoding="utf-8").read().split()[:2]
                    age = time.time() - calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))
                except Exception:
                    owner, stamp, age = "?", "?", 0.0
                if age > LOCK_STALE_SECONDS and not _mmd_running():
                    log("desktop lock looks stale (%s, %s, age %.0fs) and no MMD is running: taking it"
                        % (owner, stamp, age))
                    self.stolen = (owner, stamp, age)
                    try:
                        os.remove(LOCK_PATH)
                    except OSError:
                        pass
                    continue
                if time.time() - t0 > timeout:
                    log("desktop lock busy for %.0fs (owner %s since %s): giving up" % (time.time() - t0, owner, stamp))
                    return False
                self.waits += 1
                if self.waits <= 3 or self.waits % 12 == 0:
                    log("desktop lock busy (owner %s since %s): waiting" % (owner, stamp))
                time.sleep(5.0)

    def release(self, log=None):
        if not self.held:
            return
        try:
            os.remove(LOCK_PATH)
            if log:
                log("desktop lock released")
        except OSError:
            pass
        self.held = False


class MMD:
    """One MikuMikuDance process driven by window messages."""

    def __init__(self, exe, wait=60.0):
        self.exe = exe
        self.dir = os.path.dirname(exe)
        self.proc = None
        self.hwnd = None
        self.wait = wait

    # ---- lifecycle -------------------------------------------------------
    def launch(self, args=(), timeout=None):
        timeout = self.wait if timeout is None else timeout
        self.proc = subprocess.Popen([self.exe, *args], cwd=self.dir)
        t0 = time.time()
        while time.time() - t0 < timeout:
            for h in top_windows(MMD_CLASS):
                if _pid(h) == self.proc.pid:
                    self.hwnd = h
                    return self
            if self.proc.poll() is not None:
                raise RuntimeError("MMD exited during startup rc=%s" % self.proc.returncode)
            time.sleep(0.5)
        raise RuntimeError("MMD main window not found within %ss" % timeout)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None and self.hwnd is not None \
            and u32.IsWindow(self.hwnd)

    def close(self, kill_after=15.0):
        if self.proc is None or self.proc.poll() is not None:
            return
        u32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        t0 = time.time()
        while time.time() - t0 < kill_after:
            if self.proc.poll() is not None:
                return
            time.sleep(0.25)
        self.proc.kill()
        try:
            self.proc.wait(10)
        except Exception:
            pass

    def kill(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()

    # ---- menu ------------------------------------------------------------
    def menu_lines(self):
        return dump_menu(u32.GetMenu(self.hwnd))

    def command(self, id_or_name):
        cid = MENU[id_or_name] if isinstance(id_or_name, str) else id_or_name
        u32.PostMessageW(self.hwnd, WM_COMMAND, cid, 0)
        return cid

    # ---- loading files ---------------------------------------------------
    def drop(self, paths):
        """Synthesize WM_DROPFILES onto the main window."""
        blob = b"".join(os.path.abspath(p).encode("utf-16-le") + b"\x00\x00" for p in paths) + b"\x00\x00"
        # DROPFILES: DWORD pFiles; POINT pt; BOOL fNC; BOOL fWide
        import struct
        head = struct.pack("<Iiiii", 20, 0, 0, 0, 1)
        data = head + blob
        hmem = k32.GlobalAlloc(0x0042, len(data))  # GHND
        if not hmem:
            raise ctypes.WinError(ctypes.get_last_error())
        ptr = k32.GlobalLock(hmem)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(hmem)
        u32.PostMessageW(self.hwnd, WM_DROPFILES, hmem, 0)
        return hmem

    def set_text(self, hwnd, s, timeout_ms=4000):
        """WM_SETTEXT with a bounded wait.

        Timed, not posted: WM_SETTEXT is one of the messages the kernel marshals for
        cross-process sends, but a *posted* WM_SETTEXT would hand the other process a
        pointer into our address space.  Timed send keeps the marshalling and still
        cannot wedge us against a dialog that runs the whole AVI export in its handler.
        """
        res = ctypes.c_size_t(0)
        u32.SendMessageTimeoutW(hwnd, 0x000C, 0, ctypes.cast(ctypes.c_wchar_p(s), ctypes.c_void_p).value,
                                0x0002 | 0x0001, timeout_ms, ctypes.byref(res))  # ABORTIFHUNG|NORMAL

    def get_text(self, hwnd):
        return _text(hwnd)

    def by_id(self, cid, root=None):
        for k in descendants(root or self.hwnd):
            if u32.GetDlgCtrlID(k) == cid and u32.IsWindowVisible(k):
                return k
        return None

    def click(self, hwnd):
        u32.PostMessageW(hwnd, BM_CLICK, 0, 0)

    def command_to(self, dlg, cid, ctl=None):
        """Post a BN_CLICKED command to a dialog (never Send: the handler may block)."""
        u32.PostMessageW(dlg, WM_COMMAND, cid | (BN_CLICKED << 16), ctl or 0)

    # ---- dialogs ---------------------------------------------------------
    def dialog(self, title_substr=None, cls=None, timeout=5.0):
        """Any visible top-level window of our process that is not the main window."""
        t0 = time.time()
        while True:
            for h in top_windows():
                if h == self.hwnd or _pid(h) != self.proc.pid:
                    continue
                if cls and _cls(h) != cls:
                    continue
                if title_substr and title_substr not in _text(h):
                    continue
                return h
            if time.time() - t0 > timeout:
                return None
            time.sleep(0.2)

    def dialog_snapshot(self, hwnd):
        return dict(hwnd=hwnd, cls=_cls(hwnd), title=_text(hwnd),
                    children=[(u32.GetDlgCtrlID(k), _cls(k), _text(k), bool(u32.IsWindowVisible(k)))
                              for k in descendants(hwnd)])

    def dismiss_messagebox(self, timeout=3.0):
        """Click OK/はい on a messagebox; returns its text or None."""
        d = self.dialog(cls="#32770", timeout=timeout)
        if d is None:
            return None
        body = "\n".join(t for _, c, t, v in self.dialog_snapshot(d)["children"]
                         if v and c in ("Static", "Button"))
        for k in descendants(d):
            if _cls(k) == "Button" and u32.IsWindowVisible(k):
                u32.PostMessageW(d, WM_COMMAND, (u32.GetDlgCtrlID(k)) | (BN_CLICKED << 16), k)
                break
        return body
