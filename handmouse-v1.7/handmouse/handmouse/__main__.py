"""
Entry point:  python -m handmouse   (run.bat does this for you)

Order: DPI awareness first (before any window/coordinate), then the network
guard, then load settings, the fist calibration and the usage bank, then the UI.
"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import asdict


def main(argv=None):
    """Run the app. Any error during startup is logged AND shown in a dialog:
    under pythonw (no console) it would otherwise vanish silently."""
    try:
        return _main(argv)
    except SystemExit:
        raise
    except Exception as exc:
        import logging as _l
        _l.getLogger("handmouse").exception("startup failed")
        try:
            import tkinter as tk
            from tkinter import messagebox
            from . import config
            r = tk.Tk(); r.withdraw()
            messagebox.showerror("HandMouse could not start",
                                 f"{type(exc).__name__}: {exc}\n\nDetails: {config.APP_LOG_PATH}\n"
                                 "Tip: run.bat --console shows the full error.")
        except Exception:
            pass
        raise


def _main(argv=None):
    ap = argparse.ArgumentParser(prog="handmouse")
    ap.add_argument("--camera", type=int, help="camera index (default from settings)")
    ap.add_argument("--console", action="store_true", help="also log to the console")
    args = ap.parse_args(argv)

    from . import config, netguard, platform_win
    platform_win.set_dpi_aware()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handlers = [logging.FileHandler(config.APP_LOG_PATH, encoding="utf-8")]
    if args.console:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("handmouse")

    import tkinter as tk
    from tkinter import messagebox
    # Version-independent name: two different versions must not run at once either.
    if not platform_win.acquire_single_instance("HandMouse"):
        # A second copy can't get the camera (the first one holds it).
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo("HandMouse", "A copy of HandMouse is already running.\n\n"
                            "Use the hand icon in the tray (bottom-right, maybe behind the ^ arrow). "
                            "To restart it, choose Quit there first.")
        log.info("second instance refused")
        return 0
    if not config.MODEL_PATH.exists():
        r = tk.Tk(); r.withdraw()
        messagebox.showerror("HandMouse", f"Hand model not found:\n{config.MODEL_PATH}\n\n"
                             "Run run.bat once (it downloads the model), or python setup_model.py")
        return 1

    netguard.install()
    log.info("network guard installed; running offline")
    from . import APP_NAME, __version__
    log.info("%s starting", APP_NAME)

    import json
    from .engine import Engine
    from .fist import FistCalibration
    from .learning import UsageBank
    from .logger import SessionLogger
    from .output import PynputOutput
    from .tracker import Tracker
    from .ui.app import App

    settings = config.Settings.load()
    if args.camera is not None:
        settings.camera_index = args.camera
    root = tk.Tk(); root.withdraw()
    screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
    cal = None
    if config.FIST_CAL_PATH.exists():
        try:
            cal = FistCalibration.from_dict(json.loads(config.FIST_CAL_PATH.read_text()))
        except Exception:
            log.exception("could not load the fist calibration")
            messagebox.showwarning("HandMouse", "Your fist calibration could not be loaded. "
                                   "Run 'Fist setup' from the tray menu again.")
    bank = UsageBank.load(config.USAGE_BANK_PATH)
    desktop = platform_win.virtual_desktop(screen_w, screen_h)
    log.info("desktop (all monitors): %s", desktop)
    logger = SessionLogger(config.SESSIONS_DIR, {
        "version": __version__, "screen": [screen_w, screen_h], "desktop": list(desktop),
        "settings": asdict(settings),
        "calibration": cal.to_dict() if cal else None, "usage_bank": bank.stats()})
    engine = Engine(settings, PynputOutput(), logger, screen_w, screen_h, calibration=cal, bank=bank,
                    desktop=desktop)
    tracker = Tracker(config.MODEL_PATH, engine.on_sample, settings.camera_index,
                      settings.camera_width, settings.camera_height, settings.camera_fps,
                      fourcc=settings.camera_fourcc, zone=settings.camera_zone)
    App(root, settings, engine, tracker, logger, screen_w, screen_h).run()
    log.info("bye")
    return 0


if __name__ == "__main__":
    sys.exit(main())
