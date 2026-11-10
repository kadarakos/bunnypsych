#!/usr/bin/env bash
set -euo pipefail

# Launch BunnyPsych (Streamlit) and open it in your browser.
# Double-click: on some Linux desktops you may need to allow executing the file
# or choose "Run" / "Run in Terminal". You can also run: ./run.sh
#
# For a brand-new machine, prefer setup.sh: it installs uv/Python/deps first,
# then launches. This script assumes dependencies are already synced.

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required but not found. Run ./setup.sh once to install everything," >&2
  echo "or install uv manually: https://docs.astral.sh/uv/" >&2
  echo "Press Enter to close..." >&2
  read -r || true
  exit 1
fi

# Install/sync deps if needed, then run (opens browser by default).
uv sync
exec uv run streamlit run app.py

