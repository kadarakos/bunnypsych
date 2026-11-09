#!/usr/bin/env bash
set -euo pipefail

# Launch BunnyPsych (Streamlit) and open it in your browser.
# Double-click: on some Linux desktops you may need to allow executing the file
# or choose "Run" / "Run in Terminal". You can also run: ./run.sh

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required but not found. Install it: https://docs.astral.sh/uv/" >&2
  echo "Press Enter to close..." >&2
  read -r || true
  exit 1
fi

# Install/sync deps if needed, then run (opens browser by default).
uv sync
exec uv run streamlit run app.py
