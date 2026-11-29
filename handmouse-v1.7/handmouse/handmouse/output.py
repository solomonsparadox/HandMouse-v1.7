"""
The only place that touches the real mouse and keyboard, behind a small
interface so the engine can be tested with a fake that records actions.
(v1.5 only uses the mouse; keyboard output is kept for future gestures.)
"""
from __future__ import annotations

MODIFIER_NAMES = {"ctrl", "alt", "shift", "cmd", "win"}


def parse_keys(combo: str) -> tuple[list[str], str]:
    """'<ctrl>+<shift>+t' -> (['ctrl', 'shift'], 't'). Everything before the last
    '+' must be a modifier; named keys go in angle brackets: <tab> <enter> <f5>."""
    parts = [p.strip() for p in combo.split("+")]
    if not parts or any(not p for p in parts):
        raise ValueError(f"can't parse key combination {combo!r}")
    *mods, key = [p.strip("<>").lower() for p in parts]
    for m in mods:
        if m not in MODIFIER_NAMES:
            raise ValueError(f"{m!r} is not a modifier (use ctrl, alt, shift, win)")
    return ["cmd" if m == "win" else m for m in mods], ("cmd" if key == "win" else key)


class Output:
    def position(self) -> tuple[int, int]: ...
    def move(self, x: int, y: int) -> None: ...
    def click(self, button: str = "left", count: int = 1) -> None: ...
    def press(self, button: str = "left") -> None: ...
    def release(self, button: str = "left") -> None: ...
    def scroll(self, dy: int) -> None: ...
    def keys(self, combo: str) -> None: ...
    def type_text(self, text: str) -> None: ...


class PynputOutput(Output):
    def __init__(self):
        from pynput import keyboard, mouse
        self._m = mouse.Controller()
        self._k = keyboard.Controller()
        self._B = {"left": mouse.Button.left, "right": mouse.Button.right,
                   "middle": mouse.Button.middle}
        self._Key = keyboard.Key

    def position(self):
        x, y = self._m.position
        return int(x), int(y)

    def move(self, x, y):
        self._m.position = (int(x), int(y))

    def click(self, button="left", count=1):
        self._m.click(self._B[button], count)

    def press(self, button="left"):
        self._m.press(self._B[button])

    def release(self, button="left"):
        self._m.release(self._B[button])

    def scroll(self, dy):
        self._m.scroll(0, int(dy))

    def _key(self, name):
        if len(name) == 1:
            return name
        try:
            return getattr(self._Key, name)
        except AttributeError:
            raise ValueError(f"unknown key name: {name}")

    def keys(self, combo):
        mods, key = parse_keys(combo)
        mod_keys = [self._key(m) for m in mods]
        k = self._key(key)
        for m in mod_keys:
            self._k.press(m)
        try:
            self._k.press(k); self._k.release(k)
        finally:
            for m in reversed(mod_keys):
                self._k.release(m)

    def type_text(self, text):
        self._k.type(text)


class FakeOutput(Output):
    def __init__(self, x=500, y=500):
        self.pos = (x, y)
        self.actions: list[tuple] = []
        self.down: set[str] = set()

    def position(self):
        return self.pos

    def move(self, x, y):
        self.pos = (int(x), int(y))
        self.actions.append(("move", int(x), int(y)))

    def click(self, button="left", count=1):
        self.actions.append(("click", button, count, self.pos))

    def press(self, button="left"):
        self.down.add(button); self.actions.append(("press", button, self.pos))

    def release(self, button="left"):
        self.down.discard(button); self.actions.append(("release", button, self.pos))

    def scroll(self, dy):
        self.actions.append(("scroll", int(dy)))

    def keys(self, combo):
        parse_keys(combo)
        self.actions.append(("keys", combo))

    def type_text(self, text):
        self.actions.append(("text", text))

    def of(self, kind):
        return [a for a in self.actions if a[0] == kind]
