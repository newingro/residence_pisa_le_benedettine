#!/usr/bin/env bash
# Crea (o ricrea) l'ambiente E2E e avvia sito (porta 8001) e worker. Richiede Mailpit su 1025/8025.
set -euo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate
source e2e/env.sh
export E2E_SECRETS_FILE="${E2E_SECRETS_FILE:-$(mktemp)}"
dropdb --if-exists -h localhost -U benedettine benedettine_e2e 2>/dev/null || true
createdb -h localhost -U benedettine benedettine_e2e
rm -rf var/e2e-media
python manage.py migrate -v0
python manage.py seed_anteprima --port 8001 -v0 > /dev/null
python manage.py shell -c "exec(open('e2e/prepare.py').read())"
nohup python manage.py runserver 127.0.0.1:8001 --noreload > var/log/e2e-server.log 2>&1 &
nohup python manage.py run_worker --interval 1 > var/log/e2e-worker.log 2>&1 &
echo "Credenziali di prova in: $E2E_SECRETS_FILE"
