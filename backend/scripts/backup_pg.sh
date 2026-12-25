#!/usr/bin/env bash
# Daily PostgreSQL backup script for Mac mini / Linux.
# Crontab: 0 4 * * * /Users/yezi/MeDay/backend/scripts/backup_pg.sh >> /var/log/meday-backup.log 2>&1
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$(dirname "$SCRIPT_DIR")/backups}"
mkdir -p "$BACKUP_DIR"

OUT_FILE="$BACKUP_DIR/meday_$(date +%F).dump"
docker exec meday-pg pg_dump -U meday -Fc meday > "$OUT_FILE"

# Keep last 30 days
find "$BACKUP_DIR" -name "meday_*.dump" -mtime +30 -delete
echo "[OK] Backup saved to $OUT_FILE"
