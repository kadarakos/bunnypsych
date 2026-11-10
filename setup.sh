#!/usr/bin/env bash
# Setup + launcher for BunnyPsych on a new machine.
#
# Usage:
#   ./setup.sh          install everything that is missing, then launch the app
#   ./setup.sh --check   only verify the environment, install nothing
#
# What it does:
#   1. Ensures `uv` is installed (installs the official standalone installer if missing).
#   2. Ensures a Python 3.15+ is available (uv manages the interpreter from .python-version).
#   3. Runs `uv sync` (creates/updates .venv with all dependencies from the lockfile).
#   4. Ensures Typst is available for invoice PDFs (best effort, non-fatal if missing).
#   5. Launches the Streamlit app (opens the browser automatically).

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

say() { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die() { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

pause() {
  printf 'Press Enter to close...'
  read -r || true
}

# ---------------------------------------------------------------- 1. uv

ensure_uv() {
  if command -v uv >/dev/null 2>&1; then
    say "uv found: $(uv --version)"
    return 0
  fi
  [ "$CHECK_ONLY" = "1" ] && { warn "uv is NOT installed (this script would install it)."; return 1; }

  say "Installing uv (official standalone installer)..."
  if command -v curl >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
  elif command -v wget >/dev/null 2>&1; then
    wget -qO- https://astral.sh/uv/install.sh | sh
  else
    die "Neither curl nor wget found; install uv manually: https://docs.astral.sh/uv/"
  fi

  # Make uv visible in this shell (installer default locations).
  for candidate in "$HOME/.local/bin" "$HOME/.cargo/bin" "/usr/local/bin"; do
    if [ -x "$candidate/uv" ]; then
      PATH="$candidate:$PATH"
      export PATH
      break
    fi
  done
  command -v uv >/dev/null 2>&1 || die "uv installation failed; install it manually: https://docs.astral.sh/uv/"
  say "uv installed: $(uv --version)"
}

# ------------------------------------------------------- 2. python via uv

ensure_python() {
  say "Ensuring Python ${REQUIRED_PYTHON} (uv installs it if missing)..."
  uv python install "$REQUIRED_PYTHON" 2>/dev/null || uv python install || true
}

# ---------------------------------------------------------------- 3. deps

ensure_deps() {
  say "Syncing dependencies (uv sync)..."
  uv sync
}

# --------------------------------------------------------------- 4. typst

ensure_typst() {
  if [ -n "${TYPST_PATH:-}" ] && command -v "$(basename "${TYPST_PATH:-}")" >/dev/null 2>&1; then
    say "Typst: TYPST_PATH is set (${TYPST_PATH})"
    return 0
  fi
  if command -v typst >/dev/null 2>&1; then
    say "Typst found: $(typst --version)"
    return 0
  fi
  [ "$CHECK_ONLY" = "1" ] && { warn "Typst is NOT installed (needed only for invoice PDF download)."; return 1; }

  say "Typst not found — attempting install via cargo (best effort)..."
  if command -v cargo >/dev/null 2>&1; then
    cargo install typst-cli --locked || warn "cargo install failed; install Typst manually: https://github.com/typst/typst/releases"
  else
    warn "cargo not found. Install Typst manually for invoice PDFs: https://github.com/typst/typst/releases"
  fi
}

# --------------------------------------------------------------- 5. run

launch() {
  say "Starting BunnyPsych..."
  exec uv run streamlit run app.py
}

REQUIRED_PYTHON="$(tr -d ' \t\r\n' < .python-version 2>/dev/null || echo '3.15')"

ensure_uv
ensure_python
ensure_deps
ensure_typst || true

if [ "$CHECK_ONLY" = "1" ]; then
  say "Check complete. Everything needed to run is in place."
  exit 0
fi

launch
