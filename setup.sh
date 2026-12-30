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
#   4. Ensures Typst is available for invoice PDFs (downloads the official release
#      binary into ~/.local/bin; best effort, non-fatal if missing).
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

TYPST_INSTALL_DIR="${HOME}/.local/bin"

typst_ready() {
  if [ -n "${TYPST_PATH:-}" ] && [ -x "$TYPST_PATH" ]; then
    say "Typst: TYPST_PATH is set (${TYPST_PATH})"
    return 0
  fi
  if [ -x "$TYPST_INSTALL_DIR/typst" ] || [ -x "$TYPST_INSTALL_DIR/typst.exe" ]; then
    local bin
    bin="$TYPST_INSTALL_DIR/typst"
    [ -x "$bin" ] || bin="$TYPST_INSTALL_DIR/typst.exe"
    PATH="$TYPST_INSTALL_DIR:$PATH"
    export PATH
    if command -v cygpath >/dev/null 2>&1; then
      TYPST_PATH="$(cygpath -w "$bin")"
    else
      TYPST_PATH="$bin"
    fi
    export TYPST_PATH
    say "Typst found: $("$bin" --version) (${TYPST_PATH})"
    return 0
  fi
  if command -v typst >/dev/null 2>&1; then
    TYPST_PATH="$(command -v typst)"
    export TYPST_PATH
    say "Typst found: $(typst --version)"
    return 0
  fi
  return 1
}

typst_target() {
  local os arch
  os="$(uname -s)"
  arch="$(uname -m)"
  case "$os" in
    Linux)
      case "$arch" in
        x86_64|amd64) echo "typst-x86_64-unknown-linux-musl"; return 0 ;;
        aarch64|arm64) echo "typst-aarch64-unknown-linux-musl"; return 0 ;;
        armv7l) echo "typst-armv7-unknown-linux-musleabi"; return 0 ;;
      esac ;;
    Darwin)
      case "$arch" in
        x86_64) echo "typst-x86_64-apple-darwin"; return 0 ;;
        arm64|aarch64) echo "typst-aarch64-apple-darwin"; return 0 ;;
      esac ;;
    MINGW*|MSYS*|CYGWIN*)
      case "$arch" in
        x86_64) echo "typst-x86_64-pc-windows-msvc"; return 0 ;;
        aarch64|arm64) echo "typst-aarch64-pc-windows-msvc"; return 0 ;;
      esac ;;
  esac
  return 1
}

install_typst_release() {
  local target ext url tmpdir archive extracted dest
  target="$(typst_target || true)"
  if [ -z "$target" ]; then
    warn "Unsupported platform for automatic Typst install: $(uname -s) $(uname -m)"
    return 1
  fi
  case "$target" in
    *windows*) ext="zip" ;;
    *) ext="tar.xz" ;;
  esac
  url="https://github.com/typst/typst/releases/latest/download/${target}.${ext}"
  say "Installing Typst from official release (${target})..."

  tmpdir="$(mktemp -d)"
  archive="$tmpdir/typst.$ext"
  if command -v curl >/dev/null 2>&1; then
    curl -fLsS --retry 2 -o "$archive" "$url" || { rm -rf "$tmpdir"; warn "Typst download failed: $url"; return 1; }
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$archive" "$url" || { rm -rf "$tmpdir"; warn "Typst download failed: $url"; return 1; }
  else
    rm -rf "$tmpdir"
    warn "Neither curl nor wget found; cannot download Typst."
    return 1
  fi

  case "$ext" in
    tar.xz)
      tar -xf "$archive" -C "$tmpdir" || { rm -rf "$tmpdir"; warn "Could not extract Typst archive."; return 1; }
      extracted="$(find "$tmpdir" -type f -name typst -print -quit)"
      ;;
    zip)
      command -v unzip >/dev/null 2>&1 || { rm -rf "$tmpdir"; warn "unzip not found; cannot extract Typst zip."; return 1; }
      unzip -q -o "$archive" -d "$tmpdir" || { rm -rf "$tmpdir"; warn "Could not extract Typst zip."; return 1; }
      extracted="$(find "$tmpdir" -type f -name typst.exe -print -quit)"
      ;;
  esac
  if [ -z "$extracted" ] || [ ! -f "$extracted" ]; then
    rm -rf "$tmpdir"
    warn "Typst binary not found in downloaded archive."
    return 1
  fi

  mkdir -p "$TYPST_INSTALL_DIR"
  dest="$TYPST_INSTALL_DIR/$(basename "$extracted")"
  cp "$extracted" "$dest" && chmod +x "$dest" || { rm -rf "$tmpdir"; warn "Could not install Typst into $TYPST_INSTALL_DIR"; return 1; }
  rm -rf "$tmpdir"

  PATH="$TYPST_INSTALL_DIR:$PATH"
  export PATH
  if command -v cygpath >/dev/null 2>&1; then
    TYPST_PATH="$(cygpath -w "$dest")"
  else
    TYPST_PATH="$dest"
  fi
  export TYPST_PATH
  say "Typst installed: $("$dest" --version) (${TYPST_PATH})"
}

ensure_typst() {
  if typst_ready; then
    return 0
  fi
  [ "$CHECK_ONLY" = "1" ] && { warn "Typst is NOT installed (needed only for invoice PDF download)."; return 1; }

  if install_typst_release; then
    return 0
  fi

  say "Trying cargo install typst-cli as a fallback..."
  if command -v cargo >/dev/null 2>&1; then
    cargo install typst-cli --locked && return 0
  fi
  warn "Typst could not be installed automatically. Install it manually for invoice PDFs: https://github.com/typst/typst/releases"
  return 1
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
