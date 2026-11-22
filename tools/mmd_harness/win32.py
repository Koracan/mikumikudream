# -*- coding: utf-8 -*-
"""MMD 窗口与输入层：ctypes 加 user32 / kernel32 / gdi32，不依赖 pywin32。

DPI 虚拟化会让 DPI-unaware 进程拿到一半的窗口坐标，而鼠标与截屏用物理像素；
导入时就开启 DPI awareness，生效方式记进 dpi_report()。
真鼠标键盘只允许在桌面锁持有期间使用。
"""
import ctypes
import ctypes.wintypes as w
import os
import struct
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32", use_last_error=True)
imm32 = ctypes.WinDLL("imm32", use_last_error=True)

WM_SETTEXT = 0x000C
WM_GETTEXT = 0x000D
WM_GETTEXTLENGTH = 0x000E
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_DROPFILES = 0x0233
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_INPUTLANGCHANGEREQUEST = 0x0050
WM_IME_CONTROL = 0x0283
BM_CLICK = 0x00F5
CB_SETCURSEL = 0x014E

IMC_GETCONVERSIONMODE = 0x0001
IMC_SETCONVERSIONMODE = 0x0002
IMC_GETOPENSTATUS = 0x0005
IMC_SETOPENSTATUS = 0x0006
IME_CMODE_NATIVE = 0x0001
KLID_ENGLISH = "00000409"
KLF_NOTELLSHELL = 0x00000008

GW_CHILD = 5
GW_HWNDNEXT = 2
GW_OWNER = 4
GA_ROOT = 2
BN_CLICKED = 0
SW_SHOW = 5
SW_RESTORE = 9
MF_BYPOSITION = 0x00000400
MFS_CHECKED = 0x00000008
MIIM_STATE = 0x00000001
MIIM_ID = 0x00000002
MIIM_SUBMENU = 0x00000004

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_RETURN = 0x0D
VK_A = 0x41

SM_CXSCREEN = 0
SM_CYSCREEN = 1

SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)


class MENUITEMINFO(ctypes.Structure):
    """GetMenuItemInfoW 的入参结构。"""
    _fields_ = [("cbSize", w.UINT), ("fMask", w.UINT), ("fType", w.UINT),
                ("fState", w.UINT), ("wID", w.UINT), ("hSubMenu", w.HMENU),
                ("hbmpChecked", w.HBITMAP), ("hbmpUnchecked", w.HBITMAP),
                ("dwItemData", ctypes.c_void_p), ("dwTypeData", ctypes.c_wchar_p),
                ("cch", w.UINT), ("hbmpItem", w.HBITMAP)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", w.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", w.WORD), ("biBitCount", w.WORD), ("biCompression", w.DWORD),
                ("biSizeImage", w.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", w.DWORD),
                ("biClrImportant", w.DWORD)]


u32.EnumWindows.argtypes = [WNDPROC, w.LPARAM]
u32.EnumChildWindows.argtypes = [w.HWND, WNDPROC, w.LPARAM]
u32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u32.GetWindowThreadProcessId.restype = w.DWORD
u32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u32.GetWindowTextLengthW.argtypes = [w.HWND]
u32.GetWindowTextLengthW.restype = ctypes.c_int
u32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
u32.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
u32.GetMenu.argtypes = [w.HWND]
u32.GetMenu.restype = w.HMENU
u32.GetSubMenu.argtypes = [w.HMENU, ctypes.c_int]
u32.GetSubMenu.restype = w.HMENU
u32.GetMenuItemCount.argtypes = [w.HMENU]
u32.GetMenuItemID.argtypes = [w.HMENU, ctypes.c_int]
u32.GetMenuStringW.argtypes = [w.HMENU, ctypes.c_uint, w.LPWSTR, ctypes.c_int, ctypes.c_uint]
u32.GetMenuState.argtypes = [w.HMENU, ctypes.c_uint, ctypes.c_uint]
u32.GetMenuState.restype = ctypes.c_uint
u32.GetMenuItemInfoW.argtypes = [w.HMENU, ctypes.c_uint, w.BOOL, ctypes.POINTER(MENUITEMINFO)]
u32.GetMenuItemInfoW.restype = w.BOOL
u32.PostMessageW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
u32.PostMessageW.restype = w.BOOL
u32.SendMessageW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
u32.SendMessageW.restype = LRESULT
u32.SendMessageTimeoutW.argtypes = [w.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p,
                                    ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
u32.SendMessageTimeoutW.restype = LRESULT
u32.GetForegroundWindow.restype = w.HWND
u32.SetForegroundWindow.argtypes = [w.HWND]
u32.SetFocus.argtypes = [w.HWND]
u32.BringWindowToTop.argtypes = [w.HWND]
u32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
u32.GetWindow.argtypes = [w.HWND, ctypes.c_uint]
u32.GetWindow.restype = w.HWND
u32.IsWindowVisible.argtypes = [w.HWND]
u32.IsWindowEnabled.argtypes = [w.HWND]
u32.IsWindow.argtypes = [w.HWND]
u32.GetDlgCtrlID.argtypes = [w.HWND]
u32.GetDlgCtrlID.restype = ctypes.c_int
u32.GetParent.argtypes = [w.HWND]
u32.GetParent.restype = w.HWND
u32.GetAncestor.argtypes = [w.HWND, ctypes.c_uint]
u32.GetAncestor.restype = w.HWND
u32.WindowFromPoint.argtypes = [w.POINT]
u32.WindowFromPoint.restype = w.HWND
u32.AttachThreadInput.argtypes = [w.DWORD, w.DWORD, w.BOOL]
u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u32.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
u32.mouse_event.argtypes = [w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.c_size_t]
u32.keybd_event.argtypes = [ctypes.c_ubyte] * 2 + [w.DWORD, ctypes.c_size_t]
u32.VkKeyScanW.argtypes = [ctypes.c_wchar]
u32.VkKeyScanW.restype = ctypes.c_short
u32.GetSystemMetrics.argtypes = [ctypes.c_int]
u32.GetKeyboardLayout.restype = ctypes.c_void_p
u32.GetKeyboardLayout.argtypes = [w.DWORD]
u32.GetKeyboardLayoutList.restype = ctypes.c_int
u32.GetKeyboardLayoutList.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
u32.LoadKeyboardLayoutW.restype = ctypes.c_void_p
u32.LoadKeyboardLayoutW.argtypes = [w.LPCWSTR, w.UINT]
u32.ActivateKeyboardLayout.restype = ctypes.c_void_p
u32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, w.UINT]
imm32.ImmGetDefaultIMEWnd.restype = w.HWND
imm32.ImmGetDefaultIMEWnd.argtypes = [w.HWND]
k32.GetCurrentThreadId.restype = w.DWORD
k32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
k32.GlobalAlloc.restype = w.HGLOBAL
k32.GlobalLock.argtypes = [w.HGLOBAL]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalUnlock.argtypes = [w.HGLOBAL]
g32.CreateDCW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p]
g32.CreateDCW.restype = ctypes.c_void_p
g32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
g32.CreateCompatibleDC.restype = ctypes.c_void_p
g32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
g32.CreateCompatibleBitmap.restype = ctypes.c_void_p
g32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
g32.SelectObject.restype = ctypes.c_void_p
g32.DeleteObject.argtypes = [ctypes.c_void_p]
g32.DeleteDC.argtypes = [ctypes.c_void_p]
g32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                       ctypes.c_void_p, ctypes.c_int, ctypes.c_int, w.DWORD]
g32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, w.UINT, w.UINT, ctypes.c_void_p,
                          ctypes.POINTER(BITMAPINFOHEADER), w.UINT]


def enable_dpi_awareness():
    """必须在任何窗口调用前跑一次，返回真正生效的方式。"""
    try:
        if u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return "SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)"
    except Exception:
        pass
    try:
        if u32.SetProcessDPIAware():
            return "SetProcessDPIAware()"
    except Exception:
        pass
    return "UNAWARE (the window rectangle gets virtualized by half, so a synthesized click lands in the wrong place)"


DPI_METHOD = enable_dpi_awareness()


def dpi_report():
    """给 run.json 的分辨率与生效的 DPI 方式。"""
    pt = w.POINT()
    u32.GetCursorPos(ctypes.byref(pt))
    return {"awareness": DPI_METHOD,
            "screen_px": [int(u32.GetSystemMetrics(SM_CXSCREEN)),
                          int(u32.GetSystemMetrics(SM_CYSCREEN))],
            "cursor_px": [int(pt.x), int(pt.y)]}


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def text(hwnd):
    """顶层窗口标题；别的进程的子控件文本多半读不到。"""
    n = int(u32.GetWindowTextLengthW(hwnd))
    buf = ctypes.create_unicode_buffer(n + 2)
    u32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def pid_of(hwnd):
    d = w.DWORD()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(d))
    return int(d.value)


def rect(hwnd):
    r = w.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    return (int(r.left), int(r.top), int(r.right), int(r.bottom))


def visible(hwnd):
    return bool(u32.IsWindowVisible(hwnd))


def enabled(hwnd):
    return bool(u32.IsWindowEnabled(hwnd))


def ctrl_id(hwnd):
    return int(u32.GetDlgCtrlID(hwnd))


def top_windows(cls=None, pid=None, visible_only=True):
    out = []

    def cb(h, l):
        if visible_only and not u32.IsWindowVisible(h):
            return True
        if cls is not None and class_name(h) != cls:
            return True
        if pid is not None and pid_of(h) != pid:
            return True
        out.append(h)
        return True

    u32.EnumWindows(WNDPROC(cb), 0)
    return out


def children(hwnd):
    out, k = [], u32.GetWindow(hwnd, GW_CHILD)
    while k:
        out.append(k)
        k = u32.GetWindow(k, GW_HWNDNEXT)
    return out


def descendants(hwnd, maxdepth=6):
    out = []
    for k in children(hwnd):
        out.append(k)
        if maxdepth > 1:
            out.extend(descendants(k, maxdepth - 1))
    return out


def control_text_length(hwnd):
    """WM_GETTEXTLENGTH 不带指针，可以读别的进程；这是判断字是否写进去的直接判据。"""
    return int(u32.SendMessageW(hwnd, WM_GETTEXTLENGTH, 0, None))


def post(hwnd, msg, wp=0, lp=0):
    return bool(u32.PostMessageW(hwnd, msg, wp, lp))


def send_timed(hwnd, msg, wp, lp, timeout_ms=4000):
    """带指针的跨进程消息必须发（内核负责 marshal），不能投递。"""
    res = ctypes.c_size_t(0)
    return u32.SendMessageTimeoutW(hwnd, msg, wp, lp, 0x0002 | 0x0001, timeout_ms, ctypes.byref(res))


def bound_set_text(hwnd, s, timeout_ms=4000):
    """只用于主窗口上的控件；填 MMD 自己的对话框会让它崩溃。"""
    return send_timed(hwnd, WM_SETTEXT, 0,
                      ctypes.cast(ctypes.c_wchar_p(s), ctypes.c_void_p).value, timeout_ms)


def menu_items(hmenu):
    """一个菜单的直接项：text / id / state / checked / submenu。"""
    out = []
    for i in range(u32.GetMenuItemCount(hmenu)):
        info = MENUITEMINFO()
        info.cbSize = ctypes.sizeof(MENUITEMINFO)
        info.fMask = MIIM_STATE | MIIM_ID | MIIM_SUBMENU
        if not u32.GetMenuItemInfoW(hmenu, i, 1, ctypes.byref(info)):
            continue
        buf = ctypes.create_unicode_buffer(256)
        u32.GetMenuStringW(hmenu, i, buf, 256, MF_BYPOSITION)
        out.append({"index": i, "text": buf.value, "id": int(info.wID),
                    "state": int(info.fState), "checked": bool(info.fState & MFS_CHECKED),
                    "submenu": bool(info.hSubMenu)})
    return out


def dump_menu(hwnd, maxdepth=2):
    lines = []

    def walk(hmenu, prefix, depth):
        if not hmenu or depth > maxdepth:
            return
        for item in menu_items(hmenu):
            lines.append("%s[%d] id=%d sub=%s checked=%s text=%r"
                         % (prefix, item["index"], item["id"], "Y" if item["submenu"] else "N",
                            "Y" if item["checked"] else "N", item["text"]))
            if item["submenu"]:
                walk(u32.GetSubMenu(hmenu, item["index"]), prefix + "    ", depth + 1)

    walk(u32.GetMenu(hwnd), "", 0)
    return lines


def menu_item(hwnd, command_id):
    """按命令 id 找菜单项，返回 (text, state)；找不到返回 (None, None)。"""
    top = u32.GetMenu(hwnd)
    for i in range(u32.GetMenuItemCount(top)):
        sub = u32.GetSubMenu(top, i)
        if not sub:
            continue
        for item in menu_items(sub):
            if item["id"] == int(command_id):
                return item["text"], item["state"]
    return None, None


def focus_window(hwnd, settle=0.4):
    """把 hwnd 提到前台（AttachThreadInput 绕过前台锁），返回是否成功。"""
    target_thread = u32.GetWindowThreadProcessId(hwnd, None)
    current = k32.GetCurrentThreadId()
    fg = u32.GetForegroundWindow()
    fg_thread = u32.GetWindowThreadProcessId(fg, None) if fg else 0
    for other in {fg_thread, target_thread}:
        if other and other != current:
            u32.AttachThreadInput(current, other, True)
    u32.ShowWindow(hwnd, SW_RESTORE)
    u32.BringWindowToTop(hwnd)
    u32.SetForegroundWindow(hwnd)
    u32.SetFocus(hwnd)
    for other in {fg_thread, target_thread}:
        if other and other != current:
            u32.AttachThreadInput(current, other, False)
    time.sleep(settle)
    return u32.GetForegroundWindow() == hwnd


def click_at(x, y):
    u32.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    u32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.06)
    u32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.25)


def owner_at(x, y):
    """返回物理像素上的 (hwnd, pid, class)。"""
    h = u32.WindowFromPoint(w.POINT(int(x), int(y)))
    return h, (pid_of(h) if h else None), (class_name(h) if h else None)


def click_window(hwnd, pid=None, attempts=5):
    """点控件中心前用 WindowFromPoint 确认像素属于本进程；对话框是顶层窗口，按 pid 判断。"""
    left, top, right, bottom = rect(hwnd)
    cx, cy = (left + right) // 2, (top + bottom) // 2
    last = None
    for attempt in range(attempts):
        under, under_pid, under_cls = owner_at(cx, cy)
        if under and (pid is None or under_pid == pid):
            click_at(cx, cy)
            return (left, top, right, bottom)
        last = (under_pid, under_cls)
        if under and attempt + 1 < attempts:
            u32.SetForegroundWindow(u32.GetAncestor(under, GA_ROOT) or under)
            time.sleep(0.4)
        time.sleep(0.4)
    raise RuntimeError("the window at (%d,%d) does not belong to our process (expected pid=%s, measured %s class=%r)"
                       % (cx, cy, pid, last[0] if last else None, last[1] if last else None))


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


def type_text(s):
    """按系统输入法上下文打字；中文态可能变全角，是否写进去看 control_text_length()。"""
    typed = []
    for ch in str(s):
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


class InputLayoutError(RuntimeError):
    """切不到英文输入就不打字；错误里点名量到的布局与 IME 状态。"""


def layout_id(hkl):
    """布局的 KLID：低 16 位，0409 英文、0804 中文。"""
    return "%04X" % (int(hkl or 0) & 0xFFFF)


def layouts():
    """系统里已加载的键盘布局 HKL。"""
    count = int(u32.GetKeyboardLayoutList(0, None))
    if count <= 0:
        return []
    buf = (ctypes.c_void_p * count)()
    got = int(u32.GetKeyboardLayoutList(count, buf))
    return [int(buf[i]) for i in range(max(got, 0))]


def english_layout():
    """已加载的英文布局；没有就装一个，装不上返回 0。"""
    for hkl in layouts():
        if layout_id(hkl) == KLID_ENGLISH:
            return hkl
    return int(u32.LoadKeyboardLayoutW(KLID_ENGLISH, KLF_NOTELLSHELL) or 0)


def window_thread(hwnd):
    return int(u32.GetWindowThreadProcessId(hwnd, None))


def thread_layout(thread):
    return int(u32.GetKeyboardLayout(int(thread)) or 0)


def ime_window(hwnd):
    """目标窗口所在线程的 IME 窗口；这个线程没有 IME 时是 0。"""
    return int(imm32.ImmGetDefaultIMEWnd(hwnd) or 0)


def ime_state(hwnd):
    """IME 的开关与转换模式；没有 IME 窗口时是 None。"""
    ime = ime_window(hwnd)
    if not ime:
        return None
    return {"window": ime,
            "open": int(u32.SendMessageW(ime, WM_IME_CONTROL, IMC_GETOPENSTATUS, 0)),
            "conversion": int(u32.SendMessageW(ime, WM_IME_CONTROL, IMC_GETCONVERSIONMODE, 0))}


def ime_set(hwnd, state):
    ime = ime_window(hwnd)
    if not ime:
        return None
    u32.SendMessageW(ime, WM_IME_CONTROL, IMC_SETOPENSTATUS, 1 if state["open"] else 0)
    u32.SendMessageW(ime, WM_IME_CONTROL, IMC_SETCONVERSIONMODE, int(state["conversion"]))
    return ime_state(hwnd)


class english_input(object):
    """真键打字前把目标窗口的输入切到英文，退出时按原样放回。

    IME 关掉才决定打出来的是 ASCII：同一线程的 IME 窗口是跨进程可达的那条路，
    WM_INPUTLANGCHANGEREQUEST 换布局只在窗口处理它时有效，两条都试，认的是量到的状态。
    目标窗口在打字途中被销毁时，按线程找回同一线程的另一个窗口继续还原。
    """

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.thread = window_thread(hwnd)
        self.before_layout = thread_layout(self.thread)
        self.english = english_layout()
        self.english_id = layout_id(self.english) if self.english else None
        self.info = {}

    def _switch_layout(self, target, hkl):
        if not hkl:
            return 0
        if self.thread == int(k32.GetCurrentThreadId()):
            return int(u32.ActivateKeyboardLayout(hkl, 0) or 0)
        return int(u32.SendMessageW(target, WM_INPUTLANGCHANGEREQUEST, 0, int(hkl)))

    def _live_target(self):
        if self.hwnd and u32.IsWindow(self.hwnd) and window_thread(self.hwnd) == self.thread:
            return self.hwnd
        for candidate in top_windows(visible_only=False):
            if window_thread(candidate) == self.thread:
                return candidate
        return None

    def _ascii_ready(self):
        typed_ime = self.info.get("ime_typed")
        if typed_ime is not None:
            return typed_ime["open"] == 0
        return self.english_id is not None and self.info.get("layout_typed") == self.english_id

    def __enter__(self):
        self.info = {"target": int(self.hwnd or 0), "thread": self.thread,
                     "layout_before": layout_id(self.before_layout),
                     "layout_typed": None, "layout_after": None,
                     "english_layout": self.english_id,
                     "ime_before": ime_state(self.hwnd),
                     "ime_typed": None, "ime_after": None,
                     "switched": False, "ascii": False, "restored": None}
        self.info["layout_switch"] = self._switch_layout(self.hwnd, self.english)
        if self.info["ime_before"] is not None:
            self.info["ime_typed"] = ime_set(self.hwnd, {
                "open": 0,
                "conversion": self.info["ime_before"]["conversion"] & ~IME_CMODE_NATIVE})
        self.info["layout_typed"] = layout_id(thread_layout(self.thread))
        self.info["switched"] = (self.info["layout_typed"] != self.info["layout_before"]
                                 or self.info["ime_typed"] != self.info["ime_before"])
        self.info["ascii"] = self._ascii_ready()
        if not self.info["ascii"]:
            self._restore()
            raise InputLayoutError(
                "the input of window %s (thread %s) cannot be switched to English, so nothing is"
                " typed: the English layout is %r, the layout measured %r, the IME before %r, the IME"
                " after closing it %r" % (self.hwnd, self.thread, self.english_id,
                                          self.info["layout_typed"], self.info["ime_before"],
                                          self.info["ime_typed"]))
        return self.info

    def _restore(self):
        target = self._live_target()
        self.info["layout_after"] = (layout_id(thread_layout(self.thread))
                                     if self.thread else None)
        if target is None:
            self.info["ime_after"] = None
            self.info["restored"] = None
            return
        if thread_layout(self.thread) != self.before_layout:
            self.info["layout_restore"] = self._switch_layout(target, self.before_layout)
        if self.info["ime_before"] is not None:
            self.info["ime_after"] = ime_set(target, self.info["ime_before"])
        self.info["layout_after"] = layout_id(thread_layout(self.thread))
        ime_ok = (self.info["ime_before"] is None
                  or (self.info["ime_after"] or {}).get("open")
                  == self.info["ime_before"]["open"])
        self.info["restored"] = (self.info["layout_after"] == self.info["layout_before"] and ime_ok)

    def __exit__(self, *exc):
        self._restore()
        return False


def screenshot_bmp(hwnd, path):
    """把窗口屏幕矩形抓成 BMP（物理像素），不依赖 Pillow。"""
    if not hwnd:
        return None
    u32.ShowWindow(hwnd, SW_SHOW)
    u32.SetForegroundWindow(hwnd)
    time.sleep(0.8)
    left, top, right, bottom = rect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None
    screen = g32.CreateDCW("DISPLAY", None, None, None)
    mem = g32.CreateCompatibleDC(screen)
    bitmap = g32.CreateCompatibleBitmap(screen, width, height)
    old = g32.SelectObject(mem, bitmap)
    try:
        if not g32.BitBlt(mem, 0, 0, width, height, screen, left, top, SRCCOPY):
            return None
        info = BITMAPINFOHEADER()
        info.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.biWidth = width
        info.biHeight = height          # 正数 = bottom-up，正是 BMP 要的顺序
        info.biPlanes = 1
        info.biBitCount = 24
        info.biCompression = 0          # BI_RGB
        stride = ((width * 3 + 3) // 4) * 4
        buf = ctypes.create_string_buffer(stride * height)
        if not g32.GetDIBits(mem, bitmap, 0, height, buf, ctypes.byref(info), DIB_RGB_COLORS):
            return None
        header = struct.pack("<2sIHHI", b"BM", 14 + 40 + len(buf), 0, 0, 14 + 40)
        header += struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(buf),
                              2835, 2835, 0, 0)
        with open(path, "wb") as handle:
            handle.write(header)
            handle.write(buf.raw)
        return path
    finally:
        g32.SelectObject(mem, old)
        g32.DeleteObject(bitmap)
        g32.DeleteDC(mem)
        g32.DeleteDC(screen)


def pack_dropfiles(paths):
    """WM_DROPFILES 的载荷：DROPFILES 头 + 双 NUL 结尾的宽路径表。"""
    blob = b"".join(os.path.abspath(str(p)).encode("utf-16-le") + b"\x00\x00"
                    for p in paths) + b"\x00\x00"
    # pFiles / pt / fNC / fWide；fWide=1 ⇒ 路径是 UTF-16
    return struct.pack("<Iiiii", 20, 0, 0, 0, 1) + blob


def responsive(hwnd, timeout_ms=2000):
    """句柄存在不等于能收消息，用带 ABORTIFHUNG 的 WM_NULL 探一下。"""
    res = ctypes.c_size_t(0)
    ok = u32.SendMessageTimeoutW(hwnd, 0, 0, None, 0x0002, int(timeout_ms), ctypes.byref(res))
    return bool(ok)


def send_dropfiles(hwnd, paths, attempts=6, pause=1.0):
    """载荷在自己的进程里分配，内核随消息 marshal；不依赖目标进程的可写内存。"""
    data = pack_dropfiles(paths)
    last = None
    for attempt in range(attempts):
        hmem = k32.GlobalAlloc(0x0042, len(data))      # GHND = GMEM_MOVEABLE | GMEM_ZEROINIT
        if not hmem:
            raise ctypes.WinError(ctypes.get_last_error())
        ptr = k32.GlobalLock(hmem)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(hmem)

        if post(hwnd, WM_DROPFILES, ctypes.c_size_t(hmem), 0):
            return hmem
        last = {"attempt": attempt + 1, "hwnd": int(hwnd or 0),
                "is_window": bool(u32.IsWindow(hwnd)), "last_error": ctypes.get_last_error(),
                "responsive": responsive(hwnd, 2000) if u32.IsWindow(hwnd) else False}
        time.sleep(pause)
    raise RuntimeError("WM_DROPFILES did not get into %s: %r (the other side has not come up yet / the window is gone; "
                       "the block is freed by the receiver, so every retry allocates again)" % (paths, last))


PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
PAGE_READWRITE = 0x04
_DIAG_ACCESS = (PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ | PROCESS_QUERY_INFORMATION)


def try_cross_process_alloc(pid, size=0x1000):
    """诊断：返回 {"ok", "address", "error", "last_error"}；拖放不依赖这个能力。"""
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k32.VirtualAllocEx.restype = ctypes.c_void_p
    k32.VirtualAllocEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, w.DWORD, w.DWORD]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.OpenProcess(_DIAG_ACCESS, False, int(pid))
    if not handle:
        return {"ok": False, "address": None, "error": "OpenProcess",
                "last_error": ctypes.get_last_error()}
    try:
        addr = k32.VirtualAllocEx(ctypes.c_void_p(handle), None, size,
                                  MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        if addr:
            return {"ok": True, "address": int(addr), "error": None, "last_error": 0}
        return {"ok": False, "address": None, "error": "VirtualAllocEx",
                "last_error": ctypes.get_last_error()}
    finally:
        k32.CloseHandle(ctypes.c_void_p(handle))

