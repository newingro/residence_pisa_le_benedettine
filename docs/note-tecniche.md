# Note tecniche per il referente informatico

Installazione sul server del committente, posta, sicurezza, backup e aggiornamenti.

## 1. Architettura

| Componente | Ruolo |
|---|---|
| `web` (Django 6.1 + Wagtail 8.1, gunicorn) | Sito pubblico, gestionale `/gestionale/`, vista protetta dei media `/media/…`, webhook `/webhooks/email/` |
| `worker` (`manage.py run_worker`) | Coda email su PostgreSQL: posta transazionale, conferme newsletter, campagne; ritentativi e ripresa dopo interruzioni |
| `db` (PostgreSQL 16) | Dati, revisioni dei contenuti, code email, limitatore di frequenza. Richiede l'estensione `btree_gist` |
| `caddy` | HTTPS (certificato automatico o fornito dall'Ateneo), compressione, proxy verso `web` |
| Volume `media` | Originali e varianti di immagini e documenti. **Non** è servito direttamente dal web server: ogni file passa da `apps.media.views.serve_media`, che controlla stato di autorizzazione e permessi |

App Django: `core` (recapiti/orari condivisi, anteprima bozze, intestazioni di sicurezza), `media` (immagini e documenti con diritti), `rooms`, `rates` (listini), `pages` (pagine e blocchi), `stays` (richieste), `mailqueue` (coda e webhook), `newsletter`, `accounts` (inviti, 2FA, ruoli).

## 2. Installazione con Docker (consigliata)

```bash
git clone <repository> /srv/benedettine && cd /srv/benedettine
cp deploy/env.production.example .env     # compilare: chiavi, password, SMTP
docker compose build
docker compose up -d                      # db, web (esegue le migrazioni), worker, caddy
docker compose exec web python manage.py seed_anteprima --hostname residence.unipi.it --port 443
docker compose exec web python manage.py invita_personale --email <amministratore> --nome <Nome> --cognome <Cognome> --ruolo amministratore --stampa-link
```

- `seed_anteprima` è idempotente: crea ruoli, camere, recapiti, listino in bozza e pagine solo se mancano.
- Il primo amministratore riceve l'invito via email (worker attivo) oppure apre il collegamento mostrato una sola volta da `--stampa-link`. Il collegamento non viene registrato nei log.
- Se l'Ateneo fornisce il certificato: montare i file nel servizio `caddy` e aggiungere nel `Caddyfile`, dentro il blocco del dominio, `tls /certs/fullchain.pem /certs/privkey.pem`. Per gli avvisi di scadenza di Let's Encrypt aggiungere in testa `{ email referente@dominio }`.
- Prova eseguita in anteprima: immagine costruita dal `Dockerfile`, stack completo avviato con `docker compose up` (database, migrazioni, web «healthy», worker, Caddy con HTTPS e reindirizzamento da HTTP), seed, backup e ripristino in modalità Docker.
- L'utente PostgreSQL del container è proprietario del database e può creare `btree_gist`. Con un PostgreSQL esistente: `CREATE EXTENSION btree_gist;` eseguito da un amministratore prima di `migrate`.

## 3. Installazione senza Docker

Python 3.13, PostgreSQL 16, un reverse proxy con HTTPS (Caddy o nginx).

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp deploy/env.production.example .env && chmod 600 .env    # compilare, con DATABASE_URL
.venv/bin/python manage.py migrate && .venv/bin/python manage.py collectstatic --noinput
sudo cp deploy/systemd/*.service /etc/systemd/system/ && sudo systemctl enable --now benedettine-web benedettine-worker
```

Il reverse proxy inoltra tutto a `127.0.0.1:8000`, **compreso `/media/`**: non servire la cartella media come file statici, altrimenti le immagini non autorizzate diventerebbero pubbliche. Per nginx si può attivare `MEDIA_ACCEL_REDIRECT_PREFIX=/_protected_media/` con una `location internal` che punta a `MEDIA_ROOT`.

## 4. Avvio, arresto e aggiornamenti

| Operazione | Docker | systemd |
|---|---|---|
| Stato | `docker compose ps` | `systemctl status benedettine-web benedettine-worker` |
| Log del worker | `docker compose logs -f worker` | `journalctl -u benedettine-worker -f` |
| Aggiornamento | `git pull && docker compose build && docker compose up -d` | `git pull && pip install -r requirements.txt && manage.py migrate && collectstatic && systemctl restart benedettine-web benedettine-worker` |

Prima di ogni aggiornamento eseguire un backup. Il worker si ferma con SIGTERM: completa il messaggio in corso ed esce (`stop_grace_period: 60s`).

## 5. Posta

### 5.1 Flussi in uscita dell'applicazione

| Mailer | Uso | Configurazione |
|---|---|---|
| `default` | Notifiche delle richieste alla casella operativa, ricevute ai richiedenti, inviti, avvisi di sicurezza, conferme newsletter | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_FROM_TRANSACTIONAL` |
| `newsletter` | Solo campagne, su un flusso outbound dedicato | `NEWSLETTER_EMAIL_*`, `NEWSLETTER_FROM` |

- Finché `NEWSLETTER_FROM` è vuoto le campagne reali restano bloccate (mittente non approvato).
- Il dominio del mittente newsletter deve avere SPF, DKIM e DMARC allineati presso il provider scelto.
- Il destinatario delle notifiche è il campo «Casella che riceve le notifiche dei moduli» in Recapiti (predefinito `lebenedettine@siglobal.it`).
- Ogni messaggio ha un `Message-ID` univoco registrato nel database: serve a collegare gli esiti del provider.

### 5.2 Esiti del provider (webhook)

`POST https://residence.unipi.it/webhooks/email/` con intestazione `X-Webhook-Token: <EMAIL_WEBHOOK_SECRET>` e corpo JSON (singolo evento o lista):

```json
{"event": "delivered | bounced | complained | deferred", "message_id": "<...@residence.unipi.it>", "permanent": true, "detail": "550 5.1.1 utente inesistente"}
```

`delivered` segna la consegna (distinta dall'accettazione SMTP); `bounced` permanente e `complained` mettono l'indirizzo nelle soppressioni. Per un provider specifico basta un piccolo adattatore che traduca il suo formato in questo.

### 5.3 Garanzie del worker

- Ogni messaggio viene preso in carico in una transazione separata (`SELECT … FOR UPDATE SKIP LOCKED`, lease di 120 s) prima della consegna SMTP. Più worker possono convivere senza inviare due volte lo stesso messaggio.
- Errore SMTP temporaneo: nuovo tentativo dopo 1, 5, 15, 60, 180, 360 minuti; poi stato «Non inviato · intervento richiesto», visibile nella scheda della richiesta con il pulsante «Ritenta l'invio».
- Processo interrotto a metà consegna: al riavvio il messaggio diventa «Esito incerto» e **non** viene ripetuto, salvo le notifiche alla casella interna (un doppione è innocuo). Prova: `e2e/worker_interruption.sh` (kill -9 durante una campagna da 40 destinatari: 40 messaggi, nessun doppione).
- Campagne: elenco dei destinatari fissato alla programmazione e deduplicato per indirizzo; iscrizione e soppressioni ricontrollate al momento di ogni invio.

### 5.4 Posta in arrivo e copia all'Ateneo (da configurare presso i provider)

Requisito: tutta la posta in arrivo sulla casella dedicata del gestore deve arrivare contestualmente anche a `benedettine@unipi.it`, compresi i messaggi spediti direttamente alla casella del gestore. Una copia aggiunta solo alle notifiche del modulo non basta, quindi l'applicazione non la aggiunge: la regola sta sul server di posta.

1. **UniPi** espone `info@residence.unipi.it` e lo recapita sulla casella dedicata del gestore (`lebenedettine@siglobal.it`).
2. **Provider di Siglobal**, sulla casella `lebenedettine@siglobal.it`: regola lato server «inoltra una copia e mantieni il messaggio» verso `benedettine@unipi.it`. Esempio Sieve:
   ```sieve
   require ["copy", "editheader"];
   if not header :contains "X-Loop" "lebenedettine@siglobal.it" {
     addheader "X-Loop" "lebenedettine@siglobal.it";
     redirect :copy "benedettine@unipi.it";
   }
   ```
   Equivalenti: Microsoft 365 «regola di trasporto: Bcc/inoltra copia», Google Workspace «Routing: aggiungi destinatari». Preferire l'inoltro con riscrittura del mittente (SRS) per non violare SPF/DMARC.
3. **Protezione dai loop**: intestazione `X-Loop` come sopra; `benedettine@unipi.it` non deve inoltrare a sua volta verso `info@residence.unipi.it` o verso la casella del gestore. Verificare anche le risposte automatiche (fuori sede) su entrambe le caselle.
4. **PEC** (`lebenedettine@legalmail.it`) resta distinta: nessun inoltro verso o dalle caselle ordinarie.
5. **Verifica end-to-end con l'Ateneo** (riportare gli esiti nella scheda tecnica): messaggio esterno a `info@residence.unipi.it`; messaggio esterno diretto a `lebenedettine@siglobal.it`; richiesta dal modulo del sito; risposta del gestore al richiedente. Per ciascuno: arrivo in entrambe le caselle, intestazioni SPF/DKIM/DMARC, assenza di duplicati e di loop.

## 6. Sicurezza

- **Accesso**: account nominativi solo su invito (`/gestionale/users/add/` rimanda agli inviti), password di almeno 12 caratteri, hash scrypt, sessione di 8 ore che scade alla chiusura del browser (salvo «Ricordami»).
- **2FA**: TOTP (django-otp) con QR e conferma del primo codice; 10 codici di recupero monouso salvati solo come hash scrypt; reimpostazione amministrativa con motivo nel registro attività ed email alla persona. Con l'obbligo attivo (Impostazioni › Sicurezza degli accessi) il middleware `apps.accounts.middleware.TwoFactorMiddleware` consente solo configurazione, verifica, recupero e uscita, e risponde 403 JSON alle chiamate dirette (POST, JSON, esportazioni). Il sito pubblico non è coinvolto.
- **Limiti di frequenza** (tabella su database, condivisa fra processi; l'indirizzo del client è letto da `X-Forwarded-For`, quindi l'applicazione va esposta solo dietro il reverse proxy): login 5 tentativi falliti per utente e indirizzo in 15 minuti (20 per indirizzo), codici 2FA 6 in 15 minuti più il rallentamento di django-otp, moduli pubblici 8 invii per indirizzo IP all'ora.
- **Moduli pubblici**: CSRF, campo esca, tempo minimo di compilazione, token di invio unico (doppio clic), convalida lato server.
- **Contenuti**: editor a blocchi chiuso, rich text con funzioni limitate e sanificato da Wagtail, nessun blocco HTML libero.
- **Intestazioni**: CSP `default-src 'self'` sul sito pubblico (nessuno script o stile in linea, nessuna terza parte, nessun cookie di profilazione), HSTS, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP. Avatar Gravatar disattivati nel gestionale.
- **Cache**: l'HTML pubblico è inviato con `Cache-Control: no-cache` e i prezzi sono letti una sola volta per richiesta: home, camere e blocchi mostrano sempre la stessa versione del listino, anche dietro un proxy. Le anteprime sono `private, no-store`.
- **Segreti**: solo in `.env` (escluso dal repository). I token di invito e newsletter non sono salvati in chiaro (hash o firma) e il filtro `apps.core.logging.RedactSecretsFilter` li oscura nei log; gunicorn è avviato senza log di accesso perché le URL contengono token.
- **Avvisi accettati di `check --deploy`**: `X_FRAME_OPTIONS=SAMEORIGIN` (serve all'anteprima del gestionale; il sito pubblico invia comunque `frame-ancestors 'self'`), HSTS senza sottodomini e senza preload (decisione dell'Ateneo sul dominio `unipi.it`).

## 7. Backup e ripristino

```bash
./scripts/backup.sh                     # Docker: dump PostgreSQL (formato custom) + archivio media + SHA256SUMS
MODE=locale DATABASE_URL=… MEDIA_ROOT=… ./scripts/backup.sh       # senza Docker
./scripts/restore.sh backups/20270115-021500                     # ferma web/worker, ripristina, riavvia
```

- Pianificazione suggerita (cron dell'utente di servizio): `15 2 * * * cd /srv/benedettine && ./scripts/backup.sh >> backups/backup.log 2>&1`. Conservazione predefinita 30 giorni (`BACKUP_KEEP_DAYS`).
- Copiare la cartella `backups/` anche fuori dal server (destinazione da indicare nella scheda tecnica).
- Prove eseguite in anteprima: (a) senza Docker, backup della base dati di verifica e ripristino in una base dati nuova, con conteggi identici (richieste, iscritti, 12 tariffe, immagini, revisioni), media identici file per file e sito ripristinato funzionante; (b) con Docker, un dato modificato dopo il backup torna al valore salvato e le immagini restano servite.

## 8. Operazioni ricorrenti da riga di comando

| Comando | Uso |
|---|---|
| `manage.py invita_personale --email … --ruolo amministratore\|gestore [--newsletter] [--stampa-link]` | Invito nominativo |
| `manage.py importa_asset assets-forniti/` | Importa o sostituisce ovunque i dieci asset del kit (stato «in attesa» o «da sostituire», visibili solo in anteprima); stampa il colore dominante dei marchi per allineare `--brand` in `static/css/site.css` |
| `manage.py run_worker [--once]` | Worker email |
| `manage.py seed_anteprima` | Dati iniziali (idempotente) |

Obbligo 2FA: dal gestionale (Impostazioni › Sicurezza degli accessi) oppure `manage.py shell -c "from apps.accounts.models import SecuritySettings as S; s=S.load(); s.require_2fa=True; s.save()"`.

## 9. Test

```bash
pip install -r requirements-dev.txt && pytest           # 52 test (base dati di test creata da pytest-django)
./e2e/start.sh                                          # ambiente separato: base dati benedettine_e2e, porta 8001, worker
(cd e2e && npm install) && node e2e/run.js              # 60 verifiche Playwright + axe-core; report in e2e/output/
./e2e/worker_interruption.sh                            # interruzione reale del worker (richiede Mailpit su 1025/8025)
```

## 10. Scelte e limiti noti

- Lingua: solo italiano (il vecchio sito aveva 5 lingue). Wagtail supporta le traduzioni se serviranno.
- Disponibilità in tempo reale e pagamenti online non sono gestiti: il modulo raccoglie richieste di preventivo; il pagamento avviene alla prenotazione con carta o bonifico, fuori dal sito.
- Per i soggiorni a cavallo di due listini il sistema non calcola importi: segnala il caso al gestore.
- Il preventivo registrato nella scheda richiesta è un importo congelato; il listino di riferimento è protetto dalla cancellazione.

## 11. Anteprima protetta su Vercel

L'anteprima su Vercel serve a far provare sito e gestionale prima dell'installazione sul server di Siglobal, che resta la destinazione di produzione richiesta dall'Ateneo. La stessa base di codice funziona nei due ambienti.

| Elemento | Su Vercel | Sul server Siglobal |
|---|---|---|
| Applicazione | Funzione Python (preset Django, regione `fra1`), `benedettine/wsgi.py` | gunicorn |
| Database | Neon (Marketplace Vercel), variabili `DATABASE_URL_UNPOOLED` / `DATABASE_URL` | PostgreSQL 16 |
| Media | Vercel Blob **privato** (`BLOB_READ_WRITE_TOKEN`), letti sempre da `/media/…` con controllo di autorizzazione | volume `media` |
| File statici | WhiteNoise dalle cartelle sorgente (`STATIC_FROM_FINDERS`) | `collectstatic` + WhiteNoise |
| Email | trattenute nel gestionale: **Impostazioni › Posta dell'anteprima** | SMTP reale |
| Coda email | elaborata subito dopo ogni invio, dal cron `/cron/coda-email/` ogni 10 minuti (solo produzione, protetto da `CRON_SECRET`) e dal pulsante «Elabora la coda email adesso» in bacheca | worker `run_worker` |
| Build | `scripts/vercel_build.py`: migrazioni, `seed_anteprima` (idempotente), `check --deploy` | `migrate` all'avvio |

- **Accesso**: protezione Vercel Authentication su tutti i domini `*.vercel.app` (solo chi è nel team Vercel, oppure con un link di condivisione temporaneo creato dalla dashboard).
- **Primo amministratore**: pagina `/gestionale/primo-accesso/`, attiva solo se esiste `BOOTSTRAP_CODE` e non c'è ancora nessun account; dopo il primo account si disattiva. Le altre persone entrano con gli inviti.
- **Variabili del progetto** `benedettine-gestionale`: `DJANGO_ENV=production`, `DJANGO_SECRET_KEY`, `CRON_SECRET`, `BOOTSTRAP_CODE` (riservate), `SITE_ENVIRONMENT_LABEL`, `BLOB_READ_WRITE_TOKEN` (dallo store Blob) e quelle create da Neon.
- **Rami**: il ramo di produzione del progetto è `main`; ogni push su un altro ramo crea un'anteprima con URL proprio. Il cron di Vercel gira solo sulla distribuzione di produzione.
- **Piano**: il team Vercel è sul piano Pro, che consente l'uso professionale e il cron della coda ogni 10 minuti (`vercel.json`). Con il piano Hobby il cron sarebbe limitato a una volta al giorno e l'uso dovrebbe restare non commerciale.
- `pyproject.toml` (usato da Vercel) e `requirements.txt` (usato da Docker) devono elencare le stesse dipendenze: lo verifica il test `tests/test_vercel.py`.
