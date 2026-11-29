"""
Global hotkeys that work reliably on Windows.

pynput's built-in GlobalHotKeys matches on the key's *character*. On Windows,
holding Ctrl turns 'g' into the control character '\\x07', so Ctrl+Alt+G can
silently fail to match. The off switch must never fail, so we match on the
virtual-key code instead (on Windows, letters/digits have vk == ord('A'..'Z')).
"""
from __future__ import annotations

import sys

MODS = {"ctrl", "alt", "shift", "cmd"}


def parse(combo: str) -> tuple[frozenset, str]:
    """'<ctrl>+<alt>+g' -> ({'ctrl','alt'}, 'g')"""
    mods, key = set(), None
    for part in combo.lower().split("+"):
        part = part.strip().strip("<>")
        if part in MODS:
            mods.add(part)
        else:
            key = part
    if not key:
        raise ValueError(f"hotkey needs a non-modifier key: {combo!r}")
    return frozenset(mods), key


def _mod_name(key) -> str | None:
    name = getattr(key, "name", None) or ""
    for m in MODS:
        if name == m or name.startswith(m + "_"):     # ctrl_l, alt_gr, shift_r, cmd_l ...
            return m
    return None


def _key_name(key) -> str | None:
    vk = getattr(key, "vk", None)
    if sys.platform == "win32" and vk is not None and (0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A):
        return chr(vk).lower()
    ch = getattr(key, "char", None)
    if ch and ch.isprintable():
        return ch.lower()
    if vk is not None and (0x41 <= vk <= 0x5A or 0x61 <= vk <= 0x7A):   # X11 keysyms
        return chr(vk).lower()
    return getattr(key, "name", None)


class HotkeyListener:
    def __init__(self, bindings: dict):
        """bindings: {'<ctrl>+<alt>+g': callback, ...}"""
        self.bindings = {parse(k): v for k, v in bindings.items()}
        self.down: set[str] = set()
        self._listener = None

    # Separated from pynput so it can be unit-tested.
    def press(self, key):
        m = _mod_name(key)
        if m:
            self.down.add(m)
            return
        name = _key_name(key)
        for (mods, k), cb in self.bindings.items():
            if name == k and mods <= self.down and (self.down - mods) <= {"shift"}:
                cb()

    def release(self, key):
        m = _mod_name(key)
        if m:
            self.down.discard(m)

    def start(self):
        from pynput import keyboard
        self._listener = keyboard.Listener(on_press=self.press, on_release=self.release)
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        if self._listener:
            self._listener.stop()
