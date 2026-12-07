#!/usr/bin/env python3
"""打字前的输入切换：切到英文、认量到的状态、退出时按原样放回，并且第二次调用不改结果。"""
# SELF-TEST-MODULE: tools/mmd_harness/win32.py -- the input switch around real-key typing: it reaches English, verifies it, refuses loudly when it cannot, and puts the thread back
import ctypes
import ctypes.wintypes as w
import os
import sys
import unittest
import unittest.mock as mock

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

if os.name != "nt":
    raise unittest.SkipTest("the input switch is a Win32 keyboard layout: its win32 layer loads user32 and"
                            " kernel32, which only exist on Windows")

from tools.mmd_harness import win32 as W  # noqa: E402

COLD_START = [0]


def probe_window():
    """本线程的一个隐藏窗口：布局与 IME 都是线程的属性，切换和还原都要有个自己的窗口当靶子。"""
    W.u32.CreateWindowExW.restype = w.HWND
    W.u32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      w.HWND, w.HMENU, w.HINSTANCE, ctypes.c_void_p]
    W.u32.DestroyWindow.argtypes = [w.HWND]
    return W.u32.CreateWindowExW(0, "STATIC", "mmd-harness-input-probe", 0, 0, 0, 0, 0,
                                 None, None, None, None)


class TheTypingSwitchTest(unittest.TestCase):

    def setUp(self):
        english = W.english_layout()
        if not english:
            self.skipTest(
                "no English keyboard layout on this machine: the loaded layouts are %r and"
                " LoadKeyboardLayoutW(%r) returned 0. Add one first (Settings > Time & language >"
                " Language > Add a language > English (United States)), then rerun"
                % ([W.layout_id(hkl) for hkl in W.layouts()], W.KLID_ENGLISH))
        self.english = W.layout_id(english)
        self.window = probe_window()
        if not self.window:
            self.skipTest("could not create a probe window in this thread (last_error=%d)"
                          % ctypes.get_last_error())
        self.thread = W.window_thread(self.window)

    def tearDown(self):
        if getattr(self, "window", None):
            W.u32.DestroyWindow(self.window)

    def layout(self):
        return W.layout_id(W.thread_layout(self.thread))

    def test_the_switch_reaches_english_and_puts_the_thread_back(self):
        before = self.layout()
        with W.english_input(self.window) as info:
            self.assertTrue(info["ascii"], info)
            self.assertEqual(info["layout_before"], before, info)
            if info["ime_typed"] is None:
                self.assertEqual(info["layout_typed"], self.english,
                                 "no IME on this thread, so the layout itself has to be English: %r" % (info,))
            else:
                self.assertEqual(info["ime_typed"]["open"], 0, info)
        self.assertTrue(info["restored"], info)
        self.assertEqual(info["layout_after"], before, info)
        self.assertEqual(self.layout(), before)
        if info["ime_before"] is not None:
            self.assertEqual((info["ime_after"] or {}).get("open"), info["ime_before"]["open"], info)

    def test_a_second_switch_starts_where_the_first_one_left(self):
        before = self.layout()
        with W.english_input(self.window) as first:
            pass
        with W.english_input(self.window) as second:
            self.assertEqual(second["layout_before"], before)
            self.assertTrue(second["ascii"], second)
        self.assertTrue(first["restored"] and second["restored"], (first, second))
        self.assertEqual(self.layout(), before)

    def test_a_nested_switch_does_not_hand_the_outer_one_a_foreign_state(self):
        before = self.layout()
        with W.english_input(self.window) as outer:
            with W.english_input(self.window) as inner:
                self.assertTrue(inner["ascii"], inner)
            self.assertEqual(outer["layout_before"], before)
        self.assertTrue(outer["restored"], outer)
        self.assertEqual(self.layout(), before)

    def test_it_refuses_to_type_when_the_input_cannot_be_switched(self):
        before = self.layout()
        with mock.patch.object(W, "english_layout", lambda: 0), \
                mock.patch.object(W, "ime_state", lambda hwnd: None), \
                mock.patch.object(W, "ime_set", lambda hwnd, state: None):
            with self.assertRaises(W.InputLayoutError) as raised:
                with W.english_input(self.window):
                    self.fail("the helper must not hand out a window it could not make English")
        message = str(raised.exception)
        self.assertIn("cannot be switched to English", message)
        self.assertIn("nothing is typed", message)
        self.assertEqual(self.layout(), before)


if __name__ == "__main__":
    unittest.main()
