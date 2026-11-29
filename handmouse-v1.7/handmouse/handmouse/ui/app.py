"""
Application shell: Tk main loop, tray menu, global hotkeys, saving and
loading. Threads: Tk (main, all windows) · tracker (camera) · pynput (hotkeys)
· pystray (tray). Other threads never touch Tk; they queue callables on self.q.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox

from .. import APP_NAME, config
from ..platform_win import IS_WIN
from .camera_area import CameraAreaWindow
from .hand_view import HandView
from .overlay import Overlay
from .settings_window import SettingsWindow
from .setup_window import FistSetupWindow
from .tuning_window import TuningWindow

log = logging.getLogger(__name__)
BANK_SAVE_MS = 60_000


class App:
    def __init__(self, root, settings, engine, tracker, logger, screen_w, screen_h):
        self.root, self.settings, self.engine = root, settings, engine
        self.tracker, self.logger = tracker, logger
        self.screen_w, self.screen_h = screen_w, screen_h
        self.q: queue.Queue = queue.Queue()
        self._json_counter: dict = {}
        self.overlay = Overlay(root, settings, screen_w)
        self.icon = self._kb = None
        root.report_callback_exception = self._on_tk_error

    def _on_tk_error(self, exc_type, exc, tb):
        log.error("UI error", exc_info=(exc_type, exc, tb))
        messagebox.showerror("HandMouse", f"Something went wrong:\n\n{exc_type.__name__}: {exc}\n\n"
                             f"Details are in {config.APP_LOG_PATH}")

    # ------------------------------------------------------------------ run
    def run(self):
        self._start_hotkeys()
        self._start_tray()
        self.tracker.start()
        self.root.after(30, self._poll)
        self.root.after(1500, self._check_tracker)
        self.root.after(BANK_SAVE_MS, self._save_bank_periodically)
        if self.engine.cal is None:
            self.root.after(800, self.welcome)
        if self.settings.hand_view_visible:          # it was open last time
            self.root.after(600, self.show_hand_view)
        self.root.mainloop()

    # ------------------------------------------------------------ hand view
    hand_view = None

    def show_hand_view(self):
        if self.hand_view is None:
            self.hand_view = HandView(self)
        self.settings.hand_view_visible = True
        self.apply_settings()

    def toggle_hand_view(self):
        if self.hand_view is None:
            self.show_hand_view()
        else:
            self.hand_view.close()

    def post(self, fn):
        self.q.put(fn)

    def _poll(self):
        try:
            while True:
                fn = self.q.get_nowait()
                try:
                    fn()
                except Exception:
                    log.exception("UI task failed")
        except queue.Empty:
            pass
        self.overlay.update(self.engine.snapshot())
        self.root.after(30, self._poll)

    def _check_tracker(self):
        if self.tracker.error:
            messagebox.showerror("HandMouse", f"Camera/tracker problem:\n\n{self.tracker.error}")
            return self.quit()
        if not self.tracker.is_alive():
            messagebox.showerror("HandMouse", f"The camera thread stopped. See {config.APP_LOG_PATH}")
            return self.quit()
        self.root.after(2000, self._check_tracker)

    def _save_bank_periodically(self):
        self.save_bank()
        self.root.after(BANK_SAVE_MS, self._save_bank_periodically)

    def _start_hotkeys(self):
        from ..hotkeys import HotkeyListener
        s, e = self.settings, self.engine
        self._kb = HotkeyListener({
            s.hotkey_toggle: e.on_hotkey_toggle,
            s.hotkey_mark_false: lambda: e.on_label("false_click"),
            s.hotkey_mark_missed: lambda: e.on_label("missed_fist"),
            # hotkeys run on another thread: hand the window work to the Tk thread
            s.hotkey_hand_view: lambda: self.post(self.toggle_hand_view),
        })
        self._kb.start()

    def _start_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
        except Exception:
            log.warning("pystray not available; no tray icon")
            return
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i, h in enumerate((34, 44, 46, 42, 30)):          # a simple hand
            x = 10 + i * 10
            d.rounded_rectangle((x, 58 - h, x + 7, 58), radius=3, fill="#1E88E5")
        d.rectangle((10, 40, 54, 58), fill="#1E88E5")
        M = pystray.MenuItem
        menu = pystray.Menu(
            M(lambda i: f"Turn {'OFF' if self.engine.state != 'off' else 'ON'}  (Ctrl+Alt+H)",
              lambda: self.engine.on_hotkey_toggle(), default=True),
            pystray.Menu.SEPARATOR,
            M("Show hand view  (Ctrl+Alt+V)", lambda: self.post(self.toggle_hand_view),
              checked=lambda i: self.hand_view is not None),
            M("Camera area…", lambda: self.post(lambda: CameraAreaWindow(self))),
            M("Fist setup…", lambda: self.post(lambda: FistSetupWindow(self))),
            M("Tune from my use…", lambda: self.post(lambda: TuningWindow(self))),
            M("Settings…", lambda: self.post(lambda: SettingsWindow(self))),
            M("Open session logs", lambda: self.post(self.open_logs)),
            pystray.Menu.SEPARATOR,
            M("Quit", lambda: self.post(self.quit)),
        )
        self.icon = pystray.Icon("HandMouse", img, APP_NAME, menu)
        if hasattr(self.icon, "run_detached"):
            self.icon.run_detached()
        else:
            import threading
            threading.Thread(target=self.icon.run, daemon=True).start()

    # -------------------------------------------------------------- actions
    def welcome(self):
        top = tk.Toplevel(self.root)
        top.title(f"Welcome to {APP_NAME}")
        top.attributes("-topmost", True)
        tk.Label(top, justify="left", padx=20, pady=16, font=("Segoe UI", 11), text=(
            f"{APP_NAME}: move your open hand to move the cursor, make a fist to click.\n\n"
            "  • Quick fist = click; two quick fists = double click\n"
            "  • Hold the fist = drag (open your hand to drop)\n"
            "  • Take your hand out of view to stop moving the cursor\n\n"
            "It lives in the tray (hand icon) and starts OFF: Ctrl+Alt+H turns it on and off.\n"
            "First, a 2-minute Fist setup so it learns your hand.")).pack()
        f = tk.Frame(top); f.pack(pady=(0, 14))
        tk.Button(f, text="Fist setup now", command=lambda: (top.destroy(), FistSetupWindow(self))
                  ).pack(side="left", padx=6)
        tk.Button(f, text="Later", command=top.destroy).pack(side="left", padx=6)

    def apply_settings(self):
        self.engine.apply_settings(self.settings)
        self.settings.save()

    def log_json(self, kind, obj, name=None):
        if name is None:
            n = self._json_counter.get(kind, 0) + 1
            self._json_counter[kind] = n
            name = f"{kind}_{n}"
        self.logger.write_json(name, obj)
        return name

    def save_calibration(self, cal, extra=None):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        config.FIST_CAL_PATH.write_text(json.dumps(cal.to_dict(), indent=2), encoding="utf-8")
        self.engine.set_calibration(cal)
        self.log_json("fist_setup" if cal.source == "setup" else "fist_tuned",
                      {"calibration": cal.to_dict(),
                       "thresholds": cal.thresholds(self.settings.sensitivity), **(extra or {})})

    def save_bank(self):
        with self.engine.lock:
            self.engine.bank.save(config.USAGE_BANK_PATH)

    def open_logs(self):
        path = str(self.logger.dir)
        if IS_WIN:
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])

    def quit(self):
        try:
            with self.engine.lock:
                if self.engine.state != "off":
                    self.engine.on_hotkey_toggle()     # releases a held button
            self.save_bank()
            if self.hand_view is not None:          # remember where it was, and that it was open
                self.hand_view.remember_position()
                self.settings.save()
        finally:
            self.tracker.stop()
            if self._kb:
                self._kb.stop()
            if self.icon:
                self.icon.stop()
            self.logger.close()
            self.root.quit()
