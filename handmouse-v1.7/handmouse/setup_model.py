"""
One-time download of the MediaPipe Hand Landmarker model (~7.5 MB).

This is the ONLY network access HandMouse ever makes, and it happens here,
before the app starts. The app itself blocks all connections (netguard.py).
If you'd rather download by hand, save the file from MODEL_URL to
models/hand_landmarker.task and this script will do nothing.
"""
import sys
import urllib.request
from pathlib import Path

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
DEST = Path(__file__).resolve().parent / "models" / "hand_landmarker.task"


def main():
    if DEST.exists() and DEST.stat().st_size > 1_000_000:
        return 0
    DEST.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading hand model (one time only)\n  {MODEL_URL}")
    tmp = DEST.with_suffix(".part")
    try:
        urllib.request.urlretrieve(MODEL_URL, tmp)
    except Exception as exc:
        print(f"\nDownload failed: {exc}\nDownload it manually from the URL above and save it as\n  {DEST}")
        return 1
    if tmp.stat().st_size < 1_000_000:
        print("Downloaded file is too small; something went wrong.")
        return 1
    tmp.replace(DEST)
    print(f"Saved to {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
