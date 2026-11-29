"""HandMouse: your open hand moves the cursor, a fist clicks."""
# Version scheme: the first version is v1.1, each new version adds 0.1
# (v1.2, v1.3, ...). v1.1 = the original HandMouse (hand moves the cursor,
# pinches click); v1.2 = the trainable ASL-alphabet rebuild; v1.3 = readable
# tables and text at Windows display scaling; v1.4 = fixes gestures never
# firing on real camera data (the unknown-shape filter rejected everything);
# v1.5 = simpler design: the open hand moves the cursor, a fist clicks/drags,
# and it learns from your use; v1.6 = Hand view window (live hand, fist meter,
# current state) that can stay open while you work; v1.7 = 1080p, a camera
# area for using it from a distance, distance-independent cursor speed, and
# the cursor reaches every monitor.
__version__ = "1.7"
APP_NAME = f"HandMouse v{__version__}"
