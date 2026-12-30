#!/usr/bin/env bash
# Back up ALL per-user encrypted vaults to a restic repository.
#
# Requires RESTIC_REPOSITORY and RESTIC_PASSWORD in the environment (plus any
# S3/B2 credentials your repository needs). Vaults are already AES-256-GCM
# encrypted with each therapist's passphrase; restic adds offsite encryption.
#
# Example:
#   RESTIC_REPOSITORY=s3:https://eu-central-1.example.com/bunnypsych-backups \
#   RESTIC_PASSWORD=... ./deploy/backup.sh

set -euo pipefail

: "${RESTIC_REPOSITORY:?Set RESTIC_REPOSITORY}"
: "${RESTIC_PASSWORD:?Set RESTIC_PASSWORD}"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

docker compose --profile backup run --rm backup backup /vaults
docker compose --profile backup run --rm backup forget --keep-daily 7 --keep-weekly 4 --keep-monthly 12 --prune
