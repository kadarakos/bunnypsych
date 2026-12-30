#!/usr/bin/env bash
# Bring up the hosted, multi-user BunnyPsych stack (Caddy + Authelia + Redis + app).
#
# Usage:
#   ./deploy/deploy.sh            # create deploy/.env on first run, then start
#   ./deploy/deploy.sh --restart  # recreate containers after editing users.yml or .env

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

command -v docker >/dev/null 2>&1 || { echo "Docker is required: https://docs.docker.com/engine/install/" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required." >&2; exit 1; }

ENV_FILE="$DIR/.env"

random_hex() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    python3 -c 'import secrets; print(secrets.token_hex(32))'
  fi
}

if [ ! -f "$ENV_FILE" ]; then
  echo "First-time setup: creating deploy/.env (chmod 600, gitignored)."
  read -r -p "Domain for the app (e.g. invoices.example.com): " DOMAIN
  [ -n "$DOMAIN" ] || { echo "Domain is required." >&2; exit 1; }
  read -r -p "Google OAuth client ID [leave blank to enter later]: " CLIENT_ID
  read -r -s -p "Google OAuth client secret [leave blank to enter later]: " CLIENT_SECRET
  echo
  cat > "$ENV_FILE" <<EOF
DOMAIN=${DOMAIN}
AUTHELIA_JWT_SECRET=$(random_hex)
AUTHELIA_SESSION_SECRET=$(random_hex)
AUTHELIA_STORAGE_ENCRYPTION_KEY=$(random_hex)
AUTHELIA_IDENTITY_VALIDATION_RESET_PASSWORD_JWT_SECRET=$(random_hex)
BUNNYPSYCH_GOOGLE_CLIENT_ID=${CLIENT_ID}
BUNNYPSYCH_GOOGLE_CLIENT_SECRET=${CLIENT_SECRET}
EOF
  chmod 600 "$ENV_FILE"
  echo "Created $ENV_FILE"
else
  echo "Using existing $ENV_FILE"
fi

USERS_FILE="$DIR/authelia/users.yml"
if [ ! -f "$USERS_FILE" ]; then
  cp "$DIR/authelia/users.yml.example" "$USERS_FILE"
  chmod 600 "$USERS_FILE"
  echo "Created $USERS_FILE from users.yml.example (gitignored)."
fi

if [ "${1:-}" = "--restart" ]; then
  docker compose up -d --build --force-recreate
else
  docker compose up -d --build
fi

echo
echo "Stack started. Next steps:"
echo "  1. Point DNS for both the app domain and auth.<domain> to this server."
echo "  2. Create therapist accounts: see docs/hosted-deployment.md."
echo "  3. Register the Google OAuth redirect URI https://<domain>/ for your OAuth client."
