# HandMouse v1.7: move with your hand, click with a fist

Hold your hand up in front of the webcam and move it: the cursor follows.
**Make a fist to click.** That's the only gesture, chosen because a webcam can
recognise it reliably (see *Why a fist* below). HandMouse then **learns from
your use**, and other gestures can be added later on the same foundation.

```
run.bat          ← the one command. The first run sets everything up (a few minutes).
```

It runs entirely on your computer as a background program with a tray icon (a
blue hand). It **starts OFF**: **Ctrl+Alt+H** turns it on and off at any time.

---

## Versions

Numbering: the first version is v1.1 and each new version adds 0.1.

| Version | What it is |
|---|---|
| v1.1 | The original HandMouse: your hand moves the cursor, pinches click. |
| v1.2 | Trainable ASL letter alphabet with tap and hold slots, preloaded mouse set, shortcut bindings, letter guide. |
| v1.3 | Windows readable at Windows display scaling. |
| v1.4 | Fixed letter gestures never firing on real camera data. |
| v1.5 | The letter approach replaced by something simpler: the open hand moves the cursor, a fist is the mouse button, and the program learns from your use. |
| v1.6 | Adds the **Hand view** window: your live hand, the fist meter and what HandMouse is doing, kept open while you work. |
| **v1.7** | **This version.** Made for using it from a distance: 1080p camera by default, a **Camera area** you choose on a live preview (so a distant hand is still found), cursor speed that's the same near or far from the camera, and the cursor reaches **every monitor**. |

The folder stays `handmouse` across versions, so you can unzip over the old one.
v1.5 doesn't use the letter training from v1.2–v1.4: run **Fist setup** once.

## Quick start (Windows)

1. Python 3.12 from <https://www.python.org/downloads/> (tick "Add python.exe to PATH").
2. Allow camera access: **Settings → Privacy & security → Camera → Let desktop
   apps access your camera**. Unzip, then double-click **`run.bat`**. The first
   run installs the requirements and downloads the hand model once; that's the
   only network access it ever makes.
3. Tray icon (blue hand, bottom-right, maybe behind the **^** arrow) → right-click.
   If the camera is some distance away, start with **Camera area…** (see below).
4. **Fist setup…** (about 30 seconds, see below).
5. Press **Ctrl+Alt+H** and go.

`run.bat --console` shows a live log if something doesn't work.

## How to use it

| Do this | Effect |
|---|---|
| Move your open hand | The cursor follows. Slow movements are precise; fast ones cover distance (acceleration). |
| Quick fist, then open | **Click** |
| Two quick fists | **Double click** |
| Fist, hold it ~0.5 s, then move | **Drag**: the cursor follows the fist; open your hand to drop |
| Pull your hand out of the camera's view | Like lifting a mouse: the cursor stops. Bring your hand back anywhere and carry on from where the cursor is. |
| **Ctrl+Alt+H** | Hard on/off. Always works; turning off releases a held button. |
| **Ctrl+Alt+V** | Show / hide the **Hand view** window (see below) |
| **Ctrl+Alt+F** | "That click was wrong" (teaches it; see *Learning from use*) |
| **Ctrl+Alt+M** | "I made a fist and nothing happened" (same) |

The **status label** (top right) shows ON/OFF and a bar of how closed your hand
is, and says when the button is pressed or you're dragging.

### Hand view: watch what it sees while you work

Tray → **Show hand view**, or **Ctrl+Alt+V**, opens a small window that stays on
top while you use other apps:

* **your hand** as a skeleton (mirrored, like a mirror), coloured by what's happening;
* the **fist meter**: past the yellow line the cursor holds still, past the green
  line the button is pressed;
* one line saying what's happening: *Moving the cursor*, *Hand closing: cursor
  held still*, *FIST: button pressed*, *DRAGGING*, *Hand out of view*, or *OFF*;
* the camera frame rate.

It never takes keyboard focus, so you can keep typing in another app. Drag it
anywhere by its title bar; its position, and whether it was open, are
remembered. It's the quickest way to see *why* something happened, for example
whether a missed click never reached the green line. Like the setup screen, it
draws landmark points only: no camera image is shown or stored.

### Using it from a distance, with more than one monitor

HandMouse is designed for a camera that sees your hand from across the desk
while you work on another screen.

* **1080p by default.** The camera is asked for 1920×1080 in MJPG, the compressed
  mode most USB webcams need for 1080p at 30 fps; uncompressed 1080p often runs
  at only 5 fps. What the camera *actually* delivers is shown in the Hand view
  and the Camera area window. If it reports less, the camera doesn't support
  1080p in that mode.
* **Camera area** (tray → **Camera area…**). MediaPipe first *finds* your hand
  in a heavily shrunk copy of the picture, and from a distance your hand can be
  too small to find there. On a live preview (mirrored like a mirror; kept in
  memory only, never saved), drag a box around the space where your hand will
  move, with some margin. Only that part is searched, so your hand counts for
  more. The window shows your hand's size in the area: roughly **10% of its
  height or more is good**, under 5% calls for a tighter area or a closer camera.
  These thresholds are a rule of thumb, not a hard limit. **Whole frame** undoes it.
* **Same speed near or far.** Movement is measured in *hand-lengths* (wrist to
  knuckles, about 10 cm), not as a share of the picture. Moving your hand 10 cm
  moves the cursor the same distance whether you sit 50 cm or 2 m from the
  camera: about 320 px, plus acceleration for fast movements. Change it in
  Settings → *Cursor speed*.
* **Every monitor.** The cursor can travel across all your screens, including
  one to the left of or above the main one. For long trips, use a fast sweep
  (acceleration), or lift your hand out of view, bring it back and sweep again,
  like lifting a mouse.

### Keeping the click on target

Closing your hand naturally moves it a little. Three things stop that from
moving the cursor:
* The cursor follows your **palm base** (wrist and knuckles), which barely moves
  when your fingers fold.
* The cursor **freezes the moment your hand starts closing**, so the click lands
  where you were pointing. If no fist follows, it unfreezes after 0.4 s.
* After a click the cursor **stays put for a quarter second**, so opening your hand
  doesn't nudge it, and a double click hits the same spot.

## Why a fist

A fist is the most reliable gesture a webcam can recognise. All four fingers
fold, the biggest shape change a hand makes, and that holds at any wrist angle,
without depending on one fingertip being visible. It's also hard to make by
accident while moving the cursor. Its downside is the click jump above, which is
handled. A **pinch** (thumb to index) is quicker and less tiring, but from a webcam
the thumb often hides the index finger, so it's much less reliable. It's a good
candidate for gesture #2 once this one works well for you.

## Fist setup (about 30 seconds)

Each step waits for **Space** or **Ready**, counts down, then records 4 seconds:

1. **Relaxed hand, moving.** Your hand as it will be while moving the cursor,
   fingers loose, moving around slowly. This is the most important step: it's
   exactly what must *not* count as a fist.
2. **Open hand.** Fingers straight and spread.
3. **Fist**, then **relax**, then **fist again.** Two separate fists rather than one long one.

Then a **Try it** screen shows a live bar of how closed your hand is, with two
marks: past the **yellow** line the cursor holds still, past the **green** line
it's a click. It also reports the **gap** between your relaxed hand and your
fist. A large gap means reliable clicks; if it's small, it tells you. Make a few
fists and relax, then **Save** (or **Redo**).

## Learning from use

Setup records you being careful for a few seconds. Real use is different: your
hand gets tired, curls a little while moving, and makes quicker, sloppier fists.
So while you work, HandMouse keeps a **bank of what your hand actually does**
(numbers only):
* open-hand frames while you're moving the cursor (what *not* to treat as a fist);
* every fist that clicked;
* **near misses**: your hand started closing but never reached the fist line
  (possibly a missed click).

Your hotkey labels make it better. **Ctrl+Alt+F** marks the last fist as wrong, so
it's left out. **Ctrl+Alt+M** turns the last near miss into a real fist.

After a session or two, choose **Tune from my use…** in the tray. It proposes new
thresholds from the bank and shows the expected effect side by side, before you
apply anything:

| On your real use | Now | Tuned |
|---|---|---|
| Open-hand frames that freeze the cursor | … | … |
| Open-hand frames counted as a fist (accidental clicks) | … | … |
| Fists that would be missed | … | … |

These numbers come from the same data the tuning learned from, so they're
optimistic; the next session's summary shows the real effect. This is the
"trained through use" loop. A future gesture would work the same way: a
detector, a short setup, and a bank of real use.

## Settings (tray → Settings, stored in `data/settings.json`)

| Setting | Default | Notes |
|---|---|---|
| Fist sensitivity | 0.5 | Higher = a looser fist counts. Raise it if clicks are missed; lower it if relaxed hands click. |
| Fist must last | 100 ms | Raise it if passing curls cause clicks. |
| Open hand needed to release | 80 ms | |
| Hold fist to drag | 450 ms | |
| Cursor speed | 320 | Pixels per hand-length (~10 cm) moved, the same at any distance. |
| Acceleration | 1.5 | Extra speed for fast movements. |
| Smoothing when still / responsiveness | 1.0 / 0.02 | One Euro filter: smooth when still, responsive when moving. |
| Cursor stays put after a click | 250 ms | |
| Camera mirrored | off | Turn on if moving your hand right moves the cursor left. |
| Camera size / format | 1920×1080 / MJPG | `camera_width`, `camera_height`, `camera_fourcc` in `data/settings.json`. |
| Camera area | whole frame | Set it in **Camera area…** (stored as `camera_zone`). |

## Data logging

Every run creates `data/sessions/<date_time>/` (same layout as GazeMouse, so the
two can be compared):

| File | Contents |
|---|---|
| `hand_samples.csv` | Every frame: openness, fist score, fist?, cursor frozen?, palm position, cursor, state |
| `gestures.csv` | Every fist (tap = click, hold = drag) and every near miss, with duration and peak |
| `actions.csv` | Every press / drag start / release, with cursor position |
| `labels.csv` | Your Ctrl+Alt+F / Ctrl+Alt+M labels |
| `events.csv` | On/off, setup, tuning |
| `fist_setup_N.json`, `tuning_N.json`, `fist_tuned_N.json` | Setup recordings and thresholds, tuning proposals |

No camera images are ever written; the live view in setup is drawn from the 21
hand landmark points.

```
.venv\Scripts\python summarize_session.py            # latest session
```

This reports tracking quality, your open and fist levels in that session, clicks,
drags, near misses, and precision from your labels.

## Privacy and offline

`setup_model.py` is the only code that uses the network. At startup, a network
guard blocks every connection to anything other than this computer. For an
OS-level guarantee, add a Windows Firewall rule blocking
`.venv\Scripts\pythonw.exe` (the GazeMouse README shows the command).

## Code map (read in this order)

```
handmouse/
  features.py       hand landmarks -> openness (how far fingertips reach vs knuckles; size/rotation-free)
  fist.py           personal calibration -> fist score + thresholds (onset / close / release)
  recognizer.py     fist frames -> press / hold (drag) / release, ignoring flickers
  learning.py       the bank of real use, labels, and "tune from my use"
  engine.py         the pipeline: palm -> cursor, fist -> button (no UI code)
  filters.py        One Euro filter for the cursor
  output.py, tracker.py, logger.py, hotkeys.py, netguard.py, platform_win.py
  ui/               camera area, setup with live meter, hand view, tuning, settings, status label, tray
summarize_session.py
tests/              29 tests with a synthetic hand that changes smoothly frame to frame, like a real camera
```

Run the tests: `.venv\Scripts\pip install pytest` then `.venv\Scripts\python -m pytest tests -q`.

## What was tested, and what needs your camera

**Tested here** (Python 3.12 and 3.13, synthetic hand):
* Openness falls as the hand closes and ignores hand size and rotation; the
  calibration places thresholds between your relaxed hand and your fist, and
  rejects a "fist" that isn't one.
* End to end: OFF by default; cursor direction; a fist clicks where the hand was
  pointing, even when closing shifts the palm; two quick fists click the same
  spot; a held fist drags; no tiny drags during clicks; a relaxed moving hand
  never clicks; a half-closed hand unfreezes; safety releases (hotkey, hand leaving).
* **Lifting your hand out of view and bringing it back elsewhere doesn't move the
  cursor**, nor does switching on with your hand somewhere new. Both were real
  bugs, found and fixed while finishing v1.5.
* Learning: labels and near misses reach the bank, and tuning follows real use.
  The full UI (setup, try-it meter, live clicks and drags, tuning, settings) under
  a virtual display.
* Hand view (v1.6): its status line follows the engine (off, moving, closing,
  pressed, dragging, hand out of view), and hiding and showing it keeps its position.
* Distance and monitors (v1.7): the same arm movement moves the cursor 300 px
  close up and 299 px at twice the distance; the cursor reaches a monitor to the
  left of the main one and stops at the desktop's edge; camera-area coordinates map
  back to the full frame; older settings move to 1080p. The Camera area window was
  checked with a simulated far-away hand: 6% of the whole frame ("small"), 14% of
  the chosen area ("good").

**Needs your machine:** your 1080p camera (whether it gives 1080p at 30 fps in
MJPG), how far away your hand is still found, the multi-monitor range on Windows,
MediaPipe on your real hand, how big *your* relaxed-to-fist
gap is (the setup tells you), the cursor feel (speed and acceleration are in
Settings), and the Windows specifics.

## Troubleshooting

| Problem | Try |
|---|---|
| Nothing happens | Open the **Hand view** (Ctrl+Alt+V) to see what it sees. The label must say **ON** (Ctrl+Alt+H). Run **Fist setup** first. Is your hand in view? The label shows the bar moving. |
| Clicks missed | Make fuller fists, or raise **Fist sensitivity**. Press Ctrl+Alt+M when it happens, then use **Tune from my use**. |
| Moving hand clicks / freezes | Redo setup with a natural, moving relaxed hand; lower **Fist sensitivity**; label with Ctrl+Alt+F and tune. |
| Cursor too slow, fast or jittery | Settings: speed, acceleration, smoothing. |
| Hand not found from a distance | Tray → **Camera area…**: draw a tighter box around where your hand works. More light on your hand helps too. |
| Camera isn't 1080p, or is slow | Check the camera line in the Hand view. Some cameras need `camera_fourcc` set to `""` (their default), or don't do 1080p. |
| Can't reach the second monitor | Make one fast sweep (acceleration), or lift your hand out of view and sweep again. |
| Cursor moves the wrong way left/right | Tick *My camera shows a mirror image*. |
| App doesn't start | It may already be running (tray icon). Otherwise `run.bat --console` shows the error. |

App log: `data/handmouse.log`.
