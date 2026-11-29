#!/usr/bin/env bash
# macOS / Linux launcher (untested on macOS: see README). Usage: ./run.sh [--console]
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  PY=$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt
fi
[ -f models/hand_landmarker.task ] || .venv/bin/python setup_model.py
exec .venv/bin/python -m handmouse "$@"
