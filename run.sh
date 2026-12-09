#!/usr/bin/env bash
# One-click launcher for macOS / Linux: creates a virtual env, installs deps, starts the app.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)
[ -d .venv ] || "$PY" -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
streamlit run app.py
