#!/usr/bin/env bash
# Backup di database e media (immagini, documenti, varianti).
#   Con Docker:   ./scripts/backup.sh
#   Senza Docker: MODE=locale DATABASE_URL=... MEDIA_ROOT=... ./scripts/backup.sh
# Conserva BACKUP_KEEP_DAYS giorni (predefinito 30). Pianificare con cron, es. ogni notte alle 02:15.
set -euo pipefail
cd "$(dirname "$0")/.."
# Legge una variabile da .env senza eseguirlo come script (i valori possono contenere spazi).
env_value() { { grep -E "^$1=" .env 2>/dev/null || true; } | tail -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//'; }
MODE="${MODE:-docker}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$BACKUP_DIR/$STAMP"
mkdir -p "$DEST"
umask 077

if [ "$MODE" = "docker" ]; then
  POSTGRES_USER="$(env_value POSTGRES_USER)"; POSTGRES_DB="$(env_value POSTGRES_DB)"
  docker compose exec -T db pg_dump -U "${POSTGRES_USER:-benedettine}" -Fc "${POSTGRES_DB:-benedettine}" > "$DEST/database.dump"
  docker compose run --rm -T --no-deps --entrypoint "" web tar -C /data -czf - media > "$DEST/media.tar.gz"
else
  : "${DATABASE_URL:?Impostare DATABASE_URL}" "${MEDIA_ROOT:?Impostare MEDIA_ROOT}"
  pg_dump -Fc "$DATABASE_URL" > "$DEST/database.dump"
  tar -C "$(dirname "$MEDIA_ROOT")" -czf "$DEST/media.tar.gz" "$(basename "$MEDIA_ROOT")"
fi

(cd "$DEST" && sha256sum database.dump media.tar.gz > SHA256SUMS)
echo "Backup completato: $DEST ($(du -sh "$DEST" | cut -f1))"
find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -mtime "+${BACKUP_KEEP_DAYS:-30}" -exec rm -rf {} +
