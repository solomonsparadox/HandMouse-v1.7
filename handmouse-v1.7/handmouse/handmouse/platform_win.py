"""
Small Windows-specific helpers (no-ops elsewhere).

DPI awareness
-------------
With display scaling at e.g. 150 %, Windows lies to "unaware" programs about
coordinates: the screen looks smaller and the OS rescales everything. Then a
dot drawn at (1000, 500) and a cursor set to (1000, 500) can be in different
physical places, which silently ruins calibration. Declaring the process
"per-monitor DPI aware" first thing makes all coordinates real pixels.

Click-through overlays
----------------------
The blue gaze dot sits right where the cursor goes, so it would swallow your
clicks. WS_EX_TRANSPARENT tells Windows to pass mouse input through the
window to whatever is underneath.
"""
from __future__ import annotations

import sys

IS_WIN = sys.platform == "win32"


def set_dpi_aware() -> None:
    if not IS_WIN:
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # per-monitor aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def make_click_through(tk_window) -> bool:
    """Make a Tk toplevel ignore mouse input. Returns False if unsupported."""
    if not IS_WIN:
        return False
    import ctypes
    GWL_EXSTYLE = -20
    WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x00080000, 0x00000020
    WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x08000000
    tk_window.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(tk_window.winfo_id())
    style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ctypes.windll.user32.SetWindowLongW(
        hwnd, GWL_EXSTYLE,
        style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
    return True


def force_foreground(tk_window) -> None:
    """Give a window keyboard focus even though our process is in the background.

    Windows normally refuses SetForegroundWindow from a background process
    (here: a pythonw program started from a tray menu), so the window appears
    but your keypresses keep going to the previous app. Temporarily attaching
    our input queue to the current foreground window's thread is the standard
    workaround that makes the switch allowed.
    """
    if not IS_WIN:
        return
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetParent.restype = wintypes.HWND
    user32.GetForegroundWindow.restype = wintypes.HWND
    tk_window.update_idletasks()
    hwnd = user32.GetParent(tk_window.winfo_id())
    fg = user32.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = kernel32.GetCurrentThreadId()
    attached = bool(fg_thread and fg_thread != me and user32.AttachThreadInput(fg_thread, me, True))
    try:
        user32.ShowWindow(hwnd, 5)            # SW_SHOW
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(fg_thread, me, False)


_instance_handle = None


def acquire_single_instance(name: str) -> bool:
    """True if this is the only running copy. On Windows a named mutex is used:
    it disappears automatically when the process exits, even after a crash, so
    a stale lock can never block startup. Elsewhere always returns True."""
    global _instance_handle
    if not IS_WIN:
        return True
    import ctypes
    ERROR_ALREADY_EXISTS = 183
    _instance_handle = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\{name}")
    return ctypes.windll.kernel32.GetLastError() != ERROR_ALREADY_EXISTS


def make_no_activate(tk_window) -> bool:
    """Show a window without ever taking keyboard focus from the app you're
    typing in (WS_EX_NOACTIVATE). Unlike make_click_through it still receives
    the mouse, so you can drag it by its title bar."""
    if not IS_WIN:
        return False
    import ctypes
    GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = -20, 0x08000000, 0x00000080
    tk_window.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(tk_window.winfo_id())
    style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    return True


def virtual_desktop(screen_w: int, screen_h: int) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the area covering ALL monitors, in pixels.
    Monitors left of or above the main one have negative coordinates. Falls
    back to the main screen elsewhere or if Windows can't tell us."""
    if IS_WIN:
        try:
            import ctypes
            gsm = ctypes.windll.user32.GetSystemMetrics
            x, y, w, h = gsm(76), gsm(77), gsm(78), gsm(79)   # SM_X/Y/CX/CYVIRTUALSCREEN
            if w > 0 and h > 0:
                return x, y, x + w, y + h
        except Exception:
            pass
    return 0, 0, screen_w, screen_h
