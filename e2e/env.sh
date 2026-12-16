# Variabili per l'ambiente E2E: base dati e media separati dall'anteprima.
# La base dati E2E usa le stesse credenziali di DATABASE_URL in .env, con nome «benedettine_e2e».
_base_url="$(grep -E '^DATABASE_URL=' .env | tail -1 | cut -d= -f2-)"
export DATABASE_URL="${E2E_DATABASE_URL:-${_base_url%/*}/benedettine_e2e}"
export MEDIA_ROOT="${E2E_MEDIA_ROOT:-./var/e2e-media}"
export SITE_BASE_URL="http://localhost:8001"
export SITE_ENVIRONMENT_LABEL="Ambiente di verifica E2E"
export PUBLIC_FORM_RATE_LIMIT_PER_HOUR=1000   # le prove inviano molte richieste dallo stesso indirizzo
