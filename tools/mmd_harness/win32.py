# -*- coding: utf-8 -*-
"""MMD 窗口 / 输入层的**唯一实现**：ctypes + user32 / kernel32 / gdi32。

不用 pywin32、不用 AutoHotkey（这台机器上都没有）。这一层只懂 Win32，不懂 MMD：
菜单命令、对话框流程、AVI 导出的步骤在 mmd.py / runner.py。

★ 两条现场事实写进了代码，别绕过 ★

1. **DPI 虚拟化**。本机显示缩放 2×。DPI-unaware 进程从 GetWindowRect 拿到的是**虚拟化坐标**
   （一半），而 SetCursorPos 与截屏都用**物理像素** ⇒ 每一次合成点击都落在目标的一半处，
   保存对话框永远不关。enable_dpi_awareness() 在 import 时执行；dpi_report() 把结果记进 run.json。
   完整的现场描述见 docs/agents/windows-pitfalls.md。

2. **归属检查**。真鼠标/键盘落到的是屏幕像素上任何一个窗口。一张桌面上可能有第二个 MMD
   （另一个 agent 的私有安装），所以 click_window() 点击之前先 WindowFromPoint 确认那个像素
   属于**我们的进程**（按 pid，不按窗口树 —— MMD 的对话框是顶层窗口，不是主窗口的子窗口）。

真的鼠标/键盘只允许在 desktop_lock.DesktopLock 持有期间使用（runner.py 负责拿锁）。
"""
import ctypes
import ctypes.wintypes as w
import os
import struct
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32", use_last_error=True)

# ------------------------------------------------------------------ constants
WM_SETTEXT = 0x000C
WM_GETTEXT = 0x000D
WM_GETTEXTLENGTH = 0x000E
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_DROPFILES = 0x0233
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
BM_CLICK = 0x00F5
CB_SETCURSEL = 0x014E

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
    """GetMenuItemInfoW 的入参（MIIM_STATE|MIIM_ID|MIIM_SUBMENU）。"""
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


# ------------------------------------------------------------------ prototypes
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


# ------------------------------------------------------------------ DPI
def enable_dpi_awareness():
    """必须在任何窗口调用之前跑一次。返回真正生效的那一种（记进 provenance）。

    顺序：PER_MONITOR_AWARE_V2（-4）-> SetProcessDPIAware() -> 都没成。
    """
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
    """给 run.json 的那一小块：分辨率和「我们自称 aware 的方式」。"""
    pt = w.POINT()
    u32.GetCursorPos(ctypes.byref(pt))
    return {"awareness": DPI_METHOD,
            "screen_px": [int(u32.GetSystemMetrics(SM_CXSCREEN)),
                          int(u32.GetSystemMetrics(SM_CYSCREEN))],
            "cursor_px": [int(pt.x), int(pt.y)]}


# ------------------------------------------------------------------ windows
def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def text(hwnd):
    """窗口标题（顶层窗口）。别的进程的**子控件**文本多半读不到，见 control_text_length()。"""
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
    """WM_GETTEXTLENGTH 是**不带指针**的消息 ⇒ 可以合法地读别的进程的控件文本。

    这就是「我到底有没有把字写进 MMD 的编辑框」唯一的直接判据（GetWindowTextW 读不到）。
    """
    return int(u32.SendMessageW(hwnd, WM_GETTEXTLENGTH, 0, None))


def post(hwnd, msg, wp=0, lp=0):
    return bool(u32.PostMessageW(hwnd, msg, wp, lp))


def send_timed(hwnd, msg, wp, lp, timeout_ms=4000):
    """带超时的跨进程 SendMessage。

    要发送指针（WM_SETTEXT）时用这个：内核会替我们把字符串 marshal 进目标进程，
    而 ABORTIFHUNG + 超时让我们不会卡在一个自己跑消息循环的对话框上。
    **Post** 一个带指针的 WM_SETTEXT 是错的：那会把我们地址空间的指针交给对方。
    """
    res = ctypes.c_size_t(0)
    return u32.SendMessageTimeoutW(hwnd, msg, wp, lp, 0x0002 | 0x0001, timeout_ms, ctypes.byref(res))


def bound_set_text(hwnd, s, timeout_ms=4000):
    """WM_SETTEXT（带超时）。

    ★ 只对**主窗口上的控件**用（帧号框 554 就是这样填的，实测能进）。**绝不要**
    用它去填 MMD **自己的对话框**：实测（票 08）WM_SETTEXT 确实写进去了
    （WM_GETTEXTLENGTH 0 -> 1），但按「确定」的那一刻 MMD 以 0xC0000094 死掉。
    见 docs/agents/windows-pitfalls.md。
    """
    return send_timed(hwnd, WM_SETTEXT, 0,
                      ctypes.cast(ctypes.c_wchar_p(s), ctypes.c_void_p).value, timeout_ms)


# ------------------------------------------------------------------ menu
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
    """整条菜单栏的文本转储 —— 菜单 id **只**能从活着的菜单栏上读，不许猜。

    tools/mmd_harness/__main__.py 的 menu 子命令打的就是它；mmd.MENU 那张表就是按它的
    输出登记的（CHS 版 v9.32 x64 + MMDBridge 1.2.4）。
    """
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
    """按命令 id 找菜单项（走每个下拉），返回 (text, state)。找不到 (None, None)。"""
    top = u32.GetMenu(hwnd)
    for i in range(u32.GetMenuItemCount(top)):
        sub = u32.GetSubMenu(top, i)
        if not sub:
            continue
        for item in menu_items(sub):
            if item["id"] == int(command_id):
                return item["text"], item["state"]
    return None, None


# ------------------------------------------------------------------ real input
def focus_window(hwnd, settle=0.4):
    """把 hwnd 提到前台（AttachThreadInput 绕过前台锁），返回是否真的成了。"""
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
    """那个（物理）像素现在是哪个窗口的？返回 (hwnd, pid, class)。"""
    h = u32.WindowFromPoint(w.POINT(int(x), int(y)))
    return h, (pid_of(h) if h else None), (class_name(h) if h else None)


def click_window(hwnd, pid=None, attempts=5):
    """点一个控件的中心，但**只在那个像素确实属于我们自己的进程时**才点。

    两个 agent 共用一张桌面时，SetCursorPos + 点击会落进前面那个 MMD 里。MMD 的对话框是
    顶层窗口（不是主窗口的子窗口），所以判据是**进程 id**，不是窗口树。
    """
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
    """打字。走的是系统输入法上下文：输入法在中文态时字符可能被换成全角。

    实测过（票 08）：文件名会歪成 C：、Users、… 那种，但流程能过。要判「打进去了没有」看
    control_text_length()，不要看 GetWindowText。
    """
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


def screenshot_bmp(hwnd, path):
    """把一个窗口的**屏幕矩形**抓成 BMP（物理像素）。

    为什么要图：GetWindowText 读不到别的进程的控件文本，所以「这个对话框到底显示了什么」
    只有一张图能直接回答。不用 Pillow：BitBlt + GetDIBits + 手写 BMP 头，全是 stdlib + ctypes。
    """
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


# ------------------------------------------------------------------ drag & drop
def pack_dropfiles(paths):
    """WM_DROPFILES 的载荷：DROPFILES 头 + 双 NUL 结尾的宽路径表。"""
    blob = b"".join(os.path.abspath(str(p)).encode("utf-16-le") + b"\x00\x00"
                    for p in paths) + b"\x00\x00"
    # pFiles / pt / fNC / fWide；fWide=1 ⇒ 路径是 UTF-16
    return struct.pack("<Iiiii", 20, 0, 0, 0, 1) + blob


def responsive(hwnd, timeout_ms=2000):
    """目标线程还在泵消息吗？（SendMessageTimeout(WM_NULL)，带 ABORTIFHUNG）

    ★ 为什么要问这一句 ★：窗口句柄**存在**不等于它已经准备好收消息。刚启动的 MMD 会先建出
    「Polygon Movie Maker」窗口，几百毫秒后才把消息循环 / D3D 跑起来；这时候投一条消息
    会**失败**（PostMessageW 返回 0），而且失败不带任何有用的 last-error。投递之前先问一句，
    失败时也拿它当「对方还没准备好」的判据。
    """
    res = ctypes.c_size_t(0)
    ok = u32.SendMessageTimeoutW(hwnd, 0, 0, None, 0x0002, int(timeout_ms), ctypes.byref(res))
    return bool(ok)


def send_dropfiles(hwnd, paths, attempts=6, pause=1.0):
    """合成一次真拖放：GlobalAlloc 在**我们**的进程里，PostMessage 交出去。

    不用 VirtualAllocEx 往 MMD 里写：MMD 在载入模型之后会**拒绝**跨进程分配
    （另一个 ticket 的私有安装上实测；本票没有重测，见 README 的「未验证」一节）。
    WM_DROPFILES 是内核替我们 marshal 的系统消息（wParam 是 HGLOBAL），所以这条路径不需要
    目标进程里有一块可写内存 —— 它也是把 .pmx / .vmd 交给 MMD 最稳的办法：
    主窗口带 WS_EX_ACCEPTFILES，而 205「ファイルを開く」只认 .pmm 工程文件。
    """
    data = pack_dropfiles(paths)
    last = None
    for attempt in range(attempts):
        hmem = k32.GlobalAlloc(0x0042, len(data))      # GHND = GMEM_MOVEABLE | GMEM_ZEROINIT
        if not hmem:
            raise ctypes.WinError(ctypes.get_last_error())
        ptr = k32.GlobalLock(hmem)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(hmem)
        # 块由**接收方**释放（DragFinish 是 shell 的契约），所以这里不再 GlobalFree。
        if post(hwnd, WM_DROPFILES, ctypes.c_size_t(hmem), 0):
            return hmem
        last = {"attempt": attempt + 1, "hwnd": int(hwnd or 0),
                "is_window": bool(u32.IsWindow(hwnd)), "last_error": ctypes.get_last_error(),
                "responsive": responsive(hwnd, 2000) if u32.IsWindow(hwnd) else False}
        time.sleep(pause)
    raise RuntimeError("WM_DROPFILES did not get into %s: %r (the other side has not come up yet / the window is gone; "
                       "the block is freed by the receiver, so every retry allocates again)" % (paths, last))


# ------------------------------------------------------------------ 诊断：跨进程分配
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
PAGE_READWRITE = 0x04
_DIAG_ACCESS = (PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ | PROCESS_QUERY_INFORMATION)


def try_cross_process_alloc(pid, size=0x1000):
    """能不能往那个进程里分配一块内存（VirtualAllocEx）？

    这是**诊断**，不是部署手段：另一个 ticket 在它自己的私有安装上实测「MMD 载入模型之后开始
    拒绝 VirtualAllocEx」，所以那边改成预先分配 + 复用。本 harness 的拖放走 WM_DROPFILES
    （内核替我们 marshal HGLOBAL），**不依赖**这个能力；但把这一刻的实测值记进 run.json，
    下一次就不必再靠传说。返回 {"ok":…, "address":…, "error":…, "last_error":…}。
    """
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

