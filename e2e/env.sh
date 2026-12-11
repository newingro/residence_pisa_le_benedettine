# Variabili per l'ambiente E2E: base dati e media separati dall'anteprima.
export DATABASE_URL="${E2E_DATABASE_URL:-postgresql://benedettine:benedettine-dev@localhost:5432/benedettine_e2e}"
export MEDIA_ROOT="${E2E_MEDIA_ROOT:-./var/e2e-media}"
export SITE_BASE_URL="http://localhost:8001"
export SITE_ENVIRONMENT_LABEL="Ambiente di verifica E2E"
export PUBLIC_FORM_RATE_LIMIT_PER_HOUR=1000   # le prove inviano molte richieste dallo stesso indirizzo
