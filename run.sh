#!/bin/sh
# Start TraceDeck locally. Creates a virtualenv on first run.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
echo "TraceDeck flight recorder on http://127.0.0.1:5757"
exec .venv/bin/python app.py
