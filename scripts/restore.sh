#!/usr/bin/env bash
# Ripristino di database e media da una cartella creata da backup.sh.
#   Con Docker:   ./scripts/restore.sh backups/20270115-021500
#   Senza Docker: MODE=locale DATABASE_URL=... MEDIA_ROOT=... ./scripts/restore.sh <cartella>
# ATTENZIONE: sostituisce i dati attuali. Fermare sito e worker prima del ripristino.
set -euo pipefail
cd "$(dirname "$0")/.."
# Legge una variabile da .env senza eseguirlo come script (i valori possono contenere spazi).
env_value() { { grep -E "^$1=" .env 2>/dev/null || true; } | tail -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//'; }
SRC="${1:?Indicare la cartella del backup}"
MODE="${MODE:-docker}"
(cd "$SRC" && sha256sum -c SHA256SUMS)
# L'estensione btree_gist (vincolo sui periodi dei listini) appartiene all'amministratore
# del database: si escludono le sue voci e la si crea, se manca, prima del ripristino.
LIST="$(mktemp)"
trap 'rm -f "$LIST"' EXIT
pg_restore -l "$SRC/database.dump" | grep -v -E "EXTENSION|COMMENT - EXTENSION" > "$LIST"

if [ "$MODE" = "docker" ]; then
  POSTGRES_USER="$(env_value POSTGRES_USER)"; POSTGRES_DB="$(env_value POSTGRES_DB)"
  docker compose stop web worker
  docker compose exec -T db psql -U "${POSTGRES_USER:-benedettine}" -d "${POSTGRES_DB:-benedettine}" -c "CREATE EXTENSION IF NOT EXISTS btree_gist"
  docker compose cp "$LIST" db:/tmp/restore.list
  docker compose exec -T db pg_restore -U "${POSTGRES_USER:-benedettine}" -d "${POSTGRES_DB:-benedettine}" --clean --if-exists --no-owner -L /tmp/restore.list < "$SRC/database.dump"
  docker compose run --rm -T --no-deps --entrypoint "" web sh -c "rm -rf /data/media/* && tar -C /data -xzf -" < "$SRC/media.tar.gz"
  docker compose up -d web worker
else
  : "${DATABASE_URL:?Impostare DATABASE_URL}" "${MEDIA_ROOT:?Impostare MEDIA_ROOT}"
  psql "$DATABASE_URL" -qc "CREATE EXTENSION IF NOT EXISTS btree_gist" || echo "Creare btree_gist come amministratore del database"
  pg_restore -d "$DATABASE_URL" --clean --if-exists --no-owner -L "$LIST" "$SRC/database.dump"
  rm -rf "${MEDIA_ROOT:?}"/*
  mkdir -p "$MEDIA_ROOT"
  tar -C "$(dirname "$MEDIA_ROOT")" -xzf "$SRC/media.tar.gz"
fi
echo "Ripristino completato da $SRC"
