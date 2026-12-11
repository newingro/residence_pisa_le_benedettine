#!/usr/bin/env bash
# Simula l'interruzione brusca del worker (kill -9) durante una campagna e verifica
# in Mailpit che nessun destinatario riceva il messaggio due volte.
set -euo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate
source e2e/env.sh
MAILPIT="${MAILPIT:-http://127.0.0.1:8025}"
pkill -f "run_worker --interval 1" 2>/dev/null || true   # ferma il worker E2E continuo
export RUN_ID="r$(date +%s)"
python manage.py shell -c "exec(open('e2e/campaign_setup.py').read())" > /tmp/e2e-campaign-id 2>/dev/null
process_confirmations() { python manage.py run_worker --once > /dev/null 2>&1; }
export CAMPAIGN_ID="$(tail -1 /tmp/e2e-campaign-id)"
echo "Campagna $CAMPAIGN_ID ($RUN_ID): avvio worker (0,4 s tra consegna SMTP e registrazione dell'esito)"
python manage.py run_worker --interval 0.5 --throttle 0.05 --simula-ritardo-registrazione 0.4 > var/log/e2e-kill-worker.log 2>&1 &
PID=$!
sleep 3
kill -9 "$PID"
echo "Worker terminato con kill -9 dopo 3 s"
python manage.py shell -c "exec(open('e2e/campaign_status.py').read())" 2>/dev/null
# Il lease del messaggio in corso scade dopo 120 s: si simula il tempo trascorso.
python manage.py shell -c "
from datetime import timedelta
from django.utils import timezone
from apps.newsletter.services import recover_stale_recipients
print('recuperati come esito incerto:', recover_stale_recipients(now=timezone.now() + timedelta(seconds=150)))
" 2>/dev/null
python manage.py run_worker --once --batch 100 > /dev/null 2>&1
python manage.py shell -c "exec(open('e2e/campaign_status.py').read())" 2>/dev/null
sleep 1
python - "$MAILPIT" "$RUN_ID" <<'PY'
import json, sys, urllib.parse, urllib.request
from collections import Counter
base, run = sys.argv[1], sys.argv[2]
url = f"{base}/api/v1/search?limit=500&query=" + urllib.parse.quote(f'subject:"Prova interruzione {run}"')
msgs = json.load(urllib.request.urlopen(url))["messages"]
counts = Counter(t["Address"] for m in msgs for t in m["To"])
dups = {k: v for k, v in counts.items() if v > 1}
print(f"Mailpit: {len(msgs)} messaggi, {len(counts)} destinatari distinti, doppioni: {dups or 'nessuno'}")
sys.exit(1 if dups else 0)
PY
nohup python manage.py run_worker --interval 1 > var/log/e2e-worker.log 2>&1 &
