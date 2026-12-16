# Residence Le Benedettine · sito e gestionale

Sito pubblico della foresteria dell'Università di Pisa e gestionale con cui Siglobal srl lo amministra.

- **Sito**: home con confronto prezzi, camere e tariffe, il residence e la sua storia, galleria, come arrivare, percorso per i dipartimenti, contatti, FAQ, newsletter.
- **Gestionale** (`/gestionale`): Pagine, Camere, Tariffe, Mediateca, Richieste, Newsletter, Impostazioni, Utenti. Account nominativi su invito, 2FA con app autenticatrice.
- **Stack**: Python 3.13, Django 6.1, Wagtail 8.1, PostgreSQL 16, worker email su database, Caddy per HTTPS. Nessuna risorsa di terze parti sul sito pubblico.

## Documenti

| Per chi | Documento |
|---|---|
| Lucia e personale | [Guida rapida al gestionale](docs/guida-rapida-lucia.md) |
| Referente tecnico | [Note tecniche: installazione, posta, backup, aggiornamenti](docs/note-tecniche.md) |
| Siglobal e UniPi | [Scheda tecnica compilabile](docs/scheda-tecnica-siglobal-unipi.md) (anche in [Word](docs/scheda-tecnica-siglobal-unipi.docx)) |
| Tutti | [Riepilogo di consegna e verifiche aperte](docs/riepilogo-consegna.md) · [Esiti delle verifiche di accessibilità](docs/verifiche-accessibilita.md) |

## Anteprima protetta su Vercel

Il progetto Vercel `benedettine-gestionale` pubblica un'anteprima protetta da Vercel Authentication. Usa Neon come database, Vercel Blob privato per i media e trattiene le email nel gestionale. Dettagli in [note tecniche §11](docs/note-tecniche.md#11-anteprima-protetta-su-vercel).

## Anteprima locale in 5 minuti

Requisiti: Python 3.13, PostgreSQL 16 (con l'estensione `btree_gist` disponibile), facoltativo [Mailpit](https://mailpit.axllent.org/) come raccoglitore email di prova.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # compilare DATABASE_URL
python manage.py migrate
python manage.py seed_anteprima # ruoli, camere, recapiti, listino in bozza, pagine, segnaposto immagini
python manage.py runserver      # sito: http://localhost:8000  gestionale: /gestionale/
python manage.py run_worker     # in un secondo terminale: invio della coda email
```

Primo accesso al gestionale (nessuna registrazione libera):

```bash
python manage.py invita_personale --email nome@siglobal.it --nome Nome --cognome Cognome --ruolo amministratore --newsletter --stampa-link
```

Gli asset del kit, se disponibili, si importano nella mediateca privata con `python manage.py importa_asset assets-forniti/`.

## Dati di bozza e dati pubblicati

- Il **listino di riferimento con ribasso del 2%** è in bozza: il sito pubblico mostra «Tariffe in aggiornamento» finché la decorrenza non viene approvata e il listino pubblicato.
- Le pagine con contenuti da verificare (storia, condizioni di cancellazione, privacy, accessibilità) sono in bozza.
- Le immagini hanno uno stato: i segnaposto e le foto «Autorizzate» sono pubbliche; quelle «In attesa» o «Da sostituire» si vedono solo dal personale.
- Dal gestionale, **Bacheca › Apri il sito con le bozze** mostra il sito con tutte le bozze, segnalate da una fascia viola.

## Verifiche

```bash
pytest                                   # 52 test: listini, richieste, newsletter, 2FA, media, contenuti
./e2e/start.sh && node e2e/run.js        # 60 verifiche nel browser a 360/320/1280 px + axe-core (vedi e2e/)
./e2e/worker_interruption.sh             # kill -9 del worker durante una campagna: nessun doppio invio
```
